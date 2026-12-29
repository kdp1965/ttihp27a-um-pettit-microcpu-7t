# Hard placement blockages over boxes of the die, after the PDN is generated:
# the placers (global, detailed, the resizers' and CTS's legalization) and the
# filler insertion keep every cell out of them, while the rows, and so the
# Metal1 rails pdngen draws along them, run through.  The micro tile margin
# experiment (HARDEN.md): the rows widened to the die's edge sites so the
# rails reach Metal2 power stripes placed in the margins, the cells kept
# inside the original core.
import click
import odb
from reader import click_odb


@click.command()
@click.option("--box", "boxes", nargs=4, type=float, multiple=True, required=True, help="x0 y0 x1 y1 in um (repeatable)")
@click_odb
def main(reader, boxes):
    block = reader.block
    u = block.getDbUnitsPerMicron()
    for box in boxes:
        x0, y0, x1, y1 = (int(round(v * u)) for v in box)
        odb.dbBlockage_create(block, x0, y0, x1, y1)
        print(f"hard placement blockage {box}")
    print(f"{len(block.getBlockages())} blockages in the block")


if __name__ == "__main__":
    main()
