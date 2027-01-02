/* minilogue xd mod: EG Type (AR, ADSR, ASR), EG Sustain and EG Release, and saving those and
   LFO2's settings (lfo2.c) with each program.

   Runs inside Korg's 2.10 main program. hooks.s holds the entry points, tools/build_mod.py
   puts everything in place. */
#include "mod.h"

enum { AR, ADSR, ASR };
enum { P_ATTACK = 0x32, P_DECAY = 0x33, P_EG_INT = 0x34, SW_TARGET = 13 };

typedef struct {
    u8 type, release_set;                                      /* release_set: 0 = use decay */
    u16 sustain, release;                                      /* kept when the type changes */
} Eg;

typedef struct {
    Eg eg, saved;                                              /* being edited, and as stored */
    u16 sent_sustain;                                          /* what the voices have. 0 at power-on */
    u16 last[2];                                               /* SHIFT knobs: like KNOB_LAST */
    u8 force_popup, pad;
} State;
#define S (*(volatile State *)0x20015800)                      /* unused RAM, cleared at start-up */

/* Storage in a program's sequence: the top 6 bits of data byte 6 of the 64 motion steps, which
   stock never uses. Together that's 48 bytes. All zero: a program without our settings.
   Later settings go into the unused bytes, so 0 there must always mean "as stock". */
enum { STEPS = 64, BLOCK = 48, MARK = 0xE6, VERSION = 1 };
enum { B_MARK, B_VERSION, B_TYPE, B_RELEASE_SET, B_SUSTAIN, B_RELEASE = 6, B_LFO = 8, B_LFO3 = 15, B_SECONDS = 22, B_AIMS, B_SLOTS, B_CRC = 46 };
/* B_LFO: 1 if LFO2 is used, wave | mode << 2 | target << 4, rate (2), depth (2),
   osc | key sync << 2 | voice sync << 3. B_LFO3, version 2: the same for LFO3.
   B_SECONDS, version 2: see lfo_seconds. Version 1 plays the wave these belong to instead.
   B_AIMS, version 2: see lfo_aims.
   B_SLOTS, version 2 from 4.01: the mod matrix (20), see matrix_pack. */

#ifdef PLUS
#define MORE(x) , x
enum { LFOS = 2 };                                             /* LFO2, LFO3 */
#else
#define MORE(x)
enum { LFOS = 1 };
#endif

static const char *const TYPE[] = {"AR", "ADSR", "ASR"};

static u32 release_value(void) { return S.eg.release_set ? S.eg.release : param_value(P_DECAY); }

static u32 step_at(u32 i) { return 0x3C + (i >> 2) * 0x34 + (i & 3) * 7; }

/* CRC-16 (CCITT) of everything before B_CRC */
static u32 crc(const u8 *b)
{
    u32 c = 0xFFFF, i, k;
    for (i = 0; i < B_CRC; i++)
        for (c ^= b[i] << 8, k = 0; k < 8; k++)
            c = (c << 1 ^ (c & 0x8000 ? 0x1021 : 0)) & 0xFFFF;
    return c;
}

#ifdef PLUS
static u32 unpack_lfo(const u8 *f, Lfo *to)                    /* returns 0 for bad ones */
{
    Lfo n;
    if (!f[0])
        return 1;
    n.wave = f[1] & 3;
    n.mode = f[1] >> 2 & 3;
    n.target = f[1] >> 4;
    n.rate = f[2] | f[3] << 8;
    n.depth = f[4] | f[5] << 8;
    n.osc = f[6] & 3;
    n.keysync = f[6] >> 2 & 1;
    n.voicesync = f[6] >> 3;
    if (f[0] > 1 || n.wave > 2 || n.mode > 2 || n.target > 2 || n.rate > TOP || n.depth > TOP || !n.depth || n.voicesync > 1)
        return 0;
    *to = n;
    return 1;
}

static void pack_lfo(u8 *f, const Lfo *l)
{
    f[0] = 1;
    f[1] = l->wave | l->mode << 2 | l->target << 4;
    f[2] = l->rate;
    f[3] = l->rate >> 8;
    f[4] = l->depth;
    f[5] = l->depth >> 8;
    f[6] = l->osc | l->keysync << 2 | l->voicesync << 3;
}
#endif

/* Reads a sequence's settings. Returns 0 and leaves the defaults if it holds none, or bad ones. */
static u32 unpack(const u8 *seq, Eg *e, Lfo *l MORE(More *m))
{
    u8 b[BLOCK];
#ifdef PLUS
    Lfo n[2];
#else
    u8 *f = b + B_LFO;
    Lfo n;
#endif
    u32 i, bits = 0;
    e->type = e->release_set = 0;
    e->sustain = e->release = 0;
#ifdef PLUS
    l[0] = l[1] = n[0] = n[1] = LFO_OFF;
    m->seconds = m->aims = 0;
    for (i = 0; i < SLOTS; i++)
        m->slot[i] = (Slot){0, 0, 0};
#else
    *l = n = LFO_OFF;
#endif
    if (seq[0] != 'S' || (seq[1] != 'Q' && (seq[1] != 'E' || seq[2] != 'Q' || seq[3] != 'D')))
        return 0;                                              /* the two marks stock takes */
    for (i = 0; i < STEPS; i++) {
        bits = bits << 6 | seq[step_at(i)] >> 2;
        if ((i & 3) == 3) {
            u8 *p = b + (i >> 2) * 3;
            p[0] = bits >> 16;
            p[1] = bits >> 8;
            p[2] = bits;
        }
    }
    if (b[B_MARK] != MARK || (b[B_CRC] | b[B_CRC + 1] << 8) != (int)crc(b))
        return 0;
    if (b[B_TYPE] > ASR || b[B_RELEASE_SET] > 1 || (b[B_TYPE] == ADSR && !b[B_RELEASE_SET]) || b[B_SUSTAIN + 1] > 3 || b[B_RELEASE + 1] > 3)
        return 0;
#ifdef PLUS
    if (!unpack_lfo(b + B_LFO, n) || !unpack_lfo(b + B_LFO3, n + 1))
        return 0;
    l[0] = n[0];
    l[1] = n[1];
#else
    if (f[0]) {
        n.wave = f[1] & 3;
        n.mode = f[1] >> 2 & 3;
        n.target = f[1] >> 4;
        n.rate = f[2] | f[3] << 8;
        n.depth = f[4] | f[5] << 8;
        n.osc = f[6] & 3;
        n.keysync = f[6] >> 2 & 1;
        n.voicesync = f[6] >> 3;
        if (f[0] > 1 || n.wave > 2 || n.mode > 2 || n.target > 2 || n.rate > TOP || n.depth > TOP || !n.depth || n.voicesync > 1)
            return 0;
        *l = n;
    }
#endif
    e->type = b[B_TYPE];
    e->release_set = b[B_RELEASE_SET];
    e->sustain = b[B_SUSTAIN] | b[B_SUSTAIN + 1] << 8;
    e->release = b[B_RELEASE] | b[B_RELEASE + 1] << 8;
#ifdef PLUS
    m->seconds = b[B_SECONDS] & 7;
    i = b[B_AIMS];
    if (i < 64 && (i & 3) != 1 && (i >> 2 & 3) != 2 && i >> 4 != 3)    /* never its own, and nothing from a later version */
        m->aims = i;
    matrix_unpack(b + B_SLOTS, m->slot);
#endif
    return 1;
}

/* Puts the settings into a copy of the edited sequence. With nothing set the copy stays as stock's. */
void mod_pack(u8 *seq)
{
    u8 b[BLOCK];
    u32 i;
    Eg e = S.eg;
    Lfo l[LFOS];
#ifdef PLUS
    u32 used = 0;                                              /* bit per LFO */
    lfo_get(l);
    for (i = 0; i < LFOS; i++)
        if (!lfo_same(l + i, &LFO_OFF) || lfo_seconds() >> (i + 1) & 1)
            used |= 1u << i;
    if (!e.type && !e.release_set && !e.sustain && !used && !lfo_seconds() && !lfo_aims() && !matrix_used())
#else
    u8 *f = b + B_LFO;
    u32 lfo;
    lfo_get(l);
    lfo = !lfo_same(l, &LFO_OFF);
    if (!e.type && !e.release_set && !e.sustain && !lfo)
#endif
        return;
    for (i = 0; i < BLOCK; i++)
        b[i] = 0;
    b[B_MARK] = MARK;
    b[B_VERSION] = VERSION;
    b[B_TYPE] = e.type;
    b[B_RELEASE_SET] = e.release_set;
    b[B_SUSTAIN] = e.sustain;
    b[B_SUSTAIN + 1] = e.sustain >> 8;
    b[B_RELEASE] = e.release;
    b[B_RELEASE + 1] = e.release >> 8;
#ifdef PLUS
    for (i = 0; i < LFOS; i++)
        if (used >> i & 1)
            pack_lfo(b + B_LFO + i * (B_LFO3 - B_LFO), l + i);
    b[B_SECONDS] = lfo_seconds();
    b[B_AIMS] = lfo_aims();
    matrix_pack(b + B_SLOTS);
#else
    if (lfo) {
        f[0] = 1;
        f[1] = l->wave | l->mode << 2 | l->target << 4;
        f[2] = l->rate;
        f[3] = l->rate >> 8;
        f[4] = l->depth;
        f[5] = l->depth >> 8;
        f[6] = l->osc | l->keysync << 2 | l->voicesync << 3;
    }
#endif
    i = crc(b);
    b[B_CRC] = i;
    b[B_CRC + 1] = i >> 8;
    for (i = 0; i < STEPS; i++) {
        u8 *p = b + (i >> 2) * 3, *to = seq + step_at(i);
        u32 bits = p[0] << 16 | p[1] << 8 | p[2];
        *to = (*to & 3) | (bits >> (18 - 6 * (i & 3)) & 63) << 2;
    }
}

/* WRITE: the same, and these are now the saved settings */
void mod_pack_write(u8 *seq)
{
    mod_pack(seq);
    S.saved = S.eg;
    lfo_written();
}

/* The program's sequence is now the edited one. The settings are in S, so take their bits out:
   stock compares the whole sequence with an empty one to choose between clear and undo. */
void mod_clean(u8 *seq)
{
    Eg e;
    Lfo l[LFOS];
    u32 i;
#ifdef PLUS
    More more;
#endif
    if (unpack(seq, &e, l MORE(&more)))
        for (i = 0; i < STEPS; i++)
            seq[step_at(i)] &= 3;
}

static void update_sustain(void)
{
    u32 v = S.eg.type == AR ? 0 : S.eg.sustain;
    if (v != S.sent_sustain && send_sustain(0, v))
        S.sent_sustain = v;
}

static void set_type(u32 t)
{
    if (t > ASR || t == S.eg.type)
        return;
    if (t == ADSR && !S.eg.release_set) {
        S.eg.release = param_value(P_DECAY);
        S.eg.release_set = 1;
    }
    S.eg.type = t;
    update_sustain();
    send_release(0, t == ADSR ? S.eg.release : param_value(P_DECAY));
}

static void set_sustain(u32 v) { S.eg.sustain = v; update_sustain(); }

static void set_release(u32 v)
{
    u32 old = release_value();
    S.eg.release = v;
    S.eg.release_set = 1;
    if (S.eg.type == ADSR && v != old)
        send_release(0, v);
}

u32 mod_get(u32 id);
u32 mod_max(u32 id);

void popup(u32 kind, const char *name, const char *value, u32 mark)
{
    u32 screen = SCREEN;
    if (screen == 5) {                                         /* keep an open menu entry right */
        u32 id = menu_entry_id();
        if (id >= M_TYPE && id < M_END) {
            MENU_MAX = mod_max(id);
            menu_show_value(mod_get(id));
        }
        return;
    }
    if (screen != 1 && screen != 12)
        return;
    close_shortcuts();
    S.force_popup = 1;                                         /* also at Parameter Disp Normal */
    show_popup(kind, name, value, mark);
    S.force_popup = 0;
}

static void show_type(u32 kind) { popup(kind, "EG TYPE", TYPE[S.eg.type], S.eg.type == S.saved.type); }

/* * } { beside the value, as stock: same as saved, just below it, just above it */
u32 mark(u32 v, u32 saved)
{
    int d = (int)v - (int)saved;
    return d >= -2 && d <= 2 ? 1 : d < 0 && d > -31 ? 2 : d > 0 && d < 31 ? 3 : 0;
}

/* Stock's Catch and Scale (0x0804655C). Returns -1 while the knob must not change the value. */
int follow(volatile u16 *last, u32 cur, u32 v, u32 exact)
{
    u32 prev = *last, mode = KNOB_MODE, out;
    if (mode == 0)
        return v;
    if (prev == UNKNOWN) {
        *last = v;
        return -1;
    }
    if (prev == CAUGHT)
        return v;
    if (mode == 1) {
        if (prev < cur ? v < cur : prev == cur || v > cur) {
            *last = v;
            return -1;
        }
        *last = CAUGHT;
        return v;
    }
    if (v < prev)
        out = cur * v / prev;
    else if (cur == TOP)
        out = TOP;
    else {
        u32 span = TOP - prev, left = TOP - v, gap = TOP - cur;
        if (exact) {                                           /* Korg's: at full turn the value can drop */
            left = left ? left : TOP;
            span = span ? span : TOP;
            gap = gap == 1 && left == TOP && span == TOP ? 0 : (left * gap / span) & 0xFFFF;
            out = gap <= TOP ? TOP - gap : TOP;
        } else
            out = TOP - (left && span ? left * gap / span : 0);
    }
    *last = out == v ? CAUGHT : v;
    return out == cur ? -1 : (int)out;
}

/* A knob moved. Returns 1 if the mod used it, so stock must ignore it. */
u32 mod_knob(u32 param, u32 v)
{
    char text[8];
    u32 i = param - P_ATTACK;
    int n;
    if (PANEL_STATE == 7)
        return 0;
#ifdef METER
    if (param == P_EG_INT && shift_held()) {
        KNOB_LAST[param] = UNKNOWN;
        meter_knob(v);
        return 1;
    }
#endif
    if (i > 1)
        return lfo_knob(param, v);
    if (!shift_held()) {
        S.last[i] = UNKNOWN;                                   /* it moved without us */
        return 0;
    }
    KNOB_LAST[param] = UNKNOWN;                                /* and now without stock */
    if (i ? S.eg.type != ADSR : S.eg.type == AR) {
        S.last[i] = UNKNOWN;
        show_type(12);
        return 1;
    }
    n = follow(&S.last[i], i ? S.eg.release : S.eg.sustain, v, 0);
    if (n < 0)
        return 1;
    if (i)
        set_release(n);
    else
        set_sustain(n);
    number_padded(text, n);
    popup(12, i ? "EG RELEASE" : "EG SUSTAIN", text, mark(n, !i ? S.saved.sustain : S.saved.release_set ? S.saved.release : param_saved(P_DECAY)));
    return 1;
}

#ifdef PLUS
void mod_knobs_lost(void)
{
    S.last[0] = S.last[1] = UNKNOWN;
    lfo_knobs_lost();
}
#endif

/* A switch moved. Returns 1 if the mod used it. */
u32 mod_switch(u32 sw, u32 position)
{
    if (sw != SW_TARGET)
        return lfo_switch(sw, position);
    if (!shift_held())
        return 0;
    set_type(2 - position);                                    /* top 2 AR, 1 ADSR, bottom 0 ASR */
    show_type(13);
    return 1;
}

/* Stock copies decay to release here. */
u32 mod_decay_to_release(u32 a, u32 v) { return S.eg.type == ADSR ? 1 : send_release(a, v); }

/* A program is about to load. seq 0: it follows the program, as in stock. Load Panel reloads the
   one being edited, so it keeps the settings. */
void mod_load(const u8 *prog, const u8 *seq)
{
    Eg e;
    Lfo l[LFOS];
#ifdef PLUS
    More more;
#endif
    S.last[0] = S.last[1] = UNKNOWN;
    if (PANEL_STATE == 7) {
        lfo_load(0);
        return;
    }
    unpack(program_valid(prog) ? seq ? seq : prog + 0xA0 : (const u8 *)"", &e, l MORE(&more));
#ifdef PLUS
    lfo_load_more(&more);
    matrix_load(more.slot);
#endif
    lfo_load(l);
    S.eg = S.saved = e;
    if (S.sent_sustain)                                        /* always send it again, as stock does its own */
        S.sent_sustain = UNKNOWN;
    update_sustain();
    if (e.type == ADSR)                                        /* otherwise stock sends decay as release */
        send_release(0, e.release);
}

u32 mod_popup_setting(u32 id) { return S.force_popup ? 2 : get_setting(id); }

/* Menu: value, highest value, change, text */
#ifdef PLUS
#define PAGE_LFO lfo_of_page(),
#else
#define PAGE_LFO
#endif
u32 mod_get(u32 id)
{
    if (id >= M_WAVE && id < M_END)
        return lfo_value(PAGE_LFO id);
    return id == M_TYPE ? S.eg.type : id == M_SUSTAIN ? S.eg.sustain : id == M_RELEASE ? release_value() : 0;
}

u32 mod_max(u32 id)
{
    if (id <= 0x85)
        return PARAM_MAX(id);
    if (id >= M_WAVE && id < M_END)
        return lfo_max(PAGE_LFO id);
    return id == M_TYPE ? ASR : id == M_SUSTAIN || id == M_RELEASE ? TOP : 0;
}

void mod_set(u32 id, u32 v)
{
    if (id == M_TYPE)
        set_type(v);
    else if (id == M_SUSTAIN) {
        S.last[0] = UNKNOWN;
        set_sustain(v);
    } else if (id == M_RELEASE) {
        S.last[1] = UNKNOWN;
        set_release(v);
    } else
        lfo_set(PAGE_LFO id, v);
}

u32 mod_text(u32 id, u32 v, char *to)
{
    if (id == M_TYPE) {
        const char *s = TYPE[v > ASR ? AR : v];
        while ((*to++ = *s++))
            ;
        return 1;
    }
    if (id >= M_WAVE && id < M_END) {
        lfo_text(PAGE_LFO id, v, to);
        return 1;
    }
    if (id != M_SUSTAIN && id != M_RELEASE)
        return 0;
    number(to, v);
    return 1;
}
