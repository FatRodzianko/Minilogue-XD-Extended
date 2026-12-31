@ Fixes of Korg's own code in the voice chip, only in version 2. Linked last, so that everything
@ before it is the same as in version 1.
    .syntax unified
    .cpu cortex-m4
    .fpu fpv4-sp-d16
    .thumb
    .text

@ The VPM engine takes in new settings when it computes a block of sound. A note's start copies the
@ attack before that, so the first note after a change of sound, or since power-on, rose with the
@ attack from before. With "creep" that's 10 ms of noise.
@ 0x08006F24, replaces "vmul.f32 s15, s15, s0". The new attack is ready: the factor is stored at
@ 0x1F4, and s15 becomes the step. s0 isn't the factor anymore.
@ If a note is in its attack and hasn't left 0, it gets it too. r4 = the engine. The flags are used
@ again right after this. r1 and r2 are free: both ways on from here load them first.
    .balign 16, 0xFF
    .global h_attack
    .thumb_func
h_attack:
    vmul.f32 s15, s15, s0
    ldrb.w r1, [r4, #0x234]         @ 1: attack
    eor r1, r1, #1
    ldr.w r2, [r4, #0x220]          @ the level, 0 at a note's start
    orr r1, r1, r2
    cbnz r1, 1f
    ldr.w r1, [r4, #0x1F4]
    str.w r1, [r4, #0x21C]
    vstr s15, [r4, #0x218]
1:  b.w stock_attack

@ 0x08006A34, in the VPM engine's loop for one sample: goes on in the copy in RAM (ram.c), which comes back at
@ the start of the loop or ends the function. It's too far for a branch, and no register is free.
    .balign 16, 0xFF
    .global h_engine
    .thumb_func
h_engine:
    ldr.w pc, 1f
    .balign 4
1:  .word ram_engine + 1
