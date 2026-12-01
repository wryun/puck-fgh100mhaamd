#!/usr/bin/env python3
"""Generate and route 4-layer KiCad 9 PCB for puck-fgh100mhaamd Single USB-C FGH100M-H Puck."""

import argparse
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
import pcbnew

HW_DIR = Path(__file__).resolve().parent.parent
PROJECT = "puck-fgh100mhaamd"
SCH_PATH = HW_DIR / f"{PROJECT}.kicad_sch"
PCB_PATH = HW_DIR / f"{PROJECT}.kicad_pcb"
PRO_PATH = HW_DIR / f"{PROJECT}.kicad_pro"
FR_DIR = HW_DIR / "out" / "freerouting"
PRE_PCB = FR_DIR / "pre_route.kicad_pcb"
PRE_PRO = FR_DIR / "pre_route.kicad_pro"
DSN_PATH = FR_DIR / "board.dsn"
SES_PATH = FR_DIR / "board.ses"
NET_PATH = Path("/tmp/puck_sch.net")

SYS_FP_DIR = Path("/usr/share/kicad/footprints")
LOCAL_FP_DIR = HW_DIR / "libs" / "puck_fgh100mhaamd.pretty"

BOARD_W = 62.0
BOARD_H = 37.0
CORNER_R = 2.0

# 4-layer JLCPCB JLC04161H-7628 stackup (1.6 mm, Economic Green mask, lead-free HASL)
STACKUP_SEXP = """\t\t(stackup
\t\t\t(layer "F.SilkS"
\t\t\t\t(type "Top Silk Screen")
\t\t\t)
\t\t\t(layer "F.Paste"
\t\t\t\t(type "Top Solder Paste")
\t\t\t)
\t\t\t(layer "F.Mask"
\t\t\t\t(type "Top Solder Mask")
\t\t\t\t(color "Green")
\t\t\t\t(thickness 0.01)
\t\t\t)
\t\t\t(layer "F.Cu"
\t\t\t\t(type "copper")
\t\t\t\t(thickness 0.035)
\t\t\t)
\t\t\t(layer "dielectric 1"
\t\t\t\t(type "prepreg")
\t\t\t\t(thickness 0.2104)
\t\t\t\t(material "7628")
\t\t\t\t(epsilon_r 4.6)
\t\t\t\t(loss_tangent 0.02)
\t\t\t)
\t\t\t(layer "In1.Cu"
\t\t\t\t(type "copper")
\t\t\t\t(thickness 0.0175)
\t\t\t)
\t\t\t(layer "dielectric 2"
\t\t\t\t(type "core")
\t\t\t\t(thickness 1.065)
\t\t\t\t(material "FR4")
\t\t\t\t(epsilon_r 4.6)
\t\t\t\t(loss_tangent 0.02)
\t\t\t)
\t\t\t(layer "In2.Cu"
\t\t\t\t(type "copper")
\t\t\t\t(thickness 0.0175)
\t\t\t)
\t\t\t(layer "dielectric 3"
\t\t\t\t(type "prepreg")
\t\t\t\t(thickness 0.2104)
\t\t\t\t(material "7628")
\t\t\t\t(epsilon_r 4.6)
\t\t\t\t(loss_tangent 0.02)
\t\t\t)
\t\t\t(layer "B.Cu"
\t\t\t\t(type "copper")
\t\t\t\t(thickness 0.035)
\t\t\t)
\t\t\t(layer "B.Mask"
\t\t\t\t(type "Bottom Solder Mask")
\t\t\t\t(color "Green")
\t\t\t\t(thickness 0.01)
\t\t\t)
\t\t\t(layer "B.Paste"
\t\t\t\t(type "Bottom Solder Paste")
\t\t\t)
\t\t\t(layer "B.SilkS"
\t\t\t\t(type "Bottom Silk Screen")
\t\t\t)
\t\t\t(copper_finish "HAL lead-free")
\t\t\t(dielectric_constraints yes)
\t\t)"""


def mm(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(pcbnew.FromMM(float(x)), pcbnew.FromMM(float(y)))


def pt_to_seg_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def seg_to_seg_dist(ax1: float, ay1: float, ax2: float, ay2: float,
                    bx1: float, by1: float, bx2: float, by2: float) -> float:
    def ccw(px1: float, py1: float, px2: float, py2: float, px3: float, py3: float) -> float:
        return (px2 - px1) * (py3 - py1) - (py2 - py1) * (px3 - px1)

    d1 = ccw(bx1, by1, bx2, by2, ax1, ay1)
    d2 = ccw(bx1, by1, bx2, by2, ax2, ay2)
    d3 = ccw(ax1, ay1, ax2, ay2, bx1, by1)
    d4 = ccw(ax1, ay1, ax2, ay2, bx2, by2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0
    return min(
        pt_to_seg_dist(ax1, ay1, bx1, by1, bx2, by2),
        pt_to_seg_dist(ax2, ay2, bx1, by1, bx2, by2),
        pt_to_seg_dist(bx1, by1, ax1, ay1, ax2, ay2),
        pt_to_seg_dist(bx2, by2, ax1, ay1, ax2, ay2),
    )


def ensure_netlist() -> Path:
    env = os.environ.copy()
    env.setdefault("HOME", "/tmp")
    if not NET_PATH.exists() or NET_PATH.stat().st_mtime < SCH_PATH.stat().st_mtime:
        subprocess.run(
            ["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(NET_PATH), str(SCH_PATH)],
            env=env,
            check=True,
        )
    return NET_PATH


def parse_netlist(path: Path) -> tuple[dict[str, dict], dict[tuple[str, str], str]]:
    txt = path.read_text()
    comps: dict[str, dict] = {}
    comp_sec = txt[txt.find("(components") : txt.find("(libparts")]
    for blk in comp_sec.split("\n    (comp (ref "):
        m_ref = re.match(r'"([^"]+)"\)', blk)
        if not m_ref:
            continue
        ref = m_ref.group(1)
        val_m = re.search(r'\(value\s+"([^"]*)"\)', blk)
        fp_m = re.search(r'\(footprint\s+"([^"]*)"\)', blk)
        dnp = '(property (name "dnp")' in blk or ref in ("R58", "R63")
        comps[ref] = {
            "ref": ref,
            "value": val_m.group(1) if val_m else "",
            "footprint": fp_m.group(1) if fp_m else "",
            "dnp": dnp,
            "exclude_bom": ref in ("R58", "R63") or ref.startswith(("TP", "MH", "FID")),
        }

    pad_net: dict[tuple[str, str], str] = {}
    nets_sec = txt[txt.find("(nets") :]
    for blk in nets_sec.split("\n    (net "):
        m_name = re.search(r'\(name\s+"([^"]+)"\)', blk)
        if not m_name:
            continue
        raw_name = m_name.group(1)
        if raw_name.startswith("unconnected-"):
            continue
        net_name = raw_name[1:] if raw_name.startswith("/") else raw_name
        for ref, pin in re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"', blk):
            pad_net[(ref, pin)] = net_name
    return comps, pad_net


def load_fp(fp_id: str) -> pcbnew.FOOTPRINT:
    lib, name = fp_id.split(":", 1)
    if lib == "puck_fgh100mhaamd":
        fp = pcbnew.FootprintLoad(str(LOCAL_FP_DIR), name)
    else:
        fp = pcbnew.FootprintLoad(str(SYS_FP_DIR / f"{lib}.pretty"), name)
    if fp is None:
        raise RuntimeError(f"Failed to load footprint {fp_id}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


class PcbBuilder:
    def __init__(self, board: pcbnew.BOARD, comps: dict[str, dict], pad_net: dict[tuple[str, str], str]) -> None:
        self.board = board
        self.comps = comps
        self.pad_net = pad_net
        self.fps: dict[str, pcbnew.FOOTPRINT] = {}
        self.nets: dict[str, pcbnew.NETINFO_ITEM] = {}
        self.placed_vias: list[tuple[float, float, float, str]] = []
        self.placed_tracks: list[tuple[int, str, float, float, float, float, float]] = []
        self.net_lengths: dict[str, float] = {}
        self.silk_fonts: dict[str, str] = {}

        for fp in board.GetFootprints():
            self.fps[fp.GetReference()] = fp
        for name in sorted(set(pad_net.values())):
            self._get_net(name)

    def _get_net(self, name: str) -> pcbnew.NETINFO_ITEM:
        if name not in self.nets:
            ni = self.board.FindNet(name)
            if ni is None:
                ni = pcbnew.NETINFO_ITEM(self.board, name)
                self.board.Add(ni)
            self.nets[name] = ni
        return self.nets[name]

    def sync_existing_routing(self) -> None:
        """Populate placed_tracks and placed_vias from all tracks/vias currently on board."""
        self.placed_tracks.clear()
        self.placed_vias.clear()
        self.net_lengths.clear()
        for item in self.board.GetTracks():
            if isinstance(item, pcbnew.PCB_VIA):
                pos = item.GetPosition()
                self.placed_vias.append((
                    pcbnew.ToMM(pos.x),
                    pcbnew.ToMM(pos.y),
                    pcbnew.ToMM(item.GetWidth(pcbnew.F_Cu)),
                    item.GetNetname(),
                ))
            else:
                s = item.GetStart()
                e = item.GetEnd()
                x1, y1 = pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)
                x2, y2 = pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)
                w = pcbnew.ToMM(item.GetWidth())
                n = item.GetNetname()
                self.placed_tracks.append((item.GetLayer(), n, x1, y1, x2, y2, w))
                self.net_lengths[n] = self.net_lengths.get(n, 0.0) + math.hypot(x2 - x1, y2 - y1)

    def place(
        self,
        ref: str,
        x: float,
        y: float,
        rot: float = 0.0,
        back: bool = False,
        hide_silk_ref: bool = True,
        silk_ref_offset: tuple[float, float] | None = None,
        silk_ref_size: float = 0.70,
    ) -> pcbnew.FOOTPRINT:
        info = self.comps[ref]
        fp = load_fp(info["footprint"])
        fp.SetReference(ref)
        fp.SetValue(info["value"])
        fp.SetPosition(mm(x, y))
        fp.SetOrientationDegrees(rot)
        self.board.Add(fp)
        if back:
            fp.Flip(mm(x, y), False)

        if info["dnp"]:
            fp.SetDNP(True)
        if info["exclude_bom"]:
            fp.SetExcludedFromBOM(True)
        if ref.startswith(("TP", "MH", "FID")):
            fp.SetExcludedFromPosFiles(True)

        ref_field = fp.Reference()
        if hide_silk_ref:
            ref_field.SetVisible(False)
        else:
            ref_field.SetVisible(True)
            ref_field.SetTextSize(mm(silk_ref_size, silk_ref_size))
            ref_field.SetTextThickness(pcbnew.FromMM(0.13))
            if silk_ref_offset is not None:
                rx, ry = silk_ref_offset
                ref_field.SetPosition(mm(x + rx, y + ry))
                ref_field.SetKeepUpright(True)

        fp.Value().SetVisible(False if ref.startswith(("MH", "FID")) else True)
        if ref.startswith("FID"):
            for pad in fp.Pads():
                pad.SetLocalClearance(pcbnew.FromMM(0.65))

        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if not pnum:
                continue
            nname = self.pad_net.get((ref, pnum))
            if nname:
                pad.SetNet(self._get_net(nname))

        self.fps[ref] = fp
        return fp

    def pad_xy(self, ref: str, pin: str) -> tuple[float, float]:
        fp = self.fps[ref]
        for pad in fp.Pads():
            if pad.GetNumber() == pin:
                pos = pad.GetPosition()
                return (pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y))
        raise KeyError(f"Pad {ref}.{pin} not found")

    def pad_xys(self, ref: str, pin: str) -> list[tuple[float, float]]:
        fp = self.fps[ref]
        return [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in fp.Pads() if p.GetNumber() == pin]

    def seg(self, net: str, pts: list[tuple[float, float]], width: float = 0.18, layer: int = pcbnew.F_Cu, locked: bool = False) -> float:
        ni = self._get_net(net)
        total = 0.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            dist = math.hypot(x2 - x1, y2 - y1)
            if dist < 1e-4:
                continue
            tr = pcbnew.PCB_TRACK(self.board)
            tr.SetStart(mm(x1, y1))
            tr.SetEnd(mm(x2, y2))
            tr.SetWidth(pcbnew.FromMM(width))
            tr.SetLayer(layer)
            tr.SetNet(ni)
            tr.SetLocked(locked)
            self.board.Add(tr)
            self.placed_tracks.append((layer, net, x1, y1, x2, y2, width))
            total += dist
        self.net_lengths[net] = self.net_lengths.get(net, 0.0) + total
        return total

    def via(self, net: str, x: float, y: float, dia: float = 0.55, drill: float = 0.30, check_overlap: bool = True, locked: bool = False) -> None:
        if check_overlap:
            for vx, vy, vdia, _ in self.placed_vias:
                if math.hypot(x - vx, y - vy) < 0.5 * (dia + vdia) + 0.21:
                    raise RuntimeError(f"Via collision at ({x:.3f}, {y:.3f}) near ({vx:.3f}, {vy:.3f})")
        v = pcbnew.PCB_VIA(self.board)
        v.SetPosition(mm(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetWidth(pcbnew.F_Cu, pcbnew.FromMM(dia))
        v.SetDrill(pcbnew.FromMM(drill))
        v.SetNet(self._get_net(net))
        v.SetLocked(locked)
        self.board.Add(v)
        self.placed_vias.append((x, y, dia, net))

    def is_via_clear(
        self, x: float, y: float, net: str, dia: float = 0.55, drill: float = 0.30,
        edge_margin: float = 0.60, allow_same_net_pad: bool = False,
    ) -> bool:
        if not (edge_margin <= x <= BOARD_W - edge_margin and edge_margin <= y <= BOARD_H - edge_margin):
            return False
        # Avoid RF_KEEPOUT region
        if 8.0 <= x <= 9.9 and 4.0 <= y <= 9.3:
            return False
        for vx, vy, vdia, _ in self.placed_vias:
            if math.hypot(x - vx, y - vy) < 0.5 * (dia + vdia) + 0.21:
                return False
        for fp in self.fps.values():
            for pad in fp.Pads():
                ls = pad.GetLayerSet()
                if not ls.Contains(pcbnew.F_Cu) and not ls.Contains(pcbnew.B_Cu):
                    continue
                bb = pad.GetBoundingBox()
                x1, x2 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())
                y1, y2 = pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())
                dx = max(0.0, x1 - x, x - x2)
                dy = max(0.0, y1 - y, y - y2)
                rect_dist = math.hypot(dx, dy)
                pnet = pad.GetNetname()
                if pad.IsOnLayer(pcbnew.B_Cu) and pad.IsOnLayer(pcbnew.F_Cu):
                    if rect_dist < drill * 0.5 + 0.45:
                        return False
                if pnet == net:
                    if not allow_same_net_pad and pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                        if rect_dist < dia * 0.5 + 0.05:
                            return False
                    continue
                clr = 0.30 if pnet in ("RF_ANT", "MM_ANT") else 0.17
                if rect_dist < max(drill * 0.5 + 0.31, dia * 0.5 + clr):
                    return False
        for layer, tnet, x1, y1, x2, y2, w in self.placed_tracks:
            if tnet == net:
                continue
            d = pt_to_seg_dist(x, y, x1, y1, x2, y2)
            clr = 0.30 if tnet in ("RF_ANT", "MM_ANT") else 0.17
            if d < 0.5 * w + 0.5 * dia + clr:
                return False
        return True

    def is_seg_clear(
        self, x1: float, y1: float, x2: float, y2: float, net: str,
        width: float = 0.22, layer: int = pcbnew.F_Cu, src_ref: str = "", src_pin: str = "",
    ) -> bool:
        for t_layer, tnet, tx1, ty1, tx2, ty2, tw in self.placed_tracks:
            if t_layer != layer or tnet == net:
                continue
            clr = 0.28 if tnet in ("RF_ANT", "MM_ANT") else 0.18
            if seg_to_seg_dist(x1, y1, x2, y2, tx1, ty1, tx2, ty2) < 0.5 * (width + tw) + clr:
                return False
        for vx, vy, vdia, vnet in self.placed_vias:
            if vnet == net:
                continue
            clr = 0.28 if vnet in ("RF_ANT", "MM_ANT") else 0.18
            if pt_to_seg_dist(vx, vy, x1, y1, x2, y2) < 0.5 * (width + vdia) + clr:
                return False
        for ref, fp in self.fps.items():
            for pad in fp.Pads():
                if not pad.GetLayerSet().Contains(layer):
                    continue
                if ref == src_ref and pad.GetNumber() == src_pin:
                    continue
                pnet = pad.GetNetname()
                if pnet == net:
                    continue
                bb = pad.GetBoundingBox()
                px1, px2 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())
                py1, py2 = pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())
                clr = 0.28 if pnet in ("RF_ANT", "MM_ANT") else 0.18
                for k in range(11):
                    t = k / 10.0
                    sx = x1 + (x2 - x1) * t
                    sy = y1 + (y2 - y1) * t
                    dx = max(0.0, px1 - sx, sx - px2)
                    dy = max(0.0, py1 - sy, sy - py2)
                    if math.hypot(dx, dy) < 0.5 * width + clr:
                        return False
        return True

    def place_plane_via_near(
        self, ref: str, pin: str, net: str, dist: float = 0.95, locked: bool = False,
    ) -> bool:
        fp = self.fps[ref]
        pad_layer = pcbnew.B_Cu if fp.GetLayer() == pcbnew.B_Cu else pcbnew.F_Cu
        cx = pcbnew.ToMM(fp.GetPosition().x)
        cy = pcbnew.ToMM(fp.GetPosition().y)
        px, py = self.pad_xy(ref, pin)
        pad = next(p for p in fp.Pads() if p.GetNumber() == pin)
        min_pad_dim = min(pcbnew.ToMM(pad.GetSize().x), pcbnew.ToMM(pad.GetSize().y))
        stub_w = 0.18 if (ref == "U2" or min_pad_dim <= 0.35) else 0.22

        vx_dir, vy_dir = px - cx, py - cy
        mag = math.hypot(vx_dir, vy_dir)
        base_ang = 0.0 if mag < 1e-4 else math.atan2(vy_dir, vx_dir)

        if abs(vx_dir) >= abs(vy_dir):
            out_card = 0.0 if vx_dir >= 0 else math.pi
            in_card = math.pi - out_card
            perp_cards = (math.pi / 2, -math.pi / 2)
        else:
            out_card = math.pi / 2 if vy_dir >= 0 else -math.pi / 2
            in_card = -out_card
            perp_cards = (0.0, math.pi)

        cardinals = [in_card, out_card, *perp_cards] if ref == "U2" else [out_card, in_card, *perp_cards]
        degs = (0, 15, -15, 30, -30, 45, -45, 60, -60, 75, -75, 90, -90,
                105, -105, 120, -120, 135, -135, 150, -150, 165, -165, 180)
        angles = cardinals + [base_ang + math.radians(d) for d in degs]
        if pad_layer == pcbnew.B_Cu:
            dists = (1.10, 1.30, 1.55, 1.85)
        elif locked:
            dists = (0.75, 0.90, dist, 1.15, 1.40, 1.65, 1.95)
        else:
            dists = (0.72, 0.90, dist, 1.15, 1.40, 1.70, 2.05, 2.40)
        widths = (stub_w,) if stub_w <= 0.18 else (stub_w, 0.18)
        for w_try in widths:
            for d_try in dists:
                for ang in angles:
                    tx, ty = px + math.cos(ang) * d_try, py + math.sin(ang) * d_try
                    if (
                        self.is_via_clear(tx, ty, net)
                        and self.is_seg_clear(px, py, tx, ty, net, width=w_try, layer=pad_layer, src_ref=ref, src_pin=pin)
                    ):
                        self.seg(net, [(px, py), (tx, ty)], width=w_try, layer=pad_layer, locked=locked)
                        self.via(net, tx, ty, locked=locked)
                        return True
        return False

    def place_gnd_via_near(self, ref: str, pin: str = "2", dist: float = 0.95) -> bool:
        return self.place_plane_via_near(ref, pin, "GND", dist=dist, locked=False)

    def add_silk_text(
        self, text: str, x: float, y: float, size: float = 0.65, layer: int = pcbnew.F_SilkS,
        thick: float = 0.12, mirr: bool = False, rot: float = 0.0, font: str | None = None,
    ) -> None:
        t = pcbnew.PCB_TEXT(self.board)
        t.SetText(text)
        t.SetPosition(mm(x, y))
        t.SetTextSize(mm(size, size))
        t.SetTextThickness(pcbnew.FromMM(thick))
        t.SetLayer(layer)
        t.SetMirrored(mirr)
        t.SetTextAngleDegrees(rot)
        self.board.Add(t)
        if font:
            self.silk_fonts[text] = font

    def assert_no_courtyard_overlaps(self) -> None:
        boxes: dict[int, list[tuple[str, float, float, float, float]]] = {pcbnew.F_CrtYd: [], pcbnew.B_CrtYd: []}
        for ref, fp in self.fps.items():
            xs, ys = [], []
            clayer = pcbnew.B_CrtYd if fp.GetLayer() == pcbnew.B_Cu else pcbnew.F_CrtYd
            for gi in fp.GraphicalItems():
                if gi.GetLayer() == clayer:
                    bb = gi.GetBoundingBox()
                    xs.extend([pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())])
                    ys.extend([pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())])
            if not xs:
                bb = fp.GetBoundingBox(False, False)
                xs = [pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())]
                ys = [pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())]
            boxes[clayer].append((ref, min(xs), min(ys), max(xs), max(ys)))

        overlaps = []
        for layer, items in boxes.items():
            for i in range(len(items)):
                r1, x1a, y1a, x1b, y1b = items[i]
                for j in range(i + 1, len(items)):
                    r2, x2a, y2a, x2b, y2b = items[j]
                    if min(x1b, x2b) - max(x1a, x2a) > 0.02 and min(y1b, y2b) - max(y1a, y2a) > 0.02:
                        overlaps.append((r1, r2, layer))
        if overlaps:
            raise RuntimeError(f"Courtyard overlaps detected: {overlaps}")


def draw_outline(board: pcbnew.BOARD, w: float, h: float, r: float) -> None:
    def add_line(x1: float, y1: float, x2: float, y2: float) -> None:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        s.SetStart(mm(x1, y1))
        s.SetEnd(mm(x2, y2))
        board.Add(s)

    def add_arc(cx: float, cy: float, sx: float, sy: float, mx: float, my: float, ex: float, ey: float) -> None:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        d = r / math.sqrt(2.0)
        s.SetArcGeometry(mm(sx, sy), mm(cx + mx * d, cy + my * d), mm(ex, ey))
        board.Add(s)

    add_line(r, 0, w - r, 0)
    add_arc(w - r, r, w - r, 0, +1, -1, w, r)
    add_line(w, r, w, h - r)
    add_arc(w - r, h - r, w, h - r, +1, +1, w - r, h)
    add_line(w - r, h, r, h)
    add_arc(r, h - r, r, h, -1, +1, 0, h - r)
    add_line(0, h - r, 0, r)
    add_arc(r, r, 0, r, -1, -1, r, 0)


def add_zone(
    board: pcbnew.BOARD, net: pcbnew.NETINFO_ITEM, layer: int, poly_pts: list[tuple[float, float]],
    priority: int = 0, clearance: float = 0.20, direct_connect: bool = False,
    min_thickness: float = 0.18, thermal_gap: float = 0.15, spoke_width: float = 0.18,
    min_island_mm: float = 3.0,
) -> pcbnew.ZONE:
    z = pcbnew.ZONE(board)
    z.SetNet(net)
    z.SetLayer(layer)
    z.SetAssignedPriority(priority)
    z.SetLocalClearance(pcbnew.FromMM(clearance))
    z.SetMinThickness(pcbnew.FromMM(min_thickness))
    z.SetThermalReliefGap(pcbnew.FromMM(thermal_gap))
    z.SetThermalReliefSpokeWidth(pcbnew.FromMM(spoke_width))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetMinIslandArea(pcbnew.FromMM(min_island_mm) * pcbnew.FromMM(min_island_mm))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if direct_connect else pcbnew.ZONE_CONNECTION_THERMAL)

    ol = z.Outline()
    idx = ol.NewOutline()
    for px, py in poly_pts:
        ol.Append(pcbnew.FromMM(px), pcbnew.FromMM(py), idx)
    board.Add(z)
    return z


def add_keepout(
    board: pcbnew.BOARD, layers: list[int], poly_pts: list[tuple[float, float]],
    no_tracks: bool = True, no_vias: bool = True, no_pour: bool = True, name: str = "",
) -> pcbnew.ZONE:
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    ls = pcbnew.LSET()
    for lyr in layers:
        ls.AddLayer(lyr)
    z.SetLayerSet(ls)
    z.SetDoNotAllowTracks(no_tracks)
    z.SetDoNotAllowVias(no_vias)
    z.SetDoNotAllowCopperPour(no_pour)
    z.SetDoNotAllowFootprints(False)
    ol = z.Outline()
    idx = ol.NewOutline()
    for px, py in poly_pts:
        ol.Append(pcbnew.FromMM(px), pcbnew.FromMM(py), idx)
    board.Add(z)
    return z


def preprocess_dsn(dsn_path: Path) -> None:
    """Configure FreeRouting rules: strip GND, disable inner layers, split multi-segment fixed wires, pad vias."""
    txt = dsn_path.read_text()

    # 1. Strip GND from default class/netlist (handled by In1.Cu/F.Cu/B.Cu planes + post-route stitch vias)
    #    Keep +3V3 intact: all +3V3 pads already drop via locked vias to In2.Cu plane.
    #    Move MM_ANT & RF_ANT into a dedicated RF_50R DSN class so FreeRouting respects >=0.25mm clearance.
    txt = re.sub(r'\n    \(net "?GND"?\b.*?\n    \)', "", txt, flags=re.S)
    class_re = re.compile(r'(\(class [^\s]+.*?\n    \))', re.S)
    txt = class_re.sub(
        lambda m: re.sub(r'(?<=\s)"?(?:GND|MM_ANT|RF_ANT)"?(?=\s)', "", m.group(1)),
        txt,
    )
    txt = re.sub(r'\n    \(plane "?GND"? [^\n]*\)', "", txt)

    # 2. Split any KiCad-merged multi-segment fixed wire into 2-point segments so fixed vias
    #    never sit on interior polyline vertices (avoids FreeRouting connectivity misdetection)
    wire_re = re.compile(
        r'([ \t]*)\(wire \(path ([^\s)]+) ([^\s)]+)\s+([0-9.\s-]+)\)\(net ([^\n]+?)\)\(type fix\)\)'
    )

    def _split_wire(m: re.Match[str]) -> str:
        indent, layer, w, coords_str, net = m.groups()
        nums = coords_str.split()
        if len(nums) <= 4 or len(nums) % 2 != 0:
            return m.group(0)
        pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums), 2)]
        return "\n".join(
            f"{indent}(wire (path {layer} {w}  {x1} {y1}  {x2} {y2})(net {net})(type fix))"
            for (x1, y1), (x2, y2) in zip(pts, pts[1:])
        )

    txt = wire_re.sub(_split_wire, txt)

    # 2. Override default KiCad track/clearance (200->180/150 um) & remove 600:300 via cleanly
    txt = txt.replace("(width 200)", "(width 180)")
    txt = txt.replace("(clearance 200)", "(clearance 150)")
    if '"Via[0-3]_600:300_um"' in txt:
        if '"Via[0-3]_550:300_um"' in txt:
            txt = re.sub(
                r'\n    \(padstack "Via\[0-3\]_600:300_um".*?\n    \)',
                "",
                txt,
                flags=re.S,
            )
            txt = re.sub(
                r'\(via\s+[^\n]+\)',
                lambda m: re.sub(r'\s*"Via\[0-3\]_600:300_um"', "", m.group(0)),
                txt,
            )
            txt = txt.replace('(use_via "Via[0-3]_600:300_um")', '(use_via "Via[0-3]_550:300_um")')
        else:
            txt = txt.replace("Via[0-3]_600:300_um", "Via[0-3]_550:300_um")
            txt = re.sub(
                r'(\(padstack "Via\[0-3\]_550:300_um".*?\(attach off\)\s*\))',
                lambda m: m.group(1).replace(" 600))", " 550))"),
                txt,
                flags=re.S,
            )

    # Pad 550um via copper shape to 610um inside DSN so FreeRouting leaves >=0.46mm hole-to-hole (>0.45mm rule)
    txt = re.sub(
        r'(\(padstack "Via\[0-3\]_550:300_um".*?\(attach off\)\s*\))',
        lambda m: m.group(1).replace(" 550))", " 610))"),
        txt,
        flags=re.S,
    )

    rf_class = (
        "    (class RF_50R MM_ANT RF_ANT\n"
        "      (circuit\n"
        '        (use_via "Via[0-3]_550:300_um")\n'
        "      )\n"
        "      (rule\n"
        "        (width 340)\n"
        "        (clearance 260)\n"
        "      )\n"
        "    )\n"
    )
    assert "\n  )\n  (wiring\n" in txt, "Expected (network closing followed by (wiring in DSN!"
    txt = txt.replace("\n  )\n  (wiring\n", "\n" + rf_class + "  )\n  (wiring\n", 1)
    assert "(class RF_50R MM_ANT RF_ANT" in txt, "Failed to inject RF_50R class into DSN!"

    assert "    (boundary\n" in txt, "Expected (boundary in DSN structure"
    txt = txt.replace(
        "    (boundary\n",
        (
            "    (autoroute_settings\n"
            "      (layer_rule In1.Cu\n"
            "        (active off)\n"
            "      )\n"
            "      (layer_rule In2.Cu\n"
            "        (active on)\n"
            "        (preferred_direction_trace_costs 20.0)\n"
            "        (against_preferred_direction_trace_costs 20.0)\n"
            "      )\n"
        "    )\n"
            "    (boundary\n"
        ),
        1,
    )
    assert "(layer_rule In1.Cu" in txt and "(active off)" in txt, "Failed to inject In1.Cu active off!"
    assert '(padstack "Via' in txt, "DSN missing Via padstack after preprocessing!"
    assert '(layer In1.Cu' in txt and '(type power)' in txt, "In1.Cu must be power layer in DSN!"
    assert txt.count("(") == txt.count(")"), "Unbalanced parentheses in preprocessed DSN!"
    dsn_path.write_text(txt)


def _route_usbc_dp_dn(
    pb: PcbBuilder,
    href: str,
    dn_net: str,
    dp_net: str,
    inner_dx: float,
    inner_dy: float,
    outer_dx: float,
    outer_dy: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """
    Zero-via bridge for HRO TYPE-C-31-M-12 interleaved D-/D+ pins (B7, A6, A7, B6).
    B7 & A7 bridge on the front (+inside) side; A6 & B6 bridge on the rear (-outside) side.
    Returns (dn_exit_pt, dp_exit_pt) ready for routing into ESD protection.
    """
    b7 = pb.pad_xy(href, "B7")
    a7 = pb.pad_xy(href, "A7")
    a6 = pb.pad_xy(href, "A6")
    b6 = pb.pad_xy(href, "B6")

    pb.seg(dn_net, [b7, (b7[0] + inner_dx, b7[1] + inner_dy), (a7[0] + inner_dx, a7[1] + inner_dy), a7], width=0.18, locked=True)
    dn_exit = (b7[0] + outer_dx, b7[1] + outer_dy)
    pb.seg(dn_net, [b7, dn_exit], width=0.24, locked=True)

    a6_out = (a6[0] + outer_dx, a6[1] + outer_dy)
    b6_out = (b6[0] + outer_dx, b6[1] + outer_dy)
    pb.seg(dp_net, [a6, a6_out, b6_out, b6], width=0.18, locked=True)
    return dn_exit, a6_out


def run_pre() -> None:
    FR_DIR.mkdir(parents=True, exist_ok=True)
    pro_bytes = PRO_PATH.read_bytes()
    netlist_path = ensure_netlist()
    comps, pad_net = parse_netlist(netlist_path)

    board = pcbnew.CreateEmptyBoard()
    board.SetCopperLayerCount(4)
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    draw_outline(board, BOARD_W, BOARD_H, CORNER_R)

    pb = PcbBuilder(board, comps, pad_net)

    # ------------------------------------------------------------------
    # 1. Placement (54.0 x 37.0 mm compact puck floorplan; ALL populated SMT on F.Cu; J1/J2 DNP)
    # ------------------------------------------------------------------
    # Top-Left: Single cable-tie strain-relief hole MH1 + U.FL jack H1 + RF match
    pb.place("MH1", 3.40, 3.40, rot=0, hide_silk_ref=True)
    pb.place("H1",  9.25, 3.30, rot=90, hide_silk_ref=False, silk_ref_offset=(2.5, -0.6), silk_ref_size=0.65)
    pb.place("R63", 7.20, 6.95, rot=270)
    pb.place("R57", 8.95, 6.75, rot=90)
    pb.place("R58", 10.80, 6.95, rot=90)

    # Left half: Quectel FGH100M-H U1
    pb.place("U1", 13.40, 15.00, rot=0, hide_silk_ref=True)

    # Global Optical Fiducials (3 asymmetric corners, F.Cu)
    pb.place("FID1", 59.60,  4.40, rot=0, hide_silk_ref=True)
    pb.place("FID2", 59.60, 34.80, rot=0, hide_silk_ref=True)
    pb.place("FID3",  2.10, 27.00, rot=0, hide_silk_ref=True)

    # Left of U1: VDD_FEM filter (0805 C11/C12 + 0603 R68 RC snubber) & U1 control passives
    pb.place("C11", 1.90,  8.00, rot=90)
    pb.place("C12", 5.00,  8.00, rot=90)
    pb.place("R68", 2.40, 10.60, rot=180)
    pb.place("L2",  2.00, 12.40, rot=0)
    pb.place("C13", 5.00, 11.40, rot=270)
    pb.place("C10", 5.00, 13.30, rot=270)
    pb.place("R48", 4.80, 15.10, rot=0)
    pb.place("R49", 4.80, 16.30, rot=0)
    pb.place("C1",  4.80, 17.50, rot=180)
    pb.place("R47", 4.80, 18.80, rot=180)
    pb.place("R24", 4.80, 20.10, rot=180)

    # Below U1: U1 VBAT/VDD_IO decoupling & GPIO2..6 10k pull-downs (with open U1-J1 routing corridor)
    pb.place("R15",  9.50, 23.80, rot=180)
    pb.place("R16",  9.50, 25.60, rot=180)
    pb.place("R17",  9.50, 27.40, rot=180)
    pb.place("R18", 16.50, 28.00, rot=180)
    pb.place("R26", 16.50, 30.20, rot=180)
    pb.place("C14", 15.00, 22.90, rot=0)
    pb.place("C15", 18.00, 25.00, rot=0)
    pb.place("C16", 18.00, 26.40, rot=0)

    # Top Edge: 3 Status LEDs (USB Green D5, SDIO White D4, ACT Yellow D1, 0805)
    pb.place("D5",  14.40, 2.20, rot=180, hide_silk_ref=True)
    pb.place("R5",  14.40, 4.00, rot=0)
    pb.place("D4",  18.40, 2.20, rot=180, hide_silk_ref=True)
    pb.place("R4",  18.40, 4.00, rot=0)
    pb.place("D1",  22.40, 2.20, rot=180, hide_silk_ref=True)
    pb.place("R13", 22.40, 4.00, rot=0)

    # Above U1: JTAG 10k pull-downs (rotated vertically at 2.60 mm X pitch for open GND via access)
    pb.place("R10", 12.90, 6.80, rot=90)
    pb.place("R11", 15.50, 6.80, rot=90)
    pb.place("R12", 18.10, 6.80, rot=90)
    pb.place("R14", 20.70, 6.80, rot=90)

    # Inter-IC Bay (X = 20.8..28.0): GPIO7..9 pull-downs, 47k SDIO pull-ups & 33R series termination
    pb.place("R27", 21.80,  8.40, rot=0)
    pb.place("R28", 21.80,  9.80, rot=0)
    pb.place("R29", 21.80, 11.20, rot=0)

    pb.place("R22", 24.50, 10.60, rot=270)  # 47k MM_SD_D1 (pad1 +3V3 top, pad2 D1 bot)
    pb.place("R21", 22.85, 17.20, rot=90)   # 47k MM_SD_D0 (pad2 D0 top, pad1 +3V3 bot)
    pb.place("R19", 21.70, 21.85, rot=90)   # 47k MM_SD_CMD (pad2 CMD top, pad1 +3V3 bot)
    pb.place("R25", 23.50, 23.60, rot=270)  # 47k MM_SD_D3 (pad1 +3V3 top, pad2 D3 bot)
    pb.place("R23", 22.50, 28.00, rot=90)   # 47k MM_SD_D2 (pad2 D2 top, pad1 +3V3 bot)

    pb.place("R38", 26.80, 12.60, rot=180)  # 33R SD_D1
    pb.place("R36", 26.80, 14.25, rot=180)  # 33R SD_D0
    pb.place("R33", 26.80, 21.60, rot=180)  # 33R SD_CLK
    pb.place("R35", 26.80, 23.20, rot=180)  # 33R SD_CMD
    pb.place("R41", 26.80, 24.80, rot=180)  # 33R SD_D3
    pb.place("R39", 26.80, 26.40, rot=180)  # 33R SD_D2

    # Bottom-Left: MMECH06-compatible MMDEBUG 2x8 1.27mm THT header J1 (DNP)
    pb.place("J1", 4.50, 33.00, rot=90, hide_silk_ref=False, silk_ref_offset=(-2.2, 0.0), silk_ref_size=0.65)

    # Center-Right: CH32V305RBT6 U2 (rot=180 -> SDIO Left/Bottom-Left, USB_HS Bottom, XTAL Right, LEDs/Ctrl Top)
    pb.place("U2", 35.00, 14.50, rot=180, hide_silk_ref=False, silk_ref_offset=(0.0, 0.0), silk_ref_size=0.80)

    # Around U2: VDD decoupling (tightened to pins) & MCU_BOOT1 pull-down
    pb.place("C21", 29.20,  6.40, rot=0)
    pb.place("R9",  34.60,  6.40, rot=0)
    pb.place("C23", 37.80,  6.60, rot=0)
    pb.place("C22", 42.45, 11.60, rot=90)
    pb.place("C24", 26.80, 10.00, rot=0)
    pb.place("C26", 26.80, 19.50, rot=0)
    pb.place("C25", 40.40, 22.00, rot=0)

    # Right of U2: 8 MHz XTAL X1, 33pF Load Caps & NRST RC
    pb.place("R6",  45.00,  8.20, rot=0)
    pb.place("C6",  45.00,  9.60, rot=0)
    pb.place("C18", 45.00, 11.40, rot=90)
    pb.place("X1",  45.00, 16.00, rot=90, hide_silk_ref=True)
    pb.place("C17", 45.00, 20.60, rot=270)

    # Top-Right: WCH-Link 1x6 2.54mm THT header J2 (DNP)
    pb.place("J2", 41.00, 2.80, rot=90, hide_silk_ref=False, silk_ref_offset=(-2.6, 0.0), silk_ref_size=0.65)

    # Right Edge: BOOT Tactile Switch SW1 (TS-1187A-B-A-B, JLCPCB Basic C318884) + BOOT0 pull-down R8
    pb.place("SW1", 58.20, 12.20, rot=90, hide_silk_ref=True)
    pb.place("R8",  56.80, 17.40, rot=0)

    # Bottom Edge: Main USB-HS Port H2 (flush at Y=37.00, rot=0) + USBLC6 U4 + 5V Surge TVS D6 + CC1/CC2 + C4
    pb.place("U4",  35.50, 24.40, rot=90, hide_silk_ref=True)
    pb.place("C4",  39.00, 24.40, rot=0)
    pb.place("R60", 26.80, 29.40, rot=180)
    pb.place("R61", 42.20, 28.80, rot=0)
    pb.place("D6",  23.50, 32.00, rot=180, hide_silk_ref=True)
    h2_fp = pb.place("H2",  35.50, 33.35, rot=0, hide_silk_ref=False, silk_ref_offset=(6.3, 1.05), silk_ref_size=0.65)
    # Trim H2's front F.SilkS segments so flush Edge_Cuts placement (Y=37.00) does not clip silkscreen
    for gi in list(h2_fp.GraphicalItems()):
        if gi.GetLayer() == pcbnew.F_SilkS:
            sy = pcbnew.ToMM(gi.GetStart().y)
            ey = pcbnew.ToMM(gi.GetEnd().y)
            if sy > 36.85 and ey > 36.85:
                h2_fp.Remove(gi)
            elif ey > 36.85:
                gi.SetEnd(mm(pcbnew.ToMM(gi.GetEnd().x), 36.85))
            elif sy > 36.85:
                gi.SetStart(mm(pcbnew.ToMM(gi.GetStart().x), 36.85))

    # Bottom-Right Bay: SY8089AAAC 3.3V Buck stage (>35 mm from U1 and RF)
    pb.place("C3",  42.40, 23.60, rot=270)
    pb.place("C19", 44.20, 23.60, rot=270)
    pb.place("U3",  47.00, 23.60, rot=180, hide_silk_ref=True)
    pb.place("L1",  51.50, 23.60, rot=0)
    pb.place("C8",  51.30, 27.30, rot=180)
    pb.place("C28", 51.30, 29.30, rot=180)
    pb.place("C20", 51.30, 31.10, rot=180)
    pb.place("R1",  44.90, 27.40, rot=180)
    pb.place("C5",  47.90, 26.60, rot=180)
    pb.place("R2",  47.90, 28.00, rot=180)
    pb.place("R67", 43.20, 32.20, rot=0)
    pb.place("C29", 47.70, 32.20, rot=0)

    # Far-Right Bay: TPS61023DRLR +3V3 -> 5.05V Synchronous Boost for VDD_FEM (>40 mm from U1 and RF)
    pb.place("C30", 54.70, 21.40, rot=270)
    pb.place("L3",  58.20, 21.40, rot=180)
    pb.place("U5",  57.80, 26.20, rot=90, hide_silk_ref=True)
    pb.place("C31", 60.00, 26.90, rot=270)
    pb.place("R69", 55.40, 29.00, rot=0)
    pb.place("R70", 57.80, 29.00, rot=0)
    pb.place("C34", 55.00, 31.00, rot=0)
    pb.place("C32", 55.40, 33.20, rot=0)
    pb.place("C33", 55.40, 35.30, rot=0)

    pb.assert_no_courtyard_overlaps()

    # ------------------------------------------------------------------
    # 2. Locked Critical Controlled-Impedance, SDIO & Analog/Switching Routes
    # ------------------------------------------------------------------
    # A. RF 50-ohm CPWG (H1.1 -> R57.2 -> R63.1, R57.1 -> U1.40 / R58.1)
    h1_1 = pb.pad_xy("H1", "1")
    r57_2 = pb.pad_xy("R57", "2")
    r57_1 = pb.pad_xy("R57", "1")
    r63_1 = pb.pad_xy("R63", "1")
    r58_1 = pb.pad_xy("R58", "1")
    u1_40 = pb.pad_xy("U1", "40")

    pb.seg("RF_ANT", [h1_1, (8.95, 5.75), r57_2], width=0.34, locked=True)
    pb.seg("RF_ANT", [r57_2, (7.20, r57_2[1]), r63_1], width=0.25, locked=True)
    pb.seg("MM_ANT", [r57_1, (8.95, 7.80), (u1_40[0], 7.80), u1_40], width=0.34, locked=True)
    pb.seg("MM_ANT", [r57_1, (10.80, r57_1[1]), r58_1], width=0.25, locked=True)

    # B. USB-HS 90-ohm Diff Pair (H2 bottom -> U4 -> U2.58/59; 100% F.Cu, 0 vias)
    h2_dn, h2_dp = _route_usbc_dp_dn(
        pb, "H2", "USB_HS_N", "USB_HS_P",
        inner_dx=0.0, inner_dy=+1.25, outer_dx=0.0, outer_dy=-1.10,
    )
    u4_1 = pb.pad_xy("U4", "1")
    u4_3 = pb.pad_xy("U4", "3")
    u4_4 = pb.pad_xy("U4", "4")
    u4_6 = pb.pad_xy("U4", "6")
    u2_58 = pb.pad_xy("U2", "58")
    u2_59 = pb.pad_xy("U2", "59")

    pb.seg("USB_HS_N", [h2_dn, (u4_1[0], h2_dn[1]), u4_1, u4_6], width=0.24, locked=True)
    pb.seg("USB_HS_P", [h2_dp, (u4_3[0], h2_dp[1]), u4_3, u4_4], width=0.24, locked=True)
    pb.seg("USB_HS_N", [u4_6, (u4_6[0], 22.35), (u2_58[0], 21.15), u2_58], width=0.24, locked=True)
    pb.seg("USB_HS_P", [u4_4, (u4_4[0], 21.75), (u2_59[0], 21.55), u2_59], width=0.24, locked=True)

    # Lock H2.A5 CC1 escape under H2.B7/A7 bridge to R60.1
    h2_a5 = pb.pad_xy("H2", "A5")
    r60_1 = pb.pad_xy("R60", "1")
    pb.seg("Net-(H2-CC1)", [h2_a5, (h2_a5[0], 32.30)], width=0.18, locked=True)
    pb.via("Net-(H2-CC1)", h2_a5[0], 32.30, dia=0.55, drill=0.30, locked=True)
    pb.seg("Net-(H2-CC1)", [(h2_a5[0], 32.30), (28.00, 32.30)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("Net-(H2-CC1)", 28.00, 32.30, dia=0.55, drill=0.30, locked=True)
    pb.seg("Net-(H2-CC1)", [(28.00, 32.30), (28.00, 30.10), r60_1], width=0.18, locked=True)

    # C. BOOT Tactile Switch SW1 dual-pad bridges (+3V3 & MCU_BOOT0)
    sw1_1 = pb.pad_xys("SW1", "1")
    sw1_2 = pb.pad_xys("SW1", "2")
    pb.seg("+3V3", [sw1_1[0], sw1_1[1]], width=0.22, locked=True)
    pb.seg("MCU_BOOT0", [sw1_2[0], sw1_2[1]], width=0.18, locked=True)

    # D. 8 MHz Crystal Loop (short 4-7 mm locked F.Cu traces)
    u2_5 = pb.pad_xy("U2", "5")
    u2_6 = pb.pad_xy("U2", "6")
    x1_1 = pb.pad_xy("X1", "1")
    x1_2 = pb.pad_xy("X1", "2")
    c17_sig = pb.pad_xy("C17", "1")
    c18_sig = pb.pad_xy("C18", "1")
    pb.seg("OSC_OUT", [u2_6, (42.60, u2_6[1]), (44.20, x1_2[1]), x1_2, c18_sig], width=0.18, locked=True)
    pb.seg("OSC_IN",  [u2_5, (42.60, u2_5[1]), (44.20, x1_1[1]), x1_1, c17_sig], width=0.18, locked=True)

    # E. Buck Switching & Feedback Loop (strictly pad-to-pad)
    u3_3 = pb.pad_xy("U3", "3")
    u3_5 = pb.pad_xy("U3", "5")
    l1_1 = pb.pad_xy("L1", "1")
    l1_2 = pb.pad_xy("L1", "2")
    r1_1 = pb.pad_xy("R1", "1")
    r2_2 = pb.pad_xy("R2", "2")
    c5_2 = pb.pad_xy("C5", "2")
    c8_1 = pb.pad_xy("C8", "1")
    c28_1 = pb.pad_xy("C28", "1")
    c20_1 = pb.pad_xy("C20", "1")

    pb.seg("BUCK_LX", [u3_3, (49.20, u3_3[1]), (50.05, l1_1[1]), l1_1], width=0.35, locked=True)
    pb.seg("BUCK_FB", [u3_5, (45.863, 25.80), (45.41, 26.25), r1_1], width=0.18, locked=True)
    pb.seg("BUCK_FB", [r1_1, (46.40, r1_1[1]), (47.20, c5_2[1]), c5_2], width=0.18, locked=True)
    pb.seg("BUCK_FB", [c5_2, r2_2], width=0.18, locked=True)

    pb.seg("+3V3", [l1_2, (53.10, l1_2[1]), (53.10, 26.35), (53.10, c8_1[1]), c8_1], width=0.45, locked=True)
    pb.seg("+3V3", [(53.10, c8_1[1]), (53.10, c28_1[1]), c28_1], width=0.45, locked=True)
    pb.seg("+3V3", [(53.10, c28_1[1]), (53.10, c20_1[1]), c20_1], width=0.40, locked=True)
    pb.via("+3V3", 53.10, 26.35, dia=0.65, drill=0.35, locked=True)

    # F. Power Distribution: H2 VBUS -> D6 TVS -> 5V_USB -> Buck U3; +3V3 -> Boost U5 -> 5V_FEM_RAW -> L2 -> VDD_FEM
    u4_5 = pb.pad_xy("U4", "5")
    pb.seg("5V_USB", [u4_5, (35.50, 24.40)], width=0.25, locked=True)
    pb.via("5V_USB", 35.50, 24.40, dia=0.55, drill=0.30, locked=True)

    c4_1 = pb.pad_xy("C4", "1")
    pb.seg("5V_USB", [c4_1, (38.30, 23.60)], width=0.30, locked=True)
    pb.via("5V_USB", 38.30, 23.60, dia=0.55, drill=0.30, locked=True)

    h2_vbus = pb.pad_xys("H2", "A4") + pb.pad_xys("H2", "B4")
    h2_va = h2_vbus[0]   # (33.05, 29.305)
    h2_vb = h2_vbus[1]   # (37.95, 29.305)
    pb.seg("5V_USB", [h2_va, (33.05, 28.05)], width=0.45, locked=True)
    pb.via("5V_USB", 33.05, 28.05, dia=0.65, drill=0.35, locked=True)
    pb.seg("5V_USB", [h2_vb, (37.95, 28.05)], width=0.45, locked=True)
    pb.via("5V_USB", 37.95, 28.05, dia=0.65, drill=0.35, locked=True)

    d6_1 = pb.pad_xy("D6", "1")
    pb.seg("5V_USB", [d6_1, (25.50, 30.35)], width=0.50, locked=True)
    pb.via("5V_USB", 25.50, 30.35, dia=0.65, drill=0.35, locked=True)

    c3_1 = pb.pad_xy("C3", "1")
    c19_1 = pb.pad_xy("C19", "1")
    u3_4 = pb.pad_xy("U3", "4")
    u3_1 = pb.pad_xy("U3", "1")
    pb.seg("5V_USB", [c3_1, (42.40, 21.85), (c19_1[0], 21.85), c19_1], width=0.40, locked=True)
    pb.seg("5V_USB", [(c19_1[0], 21.85), (u3_4[0], 21.85), u3_4], width=0.40, locked=True)
    pb.seg("5V_USB", [(42.40, 21.85), (42.40, 21.05)], width=0.40, locked=True)
    pb.via("5V_USB", 42.40, 21.05, dia=0.65, drill=0.35, locked=True)
    pb.seg("5V_USB", [u3_1, (48.85, u3_1[1]), (48.85, 25.60)], width=0.22, locked=True)
    pb.via("5V_USB", 48.85, 25.60, dia=0.55, drill=0.30, locked=True)

    # 5V_USB RC snubber (R67 + C29)
    r67_1 = pb.pad_xy("R67", "1")
    r67_2 = pb.pad_xy("R67", "2")
    c29_1 = pb.pad_xy("C29", "1")
    pb.seg("5V_USB", [r67_1, (41.50, r67_1[1])], width=0.45, locked=True)
    pb.via("5V_USB", 41.50, r67_1[1], dia=0.65, drill=0.35, locked=True)
    pb.seg("SNUB_5V", [r67_2, c29_1], width=0.45, locked=True)

    # B.Cu 5V_USB distribution (H2 <-> D6 TVS / U4.5 / C4.1 / C3 / U3 / R67; explicit shared T-vertices)
    pb.seg("5V_USB", [(35.50, 24.40), (37.50, 24.40), (38.30, 23.60)], width=0.55, layer=pcbnew.B_Cu, locked=True)
    pb.seg("5V_USB", [(38.30, 23.60), (42.40, 23.60), (42.40, 21.05)], width=0.65, layer=pcbnew.B_Cu, locked=True)
    pb.seg("5V_USB", [(42.40, 23.60), (42.40, 25.60), (48.85, 25.60)], width=0.50, layer=pcbnew.B_Cu, locked=True)
    pb.seg("5V_USB", [(42.40, 25.60), (41.50, 26.50), (41.50, r67_1[1])], width=0.50, layer=pcbnew.B_Cu, locked=True)
    pb.seg("5V_USB", [(37.50, 24.40), (37.50, 28.05), (37.95, 28.05)], width=0.55, layer=pcbnew.B_Cu, locked=True)
    pb.seg("5V_USB", [(37.50, 28.05), (36.50, 29.05), (34.05, 29.05), (33.05, 28.05)], width=0.55, layer=pcbnew.B_Cu, locked=True)
    pb.seg("5V_USB", [(33.05, 28.05), (27.80, 28.05), (25.50, 30.35)], width=0.55, layer=pcbnew.B_Cu, locked=True)

    # E2. TPS61023DRLR +3V3 -> 5.05V Synchronous Boost stage (U5, L3, R69/R70, C30..C34)
    u5_1 = pb.pad_xy("U5", "1")  # BOOST_FB
    u5_2 = pb.pad_xy("U5", "2")  # EN (+3V3)
    u5_3 = pb.pad_xy("U5", "3")  # VIN (+3V3)
    u5_5 = pb.pad_xy("U5", "5")  # BOOST_SW
    u5_6 = pb.pad_xy("U5", "6")  # 5V_FEM_RAW
    l3_1 = pb.pad_xy("L3", "1")  # BOOST_SW
    l3_2 = pb.pad_xy("L3", "2")  # +3V3
    c30_1 = pb.pad_xy("C30", "1")
    c31_1 = pb.pad_xy("C31", "1")
    c32_1 = pb.pad_xy("C32", "1")
    c33_1 = pb.pad_xy("C33", "1")
    c34_1 = pb.pad_xy("C34", "1")
    r69_1 = pb.pad_xy("R69", "1")
    r69_2 = pb.pad_xy("R69", "2")
    r70_1 = pb.pad_xy("R70", "1")

    pb.seg("BOOST_SW", [u5_5, (u5_5[0], 24.00), (59.70, 24.00), (59.70, l3_1[1]), l3_1], width=0.35, locked=True)
    pb.seg("+3V3", [c30_1, (l3_2[0], c30_1[1]), l3_2], width=0.45, locked=True)
    pb.via("+3V3", c30_1[0], 19.65, dia=0.65, drill=0.35, locked=True)
    pb.seg("+3V3", [c30_1, (c30_1[0], 19.65)], width=0.45, locked=True)
    pb.seg("+3V3", [u5_2, u5_3, (59.10, u5_3[1]), (59.60, c31_1[1]), c31_1], width=0.25, locked=True)
    pb.via("+3V3", 60.90, c31_1[1], dia=0.55, drill=0.30, locked=True)
    pb.seg("+3V3", [c31_1, (60.90, c31_1[1])], width=0.30, locked=True)

    pb.seg("BOOST_FB", [u5_1, (u5_1[0], r70_1[1]), r70_1], width=0.18, locked=True)
    pb.seg("BOOST_FB", [r70_1, r69_2], width=0.18, locked=True)

    pb.seg("5V_FEM_RAW", [u5_6, (55.90, u5_6[1]), (54.92, 26.47), r69_1], width=0.35, locked=True)
    pb.seg("5V_FEM_RAW", [r69_1, (54.52, 29.40), c34_1], width=0.45, locked=True)
    pb.seg("5V_FEM_RAW", [c34_1, (54.45, 31.07), c32_1, c33_1], width=0.50, locked=True)
    pb.seg("5V_FEM_RAW", [c32_1, (53.50, c32_1[1])], width=0.50, locked=True)
    pb.via("5V_FEM_RAW", 53.50, c32_1[1], dia=0.65, drill=0.35, locked=True)

    l2_1 = pb.pad_xy("L2", "1")
    l2_2 = pb.pad_xy("L2", "2")
    pb.seg("5V_FEM_RAW", [l2_1, (1.80, l2_1[1]), (1.80, 13.70)], width=0.50, locked=True)
    pb.via("5V_FEM_RAW", 1.80, 13.70, dia=0.65, drill=0.35, locked=True)

    # B.Cu 5V_FEM_RAW trunk (U5 boost out -> south of H2 -> L2.1)
    pb.seg("5V_FEM_RAW", [(53.50, c32_1[1]), (50.80, 35.90), (24.00, 35.90), (19.00, 30.90), (19.00, 29.50), (13.40, 23.90), (1.80, 23.90), (1.80, 13.70)], width=0.60, layer=pcbnew.B_Cu, locked=True)

    # VDD_FEM: L2.2 -> R68 (SNUB_FEM -> C11.1) & C12.1, C13.1, C10.1 -> U1.4
    r68_1 = pb.pad_xy("R68", "1")
    r68_2 = pb.pad_xy("R68", "2")
    c11_1 = pb.pad_xy("C11", "1")
    c12_1 = pb.pad_xy("C12", "1")
    c13_1 = pb.pad_xy("C13", "1")
    c10_1 = pb.pad_xy("C10", "1")
    u1_4 = pb.pad_xy("U1", "4")
    pb.seg("SNUB_FEM", [r68_2, (c11_1[0], r68_2[1]), c11_1], width=0.45, locked=True)
    pb.seg("VDD_FEM", [l2_2, (r68_1[0], l2_2[1]), r68_1], width=0.50, locked=True)
    pb.seg("VDD_FEM", [r68_1, (c12_1[0], r68_1[1]), c12_1], width=0.45, locked=True)
    pb.seg("VDD_FEM", [c12_1, c13_1, (5.80, c13_1[1]), (5.80, c10_1[1]), c10_1], width=0.45, locked=True)
    pb.seg("VDD_FEM", [c10_1, u1_4], width=0.50, locked=True)

    # F2. Locked SDIO Bus (short <= 25 mm, length-matched <= 3 mm, F.Cu over solid In1.Cu GND)
    u2_39 = pb.pad_xy("U2", "39")  # MCU_SD_D0
    u2_40 = pb.pad_xy("U2", "40")  # MCU_SD_D1
    u2_51 = pb.pad_xy("U2", "51")  # MCU_SD_D2
    u2_52 = pb.pad_xy("U2", "52")  # MCU_SD_D3
    u2_53 = pb.pad_xy("U2", "53")  # MCU_SD_CLK
    u2_54 = pb.pad_xy("U2", "54")  # MCU_SD_CMD

    r38_1, r38_2 = pb.pad_xy("R38", "1"), pb.pad_xy("R38", "2")  # D1
    r36_1, r36_2 = pb.pad_xy("R36", "1"), pb.pad_xy("R36", "2")  # D0
    r33_1, r33_2 = pb.pad_xy("R33", "1"), pb.pad_xy("R33", "2")  # CLK
    r35_1, r35_2 = pb.pad_xy("R35", "1"), pb.pad_xy("R35", "2")  # CMD
    r41_1, r41_2 = pb.pad_xy("R41", "1"), pb.pad_xy("R41", "2")  # D3
    r39_1, r39_2 = pb.pad_xy("R39", "1"), pb.pad_xy("R39", "2")  # D2

    u1_26 = pb.pad_xy("U1", "26")  # MM_SD_D1
    u1_25 = pb.pad_xy("U1", "25")  # MM_SD_D0
    u1_24 = pb.pad_xy("U1", "24")  # MM_SD_CLK
    u1_23 = pb.pad_xy("U1", "23")  # MM_SD_CMD
    u1_20 = pb.pad_xy("U1", "20")  # MM_SD_D3
    u1_19 = pb.pad_xy("U1", "19")  # MM_SD_D2

    r22_2 = pb.pad_xy("R22", "2")  # D1 pull-up
    r21_2 = pb.pad_xy("R21", "2")  # D0 pull-up
    r19_2 = pb.pad_xy("R19", "2")  # CMD pull-up
    r25_2 = pb.pad_xy("R25", "2")  # D3 pull-up
    r23_2 = pb.pad_xy("R23", "2")  # D2 pull-up

    # MCU -> 33R resistors
    pb.seg("MCU_SD_D0", [u2_39, (28.20, u2_39[1]), (27.70, r36_1[1]), r36_1], width=0.18, locked=True)
    pb.seg("MCU_SD_D1", [u2_40, (28.60, u2_40[1]), (28.00, 14.85)], width=0.18, locked=True)
    pb.via("MCU_SD_D1", 28.00, 14.85, dia=0.55, drill=0.30, locked=True)
    pb.seg("MCU_SD_D1", [(28.00, 14.85), (28.00, r38_1[1])], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MCU_SD_D1", 28.00, r38_1[1], dia=0.55, drill=0.30, locked=True)
    pb.seg("MCU_SD_D1", [(28.00, r38_1[1]), r38_1], width=0.18, locked=True)

    pb.seg("MCU_SD_CLK", [u2_53, (33.40, 22.65), (28.20, 22.65), (27.80, r33_1[1]), r33_1], width=0.18, locked=True)
    pb.seg("MCU_SD_CMD", [u2_54, (33.85, 23.20), r35_1], width=0.18, locked=True)

    pb.seg("MCU_SD_D3", [u2_52, (32.80, 21.95)], width=0.18, locked=True)
    pb.via("MCU_SD_D3", 32.80, 21.95, dia=0.55, drill=0.30, locked=True)
    pb.seg("MCU_SD_D3", [(32.80, 21.95), (32.80, r41_1[1]), (28.20, r41_1[1])], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MCU_SD_D3", 28.20, r41_1[1], dia=0.55, drill=0.30, locked=True)
    pb.seg("MCU_SD_D3", [(28.20, r41_1[1]), r41_1], width=0.18, locked=True)

    pb.seg("MCU_SD_D2", [u2_51, (32.10, 21.35)], width=0.18, locked=True)
    pb.via("MCU_SD_D2", 32.10, 21.35, dia=0.55, drill=0.30, locked=True)
    pb.seg("MCU_SD_D2", [(32.10, 21.35), (30.65, 21.35), (27.40, 24.60), (27.40, r39_1[1]), (28.20, r39_1[1])], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MCU_SD_D2", 28.20, r39_1[1], dia=0.55, drill=0.30, locked=True)
    pb.seg("MCU_SD_D2", [(28.20, r39_1[1]), r39_1], width=0.18, locked=True)

    # 33R -> U1 (all 100% F.Cu, length-matched ~22.0-23.3 mm to D2)
    pb.seg("MM_SD_D1", [
        r38_2, (25.60, 12.60), (25.60, 12.18), (24.50, 12.18), (24.50, 13.60),
        (23.50, 13.60), (23.50, 12.18), (22.50, 12.18), (22.50, 13.60),
        (21.50, 13.60), (21.50, 12.18), (20.50, 12.18), (20.50, 13.60),
        (19.80, 13.60), (19.80, u1_26[1]), u1_26,
    ], width=0.18, locked=True)
    pb.seg("MM_SD_D1", [(24.50, 12.18), r22_2], width=0.18, locked=True)

    pb.seg("MM_SD_D0", [
        r36_2, (25.60, 14.25), (25.60, 16.05), (24.70, 16.05), (24.70, 14.20),
        (23.80, 14.20), (23.80, 16.05), (22.85, 16.05), (22.85, 14.20),
        (21.95, 14.20), (21.95, 16.05), (21.05, 16.05), (21.05, 14.20),
        (20.25, 14.20), (20.25, u1_25[1]), u1_25,
    ], width=0.18, locked=True)
    pb.seg("MM_SD_D0", [(22.85, 16.05), r21_2], width=0.18, locked=True)

    pb.seg("MM_SD_CLK", [
        r33_2, (25.50, r33_2[1]), (25.50, 19.60), (24.60, 19.60), (24.60, 20.15),
        (23.70, 20.15), (23.70, 19.60), (21.50, 19.60), (21.50, u1_24[1]), u1_24,
    ], width=0.18, locked=True)

    pb.seg("MM_SD_CMD", [
        r35_2, (24.80, r35_2[1]), (24.80, 20.70), (21.70, 20.70), (20.70, 20.70), (20.70, u1_23[1]), u1_23,
    ], width=0.18, locked=True)
    pb.seg("MM_SD_CMD", [(21.70, 20.70), r19_2], width=0.18, locked=True)

    pb.seg("MM_SD_D3", [
        r41_2, (23.50, r41_2[1]), (22.40, r41_2[1]), (22.40, 25.40),
        (21.60, 25.40), (17.80, 21.60), u1_20,
    ], width=0.18, locked=True)
    pb.seg("MM_SD_D3", [(23.50, r41_2[1]), r25_2], width=0.18, locked=True)

    pb.seg("MM_SD_D2", [r39_2, (22.50, r39_2[1]), (21.20, r39_2[1]), (16.70, 21.90), u1_19], width=0.18, locked=True)
    pb.seg("MM_SD_D2", [(22.50, r39_2[1]), r23_2], width=0.18, locked=True)

    # F3. Locked control & JTAG routes that FreeRouting dropped on necked-retry passes
    r47_1 = pb.pad_xy("R47", "1")
    u1_10 = pb.pad_xy("U1", "10")
    u2_29 = pb.pad_xy("U2", "29")
    pb.seg("MM_BUSY", [r47_1, (6.40, 18.80), (7.30, 18.80), (7.90, 19.40), u1_10], width=0.18, locked=True)
    pb.via("MM_BUSY", 6.40, 18.80, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_BUSY", [(6.40, 18.80), (6.40, 1.60), (31.20, 1.60), (31.20, 5.90), (32.75, 7.45)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_BUSY", 32.75, 7.45, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_BUSY", [(32.75, 7.45), u2_29], width=0.18, locked=True)

    u1_32 = pb.pad_xy("U1", "32")
    r14_1 = pb.pad_xy("R14", "1")
    j1_4 = pb.pad_xy("J1", "4")
    pb.seg("MM_JTAG_TDO", [u1_32, (17.80, 8.30), (20.10, 8.30), (20.10, 7.31), r14_1], width=0.18, locked=True)
    pb.via("MM_JTAG_TDO", 20.10, 8.30, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TDO", [(20.10, 8.30), (18.40, 10.00), (18.40, 20.15), (7.00, 20.15), (7.00, 21.40)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_JTAG_TDO", 7.00, 21.40, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TDO", [(7.00, 21.40), (7.00, 30.30), (5.77, 30.90), j1_4], width=0.18, locked=True)

    u1_35 = pb.pad_xy("U1", "35")
    j1_7 = pb.pad_xy("J1", "7")
    pb.seg("MM_JTAG_TRST", [u1_35, (14.50, 8.20)], width=0.18, locked=True)
    pb.via("MM_JTAG_TRST", 14.50, 8.20, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TRST", [(14.50, 8.20), (14.50, 9.80), (17.80, 9.80), (17.80, 19.55), (6.25, 19.55), (6.25, 20.10)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_JTAG_TRST", 6.25, 20.10, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TRST", [(6.25, 20.10), (6.25, 29.30), (3.30, 29.30), (3.30, 34.20), (8.31, 34.20), j1_7], width=0.18, locked=True)

    u1_34 = pb.pad_xy("U1", "34")
    r11_1 = pb.pad_xy("R11", "1")
    j1_3 = pb.pad_xy("J1", "3")
    pb.seg("MM_JTAG_TDI", [u1_34, (15.60, 8.20), (15.60, 8.10), (15.50, 8.00), r11_1], width=0.18, locked=True)
    pb.via("MM_JTAG_TDI", 15.60, 8.20, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TDI", [(15.60, 8.20), (15.60, 6.60), (21.60, 6.60), (21.60, 9.20), (20.85, 9.95), (20.85, 22.85), (17.75, 22.85), (16.25, 21.35), (8.80, 21.35), (8.80, 23.25), (7.30, 23.25), (7.10, 23.05), (3.60, 23.05)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_JTAG_TDI", 3.60, 23.05, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TDI", [(3.60, 23.05), (3.60, 28.20), (2.70, 29.10), (2.70, 34.80), (5.10, 34.80)], width=0.18, locked=True)
    pb.via("MM_JTAG_TDI", 5.10, 34.80, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TDI", [(5.10, 34.80), (5.77, 34.13), j1_3], width=0.18, layer=pcbnew.B_Cu, locked=True)

    u1_33 = pb.pad_xy("U1", "33")
    r12_1 = pb.pad_xy("R12", "1")
    j1_6 = pb.pad_xy("J1", "6")
    pb.seg("MM_JTAG_TMS", [u1_33, (16.70, 8.20), (16.70, 7.31), r12_1], width=0.18, locked=True)
    pb.via("MM_JTAG_TMS", 16.70, 8.20, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TMS", [(16.70, 8.20), (16.70, 7.20), (21.00, 7.20), (21.00, 9.00), (20.30, 9.70), (20.30, 22.25), (18.00, 22.25), (16.50, 20.75), (8.05, 20.75), (8.05, 22.65)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_JTAG_TMS", 8.05, 22.65, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TMS", [(8.05, 22.65), (8.05, 29.80), (7.60, 30.25), (7.60, 31.17), j1_6], width=0.18, locked=True)

    u1_36 = pb.pad_xy("U1", "36")
    r10_1 = pb.pad_xy("R10", "1")
    j1_5 = pb.pad_xy("J1", "5")
    pb.seg("MM_JTAG_TCK", [u1_36, (13.40, 8.20), (12.90, 7.70), r10_1], width=0.18, locked=True)
    pb.via("MM_JTAG_TCK", 13.40, 8.20, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TCK", [(13.40, 8.20), (13.40, 6.00), (22.15, 6.00), (22.15, 22.10), (22.55, 22.50), (22.55, 23.45), (16.70, 23.45)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_JTAG_TCK", 16.70, 23.45, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TCK", [(16.70, 23.45), (16.70, 24.45), (14.40, 26.75), (14.40, 35.10), (7.04, 35.10)], width=0.18, locked=True)
    pb.via("MM_JTAG_TCK", 7.04, 35.10, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_JTAG_TCK", [(7.04, 35.10), j1_5], width=0.18, layer=pcbnew.B_Cu, locked=True)

    u1_8 = pb.pad_xy("U1", "8")
    r49_2 = pb.pad_xy("R49", "2")
    c1_1 = pb.pad_xy("C1", "1")
    j1_8 = pb.pad_xy("J1", "8")
    u2_26 = pb.pad_xy("U2", "26")
    pb.seg("MM_RESET_N", [r49_2, (5.31, 17.47), c1_1, (5.58, 17.20)], width=0.18, locked=True)
    pb.seg("MM_RESET_N", [(5.58, 17.20), u1_8], width=0.18, locked=True)
    pb.seg("MM_RESET_N", [(5.58, 17.20), (6.95, 17.20), (6.95, 16.30)], width=0.18, locked=True)
    pb.via("MM_RESET_N", 6.95, 16.30, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_RESET_N", [(6.95, 16.30), (7.00, 16.25), (7.00, 9.50), (12.60, 9.50), (12.60, 5.40), (23.60, 5.40)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.seg("MM_RESET_N", [(23.60, 5.40), (23.60, 2.05), (30.60, 2.05), (30.60, 7.20), (29.70, 8.10), (29.70, 11.75), (34.25, 11.75)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_RESET_N", 34.25, 11.75, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_RESET_N", [(34.25, 11.75), u2_26], width=0.18, locked=True)
    pb.seg("MM_RESET_N", [(23.60, 5.40), (23.60, 21.40), (24.30, 22.10), (24.30, 24.30), (15.20, 24.30)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_RESET_N", 15.20, 24.30, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_RESET_N", [(15.20, 24.30), (13.60, 25.90), (13.60, 30.19), (8.31, 30.19), j1_8], width=0.18, locked=True)

    # Short locked MM_WAKE route (avoiding top-edge H1 keepout & keeping SDIO/GPIO bay open)
    r48_2 = pb.pad_xy("R48", "2")
    u1_6 = pb.pad_xy("U1", "6")
    u2_27 = pb.pad_xy("U2", "27")
    j1_16 = pb.pad_xy("J1", "16")
    pb.seg("MM_WAKE", [r48_2, (5.80, r48_2[1]), (6.30, r48_2[1]), (6.40, u1_6[1]), u1_6], width=0.18, locked=True)
    pb.seg("MM_WAKE", [(5.80, r48_2[1]), (5.80, 14.30)], width=0.18, locked=True)
    pb.via("MM_WAKE", 5.80, 14.30, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_WAKE", [(5.80, 14.30), (5.80, 1.15), (31.80, 1.15), (31.80, 5.30), (33.50, 7.00), (33.50, 10.75)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_WAKE", 33.50, 10.75, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_WAKE", [(33.50, 10.75), (33.50, 10.00), (33.75, 9.75), u2_27], width=0.18, locked=True)
    pb.seg("MM_WAKE", [(5.80, 14.30), (4.60, 15.50), (4.60, 22.40)], width=0.18, layer=pcbnew.B_Cu, locked=True)
    pb.via("MM_WAKE", 4.60, 22.40, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_WAKE", [(4.60, 22.40), (4.60, 27.60)], width=0.18, locked=True)
    pb.via("MM_WAKE", 4.60, 27.60, dia=0.55, drill=0.30, locked=True)
    pb.seg("MM_WAKE", [(4.60, 27.60), (13.39, 27.60), j1_16], width=0.18, layer=pcbnew.B_Cu, locked=True)

    # G. +3V3 plane drop vias (every +3V3 pad gets a compact locked via straight to In2.Cu)
    v33_refs = [
        ("R19", "1"), ("R21", "1"), ("R22", "1"), ("R23", "1"), ("R25", "1"),
        ("R2", "1"), ("C5", "1"), ("C14", "1"), ("C15", "1"), ("C16", "1"),
        ("R48", "1"), ("R49", "1"), ("U1", "17"), ("U1", "22"),
        ("R6", "1"), ("C21", "1"), ("C22", "1"), ("C23", "1"), ("C24", "1"), ("C25", "1"), ("C26", "1"), ("C28", "1"),
        ("SW1", "1"), ("U2", "1"), ("U2", "13"), ("U2", "32"), ("U2", "48"), ("U2", "64"),
    ]
    for ref, pin in v33_refs:
        ok_v33 = pb.place_plane_via_near(ref, pin, "+3V3", dist=0.95, locked=True)
        assert ok_v33, f"Failed to place locked +3V3 via for {ref}.{pin}"

    # Route U2.19 (+3V3) 2.05mm inward (+Y) so (u2_18[0]+0.18, u2_18[1]+1.35) stays open for U2.18 GND via
    u2_19 = pb.pad_xy("U2", "19")
    pb.seg("+3V3", [u2_19, (u2_19[0], u2_19[1] + 2.05)], width=0.18, locked=True)
    pb.via("+3V3", u2_19[0], u2_19[1] + 2.05, dia=0.55, drill=0.30, locked=True)

    # Keepouts for FreeRouting: RF front-end (strictly clear of U1.1 at (7.9, 9.5)) & U1 thermal grid
    add_keepout(
        board, [pcbnew.In2_Cu, pcbnew.B_Cu],
        [(8.3, 4.3), (9.6, 4.3), (9.6, 9.0), (8.3, 9.0)],
        name="RF_KEEPOUT",
    )
    add_keepout(
        board, [pcbnew.In2_Cu, pcbnew.B_Cu],
        [(9.6, 11.2), (17.2, 11.2), (17.2, 18.8), (9.6, 18.8)],
        no_tracks=True, no_vias=True, no_pour=False, name="U1_THERMAL_KEEPOUT",
    )

    # Reserve temporary GND via footprints during FreeRouting for tight GND pins
    u2_18_xy = pb.pad_xy("U2", "18")
    u4_2_xy = pb.pad_xy("U4", "2")
    c19_2_xy = pb.pad_xy("C19", "2")
    c21_2_xy = pb.pad_xy("C21", "2")
    r9_2_xy = pb.pad_xy("R9", "2")
    r18_2_xy = pb.pad_xy("R18", "2")
    rsv_boxes = [
        (u2_18_xy[0] + 0.18, u2_18_xy[1] + 1.35, 0.34),
        (u4_2_xy[0], u4_2_xy[1] + 1.02, 0.24),
        (c19_2_xy[0], c19_2_xy[1] + 0.95, 0.24),
        (c21_2_xy[0], c21_2_xy[1] - 0.95, 0.28),
        (r9_2_xy[0] + 0.92, r9_2_xy[1], 0.25),
        (r18_2_xy[0], r18_2_xy[1] + 1.10, 0.25),
    ]
    for rx, ry, hw in rsv_boxes:
        add_keepout(
            board, [pcbnew.F_Cu, pcbnew.B_Cu],
            [(rx - hw, ry - hw), (rx + hw, ry - hw), (rx + hw, ry + hw), (rx - hw, ry + hw)],
            no_tracks=True, no_vias=True, no_pour=False, name="GND_VIA_RSV",
        )

    # Add In2.Cu +3V3 plane BEFORE DSN export so FreeRouting drops vias directly to In2.Cu
    v33_ni = pb._get_net("+3V3")
    in2_poly = [(0.40, 0.40), (BOARD_W - 0.40, 0.40), (BOARD_W - 0.40, BOARD_H - 0.40), (0.40, BOARD_H - 0.40)]
    add_zone(board, v33_ni, pcbnew.In2_Cu, in2_poly, priority=0, clearance=0.20)

    pcbnew.SaveBoard(str(PRE_PCB), board)
    PRO_PATH.write_bytes(pro_bytes)
    shutil.copyfile(PRO_PATH, PRE_PRO)

    b2 = pcbnew.LoadBoard(str(PRE_PCB))
    ok = pcbnew.ExportSpecctraDSN(b2, str(DSN_PATH))
    if not ok:
        raise RuntimeError("ExportSpecctraDSN failed")
    preprocess_dsn(DSN_PATH)
    print(f"Pre-route complete: {PRE_PCB} and {DSN_PATH} ({BOARD_W} x {BOARD_H} mm)")


def run_post() -> None:
    if not PRE_PCB.exists() or not SES_PATH.exists():
        raise RuntimeError(f"Missing {PRE_PCB} or {SES_PATH}; run pre-route and freerouting first")

    pro_bytes = PRO_PATH.read_bytes()
    netlist_path = ensure_netlist()
    comps, pad_net = parse_netlist(netlist_path)

    shutil.copyfile(PRO_PATH, PRE_PRO)
    board = pcbnew.LoadBoard(str(PRE_PCB))
    ok = pcbnew.ImportSpecctraSES(board, str(SES_PATH))
    if not ok:
        raise RuntimeError("ImportSpecctraSES failed")

    # Clamp any sub-0.15mm FreeRouting fanout/neckdown stubs up to 0.15mm min rule
    min_w = pcbnew.FromMM(0.15)
    for tr in board.GetTracks():
        if not isinstance(tr, pcbnew.PCB_VIA) and tr.GetWidth() < min_w:
            tr.SetWidth(min_w)

    # Remove temporary U1 thermal & GND reservation keepouts before dropping GND vias
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    for z in list(board.Zones()):
        if z.GetIsRuleArea() and z.GetZoneName() in ("U1_THERMAL_KEEPOUT", "GND_VIA_RSV"):
            board.Delete(z)

    # Direct-connect IC, connector & shield GND pads to F.Cu zone so tight pins never trigger starved_thermal
    for fp in board.GetFootprints():
        if fp.GetReference() in ("U1", "U2", "U3", "U4", "U5", "D6", "H1", "H2", "J1", "J2"):
            for pad in fp.Pads():
                if pad.GetNetname() == "GND":
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    pb = PcbBuilder(board, comps, pad_net)
    pb.sync_existing_routing()

    # ------------------------------------------------------------------
    # 3. GND Thermal Array, RF Via Fence, Component GND Vias & Planes
    # ------------------------------------------------------------------
    for pad_num in range(41, 66):
        ux, uy = pb.pad_xy("U1", str(pad_num))
        if pb.is_via_clear(ux, uy, "GND", edge_margin=0.45, allow_same_net_pad=True):
            pb.via("GND", ux, uy)

    for pin in ("1", "2", "3", "5", "7", "18", "21", "31", "38", "39"):
        if not pb.place_gnd_via_near("U1", pin, dist=0.95):
            print(f"  [note] no external GND via placed near U1.{pin} (relying on full-connect F.Cu zone)")

    # RF CPWG flanking GND fence vias (outside RF_KEEPOUT)
    for fx, fy in [(7.20, 4.90), (10.30, 4.90), (7.20, 8.20), (10.30, 8.20)]:
        if pb.is_via_clear(fx, fy, "GND"):
            pb.via("GND", fx, fy)

    # H1 U.FL GND pads
    for gx, gy in pb.pad_xys("H1", "2"):
        vx, vy = gx, gy - 1.35
        if pb.is_via_clear(vx, vy, "GND"):
            pb.seg("GND", [(gx, gy), (vx, vy)], width=0.35)
            pb.via("GND", vx, vy)

    # H2 USB-C Shield S1 vias
    for sxy in pb.pad_xys("H2", "S1"):
        for ox, oy in [(-1.35, 0.0), (1.35, 0.0), (0.0, -1.45), (0.0, 1.45)]:
            vx, vy = sxy[0] + ox, sxy[1] + oy
            if pb.is_via_clear(vx, vy, "GND"):
                pb.seg("GND", [sxy, (vx, vy)], width=0.35)
                pb.via("GND", vx, vy)
                break

    # Explicit U4.2 (rot=90 -> downward) GND via
    u4_2 = pb.pad_xy("U4", "2")
    u4_via_y = round(u4_2[1] + 1.02, 3)
    if pb.is_via_clear(u4_2[0], u4_via_y, "GND") and pb.is_seg_clear(u4_2[0], u4_2[1], u4_2[0], u4_via_y, "GND", width=0.22, src_ref="U4", src_pin="2"):
        pb.seg("GND", [u4_2, (u4_2[0], u4_via_y)], width=0.22)
        pb.via("GND", u4_2[0], u4_via_y)

    # Explicit U2.18 GND via inward (+Y, clear of U2.17 LED_USB and U2.19 +3V3 trace)
    u2_18 = pb.pad_xy("U2", "18")
    u2_18_vx = round(u2_18[0] + 0.18, 3)
    u2_18_vy = round(u2_18[1] + 1.35, 3)
    u2_18_ok = False
    if pb.is_via_clear(u2_18_vx, u2_18_vy, "GND"):
        pb.seg("GND", [u2_18, (u2_18[0], round(u2_18[1] + 0.75, 3)), (u2_18_vx, u2_18_vy)], width=0.18)
        pb.via("GND", u2_18_vx, u2_18_vy)
        u2_18_ok = True

    # U2 VSS pins + ICs + passives GND vias (with full segment-clear checks)
    for pin in (("12", "31", "47", "63") if u2_18_ok else ("12", "18", "31", "47", "63")):
        pb.place_gnd_via_near("U2", pin, dist=0.95)

    gnd_refs = [
        ("U3", "2"), ("U5", "4"), ("D6", "2"),
        ("C1", "2"), ("C3", "2"), ("C4", "2"), ("C6", "2"), ("C8", "2"),
        ("C10", "2"), ("C11", "2"), ("C12", "2"), ("C13", "2"), ("C14", "2"), ("C15", "2"),
        ("C16", "2"), ("C17", "2"), ("C18", "2"), ("C19", "2"), ("C20", "2"),
        ("C21", "2"), ("C22", "2"), ("C23", "2"), ("C24", "2"), ("C25", "2"), ("C26", "2"),
        ("C28", "2"), ("C29", "2"), ("C30", "2"), ("C31", "2"), ("C32", "2"), ("C33", "2"), ("C34", "2"),
        ("D1", "1"), ("D4", "1"), ("D5", "1"),
        ("R1", "2"), ("R8", "2"), ("R9", "2"), ("R10", "2"), ("R11", "2"), ("R12", "2"),
        ("R14", "2"), ("R15", "2"), ("R16", "2"), ("R17", "2"), ("R18", "2"), ("R24", "2"),
        ("R26", "2"), ("R27", "2"), ("R28", "2"), ("R29", "2"), ("R47", "2"),
        ("R58", "2"), ("R60", "2"), ("R61", "2"), ("R63", "2"), ("R70", "2"),
    ]
    for ref, pin in gnd_refs:
        if pb.place_gnd_via_near(ref, pin, dist=0.95):
            if ref[0] in ("R", "C", "D"):
                fp_p = pb.fps[ref]
                for p in fp_p.Pads():
                    if p.GetNumber() == pin:
                        p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)
        else:
            fp_p = pb.fps[ref]
            for p in fp_p.Pads():
                if p.GetNumber() == pin:
                    p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
            print(f"  [note] no direct GND via placed near {ref}.{pin} (relying on full-connect copper pour)")

    # Perimeter GND stitch vias (keep top-edge LED and WCHLINK legends clear)
    for px in range(6, int(BOARD_W) - 5, 8):
        for py in (0.75, BOARD_H - 0.75):
            if py < 2.0 and (12.0 <= px <= 24.5 or 38.5 <= px <= 56.5):
                continue
            if pb.is_via_clear(float(px), py, "GND"):
                pb.via("GND", float(px), py)

    gnd_ni = pb._get_net("GND")
    margin = 0.35
    full_poly = [(margin, margin), (BOARD_W - margin, margin), (BOARD_W - margin, BOARD_H - margin), (margin, BOARD_H - margin)]
    add_zone(board, gnd_ni, pcbnew.F_Cu, full_poly, priority=0, clearance=0.16, min_thickness=0.15, thermal_gap=0.15, spoke_width=0.15, min_island_mm=3.0)
    add_zone(board, gnd_ni, pcbnew.In1_Cu, full_poly, priority=0, clearance=0.20, min_thickness=0.25)
    add_zone(board, gnd_ni, pcbnew.B_Cu, full_poly, priority=0, clearance=0.20)

    # ------------------------------------------------------------------
    # 4. Silkscreen Legends (F.SilkS only; B.SilkS clean)
    # ------------------------------------------------------------------
    pb.add_silk_text("TIE",     3.40,  0.85,  size=0.60, thick=0.12)
    pb.add_silk_text("USB",     14.40, 0.78,  size=0.60, thick=0.12)
    pb.add_silk_text("SDIO",    18.40, 0.78,  size=0.60, thick=0.12)
    pb.add_silk_text("ACT",     22.40, 0.78,  size=0.60, thick=0.12)
    pb.add_silk_text("MMDEBUG", 9.00,  35.45, size=0.60, thick=0.12)
    pb.add_silk_text("WCHLINK", 47.35, 0.70,  size=0.65, thick=0.12)
    for jx, jlbl in [(41.00, "3V"), (43.54, "G"), (46.08, "D"), (48.62, "C"), (51.16, "R"), (53.70, "TX")]:
        pb.add_silk_text(jlbl, jx, 5.30, size=0.60, thick=0.12)
    pb.add_silk_text("BOOT",    58.20, 7.45,  size=0.65, thick=0.12)
    pb.fps["H2"].Reference().SetPosition(mm(42.00, 34.40))
    pb.fps["H2"].Reference().SetTextSize(mm(0.65, 0.65))
    pb.add_silk_text("HOST",    42.00, 35.65, size=0.65, thick=0.12)
    pb.add_silk_text("v1.2",    59.60, 31.80, size=0.70, thick=0.12)
    pb.add_silk_text("puck-fgh100mhaamd", 22.20, 35.15, size=0.65, thick=0.12)

    # Verify netlist completeness
    for (ref, pin), expected_net in pad_net.items():
        fp = pb.fps.get(ref)
        assert fp is not None, f"Missing component {ref}"
        matched = [p for p in fp.Pads() if p.GetNumber() == pin]
        assert matched, f"Missing pad {ref}.{pin}"
        for p in matched:
            assert p.GetNetname() == expected_net, f"Net mismatch on {ref}.{pin}: {p.GetNetname()} != {expected_net}"

    pcbnew.SaveBoard(str(PCB_PATH), board)
    PRO_PATH.write_bytes(pro_bytes)

    txt = PCB_PATH.read_text()
    txt = txt.replace("\t(setup\n", "\t(setup\n" + STACKUP_SEXP + "\n", 1)
    for txt_val, face in pb.silk_fonts.items():
        pat = re.compile(r'(\(gr_text "' + re.escape(txt_val) + r'".*?\n(\t+)\(font\n)', re.S)
        txt, cnt = pat.subn(lambda m: f'{m.group(1)}{m.group(2)}\t(face "{face}")\n', txt, count=1)
        assert cnt == 1, f"Failed to inject font {face!r} for {txt_val!r}"
    PCB_PATH.write_text(txt)

    board2 = pcbnew.LoadBoard(str(PCB_PATH))
    for d in list(board2.GetDrawings()):
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetText() in pb.silk_fonts:
            ps = pcbnew.SHAPE_POLY_SET()
            d.TransformTextToPolySet(ps, 0, pcbnew.FromMM(0.01), pcbnew.ERROR_INSIDE)
            ps.Fracture()
            for i in range(ps.OutlineCount()):
                ol = ps.Outline(i)
                sh = pcbnew.PCB_SHAPE(board2)
                sh.SetShape(pcbnew.SHAPE_T_POLY)
                sh.SetLayer(d.GetLayer())
                sh.SetFilled(True)
                sh.SetWidth(0)
                sh.SetPolyPoints([ol.CPoint(k) for k in range(ol.PointCount())])
                board2.Add(sh)
            board2.Delete(d)
    pcbnew.ZONE_FILLER(board2).Fill(board2.Zones())

    pb2 = PcbBuilder(board2, comps, pad_net)
    pb2.sync_existing_routing()
    gnd_anchors = [
        t.GetPosition()
        for t in board2.GetTracks()
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND"
    ] + [
        p.GetPosition()
        for fp in board2.GetFootprints()
        for p in fp.Pads()
        if p.GetNetname() == "GND" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
    ]
    smd_pad_boxes = [
        (
            pcbnew.ToMM(pad.GetBoundingBox().GetLeft()),
            pcbnew.ToMM(pad.GetBoundingBox().GetTop()),
            pcbnew.ToMM(pad.GetBoundingBox().GetRight()),
            pcbnew.ToMM(pad.GetBoundingBox().GetBottom()),
        )
        for fp in board2.GetFootprints()
        for pad in fp.Pads()
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
    ]

    def _clear_of_smd(vx: float, vy: float, r: float = 0.35) -> bool:
        for px1, py1, px2, py2 in smd_pad_boxes:
            if math.hypot(max(0.0, px1 - vx, vx - px2), max(0.0, py1 - vy, vy - py2)) < r:
                return False
        return True

    stitched = 0
    for z in board2.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND" or z.GetLayer() != pcbnew.F_Cu:
            continue
        polys = z.GetFilledPolysList(pcbnew.F_Cu)
        for i in range(polys.OutlineCount()):
            shp = pcbnew.SHAPE_POLY_SET()
            idx = shp.AddOutline(polys.Outline(i))
            for h in range(polys.HoleCount(i)):
                shp.AddHole(polys.Hole(i, h), idx)
            if any(shp.Contains(a) for a in gnd_anchors):
                continue
            bb = polys.Outline(i).BBox()
            x0, y0 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
            x1, y1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
            cands = []
            y = y0 + 0.10
            while y <= y1 - 0.10:
                x = x0 + 0.10
                while x <= x1 - 0.10:
                    if shp.Contains(mm(x, y)) and pb2.is_via_clear(x, y, "GND"):
                        cands.append((round(x, 3), round(y, 3)))
                    x += 0.15
                y += 0.15
            off_pad = [pt for pt in cands if _clear_of_smd(pt[0], pt[1])]
            pool = off_pad
            if pool:
                cx = sum(pt[0] for pt in pool) / len(pool)
                cy = sum(pt[1] for pt in pool) / len(pool)
                bx, by = min(pool, key=lambda pt: (pt[0] - cx) ** 2 + (pt[1] - cy) ** 2)
                pb2.via("GND", bx, by, dia=0.55, drill=0.30, locked=False)
                gnd_anchors.append(mm(bx, by))
                stitched += 1
            else:
                print(f"  [warn] unstitched F.Cu GND island {i} ({x0:.2f},{y0:.2f})..({x1:.2f},{y1:.2f}) has no clear via site")
    if stitched:
        print(f"  Stitched {stitched} isolated F.Cu GND zone island(s)")
        pcbnew.ZONE_FILLER(board2).Fill(board2.Zones())
        pb2.sync_existing_routing()

    # Assert unbroken In1.Cu GND and single-island In2.Cu +3V3
    for z in board2.Zones():
        if z.GetIsRuleArea():
            continue
        if z.GetLayer() == pcbnew.In1_Cu:
            cnt = z.GetFilledPolysList(pcbnew.In1_Cu).OutlineCount()
            assert cnt == 1, f"In1.Cu GND plane has {cnt} islands (expected 1)"
        elif z.GetLayer() == pcbnew.In2_Cu:
            cnt = z.GetFilledPolysList(pcbnew.In2_Cu).OutlineCount()
            assert cnt == 1, f"In2.Cu +3V3 plane has {cnt} islands (expected 1)"

    in1_tracks = [t for t in board2.GetTracks() if not isinstance(t, pcbnew.PCB_VIA) and t.GetLayer() == pcbnew.In1_Cu]
    assert not in1_tracks, f"Found {len(in1_tracks)} tracks on In1.Cu!"

    pcbnew.SaveBoard(str(PCB_PATH), board2)
    PRO_PATH.write_bytes(pro_bytes)

    pb2.sync_existing_routing()
    print(f"Generated 4-layer PCB: {PCB_PATH} ({BOARD_W} x {BOARD_H} mm)")
    for n in ("USB_HS_N", "USB_HS_P",
              "RF_ANT", "MM_ANT", "MCU_SD_CLK", "MM_SD_CLK",
              "MCU_SD_CMD", "MM_SD_CMD", "MCU_SD_D0", "MM_SD_D0", "MCU_SD_D1", "MM_SD_D1",
              "MCU_SD_D2", "MM_SD_D2", "MCU_SD_D3", "MM_SD_D3"):
        print(f"  Length[{n:11s}] = {pb2.net_lengths.get(n, 0.0):6.2f} mm")
    hs_skew = abs(pb2.net_lengths.get("USB_HS_P", 0.0) - pb2.net_lengths.get("USB_HS_N", 0.0))
    print(f"  USB-HS skew = {hs_skew:.3f} mm")

    sdio_totals = {
        sig: pb2.net_lengths.get(f"MCU_SD_{sig}", 0.0) + pb2.net_lengths.get(f"MM_SD_{sig}", 0.0)
        for sig in ("CLK", "CMD", "D0", "D1", "D2", "D3")
    }
    for sig, tot in sdio_totals.items():
        print(f"  SDIO[{sig:3s}] total = {tot:6.2f} mm")
    max_sdio = max(sdio_totals.values())
    min_sdio = min(sdio_totals.values())
    print(f"  SDIO spread = {max_sdio - min_sdio:.2f} mm (max = {max_sdio:.2f} mm)")
    assert max_sdio <= 26.0, f"SDIO max length {max_sdio:.2f} mm exceeds 26.0 mm"
    assert (max_sdio - min_sdio) <= 3.5, f"SDIO skew {max_sdio - min_sdio:.2f} mm exceeds 3.5 mm"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["pre", "post"], required=True)
    args = ap.parse_args()
    if args.phase == "pre":
        run_pre()
    else:
        run_post()


if __name__ == "__main__":
    main()
