---
title: Jupiter Garden
summary: Universal 12 to 48 VDC 802.11s mesh garden nodes, dual-depth 316L soil waveguides, screwless mower-traversable Toro pit caps, and Home Assistant hydraulic control.
status: draft
---

## Overview

Jupiter Garden (`belikh/garden`) is an open hardware, SolidCraft CAD, ESPHome 802.11s mesh firmware, and Home Assistant HACS integration platform for residential and acreage irrigation. Every buried Toro `1012765` (`150 x 150 x 210 mm`) valve box runs one universal `ESP32-S3` node powered over a two-wire `12 to 48 VDC` (`10.5 to 56 V` transient-rated) garden cable co-laid in the water trenches.

Nodes form a peer-to-peer IEEE 802.11s wireless mesh using `esp32-open-mac` with zero proprietary radio blobs, replacing buried RS485 signal pairs. Each board drives up to two `12 VDC` solenoid valves with a hardware charge-pump fail-safe, plus three buffered WLED addressable lighting channels fed by `95.5%` synchronous bucks. The board also integrates dual-depth (`75 mm` and `190 mm`) AC-coupled `100 MHz` Grade 316L soil waveguides, a `24 GHz` mmWave radar port, an upward `~40 lm` lid-locator strobe, and 11 soldered WAGO blocks exposing all free GPIOs.

:::warning Valve fail-safe requirement
Always wire normally-closed spring-return `12 VDC` solenoid valves to `J3`. Both the ESPHome mesh-disconnect handler and the onboard `1 kHz` charge-pump gate interlock (`GPIO5`) cut coil power within `120 ms` if mesh connectivity drops or the MCU halts.
:::

::graphic rule/end

## Platform layers

1. **Hardware and CAD (`hardware/`):** KiCad 10 PCBs (`jup-garden-node-s3`, `jup-irr-ant-24`, `jup-irr-probe-bridge`, and the 16-pot `jup-garden-mini-16` submodule) with JLCPCB bundles, plus screwless SolidCraft CAD for the Toro `1012765` pit kit and the `Mini-16` 17-sector silicone pinch-cam planter puck. Gerbers and CAD files pass DRC (`0` shorts, `0` crossings) and SolidCraft kernel checks locally; physical boards have not been fabricated yet.
2. **ESPHome 802.11s firmware (`firmware/`):** Composable `ESPHome 2026.12` `esp-idf` packages (`firmware/packages/`) for `openmac_wifi` 802.11s mesh, connectivity-loss valve shutoff, dual-channel `PCNT` soil sensing, 16-channel multiplexed `316L` pot moisture scanning, depressurised pinch-cam indexing, upward pit-locator strobes, WLED outputs, and in-ground `38°` `24 GHz` radar.
3. **Home Assistant HACS integration (`custom_components/jupiter_garden/`):** Runs pump-envelope knapsack scheduling, hierarchical parent-feeder routing for Mini-16 planter submodules, and single-sensor per-zone flow learning (`Q ~ sqrt(P)`). It also handles clogged-emitter vs dirty-filter diagnostics, dual-depth wetting-front cutoffs, subsurface leak shutoff, AS 2870 foundation moisture balancing, and 2D IDW gap mapping.

:::see-also
- [[concepts/hardware-architecture|Hardware architecture and RF physics]]
- [[reference/pinout-and-connectors|Pinout, WAGO blocks, and BOM]]
- [[guides/jlcpcb-and-assembly|Build JLCPCB files and print the Toro pit kit]]
- [[guides/esphome-mesh-firmware|Build and flash ESPHome 802.11s mesh firmware]]
- [[guides/home-assistant-control|Configure Home Assistant hydraulic and moisture control]]
- [[guides/mini-16-planter-submodule|Build and integrate Mini-16 planter submodules]]
:::
