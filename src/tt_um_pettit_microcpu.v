/*
 * Copyright (c) 2026 Ken Pettit
 * SPDX-License-Identifier: Apache-2.0
 *
 * MicroCPU: a bit-serial 4-bit accumulator CPU for a Tiny Tapeout micro tile.
 *
 * State: A (4), R0..R3 (4 each), the stack pointer SP (8), carry C, zero Z,
 * PC (12).  The program, 4096 words, is outside the chip: a host presents the
 * word at PC on ui_in.
 *
 * An instruction takes four clocks, the least significant bit first.  Every
 * register rotates one bit a clock, and the PC three, so that after the four
 * they are back in place; no flip-flop needs a hold mux.  The phase counts
 * the clocks 0..3 and is 0 after reset.  Every register is 0 after reset too.
 *
 * ui_in: opcode in [7:4], operand n in [3:0], held for the four clocks.
 *
 *   0 LDI n   A = n                      8 LD  r   A = r           (n = 00rr)
 *   1 ADI n   A = A + n                    ST  r   r = A           (n = 01rr)
 *   2 ANI n   A = A & n                    INC r   r = r + 1       (n = 10rr)
 *   3 ORI n   A = A | n                    DEC r   r = r - 1       (n = 11rr)
 *   4 XRI n   A = A ^ n                  9 SHR     A = A >> 1      (n = 0000)
 *   5 CPI n   flags of A - n               RRC     A = {C, A} >> 1 (n = 0001)
 *   6 ADD r   A = A + r      (n = 00rr)    SHL     A = A << 1      (n = 0010)
 *     ADC r   A = A + r + C  (n = 01rr)    RLC     A = {A, C}      (n = 0011)
 *     SUB r   A = A - r      (n = 10rr)  A BR  n   PC[3:0] = n
 *     SBC r   A = A - r - !C (n = 11rr)  B BZ  n   the same if Z
 *   7 AND r   A = A & r      (n = 00rr)  C BNZ n   the same if not Z
 *     OR  r   A = A | r      (n = 01rr)  D BC  n   the same if C
 *     XOR r   A = A ^ r      (n = 10rr)  E IN  n   A = ui_in[3:0]: see below
 *     CMP r   flags of A - r (n = 11rr)  F JMP n   PC = the next word, if condition n
 *
 * Opcode F with n[3] set is one word.  Even n steps a register pair as one
 * 8-bit number (this is not in the sky130 MicroCPU of ttsky26e, where those
 * codes are jumps; the gf180mcu one of ttgf26e has them):
 *   F 8   INCP R0   {R1, R0} = {R1, R0} + 1      F A   INCP R2   {R3, R2} = {R3, R2} + 1
 *   F C   DECP R0   {R1, R0} = {R1, R0} - 1      F E   DECP R2   {R3, R2} = {R3, R2} - 1
 * The operand is 1dp0 like INC and DEC's (10rr, 11rr), p the pair.  Odd n is
 * the stack pointer and the arithmetic steps, which only this chip has:
 *   F 9   LDSP      SP = {R1, R0}              F B   STSP      {R1, R0} = SP
 *   F D   MULS      one step of a multiply      F F   DIVS      one step of a divide
 * MULS: {C', R3} = R3 + (A[0] ? R2 : 0), then {R3, A} = {C', R3, A} >> 1: the
 * product bit goes into A's top, A's bit 0 is consumed.  Four of them from
 * R3 = 0 leave R2 * A in {R3, A}; from any R3, R2 * A + R3.  C ends as A[3].
 * DIVS: {R3, A} = {R3, A} << 1, and if that R3 (five bits) >= R2 then R3 = R3 - R2
 * and A[0] = 1.  Four of them from R3 = 0 leave A / R2 in A and the remainder
 * in R3; eight, with the dividend's low nibble put in A after the first four,
 * divide an 8-bit number.  R3 must be below R2 to begin with.  Z and C are
 * left alone (DIVS) or C is the bit moved into A (MULS).
 *
 * Opcode 9 with n = 4..15 does nothing in the chip but step SP (9 C, 9 D),
 * and IN gives the host a word to fill in.  Those codes are how a program
 * reaches the host, which sees A, R1 and R0 after every instruction (below):
 *   E n   IN  p   n = 0..13: the host puts input port p on ui_in[3:0]
 *   E E   IN 14   the host puts mem[SP], the top of the stack, there
 *   E F   LDM     the host puts mem[{R1, R0}] there
 *   9 n   OUT p   n = 4 + p, p = 0..7: the host takes A as output port p
 *   9 C   INSP    SP = SP + 1
 *   9 D   PUSH    SP = SP - 1; the host does mem[SP] = A
 *   9 E   STN     the host does mem[{R3, R2}] = A
 *   9 F   STM     the host does mem[{R1, R0}] = A
 * So {R1, R0} is a pointer into 256 nibbles of memory kept by the host, and
 * {R3, R2} a second one for stores; INCP and DECP walk them, or count a loop
 * of up to 256.  SP is a third: a full descending stack (SP is the last
 * pushed nibble; it is 0 after reset, so the first PUSH goes to 0xFF).  POP
 * is IN 14 then INSP: the chip cannot tell an IN that is a POP from any
 * other, since the host fills its operand with the data, so SP steps up in a
 * word of its own.  The chip steps SP and shows it to the host after every
 * instruction that changes it; the host never computes it.
 *
 * Z follows the result of every instruction 0..9 except ST, and of IN;
 * after INCP and DECP it tells whether all 8 bits are zero.
 * C is the carry out of an addition, the inverse of the borrow of a
 * subtraction or compare (BC after CPI n branches when A >= n), and the bit
 * shifted out; the logic instructions, the loads, INC / DEC, INCP / DECP,
 * the stack instructions and DIVS leave it alone.
 *
 * BR, BZ, BNZ and BC go to word n of the 16-word page they are in; a branch
 * to itself is a halt.  JMP (F with n[3] clear) is two words: the second is a 12-bit address,
 * which the host presents three bits a clock on ui_in[2:0], bits 2:0 first.
 * Its conditions: n = 0 always, 1 if Z, 2 if not Z, 3 if C, 4 if not C, and
 * 5, 6, 7 always too.  The address word is consumed whether or not the jump
 * is taken.  Those last three are jumps for the host to give a meaning to,
 * since it is the host that supplies the address:
 *   F 5   CALL    the host remembers the address after the address word
 *   F 6   RET     the host gives the address it remembered last
 *   F 7   JPX     the host gives the address {A, R1, R0}
 *
 * uo_out, for the host (phase 3 is the last clock of an instruction):
 *   phase 1, clk high   {R3, R2} as they were before this instruction; if it
 *                       writes one of them, that one's bit 0 is already the new
 *                       (INCP R2 and DECP R2 write both; after DIVS R3 is all new)
 *   phase 3, clk high   [4] = C and [5] = Z as they will be after this instruction
 *   phase 3, clk low    [3:0] = PC[11:8] of the next instruction, [7:4] = A as
 *                       it will be after this one
 *   phase 0, clk high   {R1, R0}; after INSP, PUSH and LDSP, SP as it is after it
 *                       (ui_in still holds the instruction then: it is what selects)
 *   phase 0, clk low    PC[7:0]
 * At other times it shows the registers and the PC as they rotate.
 *
 * Reset clears the PC, the phase and the JMP state, the registers, SP and the flags.
 */

`default_nettype none

module tt_um_pettit_microcpu_7t (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire       clk,
    input  wire       rst_n
);

  wire [3:0] op = ui_in[7:4];
  wire [3:0] n  = ui_in[3:0];

  reg  [1:0]  ph;                  // which bit this clock works on
  reg  [11:0] pc;
  reg  [3:0]  a, r0, r1, r2, r3;
  reg  [3:0]  spl, sph;            // the stack pointer, two halves that rotate like the registers
  reg         c, z;
  reg         k, kp;               // the carries of the ALU and of the PC increment, between clocks
  reg         pend, jt;            // this word is a JMP's address; and the jump is taken

  wire first = (ph == 2'd0);
  wire last  = (ph == 2'd3);
  wire run   = ~pend;

  wire       nb = n[ph];                                       // this clock's bit of the operand
  wire       is_f    = (op == 4'hF);
  // INCP / DECP (F, n = 1dp0): the pair {R1, R0} (p = 0) or {R3, R2} (p = 1) as one 8-bit number, + 1 or - 1 (d).
  // The low register goes through the adder as INC / DEC do; the high one has its own bit-serial
  // half adder, whose carry in is "the low register is all ones" (all zeros for DEC) and whose
  // carry between clocks is kept in jt, which only a JMP's second word reads.
  wire       is_pi   = is_f & n[3] & ~n[0];
  wire       is_ldsp = is_f & (n == 4'h9);                     // SP = {R1, R0}
  wire       is_stsp = is_f & (n == 4'hB);                     // {R1, R0} = SP
  wire       is_muls = is_f & (n == 4'hD);
  wire       is_divs = is_f & (n == 4'hF);
  wire       is_sps  = (op == 4'h9) & (n[3:1] == 3'b110);     // INSP PUSH: SP stepped as INCP / DECP step a pair
  wire       dec     = is_sps ? n[0] : n[2];                   // as in INC / DEC; PUSH (9 D) down, INSP (9 C) up
  wire [1:0] rs = n[1:0];
  wire       rb = rs[1] ? (rs[0] ? r3[0] : r2[0]) : (rs[0] ? r1[0] : r0[0]);

  // MULS: the multiplier bit is A[0] at the first clock, kept in jt after; the adder works a bit
  // ahead (R3[i + 1] + R2[i + 1]) so that the sum lands in R3 shifted right, with bit 0's carry
  // computed at the first clock; sum bit 0 is parked in C at the first clock and is A's new top bit.
  wire       mb = first ? a[0] : jt;

  // DIVS, all at the first clock while everything is in place: {R3, A[3]} - R2 and whether that
  // shifted R3 (five bits) is >= R2.  R3 and A take their new values in one go, written one place
  // round (bit 0 at the top), and the three rotations left bring them into place.
  wire [3:0] dt = {r3[2:0], a[3]};
  wire [4:0] dd = {1'b0, dt} - {1'b0, r2};
  wire       dq = r3[3] | ~dd[4];
  wire [3:0] dr = dq ? dd[3:0] : dt;                           // the new R3
  wire [3:0] da = {a[2:0], dq};                                // the new A
  wire       wr_d = run & is_divs & first;

  // The adder, a bit a clock: x + y + carry
  wire is_ldi  = (op == 4'h0) | (op == 4'hE);                  // LDI IN LDM
  wire is_imm  = (op == 4'h1) | (op == 4'h5);                  // ADI CPI
  wire is_arr  = (op == 4'h6) | ((op == 4'h7) & (n[3:2] == 2'b11));   // ADD ADC SUB SBC CMP
  wire is_rinc = (op == 4'h8) & n[3];                          // INC DEC
  wire is_inc  = is_rinc | is_pi | is_sps;                     // the adder as a stepper
  wire is_sh   = (op == 4'h9) & (n[3:2] == 2'b00);             // the shifts; 9 with n >= 4 is for the host
  wire is_shr  = is_sh & ~n[1];                                // SHR RRC
  wire sub_r   = (op == 4'h7) | n[3];                          // SUB SBC CMP among is_arr
  wire x   = is_sps  ? spl[0] :
             is_inc  ? rb :
             is_muls ? r3[1] :
                       a[0];
  wire y   = is_imm  ? (op[2] ? ~nb : nb) :
             is_arr  ? (sub_r ? ~rb : rb) :
             is_inc  ? dec :
             is_muls ? (r2[1] & mb) :
                       a[0];                                   // SHL RLC: A + A
  wire ci0 = is_imm  ? op[2] :
             is_arr  ? ((op == 4'h7) ? 1'b1 : (n[2] ? c : n[3])) :
             is_inc  ? ~dec :
             is_muls ? (r3[0] & r2[0] & a[0]) :
                       (n[0] & c);
  wire ci  = first ? ci0 : k;
  wire s   = x ^ y ^ ci;
  wire co  = (x & y) | (ci & (x ^ y));

  // Logic: AND OR XOR with n or a register
  wire       m  = op[2] & op[1] ? rb : nb;
  wire [1:0] lf = (op == 4'h7) ? n[3:2] : (op[1:0] - 2'd2);    // 0 and, 1 or, 2 xor
  wire       lg = (lf == 2'd0) ? (a[0] & m) : (lf == 2'd1) ? (a[0] | m) : (a[0] ^ m);
  wire is_lg = (op == 4'h2) | (op == 4'h3) | (op == 4'h4) | ((op == 4'h7) & (n[3:2] != 2'b11));

  // Shift right: the result bit is the next bit up, and at the end C or 0 (MULS: C, where sum bit 0 waits)
  wire sh = last ? (n[0] & c) : a[1];

  wire res = is_ldi ? nb :
             (op == 4'h8) & ~n[3] ? rb :
             is_lg  ? lg :
             (is_shr | is_muls) ? sh :
                      s;

  wire is_cmp = (op == 4'h5) | ((op == 4'h7) & (n[3:2] == 2'b11));
  wire is_st  = (op == 4'h8) & (n[3:2] == 2'b01);
  wire is_alu = ~op[3] | (op == 4'h8) | is_sh | is_pi | (op == 4'hE);
  // the high register of the pair, or SP's high half
  wire       pal = is_sps ? (dec ? ~|spl : &spl) : n[1] ? (dec ? ~|r2 : &r2) : (dec ? ~|r0 : &r0);   // the low half all ones (zeros)
  wire       phb = is_sps ? sph[0] : n[1] ? r3[0] : r1[0];
  wire       pt  = first ? pal : jt;                           // carry (borrow) into this bit
  wire       ps  = phb ^ pt;
  wire       pk  = (dec ? ~phb : phb) & pt;
  wire       wr_p = run & is_pi;
  wire wr_a   = run & ((is_alu & ~is_cmp & ~is_st & ~is_rinc & ~is_pi) | is_muls);
  wire wr_r   = run & (is_st | is_rinc | is_pi);               // INCP / DECP: the pair's low register through the adder
  wire wr_z   = run & is_alu & ~is_st;
  wire wr_c   = run & (is_imm | is_arr | is_sh);
  wire wr_sp  = run & (is_sps | is_ldsp);
  wire wr_ss  = run & is_stsp;
  wire wr_m   = run & is_muls;
  wire rin    = is_st ? a[0] : res;
  wire [3:0] a_next = {wr_a ? res : a[0], a[3:1]};
  wire z_next = wr_z ? ((first | z) & ~res & ~(is_pi & ps)) : z;   // zero so far (INCP DECP: of all 8 bits)
  wire c_next = (wr_m & first) ? (r3[0] ^ (r2[0] & a[0])) :
                (wr_c & last)  ? (is_shr ? k : co) : c;

  // Branches and jumps
  wire is_br  = (op == 4'hA) | (op == 4'hB) | (op == 4'hC) | (op == 4'hD);
  wire is_jmp = is_f & ~n[3];
  wire [2:0] sel  = is_jmp ? n[2:0] : {1'b0, ~op[1], op[0]};  // A B C D -> 0 1 2 3
  wire cond = (sel == 3'd0) | ((sel == 3'd1) & z) | ((sel == 3'd2) & ~z) | ((sel == 3'd3) & c) | ((sel == 3'd4) & ~c)
            | (sel[2] & (sel[1] | sel[0]));                    // 5, 6, 7: CALL RET JPX

  // The PC, three bits a clock: + 1, or the page branch, or the JMP address
  wire [3:0] inc    = {1'b0, pc[2:0]} + {3'b0, first | kp};
  wire [2:0] br_ins = (ph == 2'd0) ? n[2:0] : (ph == 2'd1) ? {pc[2:1], n[3]} : pc[2:0];
  wire [2:0] ins    = pend ? (jt ? ui_in[2:0] : inc[2:0]) :
                      (is_br & cond) ? br_ins : inc[2:0];

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      ph <= 2'd0; pc <= 12'd0; pend <= 1'b0;
    end else begin
      ph <= ph + 2'd1;
      pc <= {ins, pc[11:3]};
      if (last) pend <= run & is_jmp;
    end

  // Every flop is on the asynchronous reset: the sg13cmos5l library's flops all
  // have a RESET_B pin, and a tied one costs a tiehi cell each.
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      a <= 4'd0; r0 <= 4'd0; r1 <= 4'd0; r2 <= 4'd0; r3 <= 4'd0; spl <= 4'd0; sph <= 4'd0;
      k <= 1'b0; kp <= 1'b0; z <= 1'b0; c <= 1'b0; jt <= 1'b0;
    end else begin
    a  <= wr_d ? {da[0], da[3:1]} : a_next;
    r0 <= {wr_r & (rs == 2'd0) ? rin : wr_ss ? spl[0] : r0[0], r0[3:1]};
    r1 <= {wr_r & (rs == 2'd1) ? rin : (wr_p & ~n[1]) ? ps : wr_ss ? sph[0] : r1[0], r1[3:1]};
    r2 <= {wr_r & (rs == 2'd2) ? rin : r2[0], r2[3:1]};
    r3 <= wr_d ? {dr[0], dr[3:1]} :
          {wr_m ? (last ? k : s) : wr_r & (rs == 2'd3) ? rin : (wr_p & n[1]) ? ps : r3[0], r3[3:1]};
    spl <= {wr_sp ? (is_ldsp ? r0[0] : s)  : spl[0], spl[3:1]};
    sph <= {wr_sp ? (is_ldsp ? r1[0] : ps) : sph[0], sph[3:1]};
    k  <= is_shr ? (first ? a[0] : k) : co;
    kp <= inc[3];
    z  <= z_next;
    c  <= c_next;
    if (run) jt <= (is_pi | is_sps) ? pk : is_muls ? mb : cond;
  end

  wire [7:0] low = last ? {a_next, ins, pc[11]} : pc[7:0];
  // after the first clock a register is one place round: bit 0 is at the top
  wire [7:0] high = last ? {r1[3:2], z_next, c_next, r0} :
                    (ph == 2'd1) ? {r3[2:0], r3[3], r2[2:0], r2[3]} :
                    wr_sp ? {sph, spl} : {r1, r0};
  // The pins show `high` while the clock is high and `low` while it is low.  The mux
  // is a module of its own, kept through synthesis, so that the mapper cannot fold the
  // clock into the logic behind it: the clock-tree step follows a clock through every
  // combinational cell and builds a buffer tree on each net it reaches, and with the
  // clock shared into that logic it spent 620 um2 on them (HARDEN.md, t5).
  tt_um_pettit_microcpu_7t_view view (.clk(clk), .high(high), .low(low), .uo_out(uo_out));

endmodule


// The output view: eight two-input muxes selected by the clock, nothing else.
(* keep_hierarchy *)
module tt_um_pettit_microcpu_7t_view (
    input  wire       clk,
    input  wire [7:0] high,
    input  wire [7:0] low,
    output wire [7:0] uo_out
);
  assign uo_out = clk ? high : low;
endmodule
