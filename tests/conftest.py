"""Shared pytest fixtures for Jupiter Garden tests."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest

from custom_components.jupiter_garden.const import (
    CONF_HUB_NAME,
    CONF_MASTER_VALVE_ENTITY,
    CONF_MAX_CONCURRENT_VALVES,
    CONF_MAX_FLOW_LPM,
    CONF_MIN_PRESSURE_KPA,
    CONF_RAIN_INHIBIT_ENTITY,
    CONF_TRUNK_FLOW_ENTITY,
    CONF_TRUNK_PRESSURE_ENTITY,
    CONF_ZONES,
)
from custom_components.jupiter_garden.models import ZoneSpec


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: Any,
) -> Generator[None]:
    """Enable custom integrations discovered under custom_components/."""
    yield


@pytest.fixture
def sample_zone_dicts() -> list[dict[str, Any]]:
    """Return representative Toro pit & zone dictionaries."""
    return [
        {
            "zone_id": "lawn_1",
            "name": "Front Lawn East",
            "valve_entity_id": "switch.pit_lawn_1_zone_1_valve",
            "top_vwc_entity_id": "sensor.pit_lawn_1_soil_top_75mm_moisture",
            "bot_vwc_entity_id": "sensor.pit_lawn_1_soil_bottom_190mm_moisture",
            "wetting_cutoff_entity_id": "binary_sensor.pit_lawn_1_wetting_front_cutoff_reached",
            "subsurface_leak_entity_id": "binary_sensor.pit_lawn_1_subsurface_leak_alert",
            "mesh_link_entity_id": "binary_sensor.pit_lawn_1_802_11s_mesh_peer_link",
            "locate_button_entity_id": "button.pit_lawn_1_locate_pit_3_min_strobe",
            "design_flow_lpm": 14.0,
            "trigger_vwc_pct": 22.0,
            "target_vwc_pct": 30.0,
            "max_runtime_min": 35.0,
            "priority": 60,
            "x_m": 10.0,
            "y_m": 8.0,
            "is_foundation_perimeter": False,
        },
        {
            "zone_id": "lawn_2",
            "name": "Front Lawn West",
            "valve_entity_id": "switch.pit_lawn_1_zone_2_valve",
            "top_vwc_entity_id": "sensor.pit_lawn_2_soil_top_75mm_moisture",
            "bot_vwc_entity_id": "sensor.pit_lawn_2_soil_bottom_190mm_moisture",
            "mesh_link_entity_id": "binary_sensor.pit_lawn_1_802_11s_mesh_peer_link",
            "locate_button_entity_id": "button.pit_lawn_1_locate_pit_3_min_strobe",
            "design_flow_lpm": 13.0,
            "trigger_vwc_pct": 22.0,
            "target_vwc_pct": 30.0,
            "max_runtime_min": 35.0,
            "priority": 55,
            "x_m": 28.0,
            "y_m": 8.0,
            "is_foundation_perimeter": False,
        },
        {
            "zone_id": "bed_1",
            "name": "Driveway Garden Bed",
            "valve_entity_id": "switch.pit_garden_bed_1_zone_1_valve",
            "top_vwc_entity_id": "sensor.pit_garden_bed_1_soil_top_75mm_moisture",
            "bot_vwc_entity_id": "sensor.pit_garden_bed_1_soil_bottom_190mm_moisture",
            "mesh_link_entity_id": "binary_sensor.pit_garden_bed_1_802_11s_mesh_peer_link",
            "locate_button_entity_id": "button.pit_garden_bed_1_locate_pit_3_min_strobe",
            "design_flow_lpm": 8.0,
            "trigger_vwc_pct": 24.0,
            "target_vwc_pct": 32.0,
            "max_runtime_min": 45.0,
            "priority": 70,
            "x_m": 6.0,
            "y_m": 22.0,
            "is_foundation_perimeter": False,
        },
        {
            "zone_id": "foundation_north",
            "name": "House Slab North Perimeter",
            "valve_entity_id": "switch.pit_foundation_guard_zone_1_valve",
            "top_vwc_entity_id": "sensor.pit_foundation_north_top_75mm_moisture",
            "bot_vwc_entity_id": "sensor.pit_foundation_north_bottom_190mm_moisture",
            "mesh_link_entity_id": "binary_sensor.pit_foundation_guard_802_11s_mesh_peer_link",
            "locate_button_entity_id": "button.pit_foundation_guard_locate_pit_3_min_strobe",
            "design_flow_lpm": 3.0,
            "trigger_vwc_pct": 22.0,
            "target_vwc_pct": 28.0,
            "max_runtime_min": 20.0,
            "priority": 95,
            "x_m": 18.0,
            "y_m": 30.0,
            "is_foundation_perimeter": True,
        },
        {
            "zone_id": "foundation_south",
            "name": "House Slab South Perimeter",
            "valve_entity_id": "switch.pit_foundation_guard_zone_2_valve",
            "top_vwc_entity_id": "sensor.pit_foundation_south_top_75mm_moisture",
            "bot_vwc_entity_id": "sensor.pit_foundation_south_bottom_190mm_moisture",
            "mesh_link_entity_id": "binary_sensor.pit_foundation_guard_802_11s_mesh_peer_link",
            "locate_button_entity_id": "button.pit_foundation_guard_locate_pit_3_min_strobe",
            "design_flow_lpm": 3.0,
            "trigger_vwc_pct": 22.0,
            "target_vwc_pct": 28.0,
            "max_runtime_min": 20.0,
            "priority": 95,
            "x_m": 18.0,
            "y_m": 16.0,
            "is_foundation_perimeter": True,
        },
    ]


@pytest.fixture
def sample_zone_specs(sample_zone_dicts: list[dict[str, Any]]) -> list[ZoneSpec]:
    """Return parsed ZoneSpec fixtures."""
    return [ZoneSpec.from_dict(d) for d in sample_zone_dicts]


@pytest.fixture
def sample_entry_data(sample_zone_dicts: list[dict[str, Any]]) -> dict[str, Any]:
    """Return complete config entry data dictionary."""
    return {
        CONF_HUB_NAME: "Jupiter Garden Mesh",
        CONF_MASTER_VALVE_ENTITY: "switch.pump_shed_root_master_trunk_valve",
        CONF_TRUNK_FLOW_ENTITY: "sensor.pump_shed_root_trunk_flow_rate",
        CONF_TRUNK_PRESSURE_ENTITY: "sensor.pump_shed_root_trunk_line_pressure",
        CONF_RAIN_INHIBIT_ENTITY: "input_boolean.garden_rain_inhibit",
        CONF_MAX_FLOW_LPM: 32.0,
        CONF_MIN_PRESSURE_KPA: 180.0,
        CONF_MAX_CONCURRENT_VALVES: 5,
        CONF_ZONES: sample_zone_dicts,
    }
