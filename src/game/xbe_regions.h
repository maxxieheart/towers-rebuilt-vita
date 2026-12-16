/* The Xbox program's builds: which one the player's Default.xbe is, and where its tables are.
 *
 * The port reads tables from fixed addresses of the USA Default.xbe (the menus' layouts, the HUD, the cheat codes, the music's
 * timing, the echoes: src/platform/game_tables.c, hud.c, cheats.c, music.c). The European disc's Default.xbe (En, Fr, De, Es,
 * It, Nl) holds the same tables at other addresses: its code grew and its sections moved. xbe_va() takes a USA address and
 * gives the one in the build that was read; the shifts were measured with tools/formats/xbe_map.py (each table found twice,
 * by the code that uses it and by its own bytes) - only addresses, nothing of the programs. */
#ifndef LOTR_XBE_REGIONS_H
#define LOTR_XBE_REGIONS_H

#include <stddef.h>
#include <stdint.h>

enum { XBE_UNKNOWN = 0, XBE_USA = 1, XBE_EUROPE = 2 };

/* which build x is (by its size and its certificate's region); remembered for xbe_va() */
int xbe_build_detect(const uint8_t *x, size_t len);
int xbe_build(void);
const char *xbe_build_name(int build);
/* a USA table's address in the build detected last (the same address for the USA build or an address not known to move) */
uint32_t xbe_va(uint32_t usa_va);

#endif
