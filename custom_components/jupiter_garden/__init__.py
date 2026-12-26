"""The Jupiter Garden Mesh & Hydraulic Control integration."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall

from .const import (
    ATTR_ALL_FAULTED,
    ATTR_ZONE_ID,
    CONF_ENABLED,
    CONF_MOWER_INHIBIT_ENTITY,
    CONF_PLANT_PROFILE,
    CONF_POT_VOLUME_LITRES,
    CONF_TARGET_DOSE_ML,
    CONF_TARGET_VWC_PCT,
    CONF_TRIGGER_VWC_PCT,
    DOMAIN,
    PLANT_PROFILES,
    SERVICE_CONFIGURE_OUTLET,
    SERVICE_LOCATE_PIT,
    SERVICE_RESET_LEARNED_FLOWS,
    SERVICE_RUN_CYCLE,
    SERVICE_STOP_ALL,
)
from .coordinator import JupiterGardenCoordinator

type JupiterGardenConfigEntry = ConfigEntry[JupiterGardenCoordinator]

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.SWITCH,
]

LOCATE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ZONE_ID, default=""): str,
        vol.Optional(ATTR_ALL_FAULTED, default=False): bool,
    }
)

RESET_LEARNED_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_ZONE_ID, default=""): str,
    }
)

CONFIGURE_OUTLET_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ZONE_ID): str,
        vol.Optional(CONF_PLANT_PROFILE): vol.In(["custom", *PLANT_PROFILES.keys()]),
        vol.Optional(CONF_POT_VOLUME_LITRES): vol.All(
            vol.Coerce(float), vol.Range(min=0.0, max=500.0)
        ),
        vol.Optional(CONF_TARGET_DOSE_ML): vol.All(
            vol.Coerce(float), vol.Range(min=0.0, max=5000.0)
        ),
        vol.Optional(CONF_TRIGGER_VWC_PCT): vol.All(
            vol.Coerce(float), vol.Range(min=5.0, max=55.0)
        ),
        vol.Optional(CONF_TARGET_VWC_PCT): vol.All(vol.Coerce(float), vol.Range(min=8.0, max=60.0)),
        vol.Optional(CONF_MOWER_INHIBIT_ENTITY): str,
        vol.Optional(CONF_ENABLED): bool,
    }
)


def _iter_coordinators(hass: HomeAssistant) -> list[JupiterGardenCoordinator]:
    """Return active JupiterGardenCoordinator instances."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return [entry.runtime_data for entry in entries if hasattr(entry, "runtime_data")]


async def async_setup_entry(hass: HomeAssistant, entry: JupiterGardenConfigEntry) -> bool:
    """Set up Jupiter Garden from a config entry."""
    coordinator = JupiterGardenCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    if not hass.services.has_service(DOMAIN, SERVICE_RUN_CYCLE):

        async def _handle_run_cycle(_call: ServiceCall) -> None:
            for coord in _iter_coordinators(hass):
                await coord.async_run_cycle()

        async def _handle_stop_all(_call: ServiceCall) -> None:
            for coord in _iter_coordinators(hass):
                await coord.async_stop_all("Service jupiter_garden.stop_all called")

        async def _handle_locate_pit(call: ServiceCall) -> None:
            zone_id = str(call.data.get(ATTR_ZONE_ID, ""))
            all_faulted = bool(call.data.get(ATTR_ALL_FAULTED, False))
            for coord in _iter_coordinators(hass):
                await coord.async_locate_pit(zone_id, all_faulted=all_faulted)

        async def _handle_reset_learned(call: ServiceCall) -> None:
            zone_id = str(call.data.get(ATTR_ZONE_ID, ""))
            for coord in _iter_coordinators(hass):
                await coord.async_reset_learned_flows(zone_id)

        async def _handle_configure_outlet(call: ServiceCall) -> None:
            zone_id = str(call.data[ATTR_ZONE_ID])
            updates = dict(call.data)
            for coord in _iter_coordinators(hass):
                await coord.async_configure_outlet(zone_id, updates)

        hass.services.async_register(DOMAIN, SERVICE_RUN_CYCLE, _handle_run_cycle)
        hass.services.async_register(DOMAIN, SERVICE_STOP_ALL, _handle_stop_all)
        hass.services.async_register(
            DOMAIN, SERVICE_LOCATE_PIT, _handle_locate_pit, schema=LOCATE_SCHEMA
        )
        hass.services.async_register(
            DOMAIN,
            SERVICE_RESET_LEARNED_FLOWS,
            _handle_reset_learned,
            schema=RESET_LEARNED_SCHEMA,
        )
        hass.services.async_register(
            DOMAIN,
            SERVICE_CONFIGURE_OUTLET,
            _handle_configure_outlet,
            schema=CONFIGURE_OUTLET_SCHEMA,
        )

    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: JupiterGardenConfigEntry) -> bool:
    """Unload a Jupiter Garden config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and not hass.config_entries.async_loaded_entries(DOMAIN):
        for srv in (
            SERVICE_RUN_CYCLE,
            SERVICE_STOP_ALL,
            SERVICE_LOCATE_PIT,
            SERVICE_RESET_LEARNED_FLOWS,
            SERVICE_CONFIGURE_OUTLET,
        ):
            if hass.services.has_service(DOMAIN, srv):
                hass.services.async_remove(DOMAIN, srv)
    return unloaded


async def _async_reload_entry(hass: HomeAssistant, entry: JupiterGardenConfigEntry) -> None:
    """Reload the config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
