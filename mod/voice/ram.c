/* Version 2: the control interrupt and a part of the VPM engine run from RAM.
 *
 * It's most of what the voice chip does besides the sound engine, and 81,000 times a second it has to wait
 * for the flash wherever the small cache doesn't hold it anymore. RAM has no waits, if the code is fetched the
 * way ST's manual recommends (RM0368 2.3.1): with the RAM shown at address 0.
 *
 * The code is the same as in the flash. Korg's part is copied from this chip's own flash. build_mod.py makes
 * the list of pieces: the table of vectors, Korg's routine and its constants, and our hooks linked for the RAM.
 *
 * The engine: its loop for one sample is longer than the 1 KB code cache, so nearly every line had to be read
 * again each time. With the loop's second half and the functions that look up a wave in RAM, the first half fits
 * the cache. The whole loop in RAM would be worse: it's mostly 32-bit instructions with data from the same RAM.
 * h_engine (fixes.s) leads there. The engine calls the functions by pointers in RAM, which are in the list too. */
#include <stdint.h>

#define W(a) (*(volatile uint32_t *)(a))
#define VECTORS W(0xE000ED08)                           /* where the processor finds the table of vectors */
#define CLOCKS W(0x40023844)
#define AT_ZERO W(0x40013800)                           /* what is at address 0. 3: the RAM */
#define korg_timers ((void (*)(void))(0x080018F0 | 1))
#define FLASH 0x08000000u

typedef struct { volatile uint16_t *to; const uint16_t *from; uint32_t n; } Piece;
extern const uint8_t ram_pieces[], ram_vectors[];       /* from build_mod.py */

/* 0x080058F6, just before Korg's start-up starts the timers. The sound and the serial port run already, so the
 * table of vectors has to be read from the flash's own address before something else is shown at 0. */
__attribute__((used)) void ram_start(void)
{
    for (const Piece *p = (const Piece *)ram_pieces; p->n; p++)
        for (uint32_t i = 0; i < p->n; i++)
            p->to[i] = p->from[i];
    VECTORS = FLASH;
    __asm volatile("dsb");
    CLOCKS |= 1 << 14;
    (void)CLOCKS;                                       /* ST: a clock needs a moment */
    AT_ZERO = 3;
    (void)AT_ZERO;
    __asm volatile("dsb\n isb");
    VECTORS = (uint32_t)ram_vectors;
    __asm volatile("dsb");
    korg_timers();
}
