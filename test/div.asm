; DIVS: four steps divide A by R2 (R3 = 0 first), the quotient in A and the
; remainder in R3; eight steps, the dividend's low nibble put in A after the
; first four, divide an 8-bit number.
;   - 13 / 4 = 3 remainder 1 on output ports 0 and 1
;   - 0xC7 (199) / 9 = 22 (0x16) remainder 1: ports 2 (low), 3 (high), 4 (remainder)
;   - then mem[{a, b}] = a / b for every a and b (b = 0 gives 0xF)
        LDI 4
        ST  R2
        LDI 0
        ST  R3
        LDI 13
        DIVS
        DIVS
        DIVS
        DIVS
        OUT 0           ; 3
        LD  R3
        OUT 1           ; 1
        LDI 9
        ST  R2
        LDI 0
        ST  R3
        JMP wide
        .page
wide:   LDI 0xC         ; the high nibble of 199: 12 / 9 = 1 remainder 3
        DIVS
        DIVS
        DIVS
        DIVS
        OUT 3           ; 1
        LDI 7           ; the low nibble: 0x37 = 55 / 9 = 6 remainder 1
        DIVS
        DIVS
        DIVS
        DIVS
        OUT 2           ; 6
        LD  R3
        OUT 4           ; 1
        JMP table
        .page
table:  LDI 0
        ST  R0
        ST  R1          ; {R1, R0} = {a, b} = 0
loop:   LD  R0          ; b, the divisor
        ST  R2
        LDI 0
        ST  R3
        LD  R1          ; a
        DIVS
        DIVS
        DIVS
        DIVS
        STM             ; mem[{a, b}] = a / b
        INCP R0
        BNZ loop        ; all 256
        HALT
