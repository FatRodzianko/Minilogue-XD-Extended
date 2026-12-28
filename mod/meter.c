/* Load meter for the test build: how long the effects take for each block of 64 samples.

   Two DMA interrupts, one for the block coming in and one for the block going out, each set a
   bit in Korg's flags. With both set, the audio task runs the effects and then clears them. The
   next block's first interrupt comes 1.33 ms after this one's. If its bit is still set by then,
   the effects weren't done: the block is late.

   SHIFT + EG INT shows the longest time since the last look, in percent of those 1.33 ms, and
   the number of late blocks. */
#include "mod.h"

#define CYCLES (*(volatile u32 *)0xE0001004)                   /* the processor's cycle counter */
#define CYCLES_ON (*(volatile u32 *)0xE0001000)
#define TRACE_ON (*(volatile u32 *)0xE000EDFC)
#define AUDIO_STATE (*(volatile u8 *)0x20000160)               /* 2 or 3: the effects run */
#define AUDIO_FLAGS (*(volatile u8 *)0x2000017C)

enum { BLOCK = 240000 / 100, LOOK_AGAIN = 1500 };              /* cycles per percent; blocks, 2 seconds */

typedef struct {
    volatile u32 start, running, counted, longest, late, blocks;
    u32 seen, shown_longest, shown_late;
} Meter;
#define M (*(Meter *)0x20015940)                               /* unused RAM, cleared at start-up */

void meter_arrived(u32 bit)
{
    u32 now, flags = AUDIO_FLAGS & 3;
    if (!(CYCLES_ON & 1)) {
        TRACE_ON |= 1 << 24;
        CYCLES_ON |= 1;
    }
    now = CYCLES;
    if (AUDIO_STATE != 2 && AUDIO_STATE != 3)
        M.running = 0;
    else if (!flags) {
        M.start = now;
        M.running = 1;
        M.counted = 0;
    } else if (flags & bit && M.running && !M.counted) {
        M.counted = 1;                                         /* once per block */
        M.late++;
    }
}

void meter_done(void)
{
    u32 t = CYCLES - M.start;
    if (M.running && t > M.longest)
        M.longest = t;
    M.running = 0;
    M.blocks++;
}

static char *text(char *to, const char *s)
{
    while (*s)
        *to++ = *s++;
    *to = 0;
    return to;
}

static u32 cap(u32 v, u32 most) { return v > most ? most : v; }  /* both have to fit on the line */

void meter_show(void)
{
    char load[12], late[12], *p;
    u32 now = M.blocks;
    if (!M.seen || now - M.seen > LOOK_AGAIN) {                /* a new look, not the knob still turning */
        M.shown_longest = cap((M.longest + BLOCK - 1) / BLOCK, 199);
        M.shown_late = cap(M.late, 99);
        M.longest = M.late = 0;
    }
    M.seen = now ? now : 1;
    p = text(load, "CPU ");
    number(p, M.shown_longest);
    while (*p)
        p++;
    text(p, "%");
    p = text(late, "LATE ");
    number(p, M.shown_late);
    popup(12, load, late, 0);
}
