PROJECT     := puck-fgh100mhaamd
SCH         := $(PROJECT).kicad_sch
PCB         := $(PROJECT).kicad_pcb
OUT         := out
KICAD_HOME  ?= /tmp
KICAD_ENV   := HOME=$(KICAD_HOME)
KICAD_CLI   := $(KICAD_ENV) kicad-cli
LIB_CFG_DIR := $(KICAD_HOME)/.config/kicad/9.0
FREEROUTING ?= $(or $(shell command -v freerouting 2>/dev/null),$(HOME)/.local/bin/freerouting)

.PHONY: all pre-route freerouting post-route generate lib-cfg check fab renders clean

all: check

lib-cfg:
	@mkdir -p $(LIB_CFG_DIR)
	@test -f $(LIB_CFG_DIR)/sym-lib-table || cp /usr/share/kicad/template/sym-lib-table $(LIB_CFG_DIR)/sym-lib-table
	@test -f $(LIB_CFG_DIR)/fp-lib-table  || cp /usr/share/kicad/template/fp-lib-table  $(LIB_CFG_DIR)/fp-lib-table

pre-route: lib-cfg
	$(KICAD_ENV) python3 scripts/build_libs.py
	$(KICAD_ENV) python3 scripts/gen_schematic.py
	$(KICAD_ENV) python3 scripts/gen_pcb.py --phase pre

freerouting:
	$(FREEROUTING) -de $(OUT)/freerouting/board.dsn -do $(OUT)/freerouting/board.ses --router.autorouter.max_passes=30 --router.neck_width_um=150 --router.automatic_neckdown=false --router.optimizer.enabled=false

post-route: lib-cfg
	$(KICAD_ENV) python3 scripts/gen_pcb.py --phase post

generate: pre-route freerouting post-route

check: lib-cfg
	@mkdir -p $(OUT)/reports
	$(KICAD_CLI) sch erc --exit-code-violations --severity-all --format json -o $(OUT)/reports/erc.json $(SCH)
	$(KICAD_CLI) pcb drc --exit-code-violations --severity-all --format json -o $(OUT)/reports/drc.json $(PCB)

fab: check
	@rm -rf $(OUT)/gerbers $(OUT)/bom $(OUT)/renders
	@mkdir -p $(OUT)/gerbers $(OUT)/bom $(OUT)/renders
	$(KICAD_CLI) pcb export gerbers \
		-l "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts" \
		--subtract-soldermask --no-protel-ext \
		-o $(OUT)/gerbers/ $(PCB)
	$(KICAD_CLI) pcb export drill \
		--format excellon --excellon-units mm --generate-map --map-format gerberx2 \
		-o $(OUT)/gerbers/ $(PCB)
	python3 -c 'import pathlib, zipfile; \
		g = sorted(pathlib.Path("$(OUT)/gerbers").iterdir()); \
		zf = zipfile.ZipFile("$(OUT)/$(PROJECT)-gerbers.zip", "w", zipfile.ZIP_DEFLATED); \
		[zf.write(p, p.name) for p in g if p.is_file()]; zf.close()'
	python3 scripts/gen_fab_tables.py
	$(KICAD_CLI) sch export pdf -o $(OUT)/$(PROJECT)-schematic.pdf $(SCH)
	$(KICAD_CLI) pcb export pdf --layers "F.Cu,F.SilkS,Edge.Cuts" --mode-single -o $(OUT)/renders/layer-top.pdf $(PCB)
	$(KICAD_CLI) pcb export pdf --layers "In1.Cu,Edge.Cuts" --mode-single -o $(OUT)/renders/layer-in1.pdf $(PCB)
	$(KICAD_CLI) pcb export pdf --layers "In2.Cu,Edge.Cuts" --mode-single -o $(OUT)/renders/layer-in2.pdf $(PCB)
	$(KICAD_CLI) pcb export pdf --layers "B.Cu,B.SilkS,Edge.Cuts" --mode-single --mirror -o $(OUT)/renders/layer-bottom.pdf $(PCB)
	pdftoppm -png -r 200 -singlefile $(OUT)/renders/layer-top.pdf    $(OUT)/renders/layer-top
	pdftoppm -png -r 200 -singlefile $(OUT)/renders/layer-in1.pdf    $(OUT)/renders/layer-in1
	pdftoppm -png -r 200 -singlefile $(OUT)/renders/layer-in2.pdf    $(OUT)/renders/layer-in2
	pdftoppm -png -r 200 -singlefile $(OUT)/renders/layer-bottom.pdf $(OUT)/renders/layer-bottom
	pdftoppm -png -r 150 -singlefile $(OUT)/$(PROJECT)-schematic.pdf $(OUT)/renders/schematic
	-$(KICAD_CLI) pcb render --side top --quality basic --width 1800 --height 1200 -o $(OUT)/renders/3d-top.png $(PCB)
	-$(KICAD_CLI) pcb render --side bottom --quality basic --width 1800 --height 1200 -o $(OUT)/renders/3d-bottom.png $(PCB)

renders: fab

clean:
	rm -rf $(OUT)
