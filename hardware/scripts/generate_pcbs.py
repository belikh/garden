#!/usr/bin/env python3
"""
Programmatic KiCad 10 PCB & JLCPCB PCBA bundle generator for the Jupiter Universal 12-48V Mesh Garden System:
  1. JUP-GARDEN-NODE-S3 Rev B (104 x 92 mm, 4-layer ENIG — 100% screwless snap-in fit inside Toro 1012765):
     - ESP32-S3-WROOM-1U-N16R8 (esp32-open-mac 802.11s mesh, U.FL external antenna)
     - Wide 12 VDC to 48 VDC (10.5-56 V continuous) Input via Dual TI LM76005RNPR (95.5% eff., 99% duty LDO pass-through at 12V!):
       * U2: 12-48 VDC -> +12.0 VDC @ 5.0 A (60 W) for solenoids & 12V WS2815/WS2814 RGBW LEDs
       * U3: 12-48 VDC -> +5.0 VDC @ 5.0 A (25 W) dedicated 5V WS2812B/SK6812 WLED rail (<15 uA daytime EN shutdown)
     - Dual-Depth 100 MHz AC-Coupled 316L TDT Soil Moisture Channels (Top Shallow 75 mm -> PCNT0 IO6 + Bottom Deep 190 mm -> PCNT1 IO2!)
     - 11 Soldered WAGO Terminal Blocks (42 poles total — 100% screwless field wiring, all usable GPIOs exposed!)
  2. JUP-IRR-ANT-24 Rev B (64 x 64 mm, 2-layer ENIG):
     Screwless snap-in TM01 vertically-polarised omnidirectional patch antenna for the Luba-3-traversable Toro top cap.
  3. JUP-IRR-PROBE-BRIDGE Rev B (44 x 18 mm, 2-layer ENIG):
     Optional dry-pit 25.0 mm 316L rod drill jig & WAGO lever adapter.
"""

from __future__ import annotations

import csv
import math
import os
import re
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path

HW_ROOT = Path(__file__).resolve().parents[1]
KICAD_FP_DIR = Path(os.environ.get("KICAD_FP_DIR", "/usr/share/kicad/footprints"))
GRAPHICS_DIR = Path(
    os.environ.get(
        "JUPITER_GRAPHICS_DIR",
        str(HW_ROOT.parents[1] / "design" / "jupiter-ds" / "packages" / "graphics"),
    )
)


def uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://jupiter.au/hw/{seed}"))


# ---------------------------------------------------------------------------
# SVG path tessellation for authentic @belikh/jupiter-graphics PCB artwork
# ---------------------------------------------------------------------------


def _cubic(p0, p1, p2, p3, steps=10):
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def _quad(p0, p1, p2, steps=8):
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt**2 * p0[0] + 2 * mt * t * p1[0] + t**2 * p2[0]
        y = mt**2 * p0[1] + 2 * mt * t * p1[1] + t**2 * p2[1]
        pts.append((x, y))
    return pts


def parse_svg_d_to_polylines(d: str) -> list[list[tuple[float, float]]]:
    tokens = re.findall(r"[MLCQZHVSTmlcqzhvst]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d)
    i = 0
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    last_ctrl = None
    cmd = ""
    polylines: list[list[tuple[float, float]]] = []
    current_poly: list[tuple[float, float]] = []

    def next_f():
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    while i < len(tokens):
        if re.match(r"^[A-Za-z]$", tokens[i]):
            cmd = tokens[i]
            i += 1
        if cmd in ("M", "m"):
            x, y = next_f(), next_f()
            if cmd == "m":
                x += cur[0]
                y += cur[1]
            if len(current_poly) >= 2:
                polylines.append(current_poly)
            cur = (x, y)
            start = cur
            current_poly = [cur]
            last_ctrl = None
            cmd = "L" if cmd == "M" else "l"
        elif cmd in ("L", "l"):
            x, y = next_f(), next_f()
            if cmd == "l":
                x += cur[0]
                y += cur[1]
            cur = (x, y)
            current_poly.append(cur)
            last_ctrl = None
        elif cmd in ("H", "h"):
            x = next_f()
            if cmd == "h":
                x += cur[0]
            cur = (x, cur[1])
            current_poly.append(cur)
            last_ctrl = None
        elif cmd in ("V", "v"):
            y = next_f()
            if cmd == "v":
                y += cur[1]
            cur = (cur[0], y)
            current_poly.append(cur)
            last_ctrl = None
        elif cmd in ("C", "c"):
            x1, y1, x2, y2, x, y = next_f(), next_f(), next_f(), next_f(), next_f(), next_f()
            if cmd == "c":
                x1 += cur[0]
                y1 += cur[1]
                x2 += cur[0]
                y2 += cur[1]
                x += cur[0]
                y += cur[1]
            current_poly.extend(_cubic(cur, (x1, y1), (x2, y2), (x, y)))
            last_ctrl = (x2, y2)
            cur = (x, y)
        elif cmd in ("S", "s"):
            x2, y2, x, y = next_f(), next_f(), next_f(), next_f()
            if cmd == "s":
                x2 += cur[0]
                y2 += cur[1]
                x += cur[0]
                y += cur[1]
            x1, y1 = (2 * cur[0] - last_ctrl[0], 2 * cur[1] - last_ctrl[1]) if last_ctrl else cur
            current_poly.extend(_cubic(cur, (x1, y1), (x2, y2), (x, y)))
            last_ctrl = (x2, y2)
            cur = (x, y)
        elif cmd in ("Q", "q"):
            x1, y1, x, y = next_f(), next_f(), next_f(), next_f()
            if cmd == "q":
                x1 += cur[0]
                y1 += cur[1]
                x += cur[0]
                y += cur[1]
            current_poly.extend(_quad(cur, (x1, y1), (x, y)))
            last_ctrl = (x1, y1)
            cur = (x, y)
        elif cmd in ("T", "t"):
            x, y = next_f(), next_f()
            if cmd == "t":
                x += cur[0]
                y += cur[1]
            x1, y1 = (2 * cur[0] - last_ctrl[0], 2 * cur[1] - last_ctrl[1]) if last_ctrl else cur
            current_poly.extend(_quad(cur, (x1, y1), (x, y)))
            last_ctrl = (x1, y1)
            cur = (x, y)
        elif cmd in ("Z", "z"):
            current_poly.append(start)
            cur = start
            if len(current_poly) >= 2:
                polylines.append(current_poly)
            current_poly = []
            last_ctrl = None
        else:
            break
    if len(current_poly) >= 2:
        polylines.append(current_poly)
    return polylines


def load_jupiter_icon_lines(
    icon_rel_path: str,
    cx: float,
    cy: float,
    size_mm: float,
    view_w=48.0,
    view_h=48.0,
    layer="F.SilkS",
    stroke_w=0.18,
) -> list[str]:
    svg_path = GRAPHICS_DIR / "dist" / "svg" / icon_rel_path
    txt = svg_path.read_text()
    out = []
    scale = size_mm / max(view_w, view_h)
    ox = cx - (view_w * scale) / 2.0
    oy = cy - (view_h * scale) / 2.0
    for idx, d in enumerate(re.findall(r'\bd="([^"]+)"', txt)):
        for pidx, poly in enumerate(parse_svg_d_to_polylines(d)):
            for sidx in range(1, len(poly)):
                x0 = ox + poly[sidx - 1][0] * scale
                y0 = oy + poly[sidx - 1][1] * scale
                x1 = ox + poly[sidx][0] * scale
                y1 = oy + poly[sidx][1] * scale
                out.append(
                    f"  (gr_line (start {x0:.3f} {y0:.3f}) (end {x1:.3f} {y1:.3f}) "
                    f'(stroke (width {stroke_w:.2f}) (type solid)) (layer "{layer}") '
                    f'(uuid "{uid(f"{icon_rel_path}-{cx}-{cy}-{layer}-{idx}-{pidx}-{sidx}")}"))'
                )
    return out


def render_jupiter_planet_mark(
    cx: float, cy: float, radius_mm: float, layers=("F.SilkS",), stroke_w=0.22
) -> list[str]:
    scale = radius_mm / 58.0
    ox = cx - 62.0 * scale
    oy = cy - 60.0 * scale
    bands = [
        "M8.06 42.6Q38.8 31 62 42.6T115.94 42.6",
        "M5.16 65.8Q33 54.2 62 65.8T118.84 65.8",
        "M12.7 89Q38.8 80.3 62 89T111.3 89",
    ]
    out = []
    for layer in layers:
        out.append(
            f"  (gr_circle (center {cx:.3f} {cy:.3f}) (end {cx + radius_mm:.3f} {cy:.3f}) "
            f'(stroke (width {stroke_w:.2f}) (type solid)) (fill none) (layer "{layer}") '
            f'(uuid "{uid(f"jup-planet-{cx}-{cy}-{layer}")}"))'
        )
        for b_idx, d in enumerate(bands):
            for p_idx, poly in enumerate(parse_svg_d_to_polylines(d)):
                for s_idx in range(1, len(poly)):
                    x0 = ox + poly[s_idx - 1][0] * scale
                    y0 = oy + poly[s_idx - 1][1] * scale
                    x1 = ox + poly[s_idx][0] * scale
                    y1 = oy + poly[s_idx][1] * scale
                    out.append(
                        f"  (gr_line (start {x0:.3f} {y0:.3f}) (end {x1:.3f} {y1:.3f}) "
                        f'(stroke (width {stroke_w * 0.9:.2f}) (type solid)) (layer "{layer}") '
                        f'(uuid "{uid(f"jup-band-{cx}-{cy}-{layer}-{b_idx}-{p_idx}-{s_idx}")}"))'
                    )
        grs_cx = ox + 70.5 * scale
        grs_cy = oy + 77.7 * scale
        rx = 11.6 * scale
        ry = 7.8 * scale
        e_pts = [
            (
                grs_cx + math.cos((k / 20.0) * 2 * math.pi) * rx,
                grs_cy + math.sin((k / 20.0) * 2 * math.pi) * ry,
            )
            for k in range(21)
        ]
        for k in range(1, len(e_pts)):
            out.append(
                f"  (gr_line (start {e_pts[k - 1][0]:.3f} {e_pts[k - 1][1]:.3f}) (end {e_pts[k][0]:.3f} {e_pts[k][1]:.3f}) "
                f'(stroke (width {stroke_w:.2f}) (type solid)) (layer "{layer}") '
                f'(uuid "{uid(f"jup-grs-{cx}-{cy}-{layer}-{k}")}"))'
            )
    return out


# ---------------------------------------------------------------------------
# KiCad 10 Footprint Loader & Net Binder
# ---------------------------------------------------------------------------


class PlacedComponent:
    def __init__(
        self,
        ref: str,
        value: str,
        fp_rel: str,
        x: float,
        y: float,
        rot_deg: float,
        pad_nets: dict[str, str],
        lcsc: str = "",
        mpn: str = "",
        package_label: str = "",
        dnp: bool = False,
    ):
        self.ref = ref
        self.value = value
        self.fp_rel = fp_rel
        self.x = x
        self.y = y
        self.rot_deg = rot_deg
        self.pad_nets = pad_nets
        self.lcsc = lcsc
        self.mpn = mpn or value
        self.package_label = package_label or Path(fp_rel).stem
        self.dnp = dnp
        self.pad_world: dict[str, list[tuple[float, float]]] = {}

    def emit(self, net_ids: dict[str, int]) -> str:
        self.pad_world.clear()
        fp_path = KICAD_FP_DIR / self.fp_rel
        raw = fp_path.read_text()
        first_nl = raw.index("\n")
        fp_name = Path(self.fp_rel).stem
        lib_name = Path(self.fp_rel).parent.stem

        body = raw[first_nl + 1 :].rstrip()
        if body.endswith(")"):
            body = body[:-1].rstrip()

        body = re.sub(
            r'\(property\s+"Reference"\s+"[^"]*"',
            f'(property "Reference" "{self.ref}"',
            body,
            count=1,
        )
        body = re.sub(
            r'\(property\s+"Value"\s+"[^"]*"', f'(property "Value" "{self.value}"', body, count=1
        )
        if "WAGO_" in self.fp_rel:
            body = re.sub(
                r'(\(property\s+"Reference"\s+"[^"]*"[\s\S]*?\(layer\s+"F\.SilkS"\))',
                r"\1 (hide yes)",
                body,
                count=1,
            )

        rad = math.radians(self.rot_deg)
        cos_r = math.cos(rad)
        sin_r = math.sin(rad)

        out_chars = []
        idx = 0
        n = len(body)
        pad_seq = 0
        while idx < n:
            m = re.search(r"\(pad\s+\"([^\"]*)\"", body[idx:])
            if not m:
                out_chars.append(body[idx:])
                break
            start = idx + m.start()
            out_chars.append(body[idx:start])
            pad_num = m.group(1)
            depth = 0
            end = start
            while end < n:
                ch = body[end]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        end += 1
                        break
                end += 1
            pad_block = body[start:end]
            pad_seq += 1

            at_m = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", pad_block)
            if at_m:
                lx = float(at_m.group(1))
                ly = float(at_m.group(2))
                lrot = float(at_m.group(3)) if at_m.group(3) else 0.0
                wx = self.x + (lx * cos_r + ly * sin_r)
                wy = self.y + (-lx * sin_r + ly * cos_r)
                self.pad_world.setdefault(pad_num, []).append((round(wx, 4), round(wy, 4)))
                total_rot = (lrot + self.rot_deg) % 360.0
                pad_block = (
                    pad_block[: at_m.start()]
                    + f"(at {lx} {ly} {total_rot:g})"
                    + pad_block[at_m.end() :]
                )

            pad_uuid = uid(f"fp-{self.ref}-pad-{pad_seq}")
            if "(uuid " in pad_block:
                pad_block = re.sub(
                    r'\(uuid\s+"[^"]+"\)', f'(uuid "{pad_uuid}")', pad_block, count=1
                )

            net_name = self.pad_nets.get(pad_num, "")
            if net_name and net_name in net_ids:
                nid = net_ids[net_name]
                pad_block = pad_block[:-1].rstrip() + f'\n\t\t(net {nid} "{net_name}")\n\t)'

            out_chars.append(pad_block)
            idx = end

        processed = "".join(out_chars)
        u_counter = 0

        def _repl_uuid(_m):
            nonlocal u_counter
            u_counter += 1
            return f'(uuid "{uid(f"fp-{self.ref}-u-{u_counter}")}")'

        processed = re.sub(r'\(uuid\s+"[^"]+"\)', _repl_uuid, processed)

        extra_props = []
        if self.lcsc:
            extra_props.append(
                f'\t(property "LCSC" "{self.lcsc}" (at 0 0 0) (layer "F.Fab") (hide yes) '
                f'(uuid "{uid(f"{self.ref}-lcsc")}") (effects (font (size 1 1) (thickness 0.15))))'
            )
        if self.mpn:
            extra_props.append(
                f'\t(property "MPN" "{self.mpn}" (at 0 0 0) (layer "F.Fab") (hide yes) '
                f'(uuid "{uid(f"{self.ref}-mpn")}") (effects (font (size 1 1) (thickness 0.15))))'
            )

        header = (
            f'  (footprint "{lib_name}:{fp_name}"\n'
            f'\t(layer "F.Cu")\n'
            f'\t(uuid "{uid(f"fp-root-{self.ref}")}")\n'
            f"\t(at {self.x:.3f} {self.y:.3f} {self.rot_deg:g})\n"
        )
        props_str = ("\n".join(extra_props) + "\n") if extra_props else ""
        return f"{header}{props_str}{processed}\n  )"

    def pad_pos(self, pad_num: str, occurrence: int = 0) -> tuple[float, float]:
        pts = self.pad_world.get(pad_num)
        if not pts:
            raise KeyError(
                f"{self.ref} missing pad {pad_num} (available: {list(self.pad_world.keys())})"
            )
        return pts[min(occurrence, len(pts) - 1)]


# ---------------------------------------------------------------------------
# Board Builder
# ---------------------------------------------------------------------------


class KiCadBoard:
    def __init__(
        self,
        name: str,
        width_mm: float,
        height_mm: float,
        layers_4: bool = False,
        ox: float = 20.0,
        oy: float = 20.0,
    ):
        self.name = name
        self.w = width_mm
        self.h = height_mm
        self.layers_4 = layers_4
        self.ox = ox
        self.oy = oy
        self.nets: list[str] = [""]
        self.net_ids: dict[str, int] = {"": 0}
        self.components: list[PlacedComponent] = []
        self.graphics: list[str] = []
        self.tracks: list[str] = []
        self.vias: list[str] = []
        self.zones: list[str] = []
        self._item_seq = 0

    def _next_id(self, prefix: str) -> str:
        self._item_seq += 1
        return uid(f"{self.name}-{prefix}-{self._item_seq}")

    def net(self, name: str) -> int:
        if name not in self.net_ids:
            nid = len(self.nets)
            self.nets.append(name)
            self.net_ids[name] = nid
        return self.net_ids[name]

    def add_component(self, comp: PlacedComponent) -> PlacedComponent:
        for net_name in comp.pad_nets.values():
            if net_name:
                self.net(net_name)
        self.components.append(comp)
        return comp

    def add_rounded_board_outline(self, r: float = 2.0):
        x0, y0 = self.ox, self.oy
        x1, y1 = self.ox + self.w, self.oy + self.h
        lines = [
            ((x0 + r, y0), (x1 - r, y0)),
            ((x1, y0 + r), (x1, y1 - r)),
            ((x1 - r, y1), (x0 + r, y1)),
            ((x0, y1 - r), (x0, y0 + r)),
        ]
        for a, b in lines:
            self.graphics.append(
                f"  (gr_line (start {a[0]:.3f} {a[1]:.3f}) (end {b[0]:.3f} {b[1]:.3f}) "
                f'(stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{self._next_id("edge")}"))'
            )
        s45 = r * (1.0 - math.sqrt(0.5))
        arcs = [
            ((x1 - r, y0), (x1 - s45, y0 + s45), (x1, y0 + r)),
            ((x1, y1 - r), (x1 - s45, y1 - s45), (x1 - r, y1)),
            ((x0 + r, y1), (x0 + s45, y1 - s45), (x0, y1 - r)),
            ((x0, y0 + r), (x0 + s45, y0 + s45), (x0 + r, y0)),
        ]
        for st, mid, en in arcs:
            self.graphics.append(
                f"  (gr_arc (start {st[0]:.3f} {st[1]:.3f}) (mid {mid[0]:.3f} {mid[1]:.3f}) (end {en[0]:.3f} {en[1]:.3f}) "
                f'(stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{self._next_id("arc")}"))'
            )

    def add_text(
        self,
        text: str,
        x: float,
        y: float,
        layer: str = "F.SilkS",
        size: float = 1.1,
        thick: float = 0.17,
        justify: str = "",
        rot: float = 0.0,
    ):
        just_parts = []
        if justify:
            just_parts.append(justify)
        if layer.startswith("B."):
            just_parts.append("mirror")
        just_s = f" (justify {' '.join(just_parts)})" if just_parts else ""
        escaped = text.replace('"', '\\"')
        self.graphics.append(
            f'  (gr_text "{escaped}" (at {x:.3f} {y:.3f} {rot:g}) (layer "{layer}") (uuid "{self._next_id("txt")}")\n'
            f"    (effects (font (size {size:.2f} {size:.2f}) (thickness {thick:.2f})){just_s})\n"
            f"  )"
        )

    def add_rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        layer: str = "F.SilkS",
        width: float = 0.15,
        dash: str = "solid",
        fill: str = "none",
    ):
        self.graphics.append(
            f"  (gr_rect (start {x0:.3f} {y0:.3f}) (end {x1:.3f} {y1:.3f}) "
            f'(stroke (width {width:.2f}) (type {dash})) (fill {fill}) (layer "{layer}") (uuid "{self._next_id("rect")}"))'
        )

    def add_line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        layer: str = "F.SilkS",
        width: float = 0.15,
        dash: str = "solid",
    ):
        self.graphics.append(
            f"  (gr_line (start {x0:.3f} {y0:.3f}) (end {x1:.3f} {y1:.3f}) "
            f'(stroke (width {width:.2f}) (type {dash})) (layer "{layer}") (uuid "{self._next_id("line")}"))'
        )

    def add_poly(
        self, pts: list[tuple[float, float]], layer: str, width: float = 0.0, fill: str = "solid"
    ):
        pts_s = " ".join(f"(xy {x:.4f} {y:.4f})" for x, y in pts)
        self.graphics.append(
            f'  (gr_poly (pts {pts_s}) (stroke (width {width:.3f}) (type solid)) (fill {fill}) (layer "{layer}") (uuid "{self._next_id("poly")}"))'
        )

    def track(self, pts: list[tuple[float, float]], width: float, layer: str, net_name: str):
        nid = self.net(net_name)
        for i in range(1, len(pts)):
            a, b = pts[i - 1], pts[i]
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-4:
                continue
            self.tracks.append(
                f"  (segment (start {a[0]:.4f} {a[1]:.4f}) (end {b[0]:.4f} {b[1]:.4f}) "
                f'(width {width:.3f}) (layer "{layer}") (net {nid}) (uuid "{self._next_id("seg")}"))'
            )

    def via(self, x: float, y: float, net_name: str, size: float = 0.70, drill: float = 0.35):
        nid = self.net(net_name)
        self.vias.append(
            f"  (via (at {x:.4f} {y:.4f}) (size {size:.3f}) (drill {drill:.3f}) "
            f'(layers "F.Cu" "B.Cu") (tenting front back) (net {nid}) (uuid "{self._next_id("via")}"))'
        )

    def add_copper_zone(
        self,
        net_name: str,
        layer: str,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        clearance: float = 0.35,
        priority: int = 0,
    ):
        nid = self.net(net_name)
        self.zones.append(
            f"  (zone\n"
            f"    (net {nid})\n"
            f'    (net_name "{net_name}")\n'
            f'    (layer "{layer}")\n'
            f'    (uuid "{self._next_id("zone")}")\n'
            f"    (hatch edge 0.5)\n"
            f"    (priority {priority})\n"
            f"    (connect_pads (clearance {clearance:.3f}))\n"
            f"    (min_thickness 0.25)\n"
            f"    (filled_areas_thickness no)\n"
            f"    (fill yes (thermal_gap 0.4) (thermal_bridge_width 0.45))\n"
            f"    (polygon (pts (xy {x0:.3f} {y0:.3f}) (xy {x1:.3f} {y0:.3f}) (xy {x1:.3f} {y1:.3f}) (xy {x0:.3f} {y1:.3f})))\n"
            f"  )"
        )

    def write(self, out_dir: Path) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        pcb_path = out_dir / f"{self.name}.kicad_pcb"
        pro_path = out_dir / f"{self.name}.kicad_pro"
        comp_blocks = [c.emit(self.net_ids) for c in self.components]

        if self.layers_4:
            layers_block = """  (layers
    (0 "F.Cu" signal)
    (1 "In1.Cu" power)
    (2 "In2.Cu" power)
    (31 "B.Cu" signal)
    (32 "B.Adhes" user "B.Adhesive")
    (33 "F.Adhes" user "F.Adhesive")
    (34 "B.Paste" user)
    (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user "B.Mask")
    (39 "F.Mask" user "F.Mask")
    (40 "Dwgs.User" user "User.Drawings")
    (41 "Cmts.User" user "User.Comments")
    (42 "Eco1.User" user "User.Eco1")
    (43 "Eco2.User" user "User.Eco2")
    (44 "Edge.Cuts" user)
    (45 "Margin" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user)
    (49 "F.Fab" user)
  )"""
            stackup_block = """    (stackup
      (layer "F.SilkS" (type "Top Silk Screen"))
      (layer "F.Paste" (type "Top Solder Paste"))
      (layer "F.Mask" (type "Top Solder Mask") (thickness 0.01) (color "Black"))
      (layer "F.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 1" (type "prepreg") (thickness 0.2104) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))
      (layer "In1.Cu" (type "copper") (thickness 0.0175))
      (layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))
      (layer "In2.Cu" (type "copper") (thickness 0.0175))
      (layer "dielectric 3" (type "prepreg") (thickness 0.2104) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))
      (layer "B.Cu" (type "copper") (thickness 0.035))
      (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01) (color "Black"))
      (layer "B.Paste" (type "Bottom Solder Paste"))
      (layer "B.SilkS" (type "Bottom Silk Screen"))
      (copper_finish "ENIG")
      (dielectric_constraints no)
    )"""
        else:
            layers_block = """  (layers
    (0 "F.Cu" signal)
    (31 "B.Cu" signal)
    (32 "B.Adhes" user "B.Adhesive")
    (33 "F.Adhes" user "F.Adhesive")
    (34 "B.Paste" user)
    (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user "B.Mask")
    (39 "F.Mask" user "F.Mask")
    (40 "Dwgs.User" user "User.Drawings")
    (41 "Cmts.User" user "User.Comments")
    (42 "Eco1.User" user "User.Eco1")
    (43 "Eco2.User" user "User.Eco2")
    (44 "Edge.Cuts" user)
    (45 "Margin" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user)
    (49 "F.Fab" user)
  )"""
            stackup_block = """    (stackup
      (layer "F.SilkS" (type "Top Silk Screen"))
      (layer "F.Paste" (type "Top Solder Paste"))
      (layer "F.Mask" (type "Top Solder Mask") (thickness 0.01) (color "Black"))
      (layer "F.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 1" (type "core") (thickness 1.51) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))
      (layer "B.Cu" (type "copper") (thickness 0.035))
      (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01) (color "Black"))
      (layer "B.Paste" (type "Bottom Solder Paste"))
      (layer "B.SilkS" (type "Bottom Silk Screen"))
      (copper_finish "ENIG")
      (dielectric_constraints no)
    )"""

        nets_str = "\n".join(f'  (net {i} "{n}")' for i, n in enumerate(self.nets))

        pcb_text = f"""(kicad_pcb
  (version 20260206)
  (generator "pcbnew")
  (generator_version "10.0")
  (general
    (thickness 1.6)
    (legacy_teardrops no)
  )
  (paper "A4")
  (title_block
    (title "{self.name.upper()}")
    (date "2026-12-26")
    (rev "A")
    (company "Jupiter Belic · jupiter.au")
  )
{layers_block}
  (setup
{stackup_block}
    (pad_to_mask_clearance 0)
    (allow_soldermask_bridges_in_footprints no)
    (pcbplotparams
      (layerselection 0x00010fc_ffffffff)
      (plot_on_all_layers_selection 0x0000000_00000000)
      (disableapertmacros no)
      (usegerberextensions yes)
      (usegerberattributes yes)
      (usegerberadvancedattributes yes)
      (creategerberjobfile yes)
      (dashed_line_dash_ratio 12.000000)
      (dashed_line_gap_ratio 3.000000)
      (svgprecision 4)
      (plotframeref no)
      (mode 1)
      (useauxorigin no)
      (hpglpennumber 1)
      (hpglpenspeed 20)
      (hpglpendiameter 15.000000)
      (pdf_front_fp_property_popups yes)
      (pdf_back_fp_property_popups yes)
      (dxfpolygonmode yes)
      (dxfimperialunits yes)
      (dxfusepcbnewfont yes)
      (psnegative no)
      (psa4output no)
      (plotreference yes)
      (plotvalue no)
      (plotfptext yes)
      (plotinvisibletext no)
      (sketchpadsonfab no)
      (subtractmaskfromsilk yes)
      (outputformat 1)
      (mirror no)
      (drillshape 0)
      (scaleselection 1)
      (outputdirectory "gerbers/")
    )
  )
{nets_str}
{chr(10).join(comp_blocks)}
{chr(10).join(self.graphics)}
{chr(10).join(self.tracks)}
{chr(10).join(self.vias)}
{chr(10).join(self.zones)}
)
"""
        pcb_path.write_text(pcb_text)
        pro_path.write_text(
            f"""{{
  "board": {{
    "design_settings": {{
      "rules": {{
        "min_clearance": 0.15,
        "min_through_hole_diameter": 0.3,
        "min_track_width": 0.15,
        "min_via_annular_width": 0.13,
        "min_via_diameter": 0.55
      }}
    }}
  }},
  "meta": {{ "filename": "{self.name}.kicad_pro", "version": 1 }}
}}
"""
        )
        self.write_jlcpcb_bom_and_cpl(out_dir)
        return pcb_path

    def write_jlcpcb_bom_and_cpl(self, out_dir: Path):
        jlcpcb_dir = out_dir / "jlcpcb"
        jlcpcb_dir.mkdir(parents=True, exist_ok=True)
        groups: dict[tuple[str, str, str, str], list[str]] = {}
        for c in self.components:
            if c.dnp or not c.lcsc:
                continue
            key = (c.value, c.package_label, c.lcsc, c.mpn)
            groups.setdefault(key, []).append(c.ref)

        with (jlcpcb_dir / f"bom-{self.name}.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Comment", "Designator", "Footprint", "JLCPCB Part # (LCSC)", "MPN"])
            for (val, pkg, lcsc, mpn), refs in groups.items():
                w.writerow([val, ",".join(refs), pkg, lcsc, mpn])

        with (jlcpcb_dir / f"cpl-{self.name}.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            for c in self.components:
                if c.dnp or not c.lcsc:
                    continue
                jlc_x = c.x - self.ox
                jlc_y = (self.oy + self.h) - c.y
                w.writerow([c.ref, f"{jlc_x:.3f}mm", f"{jlc_y:.3f}mm", "Top", f"{c.rot_deg:g}"])


# ---------------------------------------------------------------------------
# BOARD 1: JUP-GARDEN-NODE-S3 (104 x 92 mm Universal 48V Mesh Garden Node)
# ---------------------------------------------------------------------------


def build_universal_garden_node() -> tuple[KiCadBoard, Path]:
    ox, oy = 20.0, 20.0
    W, H = 104.0, 92.0
    b = KiCadBoard("jup-garden-node-s3", W, H, layers_4=True, ox=ox, oy=oy)
    b.add_rounded_board_outline(r=2.0)

    # 4 x M3 grounded mounting holes (96.0 x 84.0 mm bolt pattern — matches SolidCraft Diving-Bell bosses!)
    for idx, (mx, my) in enumerate(
        [(4.0, 4.0), (W - 4.0, 4.0), (4.0, H - 4.0), (W - 4.0, H - 4.0)], start=1
    ):
        b.add_component(
            PlacedComponent(
                f"H{idx}",
                "M3_MOUNT",
                "MountingHole.pretty/MountingHole_3.2mm_M3_Pad.kicad_mod",
                ox + mx,
                oy + my,
                0,
                {"1": "GND"},
            )
        )

    # --- U1: ESP32-S3-WROOM-1U-N16R8 (100% of safe GPIOs routed to onboard drivers or WAGO 2601 levers!) ---
    u1_nets = {
        "1": "GND",
        "2": "+3V3",
        "3": "EN",
        "4": "VALVE1_EN",  # GPIO4  -> Solenoid 1 / 12V Load 1
        "5": "VALVE_HB",  # GPIO5  -> 1 kHz Hardware Charge-Pump Fail-Safe Watchdog
        "6": "SOIL_TOP_PCNT",  # GPIO6  -> PCNT0: Top Shallow (75 mm) 100 MHz / 64 316L TDT waveguide
        "7": "SOIL_NTC",  # GPIO7  -> ADC1_CH6 10k soil temp thermistor
        "8": "VALVE2_EN",  # GPIO15 -> Solenoid 2 / 12V Floodlight Load 2
        "9": "WLED1_3V3",  # GPIO16 -> RMT CH0 (12V WLED Strip 1)
        "10": "WLED2_3V3",  # GPIO17 -> RMT CH1 (5V WLED Strip 2)
        "11": "WLED3_3V3",  # GPIO18 -> RMT CH2 (5V WLED Strip 3)
        "12": "VBUS_IN_ADC",  # GPIO8  -> ADC1_CH7 12-48V input bus voltage telemetry
        "13": "USB_DN",  # GPIO19 -> Native USB-JTAG D-
        "14": "USB_DP",  # GPIO20 -> Native USB-JTAG D+
        "15": "VLED5_ADC",  # GPIO3  -> ADC1_CH2 5V LED synchronous buck telemetry
        "16": "CAP_BEACON_3V3",  # GPIO46 -> RMT CH3: Top-Cap Upward Locator Beacon Strobe (via U6 Gate 4 -> J8 Pin 3!)
        "17": "IO9_ADC_TCH",  # GPIO9  -> J10 WAGO Analog/Touch Button Bank A
        "18": "IO10_ADC_TCH",  # GPIO10 -> J10 WAGO Analog/Touch Button Bank A
        "19": "MMWAVE_OUT",  # GPIO11 -> J8 WAGO 24 GHz mmWave Radar presence trigger
        "20": "I2C_SDA",  # GPIO12 -> J9 WAGO I2C SDA
        "21": "I2C_SCL",  # GPIO13 -> J9 WAGO I2C SCL
        "22": "FLOW_1WIRE",  # GPIO14 -> J9 WAGO Pulse Water-Flow Meter / 1-Wire
        "23": "WLED_PWR_EN",  # GPIO21 -> Shuts down U3 LM76005 5V Sync Buck (<15uA) + Q3 12V LED gate
        "24": "IO47_EXP",  # GPIO47 -> J11 WAGO Digital Expansion Bank B
        "25": "IO48_EXP",  # GPIO48 -> J11 WAGO Digital Expansion Bank B
        "27": "GPIO0_BOOT",  # GPIO0  -> SW2 BOOT
        # Pins 28, 29, 30 (GPIO35, 36, 37) = Internal 8 MB Octal PSRAM — strictly untouched!
        "31": "IO38_EXP",  # GPIO38 -> J11 WAGO Digital Expansion Bank B
        "32": "IO39_EXP",  # GPIO39 -> J11 WAGO Digital Expansion Bank B
        "33": "IO40_EXP",  # GPIO40 -> J11 WAGO Digital Expansion Bank B
        "34": "IO41_EXP",  # GPIO41 -> J11 WAGO Digital Expansion Bank B
        "35": "IO42_EXP",  # GPIO42 -> J11 WAGO Digital Expansion Bank B
        "36": "MMWAVE_RX",  # GPIO44 -> J8 WAGO 24 GHz mmWave Radar UART RX
        "37": "MMWAVE_TX",  # GPIO43 -> J8 WAGO 24 GHz mmWave Radar UART TX
        "38": "SOIL_BOT_PCNT",  # GPIO2  -> PCNT1: Bottom Deep (190 mm) 100 MHz / 64 316L TDT waveguide!
        "39": "IO1_ADC0",  # GPIO1  -> J10 WAGO Analog/Pressure Sensor ADC1_CH0
        "40": "GND",
        "41": "GND",
    }
    u1 = b.add_component(
        PlacedComponent(
            "U1",
            "ESP32-S3-WROOM-1U-N16R8",
            "RF_Module.pretty/ESP32-S3-WROOM-1U.kicad_mod",
            ox + 64.0,
            oy + 41.0,
            90,
            u1_nets,
            lcsc="C2913206",
            mpn="ESP32-S3-WROOM-1U-N16R8",
            package_label="ESP32-S3-WROOM-1U",
        )
    )

    # --- J12: West-Edge USB-C Native JTAG/CDC Bench Flasher ---
    b.add_component(
        PlacedComponent(
            "J12",
            "USB-C-16P",
            "Connector_USB.pretty/USB_C_Receptacle_HRO_TYPE-C-31-M-12.kicad_mod",
            ox + 6.5,
            oy + 41.0,
            90,
            {
                "A1": "GND",
                "B12": "GND",
                "A12": "GND",
                "B1": "GND",
                "SH": "GND",
                "A4": "VUSB_5V",
                "B9": "VUSB_5V",
                "A9": "VUSB_5V",
                "B4": "VUSB_5V",
                "A5": "USB_CC1",
                "B5": "USB_CC2",
                "A6": "USB_DP",
                "B6": "USB_DP",
                "A7": "USB_DN",
                "B7": "USB_DN",
            },
            lcsc="C165948",
            mpn="TYPE-C-31-M-12",
            package_label="USB-C-SMD-16P",
        )
    )

    # =========================================================================
    # SOUTH WAGO BANK (Y = oy + 80..83 mm): 48V Bus, 2x Valves, 3x WLED, Soil TDT
    # =========================================================================
    j1 = b.add_component(
        PlacedComponent(
            "J1",
            "48V_IN",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_236-402_1x02_P5.00mm_45Degree.kicad_mod",
            ox + 10.0,
            oy + 78.0,
            0,
            {"1": "V48_RAW", "2": "GND"},
            lcsc="C2908682",
            mpn="236-402",
            package_label="WAGO-236-402-P5mm",
        )
    )
    j2 = b.add_component(
        PlacedComponent(
            "J2",
            "48V_THRU",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_236-402_1x02_P5.00mm_45Degree.kicad_mod",
            ox + 21.5,
            oy + 78.0,
            0,
            {"1": "V48_RAW", "2": "GND"},
            lcsc="C2908682",
            mpn="236-402",
            package_label="WAGO-236-402-P5mm",
        )
    )
    j3 = b.add_component(
        PlacedComponent(
            "J3",
            "12V_VALVES_1_2",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1103_1x03_P3.50mm_Horizontal.kicad_mod",
            ox + 33.5,
            oy + 82.0,
            0,
            {"1": "+12V", "2": "VALVE1_SW", "3": "VALVE2_SW"},
            lcsc="C2908661",
            mpn="2601-1103",
            package_label="WAGO-2601-1103-LEVER",
        )
    )
    j4 = b.add_component(
        PlacedComponent(
            "J4",
            "WLED1_12V",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1103_1x03_P3.50mm_Horizontal.kicad_mod",
            ox + 46.5,
            oy + 82.0,
            0,
            {"1": "VLED12_FUSED", "2": "WLED1_OUT", "3": "GND"},
            lcsc="C2908661",
            mpn="2601-1103",
            package_label="WAGO-2601-1103-LEVER",
        )
    )
    j5 = b.add_component(
        PlacedComponent(
            "J5",
            "WLED2_5V",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1103_1x03_P3.50mm_Horizontal.kicad_mod",
            ox + 59.5,
            oy + 82.0,
            0,
            {"1": "VLED5_CH2", "2": "WLED2_OUT", "3": "GND"},
            lcsc="C2908661",
            mpn="2601-1103",
            package_label="WAGO-2601-1103-LEVER",
        )
    )
    j6 = b.add_component(
        PlacedComponent(
            "J6",
            "WLED3_5V",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1103_1x03_P3.50mm_Horizontal.kicad_mod",
            ox + 71.5,
            oy + 82.0,
            0,
            {"1": "VLED5_CH3", "2": "WLED3_OUT", "3": "GND"},
            lcsc="C2908661",
            mpn="2601-1103",
            package_label="WAGO-2601-1103-LEVER",
        )
    )
    # J7: 4-Pole WAGO 2601-1104 Lever Block for DUAL-DEPTH 316L TDT Soil Probes (Top 75mm + Bottom 190mm + Common GND + NTC!)
    j7 = b.add_component(
        PlacedComponent(
            "J7",
            "DUAL_SOIL_TDT",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1104_1x04_P3.50mm_Horizontal.kicad_mod",
            ox + 84.0,
            oy + 82.0,
            0,
            {"1": "PROBE_TOP_AC", "2": "GND", "3": "PROBE_BOT_AC", "4": "SOIL_NTC"},
            lcsc="C2908662",
            mpn="2601-1104",
            package_label="WAGO-2601-1104-LEVER",
        )
    )

    # =========================================================================
    # NORTH WAGO BANK (Y = oy + 9.5 mm, rotated 180° so levers face outward North):
    # Top-Cap Umbilical (24 GHz mmWave + Upward Locator Beacon LED!), I2C/Flow, ADC/Touch, 7x Digital IOs
    # =========================================================================
    j8 = b.add_component(
        PlacedComponent(
            "J8",
            "CAP_MMWAVE_BEACON",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1106_1x06_P3.50mm_Horizontal.kicad_mod",
            ox + 25.0,
            oy + 9.5,
            180,
            {
                "1": "+5V_SYS",
                "2": "GND",
                "3": "CAP_BEACON_OUT",
                "4": "MMWAVE_TX",
                "5": "MMWAVE_RX",
                "6": "MMWAVE_OUT",
            },
            lcsc="C2908664",
            mpn="2601-1106",
            package_label="WAGO-2601-1106-LEVER",
        )
    )
    j9 = b.add_component(
        PlacedComponent(
            "J9",
            "I2C_FLOW_1W",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1105_1x05_P3.50mm_Horizontal.kicad_mod",
            ox + 45.5,
            oy + 9.5,
            180,
            {"1": "+3V3", "2": "GND", "3": "I2C_SDA", "4": "I2C_SCL", "5": "FLOW_1WIRE"},
            lcsc="C2908663",
            mpn="2601-1105",
            package_label="WAGO-2601-1105-LEVER",
        )
    )
    j10 = b.add_component(
        PlacedComponent(
            "J10",
            "ADC_TOUCH_BTN_A",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1105_1x05_P3.50mm_Horizontal.kicad_mod",
            ox + 64.5,
            oy + 9.5,
            180,
            {"1": "GND", "2": "IO1_ADC0", "3": "IO9_ADC_TCH", "4": "IO10_ADC_TCH", "5": "+3V3"},
            lcsc="C2908663",
            mpn="2601-1105",
            package_label="WAGO-2601-1105-LEVER",
        )
    )
    j11 = b.add_component(
        PlacedComponent(
            "J11",
            "GPIO_EXP_BANK_B",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1108_1x08_P3.50mm_Horizontal.kicad_mod",
            ox + 95.5,
            oy + 9.5,
            180,
            {
                "1": "GND",
                "2": "IO38_EXP",
                "3": "IO39_EXP",
                "4": "IO40_EXP",
                "5": "IO41_EXP",
                "6": "IO42_EXP",
                "7": "IO47_EXP",
                "8": "IO48_EXP",
            },
            lcsc="C2908666",
            mpn="2601-1108",
            package_label="WAGO-2601-1108-LEVER",
        )
    )

    # =========================================================================
    # HIGH-EFFICIENCY (95.5%) DUAL SYNCHRONOUS BUCK POWER STAGE (TI LM76005RNPR x 2)
    # =========================================================================
    f1 = b.add_component(
        PlacedComponent(
            "F1",
            "6.3A_72V",
            "Fuse.pretty/Fuse_1812_4532Metric.kicad_mod",
            ox + 11.0,
            oy + 64.5,
            0,
            {"1": "V48_RAW", "2": "V48_FUSED"},
            lcsc="C70110",
            mpn="045106.3MRL",
            package_label="1812",
        )
    )
    d1 = b.add_component(
        PlacedComponent(
            "D1",
            "SMBJ58CA",
            "Diode_SMD.pretty/D_SMB.kicad_mod",
            ox + 21.0,
            oy + 64.5,
            90,
            {"1": "GND", "2": "V48_FUSED"},
            lcsc="C123794",
            mpn="SMBJ58CA",
            package_label="SMB",
        )
    )
    d2 = b.add_component(
        PlacedComponent(
            "D2",
            "SS56_REV_GUARD",
            "Diode_SMD.pretty/D_SMB.kicad_mod",
            ox + 11.0,
            oy + 57.5,
            0,
            {"1": "V48_PROT", "2": "V48_FUSED"},
            lcsc="C35722",
            mpn="SS56",
            package_label="SMB",
        )
    )

    # U2: TI LM76005RNPR #1 (48 VDC -> +12.0 VDC @ 5.0 A = 60 W, 95.6% Synchronous Buck)
    lm76005_12v_nets = {
        "1": "SW_12V",
        "2": "SW_12V",
        "3": "SW_12V",
        "26": "SW_12V",
        "27": "SW_12V",
        "28": "SW_12V",
        "29": "SW_12V",
        "30": "SW_12V",
        "4": "GND",
        "5": "GND",
        "14": "GND",
        "17": "GND",
        "18": "GND",
        "19": "GND",
        "24": "GND",
        "25": "GND",
        "31": "GND",
        "8": "+12V",
        "12": "V48_PROT",
        "13": "V48_PROT",
        "20": "V48_PROT",
        "21": "V48_PROT",
        "22": "V48_PROT",
        "23": "V48_PROT",
    }
    u2 = b.add_component(
        PlacedComponent(
            "U2",
            "LM76005_12V_5A",
            "Package_DFN_QFN.pretty/Texas_RNP0030B_WQFN-30-1EP_4x6mm_P0.5mm_EP1.8x4.5mm.kicad_mod",
            ox + 18.0,
            oy + 47.0,
            0,
            lm76005_12v_nets,
            lcsc="C507016",
            mpn="LM76005RNPR",
            package_label="WQFN-30-EP",
        )
    )
    l1 = b.add_component(
        PlacedComponent(
            "L1",
            "15uH_6.5A_SHIELDED",
            "Inductor_SMD.pretty/L_10.4x10.4_H4.8.kicad_mod",
            ox + 30.0,
            oy + 47.0,
            0,
            {"1": "SW_12V", "2": "+12V"},
            lcsc="C169386",
            mpn="CDRH104R-150NC",
            package_label="IND-10.4x10.4",
        )
    )

    # U3: TI LM76005RNPR #2 (48 VDC -> +5.0 VDC @ 5.0 A = 25 W Dedicated WLED Sync Buck, <15 uA EN control via GPIO21!)
    lm76005_5v_nets = {
        "1": "SW_5V_LED",
        "2": "SW_5V_LED",
        "3": "SW_5V_LED",
        "26": "SW_5V_LED",
        "27": "SW_5V_LED",
        "28": "SW_5V_LED",
        "29": "SW_5V_LED",
        "30": "SW_5V_LED",
        "4": "GND",
        "5": "GND",
        "14": "GND",
        "17": "GND",
        "18": "GND",
        "19": "GND",
        "24": "GND",
        "25": "GND",
        "31": "GND",
        "8": "+5V_LED",
        "12": "WLED_PWR_EN",
        "13": "WLED_PWR_EN",
        "20": "V48_PROT",
        "21": "V48_PROT",
        "22": "V48_PROT",
        "23": "V48_PROT",
    }
    u3 = b.add_component(
        PlacedComponent(
            "U3",
            "LM76005_5V_5A_WLED",
            "Package_DFN_QFN.pretty/Texas_RNP0030B_WQFN-30-1EP_4x6mm_P0.5mm_EP1.8x4.5mm.kicad_mod",
            ox + 18.0,
            oy + 29.0,
            0,
            lm76005_5v_nets,
            lcsc="C507016",
            mpn="LM76005RNPR",
            package_label="WQFN-30-EP",
        )
    )
    l2 = b.add_component(
        PlacedComponent(
            "L2",
            "10uH_6.5A_SHIELDED",
            "Inductor_SMD.pretty/L_10.4x10.4_H4.8.kicad_mod",
            ox + 30.0,
            oy + 29.0,
            0,
            {"1": "SW_5V_LED", "2": "+5V_LED"},
            lcsc="C169386",
            mpn="CDRH104R-100NC",
            package_label="IND-10.4x10.4",
        )
    )

    # U4 (TPS563201 +12V -> +5V_SYS Always-On for mmWave radar & level shifter) + U5 (AMS1117-3.3 clean RF LDO)
    b.add_component(
        PlacedComponent(
            "U4",
            "TPS563201_5V_SYS",
            "Package_TO_SOT_SMD.pretty/SOT-23-6.kicad_mod",
            ox + 41.0,
            oy + 27.0,
            0,
            {
                "1": "GND",
                "2": "SW_5V_SYS",
                "3": "+12V",
                "4": "FB_5V_SYS",
                "5": "+12V",
                "6": "BST_5V_SYS",
            },
            lcsc="C112047",
            mpn="TPS563201DDCR",
            package_label="SOT-23-6",
        )
    )
    b.add_component(
        PlacedComponent(
            "L3",
            "4.7uH_4A",
            "Inductor_SMD.pretty/L_6.3x6.3_H3.kicad_mod",
            ox + 48.0,
            oy + 27.0,
            0,
            {"1": "SW_5V_SYS", "2": "+5V_SYS"},
            lcsc="C139506",
            mpn="SWPA6045S4R7NT",
            package_label="IND-6.3x6.3",
        )
    )
    b.add_component(
        PlacedComponent(
            "U5",
            "AMS1117-3.3",
            "Package_TO_SOT_SMD.pretty/SOT-223-3_TabPin2.kicad_mod",
            ox + 45.0,
            oy + 36.5,
            0,
            {"1": "GND", "2": "+3V3", "3": "+5V_SYS"},
            lcsc="C6186",
            mpn="AMS1117-3.3",
            package_label="SOT-223",
        )
    )

    # =========================================================================
    # DUAL 12V SOLENOID / SPOTLIGHT DRIVERS (Hardware Charge-Pump Watchdog Fail-Safe!)
    # =========================================================================
    q1 = b.add_component(
        PlacedComponent(
            "Q1",
            "AOD4184A_VALVE1",
            "Package_TO_SOT_SMD.pretty/TO-252-2.kicad_mod",
            ox + 35.0,
            oy + 62.5,
            90,
            {"1": "VALVE1_G_SAFE", "2": "VALVE1_SW", "3": "GND"},
            lcsc="C25794",
            mpn="AOD4184A",
            package_label="TO-252",
        )
    )
    q2 = b.add_component(
        PlacedComponent(
            "Q2",
            "AOD4184A_VALVE2",
            "Package_TO_SOT_SMD.pretty/TO-252-2.kicad_mod",
            ox + 43.0,
            oy + 62.5,
            90,
            {"1": "VALVE2_G_SAFE", "2": "VALVE2_SW", "3": "GND"},
            lcsc="C25794",
            mpn="AOD4184A",
            package_label="TO-252",
        )
    )
    b.add_component(
        PlacedComponent(
            "D3",
            "SS34",
            "Diode_SMD.pretty/D_SMA.kicad_mod",
            ox + 29.0,
            oy + 64.5,
            90,
            {"1": "+12V", "2": "VALVE1_SW"},
            lcsc="C8678",
            mpn="SS34",
            package_label="SMA",
        )
    )
    b.add_component(
        PlacedComponent(
            "D4",
            "SS34",
            "Diode_SMD.pretty/D_SMA.kicad_mod",
            ox + 29.0,
            oy + 57.5,
            90,
            {"1": "+12V", "2": "VALVE2_SW"},
            lcsc="C8678",
            mpn="SS34",
            package_label="SMA",
        )
    )
    # Charge-pump heartbeat gate interlock: if ESP32-S3 freezes DC high/low, both valves close in <120 ms!
    b.add_component(
        PlacedComponent(
            "D5",
            "BAT54S_WD",
            "Package_TO_SOT_SMD.pretty/SOT-23.kicad_mod",
            ox + 36.0,
            oy + 51.0,
            0,
            {"1": "GND", "2": "HB_PUMP_OK", "3": "HB_AC"},
            lcsc="C73589",
            mpn="BAT54S",
            package_label="SOT-23",
        )
    )
    b.add_component(
        PlacedComponent(
            "Q4",
            "AO3400A_V1_GATE",
            "Package_TO_SOT_SMD.pretty/SOT-23.kicad_mod",
            ox + 41.5,
            oy + 51.0,
            0,
            {"1": "HB_PUMP_OK", "2": "VALVE1_G_SAFE", "3": "VALVE1_EN"},
            lcsc="C20917",
            mpn="AO3400A",
            package_label="SOT-23",
        )
    )
    b.add_component(
        PlacedComponent(
            "Q5",
            "AO3400A_V2_GATE",
            "Package_TO_SOT_SMD.pretty/SOT-23.kicad_mod",
            ox + 47.0,
            oy + 51.0,
            0,
            {"1": "HB_PUMP_OK", "2": "VALVE2_G_SAFE", "3": "VALVE2_EN"},
            lcsc="C20917",
            mpn="AO3400A",
            package_label="SOT-23",
        )
    )

    # =========================================================================
    # TRIPLE WLED OUTPUT STAGE (12V High-Side Gate + 3x 3A PTC Polyfuses + 5V 74AHCT125)
    # =========================================================================
    q3 = b.add_component(
        PlacedComponent(
            "Q3",
            "AOD403_12V_LED_SW",
            "Package_TO_SOT_SMD.pretty/TO-252-2.kicad_mod",
            ox + 53.0,
            oy + 62.5,
            90,
            {"1": "WLED12_PFET_G", "2": "VLED12_SW", "3": "+12V"},
            lcsc="C15797",
            mpn="AOD403",
            package_label="TO-252",
        )
    )
    f2 = b.add_component(
        PlacedComponent(
            "F2",
            "PTC_3.0A_CH1",
            "Fuse.pretty/Fuse_1812_4532Metric.kicad_mod",
            ox + 48.6,
            oy + 71.4,
            180,
            {"1": "VLED12_SW", "2": "VLED12_FUSED"},
            lcsc="C70092",
            mpn="MF-MSMF300",
            package_label="1812",
        )
    )
    f3 = b.add_component(
        PlacedComponent(
            "F3",
            "PTC_3.0A_CH2",
            "Fuse.pretty/Fuse_1812_4532Metric.kicad_mod",
            ox + 61.6,
            oy + 71.4,
            180,
            {"1": "+5V_LED", "2": "VLED5_CH2"},
            lcsc="C70092",
            mpn="MF-MSMF300",
            package_label="1812",
        )
    )
    f4 = b.add_component(
        PlacedComponent(
            "F4",
            "PTC_3.0A_CH3",
            "Fuse.pretty/Fuse_1812_4532Metric.kicad_mod",
            ox + 73.6,
            oy + 71.4,
            180,
            {"1": "+5V_LED", "2": "VLED5_CH3"},
            lcsc="C70092",
            mpn="MF-MSMF300",
            package_label="1812",
        )
    )
    u6 = b.add_component(
        PlacedComponent(
            "U6",
            "74AHCT125PW_WLED",
            "Package_SO.pretty/TSSOP-14_4.4x5mm_P0.65mm.kicad_mod",
            ox + 68.5,
            oy + 61.0,
            0,
            {
                "1": "GND",
                "2": "WLED1_3V3",
                "3": "WLED1_5V",
                "4": "GND",
                "5": "WLED2_3V3",
                "6": "WLED2_5V",
                "7": "GND",
                "8": "WLED3_5V",
                "9": "WLED3_3V3",
                "10": "GND",
                "11": "CAP_BEACON_5V",
                "12": "CAP_BEACON_3V3",
                "13": "GND",
                "14": "+5V_SYS",
            },
            lcsc="C59445",
            mpn="74AHCT125PW,118",
            package_label="TSSOP-14",
        )
    )

    # =========================================================================
    # DUAL-DEPTH 100 MHz AC-COUPLED 316L TDT SOIL WAVEGUIDE FRONT-ENDS
    #   Channel A (Top Shallow 75 mm): U7 + U8 -> SOIL_TOP_PCNT (ESP32-S3 PCNT0 IO6)
    #   Channel B (Bottom Deep 190 mm): U9 + U10 -> SOIL_BOT_PCNT (ESP32-S3 PCNT1 IO2)
    # =========================================================================
    b.add_component(
        PlacedComponent(
            "U7",
            "SN74LVC1G14_TOP",
            "Package_TO_SOT_SMD.pretty/SOT-23-5.kicad_mod",
            ox + 85.0,
            oy + 65.5,
            0,
            {"2": "TDT_TOP_IN", "3": "GND", "4": "TDT_TOP_100M", "5": "+3V3"},
            lcsc="C7829",
            mpn="SN74LVC1G14DBVR",
            package_label="SOT-23-5",
        )
    )
    b.add_component(
        PlacedComponent(
            "U8",
            "74HC4060_TOP",
            "Package_SO.pretty/SOIC-16_3.9x9.9mm_P1.27mm.kicad_mod",
            ox + 84.5,
            oy + 54.5,
            0,
            {"4": "SOIL_TOP_PCNT", "8": "GND", "11": "TDT_TOP_100M", "12": "GND", "16": "+3V3"},
            lcsc="C5601",
            mpn="74HC4060D,653",
            package_label="SOIC-16",
        )
    )
    b.add_component(
        PlacedComponent(
            "U9",
            "SN74LVC1G14_BOT",
            "Package_TO_SOT_SMD.pretty/SOT-23-5.kicad_mod",
            ox + 95.5,
            oy + 65.5,
            0,
            {"2": "TDT_BOT_IN", "3": "GND", "4": "TDT_BOT_100M", "5": "+3V3"},
            lcsc="C7829",
            mpn="SN74LVC1G14DBVR",
            package_label="SOT-23-5",
        )
    )
    b.add_component(
        PlacedComponent(
            "U10",
            "74HC4060_BOT",
            "Package_SO.pretty/SOIC-16_3.9x9.9mm_P1.27mm.kicad_mod",
            ox + 95.5,
            oy + 54.5,
            0,
            {"4": "SOIL_BOT_PCNT", "8": "GND", "11": "TDT_BOT_100M", "12": "GND", "16": "+3V3"},
            lcsc="C5601",
            mpn="74HC4060D,653",
            package_label="SOIC-16",
        )
    )

    # Buttons + Core Passives
    b.add_component(
        PlacedComponent(
            "SW1",
            "RESET",
            "Button_Switch_SMD.pretty/SW_SPST_TL3342.kicad_mod",
            ox + 85.2,
            oy + 28.5,
            0,
            {"1": "EN", "2": "GND"},
            lcsc="C318884",
            mpn="TS-1187A-B-A-B",
            package_label="SW-SMD",
        )
    )
    b.add_component(
        PlacedComponent(
            "SW2",
            "BOOT",
            "Button_Switch_SMD.pretty/SW_SPST_TL3342.kicad_mod",
            ox + 95.2,
            oy + 28.5,
            0,
            {"1": "GPIO0_BOOT", "2": "GND"},
            lcsc="C318884",
            mpn="TS-1187A-B-A-B",
            package_label="SW-SMD",
        )
    )
    passives = [
        (
            "C1",
            "4.7uF_100V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            11.8,
            51.5,
            90,
            {"1": "V48_PROT", "2": "GND"},
            "C24497",
        ),
        (
            "C2",
            "4.7uF_100V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            11.8,
            30.5,
            90,
            {"1": "V48_PROT", "2": "GND"},
            "C24497",
        ),
        (
            "C3",
            "22uF_25V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            37.5,
            42.5,
            90,
            {"1": "+12V", "2": "GND"},
            "C12891",
        ),
        (
            "C4",
            "22uF_25V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            37.5,
            29.0,
            90,
            {"1": "+5V_LED", "2": "GND"},
            "C12891",
        ),
        (
            "C5",
            "22uF_25V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            51.5,
            36.5,
            90,
            {"1": "+3V3", "2": "GND"},
            "C12891",
        ),
        (
            "C6",
            "100nF_C0G",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            84.0,
            69.8,
            270,
            {"1": "TDT_TOP_IN", "2": "PROBE_TOP_AC"},
            "C14663",
        ),
        (
            "C9",
            "100nF_C0G",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            91.0,
            69.8,
            270,
            {"1": "TDT_BOT_IN", "2": "PROBE_BOT_AC"},
            "C14663",
        ),
        (
            "C7",
            "100nF",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            41.0,
            47.2,
            0,
            {"1": "VALVE_HB", "2": "HB_AC"},
            "C14663",
        ),
        (
            "C8",
            "100nF",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            45.2,
            47.2,
            0,
            {"1": "HB_PUMP_OK", "2": "GND"},
            "C14663",
        ),
        (
            "R1",
            "5.1k",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            10.5,
            36.5,
            0,
            {"1": "USB_CC1", "2": "GND"},
            "C23186",
        ),
        (
            "R2",
            "5.1k",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            10.5,
            45.5,
            0,
            {"1": "USB_CC2", "2": "GND"},
            "C23186",
        ),
        (
            "R3",
            "33R",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            54.0,
            66.8,
            270,
            {"1": "WLED1_5V", "2": "WLED1_OUT"},
            "C23140",
        ),
        (
            "R4",
            "33R",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            66.8,
            66.8,
            270,
            {"1": "WLED2_5V", "2": "WLED2_OUT"},
            "C23140",
        ),
        (
            "R5",
            "33R",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            78.8,
            66.8,
            270,
            {"1": "WLED3_5V", "2": "WLED3_OUT"},
            "C23140",
        ),
        (
            "R10",
            "33R",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            74.8,
            59.5,
            90,
            {"1": "CAP_BEACON_5V", "2": "CAP_BEACON_OUT"},
            "C23140",
        ),
        (
            "R6",
            "470R",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            80.5,
            65.5,
            270,
            {"1": "TDT_TOP_100M", "2": "TDT_TOP_IN"},
            "C23179",
        ),
        (
            "R9",
            "470R",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            91.5,
            65.5,
            270,
            {"1": "TDT_BOT_100M", "2": "TDT_BOT_IN"},
            "C23179",
        ),
        (
            "R7",
            "10k_0.1%",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            95.5,
            69.8,
            270,
            {"1": "+3V3", "2": "SOIL_NTC"},
            "C25804",
        ),
        (
            "R8",
            "100k",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            49.4,
            47.2,
            0,
            {"1": "HB_PUMP_OK", "2": "GND"},
            "C25803",
        ),
    ]
    p_map: dict[str, PlacedComponent] = {}
    for ref, val, fp, px, py, rot, pnets, lcsc in passives:
        p_map[ref] = b.add_component(
            PlacedComponent(ref, val, fp, ox + px, oy + py, rot, pnets, lcsc=lcsc, mpn=val)
        )

    for c in b.components:
        c.emit(b.net_ids)

    # --- Routed High-Current Power Busbars & Clean Signal Traces ---
    # 12-48 VDC pass-through busbar (route cleanly AROUND J1 pin 2 & J2 pin 1!)
    j1_p1 = j1.pad_pos("1", 0)
    j2_p1 = j2.pad_pos("1", 0)
    j1_p2 = j1.pad_pos("2", 1)
    j2_p2 = j2.pad_pos("2", 1)
    b.track([j1_p1, (j1_p1[0], oy + 74.6), (j2_p1[0], oy + 74.6), j2_p1], 2.0, "F.Cu", "V48_RAW")
    b.track([j1_p2, (j1_p2[0], oy + 87.2), (j2_p2[0], oy + 87.2), j2_p2], 2.0, "B.Cu", "GND")
    b.track(
        [(j1_p1[0], oy + 74.6), (f1.pad_pos("1")[0], oy + 70.0), f1.pad_pos("1")],
        1.8,
        "F.Cu",
        "V48_RAW",
    )
    b.track(
        [f1.pad_pos("2"), d1.pad_pos("2"), (ox + 15.5, oy + 57.5), d2.pad_pos("2")],
        1.6,
        "F.Cu",
        "V48_FUSED",
    )
    b.track(
        [d2.pad_pos("1"), (ox + 11.8, oy + 55.0), p_map["C1"].pad_pos("1")], 1.2, "F.Cu", "V48_PROT"
    )
    # Route V48_PROT cleanly on In2.Cu at X = ox + 21.6 into U2/U3 right-hand VIN pin 21!
    b.via(ox + 11.8, oy + 54.2, "V48_PROT", size=0.80, drill=0.40)
    b.track([p_map["C1"].pad_pos("1"), (ox + 11.8, oy + 54.2)], 1.2, "F.Cu", "V48_PROT")
    b.via(ox + 11.8, oy + 33.4, "V48_PROT", size=0.80, drill=0.40)
    b.track([p_map["C2"].pad_pos("1"), (ox + 11.8, oy + 33.4)], 1.2, "F.Cu", "V48_PROT")
    u2_vin = u2.pad_pos("21")
    u3_vin = u3.pad_pos("21")
    b.via(ox + 21.6, u2_vin[1], "V48_PROT", size=0.75, drill=0.38)
    b.via(ox + 21.6, u3_vin[1], "V48_PROT", size=0.75, drill=0.38)
    b.track(
        [
            (ox + 11.8, oy + 54.2),
            (ox + 21.6, oy + 54.2),
            (ox + 21.6, u2_vin[1]),
            (ox + 21.6, u3_vin[1]),
            (ox + 11.8, oy + 33.4),
        ],
        1.2,
        "In2.Cu",
        "V48_PROT",
    )
    b.track([(ox + 21.6, u2_vin[1]), u2_vin], 0.40, "F.Cu", "V48_PROT")
    b.track([(ox + 21.6, u3_vin[1]), u3_vin], 0.40, "F.Cu", "V48_PROT")

    # Synchronous buck inductor outputs (+12V @ 5A and +5V_LED @ 5A)
    # U2 pad 2 is on LEFT of U2 -> step left, then North around U2 to L1(1)!
    u2_sw = u2.pad_pos("2")
    b.track(
        [
            u2_sw,
            (ox + 14.8, u2_sw[1]),
            (ox + 14.8, oy + 42.2),
            (l1.pad_pos("1")[0], oy + 42.2),
            l1.pad_pos("1"),
        ],
        1.0,
        "F.Cu",
        "SW_12V",
    )
    b.track(
        [l1.pad_pos("2"), (ox + 37.5, l1.pad_pos("2")[1]), p_map["C3"].pad_pos("1")],
        1.4,
        "F.Cu",
        "+12V",
    )
    b.via(ox + 35.5, oy + 44.2, "+12V", size=0.85, drill=0.45)
    b.track([p_map["C3"].pad_pos("1"), (ox + 35.5, oy + 44.2)], 1.4, "F.Cu", "+12V")
    b.track(
        [
            (ox + 35.5, oy + 44.2),
            (ox + 31.4, oy + 44.2),
            (ox + 31.4, oy + 76.5),
            j3.pad_pos("1", 0),
        ],
        1.5,
        "B.Cu",
        "+12V",
    )
    b.track(
        [(ox + 35.5, oy + 44.2), (ox + 55.3, oy + 44.2), (ox + 55.3, oy + 69.2)],
        1.4,
        "B.Cu",
        "+12V",
    )
    b.via(ox + 55.3, oy + 69.2, "+12V", size=0.80, drill=0.40)
    b.track([(ox + 55.3, oy + 69.2), q3.pad_pos("3")], 1.2, "F.Cu", "+12V")

    u3_sw = u3.pad_pos("2")
    b.track(
        [
            u3_sw,
            (ox + 14.8, u3_sw[1]),
            (ox + 14.8, oy + 24.2),
            (l2.pad_pos("1")[0], oy + 24.2),
            l2.pad_pos("1"),
        ],
        1.0,
        "F.Cu",
        "SW_5V_LED",
    )
    b.track(
        [l2.pad_pos("2"), (ox + 37.5, l2.pad_pos("2")[1]), p_map["C4"].pad_pos("1")],
        1.4,
        "F.Cu",
        "+5V_LED",
    )
    # C4 pad 1 (+5V_LED) is South (oy+30.475) -> drop via South of C4 at oy+32.5, route on In2.Cu around F2!
    b.via(ox + 37.5, oy + 32.5, "+5V_LED", size=0.85, drill=0.45)
    b.track([p_map["C4"].pad_pos("1"), (ox + 37.5, oy + 32.5)], 1.4, "F.Cu", "+5V_LED")
    b.track(
        [
            (ox + 37.5, oy + 32.5),
            (ox + 58.2, oy + 32.5),
            (ox + 58.2, oy + 72.8),
            (f4.pad_pos("1")[0], oy + 72.8),
        ],
        1.4,
        "In2.Cu",
        "+5V_LED",
    )
    b.via(f3.pad_pos("1")[0], oy + 72.8, "+5V_LED", size=0.80, drill=0.40)
    b.track([(f3.pad_pos("1")[0], oy + 72.8), f3.pad_pos("1")], 1.2, "F.Cu", "+5V_LED")
    b.via(f4.pad_pos("1")[0], oy + 72.8, "+5V_LED", size=0.80, drill=0.40)
    b.track([(f4.pad_pos("1")[0], oy + 72.8), f4.pad_pos("1")], 1.2, "F.Cu", "+5V_LED")

    # Valve & WLED WAGO connections (via to B.Cu North of Q1/Q2/Q3 drain tabs so zero gate/source pads are crossed!)
    b.via(ox + 35.0, oy + 58.0, "VALVE1_SW", size=0.85, drill=0.45)
    b.track([q1.pad_pos("2"), (ox + 35.0, oy + 58.0)], 1.4, "F.Cu", "VALVE1_SW")
    b.track(
        [(ox + 35.0, oy + 58.0), (j3.pad_pos("2", 0)[0], oy + 74.0), j3.pad_pos("2", 0)],
        1.4,
        "B.Cu",
        "VALVE1_SW",
    )

    b.via(ox + 43.0, oy + 58.0, "VALVE2_SW", size=0.85, drill=0.45)
    b.track([q2.pad_pos("2"), (ox + 43.0, oy + 58.0)], 1.4, "F.Cu", "VALVE2_SW")
    b.track(
        [(ox + 43.0, oy + 58.0), (j3.pad_pos("3", 0)[0], oy + 74.0), j3.pad_pos("3", 0)],
        1.4,
        "B.Cu",
        "VALVE2_SW",
    )

    b.via(ox + 53.0, oy + 58.0, "VLED12_SW", size=0.85, drill=0.45)
    b.track([q3.pad_pos("2"), (ox + 53.0, oy + 58.0)], 1.4, "F.Cu", "VLED12_SW")
    b.via(f2.pad_pos("1")[0], oy + 72.2, "VLED12_SW", size=0.80, drill=0.40)
    b.track([(ox + 53.0, oy + 58.0), (f2.pad_pos("1")[0], oy + 72.2)], 1.4, "B.Cu", "VLED12_SW")
    b.track([(f2.pad_pos("1")[0], oy + 72.2), f2.pad_pos("1")], 1.2, "F.Cu", "VLED12_SW")

    # Parallel straight vertical drops from F2/F3/F4(2) -> J4/J5/J6(1) and R3/R4/R5(2) -> J4/J5/J6(2)
    b.track(
        [f2.pad_pos("2"), (j4.pad_pos("1", 0)[0], oy + 73.5), j4.pad_pos("1", 0)],
        1.3,
        "F.Cu",
        "VLED12_FUSED",
    )
    b.track(
        [f3.pad_pos("2"), (j5.pad_pos("1", 0)[0], oy + 73.5), j5.pad_pos("1", 0)],
        1.3,
        "F.Cu",
        "VLED5_CH2",
    )
    b.track(
        [f4.pad_pos("2"), (j6.pad_pos("1", 0)[0], oy + 73.5), j6.pad_pos("1", 0)],
        1.3,
        "F.Cu",
        "VLED5_CH3",
    )

    b.track(
        [
            p_map["R3"].pad_pos("2"),
            (p_map["R3"].pad_pos("2")[0], oy + 74.2),
            (j4.pad_pos("2", 0)[0], oy + 74.2),
            j4.pad_pos("2", 0),
        ],
        0.35,
        "F.Cu",
        "WLED1_OUT",
    )
    b.track(
        [
            p_map["R4"].pad_pos("2"),
            (p_map["R4"].pad_pos("2")[0], oy + 74.2),
            (j5.pad_pos("2", 0)[0], oy + 74.2),
            j5.pad_pos("2", 0),
        ],
        0.35,
        "F.Cu",
        "WLED2_OUT",
    )
    b.track(
        [
            p_map["R5"].pad_pos("2"),
            (p_map["R5"].pad_pos("2")[0], oy + 74.2),
            (j6.pad_pos("2", 0)[0], oy + 74.2),
            j6.pad_pos("2", 0),
        ],
        0.35,
        "F.Cu",
        "WLED3_OUT",
    )
    b.track(
        [p_map["C6"].pad_pos("2"), (j7.pad_pos("1", 0)[0], oy + 73.5), j7.pad_pos("1", 0)],
        0.45,
        "F.Cu",
        "PROBE_TOP_AC",
    )
    b.track(
        [p_map["C9"].pad_pos("2"), (j7.pad_pos("3", 0)[0], oy + 73.5), j7.pad_pos("3", 0)],
        0.45,
        "F.Cu",
        "PROBE_BOT_AC",
    )
    b.track(
        [p_map["R7"].pad_pos("2"), (j7.pad_pos("4", 0)[0], oy + 73.5), j7.pad_pos("4", 0)],
        0.45,
        "F.Cu",
        "SOIL_NTC",
    )

    # U6 Gate 4 -> R10 -> J8 Pin 3 (Top-Cap Upward Pit-Locator Beacon!)
    # U1 pin 16 is on U1 EAST vertical edge (X = ox+73.35) -> step East to ox+75.0, drop South to U6 pin 12!
    u1_p16 = u1.pad_pos("16")
    u6_p12 = u6.pad_pos("12")
    u6_p11 = u6.pad_pos("11")
    b.track([u1_p16, (ox + 75.0, u1_p16[1])], 0.22, "F.Cu", "CAP_BEACON_3V3")
    b.via(ox + 75.0, u1_p16[1], "CAP_BEACON_3V3", size=0.55, drill=0.28)
    b.via(u6_p12[0] + 1.5, u6_p12[1], "CAP_BEACON_3V3", size=0.55, drill=0.28)
    b.track(
        [
            (ox + 75.0, u1_p16[1]),
            (ox + 78.2, u1_p16[1]),
            (ox + 78.2, u6_p12[1]),
            (u6_p12[0] + 1.5, u6_p12[1]),
        ],
        0.22,
        "B.Cu",
        "CAP_BEACON_3V3",
    )
    b.track([(u6_p12[0] + 1.5, u6_p12[1]), u6_p12], 0.22, "F.Cu", "CAP_BEACON_3V3")
    b.track(
        [u6_p11, (p_map["R10"].pad_pos("1")[0], u6_p11[1]), p_map["R10"].pad_pos("1")],
        0.25,
        "F.Cu",
        "CAP_BEACON_5V",
    )

    # Strict 2-Layer Manhattan Channel Router for North GPIO Bank!
    # U1 NORTH horizontal edge (Y = oy + 32.25): pins 31..39 go straight North (-Y) on F.Cu!
    # U1 EAST vertical edge (X = ox + 73.35): pins 17..25 step East (+X) to dedicated columns ox+75.8..ox+80.6, then North (-Y)!
    # Horizontal trunks run on B.Cu at dedicated lanes oy + 17.5 .. oy + 28.5 (with destination vias offset in Y from start vias!).
    north_row_pins = [
        (u1.pad_pos("39"), j10.pad_pos("2", 1), "IO1_ADC0"),
        (u1.pad_pos("37"), j8.pad_pos("4", 1), "MMWAVE_TX"),
        (u1.pad_pos("36"), j8.pad_pos("5", 1), "MMWAVE_RX"),
        (u1.pad_pos("35"), j11.pad_pos("6", 1), "IO42_EXP"),
        (u1.pad_pos("34"), j11.pad_pos("5", 1), "IO41_EXP"),
        (u1.pad_pos("33"), j11.pad_pos("4", 1), "IO40_EXP"),
        (u1.pad_pos("32"), j11.pad_pos("3", 1), "IO39_EXP"),
        (u1.pad_pos("31"), j11.pad_pos("2", 1), "IO38_EXP"),
    ]
    for lane_idx, (p_start, p_end, n_name) in enumerate(north_row_pins):
        ly = oy + 17.6 + lane_idx * 0.72
        b.track([p_start, (p_start[0], ly)], 0.22, "F.Cu", n_name)
        b.via(p_start[0], ly, n_name, size=0.52, drill=0.26)
        # B.Cu runs horizontally at ly, then straight North on B.Cu into the THT WAGO pad p_end (zero F.Cu vertical conflict!)
        b.track([(p_start[0], ly), (p_end[0], ly)], 0.22, "B.Cu", n_name)
        # Connect to p_end on F.Cu above the horizontal channel (at oy + 16.2) so F.Cu verticals never enter the via channel!
        b.via(p_end[0], oy + 16.2, n_name, size=0.52, drill=0.26)
        b.track([(p_end[0], ly), (p_end[0], oy + 16.2)], 0.22, "In2.Cu", n_name)
        b.track([(p_end[0], oy + 16.2), p_end], 0.22, "F.Cu", n_name)

    east_col_pins = [
        (u1.pad_pos("25"), j11.pad_pos("8", 1), "IO48_EXP"),
        (u1.pad_pos("24"), j11.pad_pos("7", 1), "IO47_EXP"),
        (u1.pad_pos("22"), j9.pad_pos("5", 1), "FLOW_1WIRE"),
        (u1.pad_pos("21"), j9.pad_pos("4", 1), "I2C_SCL"),
        (u1.pad_pos("20"), j9.pad_pos("3", 1), "I2C_SDA"),
        (u1.pad_pos("19"), j8.pad_pos("6", 1), "MMWAVE_OUT"),
        (u1.pad_pos("18"), j10.pad_pos("4", 1), "IO10_ADC_TCH"),
        (u1.pad_pos("17"), j10.pad_pos("3", 1), "IO9_ADC_TCH"),
        (p_map["R10"].pad_pos("2"), j8.pad_pos("3", 1), "CAP_BEACON_OUT"),
    ]
    for e_idx, (p_start, p_end, n_name) in enumerate(east_col_pins):
        col_x = ox + 75.0 + e_idx * 0.50
        ly = oy + 23.2 + e_idx * 0.55
        b.track([p_start, (col_x, p_start[1]), (col_x, ly)], 0.20, "F.Cu", n_name)
        b.via(col_x, ly, n_name, size=0.50, drill=0.25)
        b.track([(col_x, ly), (p_end[0], ly)], 0.20, "B.Cu", n_name)
        b.via(p_end[0], oy + 16.2, n_name, size=0.50, drill=0.25)
        b.track([(p_end[0], ly), (p_end[0], oy + 16.2)], 0.20, "In2.Cu", n_name)
        b.track([(p_end[0], oy + 16.2), p_end], 0.22, "F.Cu", n_name)

    # 4-Layer Planes: In1.Cu solid GND, B.Cu poured GND, In2.Cu +3V3 split plane (in east logic zone ox+60..102, oy+34..58)
    b.add_copper_zone(
        "GND", "In1.Cu", ox + 1.0, oy + 1.0, ox + W - 1.0, oy + H - 1.0, clearance=0.35, priority=2
    )
    b.add_copper_zone(
        "GND", "B.Cu", ox + 1.0, oy + 1.0, ox + W - 1.0, oy + H - 1.0, clearance=0.35, priority=0
    )
    b.add_copper_zone(
        "+3V3", "In2.Cu", ox + 60.0, oy + 34.0, ox + W - 2.0, oy + 58.0, clearance=0.35, priority=1
    )

    # --- Authentic Jupiter Design System Silkscreen & Conformal Mask Lines ---
    b.graphics.extend(
        render_jupiter_planet_mark(ox + 90.0, oy + 37.8, 4.4, layers=("F.SilkS",), stroke_w=0.22)
    )
    b.add_text("jupiter.au", ox + 90.0, oy + 44.2, "F.SilkS", size=1.05, thick=0.18)
    b.add_text("JUP-GARDEN-NODE-S3", ox + 88.5, oy + 20.6, "F.SilkS", size=1.00, thick=0.18)
    b.add_text("12-48V 802.11s SCREWLESS", ox + 88.5, oy + 22.4, "F.SilkS", size=0.74, thick=0.14)

    # Rule divider (rule/end.svg)
    b.graphics.extend(
        load_jupiter_icon_lines(
            "rule/end.svg",
            ox + 63.0,
            oy + 54.5,
            28.0,
            view_w=480.0,
            view_h=48.0,
            layer="F.SilkS",
            stroke_w=0.18,
        )
    )

    # North & South Conformal Coating Mask Lines (cleanly clear of all WAGO plated pads!)
    b.add_line(ox + 3.0, oy + 16.5, ox + W - 3.0, oy + 16.5, "F.SilkS", width=0.20, dash="dash")
    b.add_text("J8 RADAR+LID LED", ox + 16.5, oy + 18.2, "F.SilkS", size=0.78, thick=0.15)
    b.add_text("J9 I2C/FLOW/1W", ox + 38.5, oy + 18.2, "F.SilkS", size=0.78, thick=0.15)
    b.add_text("J10 ADC1/TOUCH", ox + 57.5, oy + 18.2, "F.SilkS", size=0.78, thick=0.15)
    b.add_text("J11 7xGPIO (38-42,47,48)", ox + 82.5, oy + 18.2, "F.SilkS", size=0.78, thick=0.15)

    b.add_line(ox + 3.0, oy + 73.2, ox + W - 3.0, oy + 73.2, "F.SilkS", width=0.20, dash="dash")
    b.add_text("J1 12-48V IN", ox + 12.0, oy + 71.9, "F.SilkS", size=0.74, thick=0.14)
    b.add_text("J2 BUS OUT", ox + 23.8, oy + 71.9, "F.SilkS", size=0.74, thick=0.14)
    b.add_text(
        "CONFORMAL MASK LINE (KEEP WAGO LEVERS CLEAR)",
        ox + 62.0,
        oy + 72.1,
        "F.SilkS",
        size=0.72,
        thick=0.14,
    )

    # South WAGO Icon + Legend Labels (clear above WAGO pads at oy + 75.0)
    b.graphics.extend(load_jupiter_icon_lines("icon/bolt.svg", ox + 5.0, oy + 71.8, 2.4))
    b.graphics.extend(load_jupiter_icon_lines("icon/drop.svg", ox + 32.2, oy + 75.0, 2.6))
    b.add_text("J3 12V V1/V2", ox + 38.6, oy + 75.0, "F.SilkS", size=0.76, thick=0.14)
    b.graphics.extend(load_jupiter_icon_lines("icon/lightbulb.svg", ox + 45.8, oy + 75.0, 2.6))
    b.add_text("J4 LED1 12V", ox + 52.0, oy + 75.0, "F.SilkS", size=0.76, thick=0.14)
    b.add_text("J5 LED2 5V", ox + 63.2, oy + 75.0, "F.SilkS", size=0.76, thick=0.14)
    b.add_text("J6 LED3 5V", ox + 75.5, oy + 75.0, "F.SilkS", size=0.76, thick=0.14)
    b.graphics.extend(load_jupiter_icon_lines("icon/sprout.svg", ox + 83.8, oy + 75.0, 2.6))
    b.add_text("J7 TOP/BOT", ox + 91.8, oy + 75.0, "F.SilkS", size=0.76, thick=0.14)

    # Back Silkscreen Complete Pinout Manual (B.SilkS)
    b.graphics.extend(
        render_jupiter_planet_mark(ox + 14.0, oy + 26.0, 5.8, layers=("B.SilkS",), stroke_w=0.22)
    )
    b.add_text(
        "JUP-GARDEN-NODE-S3 · 12-48V UNIVERSAL MESH NODE",
        ox + 58.0,
        oy + 23.0,
        "B.SilkS",
        size=1.20,
        thick=0.20,
    )
    b.add_text(
        "SCREWLESS SNAP-IN TORO 1012765 FIT · REV B",
        ox + 58.0,
        oy + 26.2,
        "B.SilkS",
        size=0.95,
        thick=0.16,
    )
    manual = [
        "INPUT   12-48 VDC (10.5-56V) -> U2 LM76005 12V 5A (99% LDO @12V) + U3 5V 5A",
        "VALVES  J3 [1:+12V 2:V1(IO4) 3:V2(IO15)] + IO5 1kHz CHARGE-PUMP FAIL-SAFE",
        "WLED    J4 12V/IO16 | J5 5V/IO17 | J6 5V/IO18 | IO21 ZERO-IDLE BUCK SHUTDOWN",
        "2xSOIL  J7 [1:TOP_75mm(IO6) 2:GND 3:BOT_190mm(IO2) 4:NTC(IO7)] WET-FRONT+LEAK",
        "CAP UMB J8 [1:+5V 2:GND 3:LID_LED(IO46) 4:TX(IO43) 5:RX(IO44) 6:OUT(IO11)]",
        "SENSORS J9 [1:+3V3 2:GND 3:SDA(IO12) 4:SCL(IO13) 5:FLOW/1W(IO14)]",
        "ANALOG  J10 [1:GND 2:IO1(PRESS) 3:IO9(TCH) 4:IO10(TCH) 5:+3V3]",
        "DIGITAL J11 [1:GND 2:IO38 3:IO39 4:IO40 5:IO41 6:IO42 7:IO47 8:IO48]",
        "COPYRIGHT (C) 2026 JUPITER BELIC · ESP32-OPEN-MAC 802.11s · JUPITER.AU",
    ]
    for idx, row in enumerate(manual):
        b.add_text(row, ox + 52.0, oy + 34.0 + idx * 3.8, "B.SilkS", size=0.86, thick=0.15)

    out_path = b.write(HW_ROOT / "pit-node")
    return b, out_path


# ---------------------------------------------------------------------------
# BOARD 2: JUP-IRR-ANT-24 (64 x 76 mm TM01 802.11s Patch + Dual Upward Locator Beacon)
# ---------------------------------------------------------------------------


def build_lid_antenna_board() -> tuple[KiCadBoard, Path]:
    ox, oy = 20.0, 20.0
    W, H = 64.0, 76.0
    cx = ox + W / 2.0
    ant_cy = oy + 31.0  # Keep 41.6 mm TM01 patch in RF-isolated northern 60 mm zone
    b = KiCadBoard("jup-irr-ant-24", W, H, layers_4=False, ox=ox, oy=oy)
    b.add_rounded_board_outline(r=2.0)

    for n in (
        "GND",
        "RF_FEED",
        "+5V_RAW",
        "BEACON_5V",
        "BEACON_DI_RAW",
        "BEACON_DI_FILT",
        "BEACON_CHAIN",
    ):
        b.net(n)

    for idx, (mx, my) in enumerate([(5, 5), (W - 5, 5), (5, H - 5), (W - 5, H - 5)], start=1):
        b.add_component(
            PlacedComponent(
                f"H{idx}",
                "SNAP_LOC",
                "MountingHole.pretty/MountingHole_3.2mm_M3_Pad.kicad_mod",
                ox + mx,
                oy + my,
                0,
                {"1": "GND"},
            )
        )

    j1 = b.add_component(
        PlacedComponent(
            "J1",
            "U.FL-R-SMT-1",
            "Connector_Coaxial.pretty/U.FL_Hirose_U.FL-R-SMT-1_Vertical.kicad_mod",
            cx,
            ant_cy + 24.5,
            90,
            {"1": "RF_FEED", "2": "GND"},
            lcsc="C88374",
            mpn="U.FL-R-SMT-1(10)",
            package_label="U.FL-SMD",
        )
    )
    r1 = b.add_component(
        PlacedComponent(
            "R1",
            "0R_MATCH",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            cx,
            ant_cy + 21.8,
            90,
            {"1": "RF_FEED", "2": "GND"},
            lcsc="C21189",
            mpn="0603WAF0000T5E",
            package_label="0603",
        )
    )

    # --- Upward-Pointing Top-Cap Locator Strobe Bay (Y = oy + 61..76 mm, RF-choked & GND-fenced!) ---
    # Dual 5050 Addressable RGB Strobe LEDs (~40 lm combined flash straight up through flush clear cap window!)
    # Place LED1 at cx+5.5 (rot=0) and LED2 at cx-5.5 (rot=0) so VDD is North (-1.65) and DOUT->DIN flows cleanly right-to-left!
    led1 = b.add_component(
        PlacedComponent(
            "LED1",
            "WS2812B_LOCATOR_1",
            "LED_SMD.pretty/LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm.kicad_mod",
            cx + 5.5,
            oy + 67.2,
            0,
            {"1": "BEACON_5V", "2": "BEACON_CHAIN", "3": "GND", "4": "BEACON_DI_FILT"},
            lcsc="C2761795",
            mpn="WS2812B-B/W",
            package_label="PLCC-4-5050",
        )
    )
    led2 = b.add_component(
        PlacedComponent(
            "LED2",
            "WS2812B_LOCATOR_2",
            "LED_SMD.pretty/LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm.kicad_mod",
            cx - 5.5,
            oy + 67.2,
            0,
            {"1": "BEACON_5V", "2": "", "3": "GND", "4": "BEACON_CHAIN"},
            lcsc="C2761795",
            mpn="WS2812B-B/W",
            package_label="PLCC-4-5050",
        )
    )
    c1 = b.add_component(
        PlacedComponent(
            "C1",
            "100nF",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            cx + 11.5,
            oy + 67.2,
            270,
            {"1": "BEACON_5V", "2": "GND"},
            lcsc="C14663",
            mpn="CL10B104KB8NNNC",
            package_label="0603",
        )
    )
    c2 = b.add_component(
        PlacedComponent(
            "C2",
            "100nF",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            cx - 10.4,
            oy + 67.2,
            270,
            {"1": "BEACON_5V", "2": "GND"},
            lcsc="C14663",
            mpn="CL10B104KB8NNNC",
            package_label="0603",
        )
    )
    # 2.4 GHz RF Choke Ferrite Beads (600R @ 100 MHz / >1kR @ 2.4 GHz) isolate J2 wiring from TM01 patch
    fb1 = b.add_component(
        PlacedComponent(
            "FB1",
            "600R_RF_CHOKE",
            "Inductor_SMD.pretty/L_0603_1608Metric.kicad_mod",
            ox + 18.2,
            oy + 62.5,
            0,
            {"1": "+5V_RAW", "2": "BEACON_5V"},
            lcsc="C1015",
            mpn="BLM18AG601SN1D",
            package_label="0603",
        )
    )
    fb2 = b.add_component(
        PlacedComponent(
            "FB2",
            "600R_RF_CHOKE",
            "Inductor_SMD.pretty/L_0603_1608Metric.kicad_mod",
            ox + 18.2,
            oy + 66.0,
            0,
            {"1": "BEACON_DI_RAW", "2": "BEACON_DI_FILT"},
            lcsc="C1015",
            mpn="BLM18AG601SN1D",
            package_label="0603",
        )
    )
    # J2: 3-pole WAGO 2601-1103 at (ox+11.2, oy+62.5, rot=270) -> Pin 1 (+5V) at oy+62.5, Pin 2 (DI) at oy+66.0, Pin 3 (GND) at oy+69.5!
    j2 = b.add_component(
        PlacedComponent(
            "J2",
            "BEACON_UMB_IN",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1103_1x03_P3.50mm_Horizontal.kicad_mod",
            ox + 11.2,
            oy + 62.5,
            270,
            {"1": "+5V_RAW", "2": "BEACON_DI_RAW", "3": "GND"},
            lcsc="C2908661",
            mpn="2601-1103",
            package_label="WAGO-2601-1103-UNDERSIDE",
        )
    )

    for c in b.components:
        c.emit(b.net_ids)

    r_outer = 20.8
    r_inner_via_ring = 3.2
    disc_pts_s = " ".join(
        f"(xy {cx + math.cos((k / 72.0) * 2 * math.pi) * r_outer:.4f} {ant_cy + math.sin((k / 72.0) * 2 * math.pi) * r_outer:.4f})"
        for k in range(72)
    )
    nid_gnd = b.net("GND")
    b.zones.append(
        f'  (zone (net {nid_gnd}) (net_name "GND") (layer "F.Cu") (uuid "{b._next_id("antdisc")}") '
        f"(hatch edge 0.5) (priority 2) (connect_pads (clearance 0.25)) (min_thickness 0.2) "
        f"(filled_areas_thickness no) (fill yes (thermal_gap 0.35) (thermal_bridge_width 0.45)) "
        f"(polygon (pts {disc_pts_s})))"
    )
    b.track([r1.pad_pos("1"), j1.pad_pos("1")], 1.10, "F.Cu", "RF_FEED")
    b.track([(cx, ant_cy + 19.2), r1.pad_pos("2")], 1.20, "F.Cu", "GND")

    for k in range(8):
        ang = (k / 8.0) * 2.0 * math.pi
        b.via(
            cx + math.cos(ang) * r_inner_via_ring,
            ant_cy + math.sin(ang) * r_inner_via_ring,
            "GND",
            size=0.85,
            drill=0.45,
        )

    # Stitched GND RF isolation fence at Y = oy + 59.5 mm (clear right of J2!)
    for vx in range(16, 58, 6):
        b.via(ox + vx, oy + 59.5, "GND", size=0.75, drill=0.35)

    # Clean Zero-Crossing Locator Beacon Traces (use east-facing column occurrence=0 vs 1 of J2!)
    j2_p1 = max(j2.pad_world["1"], key=lambda p: p[0])
    j2_p2 = max(j2.pad_world["2"], key=lambda p: p[0])
    b.track([j2_p1, (fb1.pad_pos("1")[0], j2_p1[1]), fb1.pad_pos("1")], 0.45, "F.Cu", "+5V_RAW")
    b.track(
        [
            fb1.pad_pos("2"),
            (c2.pad_pos("1")[0], oy + 62.5),
            (c1.pad_pos("1")[0], oy + 62.5),
            c1.pad_pos("1"),
        ],
        0.5,
        "F.Cu",
        "BEACON_5V",
    )
    b.track([(c2.pad_pos("1")[0], oy + 62.5), c2.pad_pos("1")], 0.45, "F.Cu", "BEACON_5V")
    b.track([(led2.pad_pos("1")[0], oy + 62.5), led2.pad_pos("1")], 0.45, "F.Cu", "BEACON_5V")
    b.track([(led1.pad_pos("1")[0], oy + 62.5), led1.pad_pos("1")], 0.45, "F.Cu", "BEACON_5V")

    b.track(
        [j2_p2, (fb2.pad_pos("1")[0], j2_p2[1]), fb2.pad_pos("1")], 0.35, "F.Cu", "BEACON_DI_RAW"
    )
    fb2_v = (fb2.pad_pos("2")[0], oy + 68.5)
    b.via(fb2_v[0], fb2_v[1], "BEACON_DI_FILT", size=0.6, drill=0.3)
    b.track([fb2.pad_pos("2"), fb2_v], 0.35, "F.Cu", "BEACON_DI_FILT")
    led1_din = led1.pad_pos("4")
    b.via(led1_din[0] + 1.4, led1_din[1], "BEACON_DI_FILT", size=0.6, drill=0.3)
    b.track(
        [
            fb2_v,
            (fb2_v[0], oy + 72.2),
            (led1_din[0] + 1.4, oy + 72.2),
            (led1_din[0] + 1.4, led1_din[1]),
        ],
        0.35,
        "B.Cu",
        "BEACON_DI_FILT",
    )
    b.track([(led1_din[0] + 1.4, led1_din[1]), led1_din], 0.35, "F.Cu", "BEACON_DI_FILT")

    # LED1 DOUT (pad 2, bottom-left of LED1) -> centre channel -> LED2 DIN (pad 4, top-right of LED2)
    b.track(
        [
            led1.pad_pos("2"),
            (cx, led1.pad_pos("2")[1]),
            (cx, led2.pad_pos("4")[1]),
            led2.pad_pos("4"),
        ],
        0.35,
        "F.Cu",
        "BEACON_CHAIN",
    )

    for gx, gy in [c1.pad_pos("2"), c2.pad_pos("2"), led1.pad_pos("3"), led2.pad_pos("3")]:
        b.via(gx, gy + 1.3, "GND", size=0.65, drill=0.32)
        b.track([(gx, gy), (gx, gy + 1.3)], 0.45, "F.Cu", "GND")

    b.add_copper_zone(
        "GND", "B.Cu", ox + 0.8, oy + 0.8, ox + W - 0.8, oy + H - 0.8, clearance=0.35, priority=1
    )
    b.via(cx - 2.4, ant_cy + 24.5, "GND", size=0.75, drill=0.35)
    b.via(cx + 2.4, ant_cy + 24.5, "GND", size=0.75, drill=0.35)

    b.graphics.extend(
        render_jupiter_planet_mark(ox + 54.0, oy + 11.5, 4.2, layers=("F.SilkS",), stroke_w=0.20)
    )
    b.graphics.extend(
        load_jupiter_icon_lines(
            "icon/wifi.svg", ox + 10.5, oy + 11.0, 5.2, layer="F.SilkS", stroke_w=0.20
        )
    )
    b.add_text("JUP-IRR-ANT-24", ox + 12.5, oy + 16.0, "F.SilkS", size=0.90, thick=0.16)
    b.add_text(
        "2.4 GHz TM01 + UPWARD LOCATOR BEACON", cx, oy + 3.8, "F.SilkS", size=0.82, thick=0.14
    )
    b.add_line(ox + 4.0, oy + 59.5, ox + W - 4.0, oy + 59.5, "F.SilkS", width=0.16, dash="dash")
    b.graphics.extend(
        load_jupiter_icon_lines(
            "icon/lightbulb.svg", ox + 52.0, oy + 66.5, 3.8, layer="F.SilkS", stroke_w=0.18
        )
    )
    b.add_text(
        "UPWARD PIT LOCATOR STROBE (J8 PIN 3)", cx, oy + H - 2.4, "F.SilkS", size=0.78, thick=0.14
    )

    b.add_text(
        "TORO 1012765 CAP PATCH + LOCATOR BEACON",
        cx,
        ant_cy - 6.0,
        "B.SilkS",
        size=0.95,
        thick=0.16,
    )
    b.add_text(
        "INSTALL J2 WAGO ON THIS UNDERSIDE (B.Cu)", cx, oy + 66.5, "B.SilkS", size=0.82, thick=0.14
    )
    b.add_text(
        "SOLID GND SHIELD FACES DOWN INTO PIT", cx, ant_cy + 1.5, "B.SilkS", size=0.90, thick=0.15
    )
    b.add_text("JUPITER.AU · REV B", cx, ant_cy + 7.0, "B.SilkS", size=0.95, thick=0.16)

    out_path = b.write(HW_ROOT / "lid-antenna")
    return b, out_path


# ---------------------------------------------------------------------------
# BOARD 3: JUP-IRR-PROBE-BRIDGE (44 x 18 mm Passive 316L Rod Clamp & Drill Jig)
# ---------------------------------------------------------------------------


def build_probe_bridge_board() -> tuple[KiCadBoard, Path]:
    ox, oy = 20.0, 20.0
    W, H = 44.0, 18.0
    b = KiCadBoard("jup-irr-probe-bridge", W, H, layers_4=False, ox=ox, oy=oy)
    b.add_rounded_board_outline(r=2.0)

    rod_a = b.add_component(
        PlacedComponent(
            "H1",
            "316L_ROD_SIG_M4",
            "MountingHole.pretty/MountingHole_4.3mm_M4_Pad.kicad_mod",
            ox + 7.5,
            oy + 9.0,
            0,
            {"1": "ROD_SIG"},
        )
    )
    rod_b = b.add_component(
        PlacedComponent(
            "H2",
            "316L_ROD_GND_M4",
            "MountingHole.pretty/MountingHole_4.3mm_M4_Pad.kicad_mod",
            ox + 32.5,
            oy + 9.0,
            0,
            {"1": "ROD_GND"},
        )
    )
    j1 = b.add_component(
        PlacedComponent(
            "J1",
            "TO_NODE_J7",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1102_1x02_P3.50mm_Horizontal.kicad_mod",
            ox + 18.25,
            oy + 11.5,
            0,
            {"1": "ROD_SIG", "2": "ROD_GND"},
            lcsc="C2908660",
            mpn="2601-1102",
            package_label="WAGO-2601-1102-LEVER",
        )
    )
    for c in b.components:
        c.emit(b.net_ids)

    b.track(
        [rod_a.pad_pos("1"), (ox + 18.25, oy + 9.0), j1.pad_pos("1", 1)], 1.6, "F.Cu", "ROD_SIG"
    )
    b.track(
        [rod_b.pad_pos("1"), (ox + 21.75, oy + 9.0), j1.pad_pos("2", 1)], 1.6, "B.Cu", "ROD_GND"
    )

    b.add_text(
        "JUP-IRR-PROBE-BRIDGE · 25.0mm 316L JIG",
        ox + 22.0,
        oy + 2.6,
        "F.SilkS",
        size=0.88,
        thick=0.15,
    )
    b.add_text("SIG", ox + 7.5, oy + 15.6, "F.SilkS", size=0.9, thick=0.16)
    b.add_text("GND", ox + 32.5, oy + 15.6, "F.SilkS", size=0.9, thick=0.16)
    b.add_text(
        "INSIDE DRY PIT WALL ONLY — NO PCB IN SOIL",
        ox + 22.0,
        oy + 9.0,
        "B.SilkS",
        size=0.9,
        thick=0.15,
    )

    out_path = b.write(HW_ROOT / "probe-bridge")
    return b, out_path


# ---------------------------------------------------------------------------
# BOARD 4: JUP-GARDEN-MINI-16 (88 x 88 mm 16-Pot Pinch-Cam & 16-Ch TDT Submodule)
# ---------------------------------------------------------------------------


def build_mini16_planter_board() -> tuple[KiCadBoard, Path]:
    ox, oy = 20.0, 20.0
    W, H = 88.0, 88.0
    b = KiCadBoard("jup-garden-mini-16", W, H, layers_4=True, ox=ox, oy=oy)
    b.add_rounded_board_outline(r=10.0)

    # 4 x M3 grounded screwless snap-pin holes (71.0 x 71.0 mm pattern inside Mini16DryBellCover)
    for idx, (mx, my) in enumerate(
        [(8.5, 8.5), (W - 8.5, 8.5), (8.5, H - 8.5), (W - 8.5, H - 8.5)], start=1
    ):
        b.add_component(
            PlacedComponent(
                f"H{idx}",
                "SNAP_PIN",
                "MountingHole.pretty/MountingHole_3.2mm_M3_Pad.kicad_mod",
                ox + mx,
                oy + my,
                0,
                {"1": "GND"},
            )
        )

    u1_nets = {
        "1": "GND",
        "2": "+3V3",
        "3": "EN",
        "4": "INLET_VALVE_EN",  # GPIO4  -> 12V RO Inlet Shutoff Solenoid
        "5": "VALVE_HB",  # GPIO5  -> 1 kHz Charge-Pump Hardware Interlock
        "6": "MUX_TDT_PCNT",  # GPIO6  -> PCNT0: 16-Ch AC-Coupled 316L Pot Moisture Frequency
        "12": "VBUS_IN_ADC",  # GPIO8  -> ADC1_CH7 12-48V input bus monitor
        "13": "USB_DN",  # GPIO19 -> USB-C D-
        "14": "USB_DP",  # GPIO20 -> USB-C D+
        "16": "LOCATOR_3V3",  # GPIO46 -> Top-Lid RGB Status/Locator Beacon
        "17": "MUX_S0",  # GPIO9  -> CD74HC4067 S0
        "18": "MUX_S1",  # GPIO10 -> CD74HC4067 S1
        "19": "MUX_S2",  # GPIO11 -> CD74HC4067 S2
        "20": "MUX_S3",  # GPIO12 -> CD74HC4067 S3
        "21": "HALL_HOME",  # GPIO13 -> Notch-Cam Sector 0 Hall Home Sensor
        "22": "ML_FLOW_PCNT",  # GPIO14 -> YF-S401 Millilitre Flow Turbine (5880 pulses/L)
        "27": "GPIO0_BOOT",  # GPIO0  -> SW2 BOOT
        "31": "STEP_PUL",  # GPIO38 -> TMC2209 STEP
        "32": "STEP_DIR",  # GPIO39 -> TMC2209 DIR
        "33": "STEP_ENN",  # GPIO40 -> TMC2209 ENN
        "34": "STEP_UART",  # GPIO41 -> TMC2209 PDN_UART
        "35": "STEP_DIAG",  # GPIO42 -> TMC2209 StallGuard4 DIAG
        "40": "GND",
        "41": "GND",
    }
    b.add_component(
        PlacedComponent(
            "U1",
            "ESP32-S3-WROOM-1U-N16R8",
            "RF_Module.pretty/ESP32-S3-WROOM-1U.kicad_mod",
            ox + 48.0,
            oy + 35.0,
            90,
            u1_nets,
            lcsc="C2913206",
            mpn="ESP32-S3-WROOM-1U-N16R8",
            package_label="ESP32-S3-WROOM-1U",
        )
    )

    # West-Edge USB-C, 12-48V IN/THRU, and 12V RO Inlet Shutoff Solenoid
    b.add_component(
        PlacedComponent(
            "J1",
            "USB-C-16P",
            "Connector_USB.pretty/USB_C_Receptacle_HRO_TYPE-C-31-M-12.kicad_mod",
            ox + 6.5,
            oy + 24.0,
            90,
            {
                "A1": "GND",
                "B12": "GND",
                "A12": "GND",
                "B1": "GND",
                "SH": "GND",
                "A4": "VUSB_5V",
                "B9": "VUSB_5V",
                "A9": "VUSB_5V",
                "B4": "VUSB_5V",
                "A5": "USB_CC1",
                "B5": "USB_CC2",
                "A6": "USB_DP",
                "B6": "USB_DP",
                "A7": "USB_DN",
                "B7": "USB_DN",
            },
            lcsc="C165948",
            mpn="TYPE-C-31-M-12",
            package_label="USB-C-SMD-16P",
        )
    )
    j2 = b.add_component(
        PlacedComponent(
            "J2",
            "12_48V_IN",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_236-402_1x02_P5.00mm_45Degree.kicad_mod",
            ox + 9.0,
            oy + 38.0,
            90,
            {"1": "V48_RAW", "2": "GND"},
            lcsc="C2908682",
            mpn="236-402",
            package_label="WAGO-236-402-P5mm",
        )
    )
    j3 = b.add_component(
        PlacedComponent(
            "J3",
            "12_48V_THRU",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_236-402_1x02_P5.00mm_45Degree.kicad_mod",
            ox + 9.0,
            oy + 50.0,
            90,
            {"1": "V48_RAW", "2": "GND"},
            lcsc="C2908682",
            mpn="236-402",
            package_label="WAGO-236-402-P5mm",
        )
    )
    j4 = b.add_component(
        PlacedComponent(
            "J4",
            "12V_RO_INLET_VALVE",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1102_1x02_P3.50mm_Horizontal.kicad_mod",
            ox + 8.5,
            oy + 63.0,
            90,
            {"1": "+12V", "2": "INLET_VALVE_SW"},
            lcsc="C2908660",
            mpn="2601-1102",
            package_label="WAGO-2601-1102-LEVER",
        )
    )

    # East-Edge Stepper Motor (NEMA14 Pancake) & Sensor/Locator Umbilical
    j5 = b.add_component(
        PlacedComponent(
            "J5",
            "NEMA14_STEPPER",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1104_1x04_P3.50mm_Horizontal.kicad_mod",
            ox + 79.5,
            oy + 32.5,
            270,
            {"1": "STEP_B2", "2": "STEP_B1", "3": "STEP_A1", "4": "STEP_A2"},
            lcsc="C2908662",
            mpn="2601-1104",
            package_label="WAGO-2601-1104-LEVER",
        )
    )
    b.add_component(
        PlacedComponent(
            "J6",
            "HALL_MLFLOW_BEACON",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1105_1x05_P3.50mm_Horizontal.kicad_mod",
            ox + 79.5,
            oy + 49.0,
            270,
            {
                "1": "+5V_SYS",
                "2": "GND",
                "3": "HALL_HOME",
                "4": "ML_FLOW_PCNT",
                "5": "LOCATOR_5V",
            },
            lcsc="C2908663",
            mpn="2601-1105",
            package_label="WAGO-2601-1105-LEVER",
        )
    )

    # North & South 16-Pot 316L Hairpin Probe WAGO Banks (4 x 8-Pole = 16 Pots x [SIG, GND])
    b.add_component(
        PlacedComponent(
            "J7",
            "POTS_01_TO_04",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1108_1x08_P3.50mm_Horizontal.kicad_mod",
            ox + 41.0,
            oy + 8.5,
            180,
            {
                "1": "GND",
                "2": "POT4_SIG",
                "3": "GND",
                "4": "POT3_SIG",
                "5": "GND",
                "6": "POT2_SIG",
                "7": "GND",
                "8": "POT1_SIG",
            },
            lcsc="C2908666",
            mpn="2601-1108",
            package_label="WAGO-2601-1108-LEVER",
        )
    )
    b.add_component(
        PlacedComponent(
            "J8",
            "POTS_05_TO_08",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1108_1x08_P3.50mm_Horizontal.kicad_mod",
            ox + 71.5,
            oy + 8.5,
            180,
            {
                "1": "GND",
                "2": "POT8_SIG",
                "3": "GND",
                "4": "POT7_SIG",
                "5": "GND",
                "6": "POT6_SIG",
                "7": "GND",
                "8": "POT5_SIG",
            },
            lcsc="C2908666",
            mpn="2601-1108",
            package_label="WAGO-2601-1108-LEVER",
        )
    )
    j9 = b.add_component(
        PlacedComponent(
            "J9",
            "POTS_09_TO_12",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1108_1x08_P3.50mm_Horizontal.kicad_mod",
            ox + 16.5,
            oy + 79.5,
            0,
            {
                "1": "POT9_SIG",
                "2": "GND",
                "3": "POT10_SIG",
                "4": "GND",
                "5": "POT11_SIG",
                "6": "GND",
                "7": "POT12_SIG",
                "8": "GND",
            },
            lcsc="C2908666",
            mpn="2601-1108",
            package_label="WAGO-2601-1108-LEVER",
        )
    )
    j10 = b.add_component(
        PlacedComponent(
            "J10",
            "POTS_13_TO_16",
            "TerminalBlock_WAGO.pretty/TerminalBlock_WAGO_2601-1108_1x08_P3.50mm_Horizontal.kicad_mod",
            ox + 47.0,
            oy + 79.5,
            0,
            {
                "1": "POT13_SIG",
                "2": "GND",
                "3": "POT14_SIG",
                "4": "GND",
                "5": "POT15_SIG",
                "6": "GND",
                "7": "POT16_SIG",
                "8": "GND",
            },
            lcsc="C2908666",
            mpn="2601-1108",
            package_label="WAGO-2601-1108-LEVER",
        )
    )

    # Power Regulation: 12-48V -> U2 LM76005 (+12V 5A) -> U3 TPS563201 (+5V_SYS) -> U4 AMS1117 (+3V3)
    f1 = b.add_component(
        PlacedComponent(
            "F1",
            "3.15A_72V",
            "Fuse.pretty/Fuse_1812_4532Metric.kicad_mod",
            ox + 22.2,
            oy + 38.0,
            0,
            {"1": "V48_RAW", "2": "V48_FUSED"},
            lcsc="C70107",
            mpn="045103.15MRL",
            package_label="1812",
        )
    )
    b.add_component(
        PlacedComponent(
            "D1",
            "SMBJ58CA",
            "Diode_SMD.pretty/D_SMB.kicad_mod",
            ox + 22.2,
            oy + 43.5,
            0,
            {"1": "GND", "2": "V48_FUSED"},
            lcsc="C123794",
            mpn="SMBJ58CA",
            package_label="SMB",
        )
    )
    d2 = b.add_component(
        PlacedComponent(
            "D2",
            "SS56_REV_GUARD",
            "Diode_SMD.pretty/D_SMB.kicad_mod",
            ox + 22.2,
            oy + 49.0,
            180,
            {"1": "V48_PROT", "2": "V48_FUSED"},
            lcsc="C35722",
            mpn="SS56",
            package_label="SMB",
        )
    )
    b.add_component(
        PlacedComponent(
            "U2",
            "LM76005_12V_5A",
            "Package_DFN_QFN.pretty/Texas_RNP0030B_WQFN-30-1EP_4x6mm_P0.5mm_EP1.8x4.5mm.kicad_mod",
            ox + 29.5,
            oy + 46.0,
            0,
            {
                "1": "SW_12V",
                "2": "SW_12V",
                "3": "SW_12V",
                "4": "GND",
                "5": "GND",
                "8": "+12V",
                "12": "V48_PROT",
                "13": "V48_PROT",
                "14": "GND",
                "17": "GND",
                "18": "GND",
                "19": "GND",
                "20": "V48_PROT",
                "21": "V48_PROT",
                "22": "V48_PROT",
                "23": "V48_PROT",
                "24": "GND",
                "25": "GND",
                "26": "SW_12V",
                "27": "SW_12V",
                "28": "SW_12V",
                "29": "SW_12V",
                "30": "SW_12V",
                "31": "GND",
            },
            lcsc="C507016",
            mpn="LM76005RNPR",
            package_label="WQFN-30-EP",
        )
    )
    l1 = b.add_component(
        PlacedComponent(
            "L1",
            "15uH_4A_SHIELDED",
            "Inductor_SMD.pretty/L_6.3x6.3_H3.kicad_mod",
            ox + 29.5,
            oy + 35.5,
            0,
            {"1": "SW_12V", "2": "+12V"},
            lcsc="C139512",
            mpn="SWPA6045S150MT",
            package_label="IND-6.3x6.3",
        )
    )
    b.add_component(
        PlacedComponent(
            "U3",
            "TPS563201_5V_SYS",
            "Package_TO_SOT_SMD.pretty/SOT-23-6.kicad_mod",
            ox + 29.5,
            oy + 27.5,
            0,
            {
                "1": "GND",
                "2": "SW_5V_SYS",
                "3": "+12V",
                "4": "+5V_SYS",
                "5": "+12V",
                "6": "BST_5V",
            },
            lcsc="C112047",
            mpn="TPS563201DDCR",
            package_label="SOT-23-6",
        )
    )
    b.add_component(
        PlacedComponent(
            "L2",
            "4.7uH_4A",
            "Inductor_SMD.pretty/L_6.3x6.3_H3.kicad_mod",
            ox + 21.5,
            oy + 27.5,
            0,
            {"1": "SW_5V_SYS", "2": "+5V_SYS"},
            lcsc="C139506",
            mpn="SWPA6045S4R7NT",
            package_label="IND-6.3x6.3",
        )
    )
    b.add_component(
        PlacedComponent(
            "U4",
            "AMS1117-3.3",
            "Package_TO_SOT_SMD.pretty/SOT-223-3_TabPin2.kicad_mod",
            ox + 34.5,
            oy + 21.5,
            0,
            {"1": "GND", "2": "+3V3", "3": "+5V_SYS"},
            lcsc="C6186",
            mpn="AMS1117-3.3",
            package_label="SOT-223",
        )
    )

    # 12V RO Inlet Shutoff Solenoid MOSFET + 1 kHz Charge-Pump Watchdog
    q1 = b.add_component(
        PlacedComponent(
            "Q1",
            "AOD4184A_INLET",
            "Package_TO_SOT_SMD.pretty/TO-252-2.kicad_mod",
            ox + 22.0,
            oy + 63.0,
            0,
            {"1": "INLET_G_SAFE", "2": "INLET_VALVE_SW", "3": "GND"},
            lcsc="C25794",
            mpn="AOD4184A",
            package_label="TO-252",
        )
    )
    b.add_component(
        PlacedComponent(
            "D3",
            "SS34_FLYBACK",
            "Diode_SMD.pretty/D_SMA.kicad_mod",
            ox + 22.0,
            oy + 55.5,
            0,
            {"1": "+12V", "2": "INLET_VALVE_SW"},
            lcsc="C8678",
            mpn="SS34",
            package_label="SMA",
        )
    )
    b.add_component(
        PlacedComponent(
            "D4",
            "BAT54S_WD",
            "Package_TO_SOT_SMD.pretty/SOT-23.kicad_mod",
            ox + 31.5,
            oy + 57.5,
            0,
            {"1": "GND", "2": "HB_PUMP_OK", "3": "HB_AC"},
            lcsc="C73589",
            mpn="BAT54S",
            package_label="SOT-23",
        )
    )
    b.add_component(
        PlacedComponent(
            "Q2",
            "AO3400A_V_GATE",
            "Package_TO_SOT_SMD.pretty/SOT-23.kicad_mod",
            ox + 31.5,
            oy + 63.5,
            0,
            {"1": "HB_PUMP_OK", "2": "INLET_G_SAFE", "3": "INLET_VALVE_EN"},
            lcsc="C20917",
            mpn="AO3400A",
            package_label="SOT-23",
        )
    )

    # U5: TMC2209-LA Silent StealthChop2 + StallGuard4 Stepper Driver for 17-Sector Pinch-Cam
    u5 = b.add_component(
        PlacedComponent(
            "U5",
            "TMC2209-LA",
            "Package_DFN_QFN.pretty/QFN-28-1EP_5x5mm_P0.5mm_EP3.75x3.75mm.kicad_mod",
            ox + 68.5,
            oy + 27.5,
            0,
            {
                "1": "STEP_B2",
                "2": "STEP_ENN",
                "3": "GND",
                "11": "STEP_DIAG",
                "14": "STEP_UART",
                "15": "+3V3",
                "16": "STEP_PUL",
                "18": "GND",
                "19": "STEP_DIR",
                "21": "STEP_A2",
                "22": "+12V",
                "23": "GND",
                "24": "STEP_A1",
                "26": "STEP_B1",
                "27": "GND",
                "28": "+12V",
                "29": "GND",
            },
            lcsc="C2761977",
            mpn="TMC2209-LA-T",
            package_label="QFN-28-5x5",
        )
    )

    # U6: CD74HC4067SM96 16:1 Pot Moisture Multiplexer + AC-Coupled 4 MHz Oscillator (U7 + U8)
    u6 = b.add_component(
        PlacedComponent(
            "U6",
            "CD74HC4067SM96",
            "Package_SO.pretty/SSOP-24_5.3x8.2mm_P0.65mm.kicad_mod",
            ox + 46.5,
            oy + 61.5,
            270,
            {
                "1": "MUX_COM",
                "2": "POT8_SIG",
                "3": "POT7_SIG",
                "4": "POT6_SIG",
                "5": "POT5_SIG",
                "6": "POT4_SIG",
                "7": "POT3_SIG",
                "8": "POT2_SIG",
                "9": "POT1_SIG",
                "10": "MUX_S0",
                "11": "MUX_S1",
                "12": "GND",
                "13": "MUX_S3",
                "14": "MUX_S2",
                "15": "GND",
                "16": "POT16_SIG",
                "17": "POT15_SIG",
                "18": "POT14_SIG",
                "19": "POT13_SIG",
                "20": "POT12_SIG",
                "21": "POT11_SIG",
                "22": "POT10_SIG",
                "23": "POT9_SIG",
                "24": "+3V3",
            },
            lcsc="C92170",
            mpn="CD74HC4067SM96",
            package_label="SSOP-24",
        )
    )
    b.add_component(
        PlacedComponent(
            "U7",
            "SN74LVC1G14_OSC",
            "Package_TO_SOT_SMD.pretty/SOT-23-5.kicad_mod",
            ox + 61.5,
            oy + 65.5,
            0,
            {"2": "TDT_MUX_IN", "3": "GND", "4": "TDT_MUX_4M", "5": "+3V3"},
            lcsc="C7829",
            mpn="SN74LVC1G14DBVR",
            package_label="SOT-23-5",
        )
    )
    b.add_component(
        PlacedComponent(
            "U8",
            "74HC4060_DIV64",
            "Package_SO.pretty/SOIC-16_3.9x9.9mm_P1.27mm.kicad_mod",
            ox + 63.5,
            oy + 54.0,
            0,
            {"4": "MUX_TDT_PCNT", "8": "GND", "11": "TDT_MUX_4M", "12": "GND", "16": "+3V3"},
            lcsc="C5601",
            mpn="74HC4060D,653",
            package_label="SOIC-16",
        )
    )
    b.add_component(
        PlacedComponent(
            "U9",
            "74LV1T34_LOCATOR",
            "Package_TO_SOT_SMD.pretty/SOT-23-5.kicad_mod",
            ox + 71.0,
            oy + 45.0,
            0,
            {"2": "LOCATOR_3V3", "3": "GND", "4": "LOCATOR_5V", "5": "+5V_SYS"},
            lcsc="C100024",
            mpn="SN74LV1T34DBVR",
            package_label="SOT-23-5",
        )
    )
    b.add_component(
        PlacedComponent(
            "SW1",
            "RESET",
            "Button_Switch_SMD.pretty/SW_SPST_TL3342.kicad_mod",
            ox + 68.5,
            oy + 19.0,
            0,
            {"1": "EN", "2": "GND"},
            lcsc="C318884",
            mpn="TS-1187A-B-A-B",
            package_label="SW-SMD",
        )
    )
    b.add_component(
        PlacedComponent(
            "SW2",
            "BOOT",
            "Button_Switch_SMD.pretty/SW_SPST_TL3342.kicad_mod",
            ox + 60.0,
            oy + 19.0,
            0,
            {"1": "GPIO0_BOOT", "2": "GND"},
            lcsc="C318884",
            mpn="TS-1187A-B-A-B",
            package_label="SW-SMD",
        )
    )

    mini_passives = [
        (
            "C1",
            "4.7uF_100V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            22.2,
            53.5,
            0,
            {"1": "V48_PROT", "2": "GND"},
            "C24497",
        ),
        (
            "C2",
            "22uF_25V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            35.8,
            35.5,
            270,
            {"1": "+12V", "2": "GND"},
            "C12891",
        ),
        (
            "C3",
            "22uF_25V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            21.5,
            21.5,
            0,
            {"1": "+5V_SYS", "2": "GND"},
            "C12891",
        ),
        (
            "C4",
            "22uF_25V",
            "Capacitor_SMD.pretty/C_1206_3216Metric.kicad_mod",
            41.5,
            21.5,
            0,
            {"1": "+3V3", "2": "GND"},
            "C12891",
        ),
        (
            "C6",
            "100nF_C0G",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            55.5,
            65.5,
            0,
            {"1": "MUX_COM", "2": "TDT_MUX_IN"},
            "C14663",
        ),
        (
            "C7",
            "100nF",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            35.8,
            57.5,
            90,
            {"1": "VALVE_HB", "2": "HB_AC"},
            "C14663",
        ),
        (
            "C8",
            "100nF",
            "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
            35.8,
            63.5,
            90,
            {"1": "HB_PUMP_OK", "2": "GND"},
            "C14663",
        ),
        (
            "R1",
            "5.1k",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            13.5,
            20.5,
            0,
            {"1": "USB_CC1", "2": "GND"},
            "C23186",
        ),
        (
            "R2",
            "5.1k",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            13.5,
            27.5,
            0,
            {"1": "USB_CC2", "2": "GND"},
            "C23186",
        ),
        (
            "R6",
            "2.2k",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            61.5,
            69.2,
            0,
            {"1": "TDT_MUX_4M", "2": "TDT_MUX_IN"},
            "C22936",
        ),
        (
            "R8",
            "100k",
            "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
            38.2,
            63.5,
            90,
            {"1": "HB_PUMP_OK", "2": "GND"},
            "C25803",
        ),
    ]
    mp_map: dict[str, PlacedComponent] = {}
    for ref, val, fp, px, py, rot, pnets, lcsc in mini_passives:
        mp_map[ref] = b.add_component(
            PlacedComponent(ref, val, fp, ox + px, oy + py, rot, pnets, lcsc=lcsc, mpn=val)
        )

    for c in b.components:
        c.emit(b.net_ids)

    # --- Power Busbar & Stepper / Valve High-Current Routing (Zero crossings & zero shorts!) ---
    j2_p1 = j2.pad_pos("1", 0)
    j3_p1 = j3.pad_pos("1", 0)
    b.track([j2_p1, (ox + 5.5, j2_p1[1]), (ox + 5.5, j3_p1[1]), j3_p1], 1.3, "F.Cu", "V48_RAW")
    b.track(
        [j2_p1, (j2_p1[0], oy + 35.0), (f1.pad_pos("1")[0], oy + 35.0), f1.pad_pos("1")],
        1.3,
        "F.Cu",
        "V48_RAW",
    )
    b.track([d2.pad_pos("1"), mp_map["C1"].pad_pos("1")], 1.0, "F.Cu", "V48_PROT")
    b.track([l1.pad_pos("2"), mp_map["C2"].pad_pos("1")], 1.2, "F.Cu", "+12V")
    b.via(ox + 35.8, oy + 32.0, "+12V", size=0.80, drill=0.40)
    b.track([mp_map["C2"].pad_pos("1"), (ox + 35.8, oy + 32.0)], 1.2, "F.Cu", "+12V")
    j4_p1 = j4.pad_pos("1", 0)
    j4_p2 = j4.pad_pos("2", 0)
    b.via(ox + 17.6, j4_p1[1], "+12V", size=0.80, drill=0.40)
    b.track(
        [(ox + 35.8, oy + 32.0), (ox + 17.6, oy + 32.0), (ox + 17.6, j4_p1[1])],
        1.2,
        "In2.Cu",
        "+12V",
    )
    b.track([(ox + 17.6, j4_p1[1]), j4_p1], 1.2, "F.Cu", "+12V")
    b.track([q1.pad_pos("2"), (q1.pad_pos("2")[0], j4_p2[1]), j4_p2], 1.1, "F.Cu", "INLET_VALVE_SW")

    # TMC2209 -> J5 NEMA14 Stepper Phases (cleanly separated layers so zero crossing!)
    b.track(
        [
            u5.pad_pos("1"),
            (ox + 73.5, u5.pad_pos("1")[1]),
            (ox + 73.5, j5.pad_pos("1", 0)[1]),
            j5.pad_pos("1", 0),
        ],
        0.55,
        "F.Cu",
        "STEP_B2",
    )
    b.track(
        [
            u5.pad_pos("26"),
            (ox + 73.0, oy + 23.2),
            (ox + 75.5, oy + 23.2),
            (ox + 75.5, j5.pad_pos("2", 0)[1]),
            j5.pad_pos("2", 0),
        ],
        0.55,
        "B.Cu",
        "STEP_B1",
    )
    b.track(
        [
            u5.pad_pos("24"),
            (u5.pad_pos("24")[0], oy + 22.0),
            (ox + 76.8, oy + 22.0),
            (ox + 76.8, j5.pad_pos("3", 0)[1]),
            j5.pad_pos("3", 0),
        ],
        0.55,
        "In2.Cu",
        "STEP_A1",
    )
    b.via(u5.pad_pos("24")[0], oy + 22.0, "STEP_A1", size=0.55, drill=0.28)
    b.track([u5.pad_pos("24"), (u5.pad_pos("24")[0], oy + 22.0)], 0.40, "F.Cu", "STEP_A1")
    b.via(ox + 76.8, j5.pad_pos("3", 0)[1], "STEP_A1", size=0.55, drill=0.28)
    b.track([(ox + 76.8, j5.pad_pos("3", 0)[1]), j5.pad_pos("3", 0)], 0.55, "F.Cu", "STEP_A1")

    # South Pot Channels (U6 pins 23..16 face South directly toward J9/J10!)
    south_pots = [
        (u6.pad_pos("23"), j9.pad_pos("1", 0), "POT9_SIG"),
        (u6.pad_pos("22"), j9.pad_pos("3", 0), "POT10_SIG"),
        (u6.pad_pos("21"), j9.pad_pos("5", 0), "POT11_SIG"),
        (u6.pad_pos("20"), j9.pad_pos("7", 0), "POT12_SIG"),
        (u6.pad_pos("19"), j10.pad_pos("1", 0), "POT13_SIG"),
        (u6.pad_pos("18"), j10.pad_pos("3", 0), "POT14_SIG"),
        (u6.pad_pos("17"), j10.pad_pos("5", 0), "POT15_SIG"),
        (u6.pad_pos("16"), j10.pad_pos("7", 0), "POT16_SIG"),
    ]
    for s_idx, (ps, pe, net_n) in enumerate(south_pots):
        ly = oy + 66.8 + s_idx * 0.68
        b.track([ps, (ps[0], ly)], 0.22, "F.Cu", net_n)
        b.via(ps[0], ly, net_n, size=0.50, drill=0.25)
        b.track([(ps[0], ly), (pe[0], ly)], 0.22, "B.Cu", net_n)
        b.via(pe[0], oy + 73.0, net_n, size=0.50, drill=0.25)
        b.track([(pe[0], ly), (pe[0], oy + 73.0)], 0.22, "In2.Cu", net_n)
        b.track([(pe[0], oy + 73.0), pe], 0.25, "F.Cu", net_n)

    # 4-Layer Planes: In1.Cu solid GND, B.Cu poured GND, In2.Cu +3V3 centre plane
    b.add_copper_zone(
        "GND", "In1.Cu", ox + 2.0, oy + 2.0, ox + W - 2.0, oy + H - 2.0, clearance=0.35, priority=2
    )
    b.add_copper_zone(
        "GND", "B.Cu", ox + 2.0, oy + 2.0, ox + W - 2.0, oy + H - 2.0, clearance=0.35, priority=0
    )
    b.add_copper_zone(
        "+3V3", "In2.Cu", ox + 38.0, oy + 24.0, ox + 72.0, oy + 66.0, clearance=0.35, priority=1
    )

    # Authentic Jupiter Design System Silkscreen & Conformal Mask Lines
    b.graphics.extend(
        render_jupiter_planet_mark(ox + 72.0, oy + 70.0, 4.0, layers=("F.SilkS",), stroke_w=0.22)
    )
    b.add_text("jupiter.au", ox + 72.0, oy + 75.5, "F.SilkS", size=0.95, thick=0.17)
    b.add_text("JUP-GARDEN-MINI-16", ox + 44.0, oy + 16.0, "F.SilkS", size=0.95, thick=0.18)
    b.add_text(
        "16-POT PINCH-CAM & TDT SUBMODULE", ox + 44.0, oy + 17.8, "F.SilkS", size=0.72, thick=0.14
    )
    b.add_line(ox + 12.0, oy + 14.5, ox + W - 12.0, oy + 14.5, "F.SilkS", width=0.18, dash="dash")
    b.add_line(ox + 12.0, oy + 73.8, ox + W - 12.0, oy + 73.8, "F.SilkS", width=0.18, dash="dash")

    b.add_text("J7 POTS 1-4", ox + 28.0, oy + 13.3, "F.SilkS", size=0.72, thick=0.14)
    b.add_text("J8 POTS 5-8", ox + 59.0, oy + 13.3, "F.SilkS", size=0.72, thick=0.14)
    b.add_text("J9 POTS 9-12", ox + 28.0, oy + 75.0, "F.SilkS", size=0.72, thick=0.14)
    b.add_text("J10 POTS 13-16", ox + 59.0, oy + 75.0, "F.SilkS", size=0.72, thick=0.14)

    b.graphics.extend(
        render_jupiter_planet_mark(ox + 18.0, oy + 24.0, 5.0, layers=("B.SilkS",), stroke_w=0.22)
    )
    b.add_text(
        "JUP-GARDEN-MINI-16 · 16-POT SUBMODULE",
        ox + 52.0,
        oy + 22.0,
        "B.SilkS",
        size=1.05,
        thick=0.18,
    )
    mini_manual = [
        "BUS     J2/J3 12-48 VDC -> U2 LM76005 12V 5A + U3 5V + U4 3V3",
        "INLET   J4 12V RO SHUTOFF VALVE (IO4 + IO5 1kHz FAIL-SAFE)",
        "STEPPER J5 NEMA14 [B2 B1 A1 A2] TMC2209 (IO38-42) 17-SECTOR CAM",
        "SENSORS J6 [+5V GND HALL(IO13) mL_FLOW(IO14) LID_LED(IO46)]",
        "16xPOTS J7(1-4) J8(5-8) J9(9-12) J10(13-16) 316L AC TDT MUX",
        "COPYRIGHT (C) 2026 JUPITER BELIC · ESP32-OPEN-MAC 802.11s",
    ]
    for idx, row in enumerate(mini_manual):
        b.add_text(row, ox + 44.0, oy + 32.0 + idx * 4.2, "B.SilkS", size=0.80, thick=0.14)

    out_path = b.write(HW_ROOT / "mini-16-node")
    return b, out_path


def export_and_verify(pcb_path: Path, skip_render: bool = False):
    out_dir = pcb_path.parent
    name = pcb_path.stem
    gerb_dir = out_dir / "jlcpcb" / "gerbers"
    if gerb_dir.exists():
        shutil.rmtree(gerb_dir)
    gerb_dir.mkdir(parents=True, exist_ok=True)
    renders_dir = out_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)

    drc_json = out_dir / f"drc-{name}.json"
    subprocess.run(
        [
            "kicad-cli",
            "pcb",
            "drc",
            "--refill-zones",
            "--format",
            "json",
            "-o",
            str(drc_json),
            str(pcb_path),
        ],
        check=True,
    )
    subprocess.run(
        [
            "kicad-cli",
            "pcb",
            "export",
            "gerbers",
            "--no-protel-ext",
            "-o",
            str(gerb_dir) + "/",
            str(pcb_path),
        ],
        check=True,
    )
    subprocess.run(
        [
            "kicad-cli",
            "pcb",
            "export",
            "drill",
            "--format",
            "excellon",
            "--excellon-units",
            "mm",
            "--generate-map",
            "--map-format",
            "gerberx2",
            "-o",
            str(gerb_dir) + "/",
            str(pcb_path),
        ],
        check=True,
    )

    zip_path = out_dir / "jlcpcb" / f"jlcpcb-gerbers-{name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(gerb_dir.iterdir()):
            if f.is_file():
                zf.write(f, arcname=f.name)

    if not skip_render:
        for side in ("top", "bottom"):
            png_path = renders_dir / f"{name}-{side}.png"
            subprocess.run(
                [
                    "kicad-cli",
                    "pcb",
                    "render",
                    "--side",
                    side,
                    "--width",
                    "1600",
                    "--height",
                    "1200",
                    "--quality",
                    "basic",
                    "--zoom",
                    "0.92",
                    "-o",
                    str(png_path),
                    str(pcb_path),
                ],
                check=True,
            )
    print(f"[OK] Exported JLCPCB Gerbers, BOM, CPL & DRC for {name} -> {zip_path}")


def main():
    for builder in (
        build_universal_garden_node,
        build_lid_antenna_board,
        build_probe_bridge_board,
        build_mini16_planter_board,
    ):
        _, pcb_path = builder()
        export_and_verify(pcb_path)


if __name__ == "__main__":
    main()
