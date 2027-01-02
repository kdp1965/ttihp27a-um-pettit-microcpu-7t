# MicroCPU 7T

![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

A 4-bit CPU small enough for an IHP sg13cmos5l micro tile, about a quarter of a normal Tiny Tapeout
tile. It has no memory of its own: a host, such as the demo board's microcontroller, supplies the
program and holds the data.

This version is an experiment with Michael Bell's
[seven-track cell library](https://github.com/MichaelBell/ihp-cmos5l-7t). The smaller cells made
room for a stack pointer and multiply and divide instructions.

- 4-bit accumulator, four 4-bit registers, 8-bit stack pointer, carry and zero flags
- 47 instructions, including multiply and divide steps
- Programs of up to 4096 words, and 256 nibbles of data memory, both held by the host
- Bit-serial: four clocks per instruction, at up to 20 MHz
- 48 flip-flops

**[Read the datasheet](docs/info.md)** for the instruction set, the host interface and how to run
the chip.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/block_diagram_dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/block_diagram.png">
  <img alt="MicroCPU block diagram" src="docs/block_diagram.png" width="640">
</picture>

## Example

Add 5 + 4 + 3 + 2 + 1 and send the result to output port 0:

```
        LDI 5        ; A = 5
        ST  R1       ; R1 = A, the counter
        LDI 0        ; A = 0, the sum
loop:   ADD R1       ; A = A + R1
        DEC R1       ; count down; sets Z at zero
        BNZ loop     ; repeat until R1 is zero
        OUT 0        ; send A to port 0
        HALT         ; stop here
```

Assemble it and run it on a software model of the CPU:

```
python3 tools/microcpu.py sum.asm -r 20
```

The [MicroCPU IDE](https://kdp1965.github.io/microcpu-ide/) runs programs in the browser
([source](https://github.com/kdp1965/microcpu-ide)). Support for this version's stack, multiply and
divide instructions is on its `7t` branch, which is not on the published page yet.

## Simulate the hardware

The test bench needs Icarus Verilog. It runs seven programs and 30,000 random words, and compares
every register with the software model after each word.

```
pip install -r test/requirements.txt
cd test
make
```

## Run it on an FPGA

The design also runs on the iCE40UP5K FPGA breakout for the Tiny Tapeout demo board. This needs the
[OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) on your path, and `mpremote`:

```
make -C fpga
python3 host/fpga_test.py --bitstream fpga/build/tt_um_pettit_microcpu_7t.bin
```

The test runs random words, the sample programs and random programs on the board and compares the
results with the model. It writes nothing to the board's flash. To store the bitstream there, run
`make -C fpga upload`. The test uses `host/microcpu_host.py`, which offers two hosts:

| Host | How it works | Limits |
| :--- | :--- | :--- |
| `Cpu` | The microcontroller handles every word | About 150,000 words a second |
| `FastCpu` | PIO and DMA fetch the program and serve memory and the stack, up to 1.5 million words a second | `IN`, `OUT`, `CALL`, `RET` and `JPX` go through a slower Python interrupt. Uses all three PIO blocks and eleven DMA channels |

## Harden it

The build needs a LibreLane 3.1.0rc1 checkout and the PDK. The comments in
[`harden/Makefile`](harden/Makefile) explain the setup.

```
make -C harden pdk                  # add the seven-track library to the PDK
make -C harden harden TAG=r1        # place and route
make -C harden gl RUN=runs/r1       # gate-level simulation
```

The layout uses 3943 um2 of cells, 79% of the available area. [`HARDEN.md`](HARDEN.md) is the full
log of layout experiments.

**NOTE:** The `gds` badge is red on purpose. This design fits only the
[7T projects tile](https://github.com/kdp1965/ttihp27a-um-pettit-7t-projects), which holds it
together with two other designs. Its layout uses Metal 4, which a standard micro tile does not
allow, so the shuttle's precheck fails. The check stays enabled so that nobody submits a copy of
this repository as a standard micro tile.

## Repository layout

| Path | Contents |
| :--- | :--- |
| `src/` | The CPU, `tt_um_pettit_microcpu.v`, and its build settings |
| `docs/` | Datasheet and block diagram |
| `tools/microcpu.py` | Assembler and software model |
| `test/` | Test bench and sample programs |
| `host/` | MicroPython host for the demo board, and the board test |
| `fpga/` | FPGA breakout build |
| `harden/`, `lib/` | Layout scripts and the seven-track cell library |

Licensed under [Apache 2.0](LICENSE).
