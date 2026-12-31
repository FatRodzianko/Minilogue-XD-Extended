/* minilogue xd mod: LFO2's controls, menu entries, tempo and voice sync.

   The voice chips make the sound (mod/voice). This part keeps LFO2's settings, sends them, and
   does for LFO2 what Korg's 0x0802A724-0x0802AD4F do for LFO1. While a program doesn't use LFO2
   at all, nothing is sent. */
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

typedef struct {
    Lfo now, saved;                                            /* being edited, and as stored */
    u8 selected;                                               /* 1: the panel's LFO section sets LFO2 */
    volatile u8 live;                                          /* LFO2 is in use: the voices follow its settings */
    u8 touched, pad;                                           /* knobs moved since the program loaded */
    volatile u32 ran, due;                                     /* timer interrupts since mod_tick ran, and when to run it */
    u16 last[2];                                               /* like KNOB_LAST */
    volatile u32 rate;
    u32 used, rest;                                            /* the rate mod_tick last used */
    volatile u32 again;                                        /* voices whose cycle starts over */
    volatile u32 pending;                                      /* voices to restart */
    volatile u32 phase[16], count[16];
#ifdef PLUS
    u8 second, second_saved;                                   /* see lfo_seconds */
    u8 loading;                                                /* the program that loads has these */
    volatile u8 hold;                                          /* Korg's code sets LFO1's wave, but the voices don't get it yet */
    volatile u32 pending1;                                     /* LFO1: voices whose cycle ended, with a random wave */
    u32 value[2][16];                                          /* random waves, LFO2 and LFO1: by voice, with voice sync this cycle's */
    u32 together[2];                                           /* voices with a common value */
    u8 borrowed;                                               /* a motion plays a normal wave instead of LFO1's second one */
    u8 aim, aim_saved;                                         /* see More in mod.h */
    u8 aim_borrowed;                                           /* as borrowed: a motion plays LFO1's normal target */
    u16 int1;                                                  /* LFO1's INT as Korg's code last sent it */
#endif
} State;
#define L (*(State *)0x20015840)                               /* unused RAM, cleared at start-up */
_Static_assert(offsetof(State, live) == 21 && offsetof(State, ran) == 24 && offsetof(State, due) == 28, "see h_tick");

const Lfo LFO_OFF = {1, NORMAL, PITCH, 0, 0, 0, 680, 512};     /* Korg's defaults for LFO1 */
#ifdef PLUS
_Static_assert(offsetof(State, second) == 184 && offsetof(State, hold) == 187 && offsetof(State, pending1) == 188 && offsetof(State, aim) == 329 && sizeof(State) <= 0x150, "see h_lfo1_end. The meter comes next");
_Static_assert(M_END - 1 == 0xEB, "LAST_ID in hooks.s");
enum { C_RANDOM = 12, C_SHAPE1, C_ROUTES };
enum { RANDOM = 16, GLIDE = 32, REVERSE = 64 };                /* as in mod/voice/lfo.c */
enum { SQR, TRI, SAW, P_WAVE = 0x36, P_TARGET = 0x3A, P_KEYSYNC1 = 0x5A, P_VOICESYNC1 };
#define WAVE1    B(0x2000BE53)                                 /* LFO1's wave and one-shot, kept by Korg */
#define SHOT1    B(0x2000BE54)
#define PENDING1 W(0x2000BEC8)
#define COUNT1   ((volatile u32 *)0x2000BECC)                  /* tempo ticks, by voice */
#define CLOCK    W(0xE000E018)                                 /* the system timer */
static const char *const SECOND_POPUP[] = {"S&H", "S&G", "RSAW"};
static const char *const SECOND_MENU[] = {"Sample & Hold", "Sample & Glide", "Reverse Saw"};
#endif
static const char *const NAME[] = {"LFO2 WAVE", "LFO2 MODE", "LFO2 TRGT"};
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

void lfo_get(Lfo *to) { *to = L.now; }
void lfo_written(void)
{
    L.saved = L.now;
#ifdef PLUS
    L.second_saved = lfo_seconds();
    L.aim_saved = lfo_aims();
#endif
}

/* ---- to the voices ---- */

static void send(u32 command, u32 a, u32 a_size, u32 b, u32 c)
{
    u8 p[12];
    u32 n = 3;
    p[0] = 0x8F;
    p[1] = command;
    p[2] = 0;                                                  /* LFO2 */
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

static void send_rate(void)
{
    u32 r = L.rate;
    if (L.now.mode == BPM)
        r = 0xFFFFFFFF / ((BEATS[L.now.rate >> 6] * CLOCK_LENGTH >> 10) + 1);
    send(C_RATE, r ? r : 1, 4, 0, 0);
}

#ifdef PLUS
/* ---- the second waves ---- */

static void add(volatile u32 *to, u32 voices);

/* The random waves need no code of their own here for the timing: a cycle's end or a note's start restarts
   the voice as with the others, only that the packet brings the new value. */
static u32 random1(void) { return L.second & 1 && WAVE1 != SAW; }
static u32 random2(void) { return L.second & 2 && L.now.wave != SAW; }

static u32 one_shot2(void) { return (L.now.mode == ONE_SHOT) << 2; }

/* ---- the other LFO's rate as a target ---- */

/* INT says how far, as with the other targets. The LFO moves nothing else then: its amounts for pitch, shape and
   cutoff are 0. */
static int routed(u32 v) { return v ? (int)v - 512 : -511; }   /* INT, 0-1023. The voices take -511 to +511 */

u32 lfo_aims(void) { return L.aim | L.aim_borrowed; }

static void send_routes(void)
{
    int on1 = L.aim & 2 ? routed(L.now.depth) : 0, on2 = L.aim & 1 ? routed(L.int1) : 0;
    u8 p[6] = {0x8F, C_ROUTES};
    if (L.second & 2 && L.now.wave == SAW)                     /* reverse saw: the voices play a saw, see send_amounts */
        on1 = -on1;
    on1 += 512;
    on2 += 512;
    p[2] = on1 & 0x7F;
    p[3] = on1 >> 7;
    p[4] = on2 & 0x7F;
    p[5] = on2 >> 7;
    voice_packet(0xF, p, 6);
}

static void send_wave(void)
{
    u32 w = L.now.wave;
    if (random2())
        w = TRI | RANDOM | (w == TRI ? GLIDE : 0);
    send(C_WAVE, w | one_shot2(), 1, 0, 0);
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

static void send_values(u32 n, u32 voices)                     /* one packet for all voices with the same value */
{
    const u32 *v = L.value[n];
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
        p[2] = n * 2;
        for (k = 0; k < 4; k++)
            p[3 + k] = v[i] >> (4 + 7 * k) & 0x7F;
        voice_packet(same, p, 7);
    }
}

static void new_values(u32 n, u32 voices, u32 sync)            /* not the next of the row */
{
    u32 i, first = 1, v = L.value[n][0];
    for (i = 0; i < 16; i++)
        if (voices >> i & 1) {
            if (first || !sync)
                v = any_value(v + i * 0x9E3779B0);
            first = 0;
            L.value[n][i] = v;
        }
    L.together[n] = sync ? L.together[n] | voices : L.together[n] & ~voices;
}

static void begin_values(u32 n, u32 sync)                      /* a restart follows, which brings the common value */
{
    new_values(n, 0xFFFF, sync);
    if (!sync)
        send_values(n, all_voices());
}

static void send_restart(u32 n, u32 voices);

/* Without voice sync, the voices draw their next values themselves. With it, they get the value they all
   should have, so that they can't drift apart. */
static void cycle_ended(u32 n, u32 voices, u32 sync)
{
    u32 i, v = next_value(L.value[n][0]);
    if (!sync) {
        u32 apart = voices & L.together[n];                    /* voice sync was turned off */
        if (apart) {
            new_values(n, apart, 0);
            send_values(n, apart);
        }
        if (voices & ~apart)
            send_restart(n * 2, voices & ~apart);
        return;
    }
    L.together[n] = 0xFFFF;
    for (i = 0; i < 16; i++)
        L.value[n][i] = v;
    send_values(n, voices);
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
    if (timbre || !random1())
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
    L.second = (L.second & 2) | second;
    if (random1())
        begin_values(1, param_value(P_VOICESYNC1));
    send_wave1();
    if (random1())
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
        if (random1())
            begin_values(1, param_value(P_VOICESYNC1));
        send_wave1();
        if (random1())
            restart_lfo1(0, all_voices());
    } else
        send_wave1();
    return 1;
}

/* The program's, whatever a motion plays now */
u32 lfo_seconds(void) { return L.second | L.borrowed; }

void lfo_load_more(const More *m)
{
    L.loading = m->seconds;
    L.hold = (m->seconds | lfo_seconds() | m->aims) & 1;       /* Korg's part must not end it again */
    L.aim = L.aim_saved = m->aims;                             /* lfo_load and Korg's part send them */
    L.aim_borrowed = 0;
}

/* The program has loaded */
void mod_loaded(void)
{
    if (!L.hold)
        return;
    L.hold = L.borrowed = 0;
    L.second = (L.second & 2) | (L.loading & 1);
    if (random1())
        begin_values(1, param_value(P_VOICESYNC1));
    send_wave1();
    if (random1())
        restart_lfo1(0, all_voices());
}
#else
static void send_wave(void) { send(C_WAVE, L.now.wave | (L.now.mode == ONE_SHOT) << 2, 1, 0, 0); }
#endif

static void send_targets(void)
{
    const u8 *o = OSC_BITS + 3 * L.now.osc;
    send(C_TARGETS, (o[0] ? 9 : 0) | (o[1] ? 0x12 : 0) | (o[2] ? 0x24 : 0), 1, 0, 0);
}

static void send_amounts(void)
{
    u32 d = L.now.depth, t = L.now.target;
#ifdef PLUS
    if (L.aim & 2)
        d = 512;
    if (L.second & 2 && L.now.wave == SAW)                     /* reverse saw: the saw with INT turned around */
        d = 1024 - d;
#endif
    send(C_AMOUNTS, t == PITCH ? pitch_depth(d) : 0, 3, t == CUTOFF ? d << 3 : 0x1000, t == SHAPE ? d << 3 : 0x1000);
}

static void send_mode(void)
{
    send_wave();
    send_rate();
}

#ifdef PLUS
static void send_int(void) { (L.aim & 2 ? send_routes : send_amounts)(); }

static void send_target(void)
{
    send_amounts();
    send_routes();
}

static void send_shape(void)
{
    send_wave();
    send_amounts();
    if (L.aim & 2)
        send_routes();
}
#endif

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

static void add_pending(u32 voices)                            /* also called in interrupts */
{
    add(&L.pending, voices);
    L.due = 0;                                                 /* mod_tick at the next timer interrupt */
}

static void restart(u32 voices)
{
    u32 i;
    for (i = 0; i < 16; i++)
        if (voices >> i & 1)
            L.count[i] = 0;
    add(&L.again, voices);                                     /* mod_tick owns the phases */
    add_pending(voices);
}

static void nothing(void) {}

static void everything(void)
{
    send_targets();
    send_mode();
    send_amounts();
#ifdef PLUS
    send_routes();
#endif
}

#ifdef PLUS
static u32 in_use(void) { return !lfo_same(&L.now, &LFO_OFF) || L.second & 2 || L.aim; }
#endif

/* A setting changed: tell the voices with that one packet, or with everything when LFO2 comes
   into use. From then on it stays in use until another program loads, so INT can pass through 0
   without a restart. */
static void changed(void (*packet)(void))
{
    const u32 *r = RATES + (L.now.rate >> 3);
    L.rate = (r[0] + ((L.now.rate & 7) * (r[1] - r[0]) >> 3)) / 0x51;
    L.due = 0;                                                 /* the next cycle end has moved */
    if (L.live)
        packet();
#ifdef PLUS
    else if (in_use()) {
#else
    else if (!lfo_same(&L.now, &LFO_OFF)) {
#endif
        everything();
        restart(all_voices());
        L.live = 1;
    }
}

#ifdef PLUS
/* ---- LFO1's INT and target, from Korg's code ---- */

static u32 send_lfo1(u32 target, u32 v)
{
    u32 sent = send_lfo1_amounts(0, target, L.aim & 1 ? 512 : v);
    L.int1 = v;
    if (L.aim & 1)
        changed(send_routes);
    return sent;
}

/* INT, by the knob, the menu, MIDI, a motion or the joystick */
u32 mod_int1(u32 zero, u32 target, u32 v)
{
    (void)zero;
    return send_lfo1(target, v);
}

static void aim1(u32 on)                                       /* LFO1 moves LFO2's rate, or not */
{
    L.aim = (L.aim & 2) | on;
    L.aim_borrowed = 0;
    changed(send_routes);
}

/* A target was chosen, by the switch or MIDI. That ends the other LFO's rate. */
u32 mod_target1(u32 zero, u32 target, u32 v)
{
    (void)zero;
    if (!L.hold && lfo_aims() & 1)
        aim1(0);
    return send_lfo1(target, v);
}

/* A motion plays LFO1's target. It has only the normal ones, and the program keeps its own. */
u32 mod_motion_target(u32 target)
{
    if (L.aim & 1) {
        aim1(0);
        L.aim_borrowed = 1;
    }
    return send_lfo1(target, param_value(P_DEPTH));
}

/* The program's target comes back */
u32 mod_motion_target_end(u32 target)
{
    if (!L.hold && L.aim_borrowed)
        aim1(1);
    return send_lfo1(target, param_value(P_DEPTH));
}

static void choose_aim1(u32 on)
{
    aim1(on);
    send_lfo1(param_value(P_TARGET), param_value(P_DEPTH));
}
#endif

/* ---- timing, called next to Korg's own for LFO1 ---- */

/* The timer interrupt comes 31,250 times a second, in the middle of the effects, so it has to be
   short. h_tick only counts. mod_tick runs when a voice's cycle ends or something has changed. */
static u32 advance(u32 ticks, u32 rate)                        /* returns the voices whose cycle ended */
{
    u32 i, voices = 0, steps = L.rest + 80920 * ticks;         /* the voices' LFO steps, in 1/31250 */
    L.rest = steps % 31250;
    steps = steps / 31250 * rate;
    for (i = 0; i < VOICES; i++) {
        u32 old = L.phase[i], v = old + steps;
        L.phase[i] = v;
        if (v < old)
            voices |= 1u << i;
    }
    return voices;
}

void mod_tick(void)
{
    u32 i, voices = 0, ticks = L.ran, again = take(&L.again), rate = L.rate, first = 0, steps;
    L.ran = 0;
    if (ticks > 1)
        voices = advance(ticks - 1, L.used);
    for (i = 0; i < 16; i++)
        if (again >> i & 1)
            L.phase[i] = 0;
    voices |= advance(1, rate);                                /* changes count from this interrupt on */
    L.used = rate;
#ifdef PLUS
    if (L.aim & 1)                                             /* the voices' rate moves, so only they know when a cycle ends */
        voices = 0;
#endif
    if (voices && L.now.mode == NORMAL)
        add(&L.pending, voices);

    /* Come back exactly when the first voice's cycle ends, or before 31250 * steps gets too big */
    for (i = 0; i < VOICES; i++)
        if (L.phase[i] > first)
            first = L.phase[i];
    steps = ~first / rate + 1;
    if (steps > 10000)
        steps = 10000;
    L.due = (31250 * steps - L.rest + 80919) / 80920;
    if (L.again || L.rate != rate)                             /* changed meanwhile */
        L.due = 0;

    if (L.pending) {                                           /* the interrupt can't send packets itself */
        __asm__ volatile("msr basepri, %0" :: "r"(0x20));
        set_signal(SENDER, 1);
        __asm__ volatile("msr basepri, %0" :: "r"(0));
    }
}

static void send_restart(u32 n, u32 voices)
{
    u8 p[3] = {0x80, C_RESTART, n};                            /* Korg's sender fills in the voices */
    voice_packet(voices, p, 3);
}

/* The sending task woke up */
void mod_send_restarts(void)
{
    u32 voices;
#ifdef PLUS
    voices = L.pending1 ? take(&L.pending1) : 0;
    if (voices && random1())
        cycle_ended(1, voices, param_value(P_VOICESYNC1));
#endif
    voices = L.pending ? take(&L.pending) : 0;
    if (!voices || !L.live)
        return;
#ifdef PLUS
    if (random2()) {
        cycle_ended(0, voices, L.now.voicesync);
        return;
    }
#endif
    send_restart(0, voices);
}

/* One step of the tempo clock */
void mod_clock(void)
{
    u32 i, voices = 0, length = BEATS[L.now.rate >> 6];
#ifdef PLUS
    if (L.aim & 2)                                             /* LFO1 leaves the beat. Korg's count for it never gets to the end. */
        for (i = 0; i < 16; i++)
            COUNT1[i] = 0;
    if (L.aim & 1)
        return;
#endif
    if (!L.live)
        return;
    for (i = 0; i < VOICES; i++)
        if (++L.count[i] >= length) {
            L.count[i] = 0;
            voices |= 1u << i;
        }
    if (voices && L.now.mode == BPM)
        add_pending(voices);
}

void mod_tempo(void)
{
    if (L.live && L.now.mode == BPM)
        send_rate();
}

/* The arpeggiator starts over. Bit 0: the first timbre, the only one with voices. */
void mod_start(u32 timbres)
{
    if (L.live && L.now.mode == BPM && timbres & 1)
        restart(all_voices());
}

/* A note starts on these voices */
void mod_note(u32 timbre, u32 voices)
{
#ifdef PLUS
    /* The value has to be there before the note */
    if (timbre)
        return;
    if (random1() && param_value(P_KEYSYNC1)) {
        u32 sync = param_value(P_VOICESYNC1), v = sync ? all_voices() : voices;
        new_values(1, v, sync);
        send_values(1, v);
    }
    if (L.live && L.now.keysync && random2()) {
        u32 i, v = L.now.voicesync ? all_voices() : voices;
        new_values(0, v, L.now.voicesync);
        send_values(0, v);
        for (i = 0; i < 16; i++)
            if (v >> i & 1)
                L.count[i] = 0;
        add(&L.again, v);
        L.due = 0;
        return;
    }
#endif
    if (L.live && L.now.keysync && !timbre)
        restart(L.now.voicesync ? all_voices() : voices);
}

/* ---- settings ---- */

static u32 beats_menu(u32 id) { return id == M_RATE && L.now.mode == BPM; }

u32 lfo_value(u32 id)
{
    if (id == M_RATE)
        return beats_menu(id) ? L.now.rate >> 6 : L.now.rate;
    if (id == M_DEPTH)
        return L.now.depth - 1;                                /* -511 to +511 */
#ifdef PLUS
    if (id == M_WAVE)
        return L.now.wave + (L.second & 2 ? 3 : 0);
    if (id == M_LFO1_WAVE)
        return param_value(P_WAVE) + (lfo_seconds() & 1 ? 3 : 0);
    if (id == M_TARGET && L.aim & 2)
        return 3;
#endif
    return id == M_WAVE ? L.now.wave : id == M_MODE ? L.now.mode : id == M_TARGET ? L.now.target
        : id == M_OSC ? L.now.osc : id == M_KEYSYNC ? L.now.keysync : L.now.voicesync;
}

u32 lfo_max(u32 id)
{
#ifdef PLUS
    if (id == M_WAVE || id == M_LFO1_WAVE)
        return 5;
    if (id == M_TARGET)
        return 3;
#endif
    return id == M_RATE ? beats_menu(id) ? TOP >> 6 : TOP : id == M_DEPTH ? TOP - 1 : id == M_OSC ? 3 : id < M_RATE ? 2 : 1;
}

static void set_rate(u32 v) { L.now.rate = v; changed(send_rate); }
#ifdef PLUS
static void set_depth(u32 v) { L.now.depth = v; changed(send_int); }
#else
static void set_depth(u32 v) { L.now.depth = v; changed(send_amounts); }
#endif

/* From a switch or the menu */
void lfo_set(u32 id, u32 v)
{
    u32 old = lfo_value(id);
    if (v == old || v > lfo_max(id))
        return;
#ifdef PLUS
    if (id == M_LFO1_WAVE)
        set_wave1(v);
    else if (id == M_TARGET) {
        L.aim = (L.aim & 1) | (v == 3 ? 2 : 0);
        if (v < 3)                                             /* older versions play the one from before */
            L.now.target = v;
        changed(old == 3 || v == 3 ? send_target : send_amounts);
    } else if (id == M_WAVE) {
        u32 turned = old == 5 || v == 5;                       /* reverse saw turns the amounts around */
        L.now.wave = v % 3;
        L.second = (L.second & 1) | (v > 2 ? 2 : 0);
        if (random2())
            begin_values(0, L.now.voicesync);
        changed(turned ? send_shape : send_wave);
        if (random2())
            restart(all_voices());
#else
    if (id == M_WAVE) {
        L.now.wave = v;
        changed(send_wave);
#endif
    } else if (id == M_MODE) {
        L.now.mode = v;
        changed(v && old ? send_rate : send_mode);             /* one-shot goes with the wave */
#ifndef PLUS
    } else if (id == M_TARGET) {
        L.now.target = v;
        changed(send_amounts);
#endif
    } else if (id == M_RATE) {
        L.last[0] = UNKNOWN;
        set_rate(beats_menu(id) ? v << 6 : v);
    } else if (id == M_DEPTH) {
        L.last[1] = UNKNOWN;
        set_depth(v + 1);
    } else if (id == M_OSC) {
        L.now.osc = v;
        changed(send_targets);
    } else if (id == M_KEYSYNC) {
        L.now.keysync = v;
        changed(nothing);
    } else {
        L.now.voicesync = v;
        changed(nothing);
        if (v)
            restart(all_voices());
    }
}

void lfo_load(const Lfo *l)
{
    u32 sync;
    L.selected = 0;
    L.last[0] = L.last[1] = UNKNOWN;
#ifdef PLUS
    if (!l) {                                                  /* the switches count: LFO1 has a plain wave again. Korg's code sets its target. */
        if (lfo_seconds() & 1) {
            L.second &= ~1;
            L.borrowed = 0;
            send_wave1();
        }
        return;
    }
    L.second = (L.second & 1) | (L.loading & 2);
    L.second_saved = L.loading;
#else
    if (!l)
        return;
#endif
    sync = l->voicesync && !L.now.voicesync;
    L.touched = 0;
    L.now = L.saved = *l;
#ifdef PLUS
    if (random2())
        begin_values(0, l->voicesync);
    changed(everything);
    L.live = in_use();
    if (random2())
        restart(all_voices());
#else
    changed(everything);
    L.live = !lfo_same(l, &LFO_OFF);                           /* if it was in use, it is now off */
#endif
    if (sync)
        restart(all_voices());
}

/* ---- panel ---- */

static void copy(char *to, const char *s)
{
    while ((*to++ = *s++))
        ;
}

void lfo_text(u32 id, u32 v, char *to)
{
    if (v > lfo_max(id))
        v = 0;
#ifdef PLUS
    if (id == M_WAVE || id == M_LFO1_WAVE) {
        copy(to, v > 2 ? SECOND_MENU[v - 3] : MENU_TEXT[v]);
        return;
    }
    if (id == M_TARGET && v == 3) {
        copy(to, "LFO1 Rate");
        return;
    }
#endif
    if (id == M_DEPTH)
        number_signed(to, (int)v - 511);
    else if (id == M_RATE) {
        if (beats_menu(id))
            tempo_rate_text(to, v << 6);
        else
            number(to, v);
    } else
        copy(to, MENU_TEXT[id < M_RATE ? 3 * (id - M_WAVE) + v : id == M_OSC ? 9 + v : 13 + v]);
}

/* Marks beside a knob's value as stock's 0x0804655C and 0x0804377A choose them */
static u32 knob_mark(u32 knob, u32 old, u32 v, u32 saved)
{
    u32 bit = 1u << (knob - KNOB_RATE), m = mark(v, saved);
    if (!m && L.touched & bit) {                               /* jumped past the saved value */
        if (old + 2 >= saved && saved > v)
            m = 2;
        else if (saved + 2 >= old && saved < v)
            m = 3;
    }
    L.touched |= bit;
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

/* RATE or INT moved. Returns 1 if it was for LFO2. */
u32 lfo_knob(u32 param, u32 v)
{
    char text[8];
    u32 i = param - P_RATE, old, m;
    int n;
    if (i > 1)
        return 0;
    if (!L.selected) {
        L.last[i] = UNKNOWN;                                   /* it moved without us */
        return 0;
    }
    KNOB_LAST[param] = UNKNOWN;                                /* and now without stock */
    old = i ? L.now.depth : L.now.rate;
    n = follow(&L.last[i], old, v, 1);
    if (n < 0)
        return 1;
    m = knob_mark(KNOB_RATE + i, old, n, i ? L.saved.depth : L.saved.rate);
    if ((u32)n != old) {
        if (i)
            set_depth(n);
        else
            set_rate(n);
    }
    if (i)
        number_signed(text, n - 512);
    else if (L.now.mode == BPM)
        tempo_rate_text(text, n);
    else
        number_padded(text, n);
    popup(12, i ? "LFO2 INT" : "LFO2 RATE", text, m);
    return 1;
}

/* A switch of the LFO section moved. Returns 1 if the mod used it. */
u32 lfo_switch(u32 sw, u32 position)
{
    u32 id = sw == SW_WAVE ? M_WAVE : sw == SW_MODE ? M_MODE : M_TARGET, i = id - M_WAVE;
    if (sw != SW_WAVE && sw != SW_MODE && sw != SW_TARGET)
        return 0;
#ifdef PLUS
    /* SHIFT + MODE chooses the LFO, SHIFT + WAVE the second waves */
    if (sw == SW_WAVE) {
        u32 lfo2 = L.selected, second = shift_held() ? 3 : 0, bit = lfo2 ? 2 : 1;
        if (!lfo2 && step_held())                              /* a step's motion has only the normal waves */
            return second != 0;
        if (!lfo2 && !second) {
            if (lfo_seconds() & 1 && param_value(P_WAVE) == position) {    /* Korg's code sees no change */
                L.second &= ~1;
                L.borrowed = 0;
                send_wave1();
            }
            return 0;
        }
        lfo_set(lfo2 ? M_WAVE : M_LFO1_WAVE, position + second);
        popup(13, lfo2 ? NAME[0] : "LFO1 WAVE", second ? SECOND_POPUP[position] : POPUP_TEXT[position],
              !(L.second_saved & bit) == !second && position == (lfo2 ? L.saved.wave : param_saved(P_WAVE)));
        return 1;
    }
    if (sw == SW_TARGET) {
        u32 lfo2 = L.selected, bit = lfo2 ? 2 : 1, held = !lfo2 && step_held();
        if (shift_held()) {                                    /* top 2 LFO1's rate, 1 LFO2's. Not its own. */
            if (position != (lfo2 ? 2 : 1) || held)            /* a step's motion has only the normal targets */
                return 1;
            if (lfo2)
                lfo_set(M_TARGET, 3);
            else if (!(lfo_aims() & 1))
                choose_aim1(1);
            popup(13, lfo2 ? "LFO2 TO" : "LFO1 TO", lfo2 ? "L1 RATE" : "L2 RATE", (L.aim_saved & bit) != 0);
            return 1;
        }
        if (!lfo2) {
            if (!held && lfo_aims() & 1 && param_value(P_TARGET) == position)    /* Korg's code sees no change */
                choose_aim1(0);
            return 0;
        }
    }
    if (sw == SW_MODE && shift_held()) {                       /* top 2 LFO1, 1 LFO2, bottom 0 nothing */
#else
    if (sw == SW_WAVE && shift_held()) {                       /* top 2 LFO1, 1 LFO2, bottom 0 nothing */
#endif
        if (position) {
            L.selected = position == 1;
            popup(13, "LFO EDIT", L.selected ? "LFO2" : "LFO1", 0);
        }
        return 1;
    }
    if (!L.selected)
        return 0;
    lfo_set(id, position);
#ifdef PLUS
    if (i == 2 && L.aim_saved & 2) {
        popup(13, NAME[i], POPUP_TEXT[3 * i + position], 0);
        return 1;
    }
#endif
    popup(13, NAME[i], POPUP_TEXT[3 * i + position], position == (i == 0 ? L.saved.wave : i == 1 ? L.saved.mode : L.saved.target));
    return 1;
}
