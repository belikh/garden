---
title: Configure Home Assistant hydraulic and moisture control
summary: Install the jupiter_garden integration, pack multi-zone valve batches within your pump curve, guard reactive clay slabs, and flash upward pit-locator beacons.
order: 30
icon: home
audience: users
status: draft
---

## Install with HACS

The `jupiter_garden` Home Assistant custom integration runs closed-loop demand irrigation, dual-depth wetting-front cutoffs, subsurface pipe-leak shutoffs, and AS 2870 foundation moisture checks across your 802.11s Toro pit nodes.

[![Add to Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=belikh&repository=garden&category=integration)

1. Open HACS in Home Assistant and add `https://github.com/belikh/garden` as a custom integration repository.
2. Download **Jupiter Garden** and restart Home Assistant.
3. Copy `blueprints/automation/jupiter_garden/*.yaml` into your Home Assistant `blueprints/automation/jupiter_garden/` directory.

## Add the hub and register Toro pits

[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=jupiter_garden)

1. Add **Jupiter Garden** under **Settings > Devices & services** and enter your pump envelope limits.
2. Open **Configure > Add zone** on the integration card to register each irrigated zone or slab-perimeter Toro pit.

| Hub option | Default | Purpose |
| --- | --- | --- |
| `hub_name` | `Jupiter Garden Mesh` | Device name grouped in Home Assistant. |
| `master_valve_entity_id` | empty | Optional master manifold solenoid switch opened before any zone batch. |
| `trunk_flow_entity_id` | empty | Trunk pulse flow sensor (`L/min`) for idle-leak, dry-run, and burst checks. |
| `trunk_pressure_entity_id` | empty | Trunk pressure transducer (`kPa`) for dynamic head supervision. |
| `rain_inhibit_entity_id` | empty | Binary sensor or `input_boolean` pausing open-ground zones during rain. |
| `max_concurrent_flow_lpm` | `32.0` | Maximum concurrent flow budget packed into one pump batch. |
| `min_operating_pressure_kpa` | `180.0` | Minimum dynamic line pressure allowed after the `30 s` priming window. |
| `max_concurrent_valves` | `5` | Maximum concurrent zone solenoids opened in one batch. |

::graphic rule/end

## Zone parameters and dual-depth cutoffs

Each registered zone links its ESPHome solenoid switch, its `802.11s` mesh peer binary sensor, its `75 mm` and `190 mm` Grade 316L TDT moisture sensors, and its upward top-cap strobe button.

| Zone option | Default | Purpose |
| --- | --- | --- |
| `zone_id` | required | Stable identifier passed to `jupiter_garden.locate_pit` and fault events. |
| `valve_entity_id` | required | ESPHome `12 VDC` solenoid switch entity for the zone. |
| `top_vwc_entity_id` | empty | Shallow `75 mm` root-crown volumetric water content (`%`). |
| `bot_vwc_entity_id` | empty | Deep `190 mm` percolation and slab-subgrade volumetric water content (`%`). |
| `mesh_link_entity_id` | empty | `802.11s` peer link binary sensor (`off` locks out the zone). |
| `locate_button_entity_id` | empty | ESPHome `3 min` upward `CapBeaconLens` strobe button on `GPIO46`. |
| `design_flow_lpm` | `10.0` | Zone flow demand (`L/min`) at operating pressure for knapsack packing. |
| `trigger_vwc_pct` | `22.0` | `75 mm` moisture threshold (`%`) below which the zone requests water. |
| `target_vwc_pct` | `30.0` | `75 mm` cutoff threshold (`%`) that stops the zone. |
| `max_runtime_min` | `35.0` | Hard runtime ceiling (`min`) per cycle. |
| `priority` | `50` | Packing priority (`1 to 100`); slab-perimeter guards typically use `95`. |
| `x_m` / `y_m` | `0.0` | Pit coordinates (`m`) for the 2D inverse-distance-weighted property moisture grid. |
| `is_foundation_perimeter` | `false` | Marks house-perimeter pits governed by the AS 2870 reactive-clay spread monitor. |
| `plant_profile` | `custom` | Preset moisture and dose rules (`turf_lawn`, `succulent_cactus`, `citrus_fruiting`, and six other profiles). |
| `pot_volume_litres` | `0.0` | Pot soil volume (`L`) used to scale Mini-16 pulse doses (`4%` to `11%` of volume). |
| `target_dose_ml` | `0.0` | Explicit pulse volume cutoff (`mL`) pushed to `dose_number_entity_id` before opening. |
| `mower_inhibit_entity_id` | empty | Binary sensor or schedule holding a turf zone dry before and during robotic mowing. |
| `enabled` | `true` | Enables or disables automatic scheduling for the zone or Mini-16 outlet. |

During an active batch, the coordinator polls every `10 s`. It closes a running zone as soon as `75 mm` reaches `target_vwc_pct` or `190 mm` rises by `+3.0%` from the zone's start-of-run baseline. When `mower_inhibit_entity_id` is `on`, `jupiter_garden` keeps that lawn zone closed (or shuts it off if running) so robotic mowers cut dry turf, then waters the zone once the hold entity turns `off`. When a zone closes, the knapsack planner back-fills the freed `L/min` budget with the next queued thirsty zone so the pump stays near its high-efficiency operating point.

## Single-sensor per-zone flow learning and clog diagnostics

One Hall turbine flow meter (`J9` `GPIO14`) and one `0 to 600 kPa` pressure transducer (`J10` `GPIO1`) on the pump-shed root node calibrate every zone automatically. Once open valves settle past the `30 s` priming window, the coordinator learns each zone's real `L/min` and dynamic `kPa` during solo runs and single-zone batch steps (scaling earlier zones by `sqrt(P_now / P_prev)`). Learned baselines persist in Home Assistant `.storage` and feed straight back into the `32.0 L/min` knapsack packer.

Comparing live trunk telemetry against those learned signatures separates four maintenance faults without extra field sensors:

- **Downstream clogged emitters or kinked lateral:** Trunk flow drops to `<= 72%` of expected flow while trunk pressure stays normal or rises.
- **Upstream dirty pump filter or strainer:** Trunk flow drops to `<= 72%` of expected flow and trunk pressure sags `>= 25 kPa` below learned dynamic head.
- **Popped dripper or missing micro-spray head:** Trunk flow climbs `>= 125%` (at least `+2.0 L/min` above expected, below the `1.5x` burst shutoff).
- **Weeping valve or pinhole trunk leak:** Static manifold pressure decays `>= 35 kPa` with all valves closed below the turbine's `1.5 L/min` spin threshold.

:::warning Subsurface pipe-leak and hydraulic fault latching
The safety supervisor watches for inverted moisture gradients (`190 mm >= 38%` and at least `14%` wetter than `75 mm` while closed), uncommanded idle flow (`>= 1.5 L/min`), pressure collapse (`< 180 kPa`), dry-run (`< 0.8 L/min`), and burst over-flow. On any fault, it shuts every valve, latches `binary_sensor.*_hydraulic_or_leak_fault`, and fires `jupiter_garden_fault` on the event bus. Inspect the pit before clearing the latch with `jupiter_garden.run_irrigation_cycle`.
:::

::graphic rule/end

## Services and automation blueprints

Call the integration services from developer tools, scripts, or the included blueprints in `blueprints/automation/jupiter_garden/`:

```yaml title="Flash the upward top-cap strobe on all faulted Toro pits"
action: jupiter_garden.locate_pit
data:
  all_faulted: true
```

| Service or blueprint | Action |
| --- | --- |
| `jupiter_garden.run_irrigation_cycle` | Clears any latched hydraulic fault and runs a demand-driven batch cycle. |
| `jupiter_garden.stop_all` | Closes every zone solenoid and the master trunk valve immediately. |
| `jupiter_garden.locate_pit` | Presses the `3 min` upward `~40 lm` `CapBeaconLens` strobe on `zone_id` or `all_faulted: true` (leaks, clogs, and popped nozzles). |
| `jupiter_garden.reset_learned_flows` | Clears persisted learned `L/min` and `kPa` baselines for `zone_id` (or all zones) after nozzle changes. |
| `jupiter_garden.configure_outlet` | Updates `plant_profile`, `pot_volume_litres`, `target_dose_ml`, `% VWC` thresholds, `mower_inhibit_entity_id`, or `enabled` on any zone or Mini-16 outlet. |
| `scheduled_dawn_moisture_cycle.yaml` | Triggers pre-dawn moisture batching when BOM rain forecasts stay below your threshold. |
| `motion_guided_wled_pathway.yaml` | Enables the `5 V` WLED buck (`GPIO21`) on `24 GHz` mmWave presence after sunset and shuts it down `< 15 uA` after clear. |

## Run verification tests locally

Run the linter, strict type checker, and Home Assistant integration test suite from the repository root with `uv`:

```sh title="Verify custom_components/jupiter_garden"
uv run ruff check .
uv run mypy
uv run pytest -q
```

:::see-also
- [[guides/esphome-mesh-firmware|Build and flash ESPHome 802.11s mesh firmware]]
- [[guides/jlcpcb-and-assembly|Build JLCPCB files and print the Toro pit kit]]
- [[reference/pinout-and-connectors|Pinout, WAGO blocks, and BOM]]
:::
