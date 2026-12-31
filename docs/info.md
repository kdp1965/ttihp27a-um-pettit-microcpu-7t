## How it works

![](block_diagram.png)

MicroCPU is a bit-serial 4-bit accumulator CPU that fits in an IHP sg13cmos5l 'micro' tile (the design is on gf180mcu too, in ttgf26e, and on sky130, in ttsky26e; this one has the gf180mcu chip's two extra instructions `INCP` and `DECP`, and of its own a stack pointer with `PUSH`, `INSP`, `LDSP` and `STSP`, and the multiply and divide steps `MULS` and `DIVS`). A micro
tile has only a clock, a reset, eight inputs and eight outputs, so the program is kept outside
the chip: a host (the RP2040 on the demo board) reads the program counter from `uo_out` and
presents the word at that address on `ui_in`.

The CPU has a 4-bit accumulator A, four 4-bit registers R0 to R3, an 8-bit stack pointer SP,
a carry flag C, a zero flag Z and a 12-bit program counter (PC), a 4096-word address space.
The host also keeps the data memory, the input and output ports and the subroutine return
addresses: it sees every register, and R1 and R0 together are the 8-bit address into that
memory, as SP is for the stack.

An instruction takes four clocks and works on one bit per clock, least significant bit first.
Every register rotates one bit per clock and the PC three, so after four clocks they are back
in place. Because nothing ever has to hold still, no flip-flop needs a hold multiplexer, and
the ALU is one bit wide; that is what makes it fit. A 2-bit phase counter numbers the four
clocks 0 to 3; it is 0 after reset.

Reset clears everything: the PC, the phase, the jump state, A, R0 to R3, SP, C and Z. (The gf180mcu
and sky130 MicroCPUs clear only the first three, so a program meant for all three sets the
registers it uses; here every flop is on the asynchronous reset because this library's flops
all have a reset pin, and a tied one would cost a cell each.)

### What the host sees

`uo_out` shows different things through an instruction. Together these five are the whole
state of the CPU:

| When                                  | `uo_out`                                            |
|---------------------------------------|-----------------------------------------------------|
| Phase 1 (the second clock), `clk` high | R3 in `[7:4]`, R2 in `[3:0]`, as they were before this instruction. If the instruction writes one of them (ST, INC, DEC, or INCP and DECP of R3:R2, which write both), that register's bit 0 is already the new one |
| Phase 3 (the last clock), `clk` high  | `[4]` = C and `[5]` = Z as they will be after this instruction |
| Phase 3, `clk` low                    | `[3:0]` = PC[11:8] of the next instruction, `[7:4]` = A as it will be after this one |
| Phase 0, `clk` high                   | R1 in `[7:4]`, R0 in `[3:0]`; after `INSP`, `PUSH` and `LDSP`, the instructions that write SP, SP as it is after them (`ui_in` still holds the instruction then, and it is what selects) |
| Phase 0, `clk` low                    | PC[7:0]                                             |

At other times `uo_out` shows the registers and the PC part-way through their rotation.

### Instructions

An instruction is a 4-bit opcode in `ui_in[7:4]` and a 4-bit operand `n` in `ui_in[3:0]`. For
the register instructions the operand is a 2-bit function and a 2-bit register number `rr`.

| Opcode | n      | Instruction | Operation                    | Flags |
|--------|--------|-------------|------------------------------|-------|
| 0      | n      | LDI n       | A = n                        | Z     |
| 1      | n      | ADI n       | A = A + n                    | Z C   |
| 2      | n      | ANI n       | A = A & n                    | Z     |
| 3      | n      | ORI n       | A = A \| n                   | Z     |
| 4      | n      | XRI n       | A = A ^ n                    | Z     |
| 5      | n      | CPI n       | compare A with n             | Z C   |
| 6      | 00rr   | ADD r       | A = A + r                    | Z C   |
| 6      | 01rr   | ADC r       | A = A + r + C                | Z C   |
| 6      | 10rr   | SUB r       | A = A - r                    | Z C   |
| 6      | 11rr   | SBC r       | A = A - r - (not C)          | Z C   |
| 7      | 00rr   | AND r       | A = A & r                    | Z     |
| 7      | 01rr   | OR r        | A = A \| r                   | Z     |
| 7      | 10rr   | XOR r       | A = A ^ r                    | Z     |
| 7      | 11rr   | CMP r       | compare A with r             | Z C   |
| 8      | 00rr   | LD r        | A = r                        | Z     |
| 8      | 01rr   | ST r        | r = A                        |       |
| 8      | 10rr   | INC r       | r = r + 1                    | Z     |
| 8      | 11rr   | DEC r       | r = r - 1                    | Z     |
| 9      | 0000   | SHR         | A = A >> 1                   | Z C   |
| 9      | 0001   | RRC         | A = A >> 1, C into bit 3     | Z C   |
| 9      | 0010   | SHL         | A = A << 1                   | Z C   |
| 9      | 0011   | RLC         | A = A << 1, C into bit 0     | Z C   |
| 9      | 4 + p  | OUT p       | output port p = A (p = 0 to 7) |     |
| 9      | 1100   | INSP        | SP = SP + 1                  |       |
| 9      | 1101   | PUSH        | SP = SP - 1, memory[SP] = A  |       |
| 9      | 1110   | STN         | memory[R3:R2] = A            |       |
| 9      | 1111   | STM         | memory[R1:R0] = A            |       |
| A      | n      | BR n        | PC[3:0] = n                  |       |
| B      | n      | BZ n        | the same if Z is set         |       |
| C      | n      | BNZ n       | the same if Z is clear       |       |
| D      | n      | BC n        | the same if C is set         |       |
| E      | p      | IN p        | A = input port p (p = 0 to 13) | Z   |
| E      | 1110   | IN 14       | A = memory[SP], the top of the stack | Z |
| E      | 1111   | LDM         | A = memory[R1:R0]            | Z     |
| F      | 0 to 4 | JMP, JZ, JNZ, JC, JNC | PC = the next word, on a condition |  |
| F      | 0101   | CALL        | the same, and the host keeps the return address |  |
| F      | 0110   | RET         | PC = the address the host kept last |  |
| F      | 0111   | JPX         | PC = A:R1:R0                 |       |
| F      | 1000   | INCP R0     | R1:R0 = R1:R0 + 1 (8 bits)   | Z     |
| F      | 1010   | INCP R2     | R3:R2 = R3:R2 + 1 (8 bits)   | Z     |
| F      | 1100   | DECP R0     | R1:R0 = R1:R0 - 1 (8 bits)   | Z     |
| F      | 1110   | DECP R2     | R3:R2 = R3:R2 - 1 (8 bits)   | Z     |
| F      | 1001   | LDSP        | SP = R1:R0                   |       |
| F      | 1011   | STSP        | R1:R0 = SP                   |       |
| F      | 1101   | MULS        | one step of R3:A = R2 x A + R3 | C   |
| F      | 1111   | DIVS        | one step of A = A / R2, R3 the remainder |  |

`INCP` and `DECP` step a register pair as one 8-bit number, R1:R0 or R3:R2 (named by its low
register). They are one word, not two like the jumps that share opcode F. Their Z is set when
all 8 bits are zero, so `DECP` and `BNZ` make a loop of up to 256 passes; they leave A and C
alone. The sky130 MicroCPU does not have these two instructions: there the codes F8 to FF are
jumps. The gf180mcu one has them, but not the stack pointer or the arithmetic steps below,
whose codes are `INC` and `DEC` of one register (F9, FB, FD, FF) and `OUT 8` and `OUT 9` (9C,
9D) there. Every other instruction is the same in all three, so a program without them runs on
any, and a host has to know which chip it drives to know whether an address word follows a
code F8 to FF, and what 9C, 9D and `IN 14` mean.

### The stack

SP is an 8-bit pointer into the same 256 nibbles as R1:R0, for a full descending stack: SP is
the address of the last nibble pushed. `PUSH` takes SP down by one in the chip and the host
stores A there; `IN 14` is the top of the stack, which the host reads from memory at SP like
`LDM` does at R1:R0; `INSP` takes SP up by one. So `POP` is two words, `IN 14` then `INSP`
(the assembler writes them for the mnemonic): the chip cannot tell an `IN` that is a pop from
any other, because the host fills the operand with the data, so SP steps up in a word of its
own. `LDSP` sets SP from R1:R0 and `STSP` reads it back there. After reset SP is 0, so the
first `PUSH` goes to 0xFF: the stack grows down from the top of the memory unless a program
sets SP first. The host never computes SP: the chip shows it, in the place of R1:R0, on the
first clock after every instruction that changes it (`INSP`, `PUSH`, `LDSP`), and the host
keeps what it saw last. None of these touch A, Z or C except `IN 14`, which sets Z like any
`IN`. The subroutine return addresses are not on this stack: `CALL` and `RET` are the host's.

### Multiply and divide steps

`MULS` is one step of a shift-and-add multiplication of R2 by A, the product collecting in
R3:A: R3 takes R3 + R2 if A's bit 0 is set, then R3:A shifts right by one, the sum's carry
into R3's top and the sum's bit 0 into A's top, A's bit 0 consumed. Four `MULS` from R3 = 0
leave R2 x A in R3:A; from any R3 they leave R2 x A + R3, which is how a wider number is
multiplied nibble by nibble, the carry riding in R3. C ends as A's new top bit; Z is left alone.

`DIVS` is one step of a restoring division: R3:A shifts left by one, and if the shifted R3
(five bits, the top one carried out) is at least R2 then R2 is subtracted from it and A's new
bit 0 is 1. Four `DIVS` from R3 = 0 (R3 has to be below R2 to begin with) leave A / R2 in A
and the remainder in R3; eight, with the dividend's low nibble put into A after the first four,
divide an 8-bit number (`test/div.asm`). A divisor of 0 gives a quotient of 0xF. Z and C are
left alone.

C is the carry out of an addition and the bit shifted out by a shift. After a subtraction or
a compare it is set when there was no borrow, so `CPI n` then `BC` branches when A >= n.

### Memory and ports

The data memory and the ports belong to the host, which is what lets them fit: the chip only
has to show the host an address and a value.

- `IN p`, `IN 14` and `LDM` load A from `ui_in[3:0]` like `LDI`. When the host sees one of
  them in the program it puts the value there: input port `p`, or the memory nibble at
  address SP or R1:R0.
- `OUT p`, `STM`, `STN` and `PUSH` do nothing in the chip but, for `PUSH`, step SP. The host,
  which reads the registers from `uo_out`, takes A as output port `p`, or stores it at address
  R1:R0, R3:R2, or the SP the chip now shows.

R1:R0 is therefore a pointer into 256 nibbles of read-write memory, and R3:R2 a second one
for stores, which makes a copy loop `LDM`, `STN` and two `INCP`s; `INCP` and `DECP` walk them
across all 256, `INC` and `DEC` within a row of 16. SP is a third pointer, stepped by `PUSH`
and `INSP`, into the same memory.
A host can offer more than 256 by using an output port as a bank select.

### Branches and jumps

The branches BR, BZ, BNZ and BC go to word `n` of the 16-word page they are in. A branch to
itself is a halt.

`JMP` reaches anywhere. It is two words: the second is a 12-bit address, which the host
presents three bits per clock on `ui_in[2:0]`, bits 2:0 first. The operand of `JMP` is a
condition: 0 always, 1 if Z is set, 2 if Z is clear, 3 if C is set, 4 if C is clear (the
assembler's JMP, JZ, JNZ, JC and JNC). The address word is consumed whether or not the jump
is taken.

Conditions 5, 6 and 7 are always taken too. To the chip they are plain jumps; because the
host supplies the address, it can give them a meaning:

- `CALL`: the host presents the address in the program, and keeps the address of the word
  after it.
- `RET`: the host presents the address it kept last. Calls nest as deep as the host allows.
- `JPX`: the host presents A:R1:R0, a computed jump for tables.

`tools/microcpu.py` in the repository is an assembler and a reference model of the CPU.

## How to test

Reset the chip with `clk` low. Then, for each word of the program:

1. Read PC[7:0] from `uo_out` (`clk` is low, phase 0). After reset PC[11:8] is 0; from then
   on it was read in step 3 of the word before.
2. Look up the word at that address. For an instruction, put its 8 bits on `ui_in` and give
   four clocks. For the address after a `JMP` (opcode F with `ui_in[3]` low), give four clocks with bits 2:0, 5:3, 8:6 and
   11:9 on `ui_in[2:0]` in turn.
3. After the third rising edge, while `clk` is high, the flags can be read from `uo_out`.
   Then, with `clk` low before the fourth rising edge, read the next PC[11:8] and A.
4. After the fourth rising edge, while `clk` is high, read R1 and R0 from `uo_out`; if the
   instruction was `INSP`, `PUSH` or `LDSP`, that byte is SP instead: keep it.
5. If the instruction was `OUT p`, `STM`, `STN` or `PUSH`, act on it with the registers just
   read. R3 and R2, for `STN`, are read after the first rising edge, while `clk` is high.

For `IN p`, `IN 14` or `LDM` in step 2, replace the low four bits of the instruction with the
value (for `IN 14`, the memory nibble at the SP kept last). For the address after `RET` or
`JPX`, present the kept address or A:R1:R0.

`test/fib.asm` computes the 8-bit Fibonacci numbers in R1:R0 and halts with 233.
`test/mem.asm` fills 32 nibbles of memory, reads them back, and puts their sum on output
ports 0 and 1. `test/ptr.asm` writes 40 nibbles through a pointer stepped by `INCP`, counted
by `DECP`. `test/call.asm` calls subroutines two deep, copies memory through the second
pointer and takes a computed jump. `test/stack.asm` pushes and pops through a stack set at
0x80 and saves A and R2 around a subroutine; `test/mul.asm` and `test/div.asm` put every
4 x 4 product's high nibble and every 4 / 4 quotient into the memory and 8-bit products and
quotients on the ports. The cocotb bench in `test/` is such a host: it runs those programs
and 30000 random words, and checks the PC, the flags and every register against the
reference model after every word.
`tools/microcpu.py` has the same host as a Python class. `host/microcpu_host.py` is the host for
the demo board's RP2 in MicroPython, with the four clocks of a word done by one PIO state
machine; `host/fpga_test.py` runs the same tests with it on the FPGA breakout or the chip.

## External hardware

A host for the program, the data memory and the ports: the RP2040 on the Tiny Tapeout demo
board.
