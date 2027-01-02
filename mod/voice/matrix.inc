@ The matrix's part in the voice chip's RAM, for matrix.s and matrix2.s. matrix.c checks all of it.
    .equ MATRIX,    0x2000DD20
    .equ X_NOW,     40     @ what each destination gets now, 2 bytes each, in this order:
    .equ P_PITCH,   0      @ both VCOs
    .equ P_SHAPE,   2      @ both VCOs
    .equ P_CUTOFF,  4
    .equ P_RESO,    5
    .equ P_XMOD,    6
    .equ P_LEVELS,  10     @ both VCOs
    .equ P_MLEVEL,  12     @ the multi engine's level
    .equ P_MPITCH,  13     @ and its pitch
    .equ P_AMP,     15
    .equ P_MSHIFT,  24     @ the multi engine's SHIFT + SHAPE

.macro ENTRY name
    .balign 4, 0xFF
    .global \name
    .thumb_func
\name:
.endm

.macro PART reg, n
    movw \reg, #:lower16:MATRIX + X_NOW + 2 * \n
    movt \reg, #:upper16:MATRIX
    ldrsh \reg, [\reg]
.endm
