#!/usr/bin/env python3
"""
100% Screwless Parametric SolidCraft CAD Generator for the Jupiter Garden Mini-16
Planter Submodule (17-Sector 16-Tube Silicone Pinch-Cam Rotary Selector + Dry Bell
+ Passive 316L Hairpin Pot Stake Clip).

Architecture:
  - 17 angular sectors (21.176 deg each): Sector 0 is the blank Home/All-Pinched park
    position (all 16 x 4x6 mm silicone sleeves pinched 100% shut); Sectors 1..16 align
    the single smooth release pocket over Tube k while the remaining 15 stay pinched.
  - 1x commercial 12 VDC RO normally-closed inlet solenoid (0-800 kPa) blocks static
    pressure when idle and depressurises to 0 kPa during stepper indexing — zero O-rings
    or 3D-printed wet pressure seals anywhere.
  - Upper Mini16DryBellCover snaps the 88 x 88 mm JUP-GARDEN-MINI-16 PCB upside-down
    inside a trapped-air dome above the drained lower pinch deck.
  - PotHairpinStake clips two Ø 2.0 x 90 mm Grade 316L stainless tines (12.0 mm pitch)
    directly onto each 4 mm (6 mm OD) micro-drip tube at the pot.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from pathlib import Path

SOLIDCRAFT = os.environ.get("SOLIDCRAFT_CLI") or shutil.which("solidcraft-cli") or "solidcraft-cli"
ENC_DIR = Path(__file__).resolve().parents[1] / "mini-16-enclosure"


def cmd(cmd_id: str, **params) -> dict:
    return {"command": cmd_id, "params": params}


def build_mini16_script() -> dict:
    commands: list[dict] = []

    # -------------------------------------------------------------------------
    # 1. PRINTABLE PART 1: Mini16StatorBase (Ø 130 mm, Z = 0..52 mm)
    # -------------------------------------------------------------------------
    commands.extend(
        [
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 0.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_stator_outer",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=130.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_stator_outer",
                distance=52.0,
                operation="new_body",
                body_name="Mini16StatorBase",
            ),
            # Inner pinch-anvil bore Ø 104.0 mm (R_anvil = 52.0 mm) from Z = 8..53 mm
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 8.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_stator_bore",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=104.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_stator_bore",
                distance=45.0,
                operation="cut",
                targets=["Mini16StatorBase"],
            ),
            # NEMA14 pancake stepper shaft pilot & 4 drain weep holes in floor (Z = -0.5..9 mm)
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, -0.5], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_stator_floor_holes",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=23.0),
            cmd("sketch.circle.center", center=[32.0, 0.0], diameter=5.5),
            cmd("sketch.circle.center", center=[-32.0, 0.0], diameter=5.5),
            cmd("sketch.circle.center", center=[0.0, 32.0], diameter=5.5),
            cmd("sketch.circle.center", center=[0.0, -32.0], diameter=5.5),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_stator_floor_holes",
                distance=10.0,
                operation="cut",
                targets=["Mini16StatorBase"],
            ),
        ]
    )

    # 16 vertical tube-guide cradles & lower inlet pass-through ports at Sectors 1..16 (Sector 0 @ -90 deg is ALL-PINCHED HOME!)
    commands.append(
        cmd(
            "sketch.create",
            plane={"origin": [0, 0, -0.5], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
            name="sk_tube_ports",
        )
    )
    tube_angles: list[float] = []
    for k in range(1, 17):
        ang = math.radians(-90.0 + k * (360.0 / 17.0))
        tube_angles.append(ang)
        tx = 51.2 * math.cos(ang)
        ty = 51.2 * math.sin(ang)
        commands.append(cmd("sketch.circle.center", center=[tx, ty], diameter=6.5))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_tube_ports",
            distance=50.0,
            operation="cut",
            targets=["Mini16StatorBase"],
        )
    )

    # 4 Screwless external snap-latch towers on Mini16StatorBase locking Mini16DryBellCover
    for l_idx, (lx, ly, lw, ld) in enumerate(
        [
            (66.2, 0.0, 4.0, 18.0),
            (-66.2, 0.0, 4.0, 18.0),
            (0.0, 66.2, 18.0, 4.0),
            (0.0, -66.2, 18.0, 4.0),
        ],
        start=1,
    ):
        commands.extend(
            [
                cmd(
                    "sketch.create",
                    plane={"origin": [0, 0, 42.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                    name=f"sk_base_latch_{l_idx}",
                ),
                cmd(
                    "sketch.rectangle.rounded",
                    p0=[lx - lw / 2.0, ly - ld / 2.0],
                    p1=[lx + lw / 2.0, ly + ld / 2.0],
                    radius=1.0,
                ),
                cmd("sketch.finish"),
                cmd(
                    "solid.extrude",
                    sketch=f"sk_base_latch_{l_idx}",
                    distance=15.0,
                    operation="join",
                    targets=["Mini16StatorBase"],
                ),
            ]
        )

    # 1B. Reference 16 x 4x6 mm Silicone Pinch Sleeves standing in Sectors 1..16 (Z = 2..46 mm)
    commands.append(
        cmd(
            "sketch.create",
            plane={"origin": [0, 0, 2.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
            name="sk_silicone_tubes",
        )
    )
    for ang in tube_angles:
        tx = 51.0 * math.cos(ang)
        ty = 51.0 * math.sin(ang)
        commands.append(cmd("sketch.circle.center", center=[tx, ty], diameter=5.8))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_silicone_tubes",
            distance=44.0,
            operation="new_body",
            body_name="SiliconePinchTubesRef",
        )
    )

    # -------------------------------------------------------------------------
    # 2. PRINTABLE PART 2: Mini16NotchCamRotor (Ø 99.0 mm pinch rim, Z = 15..35 mm)
    #    Pinches 15 tubes shut; single release pocket @ Sector 1 (+111.18 deg shown open!)
    # -------------------------------------------------------------------------
    sel_ang = tube_angles[0]
    nx = 50.0 * math.cos(sel_ang)
    ny = 50.0 * math.sin(sel_ang)
    commands.extend(
        [
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 15.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_cam_rotor",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=97.2),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_cam_rotor",
                distance=20.0,
                operation="new_body",
                body_name="Mini16NotchCamRotor",
            ),
            # Single smooth tube-release notch + central Ø 5.0 mm stepper D-shaft bore + Hall magnet pocket
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 14.5], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_cam_cuts",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=5.1),
            cmd("sketch.circle.center", center=[nx, ny], diameter=15.0),
            cmd("sketch.circle.center", center=[0.0, -40.0], diameter=6.2),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_cam_cuts",
                distance=21.0,
                operation="cut",
                targets=["Mini16NotchCamRotor"],
            ),
        ]
    )

    # -------------------------------------------------------------------------
    # 3. PRINTABLE PART 3: Mini16DryBellCover (Ø 136 mm screwless upper diving-bell dome, Z = 50..94 mm)
    # -------------------------------------------------------------------------
    commands.extend(
        [
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 50.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_bell_cover",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=136.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_bell_cover",
                distance=44.0,
                taper=-4.0,
                operation="new_body",
                body_name="Mini16DryBellCover",
            ),
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 49.5], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_bell_inner",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=124.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_bell_inner",
                distance=40.5,
                operation="cut",
                targets=["Mini16DryBellCover"],
            ),
            # Stepped T-flange top locator window port (Z = 89.5..94.5 mm)
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 89.5], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_mini_lens_cbore",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=16.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_mini_lens_cbore",
                distance=2.0,
                operation="cut",
                targets=["Mini16DryBellCover"],
            ),
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 91.2], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_mini_lens_port",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=12.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_mini_lens_port",
                distance=3.5,
                operation="cut",
                targets=["Mini16DryBellCover"],
            ),
        ]
    )

    # 4 Screwless PCB guide bosses (71.0 x 71.0 mm -> ±35.5 mm matching JUP-GARDEN-MINI-16 H1..H4!)
    pcb_pts = [(-35.5, -35.5), (35.5, -35.5), (-35.5, 35.5), (35.5, 35.5)]
    commands.append(
        cmd(
            "sketch.create",
            plane={"origin": [0, 0, 78.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
            name="sk_mini_pcb_bosses",
        )
    )
    for bx, by in pcb_pts:
        commands.append(cmd("sketch.circle.center", center=[bx, by], diameter=7.2))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_mini_pcb_bosses",
            distance=12.0,
            operation="join",
            targets=["Mini16DryBellCover"],
        )
    )
    commands.append(
        cmd(
            "sketch.create",
            plane={"origin": [0, 0, 74.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
            name="sk_mini_pcb_pins",
        )
    )
    for bx, by in pcb_pts:
        commands.append(cmd("sketch.circle.center", center=[bx, by], diameter=2.95))
    commands.append(cmd("sketch.finish"))
    commands.append(
        cmd(
            "solid.extrude",
            sketch="sk_mini_pcb_pins",
            distance=4.2,
            operation="join",
            targets=["Mini16DryBellCover"],
        )
    )

    # 3B. Flush Clear T-Flange Locator Window: Mini16BeaconLens
    commands.extend(
        [
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 89.8], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_mlens_base",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=15.6),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_mlens_base",
                distance=1.5,
                operation="new_body",
                body_name="Mini16BeaconLens",
            ),
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 91.3], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_mlens_top",
            ),
            cmd("sketch.circle.center", center=[0.0, 0.0], diameter=11.7),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_mlens_top",
                distance=2.7,
                operation="join",
                targets=["Mini16BeaconLens"],
            ),
        ]
    )

    # 3C. Reference JUP-GARDEN-MINI-16 PCB (88 x 88 x 1.6 mm, r = 10 mm) at Z = 76.4..78.0 mm
    commands.extend(
        [
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 76.4], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_mini_pcb_ref",
            ),
            cmd("sketch.rectangle.rounded", p0=[-44.0, -44.0], p1=[44.0, 44.0], radius=10.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_mini_pcb_ref",
                distance=1.6,
                operation="new_body",
                body_name="Mini16NodePCBRef",
            ),
        ]
    )

    # -------------------------------------------------------------------------
    # 4. PRINTABLE PART 4: PotHairpinStake (16x per unit — 12 mm pitch 316L rod + 4 mm drip clip)
    #    Positioned alongside at X = +95 mm for visual scale & separate STL export!
    # -------------------------------------------------------------------------
    sx = 95.0
    commands.extend(
        [
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 16.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_stake_head",
            ),
            cmd("sketch.rectangle.rounded", p0=[sx - 11.0, -5.5], p1=[sx + 13.0, 5.5], radius=2.5),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_stake_head",
                distance=14.0,
                operation="new_body",
                body_name="PotHairpinStake",
            ),
            # Two Ø 2.05 mm press-fit bores at 12.0 mm pitch + Ø 6.2 mm 4mm-drip-tube snap collar
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, 15.5], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_stake_bores",
            ),
            cmd("sketch.circle.center", center=[sx - 6.0, 0.0], diameter=2.05),
            cmd("sketch.circle.center", center=[sx + 6.0, 0.0], diameter=2.05),
            cmd("sketch.circle.center", center=[sx + 10.2, 0.0], diameter=5.8),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_stake_bores",
                distance=15.0,
                operation="cut",
                targets=["PotHairpinStake"],
            ),
            # Reference 2 x Ø 2.0 x 70 mm Grade 316L Hairpin Tines extending down into pot soil
            cmd(
                "sketch.create",
                plane={"origin": [0, 0, -52.0], "x_dir": [1, 0, 0], "y_dir": [0, 1, 0]},
                name="sk_stake_tines",
            ),
            cmd("sketch.circle.center", center=[sx - 6.0, 0.0], diameter=2.0),
            cmd("sketch.circle.center", center=[sx + 6.0, 0.0], diameter=2.0),
            cmd("sketch.finish"),
            cmd(
                "solid.extrude",
                sketch="sk_stake_tines",
                distance=78.0,
                operation="new_body",
                body_name="Pot316LTinesRef",
            ),
        ]
    )

    commands.extend(
        [
            cmd("appearance.assign", bodies=["Mini16StatorBase"], color="#2d5a3c", opacity=0.45),
            cmd(
                "appearance.assign", bodies=["SiliconePinchTubesRef"], color="#6bc5d2", opacity=0.85
            ),
            cmd("appearance.assign", bodies=["Mini16NotchCamRotor"], color="#d9822b", opacity=1.0),
            cmd("appearance.assign", bodies=["Mini16DryBellCover"], color="#4b3fbf", opacity=0.45),
            cmd("appearance.assign", bodies=["Mini16BeaconLens"], color="#ffd166", opacity=0.90),
            cmd("appearance.assign", bodies=["Mini16NodePCBRef"], color="#16171d", opacity=1.0),
            cmd("appearance.assign", bodies=["PotHairpinStake"], color="#236b3b", opacity=1.0),
            cmd("appearance.assign", bodies=["Pot316LTinesRef"], color="#c0c7d0", opacity=1.0),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "mini16-stator-base.stl"),
                bodies=["Mini16StatorBase"],
                quality="fine",
            ),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "mini16-notch-cam-rotor.stl"),
                bodies=["Mini16NotchCamRotor"],
                quality="fine",
            ),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "mini16-dry-bell-cover.stl"),
                bodies=["Mini16DryBellCover"],
                quality="fine",
            ),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "mini16-beacon-lens.stl"),
                bodies=["Mini16BeaconLens"],
                quality="fine",
            ),
            cmd(
                "file.export_stl",
                path=str(ENC_DIR / "pot-hairpin-stake.stl"),
                bodies=["PotHairpinStake"],
                quality="fine",
            ),
            cmd(
                "file.export_3mf",
                path=str(ENC_DIR / "mini16-printable-kit.3mf"),
                bodies=[
                    "Mini16StatorBase",
                    "Mini16NotchCamRotor",
                    "Mini16DryBellCover",
                    "Mini16BeaconLens",
                    "PotHairpinStake",
                ],
                quality="fine",
            ),
            cmd("file.export_step", path=str(ENC_DIR / "mini16-full-assembly.step")),
        ]
    )
    return {"commands": commands}


def main() -> None:
    ENC_DIR.mkdir(parents=True, exist_ok=True)
    renders = ENC_DIR / "renders"
    renders.mkdir(parents=True, exist_ok=True)

    script_json = ENC_DIR / "mini16-planter.script.json"
    sc_path = ENC_DIR / "mini16-planter-assembly.sc"
    script_json.write_text(json.dumps(build_mini16_script(), indent=2))
    subprocess.run([SOLIDCRAFT, "run", str(script_json), "--save", str(sc_path)], check=True)
    script_json.unlink(missing_ok=True)

    subprocess.run(
        [
            SOLIDCRAFT,
            "snapshot",
            str(sc_path),
            "--out",
            str(renders / "mini16-iso-xray.png"),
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
            "Mini16StatorBase:opacity=0.38,color=#2d5a3c",
            "--body",
            "Mini16DryBellCover:opacity=0.36,color=#4b3fbf",
        ],
        check=True,
    )
    subprocess.run(
        [
            SOLIDCRAFT,
            "snapshot",
            str(sc_path),
            "--out",
            str(renders / "mini16-cross-section.png"),
            "--width",
            "1600",
            "--height",
            "1200",
            "--view",
            "front",
            "--section",
            "XZ",
            "--quality",
            "fine",
            "--no-grid",
        ],
        check=True,
    )
    print("[OK] Built SolidCraft Mini-16 Planter Pinch-Cam Puck + PotHairpinStake CAD & renders.")


if __name__ == "__main__":
    main()
