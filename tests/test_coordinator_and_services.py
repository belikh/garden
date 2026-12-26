"""Integration tests for JupiterGardenCoordinator, entities, and services."""

from __future__ import annotations

from typing import Any

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import Event, HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.jupiter_garden.const import (
    ATTR_ALL_FAULTED,
    ATTR_ZONE_ID,
    CONF_MOWER_INHIBIT_ENTITY,
    CONF_PLANT_PROFILE,
    CONF_POT_VOLUME_LITRES,
    DOMAIN,
    EVENT_GARDEN_FAULT,
    SERVICE_CONFIGURE_OUTLET,
    SERVICE_LOCATE_PIT,
    SERVICE_RESET_LEARNED_FLOWS,
    SERVICE_RUN_CYCLE,
    SERVICE_STOP_ALL,
)


def _state(hass: HomeAssistant, entity_id: str) -> str:
    """Return an existing entity's state string."""
    st = hass.states.get(entity_id)
    assert st is not None
    return st.state


def _seed_nominal_states(hass: HomeAssistant) -> None:
    """Populate realistic ESPHome entity states for a multi-pit garden deployment."""
    hass.states.async_set("switch.pump_shed_root_master_trunk_valve", STATE_OFF)
    hass.states.async_set("sensor.pump_shed_root_trunk_flow_rate", "0.0")
    hass.states.async_set("sensor.pump_shed_root_trunk_line_pressure", "310.0")
    hass.states.async_set("input_boolean.garden_rain_inhibit", STATE_OFF)

    for entity_id in (
        "switch.pit_lawn_1_zone_1_valve",
        "switch.pit_lawn_1_zone_2_valve",
        "switch.pit_garden_bed_1_zone_1_valve",
        "switch.pit_foundation_guard_zone_1_valve",
        "switch.pit_foundation_guard_zone_2_valve",
    ):
        hass.states.async_set(entity_id, STATE_OFF)

    for mesh_id in (
        "binary_sensor.pit_lawn_1_802_11s_mesh_peer_link",
        "binary_sensor.pit_garden_bed_1_802_11s_mesh_peer_link",
        "binary_sensor.pit_foundation_guard_802_11s_mesh_peer_link",
    ):
        hass.states.async_set(mesh_id, STATE_ON)

    hass.states.async_set("binary_sensor.pit_lawn_1_wetting_front_cutoff_reached", STATE_OFF)
    hass.states.async_set("binary_sensor.pit_lawn_1_subsurface_leak_alert", STATE_OFF)

    # lawn_1 (14 L/min) and bed_1 (8 L/min) are thirsty; lawn_2 is satisfied
    hass.states.async_set("sensor.pit_lawn_1_soil_top_75mm_moisture", "18.5")
    hass.states.async_set("sensor.pit_lawn_1_soil_bottom_190mm_moisture", "24.0")
    hass.states.async_set("sensor.pit_lawn_2_soil_top_75mm_moisture", "29.0")
    hass.states.async_set("sensor.pit_lawn_2_soil_bottom_190mm_moisture", "28.0")
    hass.states.async_set("sensor.pit_garden_bed_1_soil_top_75mm_moisture", "20.0")
    hass.states.async_set("sensor.pit_garden_bed_1_soil_bottom_190mm_moisture", "25.0")

    # Foundation pits balanced at 26% and 28% VWC (2.0% spread, well inside AS 2870 limit)
    hass.states.async_set("sensor.pit_foundation_north_top_75mm_moisture", "25.0")
    hass.states.async_set("sensor.pit_foundation_north_bottom_190mm_moisture", "26.0")
    hass.states.async_set("sensor.pit_foundation_south_top_75mm_moisture", "26.0")
    hass.states.async_set("sensor.pit_foundation_south_bottom_190mm_moisture", "28.0")


async def test_closed_loop_actuation_leak_shutoff_and_locator_beacon(
    hass: HomeAssistant,
    sample_entry_data: dict[str, Any],
) -> None:
    _seed_nominal_states(hass)

    switch_calls: list[tuple[str, str]] = []
    button_presses: list[str] = []
    fault_events: list[Event] = []

    async def _mock_switch_on(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        switch_calls.append(("turn_on", eid))
        hass.states.async_set(eid, STATE_ON)

    async def _mock_switch_off(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        switch_calls.append(("turn_off", eid))
        hass.states.async_set(eid, STATE_OFF)

    async def _mock_button_press(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        button_presses.append(eid)

    assert await async_setup_component(hass, "switch", {})
    await hass.async_block_till_done()

    hass.services.async_register("switch", "turn_on", _mock_switch_on)
    hass.services.async_register("switch", "turn_off", _mock_switch_off)
    hass.services.async_register("button", "press", _mock_button_press)
    hass.bus.async_listen(EVENT_GARDEN_FAULT, fault_events.append)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Jupiter Garden Mesh",
        data=sample_entry_data,
        unique_id="jupiter_garden_mesh",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Initial cycle opens master + bed_1 (8 L/min) + lawn_1 (14 L/min) = 22 L/min
    assert _state(hass, "switch.pump_shed_root_master_trunk_valve") == STATE_ON
    assert _state(hass, "switch.pit_garden_bed_1_zone_1_valve") == STATE_ON
    assert _state(hass, "switch.pit_lawn_1_zone_1_valve") == STATE_ON
    assert _state(hass, "switch.pit_lawn_1_zone_2_valve") == STATE_OFF

    coord = entry.runtime_data
    assert coord.data.batch.expected_flow_lpm == 22.0
    assert coord.data.foundation.differential_spread_vwc == 2.0
    assert coord.data.safety.emergency_shutoff_required is False

    # Locate single pit via service -> presses CapBeaconLens 3-minute strobe button
    await hass.services.async_call(
        DOMAIN,
        SERVICE_LOCATE_PIT,
        {ATTR_ZONE_ID: "bed_1"},
        blocking=True,
    )
    assert button_presses == ["button.pit_garden_bed_1_locate_pit_3_min_strobe"]

    # Simulate subsurface pipe leak alert on lawn_1 -> emergency shutoff + fault event
    hass.states.async_set("binary_sensor.pit_lawn_1_subsurface_leak_alert", STATE_ON)
    await coord.async_refresh()
    await hass.async_block_till_done()

    assert coord.data.safety.subsurface_leak_detected is True
    assert coord.data.safety.emergency_shutoff_required is True
    assert _state(hass, "switch.pump_shed_root_master_trunk_valve") == STATE_OFF
    assert _state(hass, "switch.pit_garden_bed_1_zone_1_valve") == STATE_OFF
    assert _state(hass, "switch.pit_lawn_1_zone_1_valve") == STATE_OFF
    assert len(fault_events) == 1
    assert fault_events[0].data["fault_zone_ids"] == ["lawn_1"]

    # Locate all faulted pits -> flashes lawn_1 upward locator strobe
    button_presses.clear()
    await hass.services.async_call(
        DOMAIN,
        SERVICE_LOCATE_PIT,
        {ATTR_ALL_FAULTED: True},
        blocking=True,
    )
    assert button_presses == ["button.pit_lawn_1_locate_pit_3_min_strobe"]

    # Clear leak, run manual irrigation cycle, then stop_all
    hass.states.async_set("binary_sensor.pit_lawn_1_subsurface_leak_alert", STATE_OFF)
    await hass.services.async_call(DOMAIN, SERVICE_RUN_CYCLE, {}, blocking=True)
    await hass.async_block_till_done()
    assert _state(hass, "switch.pump_shed_root_master_trunk_valve") == STATE_ON

    await hass.services.async_call(DOMAIN, SERVICE_STOP_ALL, {}, blocking=True)
    await hass.async_block_till_done()
    assert _state(hass, "switch.pump_shed_root_master_trunk_valve") == STATE_OFF

    # Satisfy lawn_1 so only bed_1 opens solo -> test auto-learning, clog beacon, and reset service
    hass.states.async_set("sensor.pit_lawn_1_soil_top_75mm_moisture", "31.0")
    await hass.services.async_call(DOMAIN, SERVICE_RUN_CYCLE, {}, blocking=True)
    await hass.async_block_till_done()
    assert _state(hass, "switch.pit_garden_bed_1_zone_1_valve") == STATE_ON
    assert _state(hass, "switch.pit_lawn_1_zone_1_valve") == STATE_OFF

    # Fast-forward bed_1 open timer past 30 s priming window and report 7.4 L/min @ 305 kPa
    coord._zone_opened_monotonic["bed_1"] -= 45.0
    coord._last_close_monotonic -= 45.0
    hass.states.async_set("sensor.pump_shed_root_trunk_flow_rate", "7.4")
    hass.states.async_set("sensor.pump_shed_root_trunk_line_pressure", "305.0")
    await coord.async_refresh()
    await hass.async_block_till_done()

    assert coord.learned_flows["bed_1"].learned_flow_lpm == 7.4
    assert coord.data.batch.expected_flow_lpm == 7.4

    # Simulate clogged emitters on bed_1 (flow drops to 4.2 L/min while pressure climbs to 325 kPa)
    hass.states.async_set("sensor.pump_shed_root_trunk_flow_rate", "4.2")
    hass.states.async_set("sensor.pump_shed_root_trunk_line_pressure", "325.0")
    await coord.async_refresh()
    await hass.async_block_till_done()

    assert coord.data.diagnostics.clogged_emitter_warning is True
    assert coord.data.diagnostics.suspect_clogged_zone_ids == ("bed_1",)

    # Locate all faulted/suspect pits -> flashes bed_1 upward CapBeaconLens strobe
    button_presses.clear()
    await hass.services.async_call(
        DOMAIN,
        SERVICE_LOCATE_PIT,
        {ATTR_ALL_FAULTED: True},
        blocking=True,
    )
    assert button_presses == ["button.pit_garden_bed_1_locate_pit_3_min_strobe"]

    # Reset learned flow baseline via service -> reverts expected flow to 8.0 L/min design flow
    await hass.services.async_call(
        DOMAIN,
        SERVICE_RESET_LEARNED_FLOWS,
        {ATTR_ZONE_ID: "bed_1"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert "bed_1" not in coord.learned_flows
    assert coord.data.batch.expected_flow_lpm == 8.0

    # Unload cleanly removes domain services
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, SERVICE_RUN_CYCLE)
    assert not hass.services.has_service(DOMAIN, SERVICE_RESET_LEARNED_FLOWS)


async def test_coordinator_mini16_parent_feeder_and_depressurised_port_step(
    hass: HomeAssistant,
) -> None:
    hass.states.async_set("switch.master_trunk", STATE_OFF)
    hass.states.async_set("switch.pit_patio_feeder", STATE_OFF)
    hass.states.async_set("switch.mini16_a_inlet", STATE_OFF)
    hass.states.async_set("number.mini16_a_port", "0")
    hass.states.async_set("binary_sensor.pit_patio_mesh", STATE_ON)
    hass.states.async_set("binary_sensor.mini16_a_mesh", STATE_ON)
    hass.states.async_set("sensor.mini16_a_pot_03_vwc", "15.0")
    hass.states.async_set("sensor.mini16_a_pot_07_vwc", "19.0")

    events_order: list[tuple[str, str, Any]] = []

    assert await async_setup_component(hass, "switch", {})
    await hass.async_block_till_done()

    async def _sw_on(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        events_order.append(("switch_on", eid, STATE_ON))
        hass.states.async_set(eid, STATE_ON)

    async def _sw_off(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        events_order.append(("switch_off", eid, STATE_OFF))
        hass.states.async_set(eid, STATE_OFF)

    async def _num_set(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        val = int(call.data["value"])
        # Verify inlet valve is ALWAYS closed when pinch-cam rotates!
        assert _state(hass, "switch.mini16_a_inlet") == STATE_OFF
        events_order.append(("set_port", eid, val))
        hass.states.async_set(eid, str(val))

    hass.services.async_register("switch", "turn_on", _sw_on)
    hass.services.async_register("switch", "turn_off", _sw_off)
    hass.services.async_register("number", "set_value", _num_set)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Jupiter Garden Mesh",
        unique_id="jupiter_garden_mini16_test",
        data={
            "hub_name": "Jupiter Garden Mesh",
            "master_valve_entity_id": "switch.master_trunk",
            "max_concurrent_flow_lpm": 32.0,
            "min_operating_pressure_kpa": 180.0,
            "max_concurrent_valves": 5,
            "zones": [
                {
                    "zone_id": "patio_feeder",
                    "name": "Patio Feeder",
                    "valve_entity_id": "switch.pit_patio_feeder",
                    "mesh_link_entity_id": "binary_sensor.pit_patio_mesh",
                    "design_flow_lpm": 20.0,
                    "is_feeder_only": True,
                },
                {
                    "zone_id": "pot_03",
                    "name": "Pot 3",
                    "valve_entity_id": "switch.mini16_a_inlet",
                    "top_vwc_entity_id": "sensor.mini16_a_pot_03_vwc",
                    "mesh_link_entity_id": "binary_sensor.mini16_a_mesh",
                    "design_flow_lpm": 1.2,
                    "trigger_vwc_pct": 24.0,
                    "target_vwc_pct": 36.0,
                    "parent_zone_id": "patio_feeder",
                    "selector_number_entity_id": "number.mini16_a_port",
                    "selector_port": 3,
                },
                {
                    "zone_id": "pot_07",
                    "name": "Pot 7",
                    "valve_entity_id": "switch.mini16_a_inlet",
                    "top_vwc_entity_id": "sensor.mini16_a_pot_07_vwc",
                    "mesh_link_entity_id": "binary_sensor.mini16_a_mesh",
                    "design_flow_lpm": 1.2,
                    "trigger_vwc_pct": 24.0,
                    "target_vwc_pct": 36.0,
                    "parent_zone_id": "patio_feeder",
                    "selector_number_entity_id": "number.mini16_a_port",
                    "selector_port": 7,
                },
            ],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Cycle 1: Indexes port -> 3, opens master, opens parent feeder, opens Mini-16 inlet!
    assert _state(hass, "number.mini16_a_port") == "3"
    assert _state(hass, "switch.master_trunk") == STATE_ON
    assert _state(hass, "switch.pit_patio_feeder") == STATE_ON
    assert _state(hass, "switch.mini16_a_inlet") == STATE_ON

    # Cycle 2: Pot 3 reaches 37% VWC -> closes inlet first, steps cam 3 -> 7, re-opens inlet!
    hass.states.async_set("sensor.mini16_a_pot_03_vwc", "37.0")
    coord = entry.runtime_data
    await coord.async_refresh()
    await hass.async_block_till_done()

    assert _state(hass, "number.mini16_a_port") == "7"
    assert _state(hass, "switch.pit_patio_feeder") == STATE_ON
    assert _state(hass, "switch.mini16_a_inlet") == STATE_ON

    # Cycle 3: Pot 7 reaches 38% VWC -> closes inlet, parks cam at 0, closes parent + master!
    hass.states.async_set("sensor.mini16_a_pot_07_vwc", "38.0")
    await coord.async_refresh()
    await hass.async_block_till_done()

    assert _state(hass, "number.mini16_a_port") == "0"
    assert _state(hass, "switch.mini16_a_inlet") == STATE_OFF
    assert _state(hass, "switch.pit_patio_feeder") == STATE_OFF
    assert _state(hass, "switch.master_trunk") == STATE_OFF


async def test_configure_outlet_service_per_plant_dose_and_mower_hold(
    hass: HomeAssistant,
) -> None:
    hass.states.async_set("switch.master_trunk", STATE_OFF)
    hass.states.async_set("switch.lawn_front_valve", STATE_OFF)
    hass.states.async_set("switch.mini16_a_inlet", STATE_OFF)
    hass.states.async_set("number.mini16_a_port", "0")
    hass.states.async_set("number.mini16_a_dose", "320")
    hass.states.async_set("binary_sensor.lawn_mesh", STATE_ON)
    hass.states.async_set("binary_sensor.mini16_a_mesh", STATE_ON)
    hass.states.async_set("binary_sensor.luba_3_front_lawn_hold", STATE_ON)
    hass.states.async_set("sensor.lawn_front_vwc", "15.0")
    hass.states.async_set("sensor.mini16_a_pot_03_vwc", "38.0")
    hass.states.async_set("sensor.mini16_a_pot_07_vwc", "38.0")

    assert await async_setup_component(hass, "switch", {})
    await hass.async_block_till_done()

    dose_when_inlet_opened: list[tuple[str, str]] = []

    async def _sw_on(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        hass.states.async_set(eid, STATE_ON)
        if eid == "switch.mini16_a_inlet":
            dose_when_inlet_opened.append(
                (_state(hass, "number.mini16_a_port"), _state(hass, "number.mini16_a_dose"))
            )

    async def _sw_off(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        hass.states.async_set(eid, STATE_OFF)

    async def _num_set(call: ServiceCall) -> None:
        eid = str(call.data["entity_id"])
        val = float(call.data["value"])
        if eid == "number.mini16_a_port":
            assert _state(hass, "switch.mini16_a_inlet") == STATE_OFF
            hass.states.async_set(eid, str(int(round(val))))
        else:
            hass.states.async_set(eid, str(int(round(val))))

    hass.services.async_register("switch", "turn_on", _sw_on)
    hass.services.async_register("switch", "turn_off", _sw_off)
    hass.services.async_register("number", "set_value", _num_set)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Jupiter Garden Mesh",
        unique_id="jupiter_garden_plant_profiles_test",
        data={
            "hub_name": "Jupiter Garden Mesh",
            "master_valve_entity_id": "switch.master_trunk",
            "max_concurrent_flow_lpm": 32.0,
            "min_operating_pressure_kpa": 180.0,
            "max_concurrent_valves": 5,
            "zones": [
                {
                    "zone_id": "front_lawn",
                    "name": "Front Lawn",
                    "valve_entity_id": "switch.lawn_front_valve",
                    "top_vwc_entity_id": "sensor.lawn_front_vwc",
                    "mesh_link_entity_id": "binary_sensor.lawn_mesh",
                    "design_flow_lpm": 14.0,
                    "plant_profile": "turf_lawn",
                    "mower_inhibit_entity_id": "binary_sensor.luba_3_front_lawn_hold",
                },
                {
                    "zone_id": "pot_03",
                    "name": "Outlet 03",
                    "valve_entity_id": "switch.mini16_a_inlet",
                    "top_vwc_entity_id": "sensor.mini16_a_pot_03_vwc",
                    "mesh_link_entity_id": "binary_sensor.mini16_a_mesh",
                    "design_flow_lpm": 1.2,
                    "selector_number_entity_id": "number.mini16_a_port",
                    "selector_port": 3,
                    "dose_number_entity_id": "number.mini16_a_dose",
                    "plant_profile": "flowering_shrub",
                },
                {
                    "zone_id": "pot_07",
                    "name": "Outlet 07",
                    "valve_entity_id": "switch.mini16_a_inlet",
                    "top_vwc_entity_id": "sensor.mini16_a_pot_07_vwc",
                    "mesh_link_entity_id": "binary_sensor.mini16_a_mesh",
                    "design_flow_lpm": 1.2,
                    "selector_number_entity_id": "number.mini16_a_port",
                    "selector_port": 7,
                    "dose_number_entity_id": "number.mini16_a_dose",
                    "plant_profile": "flowering_shrub",
                },
            ],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Front lawn is 15% VWC (< 20% trigger), but held dry because Luba 3 hold is ON!
    assert _state(hass, "switch.lawn_front_valve") == STATE_OFF

    # Reconfigure Outlet 3 -> succulent_cactus (80 mL) and Outlet 7 -> citrus_fruiting (1350 mL)
    await hass.services.async_call(
        DOMAIN,
        SERVICE_CONFIGURE_OUTLET,
        {
            ATTR_ZONE_ID: "pot_03",
            CONF_PLANT_PROFILE: "succulent_cactus",
        },
        blocking=True,
    )
    await hass.async_block_till_done()

    await hass.services.async_call(
        DOMAIN,
        SERVICE_CONFIGURE_OUTLET,
        {
            ATTR_ZONE_ID: "pot_07",
            CONF_PLANT_PROFILE: "citrus_fruiting",
            CONF_POT_VOLUME_LITRES: 15.0,
            CONF_MOWER_INHIBIT_ENTITY: "",
        },
        blocking=True,
    )
    await hass.async_block_till_done()

    # Now both pots dry below their species triggers: citrus (18% < 24%) and succulent (8% < 10%)
    hass.states.async_set("sensor.mini16_a_pot_03_vwc", "8.0")
    hass.states.async_set("sensor.mini16_a_pot_07_vwc", "18.0")
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    # Citrus pot_07 has higher priority (65 vs 35), so port 7 runs first with 1350 mL pushed!
    assert _state(hass, "number.mini16_a_port") == "7"
    assert _state(hass, "number.mini16_a_dose") == "1350"
    assert ("7", "1350") in dose_when_inlet_opened

    # Once pot_07 reaches 37% VWC, cam steps to succulent pot_03 (8% < 10% VWC) and pushes 80 mL!
    hass.states.async_set("sensor.mini16_a_pot_07_vwc", "37.0")
    coord = entry.runtime_data
    await coord.async_refresh()
    await hass.async_block_till_done()

    assert _state(hass, "number.mini16_a_port") == "3"
    assert _state(hass, "number.mini16_a_dose") == "80"
    assert ("3", "80") in dose_when_inlet_opened

    # Luba 3 finishes mowing front_lawn -> hold turns OFF -> front_lawn waters immediately!
    hass.states.async_set("binary_sensor.luba_3_front_lawn_hold", STATE_OFF)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert _state(hass, "switch.lawn_front_valve") == STATE_ON
    assert entry.runtime_data.data.zone_summaries["front_lawn"]["mower_inhibited"] is False
