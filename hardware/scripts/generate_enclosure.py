#!/usr/bin/env python3
"""
100% Screwless Parametric SolidCraft CAD Generator for the Toro 1012765 (Bunnings 3120955,
150x150x210 mm) Universal 12-48V Garden Node Pit System & Luba-3-Traversable Smart Top Cap.

Key Features:
  1. ToroTraversableCap (Printable UV-ASA Replacement Top Cap, Z = 197..218 mm):
     - Replaces the stock green Toro lid with a 154 x 154 mm low-profile "turtle-shell" dome
       rising only +14.0 mm above the box rim (11.0 mm clear below Mammotion Luba 3's lowest
       25 mm razor-disc setting!) with smooth 17.5 deg all-around tyre ramps (-72.5 deg SolidCraft
       extrusion taper) so Luba 3 AWD climbs over from any angle without catching or pooling rain.
     - Screwless 4-side compliant T-lip snap-hooks lock directly into the 130 x 130 mm Toro collar.
     - Embedded Centre Pocket snaps in the 64 x 64 mm JUP-IRR-ANT-24 2.4 GHz TM01 Wi-Fi mesh
       patch antenna +6 mm ABOVE soil level for maximum surface-wave mesh range.
     - Angled 22-deg Front Bevel Radar Pocket holds an HLK-LD2410B/C 24 GHz mmWave sensor behind
       a 1.6 mm rain-shedding ASA radome window looking out & slightly upward across paths/lawns!
  2. DivingBellHood (120 x 108 x 64 mm, 100% Screwless):
     - Seamless air-trap roof traps air around the PCB even if the pit floods underwater.
     - 4 guide pins (Ø 3.0 mm) + 4 compliant cantilever snap-latches click the 104 x 92 mm
       JUP-GARDEN-NODE-S3 PCB into place with ZERO screws; 2 side snap-windows lock onto the
       TaperLockCradle with finger squeeze-release tabs.
  3. TaperLockCradle (122 x 150.5 mm, 100% Screwless):
     - Tilts diagonally through the 183.8 mm throat corner-to-corner span and self-wedges
       onto the 6.11 deg Toro walls at Z = 100 mm above the 25 mm poly pipe & 12V solenoid.
  4. Dual-Depth 316L Stainless Soil Waveguide Rods (Top Shallow @ Z=135 mm / 75 mm depth,
     Bottom Deep @ Z=20 mm / 190 mm depth) shown passing horizontally out the front pit wall
     for vertical wetting-front & subsurface pipe-leak gradient sensing!

Copyright (c) 2026 Jupiter Belic (jupiter.au)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

SOLIDCRAFT = os.environ.get("SOLIDCRAFT_CLI") or shutil.which("solidcraft-cli") or "solidcraft-cli"
ENC_DIR = Path(__file__).resolve().parents[1] / "enclosure"


def cmd(cmd_id: str, **params) -> dict:
    return {"command": cmd_id, "params": params}


def add_rounded_box_step(
    commands: list[dict],
    sketch_name: str,
    body_name: str,
    z0: float,
    w: float,
    d: float,
    h: float,
    r: float = 4.0,
    taper_deg: float | None = None,
    operation: str = "new_body",
    targets: list[str] | None = None,
    cx: float = 0.0,
    cy: float = 0.0,
):
    commands.append(
        cmd(
            "sketch.create",
            plane={"origin": [0, 0, z0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
            name=sketch_name,
        )
    )
    hw, hd = w / 2.0, d / 2.0
    if r > 0.1:
        commands.append(
            cmd("sketch.rectangle.rounded", p0=[cx - hw, cy - hd], p1=[cx + hw, cy + hd], radius=r)
        )
    else:
        commands.append(
            cmd("sketch.rectangle.two_point", p0=[cx - hw, cy - hd], p1=[cx + hw, cy + hd])
        )
    commands.append(cmd("sketch.finish"))
    ext_params: dict = {"sketch": sketch_name, "distance": h, "operation": operation}
    if operation == "new_body":
        ext_params["body_name"] = body_name
    if taper_deg is not None:
        ext_params["taper"] = taper_deg
    if targets:
        ext_params["targets"] = targets
    commands.append(cmd("solid.extrude", **ext_params))


def add_cylinder_step(
    commands: list[dict],
    sketch_name: str,
    z0: float,
    centers: list[tuple[float, float]],
    diameter: float,
    h: float,
    operation: str = "join",
    body_name: str | None = None,
    targets: list[str] | None = None,
):
    commands.append(
        cmd(
            "sketch.create",
            plane={"origin": [0, 0, z0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
            name=sketch_name,
        )
    )
    for cx, cy in centers:
        commands.append(cmd("sketch.circle.center", center=[cx, cy], diameter=diameter))
    commands.append(cmd("sketch.finish"))
    ext_params: dict = {"sketch": sketch_name, "distance": h, "operation": operation}
    if operation == "new_body" and body_name:
        ext_params["body_name"] = body_name
    if targets:
        ext_params["targets"] = targets
    commands.append(cmd("solid.extrude", **ext_params))


def build_toro_pit_assembly_script() -> dict:
    commands: list[dict] = []

    # 1. Reference Toro 1012765 Tapered Square Valve Box (Z = 0..204 mm, -6.11 deg taper: 175 mm inner base -> 131.3 mm at Z=204)
    add_rounded_box_step(
        commands,
        "sk_toro_outer",
        "ToroPitRef",
        z0=0.0,
        w=183.0,
        d=183.0,
        h=204.0,
        r=8.0,
        taper_deg=-6.11,
    )
    add_rounded_box_step(
        commands,
        "sk_toro_flange",
        "ToroFlange",
        z0=0.0,
        w=230.0,
        d=230.0,
        h=5.0,
        r=10.0,
        operation="join",
        targets=["ToroPitRef"],
    )
    add_rounded_box_step(
        commands,
        "sk_toro_inner",
        "ToroInnerCut",
        z0=-0.5,
        w=175.0,
        d=175.0,
        h=206.0,
        r=5.0,
        taper_deg=-6.11,
        operation="cut",
        targets=["ToroPitRef"],
    )
    # Opposing arched 25 mm water-pipe knockouts along X axis (Z = 0..46 mm)
    commands.append(cmd("sketch.create", plane="YZ", offset=-120.0, name="sk_pipe_ko"))
    commands.append(cmd("sketch.circle.center", center=[0.0, 26.0], diameter=44.0))
    commands.append(cmd("sketch.rectangle.two_point", p0=[-22.0, -1.0], p1=[22.0, 26.0]))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_pipe_ko",
            distance=240.0,
            operation="cut",
            targets=["ToroPitRef"],
        )
    )

    # Dual-Depth PG7 Probe Bore Holes in Front (-Y) Toro Wall:
    #   Top Shallow Pair @ Z = 135 mm (75 mm below lawn) & Bottom Deep Pair @ Z = 22 mm (188 mm below lawn), 25 mm pitch!
    commands.append(cmd("sketch.create", plane="XZ", offset=-110.0, name="sk_probe_pg7_cuts"))
    for px in (-12.5, 12.5):
        commands.append(cmd("sketch.circle.center", center=[px, -135.0], diameter=12.5))
        commands.append(cmd("sketch.circle.center", center=[px, -22.0], diameter=12.5))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_probe_pg7_cuts",
            distance=45.0,
            operation="cut",
            targets=["ToroPitRef"],
        )
    )

    # 2. Reference Dual-Depth Grade 316L Stainless Waveguide Rods (4 x Ø 4.0 mm x 180 mm extending into undisturbed native clay!)
    commands.append(cmd("sketch.create", plane="XZ", offset=-62.0, name="sk_316l_rods"))
    for px in (-12.5, 12.5):
        commands.append(cmd("sketch.circle.center", center=[px, -135.0], diameter=4.0))
        commands.append(cmd("sketch.circle.center", center=[px, -22.0], diameter=4.0))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_316l_rods",
            distance=-180.0,
            operation="new_body",
            body_name="Dual316LSoilProbes",
        )
    )

    # 3. Reference 25 mm Poly Pipe + 12 VDC Solenoid Valve in Lower Vault (Z = 14..84 mm)
    commands.append(cmd("sketch.create", plane="YZ", offset=-110.0, name="sk_poly_pipe"))
    commands.append(cmd("sketch.circle.center", center=[0.0, 28.0], diameter=27.0))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_poly_pipe",
            distance=220.0,
            operation="new_body",
            body_name="WaterValveRef",
        )
    )
    add_rounded_box_step(
        commands,
        "sk_valve_body",
        "ValveBodyJoin",
        z0=14.0,
        w=58.0,
        d=46.0,
        h=46.0,
        r=6.0,
        operation="join",
        targets=["WaterValveRef"],
    )
    add_cylinder_step(
        commands,
        "sk_valve_coil",
        z0=60.0,
        centers=[(0.0, 0.0)],
        diameter=32.0,
        h=24.0,
        operation="join",
        targets=["WaterValveRef"],
    )

    # 4. PRINTABLE PART 1 (SCREWLESS): TaperLockCradle (Z = 100..126 mm)
    # Tilts diagonally through 130x130 throat and self-wedges horizontally; 2 compliant snap-ears click into DivingBellHood!
    add_rounded_box_step(
        commands,
        "sk_cradle_base",
        "TaperLockCradle",
        z0=100.0,
        w=122.0,
        d=150.5,
        h=16.0,
        r=5.0,
        taper_deg=-6.11,
    )
    add_rounded_box_step(
        commands,
        "sk_cradle_win",
        "CradleWinCut",
        z0=99.0,
        w=94.0,
        d=102.0,
        h=20.0,
        r=4.0,
        operation="cut",
        targets=["TaperLockCradle"],
    )
    # 4 screwless guide posts + 2 opposing compliant snap-hook latches (X = +/- 60.5 mm) locking DivingBellHood without screws!
    for idx, (lx, ly) in enumerate(
        [(-55.0, -56.0), (55.0, -56.0), (-55.0, 56.0), (55.0, 56.0)], start=1
    ):
        add_rounded_box_step(
            commands,
            f"sk_cradle_ear_{idx}",
            f"Ear{idx}",
            z0=116.0,
            w=10.0,
            d=6.0,
            h=12.0,
            r=2.0,
            operation="join",
            targets=["TaperLockCradle"],
            cx=lx,
            cy=ly,
        )
    for s_idx, sx in enumerate((-61.2, 61.2), start=1):
        add_rounded_box_step(
            commands,
            f"sk_cradle_latch_{s_idx}",
            f"CLatch{s_idx}",
            z0=114.0,
            w=3.6,
            d=22.0,
            h=18.0,
            r=1.2,
            operation="join",
            targets=["TaperLockCradle"],
            cx=sx,
            cy=0.0,
        )
        # Inward 1.6 mm snap tooth at Z = 128..131 mm
        tooth_cx = sx + (1.4 if sx < 0 else -1.4)
        add_rounded_box_step(
            commands,
            f"sk_cradle_tooth_{s_idx}",
            f"CTooth{s_idx}",
            z0=128.0,
            w=2.4,
            d=18.0,
            h=3.2,
            r=0.8,
            operation="join",
            targets=["TaperLockCradle"],
            cx=tooth_cx,
            cy=0.0,
        )

    # 5. PRINTABLE PART 2 (SCREWLESS): DivingBellHood (120 x 108 x 64 mm seamless air-trap electronics bell, Z = 116..180 mm)
    add_rounded_box_step(
        commands,
        "sk_bell_outer",
        "DivingBellHood",
        z0=116.0,
        w=120.0,
        d=108.0,
        h=64.0,
        r=4.0,
        operation="new_body",
    )
    add_rounded_box_step(
        commands,
        "sk_bell_cavity",
        "BellCavCut",
        z0=115.5,
        w=114.0,
        d=102.0,
        h=61.1,
        r=2.5,
        operation="cut",
        targets=["DivingBellHood"],
    )
    # Matching external snap-detent pockets on X = +/- 60 mm for TaperLockCradle's screwless snap latches
    for p_idx, px in enumerate((-60.0, 60.0), start=1):
        add_rounded_box_step(
            commands,
            f"sk_bell_detent_{p_idx}",
            f"BDet{p_idx}",
            z0=127.6,
            w=2.4,
            d=19.5,
            h=4.0,
            r=0.8,
            operation="cut",
            targets=["DivingBellHood"],
            cx=px,
            cy=0.0,
        )
    # Bottom drip-skirt cable comb slots (36 mm below the trapped PCB air dome!)
    commands.append(cmd("sketch.create", plane="XZ", offset=-60.0, name="sk_cable_slots"))
    for sx in (-36.0, -18.0, 0.0, 18.0, 36.0):
        commands.append(
            cmd("sketch.rectangle.two_point", p0=[sx - 4.5, -125.0], p1=[sx + 4.5, -114.0])
        )
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_cable_slots",
            distance=120.0,
            operation="cut",
            targets=["DivingBellHood"],
        )
    )

    # SCREWLESS PCB RETENTION: 4 ceiling shoulder posts + Ø 2.9 mm alignment pins (sliding through H1..H4)
    # PLUS 4 compliant side cantilever snap-clips that click over the 1.6 mm PCB edges with ZERO screws!
    boss_pts = [(-48.0, -42.0), (48.0, -42.0), (-48.0, 42.0), (48.0, 42.0)]
    add_cylinder_step(
        commands,
        "sk_pcb_shoulders",
        z0=164.6,
        centers=boss_pts,
        diameter=7.6,
        h=12.0,
        operation="join",
        targets=["DivingBellHood"],
    )
    add_cylinder_step(
        commands,
        "sk_pcb_guide_pins",
        z0=160.8,
        centers=boss_pts,
        diameter=2.95,
        h=4.0,
        operation="join",
        targets=["DivingBellHood"],
    )
    for c_idx, (cx_clip, lip_dx) in enumerate([(-53.2, 1.3), (53.2, -1.3)], start=1):
        for y_idx, cy_clip in enumerate((-24.0, 24.0), start=1):
            tag = f"{c_idx}_{y_idx}"
            add_rounded_box_step(
                commands,
                f"sk_pclip_arm_{tag}",
                f"PCArm{tag}",
                z0=159.2,
                w=2.2,
                d=10.0,
                h=17.4,
                r=0.6,
                operation="join",
                targets=["DivingBellHood"],
                cx=cx_clip,
                cy=cy_clip,
            )
            add_rounded_box_step(
                commands,
                f"sk_pclip_lip_{tag}",
                f"PCLip{tag}",
                z0=160.8,
                w=2.2,
                d=9.0,
                h=2.0,
                r=0.5,
                operation="join",
                targets=["DivingBellHood"],
                cx=cx_clip + lip_dx,
                cy=cy_clip,
            )

    # Top finger-lift bridge handle on DivingBellHood roof (Z = 180..188 mm)
    add_rounded_box_step(
        commands,
        "sk_bell_handle",
        "BellHandle",
        z0=180.0,
        w=44.0,
        d=12.0,
        h=8.0,
        r=2.0,
        operation="join",
        targets=["DivingBellHood"],
    )
    commands.append(cmd("sketch.create", plane="XZ", offset=-10.0, name="sk_handle_slot"))
    commands.append(
        cmd("sketch.rectangle.rounded", p0=[-15.0, -185.2], p1=[15.0, -180.0], radius=1.6)
    )
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_handle_slot",
            distance=20.0,
            operation="cut",
            targets=["DivingBellHood"],
        )
    )

    # 6. Reference Universal Garden Node PCB (104.0 x 92.0 x 1.6 mm) clicked onto the 4 screwless ceiling pins (Z = 163.0..164.6)
    add_rounded_box_step(
        commands,
        "sk_node_pcb",
        "GardenNodePCB",
        z0=163.0,
        w=104.0,
        d=92.0,
        h=1.6,
        r=2.0,
        operation="new_body",
    )
    add_cylinder_step(
        commands,
        "sk_node_pcb_holes",
        z0=162.5,
        centers=boss_pts,
        diameter=3.2,
        h=3.0,
        operation="cut",
        targets=["GardenNodePCB"],
    )

    # 7. PRINTABLE PART 3 (SCREWLESS REPLACEMENT LID): ToroTraversableCap (Z = 197.0..218.0 mm)
    # Replaces stock Toro lid!
    # - Base flange sits on Toro rim at Z = 204.0 mm (154 x 154 mm) and tapers inward at -72.0 deg (18 deg gentle lawn ramp!)
    #   up to Z = 218.0 mm (+14.0 mm max crown above box rim -> 11.0 mm safety clearance under Luba 3's lowest 25 mm blade!).
    # - 4 screwless compliant T-lip snap legs (Z = 195..204 mm) click directly into the 130 x 130 mm Toro collar!
    # - Embeds JUP-IRR-ANT-24 2.4 GHz TM01 antenna elevated inside the crown (Z = 210.0 mm, ABOVE surrounding mud!)
    #   AND an angled 22-deg 24 GHz mmWave radar pocket behind the front (-Y) 1.6 mm rain-shedding sloped ASA bevel!
    add_rounded_box_step(
        commands,
        "sk_cap_dome",
        "ToroTraversableCap",
        z0=204.0,
        w=154.0,
        d=154.0,
        h=14.0,
        r=10.0,
        taper_deg=-71.0,
    )
    # Lower Toro throat sealing collar + 4 compliant screwless snap-in locking tabs (129.0 x 129.0 mm outer collar)
    add_rounded_box_step(
        commands,
        "sk_cap_collar",
        "CapCollar",
        z0=196.5,
        w=129.0,
        d=129.0,
        h=7.5,
        r=5.0,
        operation="join",
        targets=["ToroTraversableCap"],
    )
    for tab_x, tab_y, tw, td in [
        (-64.8, 0.0, 2.8, 36.0),
        (64.8, 0.0, 2.8, 36.0),
        (0.0, -64.8, 36.0, 2.8),
        (0.0, 64.8, 36.0, 2.8),
    ]:
        add_rounded_box_step(
            commands,
            f"sk_cap_snap_{tab_x}_{tab_y}",
            "CapSnap",
            z0=196.5,
            w=tw,
            d=td,
            h=2.6,
            r=0.8,
            operation="join",
            targets=["ToroTraversableCap"],
            cx=tab_x,
            cy=tab_y,
        )
    # Hollow underside RF & Radar dome cavity leaving 3.2 mm crush-proof crown & 1.6 mm front (-Y) mmWave radar window!
    add_rounded_box_step(
        commands,
        "sk_cap_hollow",
        "CapHollow",
        z0=196.0,
        w=118.0,
        d=118.0,
        h=11.0,
        r=4.0,
        operation="cut",
        targets=["ToroTraversableCap"],
    )
    # Elevated central pocket (Z = 206.5..214.3 mm) elevating the 64 x 76 mm 2.4 GHz TM01 + Locator Beacon PCB +6 mm above lawn grade!
    add_rounded_box_step(
        commands,
        "sk_cap_ant_vault",
        "CapAntVault",
        z0=206.5,
        w=65.2,
        d=77.2,
        h=7.8,
        r=2.2,
        operation="cut",
        targets=["ToroTraversableCap"],
    )
    # Stepped T-Flange Flush Top-Crown Optical Window (cy = +28.5 mm, directly above LED1 & LED2 upward 5050 strobes!)
    # Internal T-shoulder counterbore (Z = 214.0..215.6 mm, 24 x 12 mm) prevents Luba 3 wheel loads from pushing lens inward!
    add_rounded_box_step(
        commands,
        "sk_cap_lens_cbore",
        "CapLensCbore",
        z0=214.0,
        w=24.0,
        d=12.0,
        h=1.8,
        r=4.0,
        operation="cut",
        targets=["ToroTraversableCap"],
        cx=0.0,
        cy=28.5,
    )
    add_rounded_box_step(
        commands,
        "sk_cap_lens_port",
        "CapLensPort",
        z0=215.5,
        w=20.0,
        d=8.0,
        h=3.0,
        r=3.2,
        operation="cut",
        targets=["ToroTraversableCap"],
        cx=0.0,
        cy=28.5,
    )
    # Angled 24 GHz mmWave Radar Pocket (front -Y sloped bevel, cy = -49.5 mm -> leaves 1.6 mm sloped ASA radome!)
    add_rounded_box_step(
        commands,
        "sk_cap_mmwave_bay",
        "CapMmWaveBay",
        z0=204.5,
        w=38.0,
        d=16.0,
        h=7.2,
        r=1.8,
        operation="cut",
        targets=["ToroTraversableCap"],
        cx=0.0,
        cy=-49.5,
    )
    # Screwless snap-clips holding the 64 x 76 mm JUP-IRR-ANT-24 PCB at Z = 211.0..212.6 mm inside the elevated dome
    for a_idx, (ax, lip_dx) in enumerate([(-33.2, 1.1), (33.2, -1.1)], start=1):
        add_rounded_box_step(
            commands,
            f"sk_aclip_{a_idx}",
            f"AClip{a_idx}",
            z0=208.8,
            w=2.0,
            d=16.0,
            h=5.5,
            r=0.5,
            operation="join",
            targets=["ToroTraversableCap"],
            cx=ax,
            cy=0.0,
        )
        add_rounded_box_step(
            commands,
            f"sk_alip_{a_idx}",
            f"ALip{a_idx}",
            z0=209.2,
            w=2.0,
            d=14.0,
            h=1.6,
            r=0.4,
            operation="join",
            targets=["ToroTraversableCap"],
            cx=ax + lip_dx,
            cy=0.0,
        )

    # 7B. PRINTABLE PART 4: Flush Stepped T-Flange Clear UV-PC / Clear-PETG Upward Locator Light-Pipe Window (Z = 214.3..218.0 mm, dead-flush!)
    add_rounded_box_step(
        commands,
        "sk_lens_flange",
        "CapBeaconLens",
        z0=214.3,
        w=23.6,
        d=11.6,
        h=1.3,
        r=3.8,
        operation="new_body",
        cx=0.0,
        cy=28.5,
    )
    add_rounded_box_step(
        commands,
        "sk_lens_crown",
        "CapLensCrown",
        z0=215.6,
        w=19.7,
        d=7.7,
        h=2.4,
        r=3.0,
        operation="join",
        targets=["CapBeaconLens"],
        cx=0.0,
        cy=28.5,
    )

    # 8. Reference Elevated Patch Antenna + Dual Upward Locator Strobe PCB (64 x 76 x 1.6 mm at Z = 211.0..212.6 mm)
    add_rounded_box_step(
        commands,
        "sk_ant_pcb",
        "LidAntennaPCB",
        z0=211.0,
        w=64.0,
        d=76.0,
        h=1.6,
        r=2.0,
        operation="new_body",
    )
    # Reference Dual 5050 Upward Locator Strobe LEDs on LidAntennaPCB (Z = 212.6..214.1 mm, pointing straight UP through CapBeaconLens!)
    add_rounded_box_step(
        commands,
        "sk_led1_ref",
        "CapBeaconLEDsRef",
        z0=212.6,
        w=5.0,
        d=5.0,
        h=1.5,
        r=0.5,
        operation="new_body",
        cx=-5.5,
        cy=28.5,
    )
    add_rounded_box_step(
        commands,
        "sk_led2_ref",
        "CapBeaconLED2",
        z0=212.6,
        w=5.0,
        d=5.0,
        h=1.5,
        r=0.5,
        operation="join",
        targets=["CapBeaconLEDsRef"],
        cx=5.5,
        cy=28.5,
    )
    # 9. Reference Angled 24 GHz mmWave Module (HLK-LD2410B/C 34 x 12 x 3.2 mm inside the front sloped radome bay!)
    add_rounded_box_step(
        commands,
        "sk_mmwave_mod",
        "MmWaveRadarRef",
        z0=206.0,
        w=34.0,
        d=12.0,
        h=3.2,
        r=1.0,
        operation="new_body",
        cx=0.0,
        cy=-49.5,
    )

    commands.extend(
        [
            cmd("appearance.assign", bodies=["ToroPitRef"], color="#2d5a3c", opacity=0.20),
            cmd("appearance.assign", bodies=["Dual316LSoilProbes"], color="#c0c7d0", opacity=1.0),
            cmd("appearance.assign", bodies=["WaterValveRef"], color="#3b6ea5", opacity=0.55),
            cmd("appearance.assign", bodies=["TaperLockCradle"], color="#d9822b", opacity=1.0),
            cmd("appearance.assign", bodies=["DivingBellHood"], color="#4b3fbf", opacity=0.65),
            cmd("appearance.assign", bodies=["GardenNodePCB"], color="#16171d", opacity=1.0),
            cmd("appearance.assign", bodies=["ToroTraversableCap"], color="#236b3b", opacity=0.48),
            cmd("appearance.assign", bodies=["CapBeaconLens"], color="#ffd166", opacity=0.82),
            cmd("appearance.assign", bodies=["LidAntennaPCB"], color="#16171d", opacity=1.0),
            cmd("appearance.assign", bodies=["CapBeaconLEDsRef"], color="#fff3b0", opacity=1.0),
            cmd("appearance.assign", bodies=["MmWaveRadarRef"], color="#b42323", opacity=1.0),
            # Export printable STLs, 3MF kit (including multi-material CapBeaconLens!) & full STEP assembly
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "toro-traversable-cap.stl"),
                bodies=["ToroTraversableCap"],
                quality="fine",
            ),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "cap-beacon-lens.stl"),
                bodies=["CapBeaconLens"],
                quality="fine",
            ),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "diving-bell-hood.stl"),
                bodies=["DivingBellHood"],
                quality="fine",
            ),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "taper-lock-cradle.stl"),
                bodies=["TaperLockCradle"],
                quality="fine",
            ),
            cmd(
                "file.export_3mf",
                path=str(ENC_DIR / "toro-pit-printable-kit.3mf"),
                bodies=["ToroTraversableCap", "CapBeaconLens", "DivingBellHood", "TaperLockCradle"],
                quality="fine",
            ),
            cmd("file.export_step", path=str(ENC_DIR / "toro-pit-full-assembly.step")),
        ]
    )
    return {"commands": commands}


def build_mmwave_pod_script() -> dict:
    commands: list[dict] = []
    add_rounded_box_step(
        commands,
        "sk_pod_body",
        "MmWaveRadomePod",
        z0=0.0,
        w=48.0,
        d=34.0,
        h=66.0,
        r=4.0,
        operation="new_body",
    )
    add_rounded_box_step(
        commands,
        "sk_pod_cav",
        "PodCavity",
        z0=3.0,
        w=42.0,
        d=33.0,
        h=60.0,
        r=2.0,
        operation="cut",
        targets=["MmWaveRadomePod"],
        cx=0.0,
        cy=1.1,
    )
    add_rounded_box_step(
        commands,
        "sk_pod_visor",
        "PodVisor",
        z0=62.0,
        w=52.0,
        d=46.0,
        h=4.0,
        r=3.0,
        operation="join",
        targets=["MmWaveRadomePod"],
        cx=0.0,
        cy=-5.0,
    )
    commands.extend(
        [
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, -0.5], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_pod_pg7",
            ),
            cmd("sketch.circle.center", center=[0.0, 2.0], diameter=12.5),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_pod_pg7",
                distance=6.0,
                operation="cut",
                targets=["MmWaveRadomePod"],
            ),
        ]
    )
    add_rounded_box_step(
        commands,
        "sk_pod_ears",
        "PodEars",
        z0=8.0,
        w=72.0,
        d=4.0,
        h=50.0,
        r=1.5,
        operation="join",
        targets=["MmWaveRadomePod"],
        cx=0.0,
        cy=15.0,
    )
    commands.extend(
        [
            cmd("sketch.create", plane="XZ", offset=18.0, name="sk_ear_bolts"),
            cmd("sketch.circle.center", center=[-29.0, -33.0], diameter=4.5),
            cmd("sketch.circle.center", center=[29.0, -33.0], diameter=4.5),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_ear_bolts",
                distance=8.0,
                operation="cut",
                targets=["MmWaveRadomePod"],
            ),
            cmd("appearance.assign", bodies=["MmWaveRadomePod"], color="#4b3fbf", opacity=1.0),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "mmwave-radome-pod.stl"),
                bodies=["MmWaveRadomePod"],
                quality="fine",
            ),
            cmd("file.export_step", path=str(ENC_DIR / "mmwave-radome-pod.step")),
        ]
    )
    return {"commands": commands}


def main():
    ENC_DIR.mkdir(parents=True, exist_ok=True)
    renders = ENC_DIR / "renders"
    renders.mkdir(parents=True, exist_ok=True)

    pit_json = ENC_DIR / "toro-pit-assembly.script.json"
    pit_sc = ENC_DIR / "toro-pit-assembly.sc"
    pit_json.write_text(json.dumps(build_toro_pit_assembly_script(), indent=2))
    subprocess.run([SOLIDCRAFT, "run", str(pit_json), "--save", str(pit_sc)], check=True)

    pod_json = ENC_DIR / "mmwave-radome-pod.script.json"
    pod_sc = ENC_DIR / "mmwave-radome-pod.sc"
    pod_json.write_text(json.dumps(build_mmwave_pod_script(), indent=2))
    subprocess.run([SOLIDCRAFT, "run", str(pod_json), "--save", str(pod_sc)], check=True)

    subprocess.run(
        [
            SOLIDCRAFT,
            "snapshot",
            str(pit_sc),
            "--out",
            str(renders / "toro-pit-iso-xray.png"),
            "--width",
            "1600",
            "--height",
            "1200",
            "--view",
            "iso",
            "--quality",
            "fine",
            "--no-grid",
            "--body",
            "ToroPitRef:opacity=0.20,color=#2d5a3c",
            "--body",
            "ToroTraversableCap:opacity=0.45,color=#236b3b",
            "--body",
            "DivingBellHood:opacity=0.52,color=#4b3fbf",
        ],
        check=True,
    )
    subprocess.run(
        [
            SOLIDCRAFT,
            "snapshot",
            str(pit_sc),
            "--out",
            str(renders / "toro-pit-cross-section.png"),
            "--width",
            "1600",
            "--height",
            "1200",
            "--view",
            "right",
            "--section",
            "YZ",
            "--quality",
            "fine",
            "--no-grid",
        ],
        check=True,
    )
    subprocess.run(
        [
            SOLIDCRAFT,
            "snapshot",
            str(pod_sc),
            "--out",
            str(renders / "mmwave-radome-pod-iso.png"),
            "--width",
            "1200",
            "--height",
            "900",
            "--view",
            "iso",
            "--quality",
            "fine",
            "--no-grid",
        ],
        check=True,
    )
    print(
        "[OK] Screwless SolidCraft Toro 1012765 assembly + Luba-3-traversable cap + mmWave pod built & snapshotted."
    )


if __name__ == "__main__":
    main()
