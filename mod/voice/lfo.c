/* The voice chip's side of LFO2: its commands and settings. The sound is made in hooks.s.
 *
 * Commands (after the voice mask and the command number, 7 bits per byte, low bits first).
 * n = 0 is LFO2. A third LFO would be n = 1, so it needs no new commands.
 *   0x06  n, rate (4 bytes)                        as Korg's 0x38
 *   0x07  n, pitch (3), cutoff (2), shape (2)      as Korg's 0x39
 *   0x08  n, bits 0-1 wave, 2 one-shot (as Korg's 0x3A), 3 restart at every note
 *   0x09  n, targets                               as Korg's 0x4D
 *   0x0A  n                                        restart now
 */
#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint8_t on_pitch[2], on_shape[2], on_mpitch, on_mshape; /* target chosen and amount not 0 */
    uint8_t wave, oneshot, running, keysync, targets, busy;
    uint32_t phase, rate;
    int32_t a_pitch, a_cutoff, a_shape, o_pitch, o_shape;
} Lfo;

#define COUNT 1
#define lfos ((volatile Lfo *)0x2000DC00)
#define IRQ_ON (*(volatile uint32_t *)0x42200180)       /* Korg's switch for the control interrupt */
#define VCO(k) (0x20008850u + 0x60 * (k))
#define FOLD 16u        /* set in the address of the shape curves that fold back up below 0 */
#define B(a) (*(volatile uint8_t *)(a))
#define W(a) (*(volatile uint32_t *)(a))
#define FN(a, t) ((t)((a) | 1))
#define new_pitch FN(0x08002514, void (*)(int, int))
#define new_shape FN(0x08000E9A, void (*)(int, int))
#define korg_amounts FN(0x0800236C, void (*)(const uint8_t *))
#define korg_targets FN(0x0800243C, void (*)(const uint8_t *))
#define stored_shape(k) (*(volatile uint16_t *)(0x20009E40u + 0x1C * (k)))
#define stored_row(k) W(0x20009E54u + 0x1C * (k))

_Static_assert(offsetof(Lfo, wave) == 6 && offsetof(Lfo, keysync) == 9 && offsetof(Lfo, busy) == 11 && offsetof(Lfo, phase) == 12
               && offsetof(Lfo, rate) == 16 && offsetof(Lfo, a_shape) == 28
               && offsetof(Lfo, o_shape) == 36, "must match lfo.inc");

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
    if (lfos->on_shape[k]) {
        uint32_t lfo1 = B(VCO(k) + 0x11) && W(0x20008980);
        row = lfos->wave && (!lfo1 || row & FOLD) ? row | FOLD : row & ~FOLD;
    }
    W(VCO(k) + 0x48) = row;
}

/* The interrupt skips an LFO that has no amount. A one-shot is still followed, so that it's over
 * when it should be. */
static void set_busy(volatile Lfo *l)
{
    l->busy = l->a_pitch || l->a_cutoff || l->a_shape || l->oneshot;
}

static void rows(void)
{
    for (uint32_t k = 0; k < 2; k++)
        lfo_row(k, stored_row(k));
}

/* Amounts or targets changed */
static void apply(volatile Lfo *l, int32_t pitch, int32_t cutoff, int32_t shape, uint32_t targets)
{
    IRQ_ON = 0;
    l->a_pitch = pitch;
    l->a_cutoff = cutoff;
    l->a_shape = shape;
    l->targets = targets;
    for (int i = 0; i < 2; i++) {
        l->on_pitch[i] = pitch && targets >> i & 1;
        l->on_shape[i] = shape && targets >> (3 + i) & 1;
    }
    if (!pitch)         /* so that nothing old is used when it comes back on */
        l->o_pitch = 0;
    if (!shape)
        l->o_shape = 0;
    l->on_mpitch = targets >> 2 & 1;
    l->on_mshape = targets >> 5 & 1;
    set_busy(l);
    rows();
    IRQ_ON = 1;
    /* where no LFO is left, Korg's code sets the plain value again */
    for (int i = 0; i < 2; i++) {
        new_pitch(0, i);
        new_shape(i, stored_shape(i));
    }
    new_pitch(0, 2);
}

static volatile Lfo *pick(const uint8_t *p)
{
    return p[2] < COUNT ? lfos + p[2] : 0;
}

__attribute__((used)) void lfo_rate(const uint8_t *p)
{
    volatile Lfo *l = pick(p);
    if (l)
        l->rate = bits(p + 3, 4) * 2;
}

__attribute__((used)) void lfo_amounts(const uint8_t *p)
{
    volatile Lfo *l = pick(p);
    int32_t shape = bits(p + 8, 2);
    if (!shape)
        shape = 1;      /* the lowest value would overflow in the multi engine, as LFO1's does */
    if (l)
        apply(l, (int32_t)(bits(p + 3, 3) << 11) >> 10, ((int32_t)bits(p + 6, 2) - 0x1000) * 2,
              (shape - 0x1000) * 4, l->targets);
}

__attribute__((used)) void lfo_wave(const uint8_t *p)
{
    volatile Lfo *l = pick(p);
    if (!l || (p[3] & 3) == 3)
        return;
    l->keysync = p[3] >> 3 & 1;
    IRQ_ON = 0;
    l->wave = p[3] & 3;
    l->oneshot = p[3] >> 2 & 1;
    l->running = 1;
    set_busy(l);
    rows();
    IRQ_ON = 1;
}

__attribute__((used)) void lfo_targets(const uint8_t *p)
{
    volatile Lfo *l = pick(p);
    if (l)
        apply(l, l->a_pitch, l->a_cutoff, l->a_shape, p[3] & 0x3F);
}

__attribute__((used)) void lfo_restart(const uint8_t *p)
{
    volatile Lfo *l = pick(p);
    if (l) {
        l->phase = 0;
        l->running = 1;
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
