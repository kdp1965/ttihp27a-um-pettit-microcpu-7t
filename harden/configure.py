#!/usr/bin/env python3
"""configure.py [--overlay=FILE] - the LibreLane configuration for a local
harden, built the way tt-support-tools' librelane_user_config does it for a
micro tile: ../src/config.json, then the tile's die, floorplan template and
power grid (tech.py's IHPCmos5lTech configuration, copied below), then
recipe.json (this project's own variables, each with a "//" saying why), then
the overlay (one trial's change), last wins.  Writes config_merged.json.
The floorplan template is the tile's rebuilt on CoreSite7T rows (def_template_7t.py):
the flow runs with Michael Bell's sg13cmos5l7t library (--manual-pdk --scl, the Makefile)."""
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import def_template_7t  # noqa: E402

ROOT = os.path.dirname(HERE)
# tt-support-tools tech/ihp-sg13cmos5l/tile_sizes.yaml
TILE_SIZES = {"micro": [0, 0, 86.40, 68.04], "1x1": [0, 0, 202.08, 154.98]}
# IHPCmos5lTech.librelane_config is empty: the PDK's own libraries and corners
# (sg13cmos5l_stdcell typ_1p20V_25C / fast_1p32V_m40C / slow_1p08V_125C)
TECH = {}
# IHPCmos5lTech.micro_librelane_config (tt-support-tools a329b99): the micro
# tile routes up to Metal3; its horizontal Metal3 stripes are its power pins,
# crossed by the container project's Metal4 stripes.  One pair of Metal2
# stripes at each end of the core ties the Metal1 rails together; no standard
# cell can be placed under them.
MICRO = {
    "RT_MAX_LAYER": "Metal3",
    "PDN_MULTILAYER": True,
    "PDN_VERTICAL_LAYER": "Metal2",
    "PDN_VWIDTH": 1.2,
    "PDN_VSPACING": 0.72,
    "PDN_VPITCH": 76.8,
    "PDN_VOFFSET": 0.96,
    "PDN_HORIZONTAL_LAYER": "Metal3",
    "PDN_HWIDTH": 1.2,
    "PDN_HSPACING": 13.92,
    "PDN_HPITCH": 30.24,
    "PDN_HOFFSET": 7.56,
}


def load_json(path):
    with open(path, encoding="utf8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("//")}


def main():
    info = yaml.safe_load(open(os.path.join(ROOT, "info.yaml")))["project"]
    tiles = info["tiles"]
    cfg = load_json(os.path.join(ROOT, "src", "config.json"))
    # src/config.json's dir:: paths are relative to src/; config_merged.json lives here
    for k, v in cfg.items():
        if isinstance(v, str) and v.startswith("dir::"):
            cfg[k] = "dir::../src/" + v[5:]
    cfg.update({
        "DESIGN_NAME": info["top_module"],
        "VERILOG_FILES": ["dir::../src/" + s for s in info["source_files"]],
        "DIE_AREA": TILE_SIZES[tiles],
        "FP_DEF_TEMPLATE": "dir::tt_block_%s_pgvdd_7t.def" % tiles,
        "VDD_PIN": "VPWR",
        "GND_PIN": "VGND",
        "RT_MAX_LAYER": "Metal4",
    })
    cfg.update(TECH)
    if tiles == "micro":
        cfg.update(MICRO)
        # The container's gate (micro_container.py check_micro_tile) and its power vias want
        # the Metal3 straps exactly where the template has them: 11.34 um from the die bottom
        # and every 15.12 after (PDN_HOFFSET 7.56 above a core that starts one 3.78 um row up).
        # The seven-track core starts one 2.94 um row up, so the offset grows by the difference
        # (run t2's straps sat 0.84 um low and the gate refused the tile).
        cfg["PDN_HOFFSET"] = round(MICRO["PDN_HOFFSET"] + 3.78 - 2.94, 2)
    recipe = os.path.join(HERE, "recipe.json")
    if os.path.exists(recipe):
        cfg.update(load_json(recipe))
    overlay = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--overlay=")), None)
    if overlay:
        cfg.update(load_json(overlay))
    # the tools drop the deprecated FP_PDN_<name> when they set PDN_<name>
    for k in [k for k in cfg if k.startswith("FP_PDN_") and k[3:] in cfg]:
        del cfg[k]
    # the template writes its booleans as 0 / 1
    BOOL_PREFIXES = ("RUN_", "ERROR_ON_", "LINTER_INCLUDE", "DESIGN_REPAIR_BUFFER", "MAGIC_DEF", "MAGIC_WRITE")
    BOOL_KEYS = ("GRT_ALLOW_CONGESTION", "FP_PDN_MULTILAYER", "PDN_MULTILAYER")
    for k, v in list(cfg.items()):
        if type(v) is int and v in (0, 1) and (k.startswith(BOOL_PREFIXES) or k in BOOL_KEYS):
            cfg[k] = bool(v)
    rows, sites = def_template_7t.write(os.path.join(HERE, "tt_block_%s_pgvdd.def" % tiles),
                                        os.path.join(HERE, "tt_block_%s_pgvdd_7t.def" % tiles))
    out = os.path.join(HERE, "config_merged.json")
    with open(out, "w", encoding="utf8") as f:
        json.dump(cfg, f, indent=2)
    print("%s: %s tile %s (%d rows of %d CoreSite7T sites)%s" % (
        out, info["top_module"], tiles, rows, sites, ", overlay %s" % overlay if overlay else ""))


if __name__ == "__main__":
    main()
