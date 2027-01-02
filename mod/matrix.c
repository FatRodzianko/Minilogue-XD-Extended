/* Version 2: the mod matrix. Eight slots per program: a source moves a destination by an amount. Here are its screen,
 * its controls and its place in a program. The voice chips do the rest, see voice/matrix.c.
 *
 * SHIFT + EDIT MODE opens the screen: a row for each slot, five at a time, with the columns SRC, AMT and DST.
 * Buttons 1-8 go to a slot, or to the next column if it's the slot already. 13-16 go left, down, up and right, and
 * PROGRAM/VALUE changes the cell. Only the buttons that do something are lit, and the slot's own blinks. On SRC and DST
 * a knob chooses what it stands for, and doesn't change the sound. EXIT and EDIT leave, and WRITE goes on to
 * writing the program.
 */
#include "mod.h"

#define draw_text FN(0x08025D88, u32, u32, u32, u32, u32, u32, u32, u32, const char *)  /* (0, font, how, x, y, w, h, text) */
#define draw_layer FN(0x08025F3C, u32, u32, u32)               /* (0, 0: the menus' picture, 1: the scope) */
#define hide_window FN(0x0802606C, u32, u32, u32)
#define draw_clear FN(0x0804A606, void, void)
#define draw_hold FN(0x08026156, u32, u32, u32)                /* what comes until it ends appears at once */
#define korg_button FN(0x08041BC0, u32, u32, u32, u32)
#define korg_encoder FN(0x08041CF0, u32, u32, u32, int)
#define KORG_HELD (*(volatile u32 *)0x200109CC)               /* a bit for each button that Korg's code saw go down */
#define korg_knob FN(0x08041E70, u32, u32, u32, u32)
#define korg_switch FN(0x08041ABC, u32, u32, u32, u32)
#define button_lights FN(0x08049BE4, void, u32, u32)          /* (0: steady, 2: blinks slowly, a bit for each of the 16) */
#define TIME (*(volatile u32 *)0x40000C24)                      /* in microseconds */

static const char SOURCE[SOURCES][6] = {"---", "LFO1", "LFO2", "LFO3", "ENV1", "ENV2", "VELO", "KEY", "JOY X", "JOY Y", "CV1", "CV2", "RND",
                                       "AT", "VOICE"};
static const char TO[DESTINATIONS][8] = {"---", "PITCH", "VCO1 P", "VCO2 P", "VCO1 S", "VCO2 S", "CUTOFF", "RESO", "X MOD",
                                         "L1 RT", "L2 RT", "L3 RT", "VCO1 L", "VCO2 L", "MULTI L", "MULTI P",
                                         "MULTI S", "AMP", "AMT 1", "AMT 2", "AMT 3", "AMT 4", "AMT 5", "AMT 6", "AMT 7", "AMT 8",
                                         "SHIFT S"};

enum { B_EDIT = 0x10, B_EXIT, B_WRITE, B_SHIFT, PLAY = 1, HELP = 12, MATRIX = 14 };    /* buttons, and values of SCREEN */
enum { K_JOY_X, K_JOY_Y, K_MASTER, KNOBS = 28 };
enum { ROWS = 5, C_SOURCE = 0, C_AMOUNT, C_TO, COLUMNS, HIGHEST = 511 };
enum { TURN = 400, TILT = 4096 };                              /* of 16,384: a knob has to move this far to choose, and
                                                                  the joystick from its middle */
enum { LIT = 0xF0FF };                                         /* buttons 1-8 and 13-16 */
enum { AGAIN = 250000 };                                       /* a slot's button pressed twice within 0.25 s counts once */
enum { TAIL = 200000 };                                        /* the last values of a turn come up to 0.1 s after it */
enum { OUTSIDE = 6, MIDDLE = 0x2000 };                         /* sources that the voices can't know: joystick, CV IN, aftertouch */

typedef struct {
    Slot slot[SLOTS];
    u8 row, column, top;                                       /* the cell, and the first row on the screen */
    u8 live;                                                   /* a bit for each slot that the voices have */
    u16 at[KNOBS];                                             /* where a knob was when it last did something */
    short outside[OUTSIDE];                                    /* where they are now, 0: middle */
    u8 uses;                                                   /* a bit for each that a slot uses */
    u8 knob;                                                   /* the last one that was turned to choose, */
    u32 when;                                                  /* and when */
    u32 chosen;                                                /* when a button went to another slot */
} State;
#define T (*(volatile State *)0x20015E00)                      /* unused RAM, cleared at start-up */
_Static_assert(sizeof(State) <= 0x200, "0x20016000 is in use");

/* ---- to the voices ---- */

static void send(u32 n, u32 source, u32 to, int amount)
{
    u8 p[7];
    u32 a = amount + 512;
    p[0] = 0x8F;
    p[1] = C_SLOT;
    p[2] = n;
    p[3] = source;
    p[4] = to;
    p[5] = a & 0x7F;
    p[6] = a >> 7;
    voice_packet(0xF, p, sizeof p);
}

static void send_value(u32 n, int v)
{
    u32 a = v + MIDDLE;
    u8 p[7] = {0x8F, C_SLOT, n, a & 0x7F, a >> 7};
    voice_packet(0xF, p, sizeof p);
}

/* k: 0 joystick X, 1 Y, 2 CV IN 1, 3 CV IN 2, 5 aftertouch: the source's number from S_JOY_X on */
static void send_outside(u32 k)
{
    int at;
    do
        send_value(S_JOY_X + k, at = T.outside[k]);
    while (T.outside[k] != at);                                /* it moved while a program loads: the newer value came first */
}

void matrix_reversed(u32 bits) { send_value(N_REVERSED, bits); }

/* k for a source, OUTSIDE if the voices know it */
static u32 outside_of(u32 source)
{
    return source >= S_JOY_X && source <= S_PRESSURE && source != S_RANDOM ? source - S_JOY_X : OUTSIDE;
}

/* It does something, or with an amount of 0 it will once another slot moves its amount */
static u32 complete(u32 n)
{
    u32 to = T.slot[n].to, amount = T.slot[n].amount;
    for (u32 i = 0; i < SLOTS; i++)
        amount |= T.slot[i].to == D_AMOUNT + n && T.slot[i].source;
    return T.slot[n].source && to && amount;
}

/* bits: the slots that changed. One that another slot completes or doesn't any longer goes along. */
static void send_slots(u32 bits)
{
    u32 live = 0, uses = 0, used = T.uses;
    for (u32 i = 0; i < SLOTS; i++)
        if (complete(i)) {
            live |= 1 << i;
            uses |= 1 << outside_of(T.slot[i].source);
        }
    T.uses = uses;                                             /* from now on each movement is sent */
    for (u32 k = 0; k < OUTSIDE; k++)                          /* first where it is, then what it does */
        if (uses >> k & ~used >> k & 1)
            send_outside(k);
    bits |= live ^ T.live;
    T.live = live;
    lfo_moved();
    for (u32 i = 0; i < SLOTS; i++) {
        u32 on = live >> i & 1;
        if (bits >> i & 1)
            send(i, on ? T.slot[i].source : 0, on ? T.slot[i].to : 0, on ? T.slot[i].amount : 0);
    }
}

/* The joystick, CV IN or its MIDI message moved: see h_control and h_bend. from: Korg's numbers, 0 joystick up,
   1 down, each from the middle on, 2 and 3 CV IN, 4 aftertouch. BEND is ours: joystick sideways, also from a motion. */
enum { BEND = 5 };
void matrix_control(u32 v, u32 from)
{
    int at = (int)v - MIDDLE;
    u32 k = from == BEND ? 0 : from < 2 ? 1 : from == 4 ? S_PRESSURE - S_JOY_X : from;
    if (from == 4)
        at = v >> 1;                                           /* from 0 on, not from the middle */
    if (from < 2) {
        if (!v && (from ? T.outside[1] > 0 : T.outside[1] < 0))
            return;                                            /* it's on the other side */
        at = from ? -(int)((v + 1) >> 1) : (int)(v >> 1);
    }
    if (T.outside[k] == at)
        return;
    T.outside[k] = at;
    if (T.uses >> k & 1)
        send_outside(k);
}

/* An LFO that is only used here still has to run. See in_use in lfos.c. */
u32 matrix_wants(u32 lfo)
{
    for (u32 i = 0; i < SLOTS; i++)
        if (T.slot[i].source == S_LFO1 + lfo)
            return 1;
    return 0;
}

u32 matrix_moves(void)
{
    u32 m = 0;
    for (u32 i = 0; i < SLOTS; i++) {
        u32 lfo = T.slot[i].to - D_RATE1;
        if (T.live >> i & 1 && lfo < 3)
            m |= 1 << lfo;
    }
    return m;
}

/* 0x08023FB4, a note goes to the voices: its velocity goes along in flags that Korg's code leaves 0. See h_velocity. */
u32 matrix_velocity(u32 flags, u32 velocity) { return T.live || SCREEN == MATRIX ? flags | (velocity & 127) << 7 : flags; }

/* ---- in a program: 20 bits for a slot, source (4), destination (5), amount (10, signed), 0 ---- */

void matrix_pack(u8 *b)
{
    for (u32 i = 0; i < SLOTS; i++) {
        u32 v = T.slot[i].source | T.slot[i].to << 4 | (T.slot[i].amount & 1023) << 9;
        b += i & 1 ? 3 : 0;
        if (i & 1) {
            b[-1] |= v << 4;
            b[0] = v >> 4;
            b[1] = v >> 12;
            b += 2;
        } else {
            b[0] = v;
            b[1] = v >> 8;
            b[2] = v >> 16;
        }
    }
}

void matrix_unpack(const u8 *b, Slot *to)
{
    for (u32 i = 0; i < SLOTS; i++) {
        const u8 *p = b + (i * 5 >> 1);
        u32 v = (p[0] | p[1] << 8 | p[2] << 16) >> (i & 1 ? 4 : 0);
        int amount = (int)(v << 13) >> 22;
        to[i].source = v & 15;
        to[i].to = v >> 4 & 31;
        to[i].amount = amount;
        if (to[i].source >= SOURCES || to[i].to >= DESTINATIONS || v >> 19 & 1 || amount < -HIGHEST)
            to[i].source = to[i].to = to[i].amount = 0;        /* from a later version */
    }
}

u32 matrix_used(void)
{
    u32 used = 0;
    for (u32 i = 0; i < SLOTS; i++)
        used |= T.slot[i].source | T.slot[i].to | T.slot[i].amount;
    return used;
}

static void draw(void);

void matrix_load(const Slot *from)
{
    for (u32 i = 0; i < SLOTS; i++)
        T.slot[i] = from[i];
    if (T.live)
        send(N_EMPTY, 0, 0, 0);
    T.live = 0;
    send_slots(0);
}

void matrix_loaded(void)
{
    lfo_wanted();
    if (SCREEN == MATRIX)
        draw();
}

/* ---- the screen ---- */

static void cell(u32 r, u32 c)
{
    static const u8 X[COLUMNS] = {0, 39, 78}, WIDE[COLUMNS] = {37, 37, 50};
    char n[8];
    if (c == C_AMOUNT)
        number_signed(n, T.slot[r].amount);
    draw_text(0, 2, r == T.row && c == T.column ? 2 : 1, X[c], 10 + 11 * (r - T.top), WIDE[c], 10,
              c == C_AMOUNT ? n : c ? TO[T.slot[r].to] : SOURCE[T.slot[r].source]);
}

static void draw(void)
{
    draw_hold(0, 1);
    hide_window(0, 1);
    hide_window(0, 2);
    draw_layer(0, 0);
    draw_clear();
    draw_text(0, 2, 2, 0, 0, 37, 9, "SRC");
    draw_text(0, 2, 2, 39, 0, 37, 9, "AMT");
    draw_text(0, 2, 2, 78, 0, 50, 9, "DST");
    for (u32 r = T.top, end = r + ROWS; r < end; r++)
        for (u32 c = 0; c < COLUMNS; c++)
            cell(r, c);
    draw_hold(0, 0);
}

static void knobs_unknown(void)
{
    for (u32 i = 0; i < KNOBS; i++)
        T.at[i] = UNKNOWN;
}

static void lights(void)
{
    button_lights(0, LIT);
    button_lights(2, 1u << T.row);
}

static void go(u32 row, u32 column)
{
    u32 r = T.row, c = T.column;
    knobs_unknown();                                           /* the end of a turn isn't meant for the next cell */
    T.row = row;
    T.column = column;
    lights();
    if (row < T.top || row >= T.top + (u32)ROWS) {
        T.top = row < T.top ? row : row - ROWS + 1;
        draw();
        return;
    }
    cell(r, c);
    cell(row, column);
}

/* ---- the controls. These four stand in front of Korg's own functions. ---- */

u32 matrix_button(u32 kind, u32 button, u32 down)
{
    if (!PANEL_STATE && button == B_EDIT && down && SCREEN != MATRIX && shift_held() && (SCREEN == PLAY || SCREEN == HELP)) {
        knobs_unknown();
        SCREEN = MATRIX;
        draw();
        lights();
        return 0;
    }
    if (SCREEN != MATRIX || PANEL_STATE)
        return korg_button(kind, button, down);
    if (!down && KORG_HELD >> button & 1)                      /* it went down before the matrix opened */
        return korg_button(kind, button, 0);
    if (button >= B_WRITE && button != B_SHIFT && (!down || shift_held()))    /* neither Load Panel and the like, nor what */
        return 0;                                              /* the button does without SHIFT */
    if (button >= B_EDIT && button <= B_WRITE) {
        if (!down)
            return 0;
        button_lights(2, 0);
        SCREEN = 5;                                            /* leave as a page of PROGRAM EDIT is left */
        korg_button(kind, B_EXIT, 1);
        if (button != B_EXIT)
            korg_button(kind, B_EXIT, 0);
        return button == B_WRITE ? korg_button(kind, B_WRITE, 1) : 0;
    }
    if (button > 15)
        return korg_button(kind, button, down);
    if (down) {
        u32 r = T.row, c = T.column;
        if (button < SLOTS && button != r) {
            T.chosen = TIME;
            go(button, c);
        } else if (button < SLOTS) {
            if (TIME - T.chosen >= AGAIN)
                go(r, c < COLUMNS - 1 ? c + 1 : 0);
        } else if (button == 12 && c)
            go(r, c - 1);
        else if (button == 13 && r < SLOTS - 1)
            go(r + 1, c);
        else if (button == 14 && r)
            go(r - 1, c);
        else if (button == 15 && c < COLUMNS - 1)
            go(r, c + 1);
    }
    return 0;
}

/* Korg's code shows the steps or the keyboard on the buttons when the KEYBOARD switch moves */
u32 matrix_switch(u32 kind, u32 which, u32 position)
{
    u32 r = korg_switch(kind, which, position);
    if (SCREEN == MATRIX)
        lights();
    return r;
}

static int size(int v) { return v < 0 ? -v : v; }

static int limited(int v, int low, int high) { return v < low ? low : v > high ? high : v; }

static void changed(void)
{
    lfo_wanted();
    send_slots(1u << T.row);
    cell(T.row, T.column);
}

u32 matrix_encoder(u32 kind, u32 which, int steps)
{
    volatile Slot *s = &T.slot[T.row];
    if (SCREEN != MATRIX || PANEL_STATE || which != 1)
        return korg_encoder(kind, which, steps);
    if (T.column == C_SOURCE)
        s->source = limited(s->source + steps, 0, SOURCES - 1);
    else if (T.column == C_TO)
        s->to = limited(s->to + steps, 0, DESTINATIONS - 1);
    else
        s->amount = limited(s->amount + steps * (shift_held() ? 25 : 1), -HIGHEST, HIGHEST);
    changed();
    return 0;
}

enum { EDITED_LFO = 0x80 };                                    /* the one the LFO section sets */
static const u8 AS_SOURCE[KNOBS] = {[17] = S_ENV2, [18] = S_ENV1, [19] = S_ENV1, [20] = S_ENV1, [21] = S_ENV1, [22] = S_ENV2,
                                    [23] = S_ENV2, [24] = EDITED_LFO, [25] = EDITED_LFO};
static const u8 AS_TO[KNOBS] = {[6] = D_PITCH1, [7] = D_SHAPE1, [8] = D_PITCH2, [9] = D_SHAPE2, [10] = D_CROSS, [11] = D_MSHAPE, [12] = D_LEVEL1,
                                [13] = D_LEVEL2, [14] = D_MLEVEL, [15] = D_CUTOFF, [16] = D_RESONANCE, [24] = EDITED_LFO};
/* The parameter that Korg's code keeps each knob's place for, from knob 3 on, in Korg's own table. Three knobs have three
   each: this, and the next two here. */
#define PARAMETER(knob) ((const u8 *)0x0806EFA8)[knob]

/* The end of a turn that chose, after a button went on to the next cell or left. It isn't meant for what comes then. */
static u32 tail(u32 knob)
{
    if (TIME - T.when >= TAIL)
        T.knob = K_JOY_X;                                      /* none: that one passes in any case */
    return knob > K_JOY_Y && knob == T.knob;
}

u32 matrix_knob(u32 kind, u32 knob, u32 v)
{
    volatile Slot *s = &T.slot[T.row];
    u32 was, to, p;
    int d;
    if (SCREEN != MATRIX || PANEL_STATE || knob == K_MASTER || knob >= KNOBS)     /* the volume always works */
        return tail(knob) && !PANEL_STATE ? 0 : korg_knob(kind, knob, v);
    if (knob <= K_JOY_Y) {                                     /* so does the joystick, and it chooses as well */
        to = S_JOY_X + knob;
        was = T.at[!knob];                                     /* held at an angle, the direction that is further out counts */
        T.at[knob] = v;
        d = size((int)v - MIDDLE);
        if (T.column == C_SOURCE && s->source != to && d >= TILT && (was == UNKNOWN || d > size((int)was - MIDDLE))) {
            s->source = to;
            changed();
        }
        return korg_knob(kind, knob, v);
    }
    was = T.at[knob];
    if (T.column == C_AMOUNT) {
        T.at[knob] = v;
        return tail(knob) ? 0 : korg_knob(kind, knob, v);
    }
    if (tail(knob) && was == UNKNOWN)                          /* still the turn for the cell before */
        return 0;
    T.knob = knob;
    T.when = TIME;
    if (was == UNKNOWN)
        T.at[knob] = was = v;
    /* It turns without changing the sound, so later it has to be picked up again, as after a program load */
    p = PARAMETER(knob);
    KNOB_LAST[p] = UNKNOWN;
    if (knob == 11)
        KNOB_LAST[p + 1] = KNOB_LAST[p + 2] = UNKNOWN;
    if (knob >= 26)
        KNOB_LAST[p + 4] = KNOB_LAST[p + 8] = UNKNOWN;
    mod_knobs_lost();
    d = (int)v - (int)was;
    if (d < TURN && d > -TURN)
        return 0;
    T.at[knob] = v;
    to = T.column ? AS_TO[knob] : AS_SOURCE[knob];
    if (!to)
        return 0;
    if (to == D_MSHAPE && shift_held())
        to = D_MSHIFT;
    if (to == EDITED_LFO)
        to = (T.column ? D_RATE1 : S_LFO1) + lfo_edited();
    if (T.column)
        s->to = to;
    else
        s->source = to;
    changed();
    return 0;
}
