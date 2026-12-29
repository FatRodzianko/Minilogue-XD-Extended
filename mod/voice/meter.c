/* Load meter in the voice chip, for the test build only.
 *
 * Korg's audio interrupt makes the next 16 samples each time the DMA has played 16. It has until
 * the next time to finish, about 333 us. The control interrupt can interrupt it, so its work is part of
 * the measured time. Command 0x0B asks for the longest time since the last question, and for the
 * number of late blocks since power-on. */
#include <stdint.h>

#define CYCLES (*(volatile uint32_t *)0xE0001004)       /* the processor's cycle counter */
#define CYCLES_ON (*(volatile uint32_t *)0xE0001000)
#define TRACE_ON (*(volatile uint32_t *)0xE000EDFC)
#define DMA_FLAGS (*(volatile uint32_t *)0x40026004)
#define PLAYED 0x30                                     /* the audio stream's half and end flags */
#define reply_start ((void (*)(uint8_t *, uint32_t))(0x08001B28 | 1))   /* writes the first two bytes */
#define reply_send ((uint32_t (*)(const uint8_t *, uint32_t))(0x08001BF8 | 1))

typedef struct { uint32_t longest, late, blocks, mark, period; } Meter;
#define M (*(volatile Meter *)0x2000DCC0)               /* unused RAM, cleared at power-on */

__attribute__((used)) void audio_done(uint32_t start)
{
    uint32_t t = CYCLES - start;
    if (!(CYCLES_ON & 1)) {
        TRACE_ON |= 1 << 24;
        CYCLES_ON |= 1;
        return;
    }
    if (t > M.longest)
        M.longest = t;
    if (DMA_FLAGS & PLAYED)                             /* the next block is due already */
        M.late++;
    if (!(++M.blocks & 255)) {                          /* cycles per block. Overload can only make it longer. */
        uint32_t p = (start - M.mark) >> 8;
        if (M.blocks > 256 && (!M.period || p < M.period))
            M.period = p;
        M.mark = start;
    }
}

__attribute__((used)) void load_ask(const uint8_t *p)
{
    uint8_t d[8];
    uint32_t period = M.period, v = 0, late = M.late;
    (void)p;
    if (period)
        v = (M.longest * 1000 + period - 1) / period;   /* tenths of a percent */
    M.longest = 0;
    if (v > 0x3FFF)
        v = 0x3FFF;
    reply_start(d, 0x71);
    d[2] = v & 0x7F;
    d[3] = v >> 7;
    d[4] = late & 0x7F;
    d[5] = late >> 7 & 0x7F;
    d[6] = 0;
    reply_send(d, 7);
}
