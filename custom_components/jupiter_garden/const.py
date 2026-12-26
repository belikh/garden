"""Constants for the Jupiter Garden Mesh & Hydraulic Control integration."""

from __future__ import annotations

DOMAIN = "jupiter_garden"

CONF_HUB_NAME = "hub_name"
CONF_MASTER_VALVE_ENTITY = "master_valve_entity_id"
CONF_TRUNK_FLOW_ENTITY = "trunk_flow_entity_id"
CONF_TRUNK_PRESSURE_ENTITY = "trunk_pressure_entity_id"
CONF_RAIN_INHIBIT_ENTITY = "rain_inhibit_entity_id"
CONF_MAX_FLOW_LPM = "max_concurrent_flow_lpm"
CONF_MIN_PRESSURE_KPA = "min_operating_pressure_kpa"
CONF_MAX_CONCURRENT_VALVES = "max_concurrent_valves"
CONF_FOUNDATION_MIN_VWC = "foundation_min_vwc_pct"
CONF_FOUNDATION_MAX_VWC = "foundation_max_vwc_pct"
CONF_FOUNDATION_SPREAD_ALERT_VWC = "foundation_spread_alert_vwc_pct"
CONF_ZONES = "zones"

CONF_ZONE_ID = "zone_id"
CONF_ZONE_NAME = "name"
CONF_VALVE_ENTITY = "valve_entity_id"
CONF_TOP_VWC_ENTITY = "top_vwc_entity_id"
CONF_BOT_VWC_ENTITY = "bot_vwc_entity_id"
CONF_CUTOFF_ENTITY = "wetting_cutoff_entity_id"
CONF_LEAK_ENTITY = "subsurface_leak_entity_id"
CONF_MESH_ENTITY = "mesh_link_entity_id"
CONF_LOCATE_BUTTON_ENTITY = "locate_button_entity_id"
CONF_DESIGN_FLOW_LPM = "design_flow_lpm"
CONF_TRIGGER_VWC_PCT = "trigger_vwc_pct"
CONF_TARGET_VWC_PCT = "target_vwc_pct"
CONF_MAX_RUNTIME_MIN = "max_runtime_min"
CONF_PRIORITY = "priority"
CONF_X_M = "x_m"
CONF_Y_M = "y_m"
CONF_IS_FOUNDATION = "is_foundation_perimeter"
CONF_PARENT_ZONE_ID = "parent_zone_id"
CONF_IS_FEEDER_ONLY = "is_feeder_only"
CONF_SELECTOR_ENTITY = "selector_number_entity_id"
CONF_SELECTOR_PORT = "selector_port"
CONF_DOSE_NUMBER_ENTITY = "dose_number_entity_id"
CONF_PLANT_PROFILE = "plant_profile"
CONF_POT_VOLUME_LITRES = "pot_volume_litres"
CONF_TARGET_DOSE_ML = "target_dose_ml"
CONF_ENABLED = "enabled"
CONF_MOWER_INHIBIT_ENTITY = "mower_inhibit_entity_id"

# Plant profiles: slug -> (trigger_vwc, target_vwc, dose_vol_frac, default_dose_ml, priority)
PLANT_PROFILES: dict[str, tuple[float, float, float, float, int]] = {
    "disabled": (0.0, 0.0, 0.0, 0.0, 1),
    "succulent_cactus": (10.0, 22.0, 0.04, 80.0, 35),
    "mediterranean_herb": (16.0, 28.0, 0.06, 150.0, 45),
    "native_planter": (18.0, 30.0, 0.07, 220.0, 50),
    "turf_lawn": (20.0, 30.0, 0.0, 0.0, 55),
    "flowering_shrub": (22.0, 34.0, 0.08, 320.0, 60),
    "citrus_fruiting": (24.0, 36.0, 0.09, 500.0, 65),
    "tropical_foliage": (28.0, 42.0, 0.10, 400.0, 70),
    "vegetable_soft_herb": (30.0, 44.0, 0.11, 550.0, 80),
    "fern_moisture_loving": (34.0, 48.0, 0.10, 300.0, 85),
}

DEFAULT_HUB_NAME = "Jupiter Garden Mesh"
DEFAULT_MAX_FLOW_LPM = 32.0
DEFAULT_MIN_PRESSURE_KPA = 180.0
DEFAULT_MAX_CONCURRENT_VALVES = 5
DEFAULT_IDLE_FLOW_LEAK_LPM = 1.5
DEFAULT_FOUNDATION_MIN_VWC = 22.0
DEFAULT_FOUNDATION_MAX_VWC = 34.0
DEFAULT_FOUNDATION_SPREAD_ALERT_VWC = 10.0
DEFAULT_DEEP_PERCOLATION_DELTA_VWC = 3.0
DEFAULT_PRIMING_GRACE_SEC = 30.0
DEFAULT_SCAN_INTERVAL_SEC = 10
DEFAULT_FLOW_EMA_ALPHA = 0.30
DEFAULT_CLOG_FLOW_RATIO = 0.72
DEFAULT_BLOWOUT_FLOW_RATIO = 1.25
DEFAULT_STATIC_DECAY_ALERT_KPA = 35.0

STORAGE_VERSION = 1
STORAGE_KEY_PREFIX = "jupiter_garden_learned"

SERVICE_RUN_CYCLE = "run_irrigation_cycle"
SERVICE_STOP_ALL = "stop_all"
SERVICE_LOCATE_PIT = "locate_pit"
SERVICE_RESET_LEARNED_FLOWS = "reset_learned_flows"
SERVICE_CONFIGURE_OUTLET = "configure_outlet"

ATTR_ZONE_ID = "zone_id"
ATTR_ALL_FAULTED = "all_faulted"

EVENT_GARDEN_FAULT = "jupiter_garden_fault"
