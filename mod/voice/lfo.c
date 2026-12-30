/* The voice chip's side of LFO2: its commands and settings. The sound is made in hooks.s.
 *
 * Commands (after the voice mask and the command number, 7 bits per byte, low bits first).
 * n = 0 is LFO2.
 *   0x06  n, rate (4 bytes)                        as Korg's 0x38
 *   0x07  n, pitch (3), cutoff (2), shape (2)      as Korg's 0x39, but only one of them may be on
 *   0x08  n, bits 0-1 wave, 2 one-shot (as Korg's 0x3A), 3 restart at every note
 *   0x09  n, targets                               as Korg's 0x4D
 *   0x0A  n                                        restart now
 * Version 2 has more. n = 2 is LFO1 there, and bits 4 and 5 of 0x08 are RANDOM and GLIDE.
 *   0x0A  n                                        with a random wave: its cycle has ended
 *   0x0C  n, value (4 bytes)                       restart a random wave, with this value
 *   0x0D  2, flags GLIDE or REVERSE                what LFO1's wave 3 is
 *   0x0E  LFO2 on LFO1 (2 bytes), LFO1 on LFO2      one's INT, as the other's rate is its target, + 512
 *
 * LFO2 has one target at a time, as LFO1 has on the panel. That keeps the control interrupt short.
 * If a packet holds several amounts, the first one counts, in the order pitch, shape, cutoff.
 */
#include <stddef.h>
#include <stdint.h>

#define B(a) (*(volatile uint8_t *)(a))
#define W(a) (*(volatile uint32_t *)(a))
#define I(a) (*(volatile int32_t *)(a))

/* For the interrupt, in gaps of Korg's records. The same as in lfo.inc. */
#define CTL 0x20008910u
#define AMOUNT I(CTL - 4)
#define PHASE W(CTL + 4)
#define RATE W(CTL + 8)
#define OUT I(CTL + 12)
#define KIND B(CTL + 0x60 + 6)
#define MODE B(CTL + 0x60 + 7)
enum { K_NONE, K_FOLLOW, K_CUTOFF, K_PITCH, K_MPITCH, K_SHAPE, K_MSHAPE };
enum { WAVE = 3, ONESHOT = 4, STOPPED = 8, RANDOM = 16, GLIDE = 32, REVERSE = 64 };
#define VCO(k) (0x20008850u + 0x60 * (k))
#define ON_PITCH(k) B(VCO(k) + 0x12)
#define ON_SHAPE(k) B(VCO(k) + 0x13)

#ifdef PLUS
enum { FOLLOWED = ONESHOT | RANDOM };
#else
enum { FOLLOWED = ONESHOT };
#endif

/* For the main loop only */
typedef struct {
    uint8_t keysync, start;                             /* start: MODE at a restart, wave and one-shot */
    uint8_t targets, kind;                              /* kind: K_CUTOFF, K_PITCH or K_SHAPE, 0 without an amount */
    int32_t amount;
} Lfo;
#define L (*(volatile Lfo *)0x2000DC00)
_Static_assert(offsetof(Lfo, keysync) == 0 && offsetof(Lfo, start) == 1, "must match lfo.inc");

#ifdef PLUS
/* The random waves. The voice draws each value from the last one when its cycle ends. The main chip's restart
 * comes a little before or after that, and must not draw another one. With voice sync the main chip computes
 * the same row and sends the value, so that the voices can't drift apart. Without it, "the cycle has ended"
 * is enough: one short packet for all voices, where a value for each would keep the audio interrupt waiting. */
typedef struct {
    int32_t x;                                          /* this cycle's value, 28 bits, at the top */
    int32_t from;                                       /* half the value a glide started from */
    uint8_t flags;                                      /* LFO1 only: GLIDE, REVERSE */
} Random;
#define R ((volatile Random *)0x2000DC20)               /* LFO2, then LFO1 */
_Static_assert(offsetof(Random, from) == 4 && offsetof(Random, flags) == 8 && sizeof(Random) == 12, "must match lfo.inc");
/* One LFO on the other's rate, as if it turned the other's RATE knob. The main loop works out the new rate, so the
 * control interrupt has nothing to do for it. */
typedef struct {
    uint32_t base[2], at[2];                            /* LFO1's and LFO2's own rate, and where that is on the knob */
    int32_t strength[2];                                /* how far the other one turns it, in knob steps. 0: not at all */
    uint32_t last;                                      /* when this was done */
} Routes;
#define M (*(volatile Routes *)0x2000DC38)
#define LFO1(o) (0x20008970u + (o))                     /* 0 wave, 4 one-shot, 5 running, 0x14 rate, 0x18 phase */
#define korg_rate FN(0x08002342, void (*)(const uint8_t *))
#define TIME W(0x40000C24)                              /* TIM5 counts at 84 MHz */
#define korg_leds FN(0x08001774, void (*)(void))
#endif

#define IRQ_ON (*(volatile uint32_t *)0x42200180)       /* Korg's switch for the control interrupt */
#define FOLD 16u        /* set in the address of the shape curves that fold back up below 0 */
#define FN(a, t) ((t)((a) | 1))
#define new_pitch FN(0x08002514, void (*)(int, int))
#define new_shape FN(0x08000E9A, void (*)(int, int))
#define korg_amounts FN(0x0800236C, void (*)(const uint8_t *))
#define korg_targets FN(0x0800243C, void (*)(const uint8_t *))
#define stored_shape(k) (*(volatile uint16_t *)(0x20009E40u + 0x1C * (k)))
#define stored_row(k) W(0x20009E54u + 0x1C * (k))

static uint32_t bits(const uint8_t *p, int n)
{
    uint32_t v = 0;
    while (n--)
        v = v << 7 | (p[n] & 0x7F);
    return v;
}

/* 0x08000F06, was "set the shape curve of VCO k". Korg uses the clamping curve when LFO1 is
 * square and the folding one otherwise. With LFO2 on this VCO's shape, only the LFOs that move
 * the shape count, and one square is enough for the clamping curve. */
__attribute__((used)) void lfo_row(uint32_t k, uint32_t row)
{
    if (k >= 2)
        return;
    if (ON_SHAPE(k)) {
        uint32_t lfo1 = B(VCO(k) + 0x11) && W(0x20008980);
        row = L.start & WAVE && (!lfo1 || row & FOLD) ? row | FOLD : row & ~FOLD;
    }
    W(VCO(k) + 0x48) = row;
}

static void rows(void)
{
    for (uint32_t k = 0; k < 2; k++)
        lfo_row(k, stored_row(k));
}

/* What the interrupt has to do. One that has no amount is skipped, but a one-shot is still followed,
 * so that it's over when it should be. */
static void set_kind(void)
{
    uint32_t k = L.kind;
    if (!k)
        k = L.start & FOLLOWED ? K_FOLLOW : K_NONE;
    else if ((k == K_PITCH && L.targets & 4) || (k == K_SHAPE && L.targets & 0x20))
        k++;                                            /* the multi engine's as well */
    KIND = k;
}

/* Amount or targets changed */
static void apply(uint32_t kind, int32_t amount, uint32_t targets)
{
    IRQ_ON = 0;
    if (kind != L.kind)                                 /* so that nothing old is used */
        OUT = 0;
    L.kind = kind;
    L.amount = AMOUNT = amount;
    L.targets = targets;
    for (int i = 0; i < 2; i++) {
        ON_PITCH(i) = kind == K_PITCH && targets >> i & 1;
        ON_SHAPE(i) = kind == K_SHAPE && targets >> (3 + i) & 1;
    }
    set_kind();
    rows();
    IRQ_ON = 1;
    /* where no LFO is left, Korg's code sets the plain value again */
    for (int i = 0; i < 2; i++) {
        new_pitch(0, i);
        new_shape(i, stored_shape(i));
    }
    new_pitch(0, 2);
}

#ifdef PLUS
/* What the RATE knob does, as a few straight lines: knob, and rate as the interrupt takes it. Where the knob
 * stands comes from the rate by the same lines, so without a modulation nothing changes, also in BPM mode. */
enum { KNOB = 16 };                                     /* a knob step is 1 << 16 here */
static const struct { uint16_t knob; uint32_t rate; } CURVE[] = {
    {0, 1060}, {232, 26818}, {248, 33860}, {328, 106488}, {640, 541012}, {832, 1077884}, {928, 1621382},
    {976, 2163846}, {1023, 2939598}};
enum { LAST = sizeof CURVE / sizeof *CURVE - 1 };

static uint32_t knob_of(uint32_t rate)
{
    uint32_t i = 1, a, d;
    if (rate <= CURVE[0].rate)
        return 0;
    if (rate >= CURVE[LAST].rate)
        return (uint32_t)CURVE[LAST].knob << KNOB;
    while (rate > CURVE[i].rate)
        i++;
    a = (rate - CURVE[i - 1].rate) * (CURVE[i].knob - CURVE[i - 1].knob);
    d = CURVE[i].rate - CURVE[i - 1].rate;
    return ((CURVE[i - 1].knob + a / d) << KNOB) + ((a % d << 11) / d << (KNOB - 11));
}

static uint32_t rate_at(int32_t knob)
{
    uint32_t i = 1, k = knob < 0 ? 0 : knob, a;
    if (k >= (uint32_t)CURVE[LAST].knob << KNOB)
        return CURVE[LAST].rate;
    while (k >= (uint32_t)CURVE[i].knob << KNOB)
        i++;
    k -= (uint32_t)CURVE[i - 1].knob << KNOB;
    a = ((CURVE[i].rate - CURVE[i - 1].rate) << 10) / (CURVE[i].knob - CURVE[i - 1].knob);
    return CURVE[i - 1].rate + (uint32_t)((uint64_t)k * a >> (KNOB + 10));
}

static void set_rate(uint32_t n, uint32_t rate) { *(n ? &RATE : &W(LFO1(0x14))) = rate; }

static void set_base(uint32_t n, uint32_t rate)
{
    M.base[n] = rate;
    M.at[n] = knob_of(rate);
}

__attribute__((used)) void lfo1_rate(const uint8_t *p)
{
    korg_rate(p);
    set_base(0, W(LFO1(0x14)));
}

/* LFO n's wave now, from its phase, as the interrupt computes it. The interrupt can come in between: then this is
 * wrong until the next time, which can't be heard. */
static int32_t wave_value(uint32_t n)
{
    volatile Random *r = R + !n;
    uint32_t phase = n ? PHASE : W(LFO1(0x18)), mode = n ? MODE : B(LFO1(0));
    if (!n) {
        if (!B(LFO1(5)))                                /* a one-shot that's over */
            return 0;
        if (mode == 3)
            mode = r->flags & REVERSE ? REVERSE : RANDOM | r->flags;
    }
    if (mode & STOPPED)
        return 0;
    if (mode & REVERSE)
        return phase ^ 0x80000000;
    if (mode & RANDOM) {
        int32_t from = r->from, x = r->x;
        return mode & GLIDE ? (from + (int32_t)((int64_t)((x >> 1) - from) * phase >> 32)) * 2 : x;
    }
    mode &= WAVE;
    if (mode == 2)
        return phase ^ 0x7FFFFFFF;
    if (!mode)
        return phase >> 31 ? -0x7FFFFFFF - 1 : 0x7FFFFFFF;
    return (int32_t)((phase ^ phase << 1) >> 31 ? phase ^ 0x7FFFFFFF : phase) * 2;
}

/* In every pass of the main loop, before Korg's work for the LEDs */
__attribute__((used)) void lfo_rates(void)
{
    if (M.strength[0] | M.strength[1]) {
        uint32_t now = TIME;
        if (now - M.last >= 8400) {                     /* 0.1 ms */
            int32_t turn[2];
            M.last = now;
            for (uint32_t n = 0; n < 2; n++)            /* both from the same moment */
                turn[n] = M.strength[n] ? (int64_t)M.strength[n] * wave_value(!n) >> (31 - KNOB) : 0;
            for (uint32_t n = 0; n < 2; n++)
                if (M.strength[n])
                    set_rate(n, rate_at(M.at[n] + turn[n]));
        }
    }
    korg_leds();
}
#endif

__attribute__((used)) void lfo_rate(const uint8_t *p)
{
    if (!p[2]) {
        RATE = bits(p + 3, 4) * 2;
#ifdef PLUS
        set_base(1, RATE);
#endif
    }
}

__attribute__((used)) void lfo_amounts(const uint8_t *p)
{
    int32_t pitch = (int32_t)(bits(p + 3, 3) << 11) >> 10;
    int32_t cutoff = ((int32_t)bits(p + 6, 2) - 0x1000) * 2;
    int32_t shape = bits(p + 8, 2);
    if (p[2])
        return;
    if (!shape)
        shape = 1;      /* the lowest value would overflow in the multi engine, as LFO1's does */
    shape = (shape - 0x1000) * 4;
    apply(pitch ? K_PITCH : shape ? K_SHAPE : cutoff ? K_CUTOFF : 0, pitch ? pitch : shape ? shape : cutoff, L.targets);
}

__attribute__((used)) void lfo_wave(const uint8_t *p)
{
    if (p[2] || (p[3] & WAVE) == 3)
        return;
    IRQ_ON = 0;
    L.keysync = p[3] >> 3 & 1;
#ifdef PLUS
    L.start = MODE = p[3] & (WAVE | ONESHOT | RANDOM | GLIDE);
#else
    L.start = MODE = p[3] & (WAVE | ONESHOT);
#endif
    set_kind();
    rows();
    IRQ_ON = 1;
}

__attribute__((used)) void lfo_targets(const uint8_t *p)
{
    if (!p[2])
        apply(L.kind, L.amount, p[3] & 0x3F);
}

#ifdef PLUS
static void restart_random(uint32_t n, uint32_t given, int32_t x)
{
    volatile Random *r = R + (n == 2);
    volatile uint32_t *phase = n ? &W(LFO1(0x18)) : &PHASE;
    int32_t from;
    IRQ_ON = 0;
    from = r->from;                                     /* a glide goes on from where it is */
    r->from = from + (int32_t)((int64_t)((r->x >> 1) - from) * *phase >> 32);
    if (given)
        r->x = x;
    else if (*phase >> 29)                              /* in the first eighth it has just drawn one itself */
        r->x = (uint32_t)r->x * 1664525 + (1013904223u << 4);
    *phase = 0;
    IRQ_ON = 1;
}
#endif

__attribute__((used)) void lfo_restart(const uint8_t *p)
{
#ifdef PLUS
    if (p[2] == 2 || (!p[2] && MODE & RANDOM)) {
        restart_random(p[2], 0, 0);
        return;
    }
#endif
    if (!p[2]) {
        PHASE = 0;                                      /* first, or an old phase could end a one-shot at once */
        MODE = L.start;
    }
}

/* Commands 0x39 and 0x4D: LFO1's part in the shape may have changed */
__attribute__((used)) void lfo1_amounts(const uint8_t *p)
{
    korg_amounts(p);
    rows();
}

__attribute__((used)) void lfo1_targets(const uint8_t *p)
{
    korg_targets(p);
    rows();
}

#ifdef PLUS
__attribute__((used)) void lfo_routes(const uint8_t *p)
{
    int32_t d[2] = {(int32_t)bits(p + 2, 2) - 512, (int32_t)bits(p + 4, 2) - 512};
    if (d[0] < -511 || d[0] > 511 || d[1] < -511 || d[1] > 511)
        return;
    for (int i = 0; i < 2; i++) {
        M.strength[i] = d[i];
        if (!d[i] && M.base[i])
            set_rate(i, M.base[i]);
    }
}

__attribute__((used)) void lfo_random(const uint8_t *p)
{
    if (!(p[2] & ~2))
        restart_random(p[2], 1, (int32_t)(bits(p + 3, 4) << 4));
}

__attribute__((used)) void lfo1_shape(const uint8_t *p)
{
    if (p[2] != 2)
        return;
    IRQ_ON = 0;
    R[1].flags = p[3] & (GLIDE | REVERSE);
    B(LFO1(5)) = 1;                                     /* a one-shot that was over would stay silent */
    IRQ_ON = 1;
}
#endif
