"""DataUpdateCoordinator and closed-loop actuator loop for Jupiter Garden."""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CONF_FOUNDATION_MAX_VWC,
    CONF_FOUNDATION_MIN_VWC,
    CONF_FOUNDATION_SPREAD_ALERT_VWC,
    CONF_HUB_NAME,
    CONF_MASTER_VALVE_ENTITY,
    CONF_MAX_CONCURRENT_VALVES,
    CONF_MAX_FLOW_LPM,
    CONF_MIN_PRESSURE_KPA,
    CONF_RAIN_INHIBIT_ENTITY,
    CONF_TRUNK_FLOW_ENTITY,
    CONF_TRUNK_PRESSURE_ENTITY,
    CONF_ZONES,
    DEFAULT_FOUNDATION_MAX_VWC,
    DEFAULT_FOUNDATION_MIN_VWC,
    DEFAULT_FOUNDATION_SPREAD_ALERT_VWC,
    DEFAULT_HUB_NAME,
    DEFAULT_MAX_CONCURRENT_VALVES,
    DEFAULT_MAX_FLOW_LPM,
    DEFAULT_MIN_PRESSURE_KPA,
    DEFAULT_PRIMING_GRACE_SEC,
    DEFAULT_SCAN_INTERVAL_SEC,
    DOMAIN,
    EVENT_GARDEN_FAULT,
    STORAGE_KEY_PREFIX,
    STORAGE_VERSION,
)
from .engine import (
    estimate_moisture_field_idw,
    evaluate_emitter_diagnostics,
    evaluate_foundation_stability,
    evaluate_hydraulic_safety,
    observe_zone_flow_signature,
    plan_hydraulic_batch,
)
from .models import (
    GardenSnapshot,
    HydraulicBatchPlan,
    ZoneLearnedFlow,
    ZoneLiveState,
    ZoneSpec,
)

_LOGGER = logging.getLogger(__name__)


def _read_float(hass: HomeAssistant, entity_id: str) -> float | None:
    """Read a numeric state safely from Home Assistant."""
    if not entity_id:
        return None
    st = hass.states.get(entity_id)
    if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    try:
        return float(st.state)
    except ValueError:
        return None


def _read_bool(hass: HomeAssistant, entity_id: str) -> bool | None:
    """Read a binary/switch state safely from Home Assistant."""
    if not entity_id:
        return None
    st = hass.states.get(entity_id)
    if st is None or st.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
        return None
    return st.state == STATE_ON


class JupiterGardenCoordinator(DataUpdateCoordinator[GardenSnapshot]):
    """Closed-loop hydraulic, soil wetting-front, and foundation guard coordinator."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise the coordinator."""
        merged = {**entry.data, **entry.options}
        self.hub_name: str = str(merged.get(CONF_HUB_NAME, DEFAULT_HUB_NAME))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL_SEC),
        )
        self.auto_enabled: bool = True
        self.manual_cycle_requested: bool = False
        self.latched_fault_reason: str = ""
        self._idle_flow_polls: int = 0
        self._zone_opened_monotonic: dict[str, float] = {}
        self._zone_start_bot_vwc: dict[str, float | None] = {}
        self._store: Store[dict[str, dict[str, Any]]] = Store(
            hass, STORAGE_VERSION, f"{STORAGE_KEY_PREFIX}.{entry.entry_id}"
        )
        self._store_loaded: bool = False
        self.learned_flows: dict[str, ZoneLearnedFlow] = {}
        self._prev_open_ids: frozenset[str] = frozenset()
        self._last_close_monotonic: float = -1000.0
        self._prev_settled_ids: frozenset[str] | None = None
        self._prev_settled_flow: float | None = None
        self._prev_settled_pressure: float | None = None
        self._last_learned_regime: tuple[frozenset[str], float] | None = None
        self._closed_peak_pressure_kpa: float | None = None

    def _cfg(self) -> dict[str, Any]:
        """Return merged entry data and options."""
        return {**self.config_entry.data, **self.config_entry.options}

    def zone_specs(self) -> list[ZoneSpec]:
        """Return configured ZoneSpec objects."""
        raw_zones = self._cfg().get(CONF_ZONES, [])
        return [ZoneSpec.from_dict(item) for item in raw_zones]

    async def async_set_auto_enabled(self, enabled: bool) -> None:
        """Enable or disable automatic demand irrigation."""
        self.auto_enabled = enabled
        if enabled:
            self.latched_fault_reason = ""
        else:
            self.manual_cycle_requested = False
            await self.async_stop_all("Automatic demand irrigation disabled")
            return
        await self.async_refresh()

    async def async_run_cycle(self) -> None:
        """Clear any latched fault and trigger a demand-driven hydraulic batch cycle."""
        self.latched_fault_reason = ""
        self.manual_cycle_requested = True
        await self.async_refresh()

    async def async_stop_all(self, reason: str = "Manual stop requested") -> None:
        """Immediately pause automatic scheduling and close all zone + master valves."""
        self.auto_enabled = False
        self.manual_cycle_requested = False
        cfg = self._cfg()
        parked_selectors: set[str] = set()
        for spec in self.zone_specs():
            await self._async_set_switch(spec.valve_entity_id, turn_on=False)
            if (
                spec.selector_number_entity_id
                and spec.selector_number_entity_id not in parked_selectors
            ):
                await self._async_set_selector_port(spec.selector_number_entity_id, 0)
                parked_selectors.add(spec.selector_number_entity_id)
            self._zone_opened_monotonic.pop(spec.zone_id, None)
            self._zone_start_bot_vwc.pop(spec.zone_id, None)

        master_id = str(cfg.get(CONF_MASTER_VALVE_ENTITY, ""))
        if master_id:
            await self._async_set_switch(master_id, turn_on=False)

        _LOGGER.info("Jupiter Garden stopped all valves: %s", reason)
        await self.async_refresh()

    async def _async_ensure_learned_loaded(self) -> None:
        """Load persisted zone flow signatures once from Home Assistant storage."""
        if self._store_loaded:
            return
        raw = await self._store.async_load()
        if isinstance(raw, dict):
            for zid, payload in raw.items():
                if isinstance(payload, dict):
                    self.learned_flows[str(zid)] = ZoneLearnedFlow.from_dict(payload)
        self._store_loaded = True

    async def _async_save_learned(self) -> None:
        """Persist learned zone flow signatures to Home Assistant storage."""
        await self._store.async_save(
            {zid: rec.to_dict() for zid, rec in self.learned_flows.items()}
        )

    async def async_reset_learned_flows(self, zone_id: str = "") -> None:
        """Clear learned flow/pressure baselines for one zone or all zones."""
        await self._async_ensure_learned_loaded()
        if zone_id:
            self.learned_flows.pop(zone_id, None)
        else:
            self.learned_flows.clear()
        self._prev_settled_ids = None
        self._prev_settled_flow = None
        self._prev_settled_pressure = None
        self._last_learned_regime = None
        await self._async_save_learned()
        await self.async_refresh()

    async def async_configure_outlet(self, zone_id: str, updates: dict[str, Any]) -> bool:
        """Update plant profile, pot volume, dose mL, VWC thresholds, or mower inhibit."""
        current = self._cfg()
        raw_zones = [dict(item) for item in current.get(CONF_ZONES, [])]
        matched = False
        for item in raw_zones:
            if str(item.get("zone_id", "")) == zone_id:
                new_profile = updates.get("plant_profile")
                if new_profile is not None and new_profile != "custom":
                    for reset_key in (
                        "trigger_vwc_pct",
                        "target_vwc_pct",
                        "target_dose_ml",
                        "priority",
                    ):
                        if reset_key not in updates:
                            item.pop(reset_key, None)
                for key, val in updates.items():
                    if key != "zone_id" and val is not None:
                        item[key] = val
                matched = True
                break
        if not matched:
            return False
        new_options = {**self.config_entry.options, CONF_ZONES: raw_zones}
        self.hass.config_entries.async_update_entry(self.config_entry, options=new_options)
        return True

    async def async_locate_pit(self, zone_id: str = "", *, all_faulted: bool = False) -> list[str]:
        """Press the upward CapBeaconLens 3-minute strobe button on target pit(s)."""
        specs_by_id = {s.zone_id: s for s in self.zone_specs()}
        targets: list[ZoneSpec] = []
        if all_faulted and self.data is not None:
            suspect_ids = dict.fromkeys(
                (
                    *self.data.safety.fault_zone_ids,
                    *self.data.diagnostics.suspect_clogged_zone_ids,
                    *self.data.diagnostics.suspect_blowout_zone_ids,
                )
            )
            for fid in suspect_ids:
                if fid in specs_by_id:
                    targets.append(specs_by_id[fid])
        elif zone_id and zone_id in specs_by_id:
            targets.append(specs_by_id[zone_id])

        triggered: list[str] = []
        for spec in targets:
            if spec.locate_button_entity_id and self.hass.services.has_service("button", "press"):
                await self.hass.services.async_call(
                    "button",
                    "press",
                    {"entity_id": spec.locate_button_entity_id},
                    blocking=True,
                )
                triggered.append(spec.zone_id)
        return triggered

    async def _async_set_switch(self, entity_id: str, *, turn_on: bool) -> None:
        """Turn a switch entity on or off when its current state differs."""
        if not entity_id:
            return
        current = _read_bool(self.hass, entity_id)
        if current is turn_on:
            return
        service = "turn_on" if turn_on else "turn_off"
        if self.hass.services.has_service("switch", service):
            await self.hass.services.async_call(
                "switch",
                service,
                {"entity_id": entity_id},
                blocking=True,
            )

    async def _async_set_selector_port(self, entity_id: str, port: int) -> None:
        """Index a Mini-16 pinch-cam selector number entity when its target port differs."""
        await self._async_set_number(entity_id, float(port))

    async def _async_set_number(self, entity_id: str, value: float) -> None:
        """Set a Home Assistant number entity when its value differs."""
        if not entity_id:
            return
        cur_val = _read_float(self.hass, entity_id)
        if cur_val is not None and abs(cur_val - value) < 0.05:
            return
        if self.hass.services.has_service("number", "set_value"):
            await self.hass.services.async_call(
                "number",
                "set_value",
                {"entity_id": entity_id, "value": value},
                blocking=True,
            )

    def _collect_live_zones(self, now_mono: float) -> list[ZoneLiveState]:
        """Read current Home Assistant entity states for every configured zone and Mini-16 pot."""
        live_list: list[ZoneLiveState] = []
        for spec in self.zone_specs():
            switch_on = bool(_read_bool(self.hass, spec.valve_entity_id))
            if spec.selector_number_entity_id and spec.selector_port > 0:
                sel_val = _read_float(self.hass, spec.selector_number_entity_id)
                port_matches = sel_val is not None and int(round(sel_val)) == spec.selector_port
                is_on = switch_on and port_matches
            else:
                is_on = switch_on
            bot_vwc = _read_float(self.hass, spec.bot_vwc_entity_id)
            if is_on:
                if spec.zone_id not in self._zone_opened_monotonic:
                    self._zone_opened_monotonic[spec.zone_id] = now_mono
                    self._zone_start_bot_vwc[spec.zone_id] = bot_vwc
                active_sec = max(0.0, now_mono - self._zone_opened_monotonic[spec.zone_id])
                start_bot = self._zone_start_bot_vwc.get(spec.zone_id)
            else:
                self._zone_opened_monotonic.pop(spec.zone_id, None)
                self._zone_start_bot_vwc.pop(spec.zone_id, None)
                active_sec = 0.0
                start_bot = None

            learned = self.learned_flows.get(spec.zone_id)
            live_list.append(
                ZoneLiveState(
                    spec=spec,
                    valve_is_on=is_on,
                    mesh_connected=_read_bool(self.hass, spec.mesh_link_entity_id),
                    mower_inhibited=bool(_read_bool(self.hass, spec.mower_inhibit_entity_id)),
                    top_75mm_vwc=_read_float(self.hass, spec.top_vwc_entity_id),
                    bot_190mm_vwc=bot_vwc,
                    wetting_cutoff_reached=bool(
                        _read_bool(self.hass, spec.wetting_cutoff_entity_id)
                    ),
                    subsurface_leak_alert=bool(
                        _read_bool(self.hass, spec.subsurface_leak_entity_id)
                    ),
                    active_seconds=active_sec,
                    start_bot_190mm_vwc=start_bot,
                    learned_flow_lpm=learned.learned_flow_lpm if learned else None,
                    learned_pressure_kpa=learned.learned_pressure_kpa if learned else None,
                    learned_samples=learned.sample_count if learned else 0,
                )
            )
        return live_list

    async def _async_update_data(self) -> GardenSnapshot:
        """Evaluate hydraulic safety, flow learning, clog diagnostics, foundation, and batching."""
        await self._async_ensure_learned_loaded()
        cfg = self._cfg()
        now_mono = time.monotonic()
        live_zones = self._collect_live_zones(now_mono)

        current_open_ids = frozenset(z.spec.zone_id for z in live_zones if z.valve_is_on)
        if self._prev_open_ids - current_open_ids:
            self._last_close_monotonic = now_mono
        self._prev_open_ids = current_open_ids

        master_entity = str(cfg.get(CONF_MASTER_VALVE_ENTITY, ""))
        master_on = bool(_read_bool(self.hass, master_entity))
        trunk_flow = _read_float(self.hass, str(cfg.get(CONF_TRUNK_FLOW_ENTITY, "")))
        trunk_pressure = _read_float(self.hass, str(cfg.get(CONF_TRUNK_PRESSURE_ENTITY, "")))
        rain_inhibit = bool(_read_bool(self.hass, str(cfg.get(CONF_RAIN_INHIBIT_ENTITY, ""))))

        max_flow = float(cfg.get(CONF_MAX_FLOW_LPM, DEFAULT_MAX_FLOW_LPM))
        min_pressure = float(cfg.get(CONF_MIN_PRESSURE_KPA, DEFAULT_MIN_PRESSURE_KPA))
        max_valves = int(cfg.get(CONF_MAX_CONCURRENT_VALVES, DEFAULT_MAX_CONCURRENT_VALVES))
        f_min = float(cfg.get(CONF_FOUNDATION_MIN_VWC, DEFAULT_FOUNDATION_MIN_VWC))
        f_max = float(cfg.get(CONF_FOUNDATION_MAX_VWC, DEFAULT_FOUNDATION_MAX_VWC))
        f_spread = float(
            cfg.get(CONF_FOUNDATION_SPREAD_ALERT_VWC, DEFAULT_FOUNDATION_SPREAD_ALERT_VWC)
        )

        any_zone_on = bool(current_open_ids)
        if not any_zone_on and not master_on and trunk_flow is not None and trunk_flow >= 1.5:
            self._idle_flow_polls += 1
        else:
            self._idle_flow_polls = 0

        static_drop_kpa = 0.0
        if (
            not any_zone_on
            and not master_on
            and trunk_pressure is not None
            and trunk_pressure > 20.0
        ):
            if self._closed_peak_pressure_kpa is None:
                self._closed_peak_pressure_kpa = trunk_pressure
            else:
                static_drop_kpa = max(0.0, self._closed_peak_pressure_kpa - trunk_pressure)
        else:
            self._closed_peak_pressure_kpa = None

        settled = (
            any_zone_on
            and min(z.active_seconds for z in live_zones if z.valve_is_on)
            >= DEFAULT_PRIMING_GRACE_SEC
            and (now_mono - self._last_close_monotonic) >= DEFAULT_PRIMING_GRACE_SEC
        )

        current_expected_flow = sum(
            z.effective_flow_lpm for z in live_zones if z.valve_is_on and not z.spec.is_feeder_only
        )
        safety = evaluate_hydraulic_safety(
            live_zones,
            master_valve_is_on=master_on,
            expected_flow_lpm=current_expected_flow,
            trunk_flow_lpm=trunk_flow,
            trunk_pressure_kpa=trunk_pressure,
            min_operating_pressure_kpa=min_pressure,
            idle_flow_consecutive_polls=self._idle_flow_polls,
        )

        diagnostics = evaluate_emitter_diagnostics(
            live_zones,
            master_valve_is_on=master_on,
            trunk_flow_lpm=trunk_flow,
            trunk_pressure_kpa=trunk_pressure,
            settled=settled,
            min_operating_pressure_kpa=min_pressure,
            static_closed_pressure_drop_kpa=static_drop_kpa,
        )

        if settled and not safety.emergency_shutoff_required:
            should_sample = (
                self._last_learned_regime is None
                or self._last_learned_regime[0] != current_open_ids
                or (now_mono - self._last_learned_regime[1]) >= 300.0
            )
            if should_sample:
                updated_zone = observe_zone_flow_signature(
                    active_zone_ids=current_open_ids,
                    design_flows_by_id={z.spec.zone_id: z.spec.design_flow_lpm for z in live_zones},
                    learned_by_id=self.learned_flows,
                    trunk_flow_lpm=trunk_flow,
                    trunk_pressure_kpa=trunk_pressure,
                    settled=True,
                    prev_settled_zone_ids=self._prev_settled_ids,
                    prev_settled_flow_lpm=self._prev_settled_flow,
                    prev_settled_pressure_kpa=self._prev_settled_pressure,
                )
                self._last_learned_regime = (current_open_ids, now_mono)
                self._prev_settled_ids = current_open_ids
                self._prev_settled_flow = trunk_flow
                self._prev_settled_pressure = trunk_pressure
                if updated_zone is not None:
                    await self._async_save_learned()
                    rec = self.learned_flows[updated_zone]
                    for z in live_zones:
                        if z.spec.zone_id == updated_zone:
                            z.learned_flow_lpm = rec.learned_flow_lpm
                            z.learned_pressure_kpa = rec.learned_pressure_kpa
                            z.learned_samples = rec.sample_count
        elif not any_zone_on:
            self._prev_settled_ids = None
            self._prev_settled_flow = None
            self._prev_settled_pressure = None
            self._last_learned_regime = None

        if safety.emergency_shutoff_required:
            self.latched_fault_reason = safety.fault_reason
            self.manual_cycle_requested = False
            for z in live_zones:
                if z.valve_is_on:
                    await self._async_set_switch(z.spec.valve_entity_id, turn_on=False)
            if master_entity:
                await self._async_set_switch(master_entity, turn_on=False)
            self.hass.bus.async_fire(
                EVENT_GARDEN_FAULT,
                {
                    "reason": safety.fault_reason,
                    "fault_zone_ids": list(safety.fault_zone_ids),
                },
            )

        schedule_active = (self.auto_enabled or self.manual_cycle_requested) and not bool(
            self.latched_fault_reason
        )
        batch: HydraulicBatchPlan = plan_hydraulic_batch(
            live_zones,
            schedule_enabled=schedule_active,
            rain_inhibit=rain_inhibit,
            max_flow_lpm=max_flow,
            max_concurrent_valves=max_valves,
            foundation_min_vwc=f_min,
            foundation_max_vwc=f_max,
        )

        specs_by_id = {z.spec.zone_id: z.spec for z in live_zones}
        if not safety.emergency_shutoff_required:
            active_valve_entities = {
                specs_by_id[zid].valve_entity_id for zid in batch.active_zone_ids
            }
            selector_valves: dict[str, str] = {}
            for spec in specs_by_id.values():
                if spec.selector_number_entity_id:
                    selector_valves.setdefault(spec.selector_number_entity_id, spec.valve_entity_id)

            # 1. Close any standalone valve no longer in the active batch
            for close_id in batch.zones_to_close:
                v_ent = specs_by_id[close_id].valve_entity_id
                if v_ent not in active_valve_entities:
                    await self._async_set_switch(v_ent, turn_on=False)

            # 2. Depressurise & index Mini-16 pinch-cam selectors whose target port changed
            for sel_entity, target_port in batch.selector_targets:
                cur_val = _read_float(self.hass, sel_entity)
                if cur_val is None or int(round(cur_val)) != target_port:
                    inlet_ent = selector_valves.get(sel_entity, "")
                    if inlet_ent:
                        await self._async_set_switch(inlet_ent, turn_on=False)
                    await self._async_set_selector_port(sel_entity, target_port)

            # 2B. Push per-outlet plant dose (mL) to active Mini-16 submodules before opening
            for dose_entity, dose_ml in batch.dose_targets_ml:
                await self._async_set_number(dose_entity, dose_ml)

            # 3. Open master trunk valve, then parent feeder valves, then leaf/submodule valves
            if batch.master_valve_open and master_entity:
                await self._async_set_switch(master_entity, turn_on=True)

            for zid in batch.active_zone_ids:
                spec = specs_by_id[zid]
                if spec.is_feeder_only:
                    await self._async_set_switch(spec.valve_entity_id, turn_on=True)
                    self._zone_opened_monotonic.setdefault(zid, now_mono)

            for zid in batch.active_zone_ids:
                spec = specs_by_id[zid]
                if not spec.is_feeder_only:
                    await self._async_set_switch(spec.valve_entity_id, turn_on=True)
                    self._zone_opened_monotonic.setdefault(zid, now_mono)

            if not batch.master_valve_open:
                if master_entity:
                    await self._async_set_switch(master_entity, turn_on=False)
                if self.manual_cycle_requested and not batch.queued_zone_ids:
                    self.manual_cycle_requested = False

        foundation = evaluate_foundation_stability(
            live_zones,
            foundation_min_vwc=f_min,
            foundation_max_vwc=f_max,
            spread_alert_vwc=f_spread,
        )
        moisture_field = estimate_moisture_field_idw(live_zones)

        summaries = {
            z.spec.zone_id: {
                "name": z.spec.name,
                "active": z.spec.zone_id in batch.active_zone_ids,
                "queued": z.spec.zone_id in batch.queued_zone_ids,
                "top_75mm_vwc": z.top_75mm_vwc,
                "bot_190mm_vwc": z.bot_190mm_vwc,
                "mesh_connected": z.mesh_connected,
                "design_flow_lpm": z.spec.design_flow_lpm,
                "learned_flow_lpm": z.learned_flow_lpm,
                "effective_flow_lpm": z.effective_flow_lpm,
                "learned_pressure_kpa": z.learned_pressure_kpa,
                "learned_samples": z.learned_samples,
                "plant_profile": z.spec.plant_profile,
                "target_dose_ml": z.spec.target_dose_ml,
                "enabled": z.spec.enabled,
                "mower_inhibited": z.mower_inhibited,
                "is_foundation_perimeter": z.spec.is_foundation_perimeter,
            }
            for z in live_zones
        }

        return GardenSnapshot(
            auto_enabled=self.auto_enabled,
            cycle_active=bool(batch.active_zone_ids),
            rain_inhibited=rain_inhibit,
            trunk_flow_lpm=trunk_flow,
            trunk_pressure_kpa=trunk_pressure,
            batch=batch,
            safety=safety,
            diagnostics=diagnostics,
            foundation=foundation,
            moisture_field=moisture_field,
            latched_fault_reason=self.latched_fault_reason,
            zone_summaries=summaries,
        )
