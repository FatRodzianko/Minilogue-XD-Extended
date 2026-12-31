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
#ifdef PLUS
#define M (*(Meter *)0x20015990)                               /* after LFO2's variables, which are longer here */
#else
#define M (*(Meter *)0x20015940)                               /* unused RAM, cleared at start-up */
#endif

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

static void meter_show(void)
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

/* The voice chips' load. Each one measures itself (voice/meter.c). They are asked in turn, the way
   Korg asks them if a note has ended: one question at a time, on the one line they all answer on.

   LINK_BUSY is Korg's flag for an open question. If a voice doesn't answer (voice firmware without the
   meter, or a chip with no time left), the question is withdrawn, so Korg's own can go on, and the next
   voice is asked. The display then says FULL.

   Nothing is asked before all voices have been tuned once. Later they needn't all count as tuned:
   Korg's background tuning takes that mark from two of them, and a note leaves it so. */
#define LINK_BUSY    (*(volatile u8 *)0x2000BDED)
#define LINK_PAUSE   (*(volatile u16 *)0x2000BDF2)             /* 10 after an answer, then counts down */
#define VOICES_READY (*(volatile u8 *)0x2000BE04)              /* bit per voice: tuned */
#define PORT_OF      (*(volatile u8 *)0x2000BD98)              /* which serial port this module's voices are on */
#define PORT(k)      (0x2000A420 + 0x574 * (k))
#define EXPECTING(p) (*(volatile u8 *)((p) + 0x548))
#define EXPECTED(p)  (*(volatile u8 *)((p) + 0x549))
#define RECEIVED(p)  (*(volatile u8 *)((p) + 0x54A))
#define SENT_TO(p)   (*(volatile u16 *)((p) + 0x540))
#define QUEUED_TO(p) (*(volatile u16 *)((p) + 0x542))
#define QUEUE_OF(k)  (*(u32 *)(0x08068BF4 + 4 * (k)) + 12)
#define forget_received FN(0x08009D36, void, u32)
#define expect_answer FN(0x08028930, void, u32, u32)           /* (module, bytes) */
#define ask_voices   FN(0x0802818C, u32, u32, const u8 *, u32) /* (module, packet, size) */
#define osc_transfer FN(0x0802A218, u32, void)                 /* a user oscillator is being sent */

enum { ASK = 0x0B, EVERY = 100, GIVE_UP = 500, REST = 2000 };  /* rounds of the control task, 0.74 ms each */

typedef struct {
    u16 wait, load;                                            /* load in tenths of a percent */
    u8 voice, asked;
    u8 answered, silent, known;                                /* bit per voice. known: has answered before */
    u8 started, shown_silent, stale;                           /* stale: a withdrawn answer may still come */
    u32 late, seen, shown_load, shown_late, shown_all;
    u16 last_late[4];
    u16 korg_waits;                                            /* rounds that Korg's own question is open */
} Voices;
#ifdef PLUS
#define V (*(volatile Voices *)0x200159B8)
_Static_assert(sizeof(Meter) <= 0x28 && sizeof(Voices) <= 0x48, "the sending task's stack is at 0x20015A00");
#else
#define V (*(volatile Voices *)0x20015980)
#endif

/* Once per round of the control task, after Korg's own questions */
void voices_ask(void)
{
    u8 d[2];
    u32 k = PORT_OF, port = PORT(k);
    if (V.wait)
        V.wait--;
    if (V.asked && !LINK_BUSY) {                               /* a damaged answer: Korg's code has given up */
        V.asked = 0;
        V.wait = EVERY;
        return;
    }
    if (V.asked) {
        if (V.wait)
            return;
        EXPECTING(port) = 0;                                   /* no answer */
        EXPECTED(port) = 0;
        RECEIVED(port) = 0;
        forget_received(QUEUE_OF(k));
        LINK_PAUSE = 10;
        LINK_BUSY = 0;
        V.asked = 0;
        V.stale = 1;
        V.silent |= 1 << V.voice;
        V.voice = (V.voice + 1) & 3;
        V.wait = REST;
        return;
    }
    if (VOICES_READY == 15)
        V.started = 1;
    if (V.stale && !LINK_BUSY && !EXPECTING(port))
        forget_received(QUEUE_OF(k));                          /* or Korg would take it for its next answer */
    if (!LINK_BUSY)
        V.korg_waits = 0;
    else if (V.started && ++V.korg_waits > REST) {             /* a voice has no time even for that one */
        V.korg_waits = 0;
        V.silent |= 0x80;
    }
    if (!V.started || V.wait || LINK_BUSY || LINK_PAUSE > 8 || EXPECTING(port) || osc_transfer()
        || ((SENT_TO(port) - QUEUED_TO(port) - 1) & 0x3FF) < 64)
        return;
    d[0] = 0x80 | 1 << V.voice;
    d[1] = ASK;
    V.asked = 1;
    V.stale = 0;
    V.wait = GIVE_UP;
    LINK_BUSY = 1;
    forget_received(QUEUE_OF(k));
    expect_answer(0, 7);
    ask_voices(0, d, 2);
}

/* An answer, from the receiving task. Korg's code has cleared LINK_BUSY. */
void voices_answer(const u8 *d)
{
    u32 k = d[0] & 3, load = d[2] | d[3] << 7, late = d[4] | d[5] << 7;   /* k: the voice's number */
    if (!V.asked || k != V.voice)                              /* too late: it was withdrawn */
        return;
    if (V.known >> k & 1) {                                    /* the first one is about the start-up */
        if (load > V.load)
            V.load = load;
        V.late += (late - V.last_late[k]) & 0x3FFF;
    }
    V.last_late[k] = late;
    V.known |= 1 << k;
    V.answered |= 1 << k;
    V.voice = (k + 1) & 3;
    V.asked = 0;
    V.wait = EVERY;
}

static void voices_show(void)
{
    char load[12], late[12], *p;
    u32 now = M.blocks;
    if (!V.seen || now - V.seen > LOOK_AGAIN) {
        V.shown_load = cap((V.load + 9) / 10, 199);
        V.shown_late = cap(V.late, 99);
        V.shown_all = V.answered == 15;
        V.shown_silent = V.silent;
        V.load = V.late = V.answered = V.silent = 0;
    }
    V.seen = now ? now : 1;
    p = text(load, "VCE ");
    if (V.shown_silent)
        text(p, "FULL");                                       /* a voice had no time to answer */
    else if (V.shown_all) {
        number(p, V.shown_load);
        while (*p)
            p++;
        text(p, "%");
    } else
        text(p, "--");                                         /* not all have been asked since the last look */
    p = text(late, "LATE ");
#ifdef PLUS
    if (V.shown_silent && !V.shown_late)
        text(p, "--");                                         /* the count comes with the answers */
    else
#endif
    number(p, V.shown_late);
    popup(12, load, late, 0);
}

/* SHIFT + EG INT: the main chip in the left half, the voices in the right half */
void meter_knob(u32 v)
{
    if (v < 512)
        meter_show();
    else
        voices_show();
}
