@ Version 2: the mod matrix in the voice chip, the levels and the multi engine. As matrix.s, in the other part of the flash.
    .syntax unified
    .cpu cortex-m4
    .thumb
    .text
    .include "matrix.inc"

@ 0x0800268C, 0x080033B8 and 0x08002A08, calls: the output for a VCO's level. r0 = VCO, r1 = level, 0 to 0x2000, r2 is for Korg
@ Korg also calls that function to silence the VCOs. Those calls stay as they are.
ENTRY h_m_level
    movw r3, #:lower16:MATRIX + X_NOW + 2 * P_LEVELS
    movt r3, #:upper16:MATRIX
    ldrsh r3, [r3, r0, lsl #1]
    cbz r3, 1f
    add r1, r1, r3
    bic r1, r1, r1, asr #31
    cmp r1, #0x2000
    it hi
    movhi r1, #0x2000
1:  b.w korg_level_out

@ 0x08001438, the multi engine's level in r0, 16 bits. Replaces "ldr r3, =0x20008A10; str r0, [r3, #0xC]"
ENTRY h_m_mlevel
    PART r3, P_MLEVEL
    cbz r3, 1f
    add r0, r0, r3, lsl #3
    usat r0, #16, r0
1:  movw r3, #0x8A10
    movt r3, #0x2000
    str r0, [r3, #0xC]
    bx lr

@ 0x08002586, the multi engine's new pitch in r1. Replaces "strh r1, [r3, #0x10]; b (the end)". r0 and r2 are free.
ENTRY h_m_mpitch
    PART r2, P_MPITCH
    cbz r2, 1f
    add r1, r1, r2
    bic r1, r1, r1, asr #31
    movw r2, #0x95FF
    cmp r1, r2
    it hi
    movhi r1, r2
1:  strh r1, [r3, #0x10]
    pop {r4, r5, r6}
    bx lr

@ 0x0800250A, a jump: the amp's level from the velocity and the program is in r0, 16 bits. r1 to r3 are free.
ENTRY h_m_amp
    PART r3, P_AMP
    add r0, r0, r3, lsl #3
    usat r0, #16, r0
    b.w korg_amp_level

.ifndef METER       @ no room for it there
@ 0x080014AC, a parameter for the multi engine: r0 = number, r1 = value. 7 is SHIFT + SHAPE, 0 to 1023.
@ Replaces "ldr r3, =(the engine's hooks); ldr r3, [r3]". r2 is free.
ENTRY h_m_param
    cmp r0, #7
    bne 1f
    PART r3, P_MSHIFT
    add r1, r1, r3, asr #3
    usat r1, #10, r1
1:  movw r3, #0x8A30
    movt r3, #0x2000
    ldr r3, [r3]
    b.w korg_parameter
.endif
