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
#ifdef METER
enum { SW_PICK = SW_WAVE };                                    /* with SHIFT, picks the LFO. 2.18 stays as it was tested */
#else
enum { SW_PICK = SW_MODE };
#endif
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
} State;
#define L (*(State *)0x20015840)                               /* unused RAM, cleared at start-up */
_Static_assert(offsetof(State, live) == 21 && offsetof(State, ran) == 24 && offsetof(State, due) == 28, "see h_tick");

const Lfo LFO_OFF = {1, NORMAL, PITCH, 0, 0, 0, 680, 512};     /* Korg's defaults for LFO1 */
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
void lfo_written(void) { L.saved = L.now; }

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

static void send_wave(void) { send(C_WAVE, L.now.wave | (L.now.mode == ONE_SHOT) << 2, 1, 0, 0); }

static void send_targets(void)
{
    const u8 *o = OSC_BITS + 3 * L.now.osc;
    send(C_TARGETS, (o[0] ? 9 : 0) | (o[1] ? 0x12 : 0) | (o[2] ? 0x24 : 0), 1, 0, 0);
}

static void send_amounts(void)
{
    u32 d = L.now.depth, t = L.now.target;
    send(C_AMOUNTS, t == PITCH ? pitch_depth(d) : 0, 3, t == CUTOFF ? d << 3 : 0x1000, t == SHAPE ? d << 3 : 0x1000);
}

static void send_mode(void)
{
    send_wave();
    send_rate();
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
}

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
    else if (!lfo_same(&L.now, &LFO_OFF)) {
        everything();
        restart(all_voices());
        L.live = 1;
    }
}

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

/* The sending task woke up */
void mod_send_restarts(void)
{
    u8 p[3];
    u32 voices = L.pending ? take(&L.pending) : 0;
    if (!voices || !L.live)
        return;
    p[0] = 0x80;                                               /* Korg's sender fills in the voices */
    p[1] = C_RESTART;
    p[2] = 0;
    voice_packet(voices, p, 3);
}

/* One step of the tempo clock */
void mod_clock(void)
{
    u32 i, voices = 0, length = BEATS[L.now.rate >> 6];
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
    return id == M_WAVE ? L.now.wave : id == M_MODE ? L.now.mode : id == M_TARGET ? L.now.target
        : id == M_OSC ? L.now.osc : id == M_KEYSYNC ? L.now.keysync : L.now.voicesync;
}

u32 lfo_max(u32 id)
{
    return id == M_RATE ? beats_menu(id) ? TOP >> 6 : TOP : id == M_DEPTH ? TOP - 1 : id == M_OSC ? 3 : id < M_RATE ? 2 : 1;
}

static void set_rate(u32 v) { L.now.rate = v; changed(send_rate); }
static void set_depth(u32 v) { L.now.depth = v; changed(send_amounts); }

/* From a switch or the menu */
void lfo_set(u32 id, u32 v)
{
    u32 old = lfo_value(id);
    if (v == old || v > lfo_max(id))
        return;
    if (id == M_WAVE) {
        L.now.wave = v;
        changed(send_wave);
    } else if (id == M_MODE) {
        L.now.mode = v;
        changed(v && old ? send_rate : send_mode);             /* one-shot goes with the wave */
    } else if (id == M_TARGET) {
        L.now.target = v;
        changed(send_amounts);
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
    if (!l)
        return;
    sync = l->voicesync && !L.now.voicesync;
    L.touched = 0;
    L.now = L.saved = *l;
    changed(everything);
    L.live = !lfo_same(l, &LFO_OFF);                           /* if it was in use, it is now off */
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
    if (sw == SW_PICK && shift_held()) {                       /* top 2 LFO1, 1 LFO2, bottom 0 nothing */
        if (position) {
            L.selected = position == 1;
            popup(13, "LFO EDIT", L.selected ? "LFO2" : "LFO1", 0);
        }
        return 1;
    }
    if (!L.selected)
        return 0;
    lfo_set(id, position);
    popup(13, NAME[i], POPUP_TEXT[3 * i + position], position == (i == 0 ? L.saved.wave : i == 1 ? L.saved.mode : L.saved.target));
    return 1;
}
