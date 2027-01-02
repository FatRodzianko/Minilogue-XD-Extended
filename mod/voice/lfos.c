/* Version 2: the voice chip's side of LFO2 and LFO3: their commands and settings. The sound is made in tick.s.
 *
 * Commands (after the voice mask and the command number, 7 bits per byte, low bits first).
 * n = 0 is LFO2, 1 is LFO3, 2 is LFO1.
 *   0x06  n, rate (4 bytes)                        as Korg's 0x38
 *   0x07  n, pitch (3), cutoff (2), shape (2)      as Korg's 0x39, but only one of them may be on
 *   0x08  n, bits 0-1 wave, 2 one-shot (as Korg's 0x3A), 3 restart at every note, 4 RANDOM, 5 GLIDE,
 *                                                 6 the program doesn't use it (only LFO3)
 *   0x09  n, targets                               as Korg's 0x4D
 *   0x0A  n                                        restart now. With a random wave: its cycle has ended
 *   0x0C  n, value (4 bytes)                       restart a random wave, with this value
 *   0x0D  2, flags GLIDE or REVERSE                what LFO1's wave 3 is
 *   0x0E  for LFO1, LFO2 and LFO3 (2 bytes each): INT + 512, and at bit 10 the LFO (0-2) whose rate it moves
 *
 * LFO2 and LFO3 have one target at a time, as LFO1 has on the panel. That keeps the control interrupt short.
 * If a packet holds several amounts, the first one counts, in the order pitch, shape, cutoff.
 */
#include <stddef.h>
#include <stdint.h>

int32_t wave_value(uint32_t n);                         /* for the matrix as well */
void lfo_turned(uint32_t n);
void matrix_loop(void);                                 /* matrix.c */
int32_t matrix_rate(uint32_t n);

#define B(a) (*(volatile uint8_t *)(a))
#define W(a) (*(volatile uint32_t *)(a))
#define I(a) (*(volatile int32_t *)(a))

/* For the interrupt: LFO2's in gaps of Korg's records, LFO3's in RAM of its own. The same as in lfos.inc. */
#define CTL 0x20008910u
#define L3 0x2000DC38u
#define AMOUNT(n) I((n) ? L3 + 20 : CTL - 4)
#define PHASE(n) W((n) ? L3 + 12 : CTL + 4)
#define RATE(n) W((n) ? L3 + 16 : CTL + 8)
#define OUT(n) I((n) ? L3 + 32 : CTL + 12)
#define KIND(n) B((n) ? L3 + 24 : CTL + 0x60 + 6)
#define MODE(n) B((n) ? L3 + 25 : CTL + 0x60 + 7)
enum { K_NONE, K_FOLLOW, K_CUTOFF, K_PITCH, K_MPITCH, K_SHAPE, K_MSHAPE };
enum { WAVE = 3, ONESHOT = 4, STOPPED = 8, RANDOM = 16, GLIDE = 32, REVERSE = 64, UNUSED = 64 };
#define ADDS(k) I(L3 + 24 + 4 * (k))                     /* by the bits of ON_PITCH and ON_SHAPE */
#define SHARE B(L3 + 26)                                /* 1, 2: LFO3 goes with LFO2's OUT, see lfos.inc */
#define LFO3_USED B(CTL - 0x64)                         /* otherwise the interrupt leaves it out */
#define VCO(k) (0x20008850u + 0x60 * (k))
#define ON_PITCH(k) B(VCO(k) + 0x12)                     /* bit 0: LFO2, bit 1: LFO3 */
#define ON_SHAPE(k) B(VCO(k) + 0x13)

enum { FOLLOWED = ONESHOT | RANDOM };

/* For the main loop only */
typedef struct {
    uint8_t keysync, start;                             /* start: MODE at a restart, wave and one-shot */
    uint8_t targets, kind;                              /* kind: K_CUTOFF, K_PITCH or K_SHAPE, 0 without an amount */
    int32_t amount;
} Lfo;
#define L ((volatile Lfo *)0x2000DC00)                  /* LFO2, LFO3 */
_Static_assert(offsetof(Lfo, keysync) == 0 && offsetof(Lfo, start) == 1 && sizeof(Lfo) == 8, "must match lfos.inc");

/* The random waves. The voice draws each value from the last one when its cycle ends. The main chip's restart
 * comes a little before or after that, and must not draw another one. With voice sync the main chip computes
 * the same row and sends the value, so that the voices can't drift apart. Without it, "the cycle has ended"
 * is enough: one short packet for all voices, where a value for each would keep the audio interrupt waiting. */
typedef struct {
    int32_t x;                                          /* this cycle's value, 28 bits, at the top */
    int32_t from;                                       /* half the value a glide started from */
    uint8_t flags;                                      /* LFO1 only: GLIDE, REVERSE */
} Random;
#define R(n) ((volatile Random *)((n) == 1 ? L3 : (n) ? 0x2000DC2C : 0x2000DC20))   /* by the commands' n */
_Static_assert(offsetof(Random, from) == 4 && offsetof(Random, flags) == 8 && sizeof(Random) == 12, "must match lfos.inc");
/* An LFO on another one's rate, as if it turned the other's RATE knob. The main loop works out the new rate, so the
 * control interrupt has nothing to do for it. Here 0 is LFO1, 1 LFO2 and 2 LFO3. */
typedef struct {
    uint32_t base[3], at[3];                            /* the LFO's own rate, and where that is on the knob */
    int32_t strength[3];                                /* how far this LFO turns the knob of... in knob steps. 0: not at all */
    uint8_t to[3], moved;                               /* ...that one. moved: a bit for each LFO whose knob is turned */
    uint32_t last;                                      /* when this was done */
} Routes;
#define M (*(volatile Routes *)0x2000DCE0)
_Static_assert(sizeof(Routes) <= 0x40, "the table of vectors follows");
#define LFO1(o) (0x20008970u + (o))                     /* 0 wave, 4 one-shot, 5 running, 0x14 rate, 0x18 phase */
#define korg_rate FN(0x08002342, void (*)(const uint8_t *))
#define TIME W(0x40000C24)                              /* TIM5 counts at 84 MHz */
#define korg_leds FN(0x08001774, void (*)(void))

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

/* LFO n moves the pitch or shape (kind) of VCO k */
static uint32_t moves(uint32_t n, uint32_t kind, uint32_t k)
{
    return L[n].kind == kind && L[n].targets >> (kind == K_SHAPE ? 3 + k : k) & 1;
}

/* 0x08000F06, was "set the shape curve of VCO k". Korg uses the clamping curve when LFO1 is
 * square and the folding one otherwise. With LFO2 or LFO3 on this VCO's shape, only the LFOs that move
 * the shape count, and one square is enough for the clamping curve. */
__attribute__((used)) void lfo_row(uint32_t k, uint32_t row)
{
    if (k >= 2)
        return;
    if (ON_SHAPE(k)) {
        uint32_t fold = !(B(VCO(k) + 0x11) && W(0x20008980)) || row & FOLD;
        for (uint32_t n = 0; n < 2; n++)
            if (moves(n, K_SHAPE, k) && !(L[n].start & WAVE))
                fold = 0;
        row = fold ? row | FOLD : row & ~FOLD;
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
static void set_kind(uint32_t n)
{
    uint32_t k = L[n].kind;
    if (!k)
        k = L[n].start & FOLLOWED ? K_FOLLOW : K_NONE;
    else if ((k == K_PITCH && L[n].targets & 4) || (k == K_SHAPE && L[n].targets & 0x20))
        k++;                                            /* the multi engine's as well */
    KIND(n) = k;
}

/* Amount or targets changed */
static void apply(uint32_t n, uint32_t kind, int32_t amount, uint32_t targets)
{
    uint32_t share = 0;
    IRQ_ON = 0;
    if (kind != L[n].kind)                              /* so that nothing old is used */
        OUT(SHARE == 2 ? 0 : n) = 0;
    L[n].kind = kind;
    L[n].amount = AMOUNT(n) = amount;
    L[n].targets = targets;
    if (L[1].kind >= K_PITCH)
        share = L[0].kind < K_PITCH ? 2 : L[0].kind == L[1].kind && !((L[0].targets ^ L[1].targets) & 0x1B);
    if (share != SHARE)
        OUT(1) = 0;
    SHARE = share;
    ADDS(1) = OUT(0);
    ADDS(3) = OUT(0) + OUT(1);
    for (int i = 0; i < 2; i++) {
        ON_PITCH(i) = moves(0, K_PITCH, i) | moves(1, K_PITCH, i) << !share;
        ON_SHAPE(i) = moves(0, K_SHAPE, i) | moves(1, K_SHAPE, i) << !share;
    }
    set_kind(n);
    rows();
    IRQ_ON = 1;
    /* where no LFO is left, Korg's code sets the plain value again */
    for (int i = 0; i < 2; i++) {
        new_pitch(0, i);
        new_shape(i, stored_shape(i));
    }
    new_pitch(0, 2);
}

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

static void set_rate(uint32_t n, uint32_t rate) { W(n ? n == 1 ? CTL + 8 : L3 + 16 : LFO1(0x14)) = rate; }

static void set_base(uint32_t n, uint32_t rate)
{
    M.base[n] = rate;
    M.at[n] = knob_of(rate);
    lfo_turned(n);
}

enum { PART = KNOB - 3 };                               /* the matrix's 8192 are the knob's whole way */

/* The rate that only the matrix moves, or nothing. If another LFO moves it too, lfo_rates does both. */
void lfo_turned(uint32_t n)
{
    int32_t turn = matrix_rate(n);
    if (!(M.moved >> n & 1) && M.base[n])
        set_rate(n, turn ? rate_at(M.at[n] + turn * (1 << PART)) : M.base[n]);
}

__attribute__((used)) void lfo1_rate(const uint8_t *p)
{
    korg_rate(p);
    set_base(0, W(LFO1(0x14)));
}

/* LFO n's wave now, from its phase, as the interrupt computes it. The interrupt can come in between: then this is
 * wrong until the next time, which can't be heard. */
int32_t wave_value(uint32_t n)
{
    uint32_t k = n ? n - 1 : 2;                         /* as in the commands */
    volatile Random *r = R(k);
    uint32_t phase = n ? PHASE(n - 1) : W(LFO1(0x18)), mode = n ? MODE(n - 1) : B(LFO1(0));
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
    if (M.moved) {
        uint32_t now = TIME;
        if (now - M.last >= 8400) {                     /* 0.1 ms */
            int32_t turn[3];
            M.last = now;
            for (uint32_t n = 0; n < 3; n++)
                turn[n] = matrix_rate(n) * (1 << PART);
            for (uint32_t n = 0; n < 3; n++)            /* all from the same moment. Two can move the same one. */
                if (M.strength[n])
                    turn[M.to[n]] += (int64_t)M.strength[n] * wave_value(n) >> (31 - KNOB);
            for (uint32_t n = 0; n < 3; n++)
                if (M.moved >> n & 1)
                    set_rate(n, rate_at(M.at[n] + turn[n]));
        }
    }
    matrix_loop();
    korg_leds();
}

__attribute__((used)) void lfo_rate(const uint8_t *p)
{
    uint32_t n = p[2];
    if (n > 1)
        return;
    RATE(n) = bits(p + 3, 4) * 2;
    set_base(n + 1, RATE(n));
}

__attribute__((used)) void lfo_amounts(const uint8_t *p)
{
    int32_t pitch = (int32_t)(bits(p + 3, 3) << 11) >> 10;
    int32_t cutoff = ((int32_t)bits(p + 6, 2) - 0x1000) * 2;
    int32_t shape = bits(p + 8, 2);
    if (p[2] > 1)
        return;
    if (!shape)
        shape = 1;      /* the lowest value would overflow in the multi engine, as LFO1's does */
    shape = (shape - 0x1000) * 4;
    apply(p[2], pitch ? K_PITCH : shape ? K_SHAPE : cutoff ? K_CUTOFF : 0, pitch ? pitch : shape ? shape : cutoff, L[p[2]].targets);
}

__attribute__((used)) void lfo_wave(const uint8_t *p)
{
    uint32_t n = p[2];
    if (n > 1 || (p[3] & WAVE) == 3)
        return;
    IRQ_ON = 0;
    if (n)
        LFO3_USED = !(p[3] & UNUSED);
    L[n].keysync = p[3] >> 3 & 1;
    L[n].start = MODE(n) = p[3] & (WAVE | ONESHOT | RANDOM | GLIDE);
    set_kind(n);
    rows();
    IRQ_ON = 1;
}

__attribute__((used)) void lfo_targets(const uint8_t *p)
{
    if (p[2] < 2)
        apply(p[2], L[p[2]].kind, L[p[2]].amount, p[3] & 0x3F);
}

static void restart_random(uint32_t n, uint32_t given, int32_t x)
{
    volatile Random *r = R(n);
    volatile uint32_t *phase = n == 2 ? &W(LFO1(0x18)) : &PHASE(n);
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

__attribute__((used)) void lfo_restart(const uint8_t *p)
{
    uint32_t n = p[2];
    if (n > 2)
        return;
    if (n == 2 || MODE(n) & RANDOM) {
        restart_random(n, 0, 0);
        return;
    }
    PHASE(n) = 0;                                       /* first, or an old phase could end a one-shot at once */
    MODE(n) = L[n].start;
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

__attribute__((used)) void lfo_routes(const uint8_t *p)
{
    uint32_t moved = 0, v[3];
    for (int i = 0; i < 3; i++) {
        v[i] = bits(p + 2 + 2 * i, 2);
        if (!(v[i] & 1023) || (v[i] >> 10) > 2)
            return;
        if ((v[i] & 1023) != 512)
            moved |= 1 << (v[i] >> 10);
    }
    for (int i = 0; i < 3; i++) {
        M.strength[i] = (int32_t)(v[i] & 1023) - 512;
        M.to[i] = v[i] >> 10;
    }
    M.moved = moved;
    for (int i = 0; i < 3; i++)
        lfo_turned(i);
}

__attribute__((used)) void lfo_random(const uint8_t *p)
{
    if (p[2] < 3)
        restart_random(p[2], 1, (int32_t)(bits(p + 3, 4) << 4));
}

__attribute__((used)) void lfo1_shape(const uint8_t *p)
{
    if (p[2] != 2)
        return;
    IRQ_ON = 0;
    R(2)->flags = p[3] & (GLIDE | REVERSE);
    B(LFO1(5)) = 1;                                     /* a one-shot that was over would stay silent */
    IRQ_ON = 1;
}
