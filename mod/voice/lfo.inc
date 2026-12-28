@ Layout of the extra LFOs' state, shared by hooks.s and lfo.c (which checks it).
@ The voice chip clears this RAM at power-on, and nothing in Korg's code uses it.
    .equ LFOS,      0x2000DC00
    .equ ON_PITCH,  0      @ byte per VCO: added to its pitch
    .equ ON_SHAPE,  2      @ byte per VCO: added to its shape
    .equ ON_MPITCH, 4      @ multi engine
    .equ ON_MSHAPE, 5
    .equ WAVE,      6      @ 0 square, 1 triangle, 2 saw
    .equ ONESHOT,   7
    .equ RUNNING,   8
    .equ KEYSYNC,   9
    .equ BUSY,      11     @ 0: nothing uses this LFO, only its phase moves on
    .equ PHASE,     12
    .equ RATE,      16
    .equ A_PITCH,   20
    .equ A_CUTOFF,  24
    .equ A_SHAPE,   28
    .equ O_PITCH,   32
    .equ O_SHAPE,   36
