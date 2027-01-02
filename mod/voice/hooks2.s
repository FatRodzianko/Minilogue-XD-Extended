@ Version 2: the hooks in the voice chip's flash. Those in the control interrupt are in tick.s.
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

@ Korg's two "new pitch" and "new shape" functions write the result themselves, unless an LFO
@ is on that VCO and the interrupt will do it. LFO2 and LFO3 count too.
@ r3 = VCO, r1 = value, r0 and r2 free.
@ 0x08000E3E, replaces "ldrb r0, [r3, #0x10]; cbz r0"
ENTRY h_set_pitch
    ldr r0, [r3, #V_LFOS]
    tst r0, #0xFF0000
    it ne
    bxne lr
    ands r0, r0, #0xFF
    beq.w stock_set_pitch_off
    b.w stock_set_pitch_on

@ 0x08000EAE, replaces "ldrb r0, [r3, #0x11]; cbz r0"
ENTRY h_set_shape
    ldr r0, [r3, #V_LFOS]
    tst r0, #0xFF000000
    it ne
    bxne lr
    ands r0, r0, #0xFF00
    beq.w stock_set_shape_off
    b.w stock_set_shape_on

@ 0x08002746 and 0x0800344C, both note starts, replace "ldrh.w r3, [r4, #0x8C]"
ENTRY h_note
    movw r2, #:lower16:LFOS
    movt r2, #:upper16:LFOS
    ldrh r3, [r2, #LFOS_SIZE]       @ LFO3: key sync, and its mode at a start
    lsls r0, r3, #24
    beq 1f
    movw r0, #:lower16:L3
    movt r0, #:upper16:L3
    movs r2, #0
    str r2, [r0, #L3_PHASE]         @ first the phase, or an old one could end a one-shot at once
    lsrs r3, r3, #8
    strb r3, [r0, #L3_MODE]
    movw r2, #:lower16:LFOS
    movt r2, #:upper16:LFOS
1:  ldrh r3, [r2]                   @ LFO2: the same
    lsls r2, r3, #24
    beq 1f
    movw r2, #0x8970
    movt r2, #0x2000
    mov.w r0, #0
    str r0, [r2, #L_PHASE - 0x60]
    lsrs r3, r3, #8
    strb r3, [r2, #L_MODE]
1:  push {r4, lr}
    bl matrix_note
    pop {r4, lr}
    ldrh.w r3, [r4, #0x8C]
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
