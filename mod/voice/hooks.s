@ LFO2 in the voice chip's control interrupt (0x080007E4), and the places around it.
@ In the interrupt r0-r3, r6 (after the VCO loop), ip and lr are free.
@ Korg's code does as much of the work as possible: it runs 81,000 times a second.
    .syntax unified
    .cpu cortex-m4
    .thumb
    .text
    .include "lfo.inc"

.macro ENTRY name                   @ flash is read 16 bytes at a time
    .balign 16, 0xFF
    .global \name
    .thumb_func
\name:
.endm

@ 0x080057D0, in the start-up of the clocks. Replaces "ldr r2, =0x40023C00; movs r1, #2; str r1, [r2]".
@ Korg leaves the caches of the flash off, so the chip waits for its own code much of the time.
@ Bits 0-3: wait states, as Korg. 9 and 10: instruction and data cache. Prefetch (8) stays off: ST's
@ errata ES0222, 2.2.8, asks for exactly this where the ADC has to be accurate.
ENTRY h_flash
    movw r2, #0x3C00
    movt r2, #0x4002
    movw r1, #0x602
    str r1, [r2]
    movs r1, #2                     @ Korg uses it again
    b.w stock_flash

@ 0x08000880, replaces "ldrb r0, [r7, #0x10]; cbz r0". r7 = VCO, r5 = 0x20008910.
ENTRY h_vco
    ldr r3, [r7, #V_LFOS]
    lsrs r2, r3, #16
    bne 1f
    ands r3, r3, #0xFF              @ without LFO2, Korg's code does it all
    beq.w stock_pitch_off
    b.w stock_pitch_on

1:  lsls r2, r3, #15                @ LFO2 on this pitch?
    bpl 2f
    ldr r0, [r5, #L_OUT]
    tst r3, #1
    beq.w stock_pitch_add           @ adds r0, and goes on with LFO1's shape
    ldr r2, [r5, #0x68]             @ LFO1 aimed at it too, with an amount?
    cmp r2, #0
    beq.w stock_pitch_add
    ldr.w r2, [r5, #0x80]           @ its output
    add r0, r2
    b.w stock_pitch_add

2:  tst r3, #1                      @ LFO2 on this shape. LFO1 on the pitch?
    beq 3f
    ldr r0, [r5, #0x68]
    cbz r0, 3f
    ldr.w r0, [r5, #0x80]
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
3:  ldr r1, [r7, #0x44]
    ldr r3, [r5, #L_OUT]
    ldrb r0, [r7, #0x11]
    add r1, r3
    cbz r0, 4f
    ldr r0, [r5, #0x70]
    cbz r0, 4f
    ldr.w r0, [r5, #0x88]
    add r1, r0
4:  @ Korg's table covers -8192 to 24575. Two LFOs can reach below that, but not above.
    add.w r1, r1, #0x2000
    bic.w r1, r1, r1, asr #31
    sub.w r1, r1, #0x2000
    b.w stock_shape_add             @ looks up r1

@ 0x08000B54, replaces "add.w r5, r7, #0x90". Korg's code has just put out LFO1, and LFO2 is added.
@ r5 = LFO1, r4 = the multi engine's pitch and shape, r7 = 0x20008910. r1 is free as well.
ENTRY h_lfo
    ldrb r0, [r5, #L_KIND]
    ldrd r2, r3, [r7, #L_PHASE]
    add r2, r3
    str r2, [r7, #L_PHASE]
    cbnz r0, 1f
    add.w r5, r7, #0x90
    b.w stock_lfo_done

1:  ldrb.w ip, [r5, #L_MODE]
    mvn r3, #0x80000000
2:  cmp.w ip, #1
    beq 3f
    bhi 5f
    eor.w r1, r3, r2, asr #31       @ square: high, then low
    b 4f
3:  eors.w r1, r2, r2, lsl #1       @ triangle: starts at 0 and rises
    mov r1, r2
    it mi
    eormi r1, r3
    add r1, r1
4:  ldr r3, [r7, #L_AMOUNT]         @ r1 = LFO2's wave value
    cmp r0, #K_MPITCH
    bhi 8f
    smmul r1, r3, r1
    beq 7f
    cmp r0, #K_PITCH
    blo 6f
    str r1, [r7, #L_OUT]
    add.w r5, r7, #0x90
    b.w stock_lfo_done

5:  cmp.w ip, #2
    bhi 10f
    eor.w r1, r3, r2                @ saw: falling
    b 4b

6:  ldr r0, [r5, #0x24]             @ cutoff
    add r0, r1
    str r0, [r5, #0x24]
    add.w r5, r7, #0x90
    b.w stock_lfo_done

7:  str r1, [r7, #L_OUT]            @ pitch, also of the multi engine: again with both LFOs
    ldrb r0, [r5, #2]
    ldrh r2, [r4, #0x10]
    cbz r0, 1f
    ldr r0, [r5, #0x20]
    add r1, r0
1:  adds r0, r1, r2
    it mi
    movmi r0, #0
    movw r2, #0x95FF
    cmp r0, r2
    it hi
    movhi r0, r2
    strh r0, [r4, #4]
    add.w r5, r7, #0x90
    b.w stock_lfo_done

8:  smull r2, r1, r3, r1            @ shape
    str r1, [r7, #L_OUT]
    cmp r0, #K_MSHAPE
    bne 9f
    lsls r1, r1, #18
    orr.w r1, r1, r2, lsr #14
    ldr r0, [r4]
    qadd r0, r0, r1
    str r0, [r4]
9:  add.w r5, r7, #0x90
    b.w stock_lfo_done

10: movs r1, #0
    tst.w ip, #STOPPED
    beq 11f
    ldr r3, [r7, #L_RATE]           @ over: the phase stays where it is, as LFO1's does
    subs r2, r2, r3
    str r2, [r7, #L_PHASE]
    b 4b
11:
    adds.w lr, r2, #0x80000000      @ a one-shot ends after half a cycle
    itt cc
    andcc.w ip, ip, #3
    bcc 2b
    mov.w ip, #STOPPED
    strb.w ip, [r5, #L_MODE]
    b 4b

@ 0x08000C04, replaces "add.w r5, r7, #0x60". The voice is silent: only the phases move on.
ENTRY h_idle
    ldrd r2, r3, [r7, #L_PHASE]
    add.w r2, r2, r3, lsr #1
    str r2, [r7, #L_PHASE]
    add.w r5, r7, #0x60
    b.w stock_idle

@ Korg's two "new pitch" and "new shape" functions write the result themselves, unless an LFO
@ is on that VCO and the interrupt will do it. LFO2 counts too.
@ r3 = VCO, r1 = value, r0 and r2 free.
@ 0x08000E3E, replaces "ldrb r0, [r3, #0x10]; cbz r0"
ENTRY h_set_pitch
    ldr r0, [r3, #V_LFOS]
    lsls r2, r0, #15
    it mi
    bxmi lr
    ands r0, r0, #0xFF
    beq.w stock_set_pitch_off
    b.w stock_set_pitch_on

@ 0x08000EAE, replaces "ldrb r0, [r3, #0x11]; cbz r0"
ENTRY h_set_shape
    ldr r0, [r3, #V_LFOS]
    lsls r2, r0, #7
    it mi
    bxmi lr
    ands r0, r0, #0xFF00
    beq.w stock_set_shape_off
    b.w stock_set_shape_on

@ 0x08002746 and 0x0800344C, both note starts, replace "ldrh.w r3, [r4, #0x8C]"
ENTRY h_note
    movw r2, #:lower16:LFOS
    movt r2, #:upper16:LFOS
    ldrh r3, [r2]                   @ key sync, and L_MODE at a start
    lsls r2, r3, #24
    beq 1f
    movw r2, #0x8970
    movt r2, #0x2000
    mov.w r0, #0
    str r0, [r2, #L_PHASE - 0x60]   @ first the phase, or an old one could end a one-shot at once
    lsrs r3, r3, #8
    strb r3, [r2, #L_MODE]
1:  ldrh.w r3, [r4, #0x8C]
    bx lr

.ifdef METER
@ ---- Load meter (meter.c), for the test build only ----
@ The audio interrupt's entry in the vector table. Korg's routine runs unchanged in between.
ENTRY h_audio
    push {r4, lr}
    movw r4, #0x1004                @ the cycle counter, 0xE0001004
    movt r4, #0xE000
    ldr r4, [r4]
    bl stock_audio
    mov r0, r4
    pop {r4, lr}
    b.w audio_done
.endif
