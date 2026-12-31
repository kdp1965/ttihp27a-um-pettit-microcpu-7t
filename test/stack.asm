; The stack: LDSP, PUSH, POP and STSP.  SP is 0 after reset and the stack is
; full descending (the first PUSH would go to 0xFF).
;   - SP = 0x80 through {R1, R0}; push 1, 2, 3, 4 (mem[0x7F..0x7C]); STSP puts
;     0x7C in {R1, R0}, shown on output ports 0 and 1
;   - pop the four back, adding them: 10 on port 2; SP is 0x80 again (ports 3, 4)
;   - a subroutine that saves A and R2 on the stack, clobbers them (port 7 = 0xE)
;     and restores them: A = 9 on port 5, R2 = 5 on port 6
        LDI 0
        ST  R0
        LDI 8
        ST  R1          ; {R1, R0} = 0x80
        LDSP            ; SP = 0x80
        LDI 1
        PUSH            ; mem[0x7F] = 1
        LDI 2
        PUSH            ; mem[0x7E] = 2
        LDI 3
        PUSH            ; mem[0x7D] = 3
        LDI 4
        PUSH            ; mem[0x7C] = 4
        STSP            ; {R1, R0} = 0x7C
        LD  R0
        OUT 0           ; 0xC
        JMP sum
        .page
sum:    LD  R1
        OUT 1           ; 0x7
        LDI 0
        ST  R2          ; the sum
        LDI 4
        ST  R3          ; the count
loop:   POP             ; 4, 3, 2, 1
        ADD R2
        ST  R2
        DEC R3
        BNZ loop
        LD  R2
        OUT 2           ; 0xA
        JMP back
        .page
back:   STSP
        LD  R0
        OUT 3           ; 0x0
        LD  R1
        OUT 4           ; 0x8
        LDI 5
        ST  R2          ; R2 = 5
        LDI 9           ; A = 9
        CALL sub
        OUT 5           ; A is 9 again
        LD  R2
        OUT 6           ; R2 is 5 again
        HALT
        .page
sub:    PUSH            ; save A: mem[0x7F] = 9
        LD  R2
        PUSH            ; save R2: mem[0x7E] = 5
        LDI 0xF
        ST  R2          ; clobber both
        LDI 0xE
        OUT 7
        POP
        ST  R2          ; R2 back
        POP             ; A back
        RET
