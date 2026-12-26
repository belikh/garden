"""Tests for the Jupiter Garden config flow and options flow."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.jupiter_garden.const import (
    CONF_DESIGN_FLOW_LPM,
    CONF_DOSE_NUMBER_ENTITY,
    CONF_HUB_NAME,
    CONF_MASTER_VALVE_ENTITY,
    CONF_MAX_CONCURRENT_VALVES,
    CONF_MAX_FLOW_LPM,
    CONF_MIN_PRESSURE_KPA,
    CONF_PARENT_ZONE_ID,
    CONF_PLANT_PROFILE,
    CONF_SELECTOR_PORT,
    CONF_VALVE_ENTITY,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONES,
    DOMAIN,
)


async def test_user_config_flow_and_duplicate_abort(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    user_input = {
        CONF_HUB_NAME: "Jupiter Garden Mesh",
        CONF_MASTER_VALVE_ENTITY: "switch.pump_shed_root_master_trunk_valve",
        CONF_MAX_FLOW_LPM: 32.0,
        CONF_MIN_PRESSURE_KPA: 180.0,
        CONF_MAX_CONCURRENT_VALVES: 5,
    }
    result2 = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Jupiter Garden Mesh"
    assert result2["data"][CONF_ZONES] == []

    # Second flow with identical hub slug must abort
    dup = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=user_input
    )
    assert dup["type"] is FlowResultType.ABORT
    assert dup["reason"] == "already_configured"


async def test_options_flow_add_update_and_clear_zones(
    hass: HomeAssistant,
    sample_entry_data: dict[str, Any],
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Jupiter Garden Mesh",
        data={**sample_entry_data, CONF_ZONES: []},
        unique_id="jupiter_garden_mesh",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Step 1: Add a zone via options menu
    opt = await hass.config_entries.options.async_init(entry.entry_id)
    assert opt["type"] is FlowResultType.MENU

    opt_add = await hass.config_entries.options.async_configure(
        opt["flow_id"], {"next_step_id": "add_zone"}
    )
    assert opt_add["type"] is FlowResultType.FORM

    saved = await hass.config_entries.options.async_configure(
        opt_add["flow_id"],
        {
            CONF_ZONE_ID: "orchard_1",
            CONF_ZONE_NAME: "Citrus Orchard",
            CONF_VALVE_ENTITY: "switch.pit_orchard_valve",
            CONF_DESIGN_FLOW_LPM: 9.5,
        },
    )
    assert saved["type"] is FlowResultType.CREATE_ENTRY
    assert len(entry.options[CONF_ZONES]) == 1
    assert entry.options[CONF_ZONES][0][CONF_ZONE_ID] == "orchard_1"

    # Step 2: Edit hub flow envelope
    opt2 = await hass.config_entries.options.async_init(entry.entry_id)
    opt_hub = await hass.config_entries.options.async_configure(
        opt2["flow_id"], {"next_step_id": "hub_settings"}
    )
    saved_hub = await hass.config_entries.options.async_configure(
        opt_hub["flow_id"],
        {
            CONF_HUB_NAME: "Jupiter Garden Mesh",
            CONF_MAX_FLOW_LPM: 36.0,
            CONF_MIN_PRESSURE_KPA: 190.0,
            CONF_MAX_CONCURRENT_VALVES: 4,
        },
    )
    assert saved_hub["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_MAX_FLOW_LPM] == 36.0

    # Step 3: Bulk-register a 16-outlet Mini-16 planter submodule
    opt_mini_menu = await hass.config_entries.options.async_init(entry.entry_id)
    opt_mini_form = await hass.config_entries.options.async_configure(
        opt_mini_menu["flow_id"], {"next_step_id": "add_mini16_submodule"}
    )
    assert opt_mini_form["type"] is FlowResultType.FORM

    saved_mini = await hass.config_entries.options.async_configure(
        opt_mini_form["flow_id"],
        {
            "submodule_prefix": "verandah_1",
            "display_prefix": "Verandah Planters",
            "esphome_node_slug": "jup_garden_mini16_verandah_1",
            CONF_PARENT_ZONE_ID: "orchard_1",
            CONF_PLANT_PROFILE: "mediterranean_herb",
            CONF_DESIGN_FLOW_LPM: 1.2,
        },
    )
    assert saved_mini["type"] is FlowResultType.CREATE_ENTRY
    assert len(entry.options[CONF_ZONES]) == 17
    pot_01 = next(z for z in entry.options[CONF_ZONES] if z[CONF_ZONE_ID] == "verandah_1_pot_01")
    pot_16 = next(z for z in entry.options[CONF_ZONES] if z[CONF_ZONE_ID] == "verandah_1_pot_16")
    assert pot_01[CONF_SELECTOR_PORT] == 1
    assert pot_16[CONF_SELECTOR_PORT] == 16
    assert pot_01[CONF_PLANT_PROFILE] == "mediterranean_herb"
    assert pot_01[CONF_PARENT_ZONE_ID] == "orchard_1"
    assert (
        pot_16[CONF_DOSE_NUMBER_ENTITY]
        == "number.jup_garden_mini16_verandah_1_active_outlet_dose_override"
    )

    # Step 4: Clear zones
    opt3 = await hass.config_entries.options.async_init(entry.entry_id)
    cleared = await hass.config_entries.options.async_configure(
        opt3["flow_id"], {"next_step_id": "clear_zones"}
    )
    assert cleared["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_ZONES] == []
