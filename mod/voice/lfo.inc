@ Where LFO2 lives, shared by hooks.s and lfo.c (which checks it).
@ What the control interrupt needs lies in gaps of Korg's own records, so that it's reached from the
@ registers Korg's code has loaded already. Nothing in Korg's code uses these bytes, and all of this
@ RAM is cleared at power-on.
    .equ L_AMOUNT,  -4     @ from 0x20008910 (r7 in the interrupt, r5 in its VCO part)
    .equ L_PHASE,   4
    .equ L_RATE,    8
    .equ L_OUT,     12     @ what LFO2 adds now to the pitch or to the shape
    .equ L_KIND,    6      @ from 0x20008970, LFO1's record (r5): what LFO2 moves
    .equ L_MODE,    7      @ 0 square, 1 triangle, 2 saw, + ONESHOT; STOPPED
    .equ ONESHOT,   4
    .equ STOPPED,   8
    .equ RANDOM,    16     @ version 2: a value at random for each cycle...
    .equ GLIDE,     32     @ ...and a straight line from one to the next
    .equ REVERSE,   64     @ version 2, LFO1 only: the saw upside down
    .equ V_LFOS,    0x10   @ from a VCO's record, a byte each: LFO1 and LFO2...
    @ ...bit 0: LFO1 on its pitch, 8: LFO1 on its shape, 16: LFO2 on its pitch, 24: LFO2 on its shape

    .equ K_NONE,    0      @ only the phase moves on
    .equ K_FOLLOW,  1      @ no amount, but a one-shot has to end in time
    .equ K_CUTOFF,  2
    .equ K_PITCH,   3
    .equ K_MPITCH,  4      @ VCO pitch and that of the multi engine
    .equ K_SHAPE,   5
    .equ K_MSHAPE,  6

    .equ LFOS,      0x2000DC00     @ the main loop's part
    .equ KEYSYNC,   0
    .equ START,     1      @ L_MODE at a restart
    .equ RANDOM2,   0x2000DC20     @ version 2, LFO2's and LFO1's random values, see Random in lfo.c
    .equ RANDOM1,   0x2000DC2C
    .equ R_X,       0
    .equ R_FROM,    4
    .equ R_FLAGS,   8
    .equ R_MUL,     1664525
    .equ R_ADD,     (1013904223 << 4) & 0xFFFFFFFF
