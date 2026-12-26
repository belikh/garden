"""Config and options flows for Jupiter Garden Mesh & Hydraulic Control."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback

from .const import (
    CONF_BOT_VWC_ENTITY,
    CONF_CUTOFF_ENTITY,
    CONF_DESIGN_FLOW_LPM,
    CONF_DOSE_NUMBER_ENTITY,
    CONF_ENABLED,
    CONF_HUB_NAME,
    CONF_IS_FEEDER_ONLY,
    CONF_IS_FOUNDATION,
    CONF_LEAK_ENTITY,
    CONF_LOCATE_BUTTON_ENTITY,
    CONF_MASTER_VALVE_ENTITY,
    CONF_MAX_CONCURRENT_VALVES,
    CONF_MAX_FLOW_LPM,
    CONF_MAX_RUNTIME_MIN,
    CONF_MESH_ENTITY,
    CONF_MIN_PRESSURE_KPA,
    CONF_MOWER_INHIBIT_ENTITY,
    CONF_PARENT_ZONE_ID,
    CONF_PLANT_PROFILE,
    CONF_POT_VOLUME_LITRES,
    CONF_PRIORITY,
    CONF_RAIN_INHIBIT_ENTITY,
    CONF_SELECTOR_ENTITY,
    CONF_SELECTOR_PORT,
    CONF_TARGET_DOSE_ML,
    CONF_TARGET_VWC_PCT,
    CONF_TOP_VWC_ENTITY,
    CONF_TRIGGER_VWC_PCT,
    CONF_TRUNK_FLOW_ENTITY,
    CONF_TRUNK_PRESSURE_ENTITY,
    CONF_VALVE_ENTITY,
    CONF_X_M,
    CONF_Y_M,
    CONF_ZONE_ID,
    CONF_ZONE_NAME,
    CONF_ZONES,
    DEFAULT_HUB_NAME,
    DEFAULT_MAX_CONCURRENT_VALVES,
    DEFAULT_MAX_FLOW_LPM,
    DEFAULT_MIN_PRESSURE_KPA,
    DOMAIN,
    PLANT_PROFILES,
)


def _hub_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Build the hub hydraulic configuration schema."""
    return vol.Schema(
        {
            vol.Required(CONF_HUB_NAME, default=defaults.get(CONF_HUB_NAME, DEFAULT_HUB_NAME)): str,
            vol.Optional(
                CONF_MASTER_VALVE_ENTITY,
                default=defaults.get(CONF_MASTER_VALVE_ENTITY, ""),
            ): str,
            vol.Optional(
                CONF_TRUNK_FLOW_ENTITY,
                default=defaults.get(CONF_TRUNK_FLOW_ENTITY, ""),
            ): str,
            vol.Optional(
                CONF_TRUNK_PRESSURE_ENTITY,
                default=defaults.get(CONF_TRUNK_PRESSURE_ENTITY, ""),
            ): str,
            vol.Optional(
                CONF_RAIN_INHIBIT_ENTITY,
                default=defaults.get(CONF_RAIN_INHIBIT_ENTITY, ""),
            ): str,
            vol.Required(
                CONF_MAX_FLOW_LPM,
                default=defaults.get(CONF_MAX_FLOW_LPM, DEFAULT_MAX_FLOW_LPM),
            ): vol.All(vol.Coerce(float), vol.Range(min=2.0, max=200.0)),
            vol.Required(
                CONF_MIN_PRESSURE_KPA,
                default=defaults.get(CONF_MIN_PRESSURE_KPA, DEFAULT_MIN_PRESSURE_KPA),
            ): vol.All(vol.Coerce(float), vol.Range(min=50.0, max=800.0)),
            vol.Required(
                CONF_MAX_CONCURRENT_VALVES,
                default=defaults.get(CONF_MAX_CONCURRENT_VALVES, DEFAULT_MAX_CONCURRENT_VALVES),
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=16)),
        }
    )


def _zone_schema() -> vol.Schema:
    """Build the schema for adding a Toro pit / irrigated zone."""
    return vol.Schema(
        {
            vol.Required(CONF_ZONE_ID): str,
            vol.Required(CONF_ZONE_NAME): str,
            vol.Required(CONF_VALVE_ENTITY): str,
            vol.Optional(CONF_TOP_VWC_ENTITY, default=""): str,
            vol.Optional(CONF_BOT_VWC_ENTITY, default=""): str,
            vol.Optional(CONF_CUTOFF_ENTITY, default=""): str,
            vol.Optional(CONF_LEAK_ENTITY, default=""): str,
            vol.Optional(CONF_MESH_ENTITY, default=""): str,
            vol.Optional(CONF_LOCATE_BUTTON_ENTITY, default=""): str,
            vol.Required(CONF_DESIGN_FLOW_LPM, default=10.0): vol.All(
                vol.Coerce(float), vol.Range(min=0.5, max=120.0)
            ),
            vol.Required(CONF_TRIGGER_VWC_PCT, default=22.0): vol.All(
                vol.Coerce(float), vol.Range(min=5.0, max=55.0)
            ),
            vol.Required(CONF_TARGET_VWC_PCT, default=30.0): vol.All(
                vol.Coerce(float), vol.Range(min=8.0, max=60.0)
            ),
            vol.Required(CONF_MAX_RUNTIME_MIN, default=35.0): vol.All(
                vol.Coerce(float), vol.Range(min=1.0, max=180.0)
            ),
            vol.Required(CONF_PRIORITY, default=50): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=100)
            ),
            vol.Optional(CONF_X_M, default=0.0): vol.Coerce(float),
            vol.Optional(CONF_Y_M, default=0.0): vol.Coerce(float),
            vol.Optional(CONF_IS_FOUNDATION, default=False): bool,
            vol.Optional(CONF_PARENT_ZONE_ID, default=""): str,
            vol.Optional(CONF_IS_FEEDER_ONLY, default=False): bool,
            vol.Optional(CONF_SELECTOR_ENTITY, default=""): str,
            vol.Optional(CONF_SELECTOR_PORT, default=0): vol.All(
                vol.Coerce(int), vol.Range(min=0, max=16)
            ),
            vol.Optional(CONF_DOSE_NUMBER_ENTITY, default=""): str,
            vol.Optional(CONF_PLANT_PROFILE, default="custom"): vol.In(
                ["custom", *PLANT_PROFILES.keys()]
            ),
            vol.Optional(CONF_POT_VOLUME_LITRES, default=0.0): vol.All(
                vol.Coerce(float), vol.Range(min=0.0, max=500.0)
            ),
            vol.Optional(CONF_TARGET_DOSE_ML, default=0.0): vol.All(
                vol.Coerce(float), vol.Range(min=0.0, max=5000.0)
            ),
            vol.Optional(CONF_MOWER_INHIBIT_ENTITY, default=""): str,
            vol.Optional(CONF_ENABLED, default=True): bool,
        }
    )


def _mini16_submodule_schema() -> vol.Schema:
    """Build the schema for bulk-registering all 16 outlets of a Mini-16 planter submodule."""
    return vol.Schema(
        {
            vol.Required("submodule_prefix"): str,
            vol.Required("display_prefix"): str,
            vol.Required("esphome_node_slug"): str,
            vol.Optional(CONF_PARENT_ZONE_ID, default=""): str,
            vol.Optional(CONF_PLANT_PROFILE, default="flowering_shrub"): vol.In(
                list(PLANT_PROFILES.keys())
            ),
            vol.Required(CONF_DESIGN_FLOW_LPM, default=1.2): vol.All(
                vol.Coerce(float), vol.Range(min=0.1, max=10.0)
            ),
        }
    )


class JupiterGardenConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Jupiter Garden Mesh & Hydraulic Control."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> JupiterGardenOptionsFlow:
        """Return the options flow handler."""
        return JupiterGardenOptionsFlow(config_entry)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Create the initial hub configuration entry."""
        if user_input is not None:
            slug = user_input[CONF_HUB_NAME].strip().lower().replace(" ", "_")
            await self.async_set_unique_id(slug)
            self._abort_if_unique_id_configured()
            data = {**user_input, CONF_ZONES: user_input.get(CONF_ZONES, [])}
            return self.async_create_entry(title=user_input[CONF_HUB_NAME], data=data)

        return self.async_show_form(step_id="user", data_schema=_hub_schema({}))


class JupiterGardenOptionsFlow(OptionsFlow):
    """Manage zones and hydraulic envelope thresholds after setup."""

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialise options flow state."""
        self._entry = entry

    def _merged(self) -> dict[str, Any]:
        """Return merged entry data and options."""
        return {**self._entry.data, **self._entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Present options menu for hub parameters or zone registration."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["hub_settings", "add_zone", "add_mini16_submodule", "clear_zones"],
        )

    async def async_step_hub_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit pump flow envelope and master trunk sensor entities."""
        current = self._merged()
        if user_input is not None:
            updated = {**current, **user_input}
            return self.async_create_entry(title="", data=updated)
        return self.async_show_form(
            step_id="hub_settings",
            data_schema=_hub_schema(current),
        )

    async def async_step_add_zone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Register or replace an irrigated zone / Toro pit."""
        current = self._merged()
        if user_input is not None:
            record = dict(user_input)
            if record.get(CONF_PLANT_PROFILE, "custom") != "custom":
                for preset_key in (CONF_TRIGGER_VWC_PCT, CONF_TARGET_VWC_PCT, CONF_PRIORITY):
                    record.pop(preset_key, None)
            zones = [
                z
                for z in current.get(CONF_ZONES, [])
                if z.get(CONF_ZONE_ID) != record[CONF_ZONE_ID]
            ]
            zones.append(record)
            updated = {**current, CONF_ZONES: zones}
            return self.async_create_entry(title="", data=updated)
        return self.async_show_form(step_id="add_zone", data_schema=_zone_schema())

    async def async_step_add_mini16_submodule(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Bulk-register 16 individually configurable outlets for one Mini-16 submodule."""
        current = self._merged()
        if user_input is not None:
            prefix = str(user_input["submodule_prefix"]).strip().lower().replace(" ", "_")
            disp = str(user_input["display_prefix"]).strip()
            slug = str(user_input["esphome_node_slug"]).strip().lower().replace("-", "_")
            parent_id = str(user_input.get(CONF_PARENT_ZONE_ID, "")).strip()
            profile = str(user_input.get(CONF_PLANT_PROFILE, "flowering_shrub"))
            flow_lpm = float(user_input.get(CONF_DESIGN_FLOW_LPM, 1.2))

            new_ids = {f"{prefix}_pot_{port:02d}" for port in range(1, 17)}
            zones = [z for z in current.get(CONF_ZONES, []) if z.get(CONF_ZONE_ID) not in new_ids]
            for port in range(1, 17):
                zones.append(
                    {
                        CONF_ZONE_ID: f"{prefix}_pot_{port:02d}",
                        CONF_ZONE_NAME: f"{disp} Outlet {port:02d}",
                        CONF_VALVE_ENTITY: f"switch.{slug}_submodule_12v_ro_inlet_valve",
                        CONF_TOP_VWC_ENTITY: f"sensor.{slug}_pot_{port:02d}_moisture",
                        CONF_MESH_ENTITY: f"binary_sensor.{slug}_802_11s_mesh_peer_link",
                        CONF_LOCATE_BUTTON_ENTITY: f"button.{slug}_locate_pit_3_min_strobe",
                        CONF_DESIGN_FLOW_LPM: flow_lpm,
                        CONF_MAX_RUNTIME_MIN: 15.0,
                        CONF_PARENT_ZONE_ID: parent_id,
                        CONF_SELECTOR_ENTITY: f"number.{slug}_active_drip_port_0_parked_1_16_pot",
                        CONF_SELECTOR_PORT: port,
                        CONF_DOSE_NUMBER_ENTITY: f"number.{slug}_active_outlet_dose_override",
                        CONF_PLANT_PROFILE: profile,
                        CONF_ENABLED: profile != "disabled",
                    }
                )
            updated = {**current, CONF_ZONES: zones}
            return self.async_create_entry(title="", data=updated)
        return self.async_show_form(
            step_id="add_mini16_submodule",
            data_schema=_mini16_submodule_schema(),
        )

    async def async_step_clear_zones(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Clear registered zones so a fresh list can be added."""
        current = self._merged()
        updated = {**current, CONF_ZONES: []}
        return self.async_create_entry(title="", data=updated)
