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

.ifdef PLUS
@ A cycle ended: the value it led to is where the next one starts, and a one-shot stays there.
@ r6 = record, ip = flags. Sets r1 = the value to go to, r3 = half of the one to start from. Uses lr.
.macro DRAW
    ldr r1, [r6, #R_X]
    asrs r3, r1, #1
    str r3, [r6, #R_FROM]
    tst ip, #ONESHOT
    bne 1f
    movw lr, #:lower16:R_MUL
    movt lr, #:upper16:R_MUL
    mul r1, r1, lr
    movw lr, #:lower16:R_ADD
    movt lr, #:upper16:R_ADD
    add r1, r1, lr
    str r1, [r6, #R_X]
1:
.endm

@ r6 = record, ip = flags, r2 = phase, r3 = rate. Returns the wave value in r1. Uses r2, r3, lr.
.macro RANDOM_VALUE
    cmp r2, r3                      @ below the rate: this step began a cycle
    ldrd r1, r3, [r6, #R_X]
    bhs 2f
    DRAW
2:  tst ip, #GLIDE
    beq 3f
    asrs r1, r1, #1                 @ in halves, so that the way between the two fits
    subs r1, r1, r3
    lsrs r2, r2, #1
    smmul r1, r1, r2
    add r1, r3, r1, lsl #1
    qadd r1, r1, r1
3:
.endm
.endif

.ifndef RAM                         @ RAM: only the control interrupt's own, for the copy in RAM (ram.c)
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
.endif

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

.ifdef PLUS
@ From here to the end of LFO2 it's one straight piece: this chip's cache holds 1 KB, and each jump
@ and each 16 bytes more cost time.

@ 0x08000AC2, replaces "adds r2, r2, r3; itt hs" in Korg's fourth wave for LFO1. Stock never uses it:
@ it's random, but gives its value for one step only. r2 = phase, r3 = rate, r5 = LFO1.
ENTRY h_lfo1
    adds r2, r2, r3
    str r2, [r5, #0x18]
    movw r6, #:lower16:RANDOM1
    movt r6, #:upper16:RANDOM1
    ldrb.w ip, [r6, #R_FLAGS]
    tst ip, #REVERSE
    beq 1f
    eor r1, r2, #0x80000000         @ rising
    b.w stock_lfo1_wave
1:  ldrb r1, [r5, #4]               @ one-shot
    orr ip, ip, r1, lsl #2
    RANDOM_VALUE                    @ past the end of a one-shot these keep their value

@ 0x08000B12, replaces "ldr r4, [r5, #0x2C]; ldr r0, [r5, #8]". r1 = LFO1's wave value.
@ Does what Korg's code does from there to 0x08000B52, and goes on with LFO2.
    .global h_lfo1_out
    .thumb_func
h_lfo1_out:
    ldr r4, [r5, #0x2C]
    ldrd r0, r3, [r5, #8]           @ pitch and cutoff
    smmul r2, r0, r1
    smmul r3, r3, r1
    strd r2, r3, [r5, #0x20]
    ldrb r3, [r5, #2]               @ the multi engine's pitch
    ldrh r0, [r4, #0x10]
    cbz r3, 3f
    adds r0, r0, r2
    it mi
    movmi r0, #0
    movw r2, #0x95FF
    cmp r0, r2
    it hi
    movhi r0, r2
3:  strh r0, [r4, #4]
    ldr r0, [r5, #0x10]             @ shape
    ldrb r3, [r5, #3]
    smull r0, r2, r0, r1
    str r2, [r5, #0x28]
    cmp r3, #0
    itte ne
    lslne r2, r2, #18
    orrne.w r2, r2, r0, lsr #14
    moveq r2, #0
    str r2, [r4]
.endif

@ 0x08000B54, replaces "add.w r5, r7, #0x90". Korg's code has just put out LFO1, and LFO2 is added.
@ r5 = LFO1, r4 = the multi engine's pitch and shape, r7 = 0x20008910. r1 is free as well.
.ifdef PLUS
@ Not a hook in version 2: the piece above comes here.
    .global h_lfo
    .thumb_func
h_lfo:
.else
ENTRY h_lfo
.endif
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
4:
    ldr r3, [r7, #L_AMOUNT]         @ r1 = LFO2's wave value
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

10:
.ifdef PLUS
    lsls r1, ip, #27                @ RANDOM
    bmi 20f
.endif
    movs r1, #0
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

.ifdef PLUS
20: ldr r3, [r7, #L_RATE]
    movw r6, #:lower16:RANDOM2
    movt r6, #:upper16:RANDOM2
    RANDOM_VALUE
    b 4b

.endif

@ 0x08000C04, replaces "add.w r5, r7, #0x60". The voice is silent: only the phases move on.
ENTRY h_idle
    ldrd r2, r3, [r7, #L_PHASE]
.ifdef PLUS
    adds.w r2, r2, r3, lsr #1       @ random waves go on as well, or the voices would lose each other
    str r2, [r7, #L_PHASE]
    add.w r5, r7, #0x60
    bcc 5f
    ldrb.w ip, [r5, #L_MODE]
    tst ip, #RANDOM
    beq 5f
    movw r6, #:lower16:RANDOM2
    movt r6, #:upper16:RANDOM2
    DRAW
5:  ldrb r0, [r5]
    cmp r0, #3
    bne.w stock_idle
    ldr r2, [r5, #0x18]
    ldr r3, [r5, #0x14]
    adds.w r2, r2, r3, lsr #1       @ Korg's code does this again and keeps it
    bcc.w stock_idle
    movw r6, #:lower16:RANDOM1
    movt r6, #:upper16:RANDOM1
    ldrb r0, [r5, #4]
    lsl ip, r0, #2
    DRAW
    b.w stock_idle
.else
    add.w r2, r2, r3, lsr #1
    str r2, [r7, #L_PHASE]
    add.w r5, r7, #0x60
.endif
    b.w stock_idle

.ifndef RAM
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
.endif
