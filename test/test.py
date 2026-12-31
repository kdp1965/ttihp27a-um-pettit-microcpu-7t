# SPDX-FileCopyrightText: © 2026 Ken Pettit
# SPDX-License-Identifier: Apache-2.0
"""The bench is the host.  For every word (four clocks) it presents the
instruction, or a JMP's address three bits a clock, and reads from uo_out what
the chip shows a host: {R3, R2} on the second clock, the flags, then PC[11:8]
and A, on the last, then {R1, R0} (SP after PUSH, POP and LDSP), then PC[7:0].
All are checked against tools/microcpu.py.

  - random words (STEPS from the environment, default 30000), with a reset
    now and then;
  - the Fibonacci program test/fib.asm, to its HALT with 233 on {R1, R0};
  - test/mem.asm, which fills and sums the host's memory: the bench keeps
    that memory and the ports from what it reads on the pins (class Host);
  - test/call.asm: CALL, RET, JPX and stores through {R3, R2};
  - test/ptr.asm: INCP and DECP, a pointer walked over 40 cells with an 8-bit
    loop count;
  - test/stack.asm: LDSP, PUSH, POP (IN 14 then INSP) and STSP, a subroutine saving A and R2;
  - test/mul.asm and test/div.asm: MULS and DIVS, every 4 x 4 product's high
    nibble and every 4 / 4 quotient into the memory, and 8-bit ones on the ports.
"""
import os
import random
import sys

import cocotb
from cocotb.handle import HierarchyObject
from cocotb.triggers import Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from microcpu import Host, Model, assemble  # noqa: E402


async def init_flops(dut):
    """Gate level: every flop of the netlist still X gets a pseudo-random power-up value
    (GL_INIT_SEED, default 1; 0 = all zeros), a nanosecond before the first clock edge.  A
    synchronous reset that ABC folds into a flop's own cone (D = q & !q under reset) never
    clears X in four-state simulation, although every real power-up value does: the
    TTLC-lite's fetch counter stayed X forever (ttihp27a-um-pettit-7t-projects, HARDEN.md),
    and a bench that passes without this does so by the luck of its logic's shape.  The 7T
    cells' `reg Q` takes the deposit and so does the PDK cells' UDP-driven Q (the PDK shmoo's
    34 flops, s3); at RTL there is no Q pin and nothing happens.  Idempotent: a flop that
    already has a value is left alone."""
    if os.environ.get("GATES") != "yes":
        return
    seed = int(os.environ.get("GL_INIT_SEED", "1"))
    rnd = random.Random(seed)
    n = 0

    def walk(h):
        nonlocal n
        for c in h:
            try:
                q = c.Q
            except AttributeError:
                if isinstance(c, HierarchyObject):
                    walk(c)                 # a sub-tile of a container
                continue
            try:
                if not q.value.is_resolvable:
                    q.value = rnd.getrandbits(1) if seed else 0
                    n += 1
            except Exception:
                pass

    walk(dut.user_project)
    if n:
        await Timer(1, unit="ns")       # the values settle through the logic before the first edge
        dut._log.info("gate level: %d flops initialized (seed %d)", n, seed)

HALF = 10  # ns


async def reset(dut):
    dut.clk.value = 0
    dut.ui_in.value = 0
    dut.rst_n.value = 0
    await Timer(HALF, unit="ns")
    dut.rst_n.value = 1
    await Timer(HALF, unit="ns")


async def word(dut, m, w, what, check=True):
    """Four clocks.  w: ui_in for an instruction, the 12-bit address after a JMP.  clk is low on entry and on exit.
    check=False: the registers are not known yet, so only the PC is compared.  Returns the A, the first clock's
    byte ({R1, R0}, or SP after an instruction that writes it) and {R3, R2} read."""
    lo = int(dut.uo_out.value)
    assert lo == m.pc & 0xFF, "%s: PC[7:0] %02x, model PC %03x" % (what, lo, m.pc)
    operand = m.pend
    old = list(m.r)
    m.step(w)
    r32 = old[2] | (old[3] << 4) if operand else m.r32_shown(w, old)
    p0 = m.sp if not operand and m.spw(w) else m.port        # what the first clock after the word shows
    for ph in range(4):
        dut.ui_in.value = ((w >> (3 * ph)) & 7) if operand else w
        await Timer(HALF, unit="ns")
        if ph == 3:
            v = int(dut.uo_out.value) if check else int(str(dut.uo_out.value)[-4:], 2) | (m.a << 4)
            assert v == (m.a << 4) | (m.pc >> 8), \
                "%s after %03x: A %x PC[11:8] %x, model %x %x" % (what, w, v >> 4, v & 15, m.a, m.pc >> 8)
        dut.clk.value = 1
        await Timer(HALF, unit="ns")
        if ph == 0 and check:   # phase 1, clk high
            got32 = int(dut.uo_out.value)
            assert got32 == r32, "%s, %03x: {R3, R2} %02x, expected %02x" % (what, w, got32, r32)
        if ph == 2 and check:   # phase 3, clk high: the flags
            f = int(dut.uo_out.value) >> 4 & 3
            assert f == (m.z << 1) | m.c, "%s after %03x: Z C = %d %d, model %d %d" % (what, w, f >> 1, f & 1, m.z, m.c)
        if ph == 3:
            port = int(dut.uo_out.value) if check else p0
            assert port == p0, "%s after %03x: %s %02x, model %02x" % (what, w, "SP" if p0 is m.sp and m.spw(w) else "{R1, R0}", port, p0)
        dut.clk.value = 0
    await Timer(1, unit="ns")
    return v >> 4, port, r32


INIT = assemble("LDI 0\n ST R0\n ST R1\n ST R2\n ST R3\n ADI 0")   # every register, C and Z


async def start(dut):
    """Reset, then the instructions that give every flop a value (on this chip reset clears them too; the gf180mcu and sky130 chips clear the PC, the phase and the JMP state only, and the sequence keeps the bench the same for all three)."""
    await init_flops(dut)               # gate level: the netlist's power-up values
    await reset(dut)
    m = Model()
    for i, w in enumerate(INIT):
        await word(dut, m, w, "init %d" % i, check=False)
    return m


async def restart(dut):
    """Every register and flag given a value, then reset: the PC at 0 and everything known, so every word can be checked."""
    m = await start(dut)
    await reset(dut)
    m.reset()
    return m


@cocotb.test()
async def test_random(dut):
    rng = random.Random(1)
    steps = int(os.environ.get("STEPS", "30000"))
    m = await start(dut)
    seen = set(); jumps = [0, 0]
    for i in range(steps):
        if m.pend:
            w = rng.randrange(4096); jumps[m.jt] += 1
        else:
            r = rng.random()
            # mostly ALU instructions, so that the state gets around; every instruction and operand occurs
            w = rng.randrange(256) if r < 0.5 else rng.randrange(0xA0)
            seen.add(w)
        await word(dut, m, w, "word %d" % i)
        if rng.random() < 0.002:
            await reset(dut)
            m.reset()
    assert len(seen) == 256, "only %d of 256 instructions were tried" % len(seen)
    dut._log.info("%d random words, all 256 instructions, %d jumps taken and %d not: PC, flags, A and {R1, R0} equal to the model", steps, jumps[1], jumps[0])


@cocotb.test()
async def test_fibonacci(dut):
    with open(os.path.join(HERE, "fib.asm")) as f:
        rom = assemble(f.read())
    m = await restart(dut)
    for i in range(3000):
        pc = m.pc
        await word(dut, m, rom[pc], "fib word %d" % i)
        if m.pc == pc:
            break
    else:
        assert False, "no HALT"
    assert m.port == 233, "halted with %d in {R1, R0}" % m.port
    dut._log.info("halted after %d words with %d in {R1, R0}", i + 1, m.port)


@cocotb.test()
async def test_memory(dut):
    """mem.asm: STM, LDM and OUT.  The host's memory and ports are filled from the pins, not from the model."""
    with open(os.path.join(HERE, "mem.asm")) as f:
        host = Host(assemble(f.read()))
    m = await restart(dut)
    for i in range(3000):
        pc, pend = m.pc, m.pend
        ui = host.present(pc, pend, m.a)
        a, port, port2 = await word(dut, m, ui, "mem word %d" % i)
        host.took(ui, pend, a, port, port2)
        if m.pc == pc:
            break
    else:
        assert False, "no HALT"
    want = [(3 + 5 * k) & 15 for k in range(32)]
    assert host.mem[:32] == want, "memory %s" % host.mem[:32]
    total = host.out[0] | (host.out[1] << 4)
    assert total == sum(want) & 255, "sum on the output ports %d, expected %d" % (total, sum(want) & 255)
    dut._log.info("halted after %d words: 32 nibbles stored and read back, sum %d on output ports 0 and 1", i + 1, total)


@cocotb.test()
async def test_call(dut):
    """call.asm: CALL and RET (the host's stack), JPX, and STN (a store through {R3, R2})."""
    with open(os.path.join(HERE, "call.asm")) as f:
        host = Host(assemble(f.read()))
    m = await restart(dut)
    a = 0
    for i in range(3000):
        pc, pend = m.pc, m.pend
        ui = host.present(pc, pend, a)              # the host works from what it read on the pins
        a, port, port2 = await word(dut, m, ui, "call word %d" % i)
        host.took(ui, pend, a, port, port2)
        if not pend and m.pc == pc:
            break
    else:
        assert False, "no HALT"
    want = [(1 + 3 * k) & 15 for k in range(16)]
    assert host.mem[:16] == want and host.mem[0x40:0x50] == want, "memory %s, %s" % (host.mem[:16], host.mem[0x40:0x50])
    assert host.out[0] == 5 and not host.stack, "output port 0 = %d, %d return addresses left" % (host.out[0], len(host.stack))
    dut._log.info("halted after %d words: 16 cells filled through a subroutine two calls deep, copied through {R3, R2}, and the computed jump taken", i + 1)


@cocotb.test()
async def test_pointer(dut):
    """ptr.asm: INCP walks {R1, R0} across the 16-cell rows and DECP counts the loop in {R3, R2}."""
    with open(os.path.join(HERE, "ptr.asm")) as f:
        host = Host(assemble(f.read()))
    m = await restart(dut)
    for i in range(3000):
        pc, pend = m.pc, m.pend
        ui = host.present(pc, pend, m.a)
        a, port, port2 = await word(dut, m, ui, "ptr word %d" % i)
        host.took(ui, pend, a, port, port2)
        if not pend and m.pc == pc:
            break
    else:
        assert False, "no HALT"
    want = [((k & 15) + (k >> 4)) & 15 if 0x0A <= k < 0x32 else 0 for k in range(256)]
    assert host.mem == want, "memory %s" % host.mem[:0x40]
    assert port == 0x32 and m.port2 == 0, "pointer %02x, count %02x" % (port, m.port2)
    assert host.out[4] == 0xA and host.out[5] == 0x5, "output ports 4 and 5: %x %x" % (host.out[4], host.out[5])
    dut._log.info("halted after %d words: 40 cells from 0x0A written through a pointer stepped by INCP, counted by DECP", i + 1)


async def program(dut, name, limit=3000):
    """Run test/<name>.asm with the bench as the host, from the pins, to its HALT.  -> (words, model, host)"""
    with open(os.path.join(HERE, name + ".asm")) as f:
        host = Host(assemble(f.read()))
    m = await restart(dut)
    a = 0
    for i in range(limit):
        pc, pend = m.pc, m.pend
        ui = host.present(pc, pend, a)
        a, port, port2 = await word(dut, m, ui, "%s word %d" % (name, i))
        host.took(ui, pend, a, port, port2)
        if not pend and m.pc == pc:
            return i + 1, m, host
    assert False, "%s: no HALT in %d words" % (name, limit)


@cocotb.test()
async def test_stack(dut):
    """stack.asm: LDSP, PUSH, POP, STSP; a subroutine that saves A and R2 on the stack.  The host stores at the SP
    the chip shows after a PUSH and gives mem[SP] to IN 14 from the SP it saw last; INSP then steps it."""
    n, m, host = await program(dut, "stack")
    assert host.mem[0x7C:0x80] == [4, 3, 5, 9], "stack memory %s" % host.mem[0x7C:0x80]
    assert host.out[:8] == [0xC, 0x7, 0xA, 0x0, 0x8, 0x9, 0x5, 0xE], "output ports %s" % host.out[:8]
    assert m.sp == 0x80 and host.sp == 0x80, "SP %02x, the host's %02x" % (m.sp, host.sp)
    dut._log.info("halted after %d words: four nibbles pushed from SP = 0x80 and popped back (sum 10), A and R2 saved and restored around a subroutine", n)


@cocotb.test()
async def test_mul(dut):
    """mul.asm: MULS.  13 x 11, 7 x 9 + 6, 0xB7 x 0xD nibble by nibble, and the high nibble of every 4 x 4 product."""
    n, m, host = await program(dut, "mul", 6000)
    want = [(a * b) >> 4 for a in range(16) for b in range(16)]
    assert host.mem == want, "products %s" % host.mem
    assert host.out[:7] == [0xF, 0x8, 0x5, 0x4, 0xB, 0x4, 0x9], "output ports %s" % host.out
    dut._log.info("halted after %d words: 13 x 11 = 0x8F, 7 x 9 + 6 = 0x45, 0xB7 x 0xD = 0x94B, and 256 products' high nibbles in the memory", n)


@cocotb.test()
async def test_div(dut):
    """div.asm: DIVS.  13 / 4, 199 / 9 in eight steps, and every 4 / 4 quotient (by zero: 0xF)."""
    n, m, host = await program(dut, "div", 6000)
    want = [(a // b if b else 15) for a in range(16) for b in range(16)]
    assert host.mem == want, "quotients %s" % host.mem
    assert host.out[:5] == [3, 1, 6, 1, 1], "output ports %s" % host.out
    dut._log.info("halted after %d words: 13 / 4 = 3 r 1, 199 / 9 = 22 r 1, and 256 quotients in the memory", n)
