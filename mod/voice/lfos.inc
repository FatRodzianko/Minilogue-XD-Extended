@ Version 2: where LFO2 and LFO3 live, shared by tick.s, hooks2.s and lfos.c (which checks it).
@ What the control interrupt needs lies in gaps of Korg's own records, so that it's reached from the
@ registers Korg's code has loaded already. Nothing in Korg's code uses these bytes, and all of this
@ RAM is cleared at power-on.
    .equ L_AMOUNT,  -4     @ from 0x20008910 (r7 in the interrupt, r5 in its VCO part)
    .equ L_PHASE,   4
    .equ L_RATE,    8
    .equ L_OUT,     12     @ what LFO2 adds now to the pitch or to the shape
    .equ L_KIND,    6      @ from 0x20008970, LFO1's record (r5): what LFO2 moves
    .equ L_MSHAPE,  -8     @ what the mod matrix adds to the multi engine's shape, see matrix.c
    .equ L_MODE,    7      @ 0 square, 1 triangle, 2 saw, + ONESHOT; STOPPED
    .equ ONESHOT,   4
    .equ STOPPED,   8
    .equ RANDOM,    16     @ a value at random for each cycle...
    .equ GLIDE,     32     @ ...and a straight line from one to the next
    .equ REVERSE,   64     @ LFO1 only: the saw upside down
    .equ V_LFOS,    0x10   @ from a VCO's record, a byte each: LFO1 on its pitch, LFO1 on its shape, and what
    @ LFO2 and LFO3 add to its pitch and to its shape: 0 nothing, 1 LFO2, 2 LFO3, 3 both

    .equ K_NONE,    0      @ only the phase moves on
    .equ K_FOLLOW,  1      @ no amount, but a one-shot has to end in time
    .equ K_CUTOFF,  2
    .equ K_PITCH,   3
    .equ K_MPITCH,  4      @ VCO pitch and that of the multi engine
    .equ K_SHAPE,   5
    .equ K_MSHAPE,  6

    .equ LFOS,      0x2000DC00     @ the main loop's part, LFO2 and LFO3
    .equ LFOS_SIZE, 8
    .equ KEYSYNC,   0
    .equ START,     1      @ L_MODE at a restart
    .equ RANDOM2,   0x2000DC20     @ LFO2's and LFO1's random values, see Random in lfos.c
    .equ RANDOM1,   0x2000DC2C
    .equ R_X,       0
    .equ R_FROM,    4
    .equ R_FLAGS,   8
    .equ R_MUL,     1664525
    .equ R_ADD,     (1013904223 << 4) & 0xFFFFFFFF
    .equ L3,        0x2000DC38     @ LFO3: its random values first, then the same as for LFO2 above
    .equ L3_PHASE,  12
    .equ L3_RATE,   16
    .equ L3_AMOUNT, 20
    .equ L3_KIND,   24
    .equ L3_MODE,   25
    .equ L3_SHARE,  26     @ LFO3 moves a pitch or shape by way of L_OUT, which is quicker: 1 what LFO2 moves too, 2 LFO2 doesn't
    .equ L3_ADDS,   24     @ otherwise + 4 * a VCO's byte: 1 LFO2's L_OUT once more, 2 what LFO3 adds, 3 both together
    .equ L3_USED,   -0x64  @ from 0x20008910, in the same gap of the first VCO's record as L_AMOUNT in the second's
