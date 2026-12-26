"""Data models for the Jupiter Garden Mesh & Hydraulic Control integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .const import PLANT_PROFILES


@dataclass(frozen=True)
class ZoneSpec:
    """Static hydraulic and soil moisture specification for one irrigated zone or Toro pit."""

    zone_id: str
    name: str
    valve_entity_id: str
    top_vwc_entity_id: str = ""
    bot_vwc_entity_id: str = ""
    wetting_cutoff_entity_id: str = ""
    subsurface_leak_entity_id: str = ""
    mesh_link_entity_id: str = ""
    locate_button_entity_id: str = ""
    design_flow_lpm: float = 10.0
    trigger_vwc_pct: float = 22.0
    target_vwc_pct: float = 30.0
    max_runtime_min: float = 35.0
    priority: int = 50
    x_m: float = 0.0
    y_m: float = 0.0
    is_foundation_perimeter: bool = False
    parent_zone_id: str = ""
    is_feeder_only: bool = False
    selector_number_entity_id: str = ""
    selector_port: int = 0
    dose_number_entity_id: str = ""
    plant_profile: str = "custom"
    pot_volume_litres: float = 0.0
    target_dose_ml: float = 0.0
    enabled: bool = True
    mower_inhibit_entity_id: str = ""

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ZoneSpec:
        """Build a ZoneSpec from storage, applying plant profile defaults when selected."""
        profile = str(raw.get("plant_profile", "custom"))
        preset = PLANT_PROFILES.get(profile)
        pot_vol_l = float(raw.get("pot_volume_litres", 0.0))

        if preset is not None:
            p_trig, p_targ, p_vol_frac, p_default_ml, p_prio = preset
            trig = float(raw["trigger_vwc_pct"]) if "trigger_vwc_pct" in raw else p_trig
            targ = float(raw["target_vwc_pct"]) if "target_vwc_pct" in raw else p_targ
            raw_dose = float(raw.get("target_dose_ml", 0.0))
            if raw_dose > 0.0:
                dose_ml = raw_dose
            elif pot_vol_l > 0.0 and p_vol_frac > 0.0:
                dose_ml = round(min(3000.0, max(30.0, pot_vol_l * 1000.0 * p_vol_frac)), 0)
            else:
                dose_ml = p_default_ml
            prio = int(raw["priority"]) if "priority" in raw else p_prio
            enabled = bool(raw.get("enabled", True)) and profile != "disabled"
        else:
            trig = float(raw.get("trigger_vwc_pct", 22.0))
            targ = float(raw.get("target_vwc_pct", 30.0))
            dose_ml = float(raw.get("target_dose_ml", 0.0))
            prio = int(raw.get("priority", 50))
            enabled = bool(raw.get("enabled", True))

        return cls(
            zone_id=str(raw["zone_id"]),
            name=str(raw["name"]),
            valve_entity_id=str(raw["valve_entity_id"]),
            top_vwc_entity_id=str(raw.get("top_vwc_entity_id", "")),
            bot_vwc_entity_id=str(raw.get("bot_vwc_entity_id", "")),
            wetting_cutoff_entity_id=str(raw.get("wetting_cutoff_entity_id", "")),
            subsurface_leak_entity_id=str(raw.get("subsurface_leak_entity_id", "")),
            mesh_link_entity_id=str(raw.get("mesh_link_entity_id", "")),
            locate_button_entity_id=str(raw.get("locate_button_entity_id", "")),
            design_flow_lpm=float(raw.get("design_flow_lpm", 10.0)),
            trigger_vwc_pct=trig,
            target_vwc_pct=targ,
            max_runtime_min=float(raw.get("max_runtime_min", 35.0)),
            priority=prio,
            x_m=float(raw.get("x_m", 0.0)),
            y_m=float(raw.get("y_m", 0.0)),
            is_foundation_perimeter=bool(raw.get("is_foundation_perimeter", False)),
            parent_zone_id=str(raw.get("parent_zone_id", "")),
            is_feeder_only=bool(raw.get("is_feeder_only", False)),
            selector_number_entity_id=str(raw.get("selector_number_entity_id", "")),
            selector_port=int(raw.get("selector_port", 0)),
            dose_number_entity_id=str(raw.get("dose_number_entity_id", "")),
            plant_profile=profile,
            pot_volume_litres=pot_vol_l,
            target_dose_ml=dose_ml,
            enabled=enabled,
            mower_inhibit_entity_id=str(raw.get("mower_inhibit_entity_id", "")),
        )


@dataclass
class ZoneLearnedFlow:
    """Auto-learned hydraulic signature for one zone from the single trunk sensor pair."""

    learned_flow_lpm: float | None = None
    learned_pressure_kpa: float | None = None
    sample_count: int = 0
    last_observed_flow_lpm: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialise learned hydraulic signature to storage."""
        return {
            "learned_flow_lpm": self.learned_flow_lpm,
            "learned_pressure_kpa": self.learned_pressure_kpa,
            "sample_count": self.sample_count,
            "last_observed_flow_lpm": self.last_observed_flow_lpm,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ZoneLearnedFlow:
        """Load learned hydraulic signature from storage."""
        flow = raw.get("learned_flow_lpm")
        press = raw.get("learned_pressure_kpa")
        last_obs = raw.get("last_observed_flow_lpm")
        return cls(
            learned_flow_lpm=float(flow) if flow is not None else None,
            learned_pressure_kpa=float(press) if press is not None else None,
            sample_count=int(raw.get("sample_count", 0)),
            last_observed_flow_lpm=float(last_obs) if last_obs is not None else None,
        )


@dataclass
class ZoneLiveState:
    """Live telemetry read from ESPHome entities for one Toro pit / zone."""

    spec: ZoneSpec
    valve_is_on: bool = False
    mesh_connected: bool | None = None
    mower_inhibited: bool = False
    top_75mm_vwc: float | None = None
    bot_190mm_vwc: float | None = None
    wetting_cutoff_reached: bool = False
    subsurface_leak_alert: bool = False
    active_seconds: float = 0.0
    start_bot_190mm_vwc: float | None = None
    learned_flow_lpm: float | None = None
    learned_pressure_kpa: float | None = None
    learned_samples: int = 0

    @property
    def effective_flow_lpm(self) -> float:
        """Return auto-learned flow when calibrated, otherwise design flow."""
        if self.learned_flow_lpm is not None and self.learned_samples > 0:
            return self.learned_flow_lpm
        return self.spec.design_flow_lpm


@dataclass(frozen=True)
class HydraulicBatchPlan:
    """Result of the pump-envelope multi-zone knapsack scheduler."""

    active_zone_ids: tuple[str, ...]
    queued_zone_ids: tuple[str, ...]
    cutoff_zone_ids: tuple[str, ...]
    zones_to_open: tuple[str, ...]
    zones_to_close: tuple[str, ...]
    expected_flow_lpm: float
    master_valve_open: bool
    selector_targets: tuple[tuple[str, int], ...] = ()
    dose_targets_ml: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class SafetyReport:
    """Hydraulic, dry-run, pressure-drop, and subsurface pipe-leak evaluation."""

    subsurface_leak_detected: bool
    trunk_idle_flow_leak: bool
    low_pressure_fault: bool
    dry_run_fault: bool
    over_flow_burst_fault: bool
    emergency_shutoff_required: bool
    fault_zone_ids: tuple[str, ...] = ()
    fault_reason: str = ""


@dataclass(frozen=True)
class FoundationReport:
    """AS 2870 reactive-clay slab-perimeter moisture balance evaluation."""

    monitored_pit_count: int
    min_190mm_vwc: float | None
    max_190mm_vwc: float | None
    mean_190mm_vwc: float | None
    differential_spread_vwc: float | None
    differential_movement_risk: bool
    desiccated_zone_ids: tuple[str, ...] = ()
    oversaturated_zone_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class MoistureFieldReport:
    """2D Inverse-Distance-Weighted (IDW) property moisture field estimate."""

    sample_count: int
    mean_top_75mm_vwc: float | None
    mean_bot_190mm_vwc: float | None
    driest_estimated_vwc: float | None
    driest_xy_m: tuple[float, float] | None
    wettest_estimated_vwc: float | None
    grid_top_vwc: tuple[tuple[float, ...], ...] = ()


@dataclass(frozen=True)
class EmitterDiagnosticReport:
    """Non-catastrophic clogged-emitter, dirty-filter, popped-nozzle, and weeping diagnostics."""

    clogged_emitter_warning: bool
    upstream_filter_restriction: bool
    nozzle_blowout_warning: bool
    weeping_valve_warning: bool
    flow_efficiency_pct: float | None
    suspect_clogged_zone_ids: tuple[str, ...] = ()
    suspect_blowout_zone_ids: tuple[str, ...] = ()
    diagnostic_reason: str = ""


@dataclass(frozen=True)
class GardenSnapshot:
    """Complete coordinator snapshot published to Home Assistant platforms."""

    auto_enabled: bool
    cycle_active: bool
    rain_inhibited: bool
    trunk_flow_lpm: float | None
    trunk_pressure_kpa: float | None
    batch: HydraulicBatchPlan
    safety: SafetyReport
    diagnostics: EmitterDiagnosticReport
    foundation: FoundationReport
    moisture_field: MoistureFieldReport
    latched_fault_reason: str = ""
    zone_summaries: dict[str, dict[str, Any]] = field(default_factory=dict)
