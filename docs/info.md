## How it works

MicroCPU is a 4-bit CPU with no memory of its own. A host, normally the microcontroller on the
Tiny Tapeout demo board, acts as its program memory, data memory and I/O ports. The CPU shows the
address of the next instruction on its outputs, and the host answers with that instruction on the
inputs. The CPU needs only eight inputs, eight outputs, a clock and a reset.

Arithmetic is bit-serial: the CPU works on one bit per clock, so every instruction takes four
clocks. This keeps the logic small enough for a slot about a quarter the size of a normal Tiny
Tapeout tile.

![MicroCPU block diagram](block_diagram.png)

| Register | Bits | Purpose |
| :----------- | :-------- | :------------------------------------------------------------ |
| A | 4 | Accumulator: one operand and the result of most instructions |
| R0 - R3 | 4 each | General registers. The pairs R1:R0 and R3:R2 also serve as 8-bit memory addresses |
| SP | 8 | Stack pointer |
| C | 1 | Carry flag |
| Z | 1 | Zero flag |
| PC | 12 | Program counter, for programs of up to 4096 words |

Reset clears all of them, so a program starts at address 0.

### A first program

This program adds 5 + 4 + 3 + 2 + 1 and sends the result, 15, to output port 0.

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

The assembler, `tools/microcpu.py`, turns each line into one 8-bit word. `HALT` is not a real
instruction; the assembler replaces it with a branch to itself.

### Instructions

The upper four bits of an instruction select the operation. The lower four are a number `n`, a
port `p`, or a function code that includes a register `r`. Codes below are in hexadecimal, and
`rr` is the register number in binary. The Flags column lists the flags an instruction changes.

**Arithmetic and logic**

| Code | Instruction | Operation | Flags |
| :-------- | :------------ | :-------------------------------- | :----- |
| 0n | `LDI n` | A = n | Z |
| 1n | `ADI n` | A = A + n | Z C |
| 2n | `ANI n` | A = A AND n | Z |
| 3n | `ORI n` | A = A OR n | Z |
| 4n | `XRI n` | A = A XOR n | Z |
| 5n | `CPI n` | Compare A with n | Z C |
| 6, 00rr | `ADD r` | A = A + r | Z C |
| 6, 01rr | `ADC r` | A = A + r + C | Z C |
| 6, 10rr | `SUB r` | A = A - r | Z C |
| 6, 11rr | `SBC r` | A = A - r - 1 + C | Z C |
| 7, 00rr | `AND r` | A = A AND r | Z |
| 7, 01rr | `OR r` | A = A OR r | Z |
| 7, 10rr | `XOR r` | A = A XOR r | Z |
| 7, 11rr | `CMP r` | Compare A with r | Z C |
| 90 | `SHR` | Shift A right, 0 into bit 3 | Z C |
| 91 | `RRC` | Shift A right, C into bit 3 | Z C |
| 92 | `SHL` | Shift A left, 0 into bit 0 | Z C |
| 93 | `RLC` | Shift A left, C into bit 0 | Z C |

After an addition, C is the carry out. After a shift, C is the bit shifted out. After a subtraction
or compare, C is 1 when there was no borrow, so `CPI n` followed by `BC` branches when A >= n.

**Registers**

| Code | Instruction | Operation | Flags |
| :-------- | :------------ | :-------------------------------- | :----- |
| 8, 00rr | `LD r` | A = r | Z |
| 8, 01rr | `ST r` | r = A | |
| 8, 10rr | `INC r` | r = r + 1 | Z |
| 8, 11rr | `DEC r` | r = r - 1 | Z |
| F8, FA | `INCP R0`, `INCP R2` | R1:R0 or R3:R2 plus 1, as 8 bits | Z |
| FC, FE | `DECP R0`, `DECP R2` | R1:R0 or R3:R2 minus 1, as 8 bits | Z |

After `INCP` and `DECP`, Z is 1 when all eight bits are zero.

**Memory and ports**

The data memory holds 256 nibbles (4-bit values).

| Code | Instruction | Operation | Flags |
| :-------- | :------------ | :-------------------------------- | :----- |
| EF | `LDM` | A = memory[R1:R0] | Z |
| 9F | `STM` | memory[R1:R0] = A | |
| 9E | `STN` | memory[R3:R2] = A | |
| Ep | `IN p` | A = input port p, 0 to 13 | Z |
| 94 + p | `OUT p` | Output port p = A, 0 to 7 | |

**Stack**

| Code | Instruction | Operation | Flags |
| :-------- | :------------ | :-------------------------------- | :----- |
| 9D | `PUSH` | SP = SP - 1, then memory[SP] = A | |
| EE | `IN 14` | A = memory[SP] | Z |
| 9C | `INSP` | SP = SP + 1 | |
| F9 | `LDSP` | SP = R1:R0 | |
| FB | `STSP` | R1:R0 = SP | |

The assembler accepts `POP` and writes it as `IN 14` followed by `INSP`. The stack shares the 256
nibbles of data memory and grows downward. SP is 0 after reset, so the first `PUSH` writes address
0xFF.

**Branches and jumps**

| Code | Instruction | Goes to the target when | Notes |
| :-------- | :------------ | :------------------------ | :-------------------------- |
| An | `BR n` | Always | Branches are one word |
| Bn | `BZ n` | Z = 1 | |
| Cn | `BNZ n` | Z = 0 | |
| Dn | `BC n` | C = 1 | |
| F0 | `JMP addr` | Always | Jumps are two words |
| F1 | `JZ addr` | Z = 1 | |
| F2 | `JNZ addr` | Z = 0 | |
| F3 | `JC addr` | C = 1 | |
| F4 | `JNC addr` | C = 0 | |
| F5 | `CALL addr` | Always | The host saves the return address |
| F6 | `RET` | Always | The host supplies the saved address |
| F7 | `JPX` | Always | The host supplies A:R1:R0 as the address |

A branch replaces only the lower four bits of the PC, so its target must be in the same group of 16
words, called a page. The assembler's `.page` directive moves to the start of the next page. A jump
is followed by a second word holding a 12-bit address, so it reaches the whole program.

**Multiply and divide**

| Code | Instruction | Operation | Flags |
| :-------- | :------------ | :-------------------------------- | :----- |
| FD | `MULS` | One step of a multiply by R2 | C |
| FF | `DIVS` | One step of a divide by R2 | |

Each operation takes four steps and uses R3 as well as A:

- **Multiply:** set R3 to 0, then run `MULS` four times. R3:A is then the 8-bit product A x R2. If
  R3 starts with another value, that value is added to the product.
- **Divide:** set R3 to 0, then run `DIVS` four times. A is then the quotient A / R2, and R3 is the
  remainder. Dividing by 0 gives a quotient of 15.

The programs `test/mul.asm` and `test/div.asm` extend both to 8-bit numbers.

### The host interface

The host drives `clk` and `ui_in`, and reads `uo_out`. Each word takes four clocks, and the outputs
show a different part of the CPU's state at each point:

| Point | When | `uo_out[7:4]` | `uo_out[3:0]` |
| :------ | :------------------------------------ | :----------------- | :------------- |
| 1 | Before the 1st rising edge, `clk` low | PC[7:4] | PC[3:0] |
| 2 | After the 1st rising edge, `clk` high | R3 | R2 |
| 3 | After the 3rd rising edge, `clk` high | Bit 5 = Z, bit 4 = C | Not used |
| 4 | After the 3rd falling edge, `clk` low | A | Next PC[11:8] |
| 5 | After the 4th rising edge, `clk` high | R1, or SP[7:4] | R0, or SP[3:0] |

After the fourth falling edge, the outputs show the next PC[7:0], which is point 1 of the next word.
Points 3 to 5 show the values after the instruction. Point 2 shows R3 and R2 as they were before it.
Point 5 shows SP only after `PUSH`, `INSP` and `LDSP`. At all other times the outputs are changing
and should be ignored.

**NOTE:** If an instruction changes R2 or R3, point 2 already shows part of the new value. This does
not affect `STN`, the only instruction that needs point 2, because it changes neither register.

**NOTE:** Change `ui_in` only while `clk` is low, and hold the instruction until point 5 has been
read. The CPU uses it to choose between R1:R0 and SP.

To run a program, the host resets the CPU with `clk` low and then repeats these steps:

1. Read PC[7:0]. Together with PC[11:8] from the previous word (0 after reset), it is the address of
   the next word.
2. Put that word on `ui_in`. For a load or an `IN`, replace the lower four bits with the data:
   memory[R1:R0] for `LDM`, memory[SP] for `IN 14`, or the input port.
3. Give four clocks, and read the outputs at points 2 to 5 of the table.
4. Finish any work the instruction needs. Save A for `OUT`, `STM`, `STN` or `PUSH`. For `CALL`, save
   the address after the two-word jump.
5. After a jump (codes F0 to F7), the next word is an address. Send it three bits per clock on
   `ui_in[2:0]`, lowest bits first, with the other inputs at 0. Put the last three bits on the inputs
   before reading point 4. Send the address even if the jump is not taken.

This is the start of the example program, as seen on the pins:

| Instruction | `ui_in` | Point 1 | Point 2 | Point 3 | Point 4 | Point 5 |
| :---------- | :------ | :----- | :----- | :------- | :----- | :----- |
| `LDI 5` | 05 | 00 | 00 | Z=0 C=0 | 50 | 00 |
| `ST R1` | 85 | 01 | 00 | Z=0 C=0 | 50 | 50 |
| `LDI 0` | 00 | 02 | 00 | Z=1 C=0 | 00 | 50 |
| `ADD R1` | 61 | 03 | 00 | Z=0 C=0 | 50 | 50 |

In the second row, for example, point 4 shows A = 5, and point 5 shows that R1 is now 5.

### Differences from earlier versions

MicroCPU was also built for two earlier shuttles. Programs run on all three chips if they avoid the
instructions below and set the registers they use before reading them.

| Feature | This chip | ttgf26e (gf180mcu) | ttsky26e (sky130) |
| :----------------------- | :------------- | :------------------- | :------------------- |
| `INCP`, `DECP` | Yes | Yes | No |
| Stack, `MULS`, `DIVS` | Yes | No | No |
| Output ports | 0 to 7 | 0 to 9 | 0 to 9 |
| Cleared by reset | Everything | PC only | PC only |

The assembler builds for the other chips with `--gf` or `--sky`.

### Pins

| Pin | Direction | Function | Notes |
| :------------ | :------------ | :------------------------ | :-------------------------------- |
| `ui[7:4]` | Input | Instruction code | |
| `ui[3:0]` | Input | Operand or data | Jump addresses use `ui[2:0]` |
| `uo[7:0]` | Output | CPU state | See the host interface table |
| `uio[7:6]` | Input | Design select | Belong to the shared tile; 01 selects MicroCPU |

## How to test

Run these commands from the
[MicroCPU repository](https://github.com/kdp1965/ttihp27a-um-pettit-microcpu-7t).

**In simulation.** Save the example program as `sum.asm`, then assemble and run it on a software
model of the CPU:

```
python3 tools/microcpu.py sum.asm -r 20
```

The last result line shows `f` (15) as the first output port.

**On the chip.** MicroCPU is one of three designs on the
[7T projects tile](https://github.com/kdp1965/ttihp27a-um-pettit-7t-projects). The file
`host/microcpu_host.py` is a host for the demo board, written in MicroPython.

1. Convert the program to the host's file format, two bytes per word. Run this in Python on your
   computer:

   ```
   import sys
   sys.path.insert(0, "tools")
   from microcpu import assemble
   words = assemble(open("sum.asm").read())
   data = b"".join(w.to_bytes(2, "little") for w in words)
   open("sum.rom", "wb").write(data)
   ```

2. Copy `sum.rom` and `host/microcpu_host.py` to the demo board.
3. Enable the project `tt_um_pettit_7t_projects` and stop its clock. Drive `uio[7]` low and `uio[6]`
   high to select MicroCPU.
4. Run the program on the board, where `tt` is the demo board object:

   ```
   import microcpu_host
   cpu = microcpu_host.Cpu(tt, ihp=True)
   cpu.run("/sum.rom")
   print(cpu.out[0])
   ```

   The result is 15.

The clock can run at any speed up to 20 MHz, or stop at any time. More example programs are in
`test/`.

## External hardware

None beyond the demo board, whose microcontroller is the host. Any other host that follows the
interface above also works.
