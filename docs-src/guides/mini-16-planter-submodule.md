---
title: Build and integrate Mini-16 planter submodules
summary: Assemble the 16-pot silicone pinch-cam rotary selector puck, wire 316L hairpin pot stakes, and route water through an upstream Toro pit feeder zone.
order: 40
icon: sprout
audience: users
status: draft
---

## Architecture of the Mini-16 planter puck

Each `jup-garden-mini-16` submodule (`88 x 88 mm` 4-layer ENIG PCB inside a `136 x 94 mm` screwless SolidCraft ASA puck) feeds 16 individual `4 mm` (`6 mm` OD) micro-drip lines for pots, planters, or raised beds. Four or five submodules (`64 to 80` pots) can daisy-chain along the same two-wire `12 to 48 VDC` power cable and join the `esp32-open-mac` IEEE 802.11s wireless mesh.

Water never touches a 3D-printed sliding seal or O-ring:

1. **Upstream `12 VDC` RO inlet solenoid (`0 to 800 kPa` normally closed) + `100 kPa` inline reducer:** Blocks static line pressure whenever the submodule is idle and depressurises the manifold to `0 kPa` for `300 ms` before the stepper indexes.
2. **`17`-sector silicone pinch-cam (`mini16-notch-cam-rotor` inside `mini16-stator-base`):** Sixteen short `4 mm ID x 6 mm OD` silicone sleeves stand vertically around `16` of `17` equal `21.18°` sectors (`k = 1 to 16`). Sector `0` (`Hall` home) has no tube, so parking at Sector `0` pinches all `16` tubes closed simultaneously. Indexing to Sector `k` aligns one smooth release pocket over Tube `k` while the other `15` tubes stay pinched shut.
3. **`YF-S401` millilitre flow turbine (`GPIO14`, `5880 pulses/L`):** Counts exact delivered millilitres (`0.17 mL/pulse`) into each pot and closes the inlet valve as soon as `target_pot_dose_ml` or target `% VWC` is reached.
4. **16 passive Grade 316L hairpin pot stakes (`pot-hairpin-stake`):** Each pot receives two `2.0 x 90 mm` Grade 316L stainless tines clipped directly onto the `4 mm` drip tube over a two-wire micro-cord landing on soldered 8-pole WAGO blocks (`J7..J10`). Onboard `U6` (`CD74HC4067`) scans all `16` stakes through a `100 nF C0G` DC-blocking capacitor (`0.000 A` corrosion) into a `1.8 to 4.2 MHz` Schmitt oscillator (`U7` + `U8` `/64` into `PCNT0 GPIO6`), updating all `16` pot moisture entities every `3.2 s` with zero electronics inside the wet pots.

::graphic rule/end

## Build the PCB, SolidCraft puck, and firmware

```sh title="Generate jup-garden-mini-16 Gerbers, SolidCraft STLs, and validate firmware"
python3 hardware/scripts/generate_pcbs.py
python3 hardware/scripts/generate_mini16_enclosure.py
cd firmware && cp secrets.yaml.example secrets.yaml && uvx esphome config mini-16-example.yaml
```

| Printable part (`hardware/mini-16-enclosure/`) | Material | Function |
| --- | --- | --- |
| `mini16-stator-base.stl` | UV ASA | `Ø 130 mm` drained lower pinch anvil holding `16` vertical `4 x 6 mm` silicone sleeves and `NEMA14` pancake stepper mount. |
| `mini16-notch-cam-rotor.stl` | UV ASA / PETG | `17`-sector pinch rotor (`Ø 97.2 mm`) with single release pocket, `5 mm` shaft bore, and Sector `0` Hall magnet pocket. |
| `mini16-dry-bell-cover.stl` | UV ASA | Screwless upper diving-bell hood holding `jup-garden-mini-16` upside-down inside a trapped air dome. |
| `mini16-beacon-lens.stl` | Clear UV-PC / PETG | Flush stepped T-flange top locator and status light-pipe window. |
| `pot-hairpin-stake.stl` (`16x` per unit) | UV ASA | `12.0 mm`-pitch press-fit head for two `2.0 x 90 mm` 316L rods with integral `4 mm` drip-tube C-clip. |

::graphic rule/end

## Hierarchical water routing from the main Toro pit system

Connect the water feed of one or more Mini-16 submodules to a lateral controlled by an upstream Toro pit solenoid (for example `patio_feeder`). In **Jupiter Garden** (**Settings > Devices & services > Configure**):

1. Select **Add zone** and register the upstream Toro pit valve with `is_feeder_only: true` (for example `zone_id: patio_feeder`). It never waters on its own.
2. Select **Bulk-register a 16-outlet Mini-16 planter submodule**, enter `submodule_prefix`, `display_prefix`, `esphome_node_slug`, and `parent_zone_id: patio_feeder`, and save to create `<prefix>_pot_01` through `<prefix>_pot_16`.

When any pot drops below `trigger_vwc_pct`, `jupiter_garden` reserves `1.2 L/min` inside the `32.0 L/min` pump budget and indexes the cam while depressurised. It pushes that outlet's `mL` pulse dose, opens the master and `patio_feeder` valves, and opens the Mini-16 inlet valve. Multiple Mini-16 submodules run one pot each in parallel (`4 x 1.2 = 4.8 L/min`), step sequentially through queued thirsty pots on each puck, and park at Sector `0` (`All-Pinched`) before closing `patio_feeder`.

::graphic rule/end

## Configure individual outlets by plant type

Every outlet (`01` through `16`) stores its own plant species profile, moisture thresholds, and millilitre pulse limit. You can assign species presets either on the ESPHome node (`select.<node>_outlet_01_plant_profile` .. `outlet_16_plant_profile`) or in Home Assistant via `jupiter_garden.configure_outlet`. When you supply `pot_volume_litres`, `jupiter_garden` scales the pulse dose to match the pot volume (`30 to 3000 mL`).

```yaml title="Configure two outlets on the same Mini-16 puck for different plant species"
action: jupiter_garden.configure_outlet
data:
  zone_id: verandah_1_pot_03
  plant_profile: succulent_cactus
---
action: jupiter_garden.configure_outlet
data:
  zone_id: verandah_1_pot_07
  plant_profile: citrus_fruiting
  pot_volume_litres: 15.0
```

| `plant_profile` | Trigger (`% VWC`) | Cutoff (`% VWC`) | Default dose (`mL`) | Pot volume fraction | Priority |
| --- | --- | --- | --- | --- | --- |
| `disabled` | `0.0` | `0.0` | `0` | `0%` | `1` |
| `succulent_cactus` | `10.0` | `22.0` | `80` | `4%` | `35` |
| `mediterranean_herb` | `16.0` | `28.0` | `150` | `6%` | `45` |
| `native_planter` | `18.0` | `30.0` | `220` | `7%` | `50` |
| `flowering_shrub` | `22.0` | `34.0` | `320` | `8%` | `60` |
| `citrus_fruiting` | `24.0` | `36.0` | `500` | `9%` | `65` |
| `tropical_foliage` | `28.0` | `42.0` | `400` | `10%` | `70` |
| `vegetable_soft_herb` | `30.0` | `44.0` | `550` | `11%` | `80` |
| `fern_moisture_loving` | `34.0` | `48.0` | `300` | `10%` | `85` |

:::see-also
- [[guides/home-assistant-control|Configure Home Assistant hydraulic and moisture control]]
- [[guides/jlcpcb-and-assembly|Build JLCPCB files and print the Toro pit kit]]
- [[reference/pinout-and-connectors|Pinout, WAGO blocks, and BOM]]
:::
