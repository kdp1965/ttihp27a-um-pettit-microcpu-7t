; MULS: four steps multiply R2 by A into {R3, A}, adding what was in R3.
;   - 13 x 11 = 143 = 0x8F on output ports 0 (low nibble) and 1 (high)
;   - 7 x 9 + 6 = 69 = 0x45 on ports 2 and 3
;   - 0xB7 x 0xD = 0x94B nibble by nibble, the carry through R3: ports 4, 5, 6
;   - then mem[{a, b}] = (a x b) >> 4 for every a and b: 256 products
        LDI 13
        ST  R2
        LDI 0
        ST  R3
        LDI 11
        MULS
        MULS
        MULS
        MULS
        OUT 0           ; 0xF
        LD  R3
        OUT 1           ; 0x8
        LDI 7
        ST  R2
        LDI 6
        ST  R3
        JMP mac
        .page
mac:    LDI 9
        MULS
        MULS
        MULS
        MULS
        OUT 2           ; 0x5
        LD  R3
        OUT 3           ; 0x4
        LDI 0xD
        ST  R2
        LDI 0
        ST  R3
        LDI 7           ; the low nibble of 0xB7
        MULS
        MULS
        JMP wide
        .page
wide:   MULS
        MULS
        OUT 4           ; 0xB: 7 x 13 = 91 = 0x5B, the 5 stays in R3
        LDI 0xB         ; the high nibble, times 13, plus the 5
        MULS
        MULS
        MULS
        MULS
        OUT 5           ; 0x4: 11 x 13 + 5 = 148 = 0x94
        LD  R3
        OUT 6           ; 0x9
        LDI 0
        ST  R0
        ST  R1          ; {R1, R0} = {a, b} = 0
        JMP table
        .page
table:  LD  R1          ; a
        ST  R2
        LDI 0
        ST  R3
        LD  R0          ; b
        MULS
        MULS
        MULS
        MULS
        LD  R3
        STM             ; mem[{a, b}] = the high nibble of a x b
        INCP R0
        BNZ table       ; all 256
        HALT
