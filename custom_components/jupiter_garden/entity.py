"""Base entity for the Jupiter Garden Mesh & Hydraulic Control integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import JupiterGardenCoordinator


class JupiterGardenEntity(CoordinatorEntity[JupiterGardenCoordinator]):
    """Base entity attached to the Jupiter Garden hydraulic controller device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: JupiterGardenCoordinator, key: str) -> None:
        """Initialise the base entity."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=coordinator.hub_name,
            manufacturer="Jupiter Belic (jupiter.au)",
            model="JUP-GARDEN-NODE-S3 802.11s Hydraulic Controller",
            entry_type=DeviceEntryType.SERVICE,
        )
