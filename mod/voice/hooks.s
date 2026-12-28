@ LFO2 in the voice chip's control interrupt (0x080007E4), and the places around it.
@ In the interrupt r0-r3, r6 (after the VCO loop), ip and lr are free.
    .syntax unified
    .cpu cortex-m4
    .thumb
    .text
    .include "lfo.inc"

.macro ENTRY name                   @ flash is read 16 bytes at a time, with wait states and no cache
    .balign 16, 0xFF
    .global \name
    .thumb_func
\name:
.endm

.macro STATE reg
    movw \reg, #:lower16:LFOS
    movt \reg, #:upper16:LFOS
.endm

@ 0x08000880, replaces "ldrb r0, [r7, #0x10]; cbz r0". r7 = VCO, r6 = its number, r5 = 0x20008910.
@ With LFO2 on neither VCO, Korg's code does it all.
ENTRY h_vco
    STATE r2
    ldr r3, [r2, #ON_PITCH]         @ all four flags
    ldrb r0, [r7, #0x10]
    cbnz r3, 1f
    cmp r0, #0
    beq.w stock_pitch_off
    b.w stock_pitch_on

1:  cbz r0, 2f                      @ LFO1 aimed at this VCO, with an amount?
    ldr r0, [r5, #0x68]
    cbz r0, 2f
    movs r3, #1
    ldr.w r0, [r5, #0x80]           @ its output
    b 3f
2:  movs r3, #0
3:  ldrb r1, [r2, r6]
    cbz r1, 4f
    ldr r1, [r2, #O_PITCH]
    add r0, r1
    movs r3, #1
4:  cbz r3, 5f                      @ no LFO on this pitch
    ldr r1, [r7, #0x30]             @ from here as 0x0800088C to 0x080008C4
    adds r1, r1, r0
    it mi
    movmi r1, #0
    movw r0, #0x95FF
    cmp r1, r0
    it hi
    movhi r1, r0
    lsrs r2, r1, #9
    add.w r2, r2, r2, lsl #1
    ldr r3, [r7, #0x34]
    add.w r3, r3, r2, lsl #1
    ubfx r1, r1, #0, #9
    ldrh r0, [r3]
    str r0, [r7, #0x1C]
    ldrh r0, [r3, #4]
    muls r0, r1, r0
    ldrh r1, [r3, #2]
    add.w r1, r1, r0, lsr #9
    str r1, [r7, #0x24]
    STATE r2

5:  adds r3, r2, r6                 @ shape
    ldrb r3, [r3, #ON_SHAPE]
    ldrb r0, [r7, #0x11]
    cbnz r3, 1f
    cmp r0, #0
    beq.w stock_shape_off
    b.w stock_shape_on
1:  cbz r0, 2f
    ldr r0, [r5, #0x70]
    cbz r0, 2f
    ldr.w r0, [r5, #0x88]
2:  ldr r3, [r2, #O_SHAPE]
    ldr r1, [r7, #0x44]
    add r1, r0
    add r1, r3
    @ Korg's table covers -8192 to 24575. Two LFOs can reach below that, but not above.
    add.w r1, r1, #0x2000
    bic.w r1, r1, r1, asr #31
    sub.w r1, r1, #0x2000
    b.w stock_shape_add             @ looks up r1

@ 0x08000B12, replaces "ldr r4, [r5, #0x2C]; ldr r0, [r5, #8]".
@ r1 = LFO1's wave value, r5 = LFO1. Does Korg's output step (to 0x08000B52) for both LFOs.
ENTRY h_lfo
    STATE r6
    ldrb r0, [r6, #BUSY]
    cbnz r0, 1f
    ldr r2, [r6, #PHASE]
    ldr r3, [r6, #RATE]
    add r2, r3
    str r2, [r6, #PHASE]
    ldr r4, [r5, #0x2C]
    ldr r0, [r5, #8]
    b.w stock_lfo                   @ LFO1 alone, all in Korg's code
1:  ldrb r0, [r6, #RUNNING]
    mov.w lr, #0
    cbz r0, 5f
    ldr r2, [r6, #PHASE]
    ldr r3, [r6, #RATE]
    ldrb r0, [r6, #WAVE]
    add r2, r3
    str r2, [r6, #PHASE]
    mvn lr, #0x80000000
    cmp r0, #1
    beq 2f
    ite lo
    eorlo.w lr, lr, r2, asr #31     @ square: high, then low
    eorhs.w lr, lr, r2              @ saw: falling
    b 3f
2:  eors.w r3, r2, r2, lsl #1       @ triangle: starts at 0 and rises
    ite mi
    eormi.w lr, lr, r2
    movpl lr, r2
    lsl.w lr, lr, #1
3:  ldrb r0, [r6, #ONESHOT]         @ one-shot ends after half a cycle
    adds.w r0, r2, r0, lsl #31
    itt cs
    movcs.w lr, #0
    strbcs.w lr, [r6, #RUNNING]
5:  @ lr = LFO2's wave value

    ldr r4, [r5, #0x2C]
    ldr r0, [r5, #8]
    ldr r3, [r6, #A_PITCH]
    smmul r2, r0, r1
    smmul r3, r3, lr
    str r2, [r5, #0x20]
    str r3, [r6, #O_PITCH]
    ldrb r0, [r5, #2]               @ multi engine pitch
    ldrb.w ip, [r6, #ON_MPITCH]
    cmp r0, #0
    it eq
    moveq r2, #0
    cmp.w ip, #0
    it ne
    addne r2, r3
    orrs.w ip, ip, r0
    ldrh r0, [r4, #0x10]
    beq 6f
    adds r0, r0, r2
    it mi
    movmi r0, #0
    movw r2, #0x95FF
    cmp r0, r2
    it hi
    movhi r0, r2
6:  strh r0, [r4, #4]

    ldr r0, [r5, #0xC]              @ cutoff
    ldr r3, [r6, #A_CUTOFF]
    smmul r0, r0, r1
    smmla r0, r3, lr, r0
    str r0, [r5, #0x24]

    ldr r0, [r5, #0x10]             @ shape
    smull r0, r2, r0, r1
    str r2, [r5, #0x28]
    ldrb r3, [r5, #3]
    cbz r3, 7f
    lsls r2, r2, #18
    orr.w r2, r2, r0, lsr #14
    b 8f
7:  movs r2, #0
8:  ldr r3, [r6, #A_SHAPE]
    ldrb.w ip, [r6, #ON_MSHAPE]
    smull r0, r3, r3, lr
    str r3, [r6, #O_SHAPE]
    cmp.w ip, #0
    beq 9f
    lsls r3, r3, #18
    orr.w r3, r3, r0, lsr #14
    qadd r2, r2, r3
9:  str r2, [r4]
    b.w stock_lfo_done

@ 0x08000C04, replaces "add.w r5, r7, #0x60". The voice is silent: only the phases move on.
ENTRY h_idle
    STATE r6
    ldr r2, [r6, #PHASE]
    ldr r3, [r6, #RATE]
    add.w r2, r2, r3, lsr #1
    str r2, [r6, #PHASE]
    add.w r5, r7, #0x60
    b.w stock_idle

@ Korg's two "new pitch" and "new shape" functions write the result themselves, unless an LFO
@ is on that VCO and the interrupt will do it. LFO2 counts too.
@ r3 = VCO, r1 = value, r0 and r2 free.
.macro SETTER flags, field, off, on
    STATE r2
    movw r0, #:lower16:0x200088B0   @ VCO 2
    movt r0, #:upper16:0x200088B0
    cmp r3, r0
    ite eq
    ldrbeq r0, [r2, #\flags + 1]
    ldrbne r0, [r2, #\flags]
    cbz r0, 1f
    bx lr
1:  ldrb r0, [r3, #\field]
    cmp r0, #0
    beq.w \off
    b.w \on
.endm

@ 0x08000E3E, replaces "ldrb r0, [r3, #0x10]; cbz r0"
ENTRY h_set_pitch
    SETTER ON_PITCH, 0x10, stock_set_pitch_off, stock_set_pitch_on

@ 0x08000EAE, replaces "ldrb r0, [r3, #0x11]; cbz r0"
ENTRY h_set_shape
    SETTER ON_SHAPE, 0x11, stock_set_shape_off, stock_set_shape_on

@ 0x08002746 and 0x0800344C, both note starts, replace "ldrh.w r3, [r4, #0x8C]"
ENTRY h_note
    STATE r2
    ldrb r3, [r2, #KEYSYNC]
    cbz r3, 1f
    movs r3, #0
    str r3, [r2, #PHASE]
    movs r3, #1
    strb r3, [r2, #RUNNING]
1:  ldrh.w r3, [r4, #0x8C]
    bx lr
