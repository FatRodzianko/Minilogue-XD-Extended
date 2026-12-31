/* The voice chip's side of LFO2: its commands and settings. The sound is made in hooks.s.
 *
 * Commands (after the voice mask and the command number, 7 bits per byte, low bits first).
 * n = 0 is LFO2.
 *   0x06  n, rate (4 bytes)                        as Korg's 0x38
 *   0x07  n, pitch (3), cutoff (2), shape (2)      as Korg's 0x39, but only one of them may be on
 *   0x08  n, bits 0-1 wave, 2 one-shot (as Korg's 0x3A), 3 restart at every note
 *   0x09  n, targets                               as Korg's 0x4D
 *   0x0A  n                                        restart now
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
enum { WAVE = 3, ONESHOT = 4, STOPPED = 8 };
#define VCO(k) (0x20008850u + 0x60 * (k))
#define ON_PITCH(k) B(VCO(k) + 0x12)
#define ON_SHAPE(k) B(VCO(k) + 0x13)

/* For the main loop only */
typedef struct {
    uint8_t keysync, start;                             /* start: MODE at a restart, wave and one-shot */
    uint8_t targets, kind;                              /* kind: K_CUTOFF, K_PITCH or K_SHAPE, 0 without an amount */
    int32_t amount;
} Lfo;
#define L (*(volatile Lfo *)0x2000DC00)
_Static_assert(offsetof(Lfo, keysync) == 0 && offsetof(Lfo, start) == 1, "must match lfo.inc");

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
        k = L.start & ONESHOT ? K_FOLLOW : K_NONE;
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

__attribute__((used)) void lfo_rate(const uint8_t *p)
{
    if (!p[2])
        RATE = bits(p + 3, 4) * 2;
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
    L.start = MODE = p[3] & (WAVE | ONESHOT);
    set_kind();
    rows();
    IRQ_ON = 1;
}

__attribute__((used)) void lfo_targets(const uint8_t *p)
{
    if (!p[2])
        apply(L.kind, L.amount, p[3] & 0x3F);
}

__attribute__((used)) void lfo_restart(const uint8_t *p)
{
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
