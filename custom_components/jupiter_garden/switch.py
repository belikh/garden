"""Master automatic irrigation enable switch for Jupiter Garden."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import JupiterGardenConfigEntry
from .coordinator import JupiterGardenCoordinator
from .entity import JupiterGardenEntity


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: JupiterGardenConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the automatic demand irrigation switch."""
    async_add_entities([JupiterGardenAutoSwitch(entry.runtime_data)])


class JupiterGardenAutoSwitch(JupiterGardenEntity, SwitchEntity):
    """Switch enabling or pausing closed-loop demand irrigation."""

    _attr_name = "Automatic Demand Irrigation"
    _attr_icon = "mdi:sprinkler-variant"

    def __init__(self, coordinator: JupiterGardenCoordinator) -> None:
        """Initialise the automatic demand irrigation switch."""
        super().__init__(coordinator, "automatic_demand_irrigation")

    @property
    def is_on(self) -> bool:
        """Return True when automatic demand irrigation is enabled."""
        return self.coordinator.data.auto_enabled

    async def async_turn_on(self, **_kwargs: Any) -> None:
        """Enable automatic demand irrigation and clear latched faults."""
        await self.coordinator.async_set_auto_enabled(True)

    async def async_turn_off(self, **_kwargs: Any) -> None:
        """Pause automatic demand irrigation and close active valves."""
        await self.coordinator.async_set_auto_enabled(False)
