/* Version 2: the mod matrix in the voice chip. Up to eight slots: a source moves a destination by an amount.
 *
 * The command that brings the slots, and the numbers of the sources and destinations, are in ../matrix.h.
 *
 * The main loop adds the slots up, at most every 0.1 ms, and matrix.s and matrix2.s put the sums where Korg's code works
 * out the sound. The control interrupt only adds MULTI_SHAPE, which is ready for it, so the LFOs keep their time.
 *
 * The velocity comes in bits 7 to 13 of a note's flags, which Korg leaves 0. Korg's own fields hold it only as far as
 * AMP VELOCITY and EG VELOCITY let it through.
 */
#include <stddef.h>
#include <stdint.h>
#include "../matrix.h"

#define B(a) (*(volatile uint8_t *)(a))
#define H(a) (*(volatile uint16_t *)(a))
#define W(a) (*(volatile uint32_t *)(a))
#define FN(a, t) ((t)((a) | 1))

#define VOICE 0x20009E40u                               /* Korg's settings of the voice */
#define SHAPE(k) H(VOICE + 0x1C * (k))
#define VCO1_WAVE B(VOICE + 0x18)
#define NOTE_PITCH H(VOICE + 0x42)                      /* 0x100 per semitone, with glides and bends */
#define RESONANCE H(VOICE + 0x4A)
#define CROSS H(VOICE + 0x4E)
#define PLAYING B(VOICE + 0x69)
#define FLAGS H(VOICE + 0x8C)
#define AMP_EG W(0x200089C8)
#define NUMBER B(0x20008B95)                              /* of this voice, 0 to 3 */
#define TIME W(0x40000C24)                              /* TIM5 counts at 84 MHz */
#define new_pitch FN(0x08002514, void (*)(int, int))
#define new_shape FN(0x08000E9A, void (*)(int, int))
#define new_cutoff FN(0x080024C0, void (*)(int, int))   /* (0, 1: at once, 0: with Korg's glide) */
#define new_resonance FN(0x0800432C, void (*)(int))
#define new_cross FN(0x080051B8, void (*)(int, int))
#define korg_level FN(0x080029D8, void (*)(int, int, int))      /* (0, VCO, level), with Korg's glide */
#define level_at_once FN(0x08000F88, void (*)(int, int))
#define multi_level FN(0x08001438, void (*)(int))
#define LEVEL(k) H(VOICE + 0x1C * (k) + 0xC)
#define MULTI_LEVEL H(VOICE + 0x48)
#define MULTI_SHAPE W(0x20008968)                       /* for the control interrupt: L_MSHAPE in lfos.inc */
#define ENGINE B(VOICE + 0x74)
#define MULTI_SHIFT W(0x20009ED4 + 32 * ENGINE + 4 * 7) /* SHIFT + SHAPE of the multi engine, as the program has it */
#define multi_parameter FN(0x080014AC, void (*)(int, int))      /* (number, value), matrix2.s adds the matrix's part */
#define new_amp FN(0x080024E8, void (*)(int))
#define mod_eg FN(0x080011B4, int32_t (*)(int32_t))     /* the EG's level times this */

int32_t wave_value(uint32_t n);                         /* lfos.c */
void lfo_turned(uint32_t n);
int h_m_level(int k, int level, int write);             /* matrix2.s: the level with the matrix's part, for the output */

enum { S_OUTSIDE = S_JOY_X };                           /* from here to S_PRESSURE the main chip knows them, but for S_RANDOM */
enum { FULL = 32767, MIDDLE_C = 60 << 8 };
enum { PITCH1, PITCH2, SHAPE1, SHAPE2, CUTOFF, RESO, XMOD, RATE, LEVELS = RATE + 3, MLEVEL = LEVELS + 2, MPITCH, MSHAPE, AMP,
       AMOUNT, MSHIFT = AMOUNT + SLOTS, PARTS };        /* the order of the sums. matrix.inc has its own names for them: */

/* The assembler stops the build if they don't agree. Nothing of this is in the finished code: the linker drops it. */
#define SAME(name, value) __asm__(".if " #name " - %c0\n.error \"matrix.inc: " #name "\"\n.endif" :: "i"(value))
_Static_assert(D_AMOUNT - D_SHAPE1 == AMOUNT - SHAPE1, "from the shapes on in the same order");

#ifdef METER
enum { SHIFTS = 0, SILENT = 0 };                       /* no room for MSHIFT and SILENT beside the load meters, and */
#define SMALL __attribute__((noinline))                 /* smaller instead of faster */
#else
enum { SHIFTS = 1, SILENT = 1 };                       /* SILENT: the LFOs' rates move in a silent voice as well */
#define SMALL
#endif

typedef struct { uint8_t source, to; int16_t amount; } Slot;     /* to: 0 for an empty one. amount: 16 for each on the screen */
typedef struct {
    Slot slot[SLOTS];
    uint32_t last;
    uint8_t on, velocity, unused[2];                    /* on: there's something to do */
    int16_t now[PARTS];
    int16_t outside[N_REVERSED + 1 - S_OUTSIDE];        /* joystick, CV IN and aftertouch, sent by the main chip. N_REVERSED too */
    uint32_t random;
    uint32_t shifted;                                   /* when MSHIFT last changed */
} Matrix;
#define X (*(volatile Matrix *)0x2000DD20)
_Static_assert(sizeof(Matrix) <= 0xE0, "the table of vectors follows");

__attribute__((used, section("checks"))) static void same(void)
{
    __asm__(".include \"matrix.inc\"");
    SAME(MATRIX, 0x2000DD20); SAME(X_NOW, offsetof(Matrix, now));
    SAME(P_PITCH, PITCH1); SAME(P_SHAPE, SHAPE1); SAME(P_CUTOFF, CUTOFF); SAME(P_RESO, RESO); SAME(P_XMOD, XMOD);
    SAME(P_LEVELS, LEVELS); SAME(P_MLEVEL, MLEVEL); SAME(P_MPITCH, MPITCH); SAME(P_AMP, AMP); SAME(P_MSHIFT, MSHIFT);
}

static SMALL int32_t limited(int32_t v, int32_t top) { return v > top ? top : v < -top ? -top : v; }

/* A source now: 0 to FULL for the envelopes, the velocity and aftertouch, -FULL to FULL for the others */
static int32_t source(uint32_t s)
{
    if (s <= S_LFO3) {
        int32_t v = wave_value(s - 1) >> 16;
        int32_t back = X.outside[N_REVERSED - S_OUTSIDE] << (31 - s) >> 31;     /* -1: reversed. It's times 4, so LFO2 has bit 2. */
        return (v ^ back) - back;
    }
    if (s == S_ENV1) {
        uint32_t v = AMP_EG;                            /* a sounding voice doesn't go below a quarter */
        return v < 0x40000000 ? 0 : ((v - 0x40000000) >> 16) * 2 / 3;
    }
    if (s == S_ENV2)
        return mod_eg(FULL);
    if (s == S_VELOCITY)
        return X.velocity * 258;
    if (s == S_RANDOM)
        return limited((int32_t)X.random >> 16, FULL);
    if (s == S_VOICE)                                   /* the four voices at equal distances */
        return ((int32_t)NUMBER * 2 - 3) * (FULL / 3);
    if (s >= S_OUTSIDE)
        return X.outside[s - S_OUTSIDE];
    return limited(((int32_t)NOTE_PITCH - MIDDLE_C) * 2, FULL);
}

/* How far a destination goes at the source's full value, 8192 for the whole way of a knob. Pitches have a curve, so
   that small amounts are fine enough: 4 octaves at most. */
static int32_t gain(uint32_t to, int32_t amount)
{
    if (to <= D_PITCH2 || to == D_MPITCH)
        return amount * (amount < 0 ? -amount : amount) * 4 / (85 * 256);
    return amount * 512 / 511;
}

static void work(uint32_t start)
{
    int32_t sum[PARTS];
    uint32_t used = 0;
    for (volatile int32_t *p = sum; p < sum + PARTS; p++)
        *p = 0;
    /* The slots that move an amount come first, so the others have it at once. An amount that moves one of those
       comes a pass later. */
    for (uint32_t n = 0; n < 2 * SLOTS; n++) {
        uint32_t i = n % SLOTS, to = X.slot[i].to;
        int32_t v;
        if (!to || (to - D_AMOUNT < SLOTS) != (n < SLOTS))
            continue;
        used = 1;
        v = limited(X.slot[i].amount + (n < SLOTS ? X.now[AMOUNT + i] : limited(sum[AMOUNT + i], FULL)), 511 * 16);
        v = source(X.slot[i].source) * gain(to, v) >> 15;
        if (to <= D_PITCH2) {
            if (to != D_PITCH2)
                sum[PITCH1] += v;
            if (to != D_PITCH1)
                sum[PITCH2] += v;
        } else
            sum[to - D_SHAPE1 + SHAPE1] += v;
    }
    for (uint32_t i = 0; i < PARTS; i++) {
        int32_t v = limited(sum[i], FULL);
        if (v == X.now[i])
            continue;
        if (SILENT && !start && !PLAYING && i - RATE >= 3 && i - AMOUNT >= SLOTS) {
            used = 1;                                   /* silent: only the LFOs' rates and the amounts. The rest comes with a note. */
            continue;
        }
        if (SHIFTS && i == MSHIFT) {                           /* at most every ms: a user oscillator may have much to do for it */
            if (!start && TIME - X.shifted < 84000) {
                used = 1;
                continue;
            }
            X.shifted = TIME;
        }
        X.now[i] = v;
        if (i <= PITCH2)
            new_pitch(0, i);
        else if (i <= SHAPE2)
            new_shape(i - SHAPE1, SHAPE(i - SHAPE1));
        else if (i == CUTOFF)
            new_cutoff(0, start);
        else if (i == RESO)
            new_resonance(RESONANCE);
        else if (i == XMOD)
            new_cross(VCO1_WAVE, CROSS);
        else if (i < LEVELS)
            lfo_turned(i - RATE);
        else if (i < MLEVEL) {
            uint32_t k = i - LEVELS;
            if (start)
                level_at_once(k, h_m_level(k, LEVEL(k), 0));
            else
                korg_level(0, k, LEVEL(k));
        } else if (i == MLEVEL)
            multi_level(MULTI_LEVEL);
        else if (i == MPITCH)
            new_pitch(0, 2);
        else if (i == MSHAPE)
            MULTI_SHAPE = (uint32_t)(v > 8191 ? 8191 : v < -8192 ? -8192 : v) << 18;     /* 8192: an LFO with all its INT */
        else if (i == AMP)
            new_amp(0);
        else if (SHIFTS && i == MSHIFT)
            multi_parameter(7, MULTI_SHIFT);
    }
    X.on = used;                                        /* the sums of an emptied slot are 0 again by now */
}

/* How far LFO n's RATE knob is turned, 8192 for its whole way */
int32_t matrix_rate(uint32_t n) { return X.now[RATE + n]; }

/* In every pass of the main loop */
void matrix_loop(void)
{
    uint32_t now;
    if (!X.on || (!SILENT && !PLAYING))
        return;
    now = TIME;
    if (now - X.last < 8400)                            /* 0.1 ms */
        return;
    X.last = now;
    work(0);
}

/* A note starts: Korg's code has taken in its values, and the control interrupt doesn't run yet */
__attribute__((used)) void matrix_note(void)
{
    X.random = (X.random ^ X.random >> 15 ^ TIME ^ (uint32_t)NUMBER << 24) * 0x2C1B3C6D + 0x3C6EF35F;
    X.velocity = FLAGS >> 7 & 127;                      /* also for a slot that comes while the note sounds */
    if (X.on)
        work(1);
}

__attribute__((used)) void matrix_slot(const uint8_t *p)
{
    uint32_t n = p[2], to = p[4];
    int32_t amount = (p[5] | p[6] << 7) - 512;
    if (n >= S_OUTSIDE && n <= N_REVERSED) {
        X.outside[n - S_OUTSIDE] = ((p[3] | p[4] << 7) - 0x2000) * 4;
        return;
    }
    X.on = 1;
    if (n >= SLOTS) {                                       /* N_EMPTY */
        for (n = 0; n < SLOTS; n++)
            X.slot[n].to = 0;
        return;
    }
    if (!p[3] || p[3] >= SOURCES || !to || to >= DESTINATIONS || amount < -511 || amount > 511)
        to = 0;
    X.slot[n].source = p[3];
    X.slot[n].to = to;
    X.slot[n].amount = amount * 16;
}
