---
title: Build JLCPCB files and print the Toro pit kit
summary: Generate the KiCad 10 Gerbers, BOM, and CPL files for JLCPCB assembly, print the screwless SolidCraft ASA Toro 1012765 pit kit, and coat the boards.
order: 10
icon: bolt
status: draft
---

## Generate KiCad 10 and JLCPCB bundles

1. Run the PCB synthesis script from the repository root:

   ```sh title="Generate PCBs and JLCPCB bundles"
   python3 hardware/scripts/generate_pcbs.py
   ```

   It writes three KiCad 10 boards, runs `kicad-cli pcb drc`, plots Gerbers and Excellon drills into JLCPCB ZIP archives, writes grouped LCSC BOM and CPL CSV files, and raytraces `1600 x 1200` board renders:

   - `hardware/pit-node/jlcpcb/jlcpcb-gerbers-jup-garden-node-s3.zip` (`4` layers, `1.6 mm` FR4, `ENIG`, dark green or black soldermask)
   - `hardware/lid-antenna/jlcpcb/jlcpcb-gerbers-jup-irr-ant-24.zip` (`2` layers, `1.6 mm` FR4, `ENIG`)
   - `hardware/probe-bridge/jlcpcb/jlcpcb-gerbers-jup-irr-probe-bridge.zip` (`2` layers, `1.6 mm` FR4, `ENIG`)

2. Upload each `jlcpcb-gerbers-*.zip` to JLCPCB, enable **PCB Assembly (Single-sided Top)**, and attach the matching `bom-*.csv` and `cpl-*.csv` from the same `jlcpcb/` folder.

::graphic rule/end

## Build the screwless SolidCraft Toro 1012765 kit

1. Run the SolidCraft enclosure generator:

   ```sh title="Build screwless SolidCraft pit kit, traversable cap, and mmWave pod"
   python3 hardware/scripts/generate_enclosure.py
   ```

   It writes native `.sc` CAD timelines, individual printable `.stl` meshes, a combined `toro-pit-printable-kit.3mf` plate, `toro-pit-full-assembly.step`, and cross-section renders in `hardware/enclosure/renders/`.

2. Print `toro-traversable-cap.stl`, `diving-bell-hood.stl`, `taper-lock-cradle.stl`, and optional post-mount `mmwave-radome-pod.stl` in UV-stable **ASA** with `4` perimeters and `100%` infill on the `3.6 mm` diving-bell roof. Print `cap-beacon-lens.stl` in clear UV-polycarbonate or clear PETG (or co-print it in-place from `toro-pit-printable-kit.3mf` on a multi-material printer).

::graphic rule/end

## Conformal coating and screwless pit installation

1. Flash initial ESPHome `partitions.csv` over `J12` USB-C on the bench, then insert a silicone USB-C dust plug.
2. Place two straight strips of Kapton tape outside the dashed `CONFORMAL MASK LINE` silkscreen marks over the North (`J8..J11`) and South (`J1..J7`) WAGO lever rows, plus a `6 mm` dot over the `U1` `U.FL` jack.
3. Apply two coats of acrylic or silicone conformal coating (`Electrolube APL` or `DCA`) across both sides of the PCB, let cure, and peel the Kapton strips.
4. Use `jup-irr-probe-bridge` as a `25.0 mm` hole-centre drill jig on the Toro `1012765` side wall to drill two `12.5 mm` holes near the top (`Z = 135 mm`, `75 mm` below turf) and two `12.5 mm` holes near the bottom (`Z = 22 mm`, `190 mm` below turf). Thread in four `PG7` EPDM glands and push both pairs of `4 mm x 180 mm` Grade 316L rods horizontally into undisturbed native soil.
5. Tilt `taper-lock-cradle` diagonally through the `130 x 130 mm` Toro top throat and press it level at `Z = 100 mm` above the `25 mm` poly pipe and `12 VDC` solenoid.
6. Align `jup-garden-node-s3` upside-down onto the four ceiling guide pins (`H1..H4`) inside `diving-bell-hood` and press until the four cantilever snap-clips latch over the PCB edges.
7. Seat `cap-beacon-lens` with a thin bead of clear neutral-cure RTV silicone into the underside stepped counterbore of `toro-traversable-cap`. Click `jup-irr-ant-24` (`J2` WAGO mounted on `B.Cu` facing down) into the elevated cantilever clips so `LED1` and `LED2` align under the flush window, and press an `HLK-LD2410B/C` radar into the sloped `1.6 mm` ASA radome pocket.
8. Connect the `150 mm` `U.FL` coax jumper and the `J8` 6-wire cap umbilical (`+5V_SYS`, `GND`, `CAP_BEACON_5V`, `TX`, `RX`, `OUT`), click field wires into the WAGO levers, snap `diving-bell-hood` onto `taper-lock-cradle`, and snap `toro-traversable-cap` into the `130 x 130 mm` Toro throat.

:::see-also
- [[concepts/hardware-architecture|Hardware architecture and RF physics]]
- [[reference/pinout-and-connectors|Pinout, WAGO blocks, and BOM]]
:::
