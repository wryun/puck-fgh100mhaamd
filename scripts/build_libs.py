#!/usr/bin/env python3
"""Generate project-local KiCad 9 symbols and footprints for puck-fgh100mhaamd."""

from pathlib import Path

HW_DIR = Path(__file__).resolve().parent.parent
LIBS_DIR = HW_DIR / "libs"
PRETTY_DIR = LIBS_DIR / "puck_fgh100mhaamd.pretty"
SYM_PATH = LIBS_DIR / "puck_fgh100mhaamd.kicad_sym"


def write_fgh100m_footprint() -> None:
    """
    Quectel FGH100M-H (13.0 x 13.0 mm 65-pin LGA module).
    Exact pad geometry from Quectel_FGH100M-H_PCB_Footprint_AD_V1.0.PcbDoc
    and Hardware Design v1.0 Fig. 23.
    """
    pads: list[tuple[int, float, float, float, float]] = []

    # Left column 1..11 (top to bottom at X = -5.500)
    for i, num in enumerate(range(1, 12)):
        pads.append((num, -5.500, -5.500 + i * 1.100, 0.700, 0.700))

    # Bottom row 12..21 (left to right at Y = +5.500)
    for i, num in enumerate(range(12, 22)):
        pads.append((num, -4.400 + i * 1.100, 5.500, 0.700, 0.700))

    # Right column 22..31 (bottom to top at X = +5.500)
    for i, num in enumerate(range(22, 32)):
        pads.append((num, 5.500, 4.400 - i * 1.100, 0.700, 0.700))

    # Top row 32..40 (right to left at Y = -5.500)
    for i, num in enumerate(range(32, 41)):
        pads.append((num, 4.400 - i * 1.100, -5.500, 0.700, 0.700))

    # Center 5x5 GND thermal array 41..65 (1.620 x 1.620 mm on 1.820 mm pitch)
    for r in range(5):
        for c in range(5):
            num = 41 + r * 5 + c
            x = -3.640 + c * 1.820
            y = -3.640 + r * 1.820
            pads.append((num, x, y, 1.620, 1.620))

    rf_gnd_pads = {1, 2, 38, 39}

    lines = [
        '(footprint "FGH100M-H"',
        '\t(version 20241229)',
        '\t(generator "ch32_build_libs")',
        '\t(generator_version "9.0")',
        '\t(layer "F.Cu")',
        '\t(descr "Quectel FGH100M-H 802.11ah Wi-Fi HaLow LGA-65 module, 13.0x13.0mm")',
        '\t(tags "FGH100M-H FGH100MHAAMD Quectel HaLow 802.11ah")',
        '\t(property "Reference" "REF**"\n\t\t(at 0 -7.5 0)\n\t\t(layer "F.SilkS")\n\t\t(effects (font (size 0.9 0.9) (thickness 0.14)))\n\t)',
        '\t(property "Value" "FGH100M-H"\n\t\t(at 0 7.5 0)\n\t\t(layer "F.Fab")\n\t\t(effects (font (size 0.9 0.9) (thickness 0.14)))\n\t)',
        '\t(attr smd)',
        # F.Fab 13.0 x 13.0 mm body with C1.0 Pin-1 chamfer
        '\t(fp_line (start -5.50 -6.50) (end 6.50 -6.50) (stroke (width 0.12) (type solid)) (layer "F.Fab"))',
        '\t(fp_line (start 6.50 -6.50) (end 6.50 6.50) (stroke (width 0.12) (type solid)) (layer "F.Fab"))',
        '\t(fp_line (start 6.50 6.50) (end -6.50 6.50) (stroke (width 0.12) (type solid)) (layer "F.Fab"))',
        '\t(fp_line (start -6.50 6.50) (end -6.50 -5.50) (stroke (width 0.12) (type solid)) (layer "F.Fab"))',
        '\t(fp_line (start -6.50 -5.50) (end -5.50 -6.50) (stroke (width 0.12) (type solid)) (layer "F.Fab"))',
        '\t(fp_circle (center -4.7 -4.7) (end -4.4 -4.7) (stroke (width 0.20) (type solid)) (fill yes) (layer "F.Fab"))',
        # F.SilkS corner brackets and Pin-1 triangle clear of all copper
        '\t(fp_poly (pts (xy -6.25 -6.25) (xy -6.85 -6.25) (xy -6.25 -6.85)) (stroke (width 0.12) (type solid)) (fill yes) (layer "F.SilkS"))',
        '\t(fp_line (start 5.65 -6.65) (end 6.65 -6.65) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
        '\t(fp_line (start 6.65 -6.65) (end 6.65 -5.65) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
        '\t(fp_line (start 5.65 6.65) (end 6.65 6.65) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
        '\t(fp_line (start 6.65 6.65) (end 6.65 5.65) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
        '\t(fp_line (start -5.65 6.65) (end -6.65 6.65) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
        '\t(fp_line (start -6.65 6.65) (end -6.65 5.65) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))',
        # Courtyard (0.5 mm margin around 13.0 x 13.0 mm body)
        '\t(fp_rect (start -7.00 -7.00) (end 7.00 7.00) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
    ]

    for num, x, y, w, h in sorted(pads, key=lambda p: p[0]):
        extras = []
        if num >= 41:
            # ~66% paste coverage on 1.62 mm thermal pads + direct zone connect
            extras.append('(solder_paste_margin -0.15)')
            extras.append('(zone_connect 2)')
        elif num in rf_gnd_pads:
            # Solid GND connection for RF-flanking GND pins per Quectel HW Design 4.6.3
            extras.append('(zone_connect 2)')
        extra_str = (" " + " ".join(extras)) if extras else ""
        lines.append(
            f'\t(pad "{num}" smd rect (at {x:.3f} {y:.3f}) (size {w:.3f} {h:.3f}) '
            f'(layers "F.Cu" "F.Mask" "F.Paste"){extra_str})'
        )

    lines.append(
        '\t(model "${KIPRJMOD}/libs/models/Quectel_FGH100M-H.stp"\n'
        '\t\t(offset (xyz 0 0 0))\n'
        '\t\t(scale (xyz 1 1 1))\n'
        '\t\t(rotate (xyz -90 0 0))\n'
        '\t)'
    )
    lines.append(')')
    (PRETTY_DIR / "FGH100M-H.kicad_mod").write_text("\n".join(lines) + "\n")


def _pin_sexp(name: str, number: str, etype: str, x: float, y: float, rot: int,
              length: float = 5.08, hide: bool = False) -> str:
    hide_str = "\n\t\t\t\t(hide yes)" if hide else ""
    return (
        f'\t\t\t(pin {etype} line (at {x:.2f} {y:.2f} {rot}) (length {length:.2f}){hide_str}\n'
        f'\t\t\t\t(name "{name}" (effects (font (size 1.27 1.27))))\n'
        f'\t\t\t\t(number "{number}" (effects (font (size 1.27 1.27))))\n'
        f'\t\t\t)'
    )


def write_symbol_lib() -> None:
    fgh_pins: list[str] = []
    # Top power pins
    fgh_pins.append(_pin_sexp("VDD_FEM", "4", "power_in", -7.62, 35.56, 270))
    fgh_pins.append(_pin_sexp("VBAT", "17", "power_in", 0.0, 35.56, 270))
    fgh_pins.append(_pin_sexp("VDD_IO", "22", "power_in", 7.62, 35.56, 270))
    # Bottom GND (pin 1 visible, remaining 34 GND pins stacked hidden)
    fgh_pins.append(_pin_sexp("GND", "1", "power_in", 0.0, -35.56, 90))
    gnd_rest = [2, 3, 5, 7, 18, 21, 31, 38, 39] + list(range(41, 66))
    for gp in gnd_rest:
        fgh_pins.append(_pin_sexp("GND", str(gp), "passive", 0.0, -35.56, 90, hide=True))

    # Left side: RF, Control, SDIO, JTAG
    left_pins = [
        ("ANT_WIFI", "40", "passive"),
        ("RESET_N", "8", "input"),
        ("WAKEUP_IN", "6", "input"),
        ("BUSY", "10", "output"),
        ("SDIO_CLK", "24", "input"),
        ("SDIO_CMD", "23", "bidirectional"),
        ("SDIO_DATA0", "25", "bidirectional"),
        ("SDIO_DATA1", "26", "bidirectional"),
        ("SDIO_DATA2", "19", "bidirectional"),
        ("SDIO_DATA3", "20", "bidirectional"),
    ]
    for idx, (nm, num, et) in enumerate(left_pins):
        y = 22.86 - idx * 2.54
        fgh_pins.append(_pin_sexp(nm, num, et, -20.32, y, 0))

    jtag_pins = [
        ("JTAG_TCK", "36", "input"),
        ("JTAG_TDI", "34", "input"),
        ("JTAG_TMS", "33", "input"),
        ("JTAG_TRST", "35", "input"),
        ("JTAG_TDO", "32", "output"),
    ]
    for idx, (nm, num, et) in enumerate(jtag_pins):
        y = -7.62 - idx * 2.54
        fgh_pins.append(_pin_sexp(nm, num, et, -20.32, y, 0))

    # Right side: GPIO1..GPIO9 + RESERVED (9, 27, 37)
    right_pins = [
        ("GPIO1", "11", "bidirectional"),
        ("GPIO2", "12", "bidirectional"),
        ("GPIO3", "13", "bidirectional"),
        ("GPIO4", "14", "bidirectional"),
        ("GPIO5", "15", "bidirectional"),
        ("GPIO6", "16", "bidirectional"),
        ("GPIO7", "30", "bidirectional"),
        ("GPIO8", "29", "bidirectional"),
        ("GPIO9", "28", "bidirectional"),
        ("RESERVED", "9", "no_connect"),
        ("RESERVED", "27", "no_connect"),
        ("RESERVED", "37", "no_connect"),
    ]
    for idx, (nm, num, et) in enumerate(right_pins):
        y = 22.86 - idx * 2.54
        fgh_pins.append(_pin_sexp(nm, num, et, 20.32, y, 180))

    fgh_sym = (
        '\t(symbol "FGH100M-H"\n'
        '\t\t(pin_names (offset 1.016))\n'
        '\t\t(exclude_from_sim no)\n'
        '\t\t(in_bom yes)\n'
        '\t\t(on_board yes)\n'
        '\t\t(property "Reference" "U" (at -15.24 31.75 0) (effects (font (size 1.27 1.27)) (justify left)))\n'
        '\t\t(property "Value" "FGH100M-H" (at 15.24 31.75 0) (effects (font (size 1.27 1.27)) (justify right)))\n'
        '\t\t(property "Footprint" "puck_fgh100mhaamd:FGH100M-H" (at 0 -33.02 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(property "Datasheet" "https://www.quectel.com/" (at 0 -35.56 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(property "Description" "Quectel FGH100M-H (FGH100MHAAMD) 802.11ah Wi-Fi HaLow Module" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(symbol "FGH100M-H_0_1"\n'
        '\t\t\t(rectangle (start -15.24 30.48) (end 15.24 -30.48) (stroke (width 0.254) (type default)) (fill (type background)))\n'
        '\t\t)\n'
        '\t\t(symbol "FGH100M-H_1_1"\n'
        + "\n".join(fgh_pins) + "\n"
        '\t\t)\n'
        '\t\t(embedded_fonts no)\n'
        '\t)'
    )

    sy8089_sym = (
        '\t(symbol "SY8089AAAC"\n'
        '\t\t(pin_names (offset 1.016))\n'
        '\t\t(exclude_from_sim no)\n'
        '\t\t(in_bom yes)\n'
        '\t\t(on_board yes)\n'
        '\t\t(property "Reference" "U" (at -7.62 8.89 0) (effects (font (size 1.27 1.27)) (justify left)))\n'
        '\t\t(property "Value" "SY8089AAAC" (at 7.62 8.89 0) (effects (font (size 1.27 1.27)) (justify right)))\n'
        '\t\t(property "Footprint" "Package_TO_SOT_SMD:SOT-23-5" (at 0 -8.89 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(property "Datasheet" "https://www.silergy.com/" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(property "Description" "2A 1.5MHz Synchronous Buck Regulator 5V->3.3V, SOT-23-5" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(symbol "SY8089AAAC_0_1"\n'
        '\t\t\t(rectangle (start -7.62 7.62) (end 7.62 -7.62) (stroke (width 0.254) (type default)) (fill (type background)))\n'
        '\t\t)\n'
        '\t\t(symbol "SY8089AAAC_1_1"\n'
        + "\n".join([
            _pin_sexp("IN", "4", "power_in", -12.70, 5.08, 0),
            _pin_sexp("EN", "1", "input", -12.70, 0.00, 0),
            _pin_sexp("LX", "3", "output", 12.70, 2.54, 180),
            _pin_sexp("FB", "5", "input", 12.70, -2.54, 180),
            _pin_sexp("GND", "2", "power_in", 0.00, -12.70, 90),
        ]) + "\n"
        '\t\t)\n'
        '\t\t(embedded_fonts no)\n'
        '\t)'
    )

    tps61023_sym = (
        '\t(symbol "TPS61023DRLR"\n'
        '\t\t(pin_names (offset 1.016))\n'
        '\t\t(exclude_from_sim no)\n'
        '\t\t(in_bom yes)\n'
        '\t\t(on_board yes)\n'
        '\t\t(property "Reference" "U" (at -7.62 8.89 0) (effects (font (size 1.27 1.27)) (justify left)))\n'
        '\t\t(property "Value" "TPS61023DRLR" (at 7.62 8.89 0) (effects (font (size 1.27 1.27)) (justify right)))\n'
        '\t\t(property "Footprint" "Package_TO_SOT_SMD:SOT-563" (at 0 -8.89 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(property "Datasheet" "https://www.ti.com/lit/ds/symlink/tps61023.pdf" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(property "Description" "3.7A Synchronous Boost Converter 3.3V->5.05V, SOT-563" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
        '\t\t(symbol "TPS61023DRLR_0_1"\n'
        '\t\t\t(rectangle (start -7.62 7.62) (end 7.62 -7.62) (stroke (width 0.254) (type default)) (fill (type background)))\n'
        '\t\t)\n'
        '\t\t(symbol "TPS61023DRLR_1_1"\n'
        + "\n".join([
            _pin_sexp("VIN",  "3", "power_in",  -12.70,  5.08,   0),
            _pin_sexp("EN",   "2", "input",     -12.70,  0.00,   0),
            _pin_sexp("FB",   "1", "input",     -12.70, -5.08,   0),
            _pin_sexp("VOUT", "6", "power_out",  12.70,  5.08, 180),
            _pin_sexp("SW",   "5", "passive",    12.70, -2.54, 180),
            _pin_sexp("GND",  "4", "power_in",    0.00,-12.70,  90),
        ]) + "\n"
        '\t\t)\n'
        '\t\t(embedded_fonts no)\n'
        '\t)'
    )

    content = (
        '(kicad_symbol_lib\n'
        '\t(version 20241209)\n'
        '\t(generator "ch32_build_libs")\n'
        '\t(generator_version "9.0")\n'
        + fgh_sym + "\n"
        + sy8089_sym + "\n"
        + tps61023_sym + "\n"
        ')\n'
    )
    SYM_PATH.write_text(content)


def main() -> None:
    LIBS_DIR.mkdir(parents=True, exist_ok=True)
    PRETTY_DIR.mkdir(parents=True, exist_ok=True)
    write_fgh100m_footprint()
    write_symbol_lib()
    print(f"Generated symbols in {SYM_PATH} and 1 footprint in {PRETTY_DIR}")


if __name__ == "__main__":
    main()
