@ Entry points. Korg's compiler lets callers rely on registers that small functions leave
@ alone, so everything except r0 is kept here.
    .syntax unified
    .cpu cortex-m4
    .thumb
    .text

.macro ENTRY name
    .global \name
    .thumb_func
\name:
.endm

@ Jump back into Korg's code
.macro GOTO addr
    ldr pc, =0x\addr + 1
.endm

.macro CALL fn
    push {r1-r3, ip, lr}
    sub sp, #4
    bl \fn
    add sp, #4
    pop {r1-r3, ip, lr}
.endm

@ 0x08042044, replaces "ldrb.w r4, [sp, #3]". r6 = 0-1023
ENTRY h_knob
    ldrb.w r4, [sp, #3]
    mov r0, r4
    mov r1, r6
    CALL mod_knob
    cmp r0, #0
    bne 1f
    GOTO 08042048
1:  GOTO 08042146

@ 0x08041B7E, replaces "ldr r3, [pc, #0x30]; add r6, sp, #8". r4 = switch, r5 = position
ENTRY h_switch
    mov r0, r4
    mov r1, r5
    CALL mod_switch
    cmp r0, #0
    bne 1f
    ldr r3, =0x0806EF84
    add r6, sp, #8
    GOTO 08041B82
1:  GOTO 08041BA2

@ 0x0802A71A, was a jump to the release sender
ENTRY h_decay
    b.w mod_decay_to_release

@ 0x08045FB6, was a call to 0x08045D8C (r0 = program, r1 = sequence or 0)
ENTRY h_load
    push {r0, lr}
    CALL mod_load
    pop {r0, lr}
    GOTO 08045D8C

@ Three calls to 0x080522F4, copy(r0 = to, r1 = from, r2 = size). Returns r0.
.macro COPY_THEN fn
    push {r0, lr}
    ldr ip, =0x080522F4 + 1
    blx ip
    ldr r0, [sp]
    CALL \fn
    pop {r0, pc}
.endm

@ 0x0805062C: the loaded sequence to the edited one
ENTRY h_seq_loaded
    COPY_THEN mod_clean

@ 0x08043E98: WRITE, the edited sequence to the save buffer
ENTRY h_seq_write
    COPY_THEN mod_pack_write

@ 0x0801579C: the edited sequence to the MIDI dump buffer
ENTRY h_seq_dump
    COPY_THEN mod_pack

@ 0x08048484, was a call to 0x0804470C
ENTRY h_popup
    CALL mod_popup_setting
    bx lr

@ 0x08046514, replaces "movs r0, #0; bx lr"
ENTRY h_get
    CALL mod_get
    bx lr

@ 0x08046520, start of the "highest value" function
ENTRY h_max
    CALL mod_max
    bx lr

@ 0x08046A2C, replaces "cmp r0, #0x85; mov r2, r1"
ENTRY h_set
    cmp r0, #0xE0
    blo 1f
    cmp r0, #0xEA
    bhi 1f
    b.w mod_set
1:  mov r2, r1
    cmp r0, #0x85
    GOTO 08046A30

@ 0x0804AECE, replaces "adds r1, r5, #1; sxth r1, r1". r0 = number, r5 = value, r4 = text
ENTRY h_text
    mov r1, r5
    mov r2, r4
    CALL mod_text
    cmp r0, #0
    bne 1f
    adds r1, r5, #1
    sxth r1, r1
    GOTO 0804AED2
1:  GOTO 0804B0D0

@ ---- LFO2's timing, next to Korg's for LFO1. korg_... are the functions these calls went to. ----
.macro KEEP fn                          @ call fn and lose no register
    push {r0-r3, ip, lr}
    bl \fn
    pop {r0-r3, ip, lr}
.endm

.macro BEFORE korg fn
    KEEP \fn
    b.w \korg
.endm

.macro AFTER korg fn
    push {r4, lr}
    bl \korg
    KEEP \fn
    pop {r4, pc}
.endm

@ 0x0802B0FC, in the timer interrupt
@ Comes 31,250 times a second, so while nothing is due it only counts. korg_tick uses r0-r3 anyway.
ENTRY h_tick
    ldr r1, =0x20015840
    ldrb r0, [r1, #21]                  @ live
    cbz r0, 1f
    ldrd r2, r3, [r1, #24]              @ ran, due
    adds r2, #1
    str r2, [r1, #24]
    cmp r2, r3
    bhs 2f
1:  b.w korg_tick
2:  push {r4, lr}
    bl mod_tick
    pop {r4, lr}
    b.w korg_tick

.ifdef METER
@ ---- Load meter (meter.c), for the test build only ----
@ 0x0801291A and 0x0801297A, an audio block arrived. Both replace "ldr r2, =0x20000160; ldr r4, =0x20003E20".
ENTRY h_block_in
    movs r1, #1
    b 1f
ENTRY h_block_out
    movs r1, #2
1:  push {r0, lr}
    mov r0, r1
    bl meter_arrived
    ldr r2, =0x20000160
    ldr r4, =0x20003E20
    pop {r0, pc}

@ 0x080125AA, the effects have finished a block. Replaces "strb.w r3, [r8, #0x1c]".
ENTRY h_block_done
    strb.w r3, [r8, #0x1c]
    KEEP meter_done
    bx lr

@ 0x0802A318, a call at the end of a round of Korg's questions to the voices
ENTRY h_ask
    BEFORE korg_asked voices_ask

@ 0x08029FA0, an answer from a voice. Replaces "ldrb r3, [r1, #1]; subs r3, #0x70". r1 = answer
ENTRY h_answer
    ldrb r3, [r1, #1]
    subs r3, #0x70
    cmp r3, #1                      @ 0x71, which Korg's code ignores
    beq 1f
    GOTO 08029FA4
1:  mov r0, r1
    bl voices_answer
    pop {r3, r4, r5, r6, r7, pc}    @ as Korg's function does
.endif

@ 0x080278EC, the sending task waits for work
ENTRY h_wait
    AFTER korg_wait mod_send_restarts

@ 0x0801D460
ENTRY h_clock
    BEFORE korg_clock mod_clock

@ 0x08018190 (a jump) and 0x08018DF2
ENTRY h_tempo
    AFTER korg_tempo mod_tempo

@ 0x0801B1B2
ENTRY h_start
    BEFORE korg_start mod_start

@ 0x08023DD0, a note's voices are chosen. r6 = voices, [sp, #0x10] = timbre
ENTRY h_note
    push {r0-r3, ip, lr}
    ldr r0, [sp, #0x28]
    mov r1, r6
    bl mod_note
    pop {r0-r3, ip, lr}
    b.w korg_note
