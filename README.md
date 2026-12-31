# MicroCPU against the sg13cmos5l7t library (an experiment)

The [ttihp27a MicroCPU micro tile](https://github.com/kdp1965/ttihp27a-um-pettit-microcpu)
hardened against [Michael Bell's seven-track standard cell library for IHP
sg13cmos5l](https://github.com/MichaelBell/ihp-cmos5l-7t) instead of the PDK's
cells. On the PDK's cells the CPU as designed only fit the micro tile with its
power stripes moved into the die margins; in the 7T cells it synthesizes to 69%
of that area. The library is in `lib/` as its Build SCL workflow published it;
`make -C harden pdk` overlays it on the shuttle's PDK, the micro tile's floorplan
template is rebuilt on the library's CoreSite7T rows (21 rows where the PDK's
cells have 16, `harden/def_template_7t.py`) and `harden/Makefile` runs LibreLane
with `--manual-pdk --scl sg13cmos5l7t`. The `gds` workflow hardens on GitHub that
way (the LibreLane shell of `flake.nix`, the PDK from ciel) and runs the shuttle's
precheck, the gate-level bench on the library's Verilog models and the viewer on
the result. HARDEN.md is the log of the PDK-cell tile, with the 7T runs at its
end. Same Verilog, pins and tests as the ttihp27a repository, the top module
renamed `tt_um_pettit_microcpu_7t`; nothing here is submitted anywhere.

---

![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# MicroCPU

A bit-serial 4-bit accumulator CPU small enough for a Tiny Tapeout IHP sg13cmos5l **micro tile** (a
quarter of a 1x1 tile, with only `clk`, `rst_n`, `ui_in` and `uo_out`). The top module is
`tt_um_pettit_microcpu_7t`.

- [Read the documentation for the project](docs/info.md): the instruction set and the host's side of the bus.
- This is the IHP sg13cmos5l port (ttihp27a) of the [gf180mcu MicroCPU](https://github.com/kdp1965/ttgf26e-um-pettit-microcpu) (ttgf26e), itself a port of the [sky130 one](https://github.com/kdp1965/ttsky26e-um-pettit-microcpu) (ttsky26e): the same Verilog, pins and tests, hardened for a third process.
- [MicroCPU IDE](https://kdp1965.github.io/microcpu-ide/): write, run and debug programs in the browser, in a simulator or on a Tiny Tapeout demo board over Web Serial ([repository](https://github.com/kdp1965/microcpu-ide)).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/block_diagram_dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/block_diagram.png">
  <img alt="Block diagram" src="docs/block_diagram.png" width="640">
</picture>

## In short

- A 4-bit accumulator, four 4-bit registers, an 8-bit stack pointer, carry and zero flags,
  and a 12-bit program counter: a 4096-word address space.
- 43 instructions: add and subtract with carry, AND, OR, XOR, compare, shifts through carry,
  register increment and decrement, 8-bit increment and decrement of a register pair (`INCP`,
  `DECP`: as in the gf180mcu version, not in the sky130 one of ttsky26e), four page branches, a conditional jump to any address,
  call, return and a computed jump, input and output ports, load and store to 256
  nibbles of memory addressed by R1:R0, with R3:R2 as a second pointer for stores, a stack
  in that memory (`PUSH`, `INSP`, `IN 14` for the top, `LDSP`, `STSP`: this chip only), and
  one-step multiply and divide (`MULS`, `DIVS`: four steps for 4 x 4 and 4 / 4, this chip only).
- Bit-serial: an instruction takes four clocks, and every register rotates as it runs, so no
  flip-flop needs a hold mux. 48 flip-flops and a one-bit ALU (the divide step has a 4-bit
  subtractor of its own).
- The program, the data memory, the ports and the return addresses are outside the chip,
  kept by a host. It reads the program counter and every register from the outputs and
  presents each word on the inputs.

## Files

| Path | What |
|------|------|
| `src/tt_um_pettit_microcpu.v` | The CPU |
| `tools/microcpu.py` | Assembler, reference model and host: `python3 tools/microcpu.py test/mem.asm -r 600` (`--sky` for the sky130 chip, which has no `INCP` and `DECP`) |
| `test/` | cocotb bench: random words and the programs `fib.asm`, `mem.asm`, `call.asm`, `ptr.asm`, `stack.asm`, `mul.asm` and `div.asm` against the model (`make -B`, or `make -B GATES=yes` on the hardened netlist) |
| `fpga/` | The design on the Tiny Tapeout FPGA breakout: `make`, `make upload` |
| `host/` | `microcpu_host.py`: the host in MicroPython for the demo board's RP2. `Cpu` gives a word at a time through one PIO state machine (about 560,000 words a second with its compiled loop). `FastCpu` takes the processor out of the loop: PIO state machines and DMA channels fetch the program from a table and serve LDM and STM from another (1.3 to 1.7 million words a second); only IN and OUT reach Python. `fpga_test.py` runs the random test and the programs on the board against the model |
| `harden/` | Local LibreLane harden: `make harden TAG=r1` (TT's recipe), `make hardenpy TAG=r1 OVERLAY=trials/trial_margin.json` (the Metal2 power stripes in the die margins, see below), then `make promote RUN=runs/r1`; [HARDEN.md](HARDEN.md) is the log of fitting the CPU on this tile |
| `local_build/` | The GDS, LEF and netlists of the clean local run mc2e, which the `gds` workflow publishes and prechecks (`custom_gds`) and which passes the shuttle's own micro tile container check: the CPU as designed on a tile whose Metal2 power stripes sit in the die margins, a VPWR and a VGND stripe in each at the template's spacing, instead of over 16 site columns of the core (`make hardenpy TAG=mc2e OVERLAY=trials/trial_margin4_mc2.json`) ([HARDEN.md](HARDEN.md)); simulated at gate level and prechecked |

## What is Tiny Tapeout?

Tiny Tapeout is an educational project that makes it easier and cheaper than ever to get
digital and analog designs manufactured on a real chip. To learn more, visit
https://tinytapeout.com.
