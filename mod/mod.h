/* Shared by eg.c and the LFOs' file (lfo2.c, or lfos.c in version 2): Korg's functions and data, and what the
   files use from each other. PLUS: version 2. */
#ifndef MOD_H
#define MOD_H
#include <stdint.h>
#ifdef PLUS
#include "matrix.h"
#endif

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

/* Korg's functions */
#define FN(addr, ret, ...) ((ret (*)(__VA_ARGS__))((addr) | 1))
#define step_held       FN(0x0802071C, u32, void)              /* the controls set a step's motion now */
#define shift_held      FN(0x08043724, u32, void)
#define send_sustain    FN(0x0802A6D2, u32, u32, u32)          /* (unused, 0-1023) */
#define send_release    FN(0x0802A6DA, u32, u32, u32)          /* (unused, 0-1023) */
#define get_setting     FN(0x0804470C, u32, u32)
#define close_shortcuts FN(0x08043600, void, void)
#define show_popup      FN(0x08048798, void, u32, const char *, const char *, u32)
#define number_padded   FN(0x0804276A, u32, char *, u32)
#define number          FN(0x080427A4, u32, char *, int)
#define number_signed   FN(0x080427F6, u32, char *, int)
#define param_value     FN(0x08046504, u32, u32)               /* edited program */
#define param_saved     FN(0x080451EC, u32, u32)               /* saved program */
#define menu_entry_id   FN(0x0804C684, u32, void)
#define menu_show_value FN(0x0804D49C, void, u32)
#define program_valid   FN(0x08045D58, u32, const u8 *)
#define voice_packet    FN(0x0802840C, u32, u32, u8 *, u32)    /* (voices, packet, size) */
#define pitch_depth     FN(0x0802A4B2, int, u32)               /* LFO INT to pitch */
#define tempo_rate_text FN(0x0802A95E, void, char *, u32)      /* LFO RATE in BPM mode */
#define set_param       FN(0x08046A2C, void, u32, u32)         /* as from the menu */
#define send_lfo1_wave  FN(0x08029C34, u32, u32, u32)          /* (voices, wave | one-shot << 2) */
#define send_lfo1_amounts FN(0x0802A724, u32, u32, u32, u32)   /* (0, target, INT 0-1023) */
#define restart_lfo1    FN(0x0802AB30, void, u32, u32)         /* (0, voices) */
#define set_signal      FN(0x080090FC, void, u32, u32)         /* (task, bits), interrupts masked */

/* Korg's data */
#define PANEL_STATE  (*(volatile u8 *)0x20010982)              /* 7: Load Panel is running */
#define SCREEN       (*(volatile u8 *)0x20010A88)              /* 1 play, 5 PROGRAM EDIT, 12 shortcuts */
#define MENU_MAX     (*(volatile u16 *)0x20010FCC)             /* highest value of the open entry */
#define KNOB_MODE    (*(volatile u8 *)0x20010E12)              /* 0 Jump, 1 Catch, 2 Scale */
#define KNOB_LAST    ((volatile u16 *)0x20010CF0)              /* by parameter, for Catch and Scale */
#define MENU_PAGE    (*(volatile u8 *)0x2001100C)              /* PROGRAM EDIT: step button - 1 */
#define PARAM_MAX(i) (*(volatile u16 *)(0x200002CA + (i) * 32))
#define UNKNOWN 0xFFFF                                         /* knob position not seen yet */
#define CAUGHT  0xFFFE

enum { TOP = 1023 };

/* Menu numbers unused by stock. The order of the LFO2 ones is that of the menu. LFO3 has the same ones. */
enum { M_TYPE = 0xE0, M_SUSTAIN, M_RELEASE,
       M_WAVE, M_MODE, M_TARGET, M_RATE, M_DEPTH, M_OSC, M_KEYSYNC, M_VOICESYNC,
#ifdef PLUS
       M_LFO1_WAVE,
#endif
       M_END };

typedef struct {                                               /* one LFO's settings */
    u8 wave, mode, target, osc, keysync, voicesync;            /* numbers as LFO1's parameters */
    u16 rate, depth;                                           /* 0-1023, depth 512 = none */
} Lfo;

/* eg.c */
void popup(u32 kind, const char *name, const char *value, u32 mark);
int follow(volatile u16 *last, u32 cur, u32 v, u32 exact);
u32 mark(u32 v, u32 saved);

/* meter.c, for the test build only */
void meter_knob(u32 v);

/* lfo2.c, lfos.c */
extern const Lfo LFO_OFF;
u32 lfo_same(const volatile Lfo *a, const volatile Lfo *b);
void lfo_get(Lfo *to);
void lfo_written(void);
void lfo_load(const Lfo *l);                                   /* 0: Load Panel. Version 2: here and in lfo_get two, LFO2 and LFO3 */
#ifdef PLUS
/* Version 2's waves are the second ones of the three switch positions: sample & hold for square, sample & glide
   for triangle, reverse saw for saw. A bit for each LFO that has the second one, LFO1 at bit 0. Its wave stays
   the first. */
u32 lfo_seconds(void);
/* A target can also be another LFO's rate. The normal one is kept, but not used then. For each LFO two bits, LFO1
   at bit 0: the number of the LFO whose rate it moves, 0 for none. */
/* A slot of the mod matrix (matrix.c). All 0: empty. */
typedef struct { u8 source, to; short amount; } Slot;          /* amount -511 to 511 */
typedef struct { u8 seconds, aims; Slot slot[SLOTS]; } More;
u32 lfo_aims(void);
void lfo_load_more(const More *m);                             /* before lfo_load */
u32 lfo_of_page(void);                                         /* the LFO (0 to 2) that the open menu page sets */
u32 lfo_value(u32 lfo, u32 id);
u32 lfo_max(u32 lfo, u32 id);
void lfo_set(u32 lfo, u32 id, u32 v);
u32 lfo_edited(void);                                          /* the LFO (0 to 2) that the panel's LFO section sets */
void lfo_knobs_lost(void);
void lfo_wanted(void);                                         /* the matrix may want one that doesn't run yet */
void mod_knobs_lost(void);                                     /* the knobs moved without us */
/* matrix.c */
void matrix_pack(u8 *b);                                       /* 20 bytes, all 0 before */
void matrix_unpack(const u8 *b, Slot *to);
u32 matrix_used(void);
void matrix_load(const Slot *from);
void matrix_loaded(void);
u32 matrix_moves(void);                                        /* a bit for each LFO whose rate a slot moves */
void matrix_reversed(u32 bits);                                /* bit 0, 1: LFO2, LFO3 has a reverse saw */
void lfo_moved(void);                                          /* matrix_moves() may have changed */
u32 matrix_wants(u32 lfo);                                     /* a slot has LFO 0 to 2 as its source */
void lfo_text(u32 lfo, u32 id, u32 v, char *to);
#else
u32 lfo_value(u32 id);
u32 lfo_max(u32 id);
void lfo_set(u32 id, u32 v);
void lfo_text(u32 id, u32 v, char *to);
#endif
u32 lfo_knob(u32 param, u32 v);
u32 lfo_switch(u32 sw, u32 position);
#endif
