/* minilogue xd mod, version 2: the controls, menu entries, tempo and voice sync of LFO2 and LFO3, and LFO1's new
   waves and targets.

   The voice chips make the sound (mod/voice). This part keeps the settings, sends them, and does for LFO2 and
   LFO3 what Korg's 0x0802A724-0x0802AD4F do for LFO1. While a program doesn't use one of them at all, nothing
   is sent for it.

   LFOs are numbered 0 to 2 here. In the packets LFO2 is 0, LFO3 is 1 and LFO1 is 2. */
#include <stddef.h>
#include "mod.h"

#define W(a) (*(volatile u32 *)(a))
#define B(a) (*(volatile u8 *)(a))

/* Shared with LFO1, kept by Korg */
#define VOICES       B(0x2000BE80)
#define CLOCK_LENGTH W(0x2000BE70)
#define RATES        ((const u32 *)0x08068EE8)                 /* by rate / 8 */
#define BEATS        ((const u32 *)0x080690EC)                 /* cycle length by rate / 64 */
#define OSC_BITS     ((const u8 *)0x08068E9B)                  /* which oscillators, 3 bytes each */
#define KNOB_POPUP_TIME (*(volatile u16 *)0x20010A90)
#define KNOB_POPUP_KNOB B(0x20010A92)
#define KNOB_POPUP_MARK B(0x20010A93)
#define SENDER       W(0x20003E28)                             /* the task that sends to the voices */

enum { ONE_SHOT, NORMAL, BPM };
enum { CUTOFF, SHAPE, PITCH };
enum { C_RATE = 6, C_AMOUNTS, C_WAVE, C_TARGETS, C_RESTART };  /* voice commands */
enum { SW_TARGET = 1, SW_MODE = 8, SW_WAVE = 12 };
enum { P_RATE = 0x38, P_DEPTH = 0x39, KNOB_RATE = 24 };

typedef struct {                                               /* LFO2 or LFO3 */
    Lfo now, saved;                                            /* being edited, and as stored */
    u8 selected;                                               /* only in LFO2's: the LFO that the panel's LFO section sets */
    volatile u8 live;                                          /* in use: the voices follow its settings */
    u8 touched;                                                /* knobs moved since the program loaded */
    volatile u8 any;                                           /* only in LFO2's: one of the two is live */
    volatile u32 ran, due;                                     /* only in LFO2's: timer interrupts since mod_tick ran, and when to run it */
    u16 last[2];                                               /* like KNOB_LAST */
    volatile u32 rate;
    u32 used, rest;                                            /* the rate mod_tick last used */
    volatile u32 again;                                        /* voices whose cycle starts over */
    volatile u32 pending;                                      /* voices to restart */
    volatile u32 phase[16], count[16];
} One;
typedef struct {
    One lfo2;
    u8 second, second_saved;                                   /* see lfo_seconds */
    u8 loading;                                                /* the program that loads has these */
    volatile u8 hold;                                          /* Korg's code sets LFO1's wave, but the voices don't get it yet */
    volatile u32 pending1;                                     /* LFO1: voices whose cycle ended, with a random wave */
    u32 value[2][16];                                          /* random waves, LFO2 and LFO1: by voice, with voice sync this cycle's */
    u32 together[2];                                           /* voices with a common value */
    u8 borrowed;                                               /* a motion plays a normal wave instead of LFO1's second one */
    volatile u8 moved;                                         /* bit per LFO: another one or the matrix moves its rate */
    u8 aim_borrowed;                                           /* as borrowed: a motion plays LFO1's normal target. The other one. */
    u8 aim[3];                                                 /* 1 to 3: the LFO whose rate this one moves. See More in mod.h */
    u16 int1;                                                  /* LFO1's INT as Korg's code last sent it */
} State;
typedef struct {
    One lfo3;
    u32 value[16], together;
    u8 aims_saved;                                             /* all three LFOs', as stored */
    u8 unused;                                                 /* the program that loads doesn't use LFO3 */
} Third;
/* Unused RAM, cleared at start-up. In between: the load meter and the sending task's stack. */
#define L (*(State *)0x20015840)
#define L3 (*(Third *)0x20015D00)
_Static_assert(offsetof(One, any) == 23 && offsetof(One, ran) == 24 && offsetof(One, due) == 28, "see h_tick");
_Static_assert(sizeof(One) == 184 && offsetof(State, hold) == 187 && offsetof(State, moved) == 329 && sizeof(State) <= 0x150,
               "see h_lfo1_end and h_record. The meter comes next");
_Static_assert(sizeof(Third) <= 0x100, "the matrix comes next");
static One *of(u32 i) { return i == 1 ? &L.lfo2 : &L3.lfo3; }
#define EACH(i) for (u32 i = 1; i < 3; i++)

const Lfo LFO_OFF = {1, NORMAL, PITCH, 0, 0, 0, 680, 512};     /* Korg's defaults for LFO1 */
_Static_assert(M_END - 1 == 0xEB, "LAST_ID in hooks.s");
enum { C_RANDOM = 12, C_SHAPE1, C_ROUTES };
enum { RANDOM = 16, GLIDE = 32, REVERSE = 64, UNUSED = 64 };   /* as in mod/voice/lfos.c */
enum { SQR, TRI, SAW, P_WAVE = 0x36, P_TARGET = 0x3A, P_KEYSYNC1 = 0x5A, P_VOICESYNC1 };
#define WAVE1    B(0x2000BE53)                                 /* LFO1's wave and one-shot, kept by Korg */
#define SHOT1    B(0x2000BE54)
#define PENDING1 W(0x2000BEC8)
#define COUNT1   ((volatile u32 *)0x2000BECC)                  /* tempo ticks, by voice */
#define CLOCK    W(0xE000E018)                                 /* the system timer */
static const char *const SECOND_POPUP[] = {"S&H", "S&G", "RSAW"};
static const char *const SECOND_MENU[] = {"Sample & Hold", "Sample & Glide", "Reverse Saw"};
static const char *const NAME[] = {"LFO2 WAVE", "LFO2 MODE", "LFO2 TRGT", "LFO3 WAVE", "LFO3 MODE", "LFO3 TRGT"};
static const char *const POPUP_TEXT[] = {"SQR", "TRI", "SAW", "1SHOT", "NORM", "BPM", "CUTOFF", "SHAPE", "PITCH"};
static const char *const MENU_TEXT[] = {"SQR", "TRI", "SAW", "1-Shot", "Normal", "BPM", "Cutoff", "Shape", "Pitch",
                                        "All", "VCO1+2", "VCO2", "Multi", "Off", "On"};

u32 lfo_same(const volatile Lfo *a, const volatile Lfo *b)
{
    u32 i;
    for (i = 0; i < sizeof *a; i++)
        if (((const volatile u8 *)a)[i] != ((const volatile u8 *)b)[i])
            return 0;
    return 1;
}

void lfo_get(Lfo *to)
{
    to[0] = L.lfo2.now;
    to[1] = L3.lfo3.now;
}

void lfo_written(void)
{
    EACH(i)
        of(i)->saved = of(i)->now;
    L.second_saved = lfo_seconds();
    L3.aims_saved = lfo_aims();
}

/* ---- to the voices ---- */

static void send(u32 lfo, u32 command, u32 a, u32 a_size, u32 b, u32 c)
{
    u8 p[12];
    u32 n = 3;
    p[0] = 0x8F;
    p[1] = command;
    p[2] = lfo - 1;
    for (; a_size; a_size--, a >>= 7)
        p[n++] = a & 0x7F;
    if (command == C_AMOUNTS) {
        p[n++] = b & 0x7F;
        p[n++] = b >> 7 & 0x7F;
        p[n++] = c & 0x7F;
        p[n++] = c >> 7 & 0x7F;
    }
    voice_packet(0xF, p, n);
}

static u32 all_voices(void) { return (1u << VOICES) - 1; }

static void send_rate(u32 lfo)
{
    One *o = of(lfo);
    u32 r = o->rate;
    if (o->now.mode == BPM)
        r = 0xFFFFFFFF / ((BEATS[o->now.rate >> 6] * CLOCK_LENGTH >> 10) + 1);
    send(lfo, C_RATE, r ? r : 1, 4, 0, 0);
}

/* ---- the second waves ---- */

static void add(volatile u32 *to, u32 voices);

/* The random waves need no code of their own here for the timing: a cycle's end or a note's start restarts
   the voice as with the others, only that the packet brings the new value. */
static u32 is_random(u32 lfo) { return L.second >> lfo & 1 && (lfo ? of(lfo)->now.wave : WAVE1) != SAW; }
static u32 is_reverse(u32 lfo) { return L.second >> lfo & 1 && of(lfo)->now.wave == SAW; }    /* not for LFO1 */

/* ---- another LFO's rate as a target ---- */

/* INT says how far, as with the other targets. The LFO moves nothing else then: its amounts for pitch, shape and
   cutoff are 0. */
static int routed(u32 v) { return v ? (int)v - 512 : -511; }   /* INT, 0-1023. The voices take -511 to +511 */

u32 lfo_aims(void) { return L.aim[0] | L.aim_borrowed | L.aim[1] << 2 | L.aim[2] << 4; }

static void send_routes(u32 lfo)                               /* always all of them */
{
    u8 p[8] = {0x8F, C_ROUTES};
    u32 i, v;
    (void)lfo;
    for (i = 0; i < 3; i++) {
        v = 512;
        if (L.aim[i]) {
            int on = routed(i ? of(i)->now.depth : L.int1);
            if (i && is_reverse(i))                            /* the voices play a saw, see send_amounts */
                on = -on;
            v = (on + 512) | (L.aim[i] - 1) << 10;
        }
        p[2 + 2 * i] = v & 0x7F;
        p[3 + 2 * i] = v >> 7;
    }
    voice_packet(0xF, p, 8);
}

/* A bit for each LFO whose rate another one moves */
static u32 aimed(void)
{
    u32 i, m = 0;
    for (i = 0; i < 3; i++)
        if (L.aim[i])
            m |= 1u << (L.aim[i] - 1);
    return m;
}

static u32 in_use(u32 lfo) { return !lfo_same(&of(lfo)->now, &LFO_OFF) || L.second >> lfo & 1 || L.aim[lfo] || aimed() >> lfo & 1 || matrix_wants(lfo); }

static void send_wave(u32 lfo)
{
    const Lfo *l = &of(lfo)->now;
    u32 w = l->wave;
    if (is_random(lfo))
        w = TRI | RANDOM | (w == TRI ? GLIDE : 0);
    if (lfo == 2 && L3.unused)                                 /* saves the voices some time */
        w |= UNUSED;
    send(lfo, C_WAVE, w | (l->mode == ONE_SHOT) << 2, 1, 0, 0);
    matrix_reversed(is_reverse(1) | is_reverse(2) << 1);
}

/* LFO1: the voices take Korg's unfinished fourth wave as "the second one", see h_lfo1 there */
static void send_wave1(void)
{
    u8 p[4] = {0x8F, C_SHAPE1, 2, WAVE1 == SQR ? 0 : WAVE1 == TRI ? GLIDE : REVERSE};
    if (L.second & 1)
        voice_packet(0xF, p, 4);
    send_lfo1_wave(0xF, (L.second & 1 ? 3 : WAVE1) | SHOT1 << 2);
}

/* Values: 28 bits, at the top. next_value() is what the voices compute as well. */
static u32 next_value(u32 v) { return v * 1664525 + (1013904223u << 4); }

static u32 any_value(u32 v)                                    /* far away in the row, by time and voice */
{
    v = (v ^ v >> 15 ^ CLOCK) * 0x2C1B3C6D;
    v = (v ^ v >> 12) * 0x297A2D39;
    return (v ^ v >> 15) & ~15u;
}

static u32 *values(u32 lfo) { return lfo == 2 ? L3.value : L.value[!lfo]; }
static u32 *together(u32 lfo) { return lfo == 2 ? &L3.together : &L.together[!lfo]; }
static u32 wire(u32 lfo) { return lfo ? lfo - 1 : 2; }

static void send_values(u32 lfo, u32 voices)                   /* one packet for all voices with the same value */
{
    const u32 *v = values(lfo);
    u32 i, j, k, same;
    u8 p[7];
    for (i = 0; i < 16; i++) {
        if (!(voices >> i & 1))
            continue;
        for (same = 0, j = i; j < 16; j++)
            if (voices >> j & 1 && v[j] == v[i])
                same |= 1u << j;
        voices &= ~same;
        p[0] = 0x80;                                           /* Korg's sender fills in the voices */
        p[1] = C_RANDOM;
        p[2] = wire(lfo);
        for (k = 0; k < 4; k++)
            p[3 + k] = v[i] >> (4 + 7 * k) & 0x7F;
        voice_packet(same, p, 7);
    }
}

static void new_values(u32 lfo, u32 voices, u32 sync)          /* not the next of the row */
{
    u32 i, first = 1, *a = values(lfo), v = a[0];
    for (i = 0; i < 16; i++)
        if (voices >> i & 1) {
            if (first || !sync)
                v = any_value(v + i * 0x9E3779B0);
            first = 0;
            a[i] = v;
        }
    *together(lfo) = sync ? *together(lfo) | voices : *together(lfo) & ~voices;
}

static void begin_values(u32 lfo, u32 sync)                    /* a restart follows, which brings the common value */
{
    new_values(lfo, 0xFFFF, sync);
    if (!sync)
        send_values(lfo, all_voices());
}

static void send_restart(u32 lfo, u32 voices);

/* Without voice sync, the voices draw their next values themselves. With it, they get the value they all
   should have, so that they can't drift apart. */
static void cycle_ended(u32 lfo, u32 voices, u32 sync)
{
    u32 i, *a = values(lfo), v = next_value(a[0]);
    if (!sync) {
        u32 apart = voices & *together(lfo);                   /* voice sync was turned off */
        if (apart) {
            new_values(lfo, apart, 0);
            send_values(lfo, apart);
        }
        if (voices & ~apart)
            send_restart(lfo, voices & ~apart);
        return;
    }
    *together(lfo) = 0xFFFF;
    for (i = 0; i < 16; i++)
        a[i] = v;
    send_values(lfo, voices);
}

/* In the timer interrupt, instead of Korg's single bytes: these voices' LFO1 starts over */
void mod_lfo1_ended(u32 voices)
{
    add(&L.pending1, voices);
    __asm__ volatile("msr basepri, %0" :: "r"(0x20));
    set_signal(SENDER, 1);
    __asm__ volatile("msr basepri, %0" :: "r"(0));
}

/* Key sync has restarted LFO1. mod_note has told the voices already, so Korg's byte isn't needed. */
void mod_lfo1_restarted(u32 timbre, u32 voices)
{
    if (timbre || !is_random(0))
        return;
    __asm__ volatile("cpsid i");
    PENDING1 &= ~voices;
    __asm__ volatile("cpsie i");
}

/* Korg's code sends LFO1's wave: a wave was chosen, by the switch, MIDI or a motion. That ends a second one. */
u32 mod_wave1(u32 voices, u32 wave)
{
    if (L.hold)
        return 1;
    L.second &= ~1;
    L.borrowed = 0;
    return send_lfo1_wave(voices, wave);
}

/* The same for one-shot on and off */
u32 mod_shot1(u32 voices, u32 wave) { return L.hold ? 1 : send_lfo1_wave(voices, L.second & 1 ? wave | 3 : wave); }

/* v: 0-2 Korg's waves, 3-5 the second ones */
static void set_wave1(u32 v)
{
    u32 second = v / 3;
    L.borrowed = 0;
    L.hold = 1;
    set_param(P_WAVE, v % 3);
    L.hold = 0;
    L.second = (L.second & ~1) | second;
    if (is_random(0))
        begin_values(0, param_value(P_VOICESYNC1));
    send_wave1();
    if (is_random(0))
        restart_lfo1(0, all_voices());
}

/* A motion plays LFO1's wave. It has only the normal ones, and the program keeps its own. */
u32 mod_motion1(u32 wave)
{
    WAVE1 = wave;
    if (L.second & 1) {
        L.second &= ~1;
        L.borrowed = 1;
    }
    send_wave1();
    return 1;
}

/* The program's wave comes back */
u32 mod_motion1_end(u32 wave)
{
    WAVE1 = wave;
    if (L.hold)
        return 1;
    if (L.borrowed) {
        L.borrowed = 0;
        L.second |= 1;
        if (is_random(0))
            begin_values(0, param_value(P_VOICESYNC1));
        send_wave1();
        if (is_random(0))
            restart_lfo1(0, all_voices());
    } else
        send_wave1();
    return 1;
}

/* The program's, whatever a motion plays now */
u32 lfo_seconds(void) { return L.second | L.borrowed; }

void lfo_moved(void) { L.moved = aimed() | matrix_moves(); }

void lfo_load_more(const More *m)
{
    u32 i;
    L.loading = m->seconds;
    L.hold = ((m->seconds | lfo_seconds()) & 1) || m->aims & 3;    /* Korg's part must not end it again */
    L3.aims_saved = m->aims;
    for (i = 0; i < 3; i++)                                    /* lfo_load and Korg's part send them */
        L.aim[i] = m->aims >> 2 * i & 3;
    lfo_moved();
    L.aim_borrowed = 0;
}

/* The program has loaded */
void mod_loaded(void)
{
    matrix_loaded();
    if (!L.hold)
        return;
    L.hold = L.borrowed = 0;
    L.second = (L.second & ~1) | (L.loading & 1);
    if (is_random(0))
        begin_values(0, param_value(P_VOICESYNC1));
    send_wave1();
    if (is_random(0))
        restart_lfo1(0, all_voices());
}

static void send_targets(u32 lfo)
{
    const u8 *o = OSC_BITS + 3 * of(lfo)->now.osc;
    send(lfo, C_TARGETS, (o[0] ? 9 : 0) | (o[1] ? 0x12 : 0) | (o[2] ? 0x24 : 0), 1, 0, 0);
}

static void send_amounts(u32 lfo)
{
    u32 d = of(lfo)->now.depth, t = of(lfo)->now.target;
    if (L.aim[lfo])
        d = 512;
    if (is_reverse(lfo))                                       /* the saw with INT turned around */
        d = 1024 - d;
    send(lfo, C_AMOUNTS, t == PITCH ? pitch_depth(d) : 0, 3, t == CUTOFF ? d << 3 : 0x1000, t == SHAPE ? d << 3 : 0x1000);
}

static void send_mode(u32 lfo)
{
    send_wave(lfo);
    send_rate(lfo);
}

static void send_int(u32 lfo) { (L.aim[lfo] ? send_routes : send_amounts)(lfo); }

static void send_target(u32 lfo)
{
    send_amounts(lfo);
    send_routes(lfo);
}

static void send_shape(u32 lfo)
{
    send_wave(lfo);
    send_amounts(lfo);
    if (L.aim[lfo])
        send_routes(lfo);
}

/* Voice bits shared by tasks and interrupts */
static void add(volatile u32 *to, u32 voices)
{
    u32 v, failed;
    do {
        __asm__ volatile("ldrex %0, [%1]" : "=r"(v) : "r"(to) : "memory");
        v |= voices;
        __asm__ volatile("strex %0, %1, [%2]" : "=&r"(failed) : "r"(v), "r"(to) : "memory");
    } while (failed);
}

static u32 take(volatile u32 *from)
{
    u32 v, failed;
    do {
        __asm__ volatile("ldrex %0, [%1]" : "=r"(v) : "r"(from) : "memory");
        __asm__ volatile("strex %0, %1, [%2]" : "=&r"(failed) : "r"(0), "r"(from) : "memory");
    } while (failed);
    return v;
}

static void add_pending(u32 lfo, u32 voices)                   /* also called in interrupts */
{
    add(&of(lfo)->pending, voices);
    L.lfo2.due = 0;                                            /* mod_tick at the next timer interrupt */
}

static void restart(u32 lfo, u32 voices)
{
    One *o = of(lfo);
    u32 i;
    for (i = 0; i < 16; i++)
        if (voices >> i & 1)
            o->count[i] = 0;
    add(&o->again, voices);                                    /* mod_tick owns the phases */
    add_pending(lfo, voices);
}

static void nothing(u32 lfo) { (void)lfo; }

static void everything(u32 lfo)
{
    send_targets(lfo);
    send_mode(lfo);
    send_amounts(lfo);
    send_routes(lfo);
}

static void set_live(u32 lfo, u32 on)
{
    of(lfo)->live = on;
    L.lfo2.any = L.lfo2.live | L3.lfo3.live;
}

/* A setting changed: tell the voices with that one packet, or with everything when the LFO comes
   into use. From then on it stays in use until another program loads, so INT can pass through 0
   without a restart. */
static void changed(u32 lfo, void (*packet)(u32))
{
    One *o = of(lfo);
    const u32 *r = RATES + (o->now.rate >> 3);
    o->rate = (r[0] + ((o->now.rate & 7) * (r[1] - r[0]) >> 3)) / 0x51;
    L.lfo2.due = 0;                                            /* the next cycle end has moved */
    if (o->live)
        packet(lfo);
    else if (in_use(lfo)) {
        if (lfo == 2)
            L3.unused = 0;
        everything(lfo);
        restart(lfo, all_voices());
        set_live(lfo, 1);
    }
}

/* ---- LFO1's INT and target, from Korg's code ---- */

static u32 send_lfo1(u32 target, u32 v)
{
    u32 sent = send_lfo1_amounts(0, target, L.aim[0] ? 512 : v);
    L.int1 = v;
    if (L.aim[0])
        changed(L.aim[0] - 1, send_routes);
    return sent;
}

/* INT, by the knob, the menu, MIDI, a motion or the joystick */
u32 mod_int1(u32 zero, u32 target, u32 v)
{
    (void)zero;
    return send_lfo1(target, v);
}

static void aim1(u32 to)                                       /* LFO1 moves this one's rate, 0: none */
{
    u32 old = L.aim[0];
    L.aim[0] = to;
    L.aim_borrowed = 0;
    lfo_moved();
    changed((to ? to : old) - 1, send_routes);
}

/* A target was chosen, by the switch or MIDI. That ends the other LFO's rate. */
u32 mod_target1(u32 zero, u32 target, u32 v)
{
    (void)zero;
    if (!L.hold && lfo_aims() & 3) {
        if (L.aim[0])
            aim1(0);
        L.aim_borrowed = 0;
    }
    return send_lfo1(target, v);
}

/* A motion plays LFO1's target. It has only the normal ones, and the program keeps its own. */
u32 mod_motion_target(u32 target)
{
    if (L.aim[0]) {
        u32 own = L.aim[0];
        aim1(0);
        L.aim_borrowed = own;
    }
    return send_lfo1(target, param_value(P_DEPTH));
}

/* The program's target comes back */
u32 mod_motion_target_end(u32 target)
{
    if (!L.hold && L.aim_borrowed)
        aim1(L.aim_borrowed);
    return send_lfo1(target, param_value(P_DEPTH));
}

static void choose_aim1(u32 to)
{
    if (to || L.aim[0])
        aim1(to);
    L.aim_borrowed = 0;
    send_lfo1(param_value(P_TARGET), param_value(P_DEPTH));
}

/* ---- timing, called next to Korg's own for LFO1 ---- */

/* The timer interrupt comes 31,250 times a second, in the middle of the effects, so it has to be
   short. h_tick only counts. mod_tick runs when a voice's cycle ends or something has changed. */
static u32 advance(One *o, u32 ticks, u32 rate)                /* returns the voices whose cycle ended */
{
    u32 i, voices = 0, steps = o->rest + 80920 * ticks;        /* the voices' LFO steps, in 1/31250 */
    o->rest = steps % 31250;
    steps = steps / 31250 * rate;
    for (i = 0; i < VOICES; i++) {
        u32 old = o->phase[i], v = old + steps;
        o->phase[i] = v;
        if (v < old)
            voices |= 1u << i;
    }
    return voices;
}

static u32 tick(u32 lfo, u32 ticks)                            /* returns when the next one is due */
{
    One *o = of(lfo);
    u32 i, voices = 0, again = take(&o->again), rate = o->rate, first = 0, steps, due;
    if (ticks > 1)
        voices = advance(o, ticks - 1, o->used);
    for (i = 0; i < 16; i++)
        if (again >> i & 1)
            o->phase[i] = 0;
    voices |= advance(o, 1, rate);                             /* changes count from this interrupt on */
    o->used = rate;
    if (L.moved >> lfo & 1)                                    /* the voices' rate moves, so only they know when a cycle ends */
        voices = 0;
    if (voices && o->now.mode == NORMAL)
        add(&o->pending, voices);

    /* Come back exactly when the first voice's cycle ends, or before 31250 * steps gets too big */
    for (i = 0; i < VOICES; i++)
        if (o->phase[i] > first)
            first = o->phase[i];
    steps = ~first / rate + 1;
    if (steps > 10000)
        steps = 10000;
    due = (31250 * steps - o->rest + 80919) / 80920;
    return due;
}

void mod_tick(void)
{
    u32 ticks = L.lfo2.ran, due = ~0u, pending = 0;
    L.lfo2.ran = 0;
    EACH(i)
        if (of(i)->live) {
            u32 d = tick(i, ticks);
            if (d < due)
                due = d;
        }
    L.lfo2.due = due;
    EACH(i) {
        One *o = of(i);
        if (o->live && (o->again || o->rate != o->used))       /* changed meanwhile */
            L.lfo2.due = 0;
        if (o->live)
            pending |= o->pending;
    }

    if (pending) {                                             /* the interrupt can't send packets itself */
        __asm__ volatile("msr basepri, %0" :: "r"(0x20));
        set_signal(SENDER, 1);
        __asm__ volatile("msr basepri, %0" :: "r"(0));
    }
}

static void send_restart(u32 lfo, u32 voices)
{
    u8 p[3] = {0x80, C_RESTART, wire(lfo)};                            /* Korg's sender fills in the voices */
    voice_packet(voices, p, 3);
}

/* The sending task woke up */
void mod_send_restarts(void)
{
    u32 voices;
    voices = L.pending1 ? take(&L.pending1) : 0;
    if (voices && is_random(0))
        cycle_ended(0, voices, param_value(P_VOICESYNC1));
    EACH(i) {
        One *o = of(i);
        voices = o->pending ? take(&o->pending) : 0;
        if (!voices || !o->live)
            continue;
        if (is_random(i))
            cycle_ended(i, voices, o->now.voicesync);
        else
            send_restart(i, voices);
    }
}

/* One step of the tempo clock */
void mod_clock(void)
{
    u32 k;
    if (L.moved & 1)                                           /* LFO1 leaves the beat. Korg's count for it never gets to the end. */
        for (k = 0; k < 16; k++)
            COUNT1[k] = 0;
    EACH(i) {
        One *o = of(i);
        u32 voices = 0, length = BEATS[o->now.rate >> 6];
        if (!o->live || L.moved >> i & 1)
            continue;
        for (k = 0; k < VOICES; k++)
            if (++o->count[k] >= length) {
                o->count[k] = 0;
                voices |= 1u << k;
            }
        if (voices && o->now.mode == BPM)
            add_pending(i, voices);
    }
}

void mod_tempo(void)
{
    EACH(i)
        if (of(i)->live && of(i)->now.mode == BPM)
            send_rate(i);
}

/* The arpeggiator starts over. Bit 0: the first timbre, the only one with voices. */
void mod_start(u32 timbres)
{
    EACH(i)
        if (of(i)->live && of(i)->now.mode == BPM && timbres & 1)
            restart(i, all_voices());
}

/* A note starts on these voices */
void mod_note(u32 timbre, u32 voices)
{
    /* The value has to be there before the note */
    if (timbre)
        return;
    if (is_random(0) && param_value(P_KEYSYNC1)) {
        u32 sync = param_value(P_VOICESYNC1), v = sync ? all_voices() : voices;
        new_values(0, v, sync);
        send_values(0, v);
    }
    EACH(i) {
        One *o = of(i);
        u32 k, v = o->now.voicesync ? all_voices() : voices;
        if (!o->live || !o->now.keysync)
            continue;
        if (!is_random(i)) {
            restart(i, v);
            continue;
        }
        new_values(i, v, o->now.voicesync);
        send_values(i, v);
        for (k = 0; k < 16; k++)
            if (v >> k & 1)
                o->count[k] = 0;
        add(&o->again, v);
        L.lfo2.due = 0;
    }
}

/* ---- settings ---- */

/* The menu's targets after the normal three: the rates of the two other LFOs, by number. */
static u32 other(u32 lfo, u32 second) { return !second ? 1 : lfo == 1 ? 3 : 2; }

static u32 beats_menu(u32 lfo, u32 id) { return id == M_RATE && of(lfo)->now.mode == BPM; }

u32 lfo_value(u32 lfo, u32 id)
{
    const Lfo *l = &of(lfo)->now;
    if (id == M_RATE)
        return beats_menu(lfo, id) ? l->rate >> 6 : l->rate;
    if (id == M_DEPTH)
        return l->depth - 1;                                   /* -511 to +511 */
    if (id == M_WAVE)
        return l->wave + (L.second >> lfo & 1 ? 3 : 0);
    if (id == M_LFO1_WAVE)
        return param_value(P_WAVE) + (lfo_seconds() & 1 ? 3 : 0);
    if (id == M_TARGET && L.aim[lfo])
        return L.aim[lfo] == 1 ? 3 : 4;
    return id == M_MODE ? l->mode : id == M_TARGET ? l->target : id == M_OSC ? l->osc : id == M_KEYSYNC ? l->keysync : l->voicesync;
}

u32 lfo_max(u32 lfo, u32 id)
{
    if (id == M_WAVE || id == M_LFO1_WAVE)
        return 5;
    if (id == M_TARGET)
        return 4;
    return id == M_RATE ? beats_menu(lfo, id) ? TOP >> 6 : TOP : id == M_DEPTH ? TOP - 1 : id == M_OSC ? 3 : id < M_RATE ? 2 : 1;
}

/* LFO2's and LFO3's menu pages have the same numbers for their entries: too few are free. */
u32 lfo_of_page(void) { return MENU_PAGE == 2 ? 2 : 1; }

static void set_rate(u32 lfo, u32 v)
{
    of(lfo)->now.rate = v;
    changed(lfo, send_rate);
}

static void set_depth(u32 lfo, u32 v)
{
    of(lfo)->now.depth = v;
    changed(lfo, send_int);
}

/* LFO2 or LFO3 moves this one's rate, 0: none. Then the target is a normal one. */
static void set_aim(u32 lfo, u32 to)
{
    L.aim[lfo] = to;
    lfo_moved();
    if (to > 1 && !of(to - 1)->live)                           /* it comes into use */
        changed(to - 1, nothing);
}

/* From a switch or the menu */
void lfo_set(u32 lfo, u32 id, u32 v)
{
    One *o = of(lfo);
    Lfo *l = &o->now;
    u32 old = lfo_value(lfo, id);
    if (v == old || v > lfo_max(lfo, id))
        return;
    if (id == M_LFO1_WAVE)
        set_wave1(v);
    else if (id == M_TARGET) {
        set_aim(lfo, v < 3 ? 0 : other(lfo, v - 3));
        if (v < 3)                                             /* older versions play the one from before */
            l->target = v;
        changed(lfo, old >= 3 || v >= 3 ? send_target : send_amounts);
    } else if (id == M_WAVE) {
        u32 turned = old == 5 || v == 5;                       /* reverse saw turns the amounts around */
        l->wave = v % 3;
        L.second = (L.second & ~(1u << lfo)) | (v > 2 ? 1u << lfo : 0);
        if (is_random(lfo))
            begin_values(lfo, l->voicesync);
        changed(lfo, turned ? send_shape : send_wave);
        if (is_random(lfo))
            restart(lfo, all_voices());
    } else if (id == M_MODE) {
        l->mode = v;
        changed(lfo, v && old ? send_rate : send_mode);        /* one-shot goes with the wave */
    } else if (id == M_RATE) {
        o->last[0] = UNKNOWN;
        set_rate(lfo, beats_menu(lfo, id) ? v << 6 : v);
    } else if (id == M_DEPTH) {
        o->last[1] = UNKNOWN;
        set_depth(lfo, v + 1);
    } else if (id == M_OSC) {
        l->osc = v;
        changed(lfo, send_targets);
    } else if (id == M_KEYSYNC) {
        l->keysync = v;
        changed(lfo, nothing);
    } else {
        l->voicesync = v;
        changed(lfo, nothing);
        if (v)
            restart(lfo, all_voices());
    }
}

/* l: LFO2's and LFO3's, 0: Load Panel */
void lfo_load(const Lfo *l)
{
    u32 sync = 0;
    L.lfo2.selected = 0;
    EACH(i)
        of(i)->last[0] = of(i)->last[1] = UNKNOWN;
    if (!l) {                                                  /* the switches count: LFO1 has a plain wave again. Korg's code sets its target. */
        if (lfo_seconds() & 1) {
            L.second &= ~1;
            L.borrowed = 0;
            send_wave1();
        }
        return;
    }
    L.second = (L.second & 1) | (L.loading & 6);
    L.second_saved = L.loading;
    EACH(i) {                                                  /* first both: they can move each other */
        One *o = of(i);
        if (l[i - 1].voicesync && !o->now.voicesync)
            sync |= 1u << i;
        o->touched = 0;
        o->now = o->saved = l[i - 1];
    }
    EACH(i) {
        One *o = of(i);
        if (is_random(i))
            begin_values(i, o->now.voicesync);
        L3.unused = !in_use(2);
        changed(i, everything);
        set_live(i, in_use(i));                                /* if it was in use, it is now off */
        if (is_random(i) || sync >> i & 1)
            restart(i, all_voices());
    }
}

/* ---- panel ---- */

void lfo_wanted(void)
{
    EACH(i)
        if (!of(i)->live && in_use(i))
            changed(i, everything);
}

u32 lfo_edited(void) { return L.lfo2.selected; }

void lfo_knobs_lost(void)
{
    EACH(i)
        of(i)->last[0] = of(i)->last[1] = UNKNOWN;
}

static void copy(char *to, const char *s)
{
    while ((*to++ = *s++))
        ;
}

void lfo_text(u32 lfo, u32 id, u32 v, char *to)
{
    if (v > lfo_max(lfo, id))
        v = 0;
    if (id == M_WAVE || id == M_LFO1_WAVE) {
        copy(to, v > 2 ? SECOND_MENU[v - 3] : MENU_TEXT[v]);
        return;
    }
    if (id == M_TARGET && v > 2) {
        copy(to, "LFO1 Rate");
        to[3] = '0' + other(lfo, v - 3);
        return;
    }
    if (id == M_DEPTH)
        number_signed(to, (int)v - 511);
    else if (id == M_RATE) {
        if (beats_menu(lfo, id))
            tempo_rate_text(to, v << 6);
        else
            number(to, v);
    } else
        copy(to, MENU_TEXT[id < M_RATE ? 3 * (id - M_WAVE) + v : id == M_OSC ? 9 + v : 13 + v]);
}

/* Marks beside a knob's value as stock's 0x0804655C and 0x0804377A choose them */
static u32 knob_mark(One *o, u32 knob, u32 old, u32 v, u32 saved)
{
    u32 bit = 1u << (knob - KNOB_RATE), m = mark(v, saved);
    if (!m && o->touched & bit) {                               /* jumped past the saved value */
        if (old + 2 >= saved && saved > v)
            m = 2;
        else if (saved + 2 >= old && saved < v)
            m = 3;
    }
    o->touched |= bit;
    if (!KNOB_POPUP_TIME || KNOB_POPUP_KNOB != knob) {
        KNOB_POPUP_KNOB = knob;
        KNOB_POPUP_MARK = m;
        KNOB_POPUP_TIME = m ? 500 : 0;
    } else if (!m)
        m = KNOB_POPUP_MARK | 0x10;
    else {
        KNOB_POPUP_MARK = m;
        KNOB_POPUP_TIME = 500;
    }
    return m;
}

/* RATE or INT moved. Returns 1 if it was for LFO2 or LFO3. */
u32 lfo_knob(u32 param, u32 v)
{
    char text[8];
    u32 i = param - P_RATE, lfo = L.lfo2.selected, old, m;
    One *o = of(lfo);
    int n;
    if (i > 1)
        return 0;
    if (!lfo) {
        L.lfo2.last[i] = L3.lfo3.last[i] = UNKNOWN;            /* it moved without us */
        return 0;
    }
    KNOB_LAST[param] = of(3 - lfo)->last[i] = UNKNOWN;         /* and now without stock and the other one */
    old = i ? o->now.depth : o->now.rate;
    n = follow(&o->last[i], old, v, 1);
    if (n < 0)
        return 1;
    m = knob_mark(o, KNOB_RATE + i, old, n, i ? o->saved.depth : o->saved.rate);
    if ((u32)n != old) {
        if (i)
            set_depth(lfo, n);
        else
            set_rate(lfo, n);
    }
    if (i)
        number_signed(text, n - 512);
    else if (o->now.mode == BPM)
        tempo_rate_text(text, n);
    else
        number_padded(text, n);
    popup(12, i ? lfo == 1 ? "LFO2 INT" : "LFO3 INT" : lfo == 1 ? "LFO2 RATE" : "LFO3 RATE", text, m);
    return 1;
}

/* A switch of the LFO section moved. Returns 1 if the mod used it. */
u32 lfo_switch(u32 sw, u32 position)
{
    static const char *const LFO[] = {"LFO1", "LFO2", "LFO3"}, *const TO[] = {"LFO1 TO", "LFO2 TO", "LFO3 TO"},
        *const RATE[] = {"L1 RATE", "L2 RATE", "L3 RATE"};
    u32 id = sw == SW_WAVE ? M_WAVE : sw == SW_MODE ? M_MODE : M_TARGET, i = id - M_WAVE, lfo = L.lfo2.selected;
    const Lfo *saved = &of(lfo)->saved;
    const char *name = NAME[(lfo == 2 ? 3 : 0) + i];
    if (sw != SW_WAVE && sw != SW_MODE && sw != SW_TARGET)
        return 0;
    /* SHIFT + MODE chooses the LFO, SHIFT + WAVE the second waves, SHIFT + TARGET another LFO's rate.
       Positions: top 2 LFO1, 1 LFO2, bottom 0 LFO3 */
    if (sw == SW_WAVE) {
        u32 second = shift_held() ? 3 : 0;
        if (!lfo && step_held())                               /* a step's motion has only the normal waves */
            return second != 0;
        if (!lfo && !second) {
            if (lfo_seconds() & 1 && param_value(P_WAVE) == position) {    /* Korg's code sees no change */
                L.second &= ~1;
                L.borrowed = 0;
                send_wave1();
            }
            return 0;
        }
        lfo_set(lfo, lfo ? M_WAVE : M_LFO1_WAVE, position + second);
        popup(13, lfo ? name : "LFO1 WAVE", second ? SECOND_POPUP[position] : POPUP_TEXT[position],
              !(L.second_saved >> lfo & 1) == !second && position == (lfo ? saved->wave : param_saved(P_WAVE)));
        return 1;
    }
    if (sw == SW_TARGET) {
        u32 held = !lfo && step_held(), to = 3 - position;
        if (shift_held()) {
            if (to == lfo + 1 || held)                         /* not its own. A step's motion has only the normal targets */
                return 1;
            if (lfo)
                lfo_set(lfo, M_TARGET, to == 1 ? 3 : 4);
            else if ((lfo_aims() & 3) != to)
                choose_aim1(to);
            popup(13, TO[lfo], RATE[to - 1], (L3.aims_saved >> 2 * lfo & 3) == to);
            return 1;
        }
        if (!lfo) {
            if (!held && lfo_aims() & 3 && param_value(P_TARGET) == position)    /* Korg's code sees no change */
                choose_aim1(0);
            return 0;
        }
    }
    if (sw == SW_MODE && shift_held()) {
        L.lfo2.selected = 2 - position;
        popup(13, "LFO EDIT", LFO[2 - position], 0);
        return 1;
    }
    if (!lfo)
        return 0;
    lfo_set(lfo, id, position);
    popup(13, name, POPUP_TEXT[3 * i + position],
          !(i == 2 && L3.aims_saved >> 2 * lfo & 3) && position == (i == 0 ? saved->wave : i == 1 ? saved->mode : saved->target));
    return 1;
}
