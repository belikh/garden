"""Sensors for Jupiter Garden Mesh & Hydraulic Control."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfVolumeFlowRate
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import JupiterGardenConfigEntry
from .coordinator import JupiterGardenCoordinator
from .entity import JupiterGardenEntity
from .models import GardenSnapshot


@dataclass(frozen=True, kw_only=True)
class GardenSensorDescription(SensorEntityDescription):
    """Describe a Jupiter Garden sensor entity."""

    value_fn: Callable[[GardenSnapshot], float | int | None]
    attrs_fn: Callable[[GardenSnapshot], dict[str, Any]] | None = None


SENSORS: tuple[GardenSensorDescription, ...] = (
    GardenSensorDescription(
        key="active_batch_flow_lpm",
        name="Active Batch Flow Budget",
        native_unit_of_measurement=UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-pump",
        value_fn=lambda s: s.batch.expected_flow_lpm,
        attrs_fn=lambda s: {
            "active_zone_ids": list(s.batch.active_zone_ids),
            "queued_zone_ids": list(s.batch.queued_zone_ids),
            "zones": s.zone_summaries,
        },
    ),
    GardenSensorDescription(
        key="active_zones_count",
        name="Active Zones Count",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:pipe-valve",
        value_fn=lambda s: len(s.batch.active_zone_ids),
    ),
    GardenSensorDescription(
        key="queued_zones_count",
        name="Queued Thirsty Zones Count",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:playlist-clock",
        value_fn=lambda s: len(s.batch.queued_zone_ids),
    ),
    GardenSensorDescription(
        key="property_mean_top_75mm_vwc",
        name="Property Mean Top 75mm Moisture",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.moisture_field.mean_top_75mm_vwc,
    ),
    GardenSensorDescription(
        key="property_mean_bot_190mm_vwc",
        name="Property Mean Deep 190mm Moisture",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.moisture_field.mean_bot_190mm_vwc,
    ),
    GardenSensorDescription(
        key="property_driest_gap_vwc",
        name="Property Driest Estimated Gap Moisture",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.moisture_field.driest_estimated_vwc,
        attrs_fn=lambda s: {
            "sample_count": s.moisture_field.sample_count,
            "driest_xy_m": (
                list(s.moisture_field.driest_xy_m)
                if s.moisture_field.driest_xy_m is not None
                else None
            ),
            "wettest_estimated_vwc": s.moisture_field.wettest_estimated_vwc,
            "idw_grid_top_75mm_vwc": [list(row) for row in s.moisture_field.grid_top_vwc],
        },
    ),
    GardenSensorDescription(
        key="foundation_190mm_spread_vwc",
        name="Foundation 190mm Differential Spread",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:home-alert-outline",
        value_fn=lambda s: s.foundation.differential_spread_vwc,
        attrs_fn=lambda s: {
            "monitored_pit_count": s.foundation.monitored_pit_count,
            "min_190mm_vwc": s.foundation.min_190mm_vwc,
            "max_190mm_vwc": s.foundation.max_190mm_vwc,
            "mean_190mm_vwc": s.foundation.mean_190mm_vwc,
            "desiccated_zone_ids": list(s.foundation.desiccated_zone_ids),
            "oversaturated_zone_ids": list(s.foundation.oversaturated_zone_ids),
        },
    ),
    GardenSensorDescription(
        key="batch_flow_efficiency_pct",
        name="Active Flow vs Learned Target",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge",
        value_fn=lambda s: s.diagnostics.flow_efficiency_pct,
        attrs_fn=lambda s: {
            "trunk_flow_lpm": s.trunk_flow_lpm,
            "trunk_pressure_kpa": s.trunk_pressure_kpa,
            "expected_flow_lpm": s.batch.expected_flow_lpm,
            "zone_flow_profiles": {
                zid: {
                    "design_flow_lpm": info["design_flow_lpm"],
                    "learned_flow_lpm": info["learned_flow_lpm"],
                    "effective_flow_lpm": info["effective_flow_lpm"],
                    "learned_pressure_kpa": info["learned_pressure_kpa"],
                    "learned_samples": info["learned_samples"],
                }
                for zid, info in s.zone_summaries.items()
            },
        },
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: JupiterGardenConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Jupiter Garden sensor entities."""
    coord = entry.runtime_data
    async_add_entities(JupiterGardenSensor(coord, desc) for desc in SENSORS)


class JupiterGardenSensor(JupiterGardenEntity, SensorEntity):
    """Sensor entity backed by JupiterGardenCoordinator."""

    entity_description: GardenSensorDescription

    def __init__(
        self, coordinator: JupiterGardenCoordinator, description: GardenSensorDescription
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | int | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra diagnostic attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
