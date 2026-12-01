#!/usr/bin/env python3
"""Generate fabrication BOM and SMT Pick-and-Place (CPL) CSVs from the KiCad project.

Outputs:
  out/bom/puck-fgh100mhaamd-bom.csv  (grouped populated BOM, DNP excluded)
  out/bom/puck-fgh100mhaamd-cpl.csv  (SMT Top-side CPL with Y-up coordinates)
"""

from __future__ import annotations

import argparse
import csv
import math
import pathlib
import re
import sys


HW_DIR = pathlib.Path(__file__).resolve().parent.parent
PROJECT = "puck-fgh100mhaamd"
SCH_PATH = HW_DIR / f"{PROJECT}.kicad_sch"
PCB_PATH = HW_DIR / f"{PROJECT}.kicad_pcb"
OUT_BOM_DIR = HW_DIR / "out" / "bom"
BOARD_H_MM = 37.0

# JLCPCB pick-and-place model origin corrections relative to KiCad footprints.
# Values are (dx_mm, dy_mm, rot_deg) in footprint-local Y-up coordinates.
JLCPCB_CPL_OFFSETS: dict[str, tuple[float, float, float]] = {
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": (0.0, 1.10, 0.0),
}


def _nat_key(ref: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z]+)(\d+)(.*)$", ref)
    if m:
        return (m.group(1), int(m.group(2)), m.group(3))
    return (ref, 0, "")


def parse_sch_symbols(sch_path: pathlib.Path) -> dict[str, dict]:
    """Parse placed component symbols and their BOM metadata from the KiCad schematic."""
    text = sch_path.read_text()
    idx = text.find("\t(symbol\n")
    if idx < 0:
        raise RuntimeError("No placed symbols found in schematic")

    chunks = text[idx:].split("\n\t(symbol\n")
    meta: dict[str, dict] = {}
    for i, chunk in enumerate(chunks):
        blk = chunk if i == 0 else "\t(symbol\n" + chunk
        end_m = re.search(r"\n\t\)\n\t\(sheet_instances", blk)
        if end_m:
            blk = blk[: end_m.start() + 3]

        ref_m = re.search(r'\(property "Reference" "([^"]+)"', blk)
        if not ref_m:
            continue
        ref = ref_m.group(1)
        if ref.startswith("#"):
            continue

        val_m = re.search(r'\(property "Value" "([^"]*)"', blk)
        fp_m = re.search(r'\(property "Footprint" "([^"]*)"', blk)
        mpn_m = re.search(r'\(property "MPN" "([^"]*)"', blk)
        lcsc_m = re.search(r'\(property "LCSC" "([^"]*)"', blk)
        desc_m = re.search(r'\(property "Description" "([^"]*)"', blk)
        in_bom_m = re.search(r"\(in_bom (yes|no)\)", blk)
        dnp_m = re.search(r"\(dnp (yes|no)\)", blk)

        fp_str = fp_m.group(1) if fp_m else ""
        if ":" in fp_str:
            fp_str = fp_str.split(":", 1)[1]

        meta[ref] = {
            "value": val_m.group(1) if val_m else "",
            "footprint": fp_str,
            "mpn": mpn_m.group(1) if mpn_m else "",
            "lcsc": lcsc_m.group(1) if lcsc_m else "",
            "description": desc_m.group(1) if desc_m else "",
            "in_bom": (in_bom_m.group(1) == "yes") if in_bom_m else True,
            "dnp": (dnp_m.group(1) == "yes") if dnp_m else False,
        }
    return meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bom-only", action="store_true", help="Only generate BOM CSV (skip PCB/CPL)")
    args = ap.parse_args()

    OUT_BOM_DIR.mkdir(parents=True, exist_ok=True)
    sch_meta = parse_sch_symbols(SCH_PATH)

    # Group by physical part (footprint + MPN + LCSC) so JLCPCB sees one line per unique part.
    groups: dict[tuple[str, str, str], dict] = {}
    for ref in sorted(sch_meta, key=_nat_key):
        info = sch_meta[ref]
        if info["dnp"] or not info["in_bom"]:
            continue
        key = (info["footprint"], info["mpn"], info["lcsc"])
        g = groups.setdefault(key, {"refs": [], "values": [], "descs": []})
        g["refs"].append(ref)
        for k, v in (("values", info["value"]), ("descs", info["description"])):
            if v not in g[k]:
                g[k].append(v)

    bom_csv = OUT_BOM_DIR / f"{PROJECT}-bom.csv"
    sorted_groups = sorted(groups.items(), key=lambda kv: _nat_key(kv[1]["refs"][0]))
    with bom_csv.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Qty", "MPN", "Description"])
        for (fp, mpn, lcsc), g in sorted_groups:
            w.writerow(["/".join(g["values"]), ", ".join(g["refs"]), fp, lcsc, len(g["refs"]), mpn, g["descs"][0]])
    total_bom = sum(len(g["refs"]) for _, g in sorted_groups)
    print(f"Wrote {bom_csv} ({len(sorted_groups)} line items, {total_bom} populated parts)")

    if args.bom_only or not PCB_PATH.exists():
        if not args.bom_only:
            print(f"Skipping CPL: {PCB_PATH.name} not found")
        return 0
    import pcbnew

    board = pcbnew.LoadBoard(str(PCB_PATH))

    cpl_csv = OUT_BOM_DIR / f"{PROJECT}-cpl.csv"
    cpl_rows = []
    for fp in sorted(board.GetFootprints(), key=lambda item: _nat_key(item.GetReference())):
        ref = fp.GetReference()
        if fp.IsDNP() or fp.IsExcludedFromBOM() or fp.IsExcludedFromPosFiles():
            continue
        if not any(pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for pad in fp.Pads()):
            continue
        pos = fp.GetPosition()
        mid_x = pcbnew.ToMM(pos.x)
        mid_y = BOARD_H_MM - pcbnew.ToMM(pos.y)
        layer = "Bottom" if fp.GetLayer() == pcbnew.B_Cu else "Top"
        rot = fp.GetOrientationDegrees() % 360.0
        fp_name = str(fp.GetFPID().GetLibItemName())
        dx, dy, drot = JLCPCB_CPL_OFFSETS.get(fp_name, (0.0, 0.0, 0.0))
        if dx or dy:
            rad = math.radians(rot)
            mid_x += dx * math.cos(rad) - dy * math.sin(rad)
            mid_y += dx * math.sin(rad) + dy * math.cos(rad)
        rot = (rot + drot) % 360.0
        cpl_rows.append((ref, f"{mid_x:.3f}mm", f"{mid_y:.3f}mm", layer, f"{rot:.1f}"))

    with cpl_csv.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(cpl_rows)

    print(f"Wrote {cpl_csv} ({len(cpl_rows)} SMT placements)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
