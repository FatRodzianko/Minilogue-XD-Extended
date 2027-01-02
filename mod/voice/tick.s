@ Version 2: LFO1's new waves, LFO2 and LFO3 in the voice chip's control interrupt (0x080007E4).
@ All of this is linked for the RAM, where the interrupt runs (ram.c). None of it is hooked in the flash.
@ In the interrupt r0-r3, r6 (after the VCO loop), ip and lr are free. The LFOs' part runs 40,500 times a second.
    .syntax unified
    .cpu cortex-m4
    .thumb
    .text
    .include "lfos.inc"

.macro ENTRY name
    .balign 4, 0xFF
    .global \name
    .thumb_func
\name:
.endm

@ A cycle ended: the value it led to is where the next one starts, and a one-shot stays there.
@ r6 = record, ip = flags. Sets r1 = the value to go to, r3 = half of the one to start from. Uses lr.
.macro DRAW
    ldr r1, [r6, #R_X]
    asrs r3, r1, #1
    str r3, [r6, #R_FROM]
    tst ip, #ONESHOT
    bne .Ldrawn\@
    movw lr, #:lower16:R_MUL
    movt lr, #:upper16:R_MUL
    mul r1, r1, lr
    movw lr, #:lower16:R_ADD
    movt lr, #:upper16:R_ADD
    add r1, r1, lr
    str r1, [r6, #R_X]
.Ldrawn\@:
.endm

@ r6 = record, ip = flags, r2 = phase, r3 = rate. Returns the wave value in r1. Uses r2, r3, lr.
.macro RANDOM_VALUE
    cmp r2, r3                      @ below the rate: this step began a cycle
    ldrd r1, r3, [r6, #R_X]
    bhs .Lsame\@
    DRAW
.Lsame\@:
    tst ip, #GLIDE
    beq .Lheld\@
    asrs r1, r1, #1                 @ in halves, so that the way between the two fits
    subs r1, r1, r3
    lsrs r2, r2, #1
    smmul r1, r1, r2
    add r1, r3, r1, lsl #1
    qadd r1, r1, r1
.Lheld\@:
.endm

@ 0x08000880, replaces "ldrb r0, [r7, #0x10]; cbz r0". r7 = VCO, r5 = 0x20008910.
ENTRY h_vco
    ldr r3, [r7, #V_LFOS]
    lsrs r2, r3, #16
    bne 1f
    ands r3, r3, #0xFF              @ without LFO2 and LFO3, the stock code does it all
    beq.w stock_pitch_off
    b.w stock_pitch_on

1:  tst r3, #0x02020202             @ LFO3 on this VCO?
    bne 6f
    ldr.w ip, [r5, #L_OUT]
    lsls r2, r3, #15                @ LFO2 on this pitch?
    bpl 2f
    mov r0, ip
4:  tst r3, #1
    beq.w stock_pitch_add           @ adds r0, and goes on with LFO1's shape
    ldr r2, [r5, #0x68]             @ LFO1 aimed at it too, with an amount?
    cmp r2, #0
    beq.w stock_pitch_add
    ldr.w r2, [r5, #0x80]           @ its output
    add r0, r2
    b.w stock_pitch_add

6:  movw lr, #:lower16:(L3 + L3_ADDS)
    movt lr, #:upper16:(L3 + L3_ADDS)
    lsrs r1, r3, #24
    ubfx r2, r3, #16, #8
    ldr.w r0, [lr, r2, lsl #2]
    beq 4b                          @ only the pitch
    ldr.w ip, [lr, r1, lsl #2]
    cbz r2, 2f                      @ only the shape
    tst r3, #1
    beq 5f
    ldr r2, [r5, #0x68]
    cbz r2, 5f
    ldr.w r2, [r5, #0x80]
    add r0, r2
    b 5f

2:  tst r3, #1                      @ ip goes to this shape. LFO1 on the pitch?
    beq 3f
    ldr r0, [r5, #0x68]
    cbz r0, 3f
    ldr.w r0, [r5, #0x80]
5:  ldr r1, [r7, #0x30]             @ from here as 0x0800088C to 0x080008C4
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
    ldrb r0, [r7, #0x11]
    add r1, ip
    cbz r0, 4f
    ldr r0, [r5, #0x70]
    cbz r0, 4f
    ldr.w r0, [r5, #0x88]
    add r1, r0
4:  @ the table covers -8192 to 24575. One LFO can't leave that, but two or three can.
    add.w r1, r1, #0x2000
    usat r1, #15, r1
    sub.w r1, r1, #0x2000
    b.w stock_shape_add             @ looks up r1

@ 0x08000AC2, replaces "adds r2, r2, r3; itt hs" in the fourth wave for LFO1. Stock never uses it:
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
@ Does the same as the code from there to 0x08000B52, and goes on with LFO2.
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
    ldr r3, [r5, #L_MSHAPE]         @ the matrix's part
    qadd r2, r2, r3
    str r2, [r4]

@ 0x08000B54. LFO1 has just been put out, and LFO2 is added.
@ r5 = LFO1, r4 = the multi engine's pitch and shape, r7 = 0x20008910. r1 is free as well.
    .macro DONE
    ldrb r0, [r7, #L3_USED]
    cmp r0, #0
    bne lfo3
    add.w r5, r7, #0x90
    b.w stock_lfo_done
    .endm

    .global h_lfo
    .thumb_func
h_lfo:
    ldrb r0, [r5, #L_KIND]
    ldrd r2, r3, [r7, #L_PHASE]
    add r2, r3
    str r2, [r7, #L_PHASE]
    cbnz r0, 1f
    DONE

1:  ldrb.w ip, [r5, #L_MODE]
    lsls r1, ip, #27                @ RANDOM
    bpl 1f
    movw r6, #:lower16:RANDOM2
    movt r6, #:upper16:RANDOM2
    RANDOM_VALUE
    b 4f
1:  mvn r3, #0x80000000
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
    DONE

5:  cmp.w ip, #2
    bhi 10f
    eor.w r1, r3, r2                @ saw: falling
    b 4b

6:  ldr r0, [r5, #0x24]             @ cutoff
    add r0, r1
    str r0, [r5, #0x24]
    DONE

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
    DONE

8:  smull r2, r1, r3, r1            @ shape
    str r1, [r7, #L_OUT]
    cmp r0, #K_MSHAPE
    bne 9f
    lsls r1, r1, #18
    orr.w r1, r1, r2, lsr #14
    ldr r0, [r4]
    qadd r0, r0, r1
    str r0, [r4]
9:  DONE

10: movs r1, #0
    tst.w ip, #STOPPED
    beq 11f
    ldr r3, [r7, #L_RATE]           @ over: the phase stays where it is, as LFO1's does
    subs r2, r2, r3
    str r2, [r7, #L_PHASE]
    b 4b
11: adds.w lr, r2, #0x80000000      @ a one-shot ends after half a cycle
    itt cc
    andcc.w ip, ip, #3
    bcc 2b
    mov.w ip, #STOPPED
    strb.w ip, [r5, #L_MODE]
    b 4b

@ LFO3: the same once more
lfo3:
    movw r6, #:lower16:L3
    movt r6, #:upper16:L3
    ldrd r2, r3, [r6, #L3_PHASE]
    ldrb r0, [r6, #L3_KIND]
    add r2, r3
    str r2, [r6, #L3_PHASE]
    cbz r0, 9f
    ldrb.w ip, [r6, #L3_MODE]
    lsls r1, ip, #27                @ RANDOM
    bpl 2f
    RANDOM_VALUE

4:  ldr r3, [r6, #L3_AMOUNT]        @ r1 = LFO3's wave value
    cmp r0, #K_PITCH
    smull r2, r1, r3, r1
    bhs 6f
    ldr r0, [r5, #0x24]             @ cutoff
    add r0, r1
    str r0, [r5, #0x24]
9:  add.w r5, r7, #0x90
    b.w stock_lfo_done

2:  mvn r3, #0x80000000
    cmp.w ip, #1
    beq 3f
    bhi 5f
    eor.w r1, r3, r2, asr #31       @ square
    b 4b
3:  eors.w r1, r2, r2, lsl #1       @ triangle
    mov r1, r2
    it mi
    eormi r1, r3
    add r1, r1
    b 4b
5:  cmp.w ip, #2
    bhi 10f
    eor.w r1, r3, r2                @ saw
    b 4b
10: movs r1, #0
    tst.w ip, #STOPPED
    beq 11f
    ldr r3, [r6, #L3_RATE]
    subs r2, r2, r3
    str r2, [r6, #L3_PHASE]
    b 4b
11: adds.w lr, r2, #0x80000000      @ a one-shot ends after half a cycle
    itt cc
    andcc.w ip, ip, #3
    bcc 2b
    mov.w ip, #STOPPED
    strb.w ip, [r6, #L3_MODE]
    b 4b

6:  ldrb.w ip, [r6, #L3_SHARE]
    ldr r3, [r7, #L_OUT]
    cmp.w ip, #1
    add.w lr, r3, r1                @ together
    blo .Lapart
    it hi
    movhi lr, r1
    str.w lr, [r7, #L_OUT]
3:  cmp r0, #K_MSHAPE
    bne .Lnot_shape
    lsls r1, r1, #18                @ the multi engine's shape
    orr.w r1, r1, r2, lsr #14
    ldr r0, [r4]
    qadd r0, r0, r1
    str r0, [r4]
    add.w r5, r7, #0x90
    b.w stock_lfo_done

.Lapart:
    strd r3, r1, [r6, #L3_ADDS + 4]
    str lr, [r6, #L3_ADDS + 12]
    b 3b

.Lnot_shape:
    cmp r0, #K_MPITCH
    bne 9b
    ldrb r0, [r5, #L_KIND]          @ the multi engine's pitch: again, with all the LFOs on it
    ldrh r2, [r4, #0x10]
    cmp r0, #K_MPITCH
    it eq
    moveq r1, lr
    ldrb r0, [r5, #2]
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
    b 9b

@ 0x08000C04, replaces "add.w r5, r7, #0x60". The voice is silent: only the phases move on.
ENTRY h_idle
    ldrd r2, r3, [r7, #L_PHASE]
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
5:  ldrb r0, [r7, #L3_USED]
    cbz r0, 6f
    movw r6, #:lower16:L3
    movt r6, #:upper16:L3
    ldrd r2, r3, [r6, #L3_PHASE]
    adds.w r2, r2, r3, lsr #1
    str r2, [r6, #L3_PHASE]
    bcc 6f
    ldrb.w ip, [r6, #L3_MODE]
    tst ip, #RANDOM
    beq 6f
    DRAW
6:  ldrb r0, [r5]
    cmp r0, #3
    bne.w stock_idle
    ldr r2, [r5, #0x18]
    ldr r3, [r5, #0x14]
    adds.w r2, r2, r3, lsr #1       @ done again there, and kept
    bcc.w stock_idle
    movw r6, #:lower16:RANDOM1
    movt r6, #:upper16:RANDOM1
    ldrb r0, [r5, #4]
    lsl ip, r0, #2
    DRAW
    b.w stock_idle
