/* Version 2: the mod matrix's numbers, for both chips (matrix.c and voice/matrix.c). The sources and destinations are
   also stored in programs: later ones come after these. */
#ifndef MATRIX_H
#define MATRIX_H

enum { SLOTS = 8 };
enum { S_NONE, S_LFO1, S_LFO2, S_LFO3, S_ENV1, S_ENV2, S_VELOCITY, S_KEY, S_JOY_X, S_JOY_Y, S_CV1, S_CV2, S_RANDOM,
       S_PRESSURE, S_VOICE, SOURCES };
enum { D_NONE, D_PITCH, D_PITCH1, D_PITCH2, D_SHAPE1, D_SHAPE2, D_CUTOFF, D_RESONANCE, D_CROSS,
       D_RATE1, D_RATE2, D_RATE3, D_LEVEL1, D_LEVEL2, D_MLEVEL, D_MPITCH,
       D_MSHAPE, D_AMP, D_AMOUNT, D_MSHIFT = D_AMOUNT + SLOTS, DESTINATIONS };     /* D_AMOUNT: of slot 1, and so on */

/* The matrix's command to the voices, 7 bits per byte, low bits first. After the voice mask, the command number and N:
     N = 0 to 7             source, destination, amount + 512 (2 bytes): this slot
     N = S_JOY_X to S_CV2   value (2 bytes, 0x2000: middle), 0, 0: where this source is. S_PRESSURE as well
     N = N_REVERSED         the same way: bit 0, 1: LFO2, LFO3 has a reverse saw. Its wave comes as a saw.
     N = N_EMPTY            0, 0, 0, 0: empties all the slots */
enum { C_SLOT = 15, N_REVERSED = 14, N_EMPTY = 0x7F };
_Static_assert((int)S_JOY_X >= (int)SLOTS, "a slot's number must not be a source's");
_Static_assert((int)N_REVERSED == (int)S_PRESSURE + 1, "see outside in voice/matrix.c");
#endif
