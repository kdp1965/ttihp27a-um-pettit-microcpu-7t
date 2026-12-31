# Harden log

Local LibreLane 3.1 runs (`harden/`, IHP-Open-PDK ihp-sg13cmos5l, the version LibreLane pins) of
tt_um_pettit_microcpu on the ttihp27a micro tile. The design is the gf180mcu MicroCPU
(ttgf26e) as ported; the recipe is `src/config.json` and `src/tt_um_pettit_microcpu.sdc`
(the ADPCM port's, with the hold uncertainty at 0.05 ns).

## The tile

See the ADPCM port's HARDEN.md: 86.40 x 68.04 um, 16 rows of 168 sites (0.48 x 3.78 um),
4877 um2 of core, of which the 8 leftmost and 8 rightmost site columns of every row are never
given a logic cell (the Metal2 power stripe pairs' via metal keeps pins out): the usable core
is 4413 um2. A design legalizes reliably at about 4000 um2 of cells after the clock tree and
the repairs; at 4300 (97% of the usable area) it is a coin flip. The IHP flop is 49 um2
(dfrbpq_1), a nand2 7.3, a mux2 18.1, a buf_4 14.5. The liberty's `default_max_fanout : 8`
makes the resizer buffer every net with more than 8 loads whatever MAX_FANOUT_CONSTRAINT says.

## Synthesis (2026-12-25/26)

| run | RTL | strategy | um2 | flops | tiehi |
|---|---|---|---|---|---|
| s1 | as ported (25 flops without reset) | AREA 0 | 4338 | 40 | 25 |
| s_arst | every flop on the asynchronous reset | AREA 0 | 4209 | 40 | 0 |
| s_arst_area1 | the same | AREA 1 | 4175 | 40 | 0 |
| s_arst_area2 | | AREA 2 | 4180 | | |
| s_arst_area3 | | AREA 3 | 4541 | | |
| s_arst_delay0 | | DELAY 0 | 4626 | | |
| s_arst_nopair | without INCP / DECP | AREA 0 | 3910 | 40 | 0 |

A library flop has a RESET_B pin either way; a flop without a reset costs a tiehi (7.3 um2)
on it, and 25 of them were 181 um2. The gf180mcu chip synthesized to 6140 um2 in its 63.7 um2
flops; the logic here is 2215 um2 against the flops' 1960.

What each feature costs (harden/trials/tt_um_pettit_microcpu_t.v with one `ifdef` knob, every
flop on the asynchronous reset, AREA 1, against 4175 um2; `trial_a_*.json`):

| removed | um2 saved |
|---|---|
| JMP (pend, jt, the address word on ui_in) | 304 |
| INCP / DECP | 265 |
| the shifts | 167 |
| the page branches BR BZ BNZ BC | 157 |
| the phase-3 low view ({A, next PC[11:8]} on uo_out) | 75 |
| AND OR XOR | 73 |
| the {R3, R2} view at phase 1 | 43 |
| INC / DEC | 40 |

Writing the logic-op select from `lf`'s bits directly cost 20 um2 more, not less: the mapper
does this better than hand-written muxes.

## Hardens (2026-12-26)

| run | recipe | result |
|---|---|---|
| r1 | s_arst_area1 as is (MAX_FANOUT 24) | GPL utilization 95.6% (GPL-0302: the pin-density adjust is 490 um2 here), 22 fanout buffers, 88.9% at RepairDesignPostGPL: DPL-0033 (1 overlap, 1 padding, 2 blocked-layer cells) |
| r2 | MAX_FANOUT_CONSTRAINT 64, PL_TARGET_DENSITY_PCT 98, PL_ROUTABILITY_DRIVEN off | still 23 buffers in 12 nets (the liberty's fanout 8), 89.0%: DPL-0033 |
| r3 | the same with routability-driven placement on | the same, 5 blocked-layer cells |
| r4 | without INCP / DECP, routability off, density 94 | 18 buffers in 11 nets, 82.9% after placement; CTS added 308 um2 (16 clock buffers: 7 for the 40 registers and 9 for the 16 output muxes that take `clk` as data, "clock net clk for macros has 16 sinks"), 89.2%: DPL-0033 |

As designed, 4175 + 131 (fanout buffers) + 308 (clock tree) = 4614 um2 of cells, 94.6% of the
core and 105% of its usable area: the MicroCPU does not fit this tile, and without INCP / DECP
it is still at 89% of the core at CTS, where the ADPCM was a coin flip at 88%. About 600 um2
have to go for a reliable harden, and no single feature is that big: an instruction-set or
host-protocol decision, not a flow one. The fanout buffers and most of the clock tree are fixed
costs of the library and of the output mux on the clock level.

## Without INCP / DECP, through the whole flow (2026-12-26)

Ken asked for the smallest ISA change first: drop INCP / DECP only (every F opcode a jump again,
as on the sky130 chip), async reset on every flop, `SYNTH_STRATEGY AREA 1`, and six placement
draws through the full flow: `PL_TARGET_DENSITY_PCT` 92 / 94 / 96 / 98 with routability-driven
placement, 92 / 96 without (`trials/trial_p*.json`, `trial_pn*.json`). Synthesis: 3806.6 um2,
227 cells, 237 nets, 860 pins; the placer's pin-density adjust is 420 um2 here (313 on the
ADPCM), so global placement sees 86.7%.

| run | density | CTS | router |
|---|---|---|---|
| p92 | 92 | 4287 um2, 87.9%, legal | 64 iterations, 4 h 37 min: 782 -> 300 (iteration 46) -> 214 from iteration 61; final 214 route DRC (109 Metal2 spacing, 105 shorts; 150 on Metal2, 64 on Metal3), 229 Magic DRC, 42 LVS; hold +0.070, setup +13.0 |
| p94 | 94 | DPL-0033 (`delaybuf_0_clk` on a blocked layer) | - |
| p96 | 96 | 4264 um2, 87.4%, legal | 346 -> 214 at iteration 57 and frozen there; stopped at iteration 59 after 3 h 20 min |
| p98, pn92, pn96 | | not run: stopped, see below | |

The cells fit now (97% of the usable area, legal in two draws of three), and the wiring does not.
The global router's final report on p92 used 85.0% of Metal2 and 68.6% of Metal3 for 17.2 mm of
wire; the ADPCM r3, the same cell area on the same tile, used 68.1% / 53.0% for 13.2 mm and the
detailed router closed in 13 iterations (262 -> 0). Here the router's count fell from 300 to 214
over fifteen iterations and then stopped moving; 160 of the 214 violations sit in rows 14 to 17
at x 50 to 70 um, the upper right quadrant, on the busiest nets: `ui_in[7]` (43), the register
clock tree `clknet_0_clk_regs` (30), `r2[0]` (28) and the second clock tree's `delaynet_4_clk`
(19) and `delaynet_3_clk` (12). The same 214 on two different placements says the wiring, not the
draw, is the limit: p98, pn92 and pn96 could only repeat it, so the loop was stopped.

What this tile offers a design is therefore two budgets, and the CPU breaks the second: about
4000 um2 of cells after CTS, and a wiring density near the ADPCM's (two routing layers, 68% of
Metal2 at global routing). A CPU has more pins per cell than a codec (3.8 against 3.6) and its
operand buses and the instruction input cross the tile; its clock tree is 332 um2 against the
ADPCM's 131 because the 16 output muxes take `clk` as data and CTS builds them a second tree
with delay nets, which then show up among the violations. The output protocol is the one feature
whose removal cuts both budgets at once (about 200 um2 of clock buffers and one of the two clock
trees); the 8-bit PC (option 2) cuts cells and the address bus. Neither alone is measured to
route; the two together, or the full 1x1 tile, are the choices left.

## The output protocol, measured (2026-12-26)

Ken asked whether "the output protocol" meant the IN opcode or the A and {R3, R2} debug views,
and to try the latter with the 12-bit PC kept. What costs is neither: it is
`assign uo_out = clk ? high : low`, the clock as the select of the eight output muxes, which CTS
turns into a second clock tree (9 buffers, delay nets; 332 um2 of clock buffers against the
ADPCM's 131) whose wiring sat among the frozen violations. Two readings, each with and without
INCP / DECP (`trials/trial_v*.json`, knobs `NO_PH1 NO_AVIEW` and `NO_CLKDATA` in the trial RTL):

| variant | INCP / DECP | synthesized um2 |
|---|---|---|
| p92 (the views kept, for reference) | no | 3806 |
| v1: A and {R3, R2} views dropped, the clock mux kept for PC[7:0] / PC[11:8] | no | 3678 |
| v2: clock-free output, one view a phase | no | 3598 |
| v3: as v1 | yes | 4062 |
| v4: as v2 | yes | 3939 |

The clock-free output (`NO_CLKDATA`): phase 0 shows PC[7:0] for the whole clock (not its low
half), phases 1 and 2 {R1, R0} as they rotate (the host un-rotates them), phase 3 [5] = Z,
[4] = C and [3:0] = PC[11:8] of the next instruction; no A or {R3, R2} view. The host gets a full
clock to fetch instead of half a one; the PIO program in host/microcpu_host.py, the model and the
datasheet change, the pins do not.

Hardened (density 92, `DRT_OPT_ITERS` 32 so a failure costs an hour, `trials/trial_h_*.json`,
`trials/summarize.sh` for the numbers):

| run | after CTS | Metal2 / Metal3 at GRT | wire | router |
|---|---|---|---|---|
| h_v2 (v2) | 3837 um2, 78.7%, clock tree 131 um2 | 60.2% / - | 8.1 mm | 285 -> 14 in 30 iterations, frozen at 14: 12 Metal2 spacing + 2 shorts, 11 of them against `clknet_0_clk`, the clock trunk, at three spots in the middle of the tile; 26 Magic DRC, 2 LVS; hold +0.061, setup +26.3 |
| h_v2n (v2, `CTS_APPLY_NDR` none) | 3837 um2, 78.7% | 56.0% / 50.1% | 7.9 mm | 247 212 242 158 140 130 95 9 9 0: CLEAN. Route DRC 0, Magic 0, LVS 0, antenna 0, slew 0; hold +0.055, setup +26.3 |

The clock trunk carries CTS's non-default rule (`CTS_NDR_0`: Metal2 width 200, spacing 560,
LibreLane's `CTS_APPLY_NDR` default "half"), a fat, widely spaced net across a tile with one
vertical routing layer; the ADPCM r3 carried the same rule and happened to route round it. With
the rule off the same placement closed in ten iterations. At 50 ns a clock the rule buys nothing
here.

So the MicroCPU fits this tile without INCP / DECP and with the clock out of the data path:
3837 um2 after CTS is 87% of the usable area, 200 um2 inside the robust budget, and the wiring
(Metal2 56%) is lighter than the ADPCM's. h_v4 (INCP / DECP kept, clock-free) reached 83% of
Metal2 with overflow at global routing, h_v1 (Ken's reading, the clock mux kept) 79%: their
routers are running as this is written, with two more draws of v2 at density 90 and 94 with the
rule on.

### OUT, STM and STN need A on the pins: the A-and-pointers output (2026-12-26)

Ken: with no A view, OUT is not possible. Correct: OUT, STM and STN do nothing in the chip, the
host takes A from the phase-3 view, and STN takes {R3, R2} too, which v2 had also dropped. The
one view nothing acts on is the flags (the PIO host only records them, the model keeps its own,
the bench can read them inside the RTL), so they leave the pins instead. Knob `NO_CLKDATA_AV`:

| phase | uo_out |
|---|---|
| 0 | PC[7:0] of this instruction, the whole clock |
| 1 | {R1, R0}, one place round |
| 2 | {R3, R2}, two places round |
| 3 | [7:4] A as it will be after this instruction, [3:0] PC[11:8] of the next |

Ken chose it ("I would rather have A with PC[11:8] than flags if it gives us OUT and STM / STN
back"). v5 synthesizes to 3759 um2 (v2 + 161) and hardened clean at the first draw:

| run | after CTS | Metal2 / Metal3 at GRT | wire | router | signoff |
|---|---|---|---|---|---|
| h_v5 (v5, density 92, `CTS_APPLY_NDR` none) | 4013 um2, 82.3% (91% of usable) | 64.1% / 52.5% | 8.4 mm | 222 260 256 105 50 33 0 | all 0; hold +0.065, setup +26.1 |
| h_v2d90 (v2, density 90, the clock rule ON) | 3830 um2, 78.5% | 59.0% / 46.9% | 7.3 mm | 245 312 305 100 24 16 16 0 | all 0; hold +0.062 |
| h_v4 (INCP / DECP kept, clock-free, rule on) | 4229 um2, 86.6% | 83.0% with overflow | | 698 -> 306 at iteration 23 and crawling | - |
| h_v1 (A and {R3, R2} views dropped, clock mux kept) | 4094 um2, 83.9% | 79.1% | | 904 -> 1248 at iteration 13, not moving | - |

h_v2d90 says the clock trunk's rule is a draw-dependent hazard rather than a wall (another
placement routed round it as the ADPCM did); with the rule off it is not there to route round.
h_v4 and h_v1 say what the two budgets said: INCP / DECP break the wiring even clock-free, and the
clock mux is the cost even with two views fewer. Two more draws of v5 (density 90 and 94) are
running for the robustness picture before it becomes the design.

### The v5 protocol has a hole, and the eight-clock instruction (2026-12-26)

Writing the bench for v5 showed what the clock-as-data trick had been for. The next word must be
on ui_in by the end of its phase 0 (the opcode and n[0] are consumed at that edge), and for LDM
the host fills n with mem[{R1, R0}]: it needs the final pointer before that deadline. The
original protocol showed {R1, R0} in the clock-high half of phase 0 and PC[7:0] in the clock-low
half, 16 bits in the one phase. One view a phase gives 8: PC[7:0] at phase 0 and the pointer
only at phase 1, one place round and with bit 0 already new if the instruction writes it, so
`ST R0` / `INC R0` / `DEC R0` followed by LDM gets a stale pointer. OUT, STM, STN and JPX are
unaffected (their slots write no register and the host reads the operands within the slot); it
is only LDM's deadline. Four phases cannot carry the 20 bits (PC and the final pointer) needed
by that deadline, so Ken's idea from earlier in the day is the answer: eight clocks an
instruction, `ph[2]` the idle half.

Knob `PH8`: `ph` three bits, `run = ~pend & ~ph[2]` (no register, flag or jump-state write in
the idle phases), `ins = ph[2] ? pc[2:0] : ...` (the PC only rotates), `nb = n[ph[1:0]]`. The
registers keep rotating (nothing has a hold mux; eight rotations put a 4-bit register and the
12-bit PC back in place), so the views in phases 4 to 7 are final and are un-rotated by wiring
for the phase each is read in: phase 4 PC[7:0]; phase 5 {A, PC[11:8]} (A one place round,
PC[11:8] at pc[8:5] after one 3-bit rotation); phase 6 {R1, R0} two round; phase 7 {R3, R2}
three round. Selected by ph[1:0] alone (the same mux as v5), so phases 0 to 3 show the same
views mid-update, which the host ignores. The host has phases 4 to 7 and 0 to fetch, nothing
to reconstruct, and the flags stay off the pins. Half the instruction rate at a given clock.

Meanwhile the v2 draws with the clock rule on finished the picture: density 90 clean, 92 frozen
at 14, 94 frozen at 29. h_v4 (INCP / DECP kept) was killed at 548 after 26 iterations, h_v1 (the
clock mux kept) at 1205 after 16.

## The design: eight clocks a word (2026-12-26)

Ken: "Go with the 8-phase version if it routes", and "We can just drop INCP/DECP. They are
convenience opcodes anyway that can already be accomplished with just a few additional
opcodes." The trial h_v8 synthesized to 3860 um2, 69.5% of Metal2 at global routing, and its
router crawled, 468 ... 25 15 10 4 4 4 4 4 3 3, and closed at iteration 29 (every signoff count 0,
hold +0.065). The design itself, written from the
trial with the pair logic deleted (`src/tt_um_pettit_microcpu.v`: `ph` three bits, `run` gated
by `~ph[2]`, the PC only rotating in the idle phases, the four views wired into place, async
reset on every flop, every F a jump) and hardened with `src/config.json` alone (`SYNTH_STRATEGY`
AREA 1, `CTS_APPLY_NDR` none, density 92) as r5:

| r5 | |
|---|---|
| synthesized | 3835 um2, 41 flops |
| after CTS | 4128 um2, 84.6% of the core (94% of the usable area); clock tree 131 um2 (9 buf_4), 17 buf_1 |
| global routing | Metal2 62.1%, Metal3 54.3%, 8.9 mm of wire |
| router | 245 261 286 112 7 7 0 |
| signoff | route DRC 0, Magic DRC 0, LVS 0, antenna 0, slew 0 |
| hold | +0.070 fast, +0.131 typ, +0.237 slow |
| setup | +36.4 ns slow at 50 ns |
| gate level | test/ on final/nl: 30000 random words, every instruction, fib / mem / call / ptr: PASS |

The v5 draws finished meanwhile: density 90 frozen at 5 (shorts between data nets, not the
clock), 94 clean in 6 iterations; so v5 was two clean of three and the eight-clock design two of two (one in
seven iterations, one in 29): at this fill a draw can sit on a handful of violations for a
while, and the clock rule was the one thing that made it sit for good.

With the design: `tools/microcpu.py` (variant "ihp" the default: no INCP / DECP, reset clears
everything; "sky", "gf" kept), `test/test.py` (one view a phase, the flags checked inside the
RTL, `ptr.asm` rewritten with INC / DEC and a carry), `test/tb.v` without the power pins (the
IHP netlist has none), `docs/info.md`, `README.md`, `info.yaml`, and `host/microcpu_host.py`'s
word-at-a-time `Cpu` (one PIO program, each view read just before the next edge, one result
word; `late` gone since a view lasts a whole clock). `FastCpu`, the PIO + DMA host, is NOT
ported: its state machines are timed to the four-clock protocol; the port is sketched in its
docstring (the table indexed by {PC[7:0], PC[11:8]}, `out(pc)` dispatch to fit 32 instructions)
and needs the board to tune. `host/fpga_test.py` runs Cpu only. Neither has run on hardware
since the protocol change.

The shuttle's own flow (`make ttharden`: tt_tool.py on the committed `src/config.json`, runs/wokwi)
reproduced r5 to the digit: 4128 um2, 84.6%, the router 245 261 286 112 7 7 0, hold +0.070, every
count 0. So the GitHub runner's harden should close on the same draw, as the ADPCM's did not
at 88%: this design is 3.6 points lighter and its wiring 6 points lighter on Metal2, with the
clock rule off. The precheck on that build (`make precheck RUN=../runs/wokwi`): PASSED.

Ken: "Create the GitHub repo and push it as a local harden." The `gds` workflow is the ADPCM's
`custom_gds` one: it publishes `local_build/` (r5: gds, lef, the unpowered netlist for the
gate-level test) and prechecks it, rather than hardening again on the runner.

## INCP / DECP and the flags, back in (2026-12-26)

Ken: "it doesn't hurt to try ... Let's try adding both of those in. If both don't fit, we can
then try two parallel runs adding each one individually."

Neither had been tried on the eight-clock design. INCP / DECP the gf180mcu way (a second
bit-serial half adder for the high register) is out on cells alone: +341 um2 at synthesis
measured on the four-clock variants, 102% of the usable area on r5. But the eight-clock design
has four idle adder slots: INCP / DECP step the pair's low register in the working clocks, as
INC / DEC do, and the high one in the idle clocks through the same adder, with the carry held
in `k` across phase 3. In the RTL that is `is_pi = (op == F) & n[3]`, `run = ~pend & (~idle |
is_pi)`, `rs = is_pi ? {n[1], idle} : n[1:0]`, `is_pi` in `is_inc` and `is_alu`, and `is_jmp`
excluding it; Z accumulates over the eight bits by itself, C is untouched, n[0] is ignored
(F9 = F8). The price on the protocol: in phase 6 or 7 the host reads the high register two or
three bits into its step (its new low bits with its old high bits), so after INCP / DECP a host
steps that pair itself (two lines in Cpu's loop), and `ui_in` must hold the word for the eight
clocks, since the chip decodes it in the idle ones too.

The flags are a fifth view: `uo_out = idle ? view : {6'b0, z, c}`. Z and C hold the previous
instruction's result from the phase 3 edge to the phase 0 edge of the next word, so in phase 0
(read before edge 1, as the other views are) the flags are those left by the instruction just
read out; in phases 1 to 3 they are part-way. The host does not read them (a fifth byte does
not fit the FIFO word); the bench does, and checks them on the pins at gate level now instead
of inside the RTL.

The bench found one hole: it drives the complement of a jump's address word in the idle phases
to prove the chip ignores them, and the complement of 0x800 is 0xFF, DECP R2, which stepped R3.
The jump state was cleared at phase 3; it is now set or cleared at the edge ending phase 7
(`if (ph == 7) pend <= ~pend & is_jmp`), so an address word's idle phases write nothing whatever
`ui_in` shows. One cell. With that the bench passes 6 of 6 at RTL (test_pair added: ptr.asm
with INCP / DECP; the random test covers F8..FF as pair ops).

Three hardens in parallel, `src/config.json` alone (the trials `harden/trials/
tt_um_pettit_microcpu_{f,p}.v` are the design with one feature taken out):

| run | synthesized | after CTS | Metal2 / Metal3 at GRT | router | result |
|---|---|---|---|---|---|
| r5 (published) | 3835 | 4128, 84.6% | 62.1% / 54.3% | 245 261 286 112 7 7 0 | clean |
| r6: INCP / DECP + flags | 3877 | 4191, 85.9% | 77.3% / 65.9% | 481 710 660 495 376 372 369 354 354 228 203 196 86 66 33 33 5 5 0 | CLEAN: every signoff count 0; hold +0.060 fast, +0.117 typ, +0.213 slow; setup +35.6 ns slow; gate level 6 of 6 |
| r6f: flags only | 3918 | 4233 | 79.1% / 70.7% | 613 888 1062 805 592 588 586 534 472 401 349 320 250 246 221 167 167, then after antenna repair 678 185 158 92 78 69 69 52 52 52 29 29 20 20 20 14 x10 12 12 12 | frozen at 12 after 45 iterations; killed (Ken), moot once r6 closed |
| r6p: INCP / DECP only | 3915 | - | - | - | detailed placement failed: DPL-0010, two cells "would short pins to power via metal when mirrored" (the legalizer's coin flip, the ADPCM runner's failure) |

Synthesis noise (ABC's area mapping) swamps the features: the design with both is the
smallest of the three. The wiring is where it shows: Metal2 77% at global routing against
62% for r5, which the router still closed in 19 iterations; r5 at 62% took 7 and 29 on its
two draws. 10.8 mm of wire against 8.9.

`make promote RUN=runs/r6`: local_build/ is r6, and the precheck on it passed.

## The Metal2 power stripes in the margins (2026-12-26)

Ken: what if the Metal2 power pins sat at the far left and right of the tile, in the margins,
with the Metal1 rails extended to meet them there and the cell keepout kept? Would the
original designs fit? Uri to be asked whether it is allowed.

What the tile actually is. The template DEF has no power pins at all: the die, 16 rows of 168
sites from x 2.88 to 83.52, the tracks and the 18 Metal3 signal pins. The Metal2 stripe pairs
are pdngen's, from the tools' micro tile variables (`PDN_VWIDTH` 1.2, `PDN_VSPACING` 0.72,
`PDN_VOFFSET` 0.96, `PDN_VPITCH` 76.8: pdngen's offset is to the stripe's centre), at x
3.24-4.44 / 5.16-6.36 and 80.04-81.24 / 81.96-83.16, inside the rows; tt-support-tools' tech.py
says why ("one pair of Metal2 stripes at each end of the core ties the Metal1 rails together:
standard cells cannot be placed under them") and how the container feeds a micro tile: through
its horizontal Metal3 straps alone, which the container's Metal4 stripes cross. The Metal2
stripes are internal to the tile. The precheck requires the signal pins at the template's
places, the power pins on Metal2 or Metal3, at least 1 um wide, inside the die and with a
Metal3 port, and no shape outside the die: nothing about the margins (the r6 LEF's Metal2
obstruction already reaches 0.375 um from the edge; the router uses them).

How it is done. In LibreLane 3.1 the template is applied for its pins only (Odb.ApplyDEFTemplate,
after the PDN); the rows come from `LEFT_MARGIN_MULT` / `RIGHT_MARGIN_MULT` 6 (sites of 0.48).
So no DEF is edited: `harden/trials/trial_margin.json` sets the margins to 1 site, `PDN_VOFFSET`
0.96, `PDN_VSPACING` 81.84, `PDN_VPITCH` 200 (one VPWR stripe at x 0.84-2.04 and one VGND at
83.88-85.08, both on Metal2 tracks, instead of a pair at each end), and
`HARD_PLACEMENT_BLOCKAGES` over x < 2.88 and x > 83.52. The blockages need one project step
(`harden/flow.py`, Tile.PlacementBlockages, `make hardenpy`): LibreLane's `FP_OBSTRUCTIONS`
cuts the rows, and the rails follow the rows; `PL_SOFT_OBSTRUCTIONS` does not bind the
legalizer or the fillers. Checked at the PDN step: rails x 0.48-85.92 (17 of them), each tied
to the one stripe of its net by a 1x3 Via1 array (a rail is fed from one end now: about 26 ohms
of Metal1 end to end, nothing at these currents), the four Metal3 straps 0.48-85.92 with a Via2
array onto each stripe, the two blockages in the block.

| | the tile as published | margin stripes |
|---|---|---|
| rows / Metal1 rails | x 2.88-83.52 | x 0.48-85.92 |
| Metal2 stripes | a VPWR + VGND pair at each end of the rows | one VPWR at 0.84-2.04, one VGND at 83.88-85.08 |
| rail feed | both ends, 3 cuts each | one end, 3 cuts |
| Metal3 straps (the power pins the container sees) | 2.88-83.52 | 0.48-85.92 |
| cells | 152 of 168 columns (the 8 under each pair never hold a logic cell) | all 168, hard blockages on x < 2.88 and x > 83.52 |
| usable core | 4413 um2 | 4877 um2 (+10.5%), and about 12 more Metal2 tracks in the core |

Three hardens at once (`harden/trials/run_margin.sh`): m6 = the r6 design; mc1 = the MicroCPU
as designed (four clocks a word, INCP / DECP, `trials/tt_um_pettit_microcpu_t.v` with ARST, AREA 1,
density 96: 4614 um2 after the buffers and the clock tree on the first port, 105% of the old
usable area); ma1 = the 16-bit ADPCM codec (the ADPCM repository, `trials/trial_margin16.json`:
`trials/tt_um_pettit_adpcm_async.v`, AREA 0, density 94, `CTS_APPLY_NDR` none; its h2 could not
legalize at 4436 um2 = 100.5% of the old usable area).

| run | synthesized | after CTS (of 4877) | Metal2 / Metal3 at GRT | router | result |
|---|---|---|---|---|---|
| r6 (published, the old tile) | 3877 | 4191, 85.9% | 77.3% / 65.9% | 481 710 660 495 376 372 369 354 354 228 203 196 86 66 33 33 5 5 0 | clean; 10.8 mm; hold +0.060 fast |
| m6: r6's design | 3906 | 4220, 86.5% | 50.4% / 48.7% | 183 209 201 143 26 24 24 0 | CLEAN: every signoff count 0; 7.8 mm of wire; hold +0.070 fast, +0.132 typ, +0.237 slow; setup +36.2 ns slow; every cell between x 2.88 and 83.52; precheck PASSED on its GDS; gate level 6 of 6 on its netlist |
| m6b: r6's design, a stripe PAIR in each margin (`trials/trial_margin2.json`: 1.0 um stripes at 0.24 spacing, VPWR 0.28-1.28 + VGND 1.52-2.52 left, VPWR 83.66-84.66 + VGND 84.90-85.90 right, pitch 83.38: every rail fed at both ends again) | 3906 | 4220, 86.5% | 51.3% / 48.7% | 196 257 205 151 122 101 101 68 40 21 21 3 3 2 2 2 2 2 2 2 2 0 | CLEAN: every signoff count 0; 7.8 mm; hold +0.070 fast; setup +36.2 ns. For the IR-drop question (below); not the recipe |
| ma1: the 16-bit ADPCM | 4235 | 4623, 94.8% | 44.3% / 37.5% | 86 119 85 6 0 | CLEAN at the first draw: every signoff count 0; hold +0.059 fast, +0.114 typ, +0.207 slow; setup +22.1 ns; precheck PASSED on its GDS; every cell between x 2.88 and 83.52 |
| mc1: the MicroCPU as designed, density 96 | 4148 | 4632, 95.0% | 73.7% / 63.6% | 434 683 638 449 417 417 327 269 269 268 248 133 117 112 82 82 59 59 59 41 41 27 x6 23 23 20 20 20 19 19 19 18 x11 | frozen at 18 (16 Metal2 shorts, 2 spacing) from iteration 36, 3 min an iteration by then; killed at 46, moot once mc2 closed |
| mc2: the same, density 94 (`trials/trial_margin_orig_mc2.json`) | 4148 | 4638, 95.1% | 65.9% / 63.0% | 288 297 331 248 175 172 170 112 93 85 57 28 28 0 | CLEAN: every signoff count 0; 9.8 mm; hold +0.072 fast, +0.133 typ, +0.238 slow; setup +13.3 ns slow (the four-clock design's 50 ns paths); IR drop 230 uV worst; precheck PASSED on its GDS; every cell between x 2.88 and 83.52. Not gate-level simulated: the bench is the eight-clock design's now (the four-clock bench is at 538e116) |
| mc3: the same, density 92 | - | - | 65.9% / 63.0% | - | killed: GPL-0302 raised 92 and 94 to the same minimum, the same placement as mc2 to the digit |

IR drop (Ken's worry about a rail fed from one end), from the flow's static analysis
(OpenROAD.IRDropReport, `ir__drop__worst` / `ir__drop__avg` in metrics.json):

| run | rail feed | power | worst drop | average |
|---|---|---|---|---|
| r6 (template tile) | both ends, 3 Via1 cuts each | 91 uW | 54 uV | 36 uV |
| m6 (one stripe per margin) | one end, 3 cuts | 88 uW | 117 uV | 76 uV |
| m6b (a pair per margin) | both ends, 2 cuts each | 88 uW | 77 uV | 49 uV |
| ADPCM r3 (template tile) | both ends | 128 uW | 70 uV | 54 uV |
| ADPCM ma1 (one stripe per margin) | one end | 143 uW | 209 uV | 118 uV |

A rail is 0.44 um of Metal1 at 0.135 ohm/sq, 85 um long: 26 ohms end to end plus 7 for its
three Via1 cuts, with about 100 uA spread over 17 rails. Twice the drop, 0.2 mV below 1.2 V
at the worst point, against a slow corner at 1.08 V; a clock edge's transient, even with the
whole cycle's switched charge pulled through one rail's far end in 0.2 ns, is 40 mV once, a
few mV spread over the rails and the decaps. Electromigration: 1 mA per um of Metal1 width
(0.44 mA for a rail) and 0.4 mA per Via1 cut, against microamps. Ken: a hundred-ish
microvolts is fine; the single stripe per margin stays the recipe.

So all three fit. The r6 design routes with a third less Metal2 and in 8 iterations instead
of 19; the 16-bit ADPCM, which never legalized on the template tile, hardens clean at the
first draw; the MicroCPU as designed (four clocks a word, INCP / DECP, the flags on the pins,
nothing taken out), 105% of the template tile's usable area, hardens clean on the second draw
at 95% of the new one, where the old tile was a coin flip at 97%. Nothing is promoted: the
published r6 stays on the template tile until Uri says whether metal in the margins is
allowed. Ken is asking him. The two questions: whether Metal1 rails to 0.48 um and Metal2
stripes to 0.84 um from the tile edge are acceptable to the container (the template keeps the
margins empty of cells, but the r6 LEF's Metal2 obstruction already reaches 0.375 um from the
edge, so the router has used them all along), and whether a tile whose rows and power stripes
differ from the template is accepted when the precheck passes (it does, on every run above).
If it is, the eight-clock protocol was still the right call for the host (the idle phases make
the host trivial), but the ADPCM could go back to 16 bits.

## The CPU as designed, promoted on the margin-stripe tile (2026-12-26)

Ken: "Commit the MicroCPU and promote both MicroADPCM and MicroCPU as local builds", with the
MicroCPU going back to the design as designed (mc2: four clocks a word, INCP / DECP, the flags on
the pins, the gf180mcu chip's host protocol) and the ADPCM to its 16-bit codec (ma1, in its own
repository). The repository is that design again: src/tt_um_pettit_microcpu.v is the gf180mcu
RTL with every flop on the asynchronous reset (the only change mc2 was hardened with; reset
clears every register and flag on this chip, where the gf180mcu and sky130 chips clear the PC,
the phase and the jump state only), and tools/, test/, host/ and docs/ are the gf180mcu
repository's with the wording for this chip; tools/microcpu.py's model knows the three chips
("ihp" the default, `--gf`, `--sky`), the reset difference included (the random bench resets now
and then and caught it: {R3, R2} 00 where the gf180mcu model kept 0x12). Bench: RTL 5 of 5
(30000 random words, all 256 instructions, 359 jumps taken and 100 not, and fib / mem / call /
ptr), gate level 5 of 5 on mc2's final/nl. `make promote RUN=runs/mc2`: local_build/ is mc2
(GDS byte-identical), its precheck passed. The eight-clock design (r6) stays in the history
(de3a886) should the margins be refused: it is the one that fits the template tile.
Pending Uri's word; not pushed.

## The container's gate: the LEF's power pins (2026-12-26)

Ken pasted the cmos5l entry of tt-support-tools' `micro_container.py`; the module read whole:
`shuttle.py` runs its `check_micro_tile` on every micro tile when the shuttle is configured, and
exits on any error. The check takes the LEF's pins on the pin layer (Metal3) and the top metal
and demands they equal the template's exactly, to three decimals: the 18 signal pins, and the
four Metal3 power straps as rectangles from x = the margin (6 sites, 2.88) to width - margin
(83.52) at the PDN_H* positions. The Metal2 stripes are not compared; nothing is said about
metal in the margins. The precheck does not run this check. Run on our builds (the tt
submodule's module under the precheck venv, a scratch directory holding `<top>.lef` and
`<top>.gds`): r6 OK; mc2 "pins or power stripes are not at the micro tile template positions",
and ma1 and m6 the same way, because Magic's `lef write -hide` declares the whole labeled strap
the pin and the margin tile's straps run from 0.48 to 85.92.

The fix is a LEF step, `Tile.TemplatePowerPins` in flow.py right after `Magic.WriteLEF`
(`lef_template_pins.py`, `TEMPLATE_POWER_PIN_X: [2.88, 83.52]` in every margin overlay): the
Metal3 power pin rectangles are trimmed to the template's extent and the eight strap ends
trimmed off (x 0.48-2.88 and 83.52-85.92 at each strap's y) are added to the Metal3
obstructions. Nothing in the layout changes: the pins are where the container's Via3 land, the
strap ends under the margin stripes are obstruction like the rest of the tile's metal. Applied
to mc2's LEF by hand the check passed; then mc2 and the ADPCM's ma1 were re-hardened with the
step as mc2p and ma1p: the GDS XOR against the promoted mc2 / ma1 is 0 polygons on all 17
layers (only the library timestamp differs), the netlists are byte-identical, and the numbers
are the same to the digit (mc2p: 4638 um2, 9752 um of wire, hold +0.072, setup +13.3 ns,
router 288 ... 28 28 0, every signoff count 0; ma1p: 4623 um2, 6428 um, hold +0.059, setup
+22.1 ns). Precheck passed on both; `check_micro_tile` OK on both. local_build still holds mc2
(and the ADPCM's ma1), whose LEFs the shuttle would refuse: replacing them with mc2p / ma1p
waits for Ken's word.

What the module says about the margins themselves: the container keeps `edge_clearance` 0.6 um
of its own Metal1, Metal2 and Metal3 from the slot outline (its routing obstructions reach
that far), and the comment calls that "the worst case (wide metal) for micro tile metal at its
outline", so the container is built for tile metal at the edge; `slot_gap` 1.8 um (NW.b1)
separates the two slots of a column. A slot's far edge is the container's own die edge (the
slots sit at x = 0 and at width - 86.4), so our rails at 0.48 um and the stripe at 0.84 um
from the edge face the neighbouring tile across the chip-level gap where the template keeps
2.88. That, and the principle of a tile whose straps are longer than the template's, is what is
left to ask Uri.

The check by hand:
```
mkdir chk && cp local_build/lef/tt_um_pettit_microcpu.lef local_build/gds/tt_um_pettit_microcpu.gds chk/
GIT_PYTHON_REFRESH=quiet GIT_PYTHON_GIT_EXECUTABLE=/opt/homebrew/bin/git \
  <precheck venv>/bin/python -c 'import sys; sys.path.insert(0, "tt"); import micro_container as m; \
  print(m.check_micro_tile("ihp-sg13cmos5l", "chk", "tt_um_pettit_microcpu") or "OK")'
```

PROMOTED (Ken, 2026-12-26: "promote mc2p and ma1p as the local builds"): `make promote
RUN=runs/mc2p`; local_build/ is mc2p, the mc2 layout (GDS XOR 0, netlist byte-identical, so the
gate-level 5 of 5 holds) with the LEF whose Metal3 power pins are the template's straps and
whose strap ends are obstructions; precheck passed, `check_micro_tile` OK on local_build
itself. Pushed to GitHub main on Ken's word the same evening (7c48185; the gds, test, fpga and
docs workflows all green). Still pending Uri's word on the margins.

## A stripe pair in each margin (2026-12-26)

Ken, looking at the GDS: both nets would fit in each 2.88 um margin without giving up any cell
area. They do. pdngen's Via1 patch on Metal1 is centred on the stripe and no wider than it
(`via1_2_1200_440_1_3`: 3 cuts, 1.11 um of Metal1, the rail's 0.44 um tall), so the 8 columns
lost under the template's pairs were simply the sites the two stripes overlap, not a margin
around them; a pair whose inner stripe ends at the row edge x 2.88 touches no site. Two
geometries, both on mc2's recipe (density 94, the LEF pin trim), the keepout unchanged; m6b
this morning was the first of them on r6's design:

| run | stripes | Via1 cuts a crossing | wire | router | IR drop worst / avg | result |
|---|---|---|---|---|---|---|
| mc2p (one stripe per margin) | VPWR 0.84-2.04, VGND 83.88-85.08 | 3, one end | 9752 | 288 297 331 248 175 172 170 112 93 85 57 28 28 0 | 230 / 115 uV | clean |
| mc2b (`trials/trial_margin2_mc2.json`) | 1.0 um at 0.24: VPWR 0.28-1.28 + VGND 1.52-2.52 left, VPWR 83.66-84.66 + VGND 84.90-85.90 right | 2, both ends | 9870 | 330 374 328 245 208 177 166 165 146 140 75 41 18 18 0 | 112 / 65 uV | CLEAN: every signoff count 0; hold +0.072; setup +13.2 ns |
| mc2c (`trials/trial_margin3_mc2.json`) | 1.2 um at 0.24: VPWR 0.24-1.44 + VGND 1.68-2.88 left, VPWR 83.52-84.72 + VGND 84.96-86.16 right | 3, both ends | 9953 | 321 324 348 317 193 180 178 138 106 106 41 0 | 80 / 45 uV | CLEAN: every signoff count 0; hold +0.072; setup +13.3 ns |

All three place the same 399 cells between x 2.88 and 83.04 (the leftmost cell on the first
site, the rightmost ending at 83.52): no cell area given up, and the inner 1.2 um stripe flush
with the row edge cost the router nothing it could not absorb (12 iterations, mc2p's 14). The
netlists are byte-identical to mc2p's, so the gate-level 5 of 5 holds. Both pass
`check_micro_tile` (the Metal3 pins are the template's; the Metal2 stripes are not compared).
Both precheck PASSED on their GDS.
The pair feeds every rail from both ends again, as the template tile does, and halves the
(already negligible) IR drop; its real gain is two via clusters per rail instead of one. The
same two runs on the ADPCM (ma1b, ma1c) are in that repository's HARDEN.md.

PROMOTED (Ken, 2026-12-26: "Promote the 1.2 um pair local hardens as the submission candidates and
push"): `make promote RUN=runs/mc2c`; local_build/ is mc2c, the netlist byte-identical to mc2p's
(the gate-level 5 of 5 holds), the GDS and LEF with the 1.2 um stripe pair in each margin; precheck
passed, `check_micro_tile` OK on local_build itself; pushed.

## The pair at the template's spacing: 0.8 um stripes, 0.72 um apart (2026-12-26)

Ken, looking at the Metal2 pins: VPWR and VGND are closer than power nets are usually kept.
They were at the rule. The tech LEF's Metal2 spacing table says 0.21 um, 0.24 for metal wider
than 0.39, 0.60 above 10 um wide: the 1.2 um pair at 0.24 sat exactly on the minimum, where the
template keeps its pair at 0.72 (and its Metal3 straps 13.92 apart). A VPWR-VGND bridge is the
one defect that does not stay in this tile, and the bridging risk falls with about the square
of the gap, so the template's three-times-minimum is cheap insurance. It fits the margin with
0.8 um stripes (`trials/trial_margin4_mc2.json`): VPWR 0.24-1.04 + VGND 1.76-2.56 on the left,
VPWR 83.84-84.64 + VGND 85.36-86.16 on the right (pdngen centre 0.64, pitch 83.60), 0.24 from
the die edge and 0.32 from the rows; two Via1 cuts a crossing (`via1_2_800_440_1_2`), a 2x2
Via2 array to each strap. Stripe width costs nothing here: the tile draws about 150 uW and the
drop lives in the Metal1 rails.

| run | stripes | spacing | wire | router | IR drop worst / avg | result |
|---|---|---|---|---|---|---|
| mc2c (promoted) | 1.2 um pair | 0.24 | 9953 | 321 324 348 317 193 180 178 138 106 106 41 0 | 80 / 45 uV | clean |
| mc2d / mc2e | 0.8 um pair | 0.72 | 9840 | 286 383 322 206 97 55 46 46 0 | 111 / 65 uV | CLEAN: every signoff count 0; hold +0.073; setup +13.3 ns; same 399 cells between x 2.88 and 83.52; netlist byte-identical to mc2c's and mc2p's (the gate-level 5 of 5 holds) |

The precheck caught something on the ADPCM's ma1d, and mc2d's LEF has the same thing: the pin
check wants every power-pin rectangle of a micro tile at least 1.0 um wide on Metal2 or Metal3
(`pin_check.py`, `micro_power_pins_min_width`), and Magic declares the Metal2 margin stripes as
ports of VPWR and VGND, so four 0.8 um rectangles fail it ("Port VGND has too small width: 0.8
< 1.0 um"). The container never connects on Metal2 (its Via3 land on the Metal3 straps from
Metal4, and `check_micro_tile` compares Metal3 pins only); the stripes are tile-internal
distribution like the Metal1 rails, which Magic does not declare. So `Tile.TemplatePowerPins`
grew `TEMPLATE_POWER_OBS_LAYERS` (`lef_template_pins.py --obs Metal2`): the power pins' ports
on those layers become obstructions, as the strap ends already do; the GDS is untouched, and
without the option the step reproduces the earlier LEFs byte for byte. mc2e is mc2d re-hardened
with it: GDS XOR 0 polygons on all 17 layers against mc2d, netlist identical, `check_micro_tile`
OK. Precheck PASSED on its GDS.

PROMOTED (Ken, 2026-12-26: "Promote both and push"): `make promote RUN=runs/mc2e`; local_build/ is mc2e,
the netlist byte-identical to mc2c's and mc2p's (the gate-level 5 of 5 holds), the GDS with the 0.8 um
stripe pair at 0.72 um in each margin, the LEF with the power pins on Metal3 only; precheck passed,
`check_micro_tile` OK on local_build itself; pushed.

## The seven-track library: tt_um_pettit_microcpu_7t (2026-12-29)

This repository is the MicroCPU as designed (four clocks a word, INCP / DECP, the flags,
every flop on the asynchronous reset: the design promoted above as mc2e) hardened against
[Michael Bell's sg13cmos5l7t library](https://github.com/MichaelBell/ihp-cmos5l-7t)
(commit dfe7eb1, its Build SCL artifact in `lib/`: 40 cells on a 0.48 x 2.94 um CoreSite7T,
tapless cells with a 0.96 um tap, Metal1 pins) in place of the PDK's sg13cmos5l cells. The
setup is the one of [ttihp27a-um-pettit-glyph-7t](https://github.com/kdp1965/ttihp27a-um-pettit-glyph-7t)
(HARDEN.md there has the findings for the library's author): `make -C harden pdk` builds
`pdk/`, the ciel PDK by symlinks with the library as a second cell library, the flow runs
with `--manual-pdk --pdk-root pdk --scl sg13cmos5l7t`, and the micro template's 16 CoreSite
rows become 21 CoreSite7T rows (`harden/def_template_7t.py`, run by configure.py: the DEF
parser wants every site of the template's ROW statements in a LEF). No margin stripes, no
placement blockages, no power-pin trimming: the shuttle's own micro tile power grid
(configure.py's MICRO), as the container wants it.

Synthesis: 2870 um2, 283 cells, 40 dfrtp_1 (29.6 um2 each; the PDK's dfrbpq_1 is 49.0), no
tie cells, against 4148 um2 in the PDK's cells (69%). The core is 21 x 168 sites, 4979 um2:
58% before the clock tree and the repairs, where the PDK-cell design stood at 95% and only
fit with the power stripes moved into the margins.

| run | recipe | result |
|---|---|---|
| t1 | src/config.json with the library's names (density 80, no delaybuf_1, a buf_2 / buf_4 clock tree) and the PDK-cell tile's repair limits (fanout 24, slew and cap margins 0) | 3281 um2, 65.9%; router 258 286 270 118 114 114 88 52 28 27 27 3 3 2 2 2 0; route DRC 0, LVS 0, antenna 0; hold +0.054 / +0.115 / +0.125 ns; setup +12.66 ns at the 50 ns period; 0.144 mW. **Magic DRC 3189**, every one `Metal1 minimum area (M1.d)`, over the whole core: Magic checked the LEF abstracts, whose Metal1 pin rectangles are below the minimum area on their own (the library's README asks for MAGIC_DRC_USE_GDS); the shuttle precheck on the GDS PASSED. **22 max-slew violations at the slow corner**: two instruction nets of fanout 11 on the library's `_0` drives at 0.85-0.88 ns (the limit is 0.8), and the resizer repairs at the typical corner only (PNR_CORNERS defaults to DEFAULT_CORNER) |
| t2 | + the library's checker settings (VDD_NETS / GND_NETS, KLAYOUT_CONFLICT_RESOLUTION OverwriteCell, MAGIC_EXT_USE_GDS, MAGIC_DRC_USE_GDS) and the repair limits at LibreLane's defaults (fanout 10, margins 20%) | CLEAN: every signoff count 0, slew 0; 3321 um2, 66.7%; 12 repair buffers, 8 hold buffers, 24 clock buffers, 46 taps; router 308 304 203 94 25 7 7 0; hold +0.047 / +0.098 / +0.137 ns; setup +12.69 ns; 0.148 mW; precheck PASSED; gate-level bench on the library's models 5/5 PASS. **The container's gate refused it**: `check_micro_tile` found the Metal3 power straps off the template, at 9.90-11.10 um where the template has 10.74-11.94: PDN_HOFFSET 7.56 is measured from the core's bottom row, and a 7T row is 0.84 um shorter than the PDK's. The container's power vias land on those straps |
| t3 | + PDN_HOFFSET 8.40 (configure.py: the template's offset plus the 0.84 um row difference) | CLEAN: every signoff count 0; 3315 um2, 66.6%; router 273 316 320 249 147 94 79 74 37 29 29 1 1 0; hold +0.041 / +0.090 / +0.123 ns; setup +12.81 ns; the straps at 10.74-11.94 and every 15.12 um, as the template's; **`check_micro_tile` OK**; precheck and the gate-level bench in the next paragraph |
| t4 | + DESIGN_REPAIR_MAX_SLEW_PCT 35 (the glyph-7t's finding: the 7T cells' slews grow by about a third from the typical corner, where the resizer works, to the slow one; the default 20% margin left t1-style violations on other draws) | CLEAN: every signoff count 0; 3316 um2, 66.6%; router 272 288 347 141 129 85 52 36 31 31 8 8 0; hold +0.042 / +0.092 / +0.127 ns; setup +12.80 ns; `check_micro_tile` OK; precheck PASSED; the gate-level bench 5/5 (checks-t4.done). **src/config.json and configure.py are t4's recipe** |

t3's checks: precheck PASSED (precheck-t3.log), gate-level bench 5/5 (gl-t3.log).

So the MicroCPU as designed fits the shuttle's micro tile in the 7T cells at two
thirds of the core with the standard power grid, and passes the container's gate:
it can go into the shuttle's own generic container (micro_container.py, slot for
slot the same mux and jumpers as the PDK-cell version's) for a side-by-side on one
die. The slow-corner slews are the finding to pass on: the 7T cells' slews grow by
a third from the typical corner, where the resizer works, to the slow one, and the
default 20% repair margin does not cover it (the glyph-7t repository's t6/t7:
DESIGN_REPAIR_MAX_SLEW_PCT 35 there and here since t4; the defaults were enough
for t2 and t3's draws, the margin keeps the runner's draw clean too).

## A stack pointer, MULS and DIVS (2026-12-30)

t4 left a third of the core free (66.6%), so the CPU got what Ken wanted: a stack pointer
loaded and read through R1:R0, used for a stack in the host's memory so that R3:R2 stays free
for arithmetic, shown to the host on the pins; and multiply and divide steps. The design
(src/tt_um_pettit_microcpu.v's header and docs/info.md have the contract):

- **SP**: two 4-bit halves that rotate a bit a clock like every register (no hold mux), 8
  flops. `PUSH` (9D) and `INSP` (9C) step it as INCP / DECP step a pair, through the same
  serial adder and the same pair-high half adder with `jt` as its carry, SP in the pair's
  place; `LDSP` (F9) loads it from R1:R0 and `STSP` (FB) reads it back, a bit a clock. Full
  descending, 0 after reset. The chip never gives the host arithmetic to do: after the three
  instructions that write SP the first clock after the word shows SP in the place of R1:R0
  (`ui_in` still holds the instruction then, in every host here: the PIO programs put the next
  word out after that read), and the host keeps what it saw.
- **POP is two words.** The first cut had POP as `EE`, an `E` code, since only an `E`
  instruction loads A from the host; the model's trace showed SP never stepping up: the host
  replaces the operand of every `E` instruction with the data, so the chip sees `E` plus data
  and cannot tell a POP from an IN. A one-word POP would need the chip to find a flag in the
  bits the data does not use at each clock, four different bytes from the host, or a flop
  set by the word before. The free way: `IN 14` is the top of the stack, a host convention
  like `LDM`, and `INSP` steps SP up in a word of its own; the assembler writes the pair for
  `POP`. OUT 8 and 9 are gone to the two step codes (OUT 0-7 remain).
- **MULS** (FD): one shift-and-add step, R3:A = (R3 + (A[0] ? R2 : 0)) : A, shifted right,
  four steps for R2 x A + R3. Bit-serial on the existing adder working one bit ahead (R3[i+1]
  + R2[i+1], bit 0's carry computed at the first clock), so that the sum lands in R3 shifted
  right; the multiplier bit is kept in `jt`, and the sum's bit 0, which has to reach A's top
  at the last clock, waits in C: C ends as the new A[3]. One flop would have done the same at
  30 um2; the flag was the cheaper register.
- **DIVS** (FF): one restoring step. A left shift is the one thing a right-rotating register
  cannot give a bit at a time (the bit below is gone when its clock comes), so DIVS works
  all at the first clock, when every register is in place: a 4-bit subtractor {R3[2:0], A[3]}
  - R2 and the compare from its borrow, and R3 and A written whole, one place round, so
  that the three rotations left bring them into place. The phase-1 view then shows the new R3
  entirely (the bench knows).

Synthesis, in the 7T cells (`make synth`), um2 of cells; the ABC area script is Ken's
`abc_area.abc` from the player (deepsyn, dch, amap, mfsmap: harden/abc_area.json as the
overlay), which the t4 recipe did not use:

| run | design | strategy | um2 | cells |
|---|---|---|---|---|
| t4 | as hardened | AREA 1 | 2870 | 283 |
| s9 | the same | ABC area script | 2667 | 264 |
| s5 | + SP, PUSH, LDSP, STSP, MULS (POP as `EE`) | AREA 1 | 3644 | 372 |
| s6 | the same | ABC area script | 3426 | 351 |
| s7 | SP and the stack only | ABC area script | 3281 | 336 |
| s8 | + DIVS | ABC area script | 3665 | 390 |
| s11 | POP as `IN 14` + `INSP`, the pair's all-ones test per source | ABC area script | 3641 | 386 |

So against the same strategy the additions are 974 um2: 237 in the eight flops, 737 in 114
cells of logic; the stack is about 610 of it (the SP's write and step muxes, the extra
adder operands, the 8-mux view), MULS 145, DIVS 240. The ABC script takes 6% off everything.
Placed, 3641 um2 of cells is about 84% of the 4979 um2 core (t4 went from 2870 synthesized
to 3316 placed): over the 80% the micro slot has routed comfortably at so far, so t5 is the
test of whether it routes at all. The ways down if it does not: DIVS (-240 um2, to 79%), or a
4-bit SP for a 16-nibble stack page (-120 in flops and about -150 in logic).

Bench (RTL, Icarus): 8/8, 30000 random words over all 256 codes with the model
(tools/microcpu.py) tracking SP, MULS's C and the DIVS view, test/stack.asm (a stack at 0x80,
a subroutine saving A and R2), test/mul.asm (every 4 x 4 product's high nibble into the
memory; 0xB7 x 0xD nibble by nibble) and test/div.asm (every 4 / 4 quotient; 199 / 9 in
eight steps). The FPGA breakout build: 253 LCs, 35.5 MHz (not yet run on the board). The
board host (host/microcpu_host.py `Cpu`) has the stack; `FastCpu` counts PUSH, INSP and
IN 14 as unsupported like STN, since its read state machine takes the first clock's byte for
R1:R0 whatever the instruction.

### t5 and t6 failed in the legalizer, and why (2026-12-30)

t5 (the s11 design, the t4 recipe plus the ABC area script, density 80) and t6 (density 92)
both failed in OpenROAD.CTS: the legalizer that runs after the clock tree is built left four
cells overlapping (DPL-0033; a dfrtp on an inverter). The router never ran, so the routing
layers had nothing to do with it. Nor was it a shortage of sites as such: the padding is 0
in this recipe, and the core (4979 um2) had 13% free at that point. Density 92 placed the
same (the placer reports "target density too low" and uses the utilization instead).
Cells placed, from the DEFs and the LEF sizes (the clock tree's cells are what CTS added):

| run | after placement | after CTS | legalizer |
|---|---|---|---|
| t4 (40 flops, as promoted) | 2920 um2, 58.6% | 3153 um2, 63.3% (+24 cells: 15 buf_4, 9 buf_2, 233 um2) | OK |
| t5 (48 flops, the full design) | 3680 um2, 73.9% | 4304 um2, 86.5% (+65 cells: 47 buf_4, 6 buf_2, 12 inv_1, 624 um2) | 4 cells illegal |
| t7 (the full design without DIVS) | 3425 um2, 68.8% | 3981 um2, 80.0% (+55 cells, 556 um2) | OK (its routing below) |

The clock tree had nearly tripled for eight more flops. The cause is the output view,
`uo_out = clk ? high : low`: the clock is data there, and TritonCTS follows a clock through
every combinational cell it meets (the way it handles gated clocks), so every net of that
cone that the mapper had built counts as a clock net and gets a buffer tree of its own.
In t4 the fourteen mux gates sat directly on `clk` and drove the output ports, one tree of
7 buffers; with the area script the mapper shared the clock into the logic behind the view
(a nand2, two nand3s, a nor2 and an inverter on `clk`, and five internal nets of 3 to 9
sinks below them), and CTS built nine trees: 3 buffers for each of the derived nets, 9 for
the 50-sink register net, plus dummy loads, 620 um2 of a 4979 um2 core. All 48 flop clock
pins are on `clk` itself: no gated clock in the design, only a clock-tree step that cannot
tell a mux select from a clock gate.

What did not work: `set_clock_sense -stop_propagation` on the five combinational pins on
`clk` (run t5s, CTS rerun on t5's placement with the SDC change): the SDC ran ("stopped at
5 pins"), STA obeyed, and TritonCTS built the same nine trees. It walks the netlist, not the
timing graph's clock sense.

What does: the view is now a module of its own, `tt_um_pettit_microcpu_7t_view` with
`(* keep_hierarchy *)`, eight muxes selected by the clock and nothing else. Yosys's flatten
leaves it, ABC maps it alone (the library has `mux2_1`), so the clock meets eight muxes and
48 flops. In the FPGA build it costs nothing (256 LCs, 35.9 MHz; nextpnr takes the
hierarchy); bench 8/8. The PDK MicroCPU (ttihp27a-um-pettit-microcpu, mc2e) has the same
view and has not been checked for the same waste.

The margin-stripe template (trials/trial_margin4_mc2.json, mc2e) does not add sites either:
its core is the same 4979 um2 with the margins blocked; what it gives is routable sites,
the Metal2 under the 16 columns of the template's stripes. harden/m4lanes.json (Metal4 as
a routing layer between the lanes of the container's stripe pairs) and harden/m4margin.json
(that plus the margin stripes) are for a slot in Ken's own container only, where trial m4a
of ttihp27a-um-pettit-7t-projects showed the container itself routes with no Metal4 over the
micro slots (the two nets that crossed proj4 in c8 moved into the spine; clean, 7 router
iterations against c8's 10). The shuttle's generic container keeps Metal4 for itself.

### The router, then: Metal4 open between the container's stripe lanes (2026-12-30)

With the legalizer passed, the standard micro template (Metal2 and Metal3, the two Metal2
stripe pairs over the core) was the limit:

| run | design | template | router (violations by iteration) | result |
|---|---|---|---|---|
| t7 | the old RTL without DIVS, 80.0% after CTS | standard | 1528 2989 ... 2200-3000 for 40 iterations, spikes to 7769 | stopped at iteration 43 (runs/t7/STOPPED.txt) |
| t8 | the full design with the view module, 75.9% after CTS | standard | 930 2026 2145 1895 ... 881 876 2159 1159 848 840 824 | stopped at iteration 25 on Ken's word |
| t9 | the same | harden/m4lanes.json: RT_MAX_LAYER Metal4, obstructions over the three lanes | 340 292 306 10 1 1 0 | **CLEAN** |

t4 at 64% had started at 272 and closed at iteration 13; t8 was at three times that count
after twice the iterations and falling four a step. Ken's call: run with Metal4 open
("kill t8 and let's just run with Metal4 open").

t9: every signoff count 0 (route DRC, Magic DRC, LVS, antenna, slew); 3448 um2 synthesized,
3943 um2 placed = 79.2% of the core (clock tree 195 um2, repair buffers 92); 10433 um of wire
(t4 8605); hold +0.052 ns, setup +13.18 ns at the 20 ns clock; seven router iterations. The
gate-level bench on the library's models: 8/8 (`make gl RUN=runs/t9`). The harden takes
three minutes when the router converges; the two stopped runs had run an hour and a half.

The recipe is the t4 recipe plus Ken's ABC area script and the Metal4 lanes. The lanes are
the container's: Metal4 stripe pairs centred at 12.88 + 30k and 16.98 + 30k um, 2.1 um wide,
0.6 um margin, so k = 4, 5, 6 cross the micro slots, and the slot sits FN at container x
115.68-202.08 (x_tile = 202.08 - x_container): tile x 3.45-10.85, 33.45-40.85, 63.45-70.85,
the full height. The design is therefore for a slot in Ken's 7t-projects container only;
the shuttle's generic container keeps Metal4 for itself. The container side (trial m4a in a
scratch worktree, clean): a Metal4 routing obstruction over each micro slot's body in
harden/tall_container.py, which moved the two nets that crossed proj4 in c8 into the spine
and cut the container's router from 10 iterations to 7.

t10, the same design with the margin stripes as well (harden/m4margin.json, the PDK tile's
mc2e recipe on the 7T rows, `make hardenpy`), stopped at the legalizer right after global
placement: "placed in rows check failed (42)", the 42 endcap cells (two per 7T row) under
the margin blockages. Not pursued: t9 routes in seven iterations without it, and the margin
stripes were only ever about the Metal2 under the template's stripe columns.

**harden/recipe.json is t9's recipe**: the ABC area script and the Metal4 lanes, on top of
configure.py's micro tile; `make harden` with no overlay reproduces t9. (The m4lanes /
m4margin / dens92 / abc_area overlay files of the day are folded in or dropped.)

**The gds workflow's precheck is red on purpose** (pushed 2026-12-30 night, a07628b): the
shuttle's precheck takes the repository for a standalone micro tile, whose routing may use
Metal2 and Metal3 only, and reports "Forbidden layer Via3.drawing" on t9's Metal4 wire. That
is the truth: this design is legal only inside the 7T projects container, which opened
Metal4 over its micro slots (c9) and whose own chain checks the stripe lanes. Ken: keep the
badge red "so it is clear it is not something that can be submitted" on its own; the
precheck job stays. (The t4-era runs were green: Metal2/Metal3 only.)
