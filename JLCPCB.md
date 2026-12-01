# JLCPCB Fabrication & Assembly Checklist (`puck-fgh100mhaamd`)

Pre-order validation checklist for ordering 4-layer PCBs + Top-side SMT assembly (`PCBA`) at **JLCPCB**.

---

## 1. Pre-Upload Build & Cleanliness Gate

Before uploading files, confirm the generated outputs are fresh and pass all checks from the repository root:

```sh
make check && make fab
```

Expected result:
- **ERC:** `0` violations (`out/reports/erc.json`)
- **DRC:** `0` violations, `0` unconnected items (`out/reports/drc.json`)

Upload these three files from `out/`:
1. **Gerbers + Drill:** `out/puck-fgh100mhaamd-gerbers.zip`
2. **BOM:** `out/bom/puck-fgh100mhaamd-bom.csv` (`31` unique line items, `88` populated SMT parts)
3. **Pick & Place (CPL):** `out/bom/puck-fgh100mhaamd-cpl.csv` (`88` Top-side SMT placements)

---

## 2. PCB Fabrication Settings

Verify every option in JLCPCB's PCB order form matches the designed stackup and clearances:

| Parameter | Required Value | Why It Matters |
|---|---|---|
| **Layers** | `4` | `F.Cu` / `In1.Cu` (GND) / `In2.Cu` (+3V3) / `B.Cu` |
| **Dimensions** | `62.0 × 37.0 mm` | Auto-detected from `Edge_Cuts` (`2.0 mm` rounded corners) |
| **PCB Thickness** | `1.6 mm` | Matches `JLC04161H-7628` impedance geometry |
| **Impedance / Stackup** | `JLC04161H-7628` (4-layer `0.2104 mm` 7628 prepreg) | Required for 50 Ω RF CPWG (`0.34 mm` / `0.25 mm`) & 90 Ω USB diff pairs (`0.24 mm` / `0.15 mm` gap) |
| **Outer / Inner Copper** | `1 oz` outer / `0.5 oz` inner | Matches stackup (`0.035 mm` / `0.0175 mm`) |
| **Surface Finish** | **Lead-Free HASL** | Retains JLCPCB Standard/Economic pricing; quote **ENIG** before any volume build for flatter LGA pads under `U1` |
| **Solder Mask Color** | **Green** | Standard/economic stackup (`JLC04161H-7628`) |
| **Silkscreen** | White (Top only; `B.SilkS` is empty) | `F.SilkS` legends & pin-1 markers |
| **Via Covering** | **Epoxy Filled & Capped (`POFV`)** | **Mandatory:** `U1`'s `5×5` center thermal ground pads (`41..65`) contain `0.30 mm` via-in-pad; unfilled vias will wick solder paste away from the thermal pad |
| **Min Trace / Space** | `0.15 mm / 0.127 mm` (`6 / 5 mil`) | Board uses `0.18 mm` default (`0.15 mm` neckdown) and `0.15 mm` min clearance |
| **Min Via / Drill** | `0.55 mm` pad / `0.30 mm` drill | Standard 4-layer capability |
| **Remove Order Number** | Specify / `JLCJLCJLCJLC` or "Specify a location" if desired | Avoid JLCPCB placing a mark over `F.SilkS` artwork or `FID1..3` |

---

## 3. Gerber Viewer Checks

Open JLCPCB's online Gerber viewer immediately after uploading `puck-fgh100mhaamd-gerbers.zip` and verify:

- [ ] **Board outline & holes:** `62.0 × 37.0 mm` rounded rectangle, `MH1` (`2.5 mm` NPTH top-left strain relief), `J1` (`2×8` `1.27 mm` bottom-left) and `J2` (`1×6` `2.54 mm` top-right) THT pads, and `H2` USB-C mounting holes are cleanly rendered.
- [ ] **`H2` edge alignment:** Bottom edge of `H2` (`HOST`) aligns flush with the `Edge_Cuts` bottom board perimeter (`Y = 37.00 mm`).
- [ ] **`In1.Cu` (`GND`) & `In2.Cu` (`+3V3`):** `In1.Cu` is a solid unbroken ground plane; `In2.Cu` has the `+3V3` pour with the RF keepout under the top-left `H1`/`R57` RF trace and under `U1`'s thermal grid.
- [ ] **Global Fiducials (`FID1..3`):** Confirm 3 bare `1.0 mm` copper circles inside `2.0 mm` solder-mask openings at:
  - `FID1`: top-right `(59.6, 4.4)` (in KiCad top-left coords) / `(59.6, 32.6)` Y-up
  - `FID2`: bottom-right `(59.6, 34.8)` / `(59.6, 2.2)` Y-up
  - `FID3`: mid-left `(2.1, 27.0)` / `(2.1, 10.0)` Y-up
  - Verify `F.Cu` ground pour clears well outside each `2.0 mm` solder-mask opening (`0.65 mm` pad clearance).
- [ ] **`U1` Solder Paste (`F.Paste`):** Confirm paste openings exist on the 40 perimeter LGA pads and segmented `5×5` thermal pads without bridging.
- [ ] **Silkscreen:** Confirm `TIE`, `USB`, `SDIO`, `ACT`, `MMDEBUG`, `puck-fgh100mhaamd`, `WCHLINK` (with pin labels `3V G D C R TX`), `BOOT`, `H2` / `HOST`, `v1.2`, and `U1`/`U2` outlines are legible and not clipped by pads or mask openings.

---

## 4. PCBA Settings & BOM Verification

- **Assembly Side:** **Top side only** (`B.Cu` has zero assembled parts).
- **Tooling Holes:** Added by JLCPCB (or panel edges if panelized).
- **Intentionally Unpopulated / Excluded Parts (should NOT appear in BOM or CPL):**
  - `J1` (`MMDEBUG` `2×8` `1.27 mm` THT header — DNP)
  - `J2` (`WCHLINK` `1×6` `2.54 mm` THT header — DNP)
  - `R58`, `R63` (`0402` RF Pi-match shunts — DNP)
  - `MH1` (`2.5 mm` NPTH strain-relief hole)
  - `FID1`, `FID2`, `FID3` (PCB copper fiducials)

### BOM Line-Item & Stock Checks

Verify every LCSC part number matches and is **in stock** (if JLCPCB suggests a substitute, reject substitutes for `U1`, `U2`, `U3`, `U4`, `U5`, `D6`, `L1`, `L2`, `L3`, `X1`, `H1`, `H2`, `SW1`, and LEDs):

- **Key ICs, Surge TVS & Connectors (Extended / Specialty / Promotional):**
  - `U1`: `FGH100MHAAMD` — `C53961956` (Quectel FGH100M-H Wi-Fi HaLow module)
  - `U2`: `CH32V305RBT6` — `C5187529` (WCH LQFP-64 MCU)
  - `U3`: `SY8089AAAC` — `C78988` (2 A buck regulator, SOT-23-5)
  - `U4`: `USBLC6-2SC6` — `C7519` (USB 2.0 ESD, SOT-23-6)
  - `U5`: `TPS61023DRLR` — `C919459` (3.7 A synchronous boost converter, SOT-563)
  - `D6`: `SMAJ5.0A` — `C140902` (5 V 400 W unidirectional surge TVS diode, SMA)
  - `H1`: `U.FL-R-SMT-1(10)` — `C88373` (Hirose U.FL vertical jack)
  - `H2`: `TYPE-C-31-M-12` — `C165948` (HRO 16-pin USB-C receptacle)
  - `L1`, `L3`: `CMLO0420H2R2MTT` — `C438930` (2.2 µH 3 A / 5 A Isat 4020 shielded inductor)
  - `L2`: `BLM18PG121SN1D` — `C14709` (120 Ω @ 100 MHz ferrite bead)
  - `X1`: `X50328MSB2GI` — `C115962` (8 MHz 20 pF SMD5032 crystal)
- **JLCPCB Basic Parts (should show `Basic` with $0 extended-feeder fee):**
  - `SW1`: `TS-1187A-B-A-B` — `C318884` (5.1 × 5.1 mm SMD tactile switch, `BOOT`)
  - `D1` / `D4` / `D5`: `KT-0805Y` (`C2296`) / `KT-0805W` (`C34499`) / `KT-0805G` (`C2297`)
  - `R4`: `220R` 0402 — `C25091` (`SDIO` White LED)
  - `R5`, `R13`: `330R` 0402 — `C25104` (`USB` Green / `ACT` Yellow LEDs)
  - `R67`, `R68`: `1R` 0603 — `C22936` (RC snubbers)
  - `C3`, `C11`, `C12`, `C29`, `C32`, `C33`: `10uF` 25 V X5R 0805 — `C15850`
  - Remaining 0402/0603 passives: `100nF` (`C1525`), `10uF 0603` (`C19702`), `22pF` (`C1555`), `33pF` (`C1562`), `0R` (`C17168`), `22k` (`C25768`), `75k` (`C25798`), `100k` (`C25741`), `10k` (`C25744`), `47k` (`C25792`), `33R` (`C25105`), `5.1k` (`C25905`).

---

## 5. JLCPCB 3D / 2D Placement Preview (Critical Rotation Check)

`gen_fab_tables.py` exports Y-up CPL coordinates and applies the JLCPCB model origin correction for `USB_C_Receptacle_HRO_TYPE-C-31-M-12` (`+1.10 mm` Y). Because vendor model zero-rotations and JLCPCB's auto-orientation pass can differ (`SOT-23-5/6`, `LQFP-64`, `0805` LEDs, `USB-C`), **always inspect every row below in JLCPCB's 3D/2D placement preview** and rotate in the JLCPCB viewer if needed:

| Ref | Part | CPL Rot | Correct Visual Orientation (Looking at Top of Board, `H2` at Bottom) |
|---|---|---:|---|
| **`U1`** | `FGH100MHAAMD` | `0.0°` | Pin 1 dot / `QUECTEL` green dot at **top-left** (`RF` pin 40 near `R57`/`H1` at top-left). |
| **`U2`** | `CH32V305RBT6` | `180.0°` | Pin 1 dot / bevel at **bottom-right** corner of LQFP-64 (matching silkscreen Pin 1 triangle). |
| **`U3`** | `SY8089AAAC` | `180.0°` | `3`-pin side on **right** (`EN, GND, LX`), `2`-pin side on **left** (`IN, FB`); Pin 1 at **bottom-right**. |
| **`U4`** | `USBLC6-2SC6` | `90.0°` | Pin 1 at **bottom-left** (matching silkscreen triangle); `3` pins face **bottom** (`H2`), `3` pins face **top** (`U2`). |
| **`U5`** | `TPS61023DRLR` | `90.0°` | Pin 1 (`FB`) dot at **bottom-left**; pins `1–3` (`FB, EN, VIN`) face **bottom**, pins `6–4` (`VOUT, SW, GND`) face **top** toward `L3`. |
| **`D6`** | `SMAJ5.0A` | `180.0°` | Cathode band (`Pin 1`, `5V_USB`) on the **right** (`+X`), matching the closed `]` silkscreen side; Anode (`GND`) on the **left**. |
| **`SW1`** | `TS-1187A-B-A-B` | `90.0°` | `4`-pad SMD tactile switch on **right** edge; `1`-pin pair on **left**, `2`-pin pair on **right**. |
| **`D1, D4, D5`** | `0805` LEDs | `180.0°` | **Cathode** (`Pin 1`, `GND`, **purple bar** / green bar marking in JLCPCB preview) on the **right** (`+X`), matching the closed `]` silkscreen side. Rotate `180°` in JLCPCB's viewer if shown on the left. |
| **`H1`** | `U.FL-R-SMT-1(10)` | `90.0°` | Center RF signal tab (`Pin 1`) points **down** toward `R57`, away from the top board edge; GND tabs left/right. |
| **`H2`** | `TYPE-C-31-M-12` | `0.0°` | Receptacle opening faces flush with **bottom** board edge; SMD pins face **up** (inside board). Includes `+1.10 mm` Y-origin correction (`Mid Y = 4.750 mm`) to center shield tabs in mounting slots. |
| **`L1`, `L3`, `X1`** | Inductors / Crystal | `0.0°` / `180.0°` / `90.0°` | Symmetric 2-pin footprints; verify pads sit centered on copper lands with no tombstoning overhang. |

---

## 6. Post-Assembly Inspection & First-Power Bring-Up

When boards arrive from JLCPCB:

1. **Visual check under magnification:**
   - Confirm `U1` sits flat with no lifted perimeter LGA pads (check especially along the edges around the HASL thermal pads).
   - Confirm `U2` (`0.5 mm` pitch), `U5` (`0.5 mm` pitch SOT-563), and `U4`/`U3` have no solder bridges.
   - Verify `D1`/`D4`/`D5`/`D6` cathode marks face right and `SW1` pads sit cleanly centered.
2. **Cold resistance check (unpowered):**
   - Check `GND` to `+3V3`, `5V_USB`, `5V_FEM_RAW`, and `VDD_FEM` for shorts (`> 1 kΩ` expected).
3. **Power & ISP smoke test:**
   - **Normal plug-in (`H2` without pressing `SW1`):** Confirm `5V_USB ≈ 5.0 V`, `5V_FEM_RAW ≈ 5.06 V`, `VDD_FEM ≥ 4.85 V`, `+3V3 ≈ 3.33 V`, and `MCU_BOOT0 ≈ 0 V`.
   - **Bootloader mode (hold `SW1` `BOOT` while plugging `H2`):** Confirm `MCU_BOOT0 ≈ 3.3 V` while pressed and `U2` enumerates as WCH ISP USB bootloader.
   - **Flash & LED check:** Flash firmware with `LED_PRESET=LED_PRESET_PUCK_FGH100MH` (see firmware `src/led_config.h`) and verify `D5` (Green `USB`), `D4` (White `SDIO`), and `D1` (Yellow `ACT`) illuminate with expected polarity and balanced brightness.
