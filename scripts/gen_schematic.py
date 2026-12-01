#!/usr/bin/env python3
"""Generate ERC-clean KiCad 9 schematic for puck-fgh100mhaamd Single USB-C FGH100M-H Puck."""

import math
import re
import uuid
from pathlib import Path

HW_DIR = Path(__file__).resolve().parent.parent
PROJECT_NAME = "puck-fgh100mhaamd"
SCH_PATH = HW_DIR / f"{PROJECT_NAME}.kicad_sch"
ROOT_UUID = "a7c3f21e-8d49-4b1a-9e6c-2f51d83b4a01"

SYS_SYM_DIR = Path("/usr/share/kicad/symbols")
LOCAL_SYM_PATH = HW_DIR / "libs" / "puck_fgh100mhaamd.kicad_sym"


def uid() -> str:
    return str(uuid.uuid4())


def extract_symbol(path: Path, name: str) -> str:
    txt = path.read_text()
    needle = f'\t(symbol "{name}"'
    i = txt.find(needle)
    if i < 0:
        raise KeyError(f"Symbol {name} not found in {path}")
    depth = 0
    j = i
    n = len(txt)
    while j < n:
        ch = txt[j]
        if ch == '"':
            j += 1
            while j < n:
                if txt[j] == "\\":
                    j += 2
                    continue
                if txt[j] == '"':
                    break
                j += 1
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return txt[i : j + 1]
        j += 1
    raise RuntimeError(f"Unterminated symbol {name}")


def parse_lib_pins(sym_txt: str) -> dict[str, tuple[float, float]]:
    pins: dict[str, tuple[float, float]] = {}
    for m in re.finditer(
        r'\(pin\s+\w+\s+\w+\s+\(at\s+([\d.\-]+)\s+([\d.\-]+)\s+\d+\).*?\(number\s+"([^"]+)"',
        sym_txt,
        re.S,
    ):
        px, py, num = float(m.group(1)), float(m.group(2)), m.group(3)
        if num not in pins:
            pins[num] = (px, py)
    return pins


def pin_world(sym_pins: dict[str, tuple[float, float]], sx: float, sy: float, rot: int, num: str) -> tuple[float, float]:
    px, py = sym_pins[num]
    rad = math.radians(rot)
    c = round(math.cos(rad))
    s = round(math.sin(rad))
    rx = px * c - py * s
    ry = px * s + py * c
    return (round(sx + rx, 4), round(sy - ry, 4))


def load_embedded_symbols() -> tuple[list[str], dict[str, dict[str, tuple[float, float]]]]:
    sources = [
        (SYS_SYM_DIR / "Device.kicad_sym", "Device", ["R", "C", "L", "FerriteBead", "Crystal", "LED", "D_Zener"]),
        (SYS_SYM_DIR / "Connector.kicad_sym", "Connector", ["Conn_Coaxial", "USB_C_Receptacle_USB2.0_16P"]),
        (SYS_SYM_DIR / "Connector_Generic.kicad_sym", "Connector_Generic", ["Conn_01x06", "Conn_02x08_Odd_Even"]),
        (SYS_SYM_DIR / "Mechanical.kicad_sym", "Mechanical", ["MountingHole", "Fiducial"]),
        (SYS_SYM_DIR / "Switch.kicad_sym", "Switch", ["SW_Push"]),
        (SYS_SYM_DIR / "power.kicad_sym", "power", ["+3V3", "GND", "PWR_FLAG"]),
        (SYS_SYM_DIR / "MCU_WCH_CH32V3.kicad_sym", "MCU_WCH_CH32V3", ["CH32V30xRxTx"]),
        (LOCAL_SYM_PATH, "puck_fgh100mhaamd", ["FGH100M-H", "SY8089AAAC", "TPS61023DRLR"]),
    ]
    blocks: list[str] = []
    pin_map: dict[str, dict[str, tuple[float, float]]] = {}

    for path, lib, names in sources:
        for name in names:
            raw = extract_symbol(path, name)
            full = f"{lib}:{name}"
            pin_map[full] = parse_lib_pins(raw)
            blocks.append(raw.replace(f'\t(symbol "{name}"', f'\t(symbol "{full}"', 1))

    # Flatten Power_Protection:USBLC6-2SC6
    raw_p6 = extract_symbol(SYS_SYM_DIR / "Power_Protection.kicad_sym", "USBLC6-2P6")
    raw_sc6_child = extract_symbol(SYS_SYM_DIR / "Power_Protection.kicad_sym", "USBLC6-2SC6")
    p6_flags = raw_p6[raw_p6.find("\t\t(pin_names") : raw_p6.find("\t\t(property ")]
    sc6_props = raw_sc6_child[raw_sc6_child.find("\t\t(property ") : raw_sc6_child.rfind("\t)")]
    p6_units = raw_p6[raw_p6.find('\t\t(symbol "USBLC6-2P6_'):].replace('(symbol "USBLC6-2P6_', '(symbol "USBLC6-2SC6_')
    raw_sc6 = '\t(symbol "Power_Protection:USBLC6-2SC6"\n' + p6_flags + sc6_props + p6_units
    pin_map["Power_Protection:USBLC6-2SC6"] = parse_lib_pins(raw_sc6)
    blocks.append(raw_sc6)

    return blocks, pin_map


class SchBuilder:
    def __init__(self, pin_map: dict[str, dict[str, tuple[float, float]]]) -> None:
        self.pin_map = pin_map
        self.items: list[str] = []
        self.pwr_idx = 1

    def rect(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.items.append(
            f'\t(rectangle (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f})\n'
            f'\t\t(stroke (width 0.254) (type dash_dot))\n'
            f'\t\t(fill (type none))\n'
            f'\t\t(uuid "{uid()}")\n\t)'
        )

    def text(self, s: str, x: float, y: float, size: float = 2.0, bold: bool = True) -> None:
        esc = s.replace('"', '\\"')
        face = "\n\t\t\t(bold yes)" if bold else ""
        self.items.append(
            f'\t(text "{esc}" (exclude_from_sim no) (at {x:.2f} {y:.2f} 0)\n'
            f'\t\t(effects (font (size {size:.2f} {size:.2f}){face}) (justify left))\n'
            f'\t\t(uuid "{uid()}")\n\t)'
        )

    def wire(self, x1: float, y1: float, x2: float, y2: float) -> None:
        if abs(x1 - x2) < 1e-4 and abs(y1 - y2) < 1e-4:
            return
        self.items.append(
            f'\t(wire (pts (xy {x1:.3f} {y1:.3f}) (xy {x2:.3f} {y2:.3f}))\n'
            f'\t\t(stroke (width 0) (type default))\n'
            f'\t\t(uuid "{uid()}")\n\t)'
        )

    def junction(self, x: float, y: float) -> None:
        self.items.append(f'\t(junction (at {x:.3f} {y:.3f}) (diameter 0) (color 0 0 0 0) (uuid "{uid()}"))')

    def no_connect(self, x: float, y: float) -> None:
        self.items.append(f'\t(no_connect (at {x:.3f} {y:.3f}) (uuid "{uid()}"))')

    def label(self, name: str, x: float, y: float, rot: int = 0) -> None:
        just = "right" if rot == 180 else "left"
        self.items.append(
            f'\t(label "{name}" (at {x:.3f} {y:.3f} {rot})\n'
            f'\t\t(effects (font (size 1.15 1.15)) (justify {just} bottom))\n'
            f'\t\t(uuid "{uid()}")\n\t)'
        )

    def symbol(
        self,
        lib_id: str,
        ref: str,
        val: str,
        x: float,
        y: float,
        rot: int = 0,
        footprint: str = "",
        mpn: str = "",
        desc: str = "",
        lcsc: str = "",
        dnp: bool = False,
        in_bom: bool = True,
        on_board: bool = True,
        hide_val: bool = False,
        ref_offset: tuple[float, float] = (1.5, -1.2),
        val_offset: tuple[float, float] = (1.5, 1.2),
        justify: str = "left",
    ) -> dict[str, tuple[float, float]]:
        pins = self.pin_map[lib_id]
        pin_lines = "\n".join(f'\t\t(pin "{num}" (uuid "{uid()}"))' for num in pins)
        dnp_s = "yes" if dnp else "no"
        bom_s = "yes" if in_bom else "no"
        brd_s = "yes" if on_board else "no"
        hide_ref_s = "\n\t\t\t\t(hide yes)" if ref.startswith("#") else ""
        hide_val_s = "\n\t\t\t\t(hide yes)" if hide_val else ""

        rx, ry = x + ref_offset[0], y + ref_offset[1]
        vx, vy = x + val_offset[0], y + val_offset[1]

        extra_props = []
        if mpn:
            extra_props.append(
                f'\t\t(property "MPN" "{mpn}" (at {x:.3f} {y:.3f} 0)\n'
                f'\t\t\t(effects (font (size 1.0 1.0)) (hide yes))\n\t\t)'
            )
        if lcsc:
            extra_props.append(
                f'\t\t(property "LCSC" "{lcsc}" (at {x:.3f} {y:.3f} 0)\n'
                f'\t\t\t(effects (font (size 1.0 1.0)) (hide yes))\n\t\t)'
            )
        if desc:
            esc_d = desc.replace('"', '\\"')
            extra_props.append(
                f'\t\t(property "Description" "{esc_d}" (at {x:.3f} {y:.3f} 0)\n'
                f'\t\t\t(effects (font (size 1.0 1.0)) (hide yes))\n\t\t)'
            )
        extras = ("\n" + "\n".join(extra_props)) if extra_props else ""

        just_s = "" if justify == "center" else f" (justify {justify})"
        block = (
            f'\t(symbol\n'
            f'\t\t(lib_id "{lib_id}")\n'
            f'\t\t(at {x:.3f} {y:.3f} {rot})\n'
            f'\t\t(unit 1)\n'
            f'\t\t(exclude_from_sim no)\n'
            f'\t\t(in_bom {bom_s})\n'
            f'\t\t(on_board {brd_s})\n'
            f'\t\t(dnp {dnp_s})\n'
            f'\t\t(uuid "{uid()}")\n'
            f'\t\t(property "Reference" "{ref}" (at {rx:.3f} {ry:.3f} 0)\n'
            f'\t\t\t(effects (font (size 1.15 1.15)){just_s}{hide_ref_s})\n'
            f'\t\t)\n'
            f'\t\t(property "Value" "{val}" (at {vx:.3f} {vy:.3f} 0)\n'
            f'\t\t\t(effects (font (size 1.15 1.15)){just_s}{hide_val_s})\n'
            f'\t\t)\n'
            f'\t\t(property "Footprint" "{footprint}" (at {x:.3f} {y:.3f} 0)\n'
            f'\t\t\t(effects (font (size 1.0 1.0)) (hide yes))\n'
            f'\t\t)'
            f'{extras}\n'
            f'{pin_lines}\n'
            f'\t\t(instances\n'
            f'\t\t\t(project "{PROJECT_NAME}"\n'
            f'\t\t\t\t(path "/{ROOT_UUID}"\n'
            f'\t\t\t\t\t(reference "{ref}")\n'
            f'\t\t\t\t\t(unit 1)\n'
            f'\t\t\t\t)\n'
            f'\t\t\t)\n'
            f'\t\t)\n'
            f'\t)'
        )
        self.items.append(block)
        return {num: pin_world(pins, x, y, rot, num) for num in pins}

    def add_pwr(self, net: str, x: float, y: float, rot: int = 0) -> None:
        idx = self.pwr_idx
        self.pwr_idx += 1
        ref = f"#PWR{idx:03d}"
        if net == "+3V3":
            self.symbol("power:+3V3", ref, "+3V3", x, y, rot=rot, in_bom=False, ref_offset=(0, 3.0), val_offset=(0, -2.5), justify="center")
        elif net == "GND":
            self.symbol("power:GND", ref, "GND", x, y, rot=rot, in_bom=False, ref_offset=(0, -3.0), val_offset=(0, 2.2), justify="center")
        elif net == "PWR_FLAG":
            fl_ref = f"#FLG{idx:03d}"
            self.symbol("power:PWR_FLAG", fl_ref, "PWR_FLAG", x, y, rot=rot, in_bom=False, ref_offset=(0, -3.0), val_offset=(0, -2.5), justify="center")
        else:
            raise ValueError(net)

    def add_passive_v(self, lib_id: str, ref: str, val: str, fp: str, mpn: str, desc: str, x: float, y: float, top_net: str, bot_net: str, dnp: bool = False, lcsc: str = "") -> None:
        pts = self.symbol(lib_id, ref, val, x, y, rot=0, footprint=fp, mpn=mpn, desc=desc, lcsc=lcsc, dnp=dnp, ref_offset=(1.8, -1.2), val_offset=(1.8, 1.2), justify="left")
        tx, ty = pts["1"]
        bx, by = pts["2"]
        self.wire(tx, ty, tx, ty - 2.54)
        if top_net in ("+3V3", "GND"):
            self.add_pwr(top_net, tx, ty - 2.54, rot=0)
        else:
            self.label(top_net, tx, ty - 2.54)
        self.wire(bx, by, bx, by + 2.54)
        if bot_net in ("+3V3", "GND"):
            self.add_pwr(bot_net, bx, by + 2.54, rot=0)
        else:
            self.label(bot_net, bx, by + 2.54)

    def add_series_h(self, lib_id: str, ref: str, val: str, fp: str, mpn: str, desc: str, x: float, y: float, left_net: str, right_net: str, dnp: bool = False, lcsc: str = "") -> None:
        pts = self.symbol(lib_id, ref, val, x, y, rot=90, footprint=fp, mpn=mpn, desc=desc, lcsc=lcsc, dnp=dnp, ref_offset=(0, -2.6), val_offset=(0, 2.8), justify="center")
        lx, ly = pts["1"]
        rx, ry = pts["2"]
        self.wire(lx, ly, lx - 3.81, ly)
        if left_net in ("+3V3", "GND"):
            self.add_pwr(left_net, lx - 3.81, ly, rot=90 if left_net == "+3V3" else 270)
        else:
            self.label(left_net, lx - 3.81, ly, rot=180)
        self.wire(rx, ry, rx + 3.81, ry)
        if right_net in ("+3V3", "GND"):
            self.add_pwr(right_net, rx + 3.81, ry, rot=270 if right_net == "+3V3" else 90)
        else:
            self.label(right_net, rx + 3.81, ry, rot=0)

    def add_usbc_port(
        self,
        ref: str,
        esd_ref: str,
        cap_ref: str,
        cc1_ref: str,
        cc2_ref: str,
        y_center: float,
        vbus_net: str,
        dn_net: str,
        dp_net: str,
        add_pwr_flags: bool,
    ) -> None:
        h = self.symbol(
            "Connector:USB_C_Receptacle_USB2.0_16P", ref, "TYPE-C-31-M-12", 27.94, y_center,
            footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", mpn="TYPE-C-31-M-12", lcsc="C165948",
            desc="HRO TYPE-C-31-M-12 USB 2.0 16-pin Type-C Receptacle",
            ref_offset=(-5.08, -19.68), val_offset=(5.08, -19.68),
        )

        # VBUS (A4/A9/B4/B9 stacked)
        vx, vy = h["A4"]
        self.wire(vx, vy, 48.26, vy)
        self.wire(48.26, vy, 50.80, vy)
        self.label(vbus_net, 50.80, vy)
        if add_pwr_flags:
            self.wire(48.26, vy, 48.26, vy - 5.08)
            self.junction(48.26, vy)
            self.add_pwr("PWR_FLAG", 48.26, vy - 5.08, rot=0)

        # CC1 (A5) & CC2 (B5) 5.1k pull-downs to GND
        ax, ay = h["A5"]
        bx, by = h["B5"]
        self.wire(ax, ay, 53.34, ay)
        self.wire(53.34, ay, 53.34, vy)
        self.wire(53.34, vy, 57.15, vy)
        r_cc1 = self.symbol(
            "Device:R", cc1_ref, "5.1k", 60.96, vy, rot=90,
            footprint="Resistor_SMD:R_0402_1005Metric", mpn="0402WGF5101TCE",
            desc="5.1k 1% 0402", lcsc="C25905",
            ref_offset=(0, -2.2), val_offset=(0, 2.2), justify="center",
        )
        self.wire(r_cc1["2"][0], r_cc1["2"][1], 67.31, vy)
        self.add_pwr("GND", 67.31, vy, rot=90)

        self.wire(bx, by, 57.15, by)
        r_cc2 = self.symbol(
            "Device:R", cc2_ref, "5.1k", 60.96, by, rot=90,
            footprint="Resistor_SMD:R_0402_1005Metric", mpn="0402WGF5101TCE",
            desc="5.1k 1% 0402", lcsc="C25905",
            ref_offset=(0, -2.2), val_offset=(0, 2.2), justify="center",
        )
        self.wire(r_cc2["2"][0], r_cc2["2"][1], 67.31, by)
        self.add_pwr("GND", 67.31, by, rot=90)

        # USBLC6-2SC6 ESD protection
        u = self.symbol(
            "Power_Protection:USBLC6-2SC6", esd_ref, "USBLC6-2SC6", 88.90, y_center,
            footprint="Package_TO_SOT_SMD:SOT-23-6", mpn="USBLC6-2SC6",
            desc="USB 2.0 HS Dual-Channel ESD Protection, SOT-23-6", lcsc="C7519",
            ref_offset=(0, -8.89), val_offset=(0, -6.35), justify="center",
        )
        # D- (A7, B7) -> U.1 -> U.6
        a7x, a7y = h["A7"]
        b7x, b7y = h["B7"]
        self.wire(a7x, a7y, 48.26, a7y)
        self.wire(48.26, a7y, 48.26, b7y)
        self.junction(48.26, b7y)
        self.wire(b7x, b7y, 48.26, b7y)
        self.wire(48.26, b7y, u["1"][0], u["1"][1])
        self.label(dn_net, 68.58, b7y)
        self.wire(u["6"][0], u["6"][1], 101.60, u["6"][1])
        self.label(dn_net, 101.60, u["6"][1])

        # D+ (A6, B6) -> U.3 -> U.4
        a6x, a6y = h["A6"]
        b6x, b6y = h["B6"]
        self.wire(b6x, b6y, 48.26, b6y)
        self.wire(48.26, b6y, 48.26, a6y)
        self.junction(48.26, a6y)
        self.wire(a6x, a6y, 48.26, a6y)
        self.wire(48.26, a6y, u["3"][0], u["3"][1])
        self.label(dp_net, 68.58, a6y)
        self.wire(u["4"][0], u["4"][1], 101.60, u["4"][1])
        self.label(dp_net, 101.60, u["4"][1])

        # USBLC6 VBUS & GND
        self.wire(u["5"][0], u["5"][1], u["5"][0], y_center - 10.16)
        self.label(vbus_net, u["5"][0], y_center - 10.16)
        self.wire(u["2"][0], u["2"][1], u["2"][0], y_center + 12.70)
        self.add_pwr("GND", u["2"][0], y_center + 12.70)

        # Decoupling cap next to USBLC6
        self.add_passive_v(
            "Device:C", cap_ref, "100nF", "Capacitor_SMD:C_0402_1005Metric",
            "CL05B104KO5NNNC", "100nF 16V X7R 0402", 111.76, y_center, vbus_net, "GND", lcsc="C1525",
        )

        # SBU1 / SBU2 NC
        self.no_connect(*h["A8"])
        self.no_connect(*h["B8"])

        # GND (A1/A12/B1/B12 stacked) + SHIELD (S1)
        sx, sy = h["S1"]
        gx, gy = h["A1"]
        self.wire(sx, sy, sx, sy + 2.54)
        self.wire(sx, sy + 2.54, gx, sy + 2.54)
        self.wire(gx, gy, gx, sy + 2.54)
        self.junction(gx, sy + 2.54)
        self.wire(gx, sy + 2.54, gx, sy + 5.08)
        self.add_pwr("GND", gx, sy + 5.08)
        if add_pwr_flags:
            self.wire(gx, sy + 2.54, gx + 7.62, sy + 2.54)
            self.wire(gx + 7.62, sy + 2.54, gx + 7.62, sy + 5.08)
            self.add_pwr("PWR_FLAG", gx + 7.62, sy + 5.08, rot=180)


def main() -> None:
    blocks, pin_map = load_embedded_symbols()
    b = SchBuilder(pin_map)

    # ------------------------------------------------------------------
    # Sheet section frames (A3 landscape 420 x 297 mm)
    # ------------------------------------------------------------------
    b.rect(12.70, 12.70, 119.38, 104.14)
    b.text("1. USB-C High-Speed Port (H2), ESD & 5V Surge TVS", 15.24, 17.78)

    b.rect(12.70, 109.22, 119.38, 215.90)
    b.text("2. 3.3V Synchronous Buck Regulator (SY8089AAAC)", 15.24, 114.30)

    b.rect(12.70, 218.44, 119.38, 287.02)
    b.text("2B. 5.05V Synchronous Boost for VDD_FEM (TPS61023)", 15.24, 223.52)

    b.rect(124.46, 12.70, 266.70, 279.40)
    b.text("3. CH32V305RBT6 MCU, 8 MHz XTAL, Reset/Boot & 3 LEDs", 127.00, 17.78)

    b.rect(271.78, 12.70, 406.40, 177.80)
    b.text("4. Quectel FGH100M-H Module, 5V VDD_FEM, RF 50R & SDIO", 274.32, 17.78)

    b.rect(271.78, 182.88, 406.40, 248.92)
    b.text("5. FGH100M-H Control, Pull-Downs & MMDEBUG Header", 274.32, 187.96)

    # ------------------------------------------------------------------
    # Section 1: H2 (USB-HS) + USBLC6-2SC6 ESD + CC Pull-Downs + 5V Surge TVS D6
    # ------------------------------------------------------------------
    b.add_usbc_port("H2", "U4", "C4", "R60", "R61", 58.42, "5V_USB", "USB_HS_N", "USB_HS_P", add_pwr_flags=True)
    d6 = b.symbol(
        "Device:D_Zener", "D6", "SMAJ5.0A", 104.14, 86.36, rot=270,
        footprint="Diode_SMD:D_SMA", mpn="SMAJ5.0A", lcsc="C140902",
        desc="5V 400W Unidirectional Surge TVS Diode, SMA (DO-214AC)",
        ref_offset=(2.5, -1.5), val_offset=(2.5, 1.5), justify="left",
    )
    b.wire(d6["1"][0], d6["1"][1], d6["1"][0], d6["1"][1] - 2.54)
    b.label("5V_USB", d6["1"][0], d6["1"][1] - 2.54)
    b.wire(d6["2"][0], d6["2"][1], d6["2"][0], d6["2"][1] + 2.54)
    b.add_pwr("GND", d6["2"][0], d6["2"][1] + 2.54)

    # ------------------------------------------------------------------
    # Section 2: SY8089AAAC 3.3V Buck Regulator U3
    # ------------------------------------------------------------------
    dy = -17.78
    u3 = b.symbol(
        "puck_fgh100mhaamd:SY8089AAAC", "U3", "SY8089AAAC", 58.42, 165.10 + dy,
        footprint="Package_TO_SOT_SMD:SOT-23-5", mpn="SY8089AAAC", lcsc="C78988",
        desc="2A 1.5MHz Synchronous Buck Regulator 5V->3.3V, SOT-23-5",
        ref_offset=(-7.62, -10.16), val_offset=(7.62, -10.16),
    )
    b.wire(u3["4"][0], u3["4"][1], 40.64, u3["4"][1])
    b.wire(40.64, u3["4"][1], 38.10, u3["4"][1])
    b.wire(u3["1"][0], u3["1"][1], 40.64, u3["1"][1])
    b.wire(40.64, u3["1"][1], 40.64, u3["4"][1])
    b.junction(40.64, u3["4"][1])
    b.label("5V_USB", 38.10, u3["4"][1], rot=180)
    b.wire(u3["2"][0], u3["2"][1], u3["2"][0], 187.96 + dy)
    b.add_pwr("GND", u3["2"][0], 187.96 + dy)

    l1 = b.symbol(
        "Device:L", "L1", "2.2uH", 88.90, 162.56 + dy, rot=90,
        footprint="Inductor_SMD:L_Changjiang_FNR4018S", mpn="CMLO0420H2R2MTT", lcsc="C438930",
        desc="2.2uH 3A (5A Isat) 4020 Shielded Power Inductor", ref_offset=(0, -2.54), val_offset=(0, 2.54), justify="center",
    )
    b.wire(u3["3"][0], u3["3"][1], l1["1"][0], l1["1"][1])
    b.label("BUCK_LX", 78.74, l1["1"][1])
    b.wire(l1["2"][0], l1["2"][1], 104.14, l1["2"][1])
    b.add_pwr("+3V3", 104.14, 152.40 + dy)
    b.wire(104.14, l1["2"][1], 104.14, 152.40 + dy)
    b.junction(104.14, l1["2"][1])
    b.wire(104.14, 162.56 + dy, 111.76, 162.56 + dy)
    b.wire(111.76, 162.56 + dy, 111.76, 154.94 + dy)
    b.add_pwr("PWR_FLAG", 111.76, 154.94 + dy)

    b.wire(u3["5"][0], u3["5"][1], 76.20, u3["5"][1])
    b.wire(76.20, u3["5"][1], 76.20, 175.26 + dy)
    b.label("BUCK_FB", 76.20, 175.26 + dy)

    # Vout = 0.6 V * (1 + R2/R1) = 0.6 * (1 + 100k/22k) = 3.327 V (JLCPCB Basic values)
    b.add_passive_v("Device:R", "R2", "100k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1003TCE", "100k 1% 0402", 83.82, 187.96 + dy, "+3V3", "BUCK_FB", lcsc="C25741")
    b.add_passive_v("Device:C", "C5", "22pF", "Capacitor_SMD:C_0402_1005Metric", "0402CG220J500NT", "22pF 50V C0G 0402", 96.52, 187.96 + dy, "+3V3", "BUCK_FB", lcsc="C1555")
    b.add_passive_v("Device:R", "R1", "22k", "Resistor_SMD:R_0402_1005Metric", "0402WGF2202TCE", "22k 1% 0402", 83.82, 208.28 + dy, "BUCK_FB", "GND", lcsc="C25768")

    b.add_passive_v("Device:C", "C3", "10uF", "Capacitor_SMD:C_0805_2012Metric", "CL21A106KAYNNNE", "10uF 25V X5R 0805", 25.40, 215.90 + dy, "5V_USB", "GND", lcsc="C15850")
    b.add_passive_v("Device:C", "C19", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "100nF 16V X7R 0402", 38.10, 215.90 + dy, "5V_USB", "GND", lcsc="C1525")
    b.add_passive_v("Device:R", "R67", "1R", "Resistor_SMD:R_0603_1608Metric", "0603WAF100KT5E", "1R 1% 0603 (RC Snubber)", 53.34, 205.74 + dy, "5V_USB", "SNUB_5V", lcsc="C22936")
    b.add_passive_v("Device:C", "C29", "10uF", "Capacitor_SMD:C_0805_2012Metric", "CL21A106KAYNNNE", "10uF 25V X5R 0805", 53.34, 223.52 + dy, "SNUB_5V", "GND", lcsc="C15850")
    b.add_passive_v("Device:C", "C28", "10uF", "Capacitor_SMD:C_0603_1608Metric", "CL10A106KP8NNNC", "10uF 10V X5R 0603", 68.58, 215.90 + dy, "+3V3", "GND", lcsc="C19702")
    b.add_passive_v("Device:C", "C8", "10uF", "Capacitor_SMD:C_0603_1608Metric", "CL10A106KP8NNNC", "10uF 10V X5R 0603", 99.06, 215.90 + dy, "+3V3", "GND", lcsc="C19702")
    b.add_passive_v("Device:C", "C20", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "100nF 16V X7R 0402", 111.76, 215.90 + dy, "+3V3", "GND", lcsc="C1525")

    # ------------------------------------------------------------------
    # Section 2B: TPS61023DRLR +3V3 -> 5.05V Synchronous Boost for VDD_FEM
    # ------------------------------------------------------------------
    u5 = b.symbol(
        "puck_fgh100mhaamd:TPS61023DRLR", "U5", "TPS61023DRLR", 58.42, 246.38,
        footprint="Package_TO_SOT_SMD:SOT-563", mpn="TPS61023DRLR", lcsc="C919459",
        desc="3.7A Synchronous Boost Converter 3.3V->5.05V, SOT-563",
        ref_offset=(-7.62, -10.16), val_offset=(7.62, -10.16),
    )
    b.wire(u5["3"][0], u5["3"][1], 40.64, u5["3"][1])
    b.wire(40.64, u5["3"][1], 38.10, u5["3"][1])
    b.wire(u5["2"][0], u5["2"][1], 40.64, u5["2"][1])
    b.wire(40.64, u5["2"][1], 40.64, u5["3"][1])
    b.junction(40.64, u5["3"][1])
    b.add_pwr("+3V3", 38.10, u5["3"][1], rot=90)
    b.wire(u5["4"][0], u5["4"][1], u5["4"][0], 261.62)
    b.add_pwr("GND", u5["4"][0], 261.62)

    b.wire(u5["1"][0], u5["1"][1], 40.64, u5["1"][1])
    b.label("BOOST_FB", 40.64, u5["1"][1], rot=180)

    b.wire(u5["6"][0], u5["6"][1], 88.90, u5["6"][1])
    b.label("5V_FEM_RAW", 88.90, u5["6"][1])

    l3 = b.symbol(
        "Device:L", "L3", "2.2uH", 81.28, u5["5"][1], rot=90,
        footprint="Inductor_SMD:L_Changjiang_FNR4018S", mpn="CMLO0420H2R2MTT", lcsc="C438930",
        desc="2.2uH 3A (5A Isat) 4020 Shielded Power Inductor", ref_offset=(0, -2.54), val_offset=(0, 2.54), justify="center",
    )
    b.wire(u5["5"][0], u5["5"][1], l3["1"][0], l3["1"][1])
    b.label("BOOST_SW", 73.66, l3["1"][1])
    b.wire(l3["2"][0], l3["2"][1], 91.44, l3["2"][1])
    b.add_pwr("+3V3", 91.44, l3["2"][1], rot=270)

    # Vout = 0.595 V * (1 + 75k / 10k) = 5.0575 V
    b.add_passive_v("Device:R", "R69", "75k", "Resistor_SMD:R_0402_1005Metric", "0402WGF7502TCE", "75k 1% 0402", 109.22, 236.22, "5V_FEM_RAW", "BOOST_FB", lcsc="C25798")
    b.add_passive_v("Device:R", "R70", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 109.22, 254.00, "BOOST_FB", "GND", lcsc="C25744")

    b.add_passive_v("Device:C", "C30", "10uF",  "Capacitor_SMD:C_0603_1608Metric", "CL10A106KP8NNNC", "10uF 10V X5R 0603", 20.32, 274.32, "+3V3",       "GND", lcsc="C19702")
    b.add_passive_v("Device:C", "C31", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "100nF 16V X7R 0402", 33.02, 274.32, "+3V3",      "GND", lcsc="C1525")
    b.add_passive_v("Device:C", "C32", "10uF",  "Capacitor_SMD:C_0805_2012Metric", "CL21A106KAYNNNE", "10uF 25V X5R 0805", 68.58, 274.32, "5V_FEM_RAW", "GND", lcsc="C15850")
    b.add_passive_v("Device:C", "C33", "10uF",  "Capacitor_SMD:C_0805_2012Metric", "CL21A106KAYNNNE", "10uF 25V X5R 0805", 81.28, 274.32, "5V_FEM_RAW", "GND", lcsc="C15850")
    b.add_passive_v("Device:C", "C34", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "100nF 16V X7R 0402", 93.98, 274.32, "5V_FEM_RAW","GND", lcsc="C1525")

    # ------------------------------------------------------------------
    # Section 3: CH32V305RBT6 U2, XTAL X1, Reset/Boot, Decoupling, LEDs
    # ------------------------------------------------------------------
    u2 = b.symbol(
        "MCU_WCH_CH32V3:CH32V30xRxTx", "U2", "CH32V305RBT6", 190.50, 106.68,
        footprint="Package_QFP:LQFP-64_10x10mm_P0.5mm", mpn="CH32V305RBT6", lcsc="C5187529",
        desc="WCH 32-bit RISC-V MCU USB-HS + SDIO, LQFP-64",
        ref_offset=(-15.24, -58.42), val_offset=(15.24, -58.42),
    )

    for pnum in ("1", "13", "19", "32"):
        px, py = u2[pnum]
        b.wire(px, py, px, py - 5.08)
    y_vdd = u2["1"][1] - 5.08
    b.wire(u2["1"][0], y_vdd, u2["19"][0], y_vdd)
    b.wire(u2["19"][0], y_vdd, u2["32"][0], y_vdd)
    b.wire(u2["32"][0], y_vdd, u2["13"][0], y_vdd)
    for pnum in ("19", "32"):
        b.junction(u2[pnum][0], y_vdd)
    b.wire(u2["19"][0], y_vdd, u2["19"][0], u2["19"][1] - 10.16)
    b.add_pwr("+3V3", u2["19"][0], u2["19"][1] - 10.16)

    for pnum in ("18", "12"):
        px, py = u2[pnum]
        b.wire(px, py, px, py + 5.08)
    b.wire(u2["18"][0], u2["18"][1] + 5.08, u2["12"][0], u2["12"][1] + 5.08)
    b.junction(u2["18"][0], u2["18"][1] + 5.08)
    b.wire(u2["18"][0], u2["18"][1] + 5.08, u2["18"][0], u2["18"][1] + 10.16)
    b.add_pwr("GND", u2["18"][0], u2["18"][1] + 10.16)

    u2_nets = {
        "7": "MCU_NRST", "60": "MCU_BOOT0", "28": "MCU_BOOT1",
        "17": "LED_USB", "20": "LED_SDIO", "21": "LED_ACT",
        "26": "MM_RESET_N", "27": "MM_WAKE", "29": "MM_BUSY",
        "30": "MM_GPIO3",
        "39": "MCU_SD_D0", "40": "MCU_SD_D1", "51": "MCU_SD_D2",
        "52": "MCU_SD_D3", "53": "MCU_SD_CLK", "54": "MCU_SD_CMD",
        "58": "USB_HS_N", "59": "USB_HS_P",
        "42": "UART1_TX", "46": "SWDIO", "49": "SWCLK",
        "5": "OSC_IN", "6": "OSC_OUT",
    }
    unused_u2 = {
        "2", "3", "4", "8", "9", "10", "11", "14", "15", "16", "22", "23",
        "24", "25", "33", "34", "35", "36", "37", "38", "41", "43",
        "44", "45", "50", "55", "56", "57", "61", "62",
    }
    for pnum, net in u2_nets.items():
        px, py = u2[pnum]
        if px < 190.50:
            b.wire(px, py, px - 5.08, py)
            b.label(net, px - 5.08, py, rot=180)
        else:
            b.wire(px, py, px + 5.08, py)
            b.label(net, px + 5.08, py, rot=0)

    for pnum in sorted(unused_u2, key=int):
        b.no_connect(*u2[pnum])

    x1 = b.symbol(
        "Device:Crystal", "X1", "8MHz", 231.14, 129.54,
        footprint="Crystal:Crystal_SMD_5032-2Pin_5.0x3.2mm", mpn="X50328MSB2GI", lcsc="C115962",
        desc="8MHz 20pF SMD5032 2-pin Crystal", ref_offset=(0, -3.5), val_offset=(0, 3.5), justify="center",
    )
    b.wire(x1["1"][0], x1["1"][1], x1["1"][0] - 5.08, x1["1"][1])
    b.label("OSC_IN", x1["1"][0] - 5.08, x1["1"][1], rot=180)
    b.wire(x1["2"][0], x1["2"][1], x1["2"][0] + 5.08, x1["2"][1])
    b.label("OSC_OUT", x1["2"][0] + 5.08, x1["2"][1], rot=0)

    b.add_passive_v("Device:C", "C17", "33pF", "Capacitor_SMD:C_0402_1005Metric", "0402CG330J500NT", "33pF 50V C0G 0402", 226.06, 152.40, "OSC_IN", "GND", lcsc="C1562")
    b.add_passive_v("Device:C", "C18", "33pF", "Capacitor_SMD:C_0402_1005Metric", "0402CG330J500NT", "33pF 50V C0G 0402", 241.30, 152.40, "OSC_OUT", "GND", lcsc="C1562")

    b.add_passive_v("Device:R", "R6", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 137.16, 187.96, "+3V3", "MCU_NRST", lcsc="C25744")
    b.add_passive_v("Device:C", "C6", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "100nF 16V X7R 0402", 149.86, 187.96, "MCU_NRST", "GND", lcsc="C1525")
    b.add_passive_v("Device:R", "R8", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 162.56, 187.96, "MCU_BOOT0", "GND", lcsc="C25744")
    b.add_passive_v("Device:R", "R9", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 175.26, 187.96, "MCU_BOOT1", "GND", lcsc="C25744")

    # BOOT button SW1 (XKB TS-1187A-B-A-B, JLCPCB Basic C318884): +3V3 -> MCU_BOOT0
    sw1 = b.symbol(
        "Switch:SW_Push", "SW1", "TS-1187A-B-A-B", 195.58, 187.96, rot=0,
        footprint="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A",
        mpn="TS-1187A-B-A-B", lcsc="C318884",
        desc="SMD Tactile Switch 5.1x5.1mm 1.5mm H (BOOT, JLCPCB Basic)",
        ref_offset=(0, -3.5), val_offset=(0, 3.5), justify="center",
    )
    b.wire(sw1["1"][0], sw1["1"][1], sw1["1"][0] - 2.54, sw1["1"][1])
    b.add_pwr("+3V3", sw1["1"][0] - 2.54, sw1["1"][1], rot=90)
    b.wire(sw1["2"][0], sw1["2"][1], sw1["2"][0] + 2.54, sw1["2"][1])
    b.label("MCU_BOOT0", sw1["2"][0] + 2.54, sw1["2"][1], rot=0)

    for idx in range(6):
        cx = 137.16 + idx * 12.70
        b.add_passive_v(
            "Device:C", f"C{21 + idx}", "100nF", "Capacitor_SMD:C_0402_1005Metric",
            "CL05B104KO5NNNC", "100nF 16V X7R 0402", cx, 218.44, "+3V3", "GND", lcsc="C1525",
        )

    # CH32 WCH-Link 2.54mm 1x6 Debug Header J2 (DNP)
    j2 = b.symbol(
        "Connector_Generic:Conn_01x06", "J2", "WCHLINK_1x6_DNP", 231.14, 198.12, rot=0,
        footprint="Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",
        mpn="Header_1x06_2.54mm", desc="DNP 1x6 2.54mm WCH-Link SWD + UART1 Header",
        dnp=True, in_bom=False, ref_offset=(2.5, -9.0), val_offset=(2.5, 10.5), justify="left",
    )
    j2_nets = {
        "1": "+3V3",
        "2": "GND",
        "3": "SWDIO",
        "4": "SWCLK",
        "5": "MCU_NRST",
        "6": "UART1_TX",
    }
    for pin_num, net in j2_nets.items():
        px, py = j2[pin_num]
        b.wire(px, py, px - 5.08, py)
        if net == "+3V3":
            b.add_pwr("+3V3", px - 5.08, py, rot=90)
        elif net == "GND":
            b.add_pwr("GND", px - 5.08, py, rot=270)
        else:
            b.label(net, px - 5.08, py, rot=180)

    led_rows = [
        ("R5",  "330R", "0402WGF3300TCE", "330R 1% 0402", "C25104", "LED_USB",  "LED_USB_A",  "D5", "Green LED",  "LED_SMD:LED_0805_2012Metric", "KT-0805G",  "C2297",  "Hubei Kento Green 0805 LED",  226.06),
        ("R4",  "220R", "0402WGF2200TCE", "220R 1% 0402", "C25091", "LED_SDIO", "LED_SDIO_A", "D4", "White LED",  "LED_SMD:LED_0805_2012Metric", "KT-0805W",  "C34499", "Hubei Kento White 0805 LED",  241.30),
        ("R13", "330R", "0402WGF3300TCE", "330R 1% 0402", "C25104", "LED_ACT",  "LED_ACT_A",  "D1", "Yellow LED", "LED_SMD:LED_0805_2012Metric", "KT-0805Y",  "C2296",  "Hubei Kento Yellow 0805 LED", 256.54),
    ]
    for rref, rval, rmpn, rdesc, rlcsc, src_net, mid_net, dref, dval, dfp, dmpn, dlcsc, ddesc, ly in led_rows:
        b.add_series_h(
            "Device:R", rref, rval, "Resistor_SMD:R_0402_1005Metric",
            rmpn, rdesc, 205.74, ly, src_net, mid_net, lcsc=rlcsc,
        )
        dpts = b.symbol(
            "Device:LED", dref, dval, 246.38, ly, rot=180,
            footprint=dfp, mpn=dmpn, desc=ddesc, lcsc=dlcsc,
            ref_offset=(0, -3.2), val_offset=(0, 3.2), justify="center",
        )
        b.wire(dpts["2"][0], dpts["2"][1], dpts["2"][0] - 5.08, dpts["2"][1])
        b.label(mid_net, dpts["2"][0] - 5.08, dpts["2"][1], rot=180)
        b.wire(dpts["1"][0], dpts["1"][1], dpts["1"][0] + 5.08, dpts["1"][1])
        b.add_pwr("GND", dpts["1"][0] + 5.08, dpts["1"][1], rot=90)

    # ------------------------------------------------------------------
    # Section 4: FGH100M-H Module U1, RF 50R, 5V VDD_FEM, VBAT/VDD_IO, SDIO
    # ------------------------------------------------------------------
    u1 = b.symbol(
        "puck_fgh100mhaamd:FGH100M-H", "U1", "FGH100MHAAMD", 360.68, 76.20,
        footprint="puck_fgh100mhaamd:FGH100M-H", mpn="FGH100MHAAMD", lcsc="C53961956",
        desc="Quectel FGH100M-H 802.11ah Wi-Fi HaLow Module",
        ref_offset=(-15.24, -33.02), val_offset=(15.24, -33.02),
    )

    # U1 Power: VDD_FEM (5V via L2), VBAT (+3V3), VDD_IO (+3V3), GND
    b.wire(u1["4"][0], u1["4"][1], u1["4"][0], u1["4"][1] - 7.62)
    b.label("VDD_FEM", u1["4"][0], u1["4"][1] - 7.62)
    b.wire(u1["17"][0], u1["17"][1], u1["17"][0], u1["17"][1] - 7.62)
    b.add_pwr("+3V3", u1["17"][0], u1["17"][1] - 7.62)
    b.wire(u1["22"][0], u1["22"][1], u1["22"][0], u1["22"][1] - 7.62)
    b.add_pwr("+3V3", u1["22"][0], u1["22"][1] - 7.62)
    b.wire(u1["1"][0], u1["1"][1], u1["1"][0], u1["1"][1] + 5.08)
    b.add_pwr("GND", u1["1"][0], u1["1"][1] + 5.08)

    for res_pin in ("9", "27", "37"):
        b.no_connect(*u1[res_pin])

    # RF Front-End
    b.wire(u1["40"][0], u1["40"][1], u1["40"][0] - 5.08, u1["40"][1])
    b.label("MM_ANT", u1["40"][0] - 5.08, u1["40"][1], rot=180)

    rf_y = 27.94
    r57 = b.symbol(
        "Device:R", "R57", "0R", 294.64, rf_y, rot=90,
        footprint="Resistor_SMD:R_0402_1005Metric", mpn="0402WGF0000TCE", lcsc="C17168", desc="0R 0402",
        ref_offset=(0, -2.54), val_offset=(0, 2.54), justify="center",
    )
    b.wire(r57["1"][0], r57["1"][1], r57["1"][0] - 5.08, r57["1"][1])
    b.label("MM_ANT", r57["1"][0] - 5.08, r57["1"][1], rot=180)
    b.wire(r57["2"][0], r57["2"][1], 322.58, rf_y)
    b.label("RF_ANT", 312.42, rf_y)

    for rref, rnet, rx in [("R58", "MM_ANT", 279.40), ("R63", "RF_ANT", 314.96)]:
        rpts = b.symbol(
            "Device:R", rref, "DNF", rx, 38.10, rot=0,
            footprint="Resistor_SMD:R_0402_1005Metric", mpn="DNF", desc="DNF RF Pi-match shunt",
            dnp=True, in_bom=False, ref_offset=(1.6, -1.2), val_offset=(1.6, 1.2),
        )
        b.wire(rpts["1"][0], rpts["1"][1], rpts["1"][0], rpts["1"][1] - 2.54)
        b.label(rnet, rpts["1"][0], rpts["1"][1] - 2.54)
        b.wire(rpts["2"][0], rpts["2"][1], rpts["2"][0], rpts["2"][1] + 2.54)
        b.add_pwr("GND", rpts["2"][0], rpts["2"][1] + 2.54)

    h1 = b.symbol(
        "Connector:Conn_Coaxial", "H1", "U.FL-R-SMT-1(10)", 327.66, rf_y, rot=0,
        footprint="Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical", mpn="U.FL-R-SMT-1(10)", lcsc="C88373",
        desc="Hirose U.FL-R-SMT-1(10) 50-ohm Vertical SMD Coaxial Jack", ref_offset=(0, -3.5), val_offset=(3.5, 3.8), justify="left",
    )
    b.wire(322.58, rf_y, h1["1"][0], h1["1"][1])
    b.wire(h1["2"][0], h1["2"][1], h1["2"][0], h1["2"][1] + 5.08)
    b.add_pwr("GND", h1["2"][0], h1["2"][1] + 5.08)

    b.symbol(
        "Mechanical:MountingHole", "MH1", "StrainRelief_2.5mm", 325.12, 43.18, rot=0,
        footprint="MountingHole:MountingHole_2.5mm", mpn="NPTH_2.5MM",
        desc="2.5mm NPTH U.FL Pigtail Cable-Tie Strain Relief", in_bom=False,
        ref_offset=(0, -3.0), val_offset=(0, 3.0), justify="center",
    )

    # VDD_FEM (5V_FEM_RAW -> L2) + PWR_FLAG + RC Snubber + Decoupling
    b.add_series_h(
        "Device:FerriteBead", "L2", "120R@100MHz", "Inductor_SMD:L_0603_1608Metric",
        "BLM18PG121SN1D", "120 Ohm @ 100MHz 2A 0603 Ferrite Bead", 289.56, 129.54, "5V_FEM_RAW", "VDD_FEM",
        lcsc="C14709",
    )
    b.wire(312.42, 129.54, 317.50, 129.54)
    b.label("VDD_FEM", 312.42, 129.54)
    b.add_pwr("PWR_FLAG", 317.50, 129.54, rot=270)

    b.add_passive_v("Device:R", "R68", "1R", "Resistor_SMD:R_0603_1608Metric", "0603WAF100KT5E", "1R 1% 0603 (RC Snubber)", 279.40, 147.32, "VDD_FEM", "SNUB_FEM", lcsc="C22936")
    b.add_passive_v("Device:C", "C11", "10uF", "Capacitor_SMD:C_0805_2012Metric", "CL21A106KAYNNNE", "10uF 25V X5R 0805", 279.40, 165.10, "SNUB_FEM", "GND", lcsc="C15850")

    for cref, cval, cfp, cmpn, clcsc, cdesc, net, cx in [
        ("C12", "10uF",  "Capacitor_SMD:C_0805_2012Metric", "CL21A106KAYNNNE", "C15850", "10uF 25V X5R 0805",   "VDD_FEM", 289.56),
        ("C13", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "C1525",  "100nF 16V X7R 0402", "VDD_FEM", 299.72),
        ("C10", "33pF",  "Capacitor_SMD:C_0402_1005Metric", "0402CG330J500NT", "C1562",  "33pF 50V C0G 0402",  "VDD_FEM", 309.88),
        ("C14", "10uF",  "Capacitor_SMD:C_0603_1608Metric", "CL10A106KP8NNNC", "C19702", "10uF 10V X5R 0603",  "+3V3",    320.04),
        ("C15", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "C1525",  "100nF 16V X7R 0402", "+3V3",    330.20),
        ("C16", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "C1525",  "100nF 16V X7R 0402", "+3V3",    340.36),
    ]:
        b.add_passive_v("Device:C", cref, cval, cfp, cmpn, cdesc, cx, 154.94, net, "GND", lcsc=clcsc)

    # Left & Right signal labels on U1
    u1_left = {
        "8": "MM_RESET_N",
        "6": "MM_WAKE",
        "10": "MM_BUSY",
        "24": "MM_SD_CLK",
        "23": "MM_SD_CMD",
        "25": "MM_SD_D0",
        "26": "MM_SD_D1",
        "19": "MM_SD_D2",
        "20": "MM_SD_D3",
        "36": "MM_JTAG_TCK",
        "35": "MM_JTAG_TRST",
        "34": "MM_JTAG_TDI",
        "33": "MM_JTAG_TMS",
        "32": "MM_JTAG_TDO",
    }
    for pnum, net in u1_left.items():
        px, py = u1[pnum]
        b.wire(px, py, px - 5.08, py)
        b.label(net, px - 5.08, py, rot=180)

    u1_right = {
        "11": "MM_GPIO1",
        "12": "MM_GPIO2",
        "13": "MM_GPIO3",
        "14": "MM_GPIO4",
        "15": "MM_GPIO5",
        "16": "MM_GPIO6",
        "30": "MM_GPIO7",
        "29": "MM_GPIO8",
        "28": "MM_GPIO9",
    }
    for pnum, net in u1_right.items():
        px, py = u1[pnum]
        b.wire(px, py, px + 5.08, py)
        b.label(net, px + 5.08, py, rot=0)

    # SDIO 33R Series Resistors
    for rref, mnet, wnet, sy in [
        ("R33", "MCU_SD_CLK", "MM_SD_CLK", 68.58),
        ("R35", "MCU_SD_CMD", "MM_SD_CMD", 78.74),
        ("R36", "MCU_SD_D0",  "MM_SD_D0",  88.90),
        ("R38", "MCU_SD_D1",  "MM_SD_D1",  99.06),
        ("R39", "MCU_SD_D2",  "MM_SD_D2",  109.22),
        ("R41", "MCU_SD_D3",  "MM_SD_D3",  119.38),
    ]:
        b.add_series_h(
            "Device:R", rref, "33R", "Resistor_SMD:R_0402_1005Metric",
            "0402WGF330JTCE", "33R 5% 0402", 292.10, sy, mnet, wnet, lcsc="C25105",
        )

    # SDIO 47k Pull-ups (NO pull-up on CLK)
    for rref, net, px in [
        ("R19", "MM_SD_CMD", 355.60),
        ("R21", "MM_SD_D0",  365.76),
        ("R22", "MM_SD_D1",  375.92),
        ("R23", "MM_SD_D2",  386.08),
        ("R25", "MM_SD_D3",  396.24),
    ]:
        b.add_passive_v(
            "Device:R", rref, "47k", "Resistor_SMD:R_0402_1005Metric",
            "0402WGF4702TCE", "47k 1% 0402", px, 160.02, "+3V3", net, lcsc="C25792",
        )

    # ------------------------------------------------------------------
    # Section 5: Control RC/Pulls, Pull-Downs & Debug Pads
    # ------------------------------------------------------------------
    b.add_passive_v("Device:R", "R49", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 281.94, 193.04, "+3V3", "MM_RESET_N", lcsc="C25744")
    b.add_passive_v("Device:C", "C1", "100nF", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "100nF 16V X7R 0402", 294.64, 193.04, "MM_RESET_N", "GND", lcsc="C1525")
    b.add_passive_v("Device:R", "R48", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 307.34, 193.04, "+3V3", "MM_WAKE", lcsc="C25744")
    b.add_passive_v("Device:R", "R47", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 320.04, 193.04, "MM_BUSY", "GND", lcsc="C25744")
    b.add_passive_v("Device:R", "R24", "10k", "Resistor_SMD:R_0402_1005Metric", "0402WGF1002TCE", "10k 1% 0402", 332.74, 193.04, "MM_GPIO1", "GND", lcsc="C25744")

    # 12x discrete Basic 10k 0402 pull-downs for JTAG TCK/TDI/TMS/TDO + GPIO2..9
    pulldowns = [
        ("R10", "MM_JTAG_TCK"), ("R11", "MM_JTAG_TDI"), ("R12", "MM_JTAG_TMS"),
        ("R14", "MM_JTAG_TDO"), ("R15", "MM_GPIO2"),    ("R16", "MM_GPIO3"),
        ("R17", "MM_GPIO4"),    ("R18", "MM_GPIO5"),    ("R26", "MM_GPIO6"),
        ("R27", "MM_GPIO7"),    ("R28", "MM_GPIO8"),    ("R29", "MM_GPIO9"),
    ]
    for idx, (rref, net) in enumerate(pulldowns):
        rx = 281.94 + (idx % 6) * 12.70
        ry = 213.36 if idx < 6 else 233.68
        b.add_passive_v(
            "Device:R", rref, "10k", "Resistor_SMD:R_0402_1005Metric",
            "0402WGF1002TCE", "10k 1% 0402", rx, ry, net, "GND", lcsc="C25744",
        )

    # FGH100M-H MMECH06-compatible MMDEBUG 2x8 1.27mm JTAG/SDIO Header J1 (DNP)
    j1 = b.symbol(
        "Connector_Generic:Conn_02x08_Odd_Even", "J1", "MMDEBUG_2x8_DNP", 375.92, 218.44, rot=0,
        footprint="Connector_PinHeader_1.27mm:PinHeader_2x08_P1.27mm_Vertical",
        mpn="Header_2x08_1.27mm", desc="DNP 2x8 1.27mm MMECH06-compatible MMDEBUG Header",
        dnp=True, in_bom=False, ref_offset=(1.27, -11.5), val_offset=(1.27, 13.5), justify="center",
    )
    j1_nets = {
        "1": "+3V3",        "2": "GND",
        "3": "MM_JTAG_TDI", "4": "MM_JTAG_TDO",
        "5": "MM_JTAG_TCK", "6": "MM_JTAG_TMS",
        "7": "MM_JTAG_TRST","8": "MM_RESET_N",
        "9": "MM_GPIO2",    "10": "MM_GPIO3",
        "11": None,         "12": None,
        "13": None,         "14": None,
        "15": None,         "16": "MM_WAKE",
    }
    for pin_num, net in j1_nets.items():
        px, py = j1[pin_num]
        if net is None:
            b.no_connect(px, py)
            continue
        is_odd = (int(pin_num) % 2) == 1
        wx = px - 5.08 if is_odd else px + 5.08
        b.wire(px, py, wx, py)
        if net == "+3V3":
            b.add_pwr("+3V3", wx, py, rot=90 if is_odd else 270)
        elif net == "GND":
            b.add_pwr("GND", wx, py, rot=270 if is_odd else 90)
        else:
            b.label(net, wx, py, rot=180 if is_odd else 0)

    # Global Optical Fiducials (not in BOM, on PCB F.Cu)
    for idx, fx in enumerate((279.40, 294.64, 309.88), start=1):
        b.symbol(
            "Mechanical:Fiducial", f"FID{idx}", "Fiducial_1mm", fx, 254.00, rot=0,
            footprint="Fiducial:Fiducial_1mm_Mask2mm", mpn="FIDUCIAL_1MM",
            desc="1mm Global Optical Fiducial (2mm Solder Mask Opening)", in_bom=False,
            ref_offset=(0, -3.0), val_offset=(0, 3.0), justify="center",
        )

    # ------------------------------------------------------------------
    # Assemble .kicad_sch
    # ------------------------------------------------------------------
    header = (
        f'(kicad_sch\n'
        f'\t(version 20250114)\n'
        f'\t(generator "ch32_gen_schematic")\n'
        f'\t(generator_version "9.0")\n'
        f'\t(uuid "{ROOT_UUID}")\n'
        f'\t(paper "A3")\n'
        f'\t(title_block\n'
        f'\t\t(title "puck-fgh100mhaamd Single USB-C to FGH100M-H SDIO Bridge Puck")\n'
        f'\t\t(date "2026-12-01")\n'
        f'\t\t(rev "1.1")\n'
        f'\t\t(comment 1 "MCU: CH32V305RBT6 | RF Module: Quectel FGH100M-H (FGH100MHAAMD)")\n'
        f'\t\t(comment 2 "H2=USB-HS, SW1=BOOT0, D5=USB(PA3), D4=SDIO(PA4), D1=ACT(PA5)")\n'
        f'\t)\n'
        f'\t(lib_symbols\n'
        + "\n".join(blocks) + "\n"
        f'\t)\n'
    )
    footer = (
        f'\t(sheet_instances\n'
        f'\t\t(path "/"\n'
        f'\t\t\t(page "1")\n'
        f'\t\t)\n'
        f'\t)\n'
        f'\t(embedded_fonts no)\n'
        f')\n'
    )
    SCH_PATH.write_text(header + "\n".join(b.items) + "\n" + footer)
    print(f"Generated schematic: {SCH_PATH}")


if __name__ == "__main__":
    main()
