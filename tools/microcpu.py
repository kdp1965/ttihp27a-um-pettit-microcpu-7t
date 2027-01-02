#!/usr/bin/env python3
# SPDX-FileCopyrightText: © 2026 Ken Pettit
# SPDX-License-Identifier: Apache-2.0
"""MicroCPU assembler and reference model.

    microcpu.py prog.asm            assemble and list
    microcpu.py prog.asm -r 200     ... and run 200 words, printing R1:R0 and the output ports when they change
    microcpu.py --gf prog.asm       for the gf180mcu MicroCPU (ttgf26e): reset leaves the registers alone
    microcpu.py --sky prog.asm      for the sky130 MicroCPU (ttsky26e), which has no INCP and DECP

Three chips, three instruction sets.  The gf180mcu MicroCPU (ttgf26e, "gf")
has two instructions the sky130 one (ttsky26e, "sky") does not: INCP and
DECP, on codes that are jumps in the sky130 chip.  The IHP sg13cmos5l one
(ttihp27a, "ihp", the default here) has those and a stack pointer with PUSH,
INSP, LDSP and STSP, and the arithmetic steps MULS and DIVS, on codes that
are INC / DEC of one register (F9 FB FD FF) and OUT 8 and 9 (9C 9D) in the
gf180mcu chip.  Everything else is the same, so a program without them
runs on all three.  Reset differs: on the IHP chip it clears every register,
SP and the flags, on the other two only the PC, the phase and the jump
state.  assemble(), Model, Host and run() take the variant.

Source: one instruction a line, `label:`, `; comment`, `NAME = number` for a
constant.  Operands are numbers (0x.., 0b.., decimal), R0..R3, a label or a constant.

  - BR BZ BNZ BC label: the label must be in the same 16-word page.
    `.page` pads with HALT to the next page.  HALT is a branch to itself.
  - JMP JZ JNZ JC JNC label: two words, the second the 12-bit address.
  - CALL label, RET, JPX: jumps too (two words).  The host keeps the return
    addresses; JPX goes to the address {A, R1, R0}.
  - IN p (p = 0..14): A = input port p.  OUT p (p = 0..9): output port p = A.
  - INCP R0, DECP R0 (gf only): {R1, R0} + 1, - 1 as one 8-bit number; INCP R2,
    DECP R2: {R3, R2}.  One word.  Z tells whether all 8 bits are zero; A and C
    are left alone.
  - LDM: A = mem[{R1, R0}].  STM: mem[{R1, R0}] = A.  STN: mem[{R3, R2}] = A.
    The memory and the ports
    are the host's (class Host); the chip only ever sees A = ui_in[3:0], and
    does nothing for OUT, STM and STN.
  - PUSH (ihp): SP = SP - 1, mem[SP] = A.  INSP: SP = SP + 1.  POP is two words,
    IN 14 (the host gives mem[SP], the top of the stack) then INSP.  A full
    descending stack; SP is 0 after reset, so the first PUSH goes to 0xFF.  The
    chip steps SP and shows it to the host after PUSH, INSP and LDSP, in the
    place of {R1, R0}; the host (class Host) keeps what it saw last.
    LDSP: SP = {R1, R0}.  STSP: {R1, R0} = SP.  OUT 8 and 9 are gone to the steps.
  - MULS (ihp): {C', R3} = R3 + (A[0] ? R2 : 0); {R3, A} = {C', R3, A} >> 1; C = A[3].
    Four from R3 = 0 leave R2 * A in {R3, A}; from any R3, R2 * A + R3.
  - DIVS (ihp): {R3, A} <<= 1; if that R3 (5 bits) >= R2: R3 -= R2 and A[0] = 1.
    Four from R3 = 0 (R3 < R2 to begin with) leave A / R2 in A, the remainder in R3.

The ROM is a list of 12-bit words: an instruction is the low 8 bits, the word
after a jump is an address.
"""
import re
import sys

IMM = {"LDI": 0, "ADI": 1, "ANI": 2, "ORI": 3, "XRI": 4, "CPI": 5, "IN": 14}
REG = {"ADD": (6, 0), "ADC": (6, 1), "SUB": (6, 2), "SBC": (6, 3), "AND": (7, 0), "OR": (7, 1), "XOR": (7, 2), "CMP": (7, 3),
       "LD": (8, 0), "ST": (8, 1), "INC": (8, 2), "DEC": (8, 3)}
SHF = {"SHR": 0, "RRC": 1, "SHL": 2, "RLC": 3}
BRA = {"BR": 10, "BZ": 11, "BNZ": 12, "BC": 13}
PAIR = {"INCP": 0xF8, "DECP": 0xFC}          # + 2 for the pair {R3, R2}; not in the sky130 chip
IHP = {"INSP": 0x9C, "PUSH": 0x9D, "LDSP": 0xF9, "STSP": 0xFB, "MULS": 0xFD, "DIVS": 0xFF}   # the IHP chip only
POP = [0xEE, 0x9C]                           # IN 14 (the host: mem[SP]) then INSP
VARIANTS = ("ihp", "gf", "sky")
JMP = {"JMP": 0, "JZ": 1, "JNZ": 2, "JC": 3, "JNC": 4, "CALL": 5, "RET": 6, "JPX": 7}


def assemble(text, variant="ihp"):
    """-> list of 12-bit words (the ROM, from address 0).  variant: "ihp", "gf" or "sky" (no INCP, DECP)."""
    assert variant in VARIANTS
    lines = []; labels = {}; pc = 0           # lines: (address, source)
    for raw in text.splitlines():
        s = raw.split(";")[0].strip()
        while True:
            m = re.match(r"(\w+):\s*(.*)", s)
            if not m: break
            labels[m.group(1)] = pc; s = m.group(2)
        m = re.fullmatch(r"(\w+)\s*=\s*(\S+)", s)
        if m: labels[m.group(1)] = int(m.group(2), 0); continue       # NAME = number: a constant
        if s == ".page":
            while pc % 16: lines.append((pc, "HALT")); pc += 1
            continue
        if s: lines.append((pc, s)); pc += 2 if s.split()[0].upper() in JMP or s.split()[0].upper() == "POP" else 1

    rom = []
    for pc, s in lines:
        p = s.replace(",", " ").split(); mn = p[0].upper(); arg = p[1] if len(p) > 1 else "0"
        def num(t):
            m = re.fullmatch(r"(lo|mid|hi)\((\w+)\)", t)
            if m: return (labels[m.group(2)] >> {"lo": 0, "mid": 4, "hi": 8}[m.group(1)]) & 15
            return labels[t] if t in labels else int(t, 0)
        if mn == "IN" and not 0 <= num(arg) <= 14: raise ValueError("0x%03x: IN port 0..14: %s" % (pc, s))
        if mn in IHP or mn == "POP":
            if variant != "ihp": raise ValueError("0x%03x: %s is only in the IHP MicroCPU: %s" % (pc, mn, s))
            rom += POP if mn == "POP" else [IHP[mn]]
        elif mn in IMM: rom.append((IMM[mn] << 4) | (num(arg) & 15))
        elif mn in REG: rom.append((REG[mn][0] << 4) | (REG[mn][1] * 4 + int(arg.upper().lstrip("R"))))
        elif mn in SHF: rom.append(0x90 | SHF[mn])
        elif mn == "OUT":
            if not 0 <= num(arg) <= (7 if variant == "ihp" else 9): raise ValueError("0x%03x: OUT port 0..%d: %s" % (pc, 7 if variant == "ihp" else 9, s))
            rom.append(0x94 + num(arg))
        elif mn in PAIR:
            if variant == "sky": raise ValueError("0x%03x: %s is not in the sky130 MicroCPU: %s" % (pc, mn, s))
            low = arg.upper() if len(p) > 1 else "R0"
            if low not in ("R0", "R2"): raise ValueError("0x%03x: %s R0 (the pair R1:R0) or R2 (R3:R2): %s" % (pc, mn, s))
            rom.append(PAIR[mn] | (2 if low == "R2" else 0))
        elif mn == "STM": rom.append(0x9F)
        elif mn == "STN": rom.append(0x9E)
        elif mn == "LDM": rom.append(0xEF)
        elif mn in BRA:
            t = labels[arg] if arg in labels else (pc & 0xFF0) | int(arg, 0)
            if t >> 4 != pc >> 4: raise ValueError("0x%03x: branch to 0x%03x, in another page: %s" % (pc, t, s))
            rom.append((BRA[mn] << 4) | (t & 15))
        elif mn in JMP: rom += [0xF0 | JMP[mn], num(arg) & 0xFFF]
        elif mn == "HALT": rom.append(0xA0 | (pc & 15))
        elif mn == "NOP": rom.append(0x30)       # ORI 0 (it does set Z from A)
        else: raise ValueError("0x%03x: %s" % (pc, s))
    return rom


class Model:
    """One step() per word (four clocks).  For an instruction the argument is ui_in; for a JMP's address word, the address."""

    def __init__(self, variant="ihp"):
        assert variant in VARIANTS
        self.gf = variant != "sky"; self.ihp = variant == "ihp"; self.pc = 0; self.a = 0; self.r = [0, 0, 0, 0]; self.sp = 0; self.c = 0; self.z = 0; self.pend = 0; self.jt = 0

    def reset(self):
        """The chip's reset: the PC and the jump state; on the IHP chip every register, SP and the flags too."""
        self.pc = 0; self.pend = 0
        if self.ihp: self.a = 0; self.r = [0, 0, 0, 0]; self.sp = 0; self.c = 0; self.z = 0; self.jt = 0

    def spw(self, w):
        """Whether the instruction word w writes SP: the pins then show SP after it, in the place of {R1, R0}."""
        return self.ihp and (w & 0xFF) in (0x9C, 0x9D, 0xF9)

    def r32_shown(self, w, old):
        """{R3, R2} as the pins show them on the second clock of the instruction word w (after step()): as before it
        (old, the registers before), but bit 0 of a register the instruction writes is already the new bit (ST, INC,
        DEC; INCP R2 and DECP R2 write both; MULS writes R3), and after DIVS, which writes R3 whole on the first
        clock, R3 is all new."""
        w &= 0xFF
        if self.ihp and w == 0xFF: return (self.r[3] << 4) | old[2]
        wr = (w & 3,) if (w >> 4) == 8 and (w & 0xC) else (2, 3) if (w & 0xFB) == 0xFA else \
             (3,) if (w == 0xFD and self.ihp) or ((w & 0xF3) == 0xF3 and not self.ihp) else ()     # (gf: FB FF are INC / DEC R3)
        r32 = [(old[k] & 0xE) | (self.r[k] & 1) if k in wr else old[k] for k in (2, 3)]
        return (r32[1] << 4) | r32[0]

    @property
    def port(self): return (self.r[1] << 4) | self.r[0]

    @property
    def port2(self): return (self.r[3] << 4) | self.r[2]

    def step(self, w):
        nxt = (self.pc + 1) & 0xFFF
        if self.pend:
            self.pc = (w & 0xFFF) if self.jt else nxt; self.pend = 0; return
        op, n = (w >> 4) & 15, w & 15; k = n & 3; f = n >> 2; a = self.a; rv = self.r[k]; c = self.c
        res = None; cn = None
        add = lambda x, y, ci: ((x + y + ci) & 15, (x + y + ci) >> 4)
        if op in (0, 14): res = n
        elif op == 1: res, cn = add(a, n, 0)
        elif op == 2: res = a & n
        elif op == 3: res = a | n
        elif op == 4: res = a ^ n
        elif op == 5: res, cn = add(a, n ^ 15, 1)
        elif op == 6: res, cn = add(a, rv if f < 2 else rv ^ 15, (0, c, 1, c)[f])
        elif op == 7:
            if f == 3: res, cn = add(a, rv ^ 15, 1)
            else: res = (a & rv, a | rv, a ^ rv)[f]
        elif op == 8:
            if f == 0: res = rv
            elif f == 1: self.r[k] = a
            else: res = (rv + (1 if f == 2 else 15)) & 15; self.r[k] = res
        elif op == 9:
            if n in (12, 13) and self.ihp: self.sp = (self.sp + (-1 if n & 1 else 1)) & 255   # PUSH (the host stores A at the new SP), INSP
            elif n >= 4: pass                    # OUT, STN, STM: the host's
            elif n & 2: res, cn = add(a, a, c if n & 1 else 0)
            else: res = (a >> 1) | ((c << 3) if n & 1 else 0); cn = a & 1
        else:
            cond = lambda i: bool((1, self.z, not self.z, self.c, not self.c, 1, 1, 1)[i])
            if op == 15 and n & 9 == 9 and self.ihp:     # the IHP chip's F9 FB FD FF
                if n == 9: self.sp = self.port                               # LDSP
                elif n == 11: self.r[0] = self.sp & 15; self.r[1] = self.sp >> 4   # STSP
                elif n == 13:                                                # MULS: one shift-and-add step
                    t = self.r[3] + (self.r[2] if a & 1 else 0)
                    self.r[3] = ((t >> 4) << 3) | ((t & 15) >> 1); self.a = ((t & 1) << 3) | (a >> 1); self.c = t & 1
                else:                                                        # DIVS: one restoring step
                    t = (self.r[3] << 1) | (a >> 3); q = int(t >= self.r[2])
                    self.r[3] = (t - self.r[2]) & 15 if q else t & 15; self.a = ((a << 1) & 15) | q
            elif op == 15 and n & 8 and self.gf:   # INCP, DECP (n = 1drr, rr the pair's low register): a pair as one 8-bit number
                step = 15 if n & 4 else 1; h = 3 if n & 2 else 1
                hi = (self.r[h] + step * (self.r[h - 1] == (0 if n & 4 else 15))) & 15     # the high register takes the carry
                low = (rv + step) & 15
                if not k & 1: self.r[h] = hi
                self.r[k] = low                  # (an odd rr, not for programs: only that register steps)
                self.z = int(low == 0 and hi == 0)
            elif op == 15: self.jt = int(cond(n & 7)); self.pend = 1
            elif cond(op - 10): nxt = (self.pc & 0xFF0) | n
        if res is not None:
            self.z = int(res == 0)
            if not (op == 5 or (op == 7 and f == 3) or (op == 8 and f >= 2)): self.a = res
        if cn is not None: self.c = cn
        self.pc = nxt


class Host:
    """What sits on the other side of the pins: the ROM, 256 nibbles of memory, input and output ports, the return
    addresses.  It works from what the pins show: A after every instruction, {R1, R0} (or, after PUSH, INSP and
    LDSP on the IHP chip, SP) on the first clock after it, {R3, R2} on the second clock of it."""

    def __init__(self, rom, inputs=None, variant="ihp"):
        self.rom = rom; self.mem = [0] * 256; self.out = [0] * 10; self.inputs = inputs or (lambda p: 0)
        self.ihp = variant == "ihp"; self.stack = []; self.last = 0
        self.port = 0; self.sp = 0                  # {R1, R0} and SP as last seen on the pins (0 after reset)

    def present(self, pc, pend, a):
        """What to put on ui_in for the word at pc (for a jump's address, the 12-bit address).  a: A as read from the pins."""
        w = self.rom[pc] if pc < len(self.rom) else 0xA0 | (pc & 15)
        if pend:
            if self.last == 0xF6: return self.stack.pop() if self.stack else 0     # RET
            if self.last == 0xF7: return (a << 8) | self.port                      # JPX
            return w
        w &= 0xFF
        if w >> 4 == 0xE:                                                          # IN, LDM, IN 14 = the top of the stack: the host fills in the nibble
            v = self.mem[self.port] if w & 15 == 15 else self.mem[self.sp] if w & 15 == 14 and self.ihp else self.inputs(w & 15)
            w = 0xE0 | (v & 15)
        if w == 0xF5: self.stack.append((pc + 2) & 0xFFF)                          # CALL
        self.last = w
        return w

    def took(self, ui, pend, a, p0, port2):
        """After the word: what the host does with what it read from the pins: A, the first clock's byte p0
        ({R1, R0}, or SP after an instruction that writes it) and {R3, R2}."""
        if pend: return
        if self.ihp and ui in (0x9C, 0x9D, 0xF9): self.sp = p0
        else: self.port = p0
        if ui >> 4 == 9 and ui & 15 >= 4:
            if ui & 15 == 15: self.mem[self.port] = a                             # STM
            elif ui & 15 == 14: self.mem[port2] = a                                # STN
            elif ui & 15 == 13 and self.ihp: self.mem[self.sp] = a                 # PUSH: at the SP the chip now shows
            elif ui & 15 == 12 and self.ihp: pass                                  # INSP: nothing for the host
            else: self.out[(ui & 15) - 4] = a


def run(rom, limit=10000000, inputs=None, variant="ihp"):
    """The model with its host, from reset until a branch to itself.  -> (words, model, host)"""
    m = Model(variant); h = Host(rom, inputs, variant)
    for count in range(1, limit + 1):
        pc, pend = m.pc, m.pend
        ui = h.present(pc, pend, m.a); m.step(ui); h.took(ui, pend, m.a, m.sp if m.spw(ui) else m.port, m.port2)
        if not pend and m.pc == pc: break
    return count, m, h


if __name__ == "__main__":
    variant = "sky" if "--sky" in sys.argv else "gf" if "--gf" in sys.argv else "ihp"
    rom = assemble(open([a for a in sys.argv[1:] if not a.startswith("-")][0]).read(), variant)
    for i, b in enumerate(rom): print("%03x: %03x" % (i, b))
    if "-r" in sys.argv:
        m = Model(variant); h = Host(rom, None, variant); last = None
        for i in range(int(sys.argv[sys.argv.index("-r") + 1])):
            pend = m.pend; ui = h.present(m.pc, pend, m.a); m.step(ui); h.took(ui, pend, m.a, m.sp if m.spw(ui) else m.port, m.port2)
            now = (m.port, tuple(h.out))
            if now != last: last = now; print("word %4d  pc %03x  R1:R0 %02x (%d)  out %s" % (i, m.pc, m.port, m.port, " ".join("%x" % v for v in h.out)))
        used = max([i for i, v in enumerate(h.mem) if v] + [0])
        print("mem:", " ".join("%x" % v for v in h.mem[:used + 1]))
