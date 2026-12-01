# Agent Notes: `puck-fgh100mhaamd`

## 1. Architecture & Source of Truth

This directory holds a **script-generated** 4-layer KiCad 9 PCB (`62.0 × 37.0 mm`, JLCPCB `JLC04161H-7628` stackup, single-sided `F.Cu` SMT assembly) for a `CH32V305RBT6` USB 2.0 HS-to-SDIO bridge + Quectel `FGH100MHAAMD` (`FGH100M-H`) 802.11ah module.

- **Never hand-edit** `puck-fgh100mhaamd.kicad_sch` or `.kicad_pcb` directly; edit the generators and regenerate via `Makefile`:
  - `scripts/build_libs.py` — local `puck_fgh100mhaamd.kicad_sym` (`FGH100M-H`, `SY8089AAAC`, `TPS61023DRLR`) and `libs/puck_fgh100mhaamd.pretty/FGH100M-H.kicad_mod`.
  - `scripts/gen_schematic.py` — ERC-clean KiCad 9 schematic and BOM properties (`MPN`, `LCSC`, `Footprint`, `DNP`).
  - `scripts/gen_pcb.py` — `--phase pre` (placement, locked routes, `In2.Cu` zone, Specctra DSN export & preprocessing) and `--phase post` (SES import, GND/stitch vias, zones, silkscreen, plane/SDIO assertions).
  - `scripts/gen_fab_tables.py` — grouped BOM CSV and Y-up SMT Pick-and-Place CPL CSV.
  - `puck-fgh100mhaamd.kicad_pro` — DRC severities and netclasses.
- **Related files:** `README.md` (hardware & BOM overview), `../src/led_config.h` (LED firmware mapping: `PA3`=USB Green `D5`, `PA4`=SDIO White `D4`, `PA5`=ACT Yellow `D1`), and `MM_GPIO3` (`DBG_TX`) routed to both `U2.30` (`PB11` / `USART3_RX`) and `J1.10` (`MMDEBUG`).

---

## 2. Critical Design & Layout Invariants

- **Stackup & Netclasses (`JLC04161H-7628`, 1.6 mm, Green mask, lead-free HASL):**
  - Outer prepreg: `0.2104 mm` `7628` (`ε_r = 4.6`).
  - `Default`: `0.18 mm` trace / `0.15 mm` clr / `0.55 mm` via (`0.30 mm` drill).
  - `Power` (`+3V3`, `GND`): `0.25 mm` trace / `0.55/0.30 mm` via.
  - `Power_HC` (`5V_USB`, `5V_FEM_RAW`, `BOOST_SW`, `VDD_FEM`, `BUCK_LX`): `0.50 mm` trace / `0.65/0.35 mm` via.
  - `USB_90R` (`USB_HS_N/P`): `0.24 mm` width / `0.15 mm` gap.
  - `RF_50R` (`RF_ANT`, `MM_ANT`): `0.34 mm` `F.Cu` CPWG over solid `In1.Cu` GND (`0.25 mm` clearance).
- **Inner Reference & Power Planes:**
  - `In1.Cu` (`GND`) MUST remain an unbroken single-island solid plane with **0 signal tracks** (`assert not in1_tracks` and `OutlineCount() == 1` in `run_post()`).
  - `In2.Cu` (`+3V3`) MUST remain a single island (`OutlineCount() == 1`), with `RF_KEEPOUT` under the RF front-end.
- **Via-in-Pad Discipline (`M1`):**
  - Only `U1` center `5×5` thermal GND pads (`41..65`) may contain via-in-pad (requires **JLCPCB Epoxy Filled & Capped vias / POFV**).
  - Keep `allow_same_net_pad=False` as the default in `PcbBuilder.is_via_clear()`, and keep the `F.Cu` GND island stitcher restricted to `off_pad` sites so no via ever lands inside any other SMD pad.
- **Floorplan & High-Speed Routing:**
  - `U2` (`CH32V305RBT6`) is rotated `180°` so `SDIO` (`39–40`, `51–54`) faces `U1` (`0°`) and `USB_HS` (`58–59`) faces **`H2` (`HOST`) on the bottom edge**.
  - Keep the `SY8089AAAC` buck (`U3`, `L1`) and `TPS61023DRLR` boost (`U5`, `L3`) in the bottom-right / far-right power bays (`> 35 mm` center-to-center from `U1` and RF).
  - Keep all 6 SDIO lines locked, `<= 25 mm` total (`MCU_SD_* + MM_SD_*`), and matched within `<= 3 mm`; do **not** tap SDIO signals onto `J1` (`MMDEBUG` pins `11–14` are `NC`).
  - `H2` (`HOST`) is the single USB-C port for both USB 2.0 HS operation and WCH ISP flashing (hold `SW1` `BOOT` on plug-in to pull `MCU_BOOT0` HIGH).
- **Footprints, STEP Model & CPL Parity:**
  - `H1` (`Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical`) includes an internal 30-layer keepout zone that KiCad truncates to 4 layers on save. Leave `"lib_footprint_mismatch": "ignore"` in `.kicad_pro` so `SetFPID()` library IDs stay intact without failing `make check --severity-all`. Keep traces out of `H1`'s center keepout.
  - `libs/models/Quectel_FGH100M-H.stp` is authored in the X–Z plane and requires `(rotate (xyz -90 0 0))` in `scripts/build_libs.py`.
  - Keep `BOARD_H_MM` in `scripts/gen_fab_tables.py` equal to `BOARD_H` (`37.0`) in `scripts/gen_pcb.py` so CPL `Mid Y = BOARD_H_MM - pcb_y` stays exact.
- **BOM Discipline:** Use discrete `0402` JLCPCB Basic passives rather than Extended resistor arrays, and keep `LCSC` C-numbers populated on all non-DNP components (including `U1=C53961956`, `U2=C5187529`, `SW1=C318884`).

---

## 3. KiCad 9 & FreeRouting v2.5.0 Pitfalls (Do Not Repeat)

1. **Headless KiCad & Sandbox Rules:**
   - Inside this workspace sandbox, `~/.config/kicad` and `~/.local/share/kicad` are read-only; run `make lib-cfg` and invoke `kicad-cli` / `pcbnew` scripts with `HOME=/tmp`.
   - `~/.local/bin/freerouting` (symlink to `/opt/freerouting-2.5.0-linux-x64/bin/freerouting`) lives outside the sandbox; run **`make freerouting` alone with `BypassSandbox: true`**, keeping `pre-route`, `post-route`, `check`, and `fab` sandboxed.
2. **Preserve `.kicad_pro` Across `pcbnew.SaveBoard()`:**
   - Snapshot `PRO_PATH.read_bytes()` before and restore `PRO_PATH.write_bytes(pro_bytes)` after every `pcbnew.SaveBoard()`, otherwise KiCad overwrites custom project netclasses/rules with defaults.
3. **NEVER Add a Full-Board `wire_keepout` on `In1.Cu`:**
   - A full-board `In1.Cu` rule area makes FreeRouting v2.5.0 treat every fixed through-via as colliding with `ObstacleArea` and stall. Instead, mark `In1.Cu` as `LT_POWER` and inject `(autoroute_settings (layer_rule In1.Cu (active off)))` in `preprocess_dsn()`.
4. **Strip `Via[0-3]_600:300_um` Cleanly in `preprocess_dsn()`:**
   - KiCad may emit multiple via padstacks simultaneously. Strip `(padstack "Via[0-3]_600:300_um" ...)` only with a newline-anchored regex, never naive substring replacement (which corrupts the padstack table and causes FreeRouting to silently fall back to `tutorial_board.dsn`). Always assert `(padstack "Via` presence and balanced parens before invoking FreeRouting.
5. **Strict Locked-Trace Geometry & Pad Queries:**
   - Always query pad coordinates via `pb.pad_xy()` (`R_0402`/`C_0402` `rot=90` puts pad `1` at `+Y` bottom and `rot=270` at `-Y` top).
   - Add explicit shared vertices at every T-junction on locked polylines (`preprocess_dsn()` splits multi-segment `fix` wires into 2-point segments; branches meeting mid-segment look disconnected to FreeRouting).
   - Keep locked segments strictly 0° / 45° / 90°, and run a pre-route DRC check on `out/freerouting/pre_route.kicad_pcb` before launching FreeRouting.
6. **Verify `board.ses` Completeness via KiCad DRC:**
   - With `--router.optimizer.enabled=false`, FreeRouting v2.5.0 can report `0 unrouted` while dropping non-45° necked-retry traces during SES export. Always rely on `make check` (`0 unconnected items`) and lock any tricky long nets in `run_pre()` if needed.

---

## 4. Build & Verification Workflow

```sh
make pre-route    # Build libs/footprints, schematic, placement, locked routes, board.dsn
# Optional quick gate: HOME=/tmp kicad-cli pcb drc --severity-all out/freerouting/pre_route.kicad_pcb
make freerouting  # Run FreeRouting CLI (BypassSandbox: true) -> out/freerouting/board.ses
make post-route   # Import SES, place GND/stitch vias, fill zones, assert planes & SDIO lengths
make check        # KiCad 9 ERC & DRC (--exit-code-violations --severity-all) -> must be 0/0
make fab          # Export Gerbers/Excellon zip, BOM/CPL CSVs, schematic PDF, 7 PNG renders
```

After `make fab`, visually inspect `out/renders/{schematic,layer-top,layer-bottom,3d-top,3d-bottom}.png` (check `U1` 3D STEP orientation, USB-C edge alignment, `U.FL` clearance, and unobstructed silkscreen).
