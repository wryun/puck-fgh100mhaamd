# puck-fgh100mhaamd

Standalone 4-layer KiCad 9 hardware design (`62.0 × 37.0 mm`, JLCPCB `JLC04161H-7628` stackup) integrating a **WCH CH32V305RBT6** USB 2.0 High-Speed to SDIO bridge MCU (`LQFP-64`) with a **Quectel FGH100MHAAMD** (`FGH100M-H`) Wi-Fi HaLow 802.11ah SDIO module.

Designed to be used with [mm61x-usb-ch32 firmware](https://github.com/wryun/mm61x-usb-ch32).

**WARNING: AI did this, and I haven't yet got this board built. Use at your own risk.**

## Key Hardware Features

- **Board & Assembly:** `62.0 × 37.0 mm` 4-layer PCB (`1.6 mm` FR4, `2.0 mm` rounded corners) with `3` global optical fiducials (`FID1..FID3`). All `88` populated BOM components (`31` unique line items) are mounted single-sided on `F.Cu` (`Top`), keeping `B.Cu` free of assembled parts.
- **Layer Stackup:**
  - `F.Cu`: Signal + `GND` copper pour (with all populated SMT components)
  - `In1.Cu`: Solid unbroken `GND` reference plane (`0` signal tracks, `1` island)
  - `In2.Cu`: Solid `+3V3` power plane (`0` tracks, `1` island; keepout under RF front-end)
  - `B.Cu`: Signal + `5V_USB` / `5V_FEM_RAW` trunks + `GND` pour
- **Single USB-C Port & `BOOT` Button:**
  - **`H2` (`HOST`, Flush Bottom Edge):** Single USB 2.0 High-Speed port (`TYPE-C-31-M-12`, `C165948`) with `USBLC6-2SC6` (`U4`, `C7519`) ESD protection, `SMAJ5.0A` (`D6`, `C140902`) 5 V 400 W unidirectional surge TVS diode, `5.1k` CC pull-downs (`R60`, `R61`), `100 nF` VBUS decoupling (`C4`), direct VBUS feed to `5V_USB`, and 90 Ω differential routing on `F.Cu` to `U2` (`PB6`/`PB7`). Used for both normal USB 2.0 HS operation and WCH USB ISP flashing.
  - **`SW1` (`BOOT`, Right Edge):** Momentary SMD tactile switch (`TS-1187A-B-A-B`, `C318884`, JLCPCB Basic part, `5.1 × 5.1 mm`, `1.5 mm` height) wired between `+3V3` and `MCU_BOOT0` (`R8 = 10k` pull-down to `GND`; `MCU_BOOT1` pulled LOW via `R9 = 10k`). Hold `BOOT` while plugging in `H2` to enter the WCH USB ISP bootloader.
- **Power Supply (`5V -> +3V3 -> 5.05V VDD_FEM`):**
  - `U3` (`SY8089AAAC`, `C78988`) 2 A synchronous buck regulator with `2.2 uH` shielded inductor `L1` (`CMLO0420H2R2MTT`, `C438930`), `1R` (`R67`, `C22936`) + `10 uF 25 V 0805` (`C29`, `C15850`) hot-plug RC snubber on `5V_USB`, `10 uF 25 V 0805` (`C3`, `C15850`) + `100 nF` (`C19`) input decoupling, and `2 × 10 uF` (`C8`, `C28`) + `100 nF` (`C20`) output capacitance generating `+3V3`.
  - `U5` (`TPS61023DRLR`, `C919459`) 3.7 A synchronous boost converter (`+3V3 -> 5.05 V` `5V_FEM_RAW` via `75k` `R69` / `10k` `R70`) sharing the same `2.2 uH` 3 A / 5 A Isat shielded inductor `L3` (`CMLO0420H2R2MTT`, `C438930`), `10 uF` (`C30`) + `100 nF` (`C31`) input caps, and `2 × 10 uF 25 V 0805` (`C32`, `C33`) + `100 nF` (`C34`) output capacitance, keeping `VDD_FEM` above Quectel's `4.85 V` minimum even under USB cable droop.
  - `L2` (`BLM18PG121SN1D`, `120 Ω @ 100 MHz`, `C14709`) + `1R` (`R68`) / `10 uF 25 V 0805` (`C11`) RC snubber + `10 uF 25 V 0805` (`C12`) + `100 nF` (`C13`) + `33 pF` (`C10`) filtering `5V_FEM_RAW` to `VDD_FEM` for `U1`.
- **Module Debug UART Capture:** `MM_GPIO3` (`FGH100M-H` `DBG_TX`, pin `13`) also connects to `U2` pin `30` (`PB11` / `USART3_RX`) in addition to `J1` pin `10` (`MMDEBUG`).
- **RF Front-End & Strain Relief:**
  - `H1` vertical `U.FL-R-SMT-1(10)` (`C88373`) coaxial jack fed by a 50 Ω CPWG line (`MM_ANT` / `RF_ANT`) with a `0402` pi-matching network (`R57 = 0R`, `R58`/`R63` DNP).
  - Single `2.5 mm` non-plated hole (`MH1`, labeled `TIE`) beside `H1` for coax cable-tie strain relief around the top-left board edge.
- **Status LEDs (`PA3` / `PA4` / `PA5` active-HIGH, `0805` JLCPCB Basic parts; each LED retains its own separate `0402` resistor for independent BOM tuning):**

| Designator | Label | Net (MCU Pin) | Color | LCSC / MPN | Series Resistor | LCSC / Value |
|---|---|---|---|---|---|---|
| `D5` | `USB` | `LED_USB` (`PA3`) | Green | `C2297` / `KT-0805G` | `R5` | `C25104` / `330R` |
| `D4` | `SDIO` | `LED_SDIO` (`PA4`) | White | `C34499` / `KT-0805W` | `R4` | `C25091` / `220R` |
| `D1` | `ACT` | `LED_ACT` (`PA5`) | Yellow | `C2296` / `KT-0805Y` | `R13` | `C25104` / `330R` |

## Unpopulated Debug Headers (DNP)

Two through-hole debug headers are placed on `F.Cu` (`in_bom=False`, DNP):

### `J1` (`MMDEBUG`) — `2×8` `1.27 mm` Vertical Header (MMECH06 `H3`-Compatible)

| Odd Pin | Net | Even Pin | Net |
|---|---|---|---|
| `1` | `+3V3` | `2` | `GND` |
| `3` | `MM_JTAG_TDI` | `4` | `MM_JTAG_TDO` |
| `5` | `MM_JTAG_TCK` | `6` | `MM_JTAG_TMS` |
| `7` | `MM_JTAG_TRST` | `8` | `MM_RESET_N` |
| `9` | `MM_GPIO2` | `10` | `MM_GPIO3` (`DBG_TX` + `U2.PB11`) |
| `11` | `NC` (SDIO stub removed) | `12` | `NC` (SDIO stub removed) |
| `13` | `NC` (SDIO stub removed) | `14` | `NC` (SDIO stub removed) |
| `15` | `NC` (no connect) | `16` | `MM_WAKE` |

### `J2` (`WCHLINK`) — `1×6` `2.54 mm` Vertical Header

| Pin | Net | Function |
|---|---|---|
| `1` | `+3V3` | Target 3.3 V reference |
| `2` | `GND` | Ground |
| `3` | `SWDIO` | `CH32V305` `PA13` |
| `4` | `SWCLK` | `CH32V305` `PA14` |
| `5` | `MCU_NRST` | Active-LOW MCU reset |
| `6` | `UART1_TX` | `CH32V305` `PA9` debug UART (`115200 8N1`) |

## Build, Routing & Fabrication Workflow

All design generators live under `scripts/` and output generated fabrication files into `out/` (final Gerbers, BOM/CPL, schematic PDF, and PNG renders are tracked; intermediate routing, reports, and render PDFs are gitignored):

```sh
make pre-route    # Build local libs/footprints, schematic, placement + locked routes, Specctra DSN
make freerouting  # Run FreeRouting autorouter (DSN -> SES)
make post-route   # Import routed SES, stitch F.Cu/In1.Cu/B.Cu GND planes, add silkscreen
make check        # Run KiCad 9 ERC & DRC (--exit-code-violations --severity-all)
make fab          # Export Gerbers/Excellon zip, JLCPCB BOM/CPL CSVs, PDFs & 7 PNG renders
```

Generated fabrication & inspection artifacts under `out/`:
- `out/puck-fgh100mhaamd-gerbers.zip` (Gerbers + Excellon drill + drill map + `.gbrjob`)
- `out/bom/puck-fgh100mhaamd-bom.csv` (`31` BOM line items, `88` populated parts)
- `out/bom/puck-fgh100mhaamd-cpl.csv` (all `88` populated SMT parts on `Top`)
- `out/puck-fgh100mhaamd-schematic.pdf`
- `out/renders/{schematic,layer-top,layer-in1,layer-in2,layer-bottom,3d-top,3d-bottom}.png`

### JLCPCB Fabrication & Assembly Notes

- **Stackup & Finish:** Order as 4-layer `1.6 mm` FR4 with JLCPCB `JLC04161H-7628` impedance stackup, **Green** soldermask, and **lead-free HASL** (matches the `0.34 mm` 50 Ω RF CPWG and `0.24 mm` / `0.15 mm` 90 Ω USB differential geometry).
- **Via-in-Pad (`U1` Thermal Pads):** Select **Epoxy Filled & Capped vias (POFV)** when ordering at JLCPCB because the `5×5` center thermal ground pads of `U1` (`41..65`) contain `0.30 mm` ground vias. All other SMD pads on the board have zero via-in-pad.
- **CPL Rotations:** `gen_fab_tables.py` exports raw KiCad component orientations. Always inspect and verify SMT rotations (especially `SOT-23-5/6`, `LQFP-64`, USB-C receptacle, `SW1`, and LEDs) in JLCPCB's 3D placement preview before submitting the assembly order.

See [AGENTS.md](AGENTS.md) for generator invariants, KiCad 9 / FreeRouting v2.5.0 caveats, and headless build notes.
