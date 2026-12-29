#!/usr/bin/env python3
"""flow.py [--to=Step.Id] [tag] - LibreLane's Classic flow on config_merged.json
(configure.py) plus two project steps: Tile.PlacementBlockages, right after the
PDN, hard placement blockages over the boxes in HARD_PLACEMENT_BLOCKAGES
(odb_blockages.py); Tile.TemplatePowerPins, right after Magic's LEF, the power
pins on the pin layer trimmed to the template's strap extent TEMPLATE_POWER_PIN_X
(lef_template_pins.py).  Unset, the steps do nothing and the flow is the
Classic one `make harden` runs.  Inside the LibreLane nix shell, PDK_ROOT set:

    python3 flow.py [--to=Step.Id] tag        (make hardenpy TAG=x [OVERLAY=..] [TO=..])
"""
import json
import os
import sys
from decimal import Decimal
from typing import List, Optional

from librelane.common import Path
from librelane.config import Variable
from librelane.flows.classic import Classic
from librelane.state import DesignFormat
from librelane.steps import Magic, OpenROAD, Step
from librelane.steps.odb import OdbpyStep

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lef_template_pins  # noqa: E402


@Step.factory.register()
class PlacementBlockages(OdbpyStep):
    """Hard placement blockages (no cell, buffer or filler ever) over boxes of
    the die, with the rows and the Metal1 rails left running through them."""
    id = "Tile.PlacementBlockages"
    name = "Hard Placement Blockages"
    config_vars = [
        Variable("HARD_PLACEMENT_BLOCKAGES", Optional[List[List[Decimal]]],
                 "Boxes [x0, y0, x1, y1] in um that never hold a cell; the rows (and the rails) run through. Unset: nothing.", default=None),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_blockages.py")

    def get_command(self) -> List[str]:
        cmd = super().get_command()
        for box in self.config["HARD_PLACEMENT_BLOCKAGES"]:
            cmd += ["--box"] + [str(v) for v in box]
        return cmd

    def run(self, state_in, **kwargs):
        if not self.config["HARD_PLACEMENT_BLOCKAGES"]:
            return {}, {}
        return super().run(state_in, **kwargs)


@Step.factory.register()
class TemplatePowerPins(Step):
    """The power pins on the pin layer trimmed to the template's strap extent
    in x, the metal trimmed off declared an obstruction: the micro tile
    container admits a tile only with its LEF's power pins exactly at the
    template's straps (tt-support-tools micro_container.py check_micro_tile),
    and Magic declares the whole labeled strap the pin."""

    id = "Tile.TemplatePowerPins"
    name = "Template Power Pins"
    inputs = [DesignFormat.LEF]
    outputs = [DesignFormat.LEF]
    config_vars = [
        Variable("TEMPLATE_POWER_PIN_X", Optional[List[Decimal]],
                 "[x0, x1] in um: the power pins on TEMPLATE_POWER_PIN_LAYER are kept within it, what sticks out becomes an obstruction. Unset: nothing.", default=None),
        Variable("TEMPLATE_POWER_PIN_LAYER", str, "The pin layer (the horizontal PDN layer).", default="Metal3"),
        Variable("TEMPLATE_POWER_PIN_NETS", List[str], "The power pins.", default=["VPWR", "VGND"]),
        Variable("TEMPLATE_POWER_OBS_LAYERS", List[str],
                 "Layers whose power-pin ports become obstructions wholesale (the Metal2 margin stripes: tile-internal metal the container never connects to, and the precheck wants every power port 1.0 um wide).", default=[]),
    ]

    def run(self, state_in, **kwargs):
        x = self.config["TEMPLATE_POWER_PIN_X"]
        if not x:
            return {}, {}
        src = str(state_in[DesignFormat.LEF])
        dst = os.path.join(self.step_dir, f"{self.config['DESIGN_NAME']}.lef")
        cut, moved = lef_template_pins.rewrite(src, dst, float(x[0]), float(x[1]),
                                               self.config["TEMPLATE_POWER_PIN_LAYER"], tuple(self.config["TEMPLATE_POWER_PIN_NETS"]),
                                               tuple(self.config["TEMPLATE_POWER_OBS_LAYERS"] or []))
        with open(os.path.join(self.step_dir, "trimmed.txt"), "w") as f:
            f.write("".join(f"{a:.3f} {b:.3f} {c:.3f} {d:.3f}\n" for a, b, c, d in cut))
            for layer, boxes in moved.items():
                f.write("".join(f"{layer} port {a:.3f} {b:.3f} {c:.3f} {d:.3f} -> obstruction\n" for a, b, c, d in boxes))
        return {DesignFormat.LEF: Path(dst)}, {}


class TileFlow(Classic):
    Steps = list(Classic.Steps)
    Steps.insert(Steps.index(OpenROAD.GeneratePDN) + 1, PlacementBlockages)
    Steps.insert(Steps.index(Magic.WriteLEF) + 1, TemplatePowerPins)


def main():
    to = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--to=")), None)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    cfg = json.load(open(os.path.join(HERE, "config_merged.json"), encoding="utf8"))
    # PDK_ROOT = the overlay with the 7T library (make pdk), SCL its name (the Makefile sets both)
    flow = TileFlow(cfg, design_dir=HERE, pdk="ihp-sg13cmos5l", pdk_root=os.environ["PDK_ROOT"],
                    scl=os.environ.get("SCL"))
    flow.start(tag=args[0] if args else None, **({"to": to} if to else {}))


if __name__ == "__main__":
    main()
