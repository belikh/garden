"""Unit tests for the pure-Python hydraulic, wetting-front, leak, foundation, and IDW engine."""

from __future__ import annotations

from custom_components.jupiter_garden.engine import (
    estimate_moisture_field_idw,
    evaluate_emitter_diagnostics,
    evaluate_foundation_stability,
    evaluate_hydraulic_safety,
    observe_zone_flow_signature,
    plan_hydraulic_batch,
)
from custom_components.jupiter_garden.models import ZoneLearnedFlow, ZoneLiveState, ZoneSpec


def test_knapsack_packs_within_32_lpm_and_queues_overflow(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}
    zones = [
        ZoneLiveState(
            spec=specs["bed_1"],
            mesh_connected=True,
            top_75mm_vwc=19.0,
            bot_190mm_vwc=24.0,
        ),
        ZoneLiveState(
            spec=specs["lawn_1"],
            mesh_connected=True,
            top_75mm_vwc=18.0,
            bot_190mm_vwc=23.0,
        ),
        ZoneLiveState(
            spec=specs["lawn_2"],
            mesh_connected=True,
            top_75mm_vwc=17.5,
            bot_190mm_vwc=23.0,
        ),
        ZoneLiveState(
            spec=specs["foundation_north"],
            mesh_connected=True,
            top_75mm_vwc=24.0,
            bot_190mm_vwc=19.5,
        ),
    ]

    plan = plan_hydraulic_batch(
        zones,
        schedule_enabled=True,
        max_flow_lpm=32.0,
        max_concurrent_valves=5,
    )

    # Priority order: foundation_north (3 L/min, prio 95) + bed_1 (8 L/min, prio 70)
    # + lawn_1 (14 L/min, prio 60) = 25.0 L/min <= 32.0 L/min.
    # lawn_2 (13 L/min) would push flow to 38.0 L/min, so it must queue.
    assert plan.active_zone_ids == ("foundation_north", "bed_1", "lawn_1")
    assert plan.queued_zone_ids == ("lawn_2",)
    assert plan.zones_to_open == ("foundation_north", "bed_1", "lawn_1")
    assert plan.expected_flow_lpm == 25.0
    assert plan.master_valve_open is True


def test_wetting_front_cutoff_on_75mm_target_or_190mm_deep_rise(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}
    zones = [
        # lawn_1 reached 30.2% >= 30.0% target at 75 mm -> shut off
        ZoneLiveState(
            spec=specs["lawn_1"],
            valve_is_on=True,
            mesh_connected=True,
            top_75mm_vwc=30.2,
            bot_190mm_vwc=24.0,
            start_bot_190mm_vwc=23.5,
            active_seconds=600.0,
        ),
        # bed_1 still 27.0% at 75 mm, but 190 mm rose +3.4% -> deep percolation cutoff
        ZoneLiveState(
            spec=specs["bed_1"],
            valve_is_on=True,
            mesh_connected=True,
            top_75mm_vwc=27.0,
            bot_190mm_vwc=27.4,
            start_bot_190mm_vwc=24.0,
            active_seconds=720.0,
        ),
        # lawn_2 was queued and thirsty -> should now open in freed flow budget
        ZoneLiveState(
            spec=specs["lawn_2"],
            valve_is_on=False,
            mesh_connected=True,
            top_75mm_vwc=18.0,
            bot_190mm_vwc=22.0,
        ),
    ]

    plan = plan_hydraulic_batch(zones, schedule_enabled=True, max_flow_lpm=32.0)

    assert set(plan.cutoff_zone_ids) == {"lawn_1", "bed_1"}
    assert set(plan.zones_to_close) == {"lawn_1", "bed_1"}
    assert plan.active_zone_ids == ("lawn_2",)
    assert plan.zones_to_open == ("lawn_2",)
    assert plan.expected_flow_lpm == 13.0


def test_mesh_disconnect_and_rain_inhibit_lockouts(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}
    zones = [
        # Disconnected 802.11s node must never open and must close if running
        ZoneLiveState(
            spec=specs["lawn_1"],
            valve_is_on=True,
            mesh_connected=False,
            top_75mm_vwc=15.0,
            bot_190mm_vwc=20.0,
        ),
        # Rain inhibit blocks normal garden zone
        ZoneLiveState(
            spec=specs["bed_1"],
            valve_is_on=False,
            mesh_connected=True,
            top_75mm_vwc=16.0,
            bot_190mm_vwc=20.0,
        ),
        # Foundation clay guard under house eaves still runs during rain inhibit if desiccated
        ZoneLiveState(
            spec=specs["foundation_north"],
            valve_is_on=False,
            mesh_connected=True,
            top_75mm_vwc=20.0,
            bot_190mm_vwc=19.0,
        ),
    ]

    plan = plan_hydraulic_batch(
        zones,
        schedule_enabled=True,
        rain_inhibit=True,
        max_flow_lpm=32.0,
    )

    assert plan.zones_to_close == ("lawn_1",)
    assert plan.active_zone_ids == ("foundation_north",)


def test_hydraulic_safety_detects_inverted_subsurface_leak_and_flow_faults(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}

    # Case 1: Idle zone has 190 mm = 41% while 75 mm = 23% (delta 18% >= 14%) -> buried pipe leak
    leak_zone = ZoneLiveState(
        spec=specs["lawn_1"],
        valve_is_on=False,
        top_75mm_vwc=23.0,
        bot_190mm_vwc=41.0,
    )
    report_leak = evaluate_hydraulic_safety(
        [leak_zone],
        master_valve_is_on=False,
        expected_flow_lpm=0.0,
        trunk_flow_lpm=0.0,
        trunk_pressure_kpa=320.0,
    )
    assert report_leak.subsurface_leak_detected is True
    assert report_leak.emergency_shutoff_required is True
    assert report_leak.fault_zone_ids == ("lawn_1",)

    # Case 2: Uncommanded trunk flow across 2 consecutive polls with all valves shut
    idle_zone = ZoneLiveState(
        spec=specs["lawn_1"],
        valve_is_on=False,
        top_75mm_vwc=25.0,
        bot_190mm_vwc=26.0,
    )
    report_idle_flow = evaluate_hydraulic_safety(
        [idle_zone],
        master_valve_is_on=False,
        expected_flow_lpm=0.0,
        trunk_flow_lpm=2.4,
        trunk_pressure_kpa=300.0,
        idle_flow_consecutive_polls=2,
    )
    assert report_idle_flow.trunk_idle_flow_leak is True
    assert report_idle_flow.emergency_shutoff_required is True

    # Case 3: Primed running zone experiences pressure collapse + burst over-flow
    running_zone = ZoneLiveState(
        spec=specs["lawn_1"],
        valve_is_on=True,
        active_seconds=45.0,
        top_75mm_vwc=20.0,
        bot_190mm_vwc=22.0,
    )
    report_burst = evaluate_hydraulic_safety(
        [running_zone],
        master_valve_is_on=True,
        expected_flow_lpm=14.0,
        trunk_flow_lpm=28.5,
        trunk_pressure_kpa=125.0,
        min_operating_pressure_kpa=180.0,
    )
    assert report_burst.low_pressure_fault is True
    assert report_burst.over_flow_burst_fault is True
    assert report_burst.emergency_shutoff_required is True

    # Case 4: Primed running zone experiences pump dry-run (< 0.8 L/min)
    report_dry = evaluate_hydraulic_safety(
        [running_zone],
        master_valve_is_on=True,
        expected_flow_lpm=14.0,
        trunk_flow_lpm=0.2,
        trunk_pressure_kpa=210.0,
    )
    assert report_dry.dry_run_fault is True
    assert report_dry.emergency_shutoff_required is True


def test_foundation_as2870_differential_spread_and_idw_field(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}
    zones = [
        ZoneLiveState(
            spec=specs["foundation_north"],
            top_75mm_vwc=19.0,
            bot_190mm_vwc=18.5,
        ),
        ZoneLiveState(
            spec=specs["foundation_south"],
            top_75mm_vwc=30.0,
            bot_190mm_vwc=31.0,
        ),
        ZoneLiveState(
            spec=specs["lawn_1"],
            top_75mm_vwc=16.0,
            bot_190mm_vwc=21.0,
        ),
        ZoneLiveState(
            spec=specs["lawn_2"],
            top_75mm_vwc=28.0,
            bot_190mm_vwc=27.0,
        ),
    ]

    foundation = evaluate_foundation_stability(
        zones,
        foundation_min_vwc=22.0,
        foundation_max_vwc=34.0,
        spread_alert_vwc=10.0,
    )
    assert foundation.monitored_pit_count == 2
    assert foundation.differential_spread_vwc == 12.5
    assert foundation.differential_movement_risk is True
    assert foundation.desiccated_zone_ids == ("foundation_north",)

    field = estimate_moisture_field_idw(zones, grid_cols=5, grid_rows=5)
    assert field.sample_count == 4
    assert field.mean_top_75mm_vwc == 23.2
    assert field.driest_estimated_vwc is not None
    assert field.wettest_estimated_vwc is not None
    assert field.driest_estimated_vwc < field.mean_top_75mm_vwc < field.wettest_estimated_vwc
    assert len(field.grid_top_vwc) == 5
    assert len(field.grid_top_vwc[0]) == 5


def test_single_sensor_flow_learning_solo_step_and_knapsack_repacking(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}
    design_map = {s.zone_id: s.design_flow_lpm for s in sample_zone_specs}
    learned: dict[str, ZoneLearnedFlow] = {}

    # 1. Solo settled run of bed_1 (design 8.0 L/min) actually draws 7.2 L/min @ 320 kPa
    updated = observe_zone_flow_signature(
        active_zone_ids=frozenset({"bed_1"}),
        design_flows_by_id=design_map,
        learned_by_id=learned,
        trunk_flow_lpm=7.2,
        trunk_pressure_kpa=320.0,
        settled=True,
    )
    assert updated == "bed_1"
    assert learned["bed_1"].learned_flow_lpm == 7.2
    assert learned["bed_1"].learned_pressure_kpa == 320.0

    # 2. lawn_1 (design 14.0 L/min) opens alongside bed_1; pressure shifts 320 -> 245 kPa,
    #    trunk reads 19.1 L/min. Q ~ sqrt(P) scales bed_1 to 7.2 * sqrt(245/320) = 6.30 L/min,
    #    attributing 19.1 - 6.30 = 12.80 L/min to lawn_1.
    updated_step = observe_zone_flow_signature(
        active_zone_ids=frozenset({"bed_1", "lawn_1"}),
        design_flows_by_id=design_map,
        learned_by_id=learned,
        trunk_flow_lpm=19.1,
        trunk_pressure_kpa=245.0,
        settled=True,
        prev_settled_zone_ids=frozenset({"bed_1"}),
        prev_settled_flow_lpm=7.2,
        prev_settled_pressure_kpa=320.0,
    )
    assert updated_step == "lawn_1"
    assert learned["lawn_1"].learned_flow_lpm == 12.8

    # 3. With learned flows (7.2 + 12.8 + 11.5 = 31.5 L/min <= 32.0 L/min),
    #    all three zones pack concurrently instead of queuing lawn_2 (8 + 14 + 13 = 35 L/min).
    zones = [
        ZoneLiveState(
            spec=specs["bed_1"],
            mesh_connected=True,
            top_75mm_vwc=18.0,
            learned_flow_lpm=7.2,
            learned_samples=1,
        ),
        ZoneLiveState(
            spec=specs["lawn_1"],
            mesh_connected=True,
            top_75mm_vwc=18.0,
            learned_flow_lpm=12.8,
            learned_samples=1,
        ),
        ZoneLiveState(
            spec=specs["lawn_2"],
            mesh_connected=True,
            top_75mm_vwc=18.0,
            learned_flow_lpm=11.5,
            learned_samples=1,
        ),
    ]
    plan = plan_hydraulic_batch(zones, schedule_enabled=True, max_flow_lpm=32.0)
    assert plan.active_zone_ids == ("bed_1", "lawn_1", "lawn_2")
    assert plan.queued_zone_ids == ()
    assert plan.expected_flow_lpm == 31.5


def test_emitter_diagnostics_clog_vs_filter_vs_blowout_vs_weeping(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}
    active_bed = ZoneLiveState(
        spec=specs["bed_1"],
        valve_is_on=True,
        active_seconds=60.0,
        learned_flow_lpm=8.0,
        learned_pressure_kpa=300.0,
        learned_samples=3,
    )

    # Downstream clogged emitters: flow drops to 4.8 L/min (60%) while pressure stays high (315 kPa)
    clog_rep = evaluate_emitter_diagnostics(
        [active_bed],
        master_valve_is_on=True,
        trunk_flow_lpm=4.8,
        trunk_pressure_kpa=315.0,
        settled=True,
    )
    assert clog_rep.clogged_emitter_warning is True
    assert clog_rep.upstream_filter_restriction is False
    assert clog_rep.suspect_clogged_zone_ids == ("bed_1",)
    assert clog_rep.flow_efficiency_pct == 60.0

    # Upstream dirty pump filter: flow drops to 4.8 L/min AND trunk pressure sags to 250 kPa
    filt_rep = evaluate_emitter_diagnostics(
        [active_bed],
        master_valve_is_on=True,
        trunk_flow_lpm=4.8,
        trunk_pressure_kpa=250.0,
        settled=True,
    )
    assert filt_rep.upstream_filter_restriction is True
    assert filt_rep.clogged_emitter_warning is False

    # Popped dripper / missing spray head: flow rises to 10.6 L/min (+2.6 L/min, 132.5%)
    blow_rep = evaluate_emitter_diagnostics(
        [active_bed],
        master_valve_is_on=True,
        trunk_flow_lpm=10.6,
        trunk_pressure_kpa=282.0,
        settled=True,
    )
    assert blow_rep.nozzle_blowout_warning is True
    assert blow_rep.suspect_blowout_zone_ids == ("bed_1",)

    # Closed-manifold static pressure decay (42 kPa drop with 0.0 L/min turbine reading)
    idle_bed = ZoneLiveState(spec=specs["bed_1"], valve_is_on=False)
    weep_rep = evaluate_emitter_diagnostics(
        [idle_bed],
        master_valve_is_on=False,
        trunk_flow_lpm=0.0,
        trunk_pressure_kpa=248.0,
        settled=False,
        static_closed_pressure_drop_kpa=42.0,
    )
    assert weep_rep.weeping_valve_warning is True


def test_mini16_submodule_parent_feeder_routing_and_selector_mutex() -> None:
    feeder_spec = ZoneSpec(
        zone_id="patio_feeder",
        name="Toro Pit Patio Feeder",
        valve_entity_id="switch.pit_patio_feeder_valve",
        design_flow_lpm=20.0,
        is_feeder_only=True,
    )
    pot_a3 = ZoneSpec(
        zone_id="mini_a_pot_03",
        name="Verandah Citrus Pot 3",
        valve_entity_id="switch.mini_a_inlet_valve",
        design_flow_lpm=1.2,
        trigger_vwc_pct=25.0,
        target_vwc_pct=38.0,
        priority=65,
        parent_zone_id="patio_feeder",
        selector_number_entity_id="number.mini_a_active_drip_port",
        selector_port=3,
    )
    pot_a7 = ZoneSpec(
        zone_id="mini_a_pot_07",
        name="Verandah Herb Pot 7",
        valve_entity_id="switch.mini_a_inlet_valve",
        design_flow_lpm=1.2,
        trigger_vwc_pct=25.0,
        target_vwc_pct=38.0,
        priority=65,
        parent_zone_id="patio_feeder",
        selector_number_entity_id="number.mini_a_active_drip_port",
        selector_port=7,
    )
    pot_b2 = ZoneSpec(
        zone_id="mini_b_pot_02",
        name="Deck Fern Pot 2",
        valve_entity_id="switch.mini_b_inlet_valve",
        design_flow_lpm=1.1,
        trigger_vwc_pct=25.0,
        target_vwc_pct=38.0,
        priority=60,
        parent_zone_id="patio_feeder",
        selector_number_entity_id="number.mini_b_active_drip_port",
        selector_port=2,
    )

    zones = [
        ZoneLiveState(spec=feeder_spec, mesh_connected=True),
        ZoneLiveState(spec=pot_a3, mesh_connected=True, top_75mm_vwc=16.0),
        ZoneLiveState(spec=pot_a7, mesh_connected=True, top_75mm_vwc=20.0),
        ZoneLiveState(spec=pot_b2, mesh_connected=True, top_75mm_vwc=18.0),
    ]

    plan = plan_hydraulic_batch(zones, schedule_enabled=True, max_flow_lpm=32.0)

    # Parent feeder opens automatically; Mini-A selects driest pot_a3 (Port 3) and queues pot_a7;
    # Mini-B runs pot_b2 (Port 2) in parallel! Flow = 1.2 + 1.1 = 2.3 L/min (no double-count).
    assert plan.active_zone_ids == ("patio_feeder", "mini_a_pot_03", "mini_b_pot_02")
    assert plan.queued_zone_ids == ("mini_a_pot_07",)
    assert plan.expected_flow_lpm == 2.3
    assert dict(plan.selector_targets) == {
        "number.mini_a_active_drip_port": 3,
        "number.mini_b_active_drip_port": 2,
    }

    # Once all pots under patio_feeder are satisfied, patio_feeder closes and selectors park at 0
    satisfied = [
        ZoneLiveState(spec=feeder_spec, valve_is_on=True, mesh_connected=True),
        ZoneLiveState(spec=pot_a3, valve_is_on=True, mesh_connected=True, top_75mm_vwc=39.0),
        ZoneLiveState(spec=pot_a7, valve_is_on=False, mesh_connected=True, top_75mm_vwc=36.0),
        ZoneLiveState(spec=pot_b2, valve_is_on=True, mesh_connected=True, top_75mm_vwc=40.0),
    ]
    done_plan = plan_hydraulic_batch(satisfied, schedule_enabled=True, max_flow_lpm=32.0)
    assert done_plan.active_zone_ids == ()
    assert set(done_plan.zones_to_close) == {"patio_feeder", "mini_a_pot_03", "mini_b_pot_02"}
    assert dict(done_plan.selector_targets) == {
        "number.mini_a_active_drip_port": 0,
        "number.mini_b_active_drip_port": 0,
    }


def test_per_outlet_plant_profiles_pot_volume_scaling_and_disabled_outlet() -> None:
    succulent = ZoneSpec.from_dict(
        {
            "zone_id": "verandah_pot_01",
            "name": "Agave Pot 01",
            "valve_entity_id": "switch.mini16_inlet",
            "selector_number_entity_id": "number.mini16_port",
            "selector_port": 1,
            "dose_number_entity_id": "number.mini16_dose",
            "plant_profile": "succulent_cactus",
            "design_flow_lpm": 1.2,
        }
    )
    assert succulent.trigger_vwc_pct == 10.0
    assert succulent.target_vwc_pct == 22.0
    assert succulent.target_dose_ml == 80.0
    assert succulent.priority == 35
    assert succulent.enabled is True

    veggie_20l = ZoneSpec.from_dict(
        {
            "zone_id": "verandah_pot_02",
            "name": "Basil Tub 02",
            "valve_entity_id": "switch.mini16_inlet",
            "selector_number_entity_id": "number.mini16_port",
            "selector_port": 2,
            "dose_number_entity_id": "number.mini16_dose",
            "plant_profile": "vegetable_soft_herb",
            "pot_volume_litres": 20.0,
            "design_flow_lpm": 1.2,
        }
    )
    assert veggie_20l.trigger_vwc_pct == 30.0
    assert veggie_20l.target_vwc_pct == 44.0
    assert veggie_20l.target_dose_ml == 2200.0
    assert veggie_20l.priority == 80

    disabled_pot = ZoneSpec.from_dict(
        {
            "zone_id": "verandah_pot_03",
            "name": "Spare Outlet 03",
            "valve_entity_id": "switch.mini16_inlet",
            "selector_number_entity_id": "number.mini16_port",
            "selector_port": 3,
            "dose_number_entity_id": "number.mini16_dose",
            "plant_profile": "disabled",
            "design_flow_lpm": 1.2,
        }
    )
    assert disabled_pot.enabled is False

    # At 18% VWC: succulent (trigger 10%) is happy, disabled outlet is skipped,
    # and veggie_20l (trigger 30%) opens with 2200 mL dose target.
    zones = [
        ZoneLiveState(spec=succulent, mesh_connected=True, top_75mm_vwc=18.0),
        ZoneLiveState(spec=veggie_20l, mesh_connected=True, top_75mm_vwc=18.0),
        ZoneLiveState(spec=disabled_pot, mesh_connected=True, top_75mm_vwc=5.0),
    ]
    plan = plan_hydraulic_batch(zones, schedule_enabled=True, max_flow_lpm=32.0)
    assert plan.active_zone_ids == ("verandah_pot_02",)
    assert dict(plan.selector_targets) == {"number.mini16_port": 2}
    assert dict(plan.dose_targets_ml) == {"number.mini16_dose": 2200.0}


def test_mower_inhibit_holds_lawn_dry_and_waters_after_mowing(
    sample_zone_specs: list[ZoneSpec],
) -> None:
    specs = {s.zone_id: s for s in sample_zone_specs}

    # Case 1: Dry lawn (16% VWC) held off while Luba 3 is mowing or scheduled; garden bed still runs
    mowing_zones = [
        ZoneLiveState(
            spec=specs["lawn_1"],
            valve_is_on=False,
            mesh_connected=True,
            mower_inhibited=True,
            top_75mm_vwc=16.0,
            bot_190mm_vwc=22.0,
        ),
        ZoneLiveState(
            spec=specs["bed_1"],
            valve_is_on=False,
            mesh_connected=True,
            mower_inhibited=False,
            top_75mm_vwc=18.0,
            bot_190mm_vwc=23.0,
        ),
    ]
    held_plan = plan_hydraulic_batch(mowing_zones, schedule_enabled=True, max_flow_lpm=32.0)
    assert held_plan.active_zone_ids == ("bed_1",)

    # Case 2: If lawn_1 was already running when Luba 3 starts mowing, it cuts off immediately
    running_when_mower_starts = [
        ZoneLiveState(
            spec=specs["lawn_1"],
            valve_is_on=True,
            mesh_connected=True,
            mower_inhibited=True,
            top_75mm_vwc=17.0,
            active_seconds=120.0,
        )
    ]
    cutoff_plan = plan_hydraulic_batch(
        running_when_mower_starts, schedule_enabled=True, max_flow_lpm=32.0
    )
    assert cutoff_plan.zones_to_close == ("lawn_1",)
    assert cutoff_plan.active_zone_ids == ()

    # Case 3: Once Luba 3 completes the area (mower_inhibited=False), lawn_1 waters immediately
    post_mow_zones = [
        ZoneLiveState(
            spec=specs["lawn_1"],
            valve_is_on=False,
            mesh_connected=True,
            mower_inhibited=False,
            top_75mm_vwc=16.0,
            bot_190mm_vwc=22.0,
        )
    ]
    water_plan = plan_hydraulic_batch(post_mow_zones, schedule_enabled=True, max_flow_lpm=32.0)
    assert water_plan.active_zone_ids == ("lawn_1",)
    assert water_plan.zones_to_open == ("lawn_1",)
