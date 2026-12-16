/* The Xbox program's builds: see xbe_regions.h. */
#include "xbe_regions.h"

static int build = XBE_USA;

static uint32_t rd32(const uint8_t *p) { return (uint32_t)p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

int xbe_build_detect(const uint8_t *x, size_t len)
{
    build = XBE_UNKNOWN;
    if (!x || len < 0x200 || x[0] != 'X' || x[1] != 'B' || x[2] != 'E' || x[3] != 'H') return build;
    /* the certificate (its address at +0x118, from the image base at +0x104): the game's regions at +0xA0
       (1 North America, 2 Japan, 4 the rest of the world) */
    uint32_t base = rd32(x + 0x104), cert = rd32(x + 0x118);
    uint32_t region = 0;
    if (cert >= base && cert - base + 0xA4 <= len) region = rd32(x + (cert - base) + 0xA0);
    if (len == 2224128 && (region & 1)) build = XBE_USA;
    else if (len == 2244608 && (region & 4)) build = XBE_EUROPE;
    return build;
}

int xbe_build(void) { return build; }

const char *xbe_build_name(int b)
{
    return b == XBE_USA ? "USA" : b == XBE_EUROPE ? "Europe" : "unknown";
}

/* the European build against the USA one (tools/formats/xbe_map.py, every table the port reads found at the shift by its
   code and its bytes): the data from the shop's tables to the HUD's moved by 0x2A20, the music's and echoes' tables by 0x2A58,
   the front end's particle start-up code by 0x18E0. (The HUD's record 12 is where the shift says, with Europe's own values.) */
static const struct { uint32_t lo, hi, shift; } EUROPE[] = {
    { 0x19D000, 0x1BC000, 0x2A20 },
    { 0x1D7C00, 0x1D7F00, 0x2A58 },
    { 0x111E00, 0x112400, 0x18E0 },
};

uint32_t xbe_va(uint32_t usa_va)
{
    if (build != XBE_EUROPE) return usa_va;
    for (unsigned i = 0; i < sizeof EUROPE / sizeof *EUROPE; i++)
        if (usa_va >= EUROPE[i].lo && usa_va < EUROPE[i].hi) return usa_va + EUROPE[i].shift;
    return usa_va;
}
