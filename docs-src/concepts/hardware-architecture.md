---
title: Hardware architecture and RF physics
summary: Why the garden node uses esp32-open-mac 802.11s mesh, a 12 to 48 VDC dual LM76005 power stage, dual-depth 316L soil waveguides, and a screwless Luba-traversable Toro cap.
order: 10
icon: cpu
status: draft
---

## Replacing RS485 with 802.11s mesh and two-wire 12 to 48 VDC

Water pipes branch across a yard in a tree topology from main trunks into zone laterals. A wired RS485 bus dislikes tree stubs longer than `2 m`, forcing cable runs to loop in and out of lateral trenches. Moving telemetry and valve control onto `esp32-open-mac` IEEE 802.11s (`SAE Group 19`, `AMPE AES-SIV`, `HWMP`) lets power run as a plain two-wire `12 to 48 VDC` outdoor garden cable that branches alongside any water tee without termination resistors or multi-core splices.

On `ESP32-S3-WROOM-1U-N16R8`, the 8 MB Octal PSRAM holds `MacRuntime` off internal SRAM while the hardware `U.FL` receptacle feeds a `150 mm` `1.13 mm` micro-coax jumper up into the traversable pit cap.

::graphic rule/end

## Luba-traversable smart cap and TM01 antenna physics

The Mammotion Luba 3 AWD robotic mower drives directly over Toro `1012765` (`150 x 150 mm`) valve boxes with cutting discs spinning `25 mm` above the turf at its lowest height setting. Any vertical whip protruding through the lid gets sheared off.

`toro-traversable-cap` replaces the stock flat Toro lid with a UV-ASA dome rising `+14.0 mm` at its centre plateau with `18°` all-around tyre ramps (`154 x 154 mm` outer skirt). That profile leaves `11.0 mm` of vertical blade clearance under a `25 mm` mower deck, lets Luba 3 wheels climb smoothly from any angle without catching a vertical lip, and lifts two RF elements out of standing surface water:

- **Elevated `2.4 GHz` `TM01` lid patch (`jup-irr-ant-24`):** At grazing angles across wet grass, horizontally polarised `2.4 GHz` waves cancel against their ground reflection (`180°` phase reversal). Vertically polarised (`E_z`) waves propagate along the turf boundary with `15 to 22 dB` lower path loss between pits `15 to 35 m` apart. `jup-irr-ant-24` (`64 x 76 mm` 2-layer FR4) pairs a continuous `B.Cu` ground reflector with a `41.6 mm` top circular disc and an 8-via central shorting ring (`6.4 mm` diameter) to launch an omnidirectional `360°` vertically polarised wave. Cantilever clips hold the board inside the cap dome `+6.0 mm` above surrounding soil grade. VNA return-loss sweeps under the printed ASA cap remain to be run once boards arrive from JLCPCB.
- **Upward-pointing pit-locator strobe LEDs and flush `CapBeaconLens`:** Outside the `TM01` circular patch and behind a 9-via stitched `GND` fence, the southern `15 mm` strip of `jup-irr-ant-24` carries two daisy-chained `WS2812B` `5050` addressable RGB LEDs (`LED1`, `LED2`, `~40 lm` combined output) isolated by `600 ohm` `0603` RF choke ferrite beads (`FB1`, `FB2`). Both LEDs point straight up through `cap-beacon-lens`, a flush stepped T-flange clear UV-PC or clear-PETG light-pipe window seated from underneath the cap roof so mower wheels cannot push it inward. Because `J8` feeds the beacon from always-on `+5V_SYS` and buffers `GPIO46` through the fourth gate of `U6` (`74AHCT125PW`), you can flash any pit from Home Assistant in daylight or darkness even while `U3` (`5 V` garden WLED buck) is shut down.
- **Angled `24 GHz` outdoor mmWave radome bay:** Passive infrared sensors fail in Queensland sun and cannot see through sealed plastic. One `18°` sloped bevel of `toro-traversable-cap` houses an internal pocket for an `HLK-LD2410B/C` `24 GHz` FMCW radar behind a `1.6 mm` continuous ASA radome wall. The `18°` slope sheds rain droplets immediately so water film does not block `24 GHz` transmission, and tilts the beam upward across paths and lawns. In Stage 2 firmware, blanking distance Gate 0 (`0 to 0.75 m`) ignores grass blades and the mower passing directly over the cap. Where multi-person X/Y tracking is needed at waist height, `J8` can feed the standalone post-mounted `mmwave-radome-pod` (`HLK-LD2450`) instead.

::graphic rule/end

## Wide 12 to 48 VDC dual synchronous buck power stage

Delivering `48 VDC` down `100 m` of `2.5 mm²` twin garden cable (`1.38 ohm` loop) drops `4.3 V` at `150 W` (`3.1 A`), keeping long trunk runs efficient. Short bench tests, solar batteries, or existing `12 V` and `24 V` landscape supplies also need to power the same board without hardware changes.

`jup-garden-node-s3` places two Texas Instruments `LM76005RNPR` (`3.5 to 60 V`, `5.0 A`, `WQFN-30`) synchronous buck converters across a `10.5 to 56 V` operating window:

- **`U2` (`12 to 48 V -> 12.0 V @ 5.0 A`, `60 W`, `95.6%` peak efficiency):** Powers up to two `12 VDC 4.8 W` solenoid valves (`0.40 A` each) on `J3` plus `12 V` `WS2815` or `WS2814 RGBW` landscape LED strips on `J4` (`3.0 A` PTC fused, high-side `AOD403` switched). On a `24 V` or `48 V` trunk, `U2` steps voltage down synchronously. On a `12 V` battery or supply, `U2` enters `99%` duty-cycle pass-through (`68 mohm` total path resistance), dropping under `60 mV` at `0.8 A`.
- **`U3` (`12 to 48 V -> 5.0 V @ 5.0 A`, `25 W`, `94.8%` peak efficiency):** Dedicated single-stage synchronous rail for `5 V` `WS2812B` or `SK6812` strips on `J5` and `J6` (`3.0 A` PTC fused each). Pulling `GPIO21` low during daylight shuts `U3` down via its `EN` pin to under `15 uA` quiescent current.

::graphic rule/end

## Hardware charge-pump valve fail-safe

Connectivity loss or firmware hangs must never leave an irrigation zone open. Every node enforces two independent shutoff layers:

1. **Firmware mesh watchdog (Stage 2):** `restore_mode: ALWAYS_OFF` keeps valves closed on boot. If the 802.11s mesh link or Home Assistant API session drops for more than `5 s`, ESPHome turns `GPIO4` and `GPIO15` off until the node reconnects and confirms active schedule state.
2. **Hardware AC charge-pump gate interlock (`D5 BAT54S`, `Q4`, `Q5`):** `GPIO4` (`VALVE1_EN`) and `GPIO15` (`VALVE2_EN`) pass through series N-MOSFET gates held on only while `GPIO5` (`VALVE_HB`) toggles a `1 kHz` square wave through `100 nF` (`C7`). If the CPU locks up with GPIOs stuck high or low, `R8` (`100 kohm`) discharges `C8` in `120 ms` and turns off both `AOD4184A` power MOSFETs in hardware.

::graphic rule/end

## Dual-depth 316L soil waveguides and screwless Toro pit mechanics

No FR4 PCB enters the earth. Each Toro `1012765` (`210 mm` tall) pit receives two horizontal pairs of `4 mm x 180 mm` Grade 316L stainless rods pushed through `PG7` EPDM glands into undisturbed native soil at two depths:

- **Top shallow waveguide (`Z = 135 mm`, `75 mm` below turf, `U7` + `U8` -> `PCNT0 GPIO6`):** Measures upper root-zone moisture for turf and shallow beds, and detects immediate rain or surface irrigation wetting.
- **Bottom deep waveguide (`Z = 22 mm`, `190 mm` below turf, `U9` + `U10` -> `PCNT1 GPIO2`):** Tracks vertical wetting-front arrival so Stage 3 stops watering before deep percolation loss, monitors subsoil clay hydration near house foundations, and flags underground pipe leaks when `190 mm` wets while `75 mm` stays dry.

`C6` and `C9` (`100 nF C0G`) block all DC current (`0.000 A` galvanic corrosion). `U7` and `U9` (`SN74LVC1G14`) oscillate near `100 MHz` along each buried transmission line, and `U8` and `U10` (`74HC4060D`) divide by `64` into two independent `ESP32-S3` hardware pulse counters.

Inside the `6.11°` tapered Toro `1012765` box (`175 mm` internal base narrowing to a `130 x 130 mm` top throat), assembly uses zero screws:

1. `taper-lock-cradle` tilts diagonally through the `130 mm` throat (`183.8 mm` diagonal clearance) and wedges level into the `6.11°` walls at `Z = 100 mm` above the `25 mm` poly pipe and solenoid.
2. `jup-garden-node-s3` (`104 x 92 mm`) aligns over four ceiling guide pins (`H1..H4`) inside `diving-bell-hood` and clicks upside-down behind four compliant cantilever snap-clips.
3. `diving-bell-hood` presses onto `taper-lock-cradle`, engaging two compliant snap-hook arms while trapping an air pocket that blocks rising floodwater from reaching the coated PCB.
4. `toro-traversable-cap` snaps into the `130 x 130 mm` top throat on four compliant T-lip latches.

:::see-also
- [[reference/pinout-and-connectors|Pinout, WAGO blocks, and BOM]]
- [[guides/jlcpcb-and-assembly|Build JLCPCB files and print the Toro pit kit]]
:::
