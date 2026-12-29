# Harden tt_um_pettit_microcpu_7t, the MicroCPU micro tile, on IHP sg13cmos5l with
# Michael Bell's seven-track standard cell library (sg13cmos5l7t, ../lib) in place of
# the PDK's cells, on this machine with LibreLane.
#
#   make pdk                    ../pdk: the ciel PDK by symlinks + the 7T library from ../lib (tools/pdk_overlay.py)
#   make harden TAG=t1 [OVERLAY=trial.json] [TO=OpenROAD.GlobalRouting]    (log: harden-<TAG>.log here)
#   make synth  TAG=s1          synthesis only: runs/s1/*-yosys-synthesis/reports/stat.rpt
#   make status RUN=runs/t1 ; make clean
#   make precheck RUN=runs/t1   the shuttle's precheck on a run's GDS (needs ../tt)
#   make gl RUN=runs/t1         the gate-level bench on the run's netlist, with the library's models
#
# LibreLane and the tools come from the dev shell of a LibreLane checkout (LIBRELANE,
# 3.1.0rc1, the version the library was verified against).  The PDK is the one ciel
# installed under PDK_ROOT, read through the overlay with --manual-pdk: LibreLane would
# otherwise fetch the PDK itself and know only its own libraries.  The gds workflow runs
# the same targets on a GitHub runner, in the shell of ../flake.nix (the same LibreLane,
# from the FOSSi cache).  Results: runs/<tag>/final/.
LIBRELANE ?= $(HOME)/projects/tiny_tapeout/librelane-3.1.0rc1
export PDK_ROOT ?= $(HOME)/projects/fossi
PDK = ihp-sg13cmos5l
SCL = sg13cmos5l7t
OVERLAY_PDK = $(abspath ../pdk)
TOP = tt_um_pettit_microcpu_7t
PYTHON ?= python3
TAG ?= $(shell date +%Y%m%d-%H%M%S)
TO ?=
OVERLAY ?=
CONF = $(if $(OVERLAY),--overlay=$(OVERLAY),)
FLOW = librelane --manual-pdk --pdk-root $(OVERLAY_PDK) --pdk $(PDK) --scl $(SCL) --hide-progress-bar --run-tag $(TAG)

ifeq ($(IN_NIX_SHELL),)
NIX_RUN = nix-shell $(LIBRELANE)/shell.nix --run
else
NIX_RUN = sh -c
endif

# The overlay the flows read; built when missing (make pdk rebuilds it after a change in ../lib)
OVERLAY_OK = $(OVERLAY_PDK)/$(PDK)/libs.tech/librelane/$(SCL)/config.tcl

pdk:
	$(PYTHON) ../tools/pdk_overlay.py --pdk-root $(PDK_ROOT)

$(OVERLAY_OK):
	$(MAKE) pdk

harden: $(OVERLAY_OK)
	$(NIX_RUN) "python3 configure.py $(CONF) && $(FLOW) $(if $(TO),--to $(TO),) config_merged.json" 2>&1 | tee harden-$(TAG).log

synth: $(OVERLAY_OK)
	$(NIX_RUN) "python3 configure.py $(CONF) && $(FLOW) --to Yosys.Synthesis config_merged.json" 2>&1 | tee harden-$(TAG).log

# The same flow through flow.py (Classic plus the project's Tile.PlacementBlockages
# and Tile.TemplatePowerPins steps, no-ops unless the overlay sets their variables)
hardenpy: $(OVERLAY_OK)
	$(NIX_RUN) "python3 configure.py $(CONF) && PDK_ROOT=$(OVERLAY_PDK) SCL=$(SCL) python3 flow.py $(if $(TO),--to=$(TO),) $(TAG)" 2>&1 | tee harden-$(TAG).log

RUN ?=
status:
	python3 status.py $(RUN)

clean:
	rm -rf runs config_merged.json tt_block_micro_pgvdd_7t.def

.PHONY: pdk harden hardenpy synth status clean

# The shuttle's precheck on a run's GDS, from a submission-shaped copy.  Needs ../tt (a
# symlink to a checkout of tt-support-tools main with micro tile support) and TT_VENV (a
# venv with the tools' requirements); the PDK it checks against is the one ciel installed.
#   make precheck RUN=runs/t1  ->  precheck-<tag>.log here
TT_VENV ?= $(HOME)/projects/tiny_tapeout/ttihp27a/ttihp27a-um-pettit-flying-prisms/.venv-tt
TT_PDK_ROOT = $(or $(shell ls -d $(PDK_ROOT)/ciel/ihp-sg13/versions/*/ 2>/dev/null | head -1),$(PDK_ROOT))
TT_ENV = export PDK_ROOT=$(TT_PDK_ROOT) PDK=$(PDK) PATH=\$$PATH:$(TT_VENV)/bin;

PRECHECK_DIR = $(abspath precheck_tmp)
precheck:
	@test -f $(RUN)/final/gds/$(TOP).gds || (echo "no final GDS in '$(RUN)'"; exit 1)
	rm -rf $(PRECHECK_DIR) && mkdir -p $(PRECHECK_DIR)/gds $(PRECHECK_DIR)/lef
	cp $(RUN)/final/gds/$(TOP).gds $(PRECHECK_DIR)/gds/ && cp $(RUN)/final/lef/$(TOP).lef $(PRECHECK_DIR)/lef/
	cp $(RUN)/final/pnl/$(TOP).pnl.v $(PRECHECK_DIR)/gds/$(TOP).v && cp ../info.yaml $(PRECHECK_DIR)/
	cd ../tt/precheck && $(NIX_RUN) "$(TT_ENV) $(TT_VENV)/bin/python precheck.py --gds $(PRECHECK_DIR)/gds/$(TOP).gds --tech $(PDK)" 2>&1 | tee $(CURDIR)/precheck-$(notdir $(RUN)).log

# The gate-level bench (../test, cocotb from COCOTB) on a run's netlist with the
# library's Verilog models (the overlay's PDK_ROOT)
COCOTB ?= $(HOME)/venvs/cocotb/bin
gl:
	cp $(RUN)/final/nl/$(TOP).nl.v ../test/gate_level_netlist.v
	cd ../test && PATH=$(COCOTB):$$PATH PDK_ROOT=$(OVERLAY_PDK) PDK=$(PDK) SCL=$(SCL) GATES=yes $(MAKE) -B

.PHONY: precheck gl
