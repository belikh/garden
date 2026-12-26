"""Pure-Python closed-loop hydraulic, wetting-front, leak, foundation, and IDW moisture engine."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .const import (
    DEFAULT_BLOWOUT_FLOW_RATIO,
    DEFAULT_CLOG_FLOW_RATIO,
    DEFAULT_DEEP_PERCOLATION_DELTA_VWC,
    DEFAULT_FLOW_EMA_ALPHA,
    DEFAULT_FOUNDATION_MAX_VWC,
    DEFAULT_FOUNDATION_MIN_VWC,
    DEFAULT_FOUNDATION_SPREAD_ALERT_VWC,
    DEFAULT_IDLE_FLOW_LEAK_LPM,
    DEFAULT_PRIMING_GRACE_SEC,
    DEFAULT_STATIC_DECAY_ALERT_KPA,
)
from .models import (
    EmitterDiagnosticReport,
    FoundationReport,
    HydraulicBatchPlan,
    MoistureFieldReport,
    SafetyReport,
    ZoneLearnedFlow,
    ZoneLiveState,
)


def _should_cutoff_active_zone(
    z: ZoneLiveState,
    *,
    rain_inhibit: bool,
    foundation_max_vwc: float,
    deep_percolation_delta_vwc: float,
) -> bool:
    """Return True when a running zone must shut off immediately."""
    if not z.spec.enabled or z.mower_inhibited:
        return True
    if z.mesh_connected is False:
        return True
    if z.active_seconds >= z.spec.max_runtime_min * 60.0:
        return True
    if rain_inhibit and not z.spec.is_foundation_perimeter:
        return True
    if z.wetting_cutoff_reached:
        return True
    if z.top_75mm_vwc is not None and z.top_75mm_vwc >= z.spec.target_vwc_pct:
        return True
    if (
        z.spec.is_foundation_perimeter
        and z.bot_190mm_vwc is not None
        and z.bot_190mm_vwc >= foundation_max_vwc
    ):
        return True
    return (
        z.bot_190mm_vwc is not None
        and z.start_bot_190mm_vwc is not None
        and (z.bot_190mm_vwc - z.start_bot_190mm_vwc) >= deep_percolation_delta_vwc
    )


def _zone_needs_water(
    z: ZoneLiveState,
    *,
    rain_inhibit: bool,
    foundation_min_vwc: float,
    foundation_max_vwc: float,
) -> tuple[bool, float]:
    """Return (needs_water, moisture_deficit_pct) for an idle zone."""
    if z.spec.is_feeder_only or not z.spec.enabled or z.mower_inhibited:
        return (False, 0.0)
    if z.mesh_connected is False or z.wetting_cutoff_reached or z.subsurface_leak_alert:
        return (False, 0.0)
    if z.spec.is_foundation_perimeter:
        if z.bot_190mm_vwc is not None and z.bot_190mm_vwc >= foundation_max_vwc:
            return (False, 0.0)
        if z.bot_190mm_vwc is not None and z.bot_190mm_vwc < foundation_min_vwc:
            return (True, foundation_min_vwc - z.bot_190mm_vwc)
        return (False, 0.0)

    if rain_inhibit:
        return (False, 0.0)
    if z.top_75mm_vwc is None:
        return (False, 0.0)
    if z.top_75mm_vwc <= z.spec.trigger_vwc_pct:
        return (True, max(0.1, z.spec.target_vwc_pct - z.top_75mm_vwc))
    return (False, 0.0)


def plan_hydraulic_batch(
    zones: Sequence[ZoneLiveState],
    *,
    schedule_enabled: bool,
    rain_inhibit: bool = False,
    max_flow_lpm: float = 32.0,
    max_concurrent_valves: int = 5,
    foundation_min_vwc: float = DEFAULT_FOUNDATION_MIN_VWC,
    foundation_max_vwc: float = DEFAULT_FOUNDATION_MAX_VWC,
    deep_percolation_delta_vwc: float = DEFAULT_DEEP_PERCOLATION_DELTA_VWC,
) -> HydraulicBatchPlan:
    """Pack concurrent thirsty zones and Mini-16 planter submodules inside the pump envelope."""
    selector_entities = tuple(
        dict.fromkeys(
            z.spec.selector_number_entity_id for z in zones if z.spec.selector_number_entity_id
        )
    )
    if not schedule_enabled:
        to_close = tuple(z.spec.zone_id for z in zones if z.valve_is_on)
        parked_selectors = tuple((sel_id, 0) for sel_id in selector_entities)
        return HydraulicBatchPlan(
            active_zone_ids=(),
            queued_zone_ids=(),
            cutoff_zone_ids=to_close,
            zones_to_open=(),
            zones_to_close=to_close,
            expected_flow_lpm=0.0,
            master_valve_open=False,
            selector_targets=parked_selectors,
        )

    zones_by_id = {z.spec.zone_id: z for z in zones}

    def _parent_healthy(z: ZoneLiveState) -> bool:
        if not z.spec.parent_zone_id:
            return True
        parent = zones_by_id.get(z.spec.parent_zone_id)
        if parent is None:
            return False
        return parent.mesh_connected is not False and not parent.subsurface_leak_alert

    continuing: list[ZoneLiveState] = []
    cutoffs: list[str] = []
    candidates: list[tuple[int, float, ZoneLiveState]] = []

    for z in zones:
        if z.spec.is_feeder_only:
            continue
        if z.valve_is_on:
            if not _parent_healthy(z) or _should_cutoff_active_zone(
                z,
                rain_inhibit=rain_inhibit,
                foundation_max_vwc=foundation_max_vwc,
                deep_percolation_delta_vwc=deep_percolation_delta_vwc,
            ):
                cutoffs.append(z.spec.zone_id)
            else:
                continuing.append(z)
        else:
            if not _parent_healthy(z):
                continue
            thirsty, deficit = _zone_needs_water(
                z,
                rain_inhibit=rain_inhibit,
                foundation_min_vwc=foundation_min_vwc,
                foundation_max_vwc=foundation_max_vwc,
            )
            if thirsty:
                candidates.append((z.spec.priority, deficit, z))

    continuing.sort(key=lambda item: item.spec.priority, reverse=True)
    selected_leaves: list[ZoneLiveState] = []
    used_selectors: dict[str, int] = {}
    required_parents: set[str] = set()
    flow_used = 0.0

    def _try_pack_leaf(z: ZoneLiveState, *, allow_oversize_solo: bool) -> bool:
        nonlocal flow_used
        sel_ent = z.spec.selector_number_entity_id
        if sel_ent and sel_ent in used_selectors:
            return False
        pid = z.spec.parent_zone_id
        extra_parent = 1 if (pid and pid not in required_parents) else 0
        total_valves_after = len(selected_leaves) + len(required_parents) + 1 + extra_parent
        if total_valves_after > max_concurrent_valves:
            return False
        z_flow = z.effective_flow_lpm
        fits_flow = (flow_used + z_flow <= max_flow_lpm) or (
            not selected_leaves and (not allow_oversize_solo or z_flow <= max_flow_lpm * 1.25)
        )
        if not fits_flow:
            return False
        selected_leaves.append(z)
        flow_used += z_flow
        if sel_ent:
            used_selectors[sel_ent] = z.spec.selector_port
        if pid:
            required_parents.add(pid)
        return True

    for z in continuing:
        if not _try_pack_leaf(z, allow_oversize_solo=False):
            cutoffs.append(z.spec.zone_id)

    candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
    queued_ids: list[str] = []

    for _prio, _deficit, z in candidates:
        if not _try_pack_leaf(z, allow_oversize_solo=True):
            queued_ids.append(z.spec.zone_id)

    selected_all: list[ZoneLiveState] = [z for z in zones if z.spec.zone_id in required_parents]
    selected_parent_ids = {z.spec.zone_id for z in selected_all}
    for z in selected_leaves:
        if z.spec.zone_id not in selected_parent_ids:
            selected_all.append(z)

    for z in zones:
        if z.spec.is_feeder_only and z.valve_is_on and z.spec.zone_id not in required_parents:
            cutoffs.append(z.spec.zone_id)

    selected_ids = tuple(z.spec.zone_id for z in selected_all)
    selected_set = set(selected_ids)
    to_open = tuple(z.spec.zone_id for z in selected_all if not z.valve_is_on)
    to_close = tuple(
        z.spec.zone_id for z in zones if z.valve_is_on and z.spec.zone_id not in selected_set
    )
    selector_targets = tuple(
        (sel_id, used_selectors.get(sel_id, 0)) for sel_id in selector_entities
    )
    dose_targets = tuple(
        (z.spec.dose_number_entity_id, z.spec.target_dose_ml)
        for z in selected_leaves
        if z.spec.dose_number_entity_id and z.spec.target_dose_ml > 0.0
    )

    return HydraulicBatchPlan(
        active_zone_ids=selected_ids,
        queued_zone_ids=tuple(queued_ids),
        cutoff_zone_ids=tuple(cutoffs),
        zones_to_open=to_open,
        zones_to_close=to_close,
        expected_flow_lpm=round(flow_used, 2),
        master_valve_open=bool(selected_ids),
        selector_targets=selector_targets,
        dose_targets_ml=dose_targets,
    )


def evaluate_hydraulic_safety(
    zones: Sequence[ZoneLiveState],
    *,
    master_valve_is_on: bool,
    expected_flow_lpm: float,
    trunk_flow_lpm: float | None,
    trunk_pressure_kpa: float | None,
    min_operating_pressure_kpa: float = 180.0,
    idle_leak_threshold_lpm: float = DEFAULT_IDLE_FLOW_LEAK_LPM,
    idle_flow_consecutive_polls: int = 0,
    priming_grace_sec: float = DEFAULT_PRIMING_GRACE_SEC,
) -> SafetyReport:
    """Detect buried pipe leaks, uncommanded flow, pump dry-run, or burst laterals."""
    any_zone_open = any(z.valve_is_on for z in zones)
    max_open_sec = max((z.active_seconds for z in zones if z.valve_is_on), default=0.0)
    primed = any_zone_open and max_open_sec >= priming_grace_sec

    leak_zones: list[str] = []
    for z in zones:
        inverted_gradient_leak = (
            not z.valve_is_on
            and z.top_75mm_vwc is not None
            and z.bot_190mm_vwc is not None
            and z.bot_190mm_vwc >= 38.0
            and (z.bot_190mm_vwc - z.top_75mm_vwc) >= 14.0
        )
        if z.subsurface_leak_alert or inverted_gradient_leak:
            leak_zones.append(z.spec.zone_id)

    subsurface_leak = bool(leak_zones)
    trunk_idle_leak = (
        not any_zone_open
        and not master_valve_is_on
        and trunk_flow_lpm is not None
        and trunk_flow_lpm >= idle_leak_threshold_lpm
        and idle_flow_consecutive_polls >= 2
    )
    low_pressure = (
        primed
        and trunk_pressure_kpa is not None
        and trunk_pressure_kpa < min_operating_pressure_kpa
    )
    dry_run = (
        primed and trunk_flow_lpm is not None and expected_flow_lpm >= 3.0 and trunk_flow_lpm < 0.8
    )
    over_flow = (
        primed
        and trunk_flow_lpm is not None
        and expected_flow_lpm > 0.0
        and trunk_flow_lpm > max(expected_flow_lpm * 1.5, expected_flow_lpm + 10.0)
    )

    reasons: list[str] = []
    if subsurface_leak:
        reasons.append(f"Subsurface inverted-gradient leak at {', '.join(leak_zones)}")
    if trunk_idle_leak and trunk_flow_lpm is not None:
        reasons.append(
            f"Uncommanded trunk flow ({trunk_flow_lpm:.1f} L/min) with all valves closed"
        )
    if low_pressure and trunk_pressure_kpa is not None:
        reasons.append(
            f"Line pressure collapse "
            f"({trunk_pressure_kpa:.0f} kPa < {min_operating_pressure_kpa:.0f} kPa)"
        )
    if dry_run and trunk_flow_lpm is not None:
        reasons.append(
            f"Pump dry-run / airlock "
            f"({trunk_flow_lpm:.1f} L/min vs {expected_flow_lpm:.1f} L/min expected)"
        )
    if over_flow and trunk_flow_lpm is not None:
        reasons.append(
            f"Burst lateral over-flow "
            f"({trunk_flow_lpm:.1f} L/min vs {expected_flow_lpm:.1f} L/min expected)"
        )

    active_ids = tuple(z.spec.zone_id for z in zones if z.valve_is_on)
    fault_ids = tuple(leak_zones) if leak_zones else active_ids
    shutoff = subsurface_leak or trunk_idle_leak or low_pressure or dry_run or over_flow

    return SafetyReport(
        subsurface_leak_detected=subsurface_leak,
        trunk_idle_flow_leak=trunk_idle_leak,
        low_pressure_fault=low_pressure,
        dry_run_fault=dry_run,
        over_flow_burst_fault=over_flow,
        emergency_shutoff_required=shutoff,
        fault_zone_ids=fault_ids,
        fault_reason="; ".join(reasons),
    )


def evaluate_foundation_stability(
    zones: Sequence[ZoneLiveState],
    *,
    foundation_min_vwc: float = DEFAULT_FOUNDATION_MIN_VWC,
    foundation_max_vwc: float = DEFAULT_FOUNDATION_MAX_VWC,
    spread_alert_vwc: float = DEFAULT_FOUNDATION_SPREAD_ALERT_VWC,
) -> FoundationReport:
    """Evaluate AS 2870 reactive-clay slab-perimeter moisture uniformity at 190 mm depth."""
    perimeter = [z for z in zones if z.spec.is_foundation_perimeter and z.bot_190mm_vwc is not None]
    if not perimeter:
        return FoundationReport(
            monitored_pit_count=0,
            min_190mm_vwc=None,
            max_190mm_vwc=None,
            mean_190mm_vwc=None,
            differential_spread_vwc=None,
            differential_movement_risk=False,
        )

    values = [float(z.bot_190mm_vwc) for z in perimeter if z.bot_190mm_vwc is not None]
    min_v = round(min(values), 1)
    max_v = round(max(values), 1)
    mean_v = round(sum(values) / len(values), 1)
    spread = round(max_v - min_v, 1)

    desiccated = tuple(
        z.spec.zone_id
        for z in perimeter
        if z.bot_190mm_vwc is not None and z.bot_190mm_vwc < foundation_min_vwc
    )
    oversaturated = tuple(
        z.spec.zone_id
        for z in perimeter
        if z.bot_190mm_vwc is not None and z.bot_190mm_vwc > foundation_max_vwc
    )

    return FoundationReport(
        monitored_pit_count=len(perimeter),
        min_190mm_vwc=min_v,
        max_190mm_vwc=max_v,
        mean_190mm_vwc=mean_v,
        differential_spread_vwc=spread,
        differential_movement_risk=(len(perimeter) >= 2 and spread >= spread_alert_vwc),
        desiccated_zone_ids=desiccated,
        oversaturated_zone_ids=oversaturated,
    )


def estimate_moisture_field_idw(
    zones: Sequence[ZoneLiveState],
    *,
    grid_cols: int = 6,
    grid_rows: int = 6,
) -> MoistureFieldReport:
    """Estimate property-wide moisture gaps via 2D Inverse-Distance Weighting (1 / (d^2 + 1))."""
    top_samples = [
        (z.spec.x_m, z.spec.y_m, float(z.top_75mm_vwc)) for z in zones if z.top_75mm_vwc is not None
    ]
    bot_samples = [float(z.bot_190mm_vwc) for z in zones if z.bot_190mm_vwc is not None]

    mean_top = round(sum(s[2] for s in top_samples) / len(top_samples), 1) if top_samples else None
    mean_bot = round(sum(bot_samples) / len(bot_samples), 1) if bot_samples else None

    if not top_samples:
        return MoistureFieldReport(
            sample_count=0,
            mean_top_75mm_vwc=None,
            mean_bot_190mm_vwc=mean_bot,
            driest_estimated_vwc=None,
            driest_xy_m=None,
            wettest_estimated_vwc=None,
        )

    xs = [s[0] for s in top_samples]
    ys = [s[1] for s in top_samples]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    span_x = max(1.0, max_x - min_x)
    span_y = max(1.0, max_y - min_y)

    rows_out: list[tuple[float, ...]] = []
    driest_val = 999.0
    wettest_val = -999.0
    driest_xy: tuple[float, float] = (round(min_x, 1), round(min_y, 1))

    for r_idx in range(grid_rows):
        gy = min_y + (r_idx / max(1, grid_rows - 1)) * span_y
        row_vals: list[float] = []
        for c_idx in range(grid_cols):
            gx = min_x + (c_idx / max(1, grid_cols - 1)) * span_x
            num = 0.0
            den = 0.0
            for sx, sy, sv in top_samples:
                d2 = (gx - sx) ** 2 + (gy - sy) ** 2
                w = 1.0 / (d2 + 1.0)
                num += w * sv
                den += w
            est = round(num / den, 1)
            row_vals.append(est)
            if est < driest_val:
                driest_val = est
                driest_xy = (round(gx, 1), round(gy, 1))
            if est > wettest_val:
                wettest_val = est
        rows_out.append(tuple(row_vals))

    return MoistureFieldReport(
        sample_count=len(top_samples),
        mean_top_75mm_vwc=mean_top,
        mean_bot_190mm_vwc=mean_bot,
        driest_estimated_vwc=driest_val,
        driest_xy_m=driest_xy,
        wettest_estimated_vwc=wettest_val,
        grid_top_vwc=tuple(rows_out),
    )


def observe_zone_flow_signature(
    *,
    active_zone_ids: frozenset[str],
    design_flows_by_id: dict[str, float],
    learned_by_id: dict[str, ZoneLearnedFlow],
    trunk_flow_lpm: float | None,
    trunk_pressure_kpa: float | None,
    settled: bool,
    prev_settled_zone_ids: frozenset[str] | None = None,
    prev_settled_flow_lpm: float | None = None,
    prev_settled_pressure_kpa: float | None = None,
    ema_alpha: float = DEFAULT_FLOW_EMA_ALPHA,
) -> str | None:
    """Attribute single-trunk flow and pressure to an individual zone via solo or Q~sqrt(P) step."""
    if not settled or not active_zone_ids or trunk_flow_lpm is None or trunk_flow_lpm < 0.8:
        return None

    target_id: str | None = None
    observed_flow: float | None = None
    observed_pressure: float | None = trunk_pressure_kpa

    if len(active_zone_ids) == 1:
        target_id = next(iter(active_zone_ids))
        observed_flow = trunk_flow_lpm
    elif (
        prev_settled_zone_ids is not None
        and prev_settled_flow_lpm is not None
        and prev_settled_zone_ids
    ):
        added = active_zone_ids - prev_settled_zone_ids
        removed = prev_settled_zone_ids - active_zone_ids
        p_scale = 1.0
        if (
            trunk_pressure_kpa is not None
            and prev_settled_pressure_kpa is not None
            and trunk_pressure_kpa > 50.0
            and prev_settled_pressure_kpa > 50.0
        ):
            p_scale = math.sqrt(trunk_pressure_kpa / prev_settled_pressure_kpa)

        if len(added) == 1 and not removed:
            target_id = next(iter(added))
            observed_flow = trunk_flow_lpm - (prev_settled_flow_lpm * p_scale)
        elif len(removed) == 1 and not added:
            target_id = next(iter(removed))
            inv_scale = 1.0 / p_scale if p_scale > 0.0 else 1.0
            observed_flow = prev_settled_flow_lpm - (trunk_flow_lpm * inv_scale)
            observed_pressure = prev_settled_pressure_kpa

    if target_id is None or observed_flow is None or observed_flow <= 0.4:
        return None

    design = design_flows_by_id.get(target_id, 10.0)
    existing = learned_by_id.get(target_id)

    # Guard EMA baseline against severe clogs (< 0.72x) or blowouts (> 1.25x) so faults still alert.
    ref = (
        existing.learned_flow_lpm
        if existing is not None and existing.learned_flow_lpm is not None
        else design
    )
    lower_guard = design * (DEFAULT_CLOG_FLOW_RATIO + 0.03)
    upper_guard = design * (DEFAULT_BLOWOUT_FLOW_RATIO - 0.02)
    if not (lower_guard <= observed_flow <= upper_guard) and not (
        ref * 0.78 <= observed_flow <= ref * 1.22
    ):
        if existing is not None:
            existing.last_observed_flow_lpm = round(observed_flow, 2)
        return None

    rec = learned_by_id.setdefault(target_id, ZoneLearnedFlow())
    rec.last_observed_flow_lpm = round(observed_flow, 2)

    if rec.learned_flow_lpm is None or rec.sample_count == 0:
        rec.learned_flow_lpm = round(observed_flow, 2)
    else:
        rec.learned_flow_lpm = round(
            (1.0 - ema_alpha) * rec.learned_flow_lpm + ema_alpha * observed_flow,
            2,
        )

    if observed_pressure is not None and observed_pressure > 50.0:
        if rec.learned_pressure_kpa is None or rec.sample_count == 0:
            rec.learned_pressure_kpa = round(observed_pressure, 1)
        else:
            rec.learned_pressure_kpa = round(
                (1.0 - ema_alpha) * rec.learned_pressure_kpa + ema_alpha * observed_pressure,
                1,
            )

    rec.sample_count += 1
    return target_id


def evaluate_emitter_diagnostics(
    zones: Sequence[ZoneLiveState],
    *,
    master_valve_is_on: bool,
    trunk_flow_lpm: float | None,
    trunk_pressure_kpa: float | None,
    settled: bool,
    min_operating_pressure_kpa: float = 180.0,
    static_closed_pressure_drop_kpa: float = 0.0,
    clog_flow_ratio: float = DEFAULT_CLOG_FLOW_RATIO,
    blowout_flow_ratio: float = DEFAULT_BLOWOUT_FLOW_RATIO,
    static_decay_alert_kpa: float = DEFAULT_STATIC_DECAY_ALERT_KPA,
) -> EmitterDiagnosticReport:
    """Detect clogged drippers, dirty pump filters, popped spray heads, and weeping valves."""
    active_zones = [z for z in zones if z.valve_is_on and not z.spec.is_feeder_only]
    active_ids = tuple(z.spec.zone_id for z in active_zones)
    expected_flow = sum(z.effective_flow_lpm for z in active_zones)

    weeping = (
        not active_zones
        and not master_valve_is_on
        and (trunk_flow_lpm is None or trunk_flow_lpm < DEFAULT_IDLE_FLOW_LEAK_LPM)
        and static_closed_pressure_drop_kpa >= static_decay_alert_kpa
    )

    if not settled or not active_zones or trunk_flow_lpm is None or expected_flow <= 0.0:
        reason = (
            f"Closed-manifold static pressure decayed by {static_closed_pressure_drop_kpa:.0f} kPa "
            "(check for weeping solenoid diaphragm or pinhole trunk leak)"
            if weeping
            else ""
        )
        return EmitterDiagnosticReport(
            clogged_emitter_warning=False,
            upstream_filter_restriction=False,
            nozzle_blowout_warning=False,
            weeping_valve_warning=weeping,
            flow_efficiency_pct=None,
            diagnostic_reason=reason,
        )

    ratio = trunk_flow_lpm / expected_flow
    eff_pct = round(ratio * 100.0, 1)

    learned_pressures = [
        z.learned_pressure_kpa for z in active_zones if z.learned_pressure_kpa is not None
    ]
    ref_pressure = (
        sum(learned_pressures) / len(learned_pressures)
        if learned_pressures
        else min_operating_pressure_kpa + 60.0
    )

    low_flow_anomaly = trunk_flow_lpm >= 0.8 and ratio <= clog_flow_ratio
    upstream_filter = (
        low_flow_anomaly
        and trunk_pressure_kpa is not None
        and trunk_pressure_kpa <= (ref_pressure - 25.0)
    )
    clogged_emitters = low_flow_anomaly and not upstream_filter

    burst_limit = max(expected_flow * 1.5, expected_flow + 10.0)
    nozzle_blowout = (
        ratio >= blowout_flow_ratio
        and (trunk_flow_lpm - expected_flow) >= 2.0
        and trunk_flow_lpm <= burst_limit
    )

    reasons: list[str] = []
    if upstream_filter and trunk_pressure_kpa is not None:
        reasons.append(
            f"Upstream pump filter/strainer restriction ({trunk_flow_lpm:.1f} vs "
            f"{expected_flow:.1f} L/min expected and pressure sagged to "
            f"{trunk_pressure_kpa:.0f} kPa)"
        )
    if clogged_emitters:
        reasons.append(
            f"Clogged emitters or kinked lateral on {', '.join(active_ids)} "
            f"({trunk_flow_lpm:.1f} vs {expected_flow:.1f} L/min expected, {eff_pct:.0f}%)"
        )
    if nozzle_blowout:
        reasons.append(
            f"Popped dripper or missing spray nozzle on {', '.join(active_ids)} "
            f"({trunk_flow_lpm:.1f} vs {expected_flow:.1f} L/min expected, {eff_pct:.0f}%)"
        )

    return EmitterDiagnosticReport(
        clogged_emitter_warning=clogged_emitters,
        upstream_filter_restriction=upstream_filter,
        nozzle_blowout_warning=nozzle_blowout,
        weeping_valve_warning=weeping,
        flow_efficiency_pct=eff_pct,
        suspect_clogged_zone_ids=active_ids if clogged_emitters else (),
        suspect_blowout_zone_ids=active_ids if nozzle_blowout else (),
        diagnostic_reason="; ".join(reasons),
    )
