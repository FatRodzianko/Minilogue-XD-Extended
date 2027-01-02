@ Version 2: the mod matrix in the voice chip. Its part is added inside Korg's own functions, on the way from a
@ setting to the sound, so that it's there whoever calls them. While it's 0, they get exactly what they'd get without it.
    .syntax unified
    .cpu cortex-m4
    .thumb
    .text
    .include "matrix.inc"

@ 0x0800258E, a jump: a VCO's new pitch is ready. r0 = VCO, r1 = pitch, limited later. r2 and r3 are free.
ENTRY h_m_pitch
    movw r2, #:lower16:MATRIX + X_NOW + 2 * P_PITCH
    movt r2, #:upper16:MATRIX
    ldrsh r3, [r2, r0, lsl #1]
    add r1, r1, r3
    b.w korg_vco_pitch

@ 0x08000E9A, a VCO gets a new shape. Replaces "cmp r0, #2; bhs (the end)". r0 = VCO, r1 = 0 to 0x2000
ENTRY h_m_shape
    cmp r0, #2
    it hs
    bxhs lr
    movw r2, #:lower16:MATRIX + X_NOW + 2 * P_SHAPE
    movt r2, #:upper16:MATRIX
    ldrsh r3, [r2, r0, lsl #1]
    cbz r3, 1f
    add r1, r1, r3
    bic r1, r1, r1, asr #31
    cmp r1, #0x2000
    it hi
    movhi r1, #0x2000
1:  b.w stock_shape

@ 0x080024D2, cutoff and key track are added. Replaces "usat r0, #13, r0". r2 and r3 are free.
ENTRY h_m_cutoff
    PART r3, P_CUTOFF
    add r0, r0, r3
    usat r0, #13, r0
    b.w stock_cutoff

@ 0x0800432C, new resonance in r0. Replaces "ldr r3, =0x2000D238; push {r4, lr}"
ENTRY h_m_resonance
    PART r3, P_RESO
    cbz r3, 1f
    add r0, r0, r3
    usat r0, #13, r0
1:  movw r3, #0xD238
    movt r3, #0x2000
    push {r4, lr}
    b.w stock_resonance

@ 0x080051B8, new cross modulation depth in r1. Replaces "cmp.w r1, #0x2000", and its flags count
ENTRY h_m_cross
    PART r3, P_XMOD
    cbz r3, 1f
    add r1, r1, r3
    bic r1, r1, r1, asr #31
1:  cmp.w r1, #0x2000
    b.w stock_cross
