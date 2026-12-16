/* The Towers Rebuilt - installer helper: 16-bit PCM -> Xbox ADPCM (IMA ADPCM in 36-byte blocks per channel), the
   format of the USA disc's music and ambience banks. The European disc keeps 127 of those tracks as WMA instead; the
   installer decodes them with FFmpeg and this writes them back in the format the port plays (see xbox_adpcm.py).

   A block, per channel: 4-byte header {i16 the first sample, u8 the step index, u8 0}, then 8 chunks of 4 bytes per
   channel (interleaved), each 8 samples as nibbles, low nibble first: 65 samples per channel per block.
   Built into xadpcm.dll by build_installer.ps1; xbox_adpcm.py does the same in Python when the DLL is missing. */
#include <stdint.h>

static const int STEP[89] = {7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55,
    60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494,
    544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
    3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818,
    18500, 20350, 22385, 24623, 27086, 29794, 32767};
static const int IDX[8] = {-1, -1, -1, -1, 2, 4, 6, 8};

/* one sample: the nibble nearest to it, and the decoder's state after it (kept equal to what the game will decode) */
static int nibble(int s, int *pred, int *idx)
{
    int st = STEP[*idx], diff = s - *pred, nib = 0;
    if (diff < 0) { nib = 8; diff = -diff; }
    if (diff >= st) { nib |= 4; diff -= st; }
    if (diff >= st >> 1) { nib |= 2; diff -= st >> 1; }
    if (diff >= st >> 2) { nib |= 1; }
    int d = st >> 3;
    if (nib & 1) d += st >> 2;
    if (nib & 2) d += st >> 1;
    if (nib & 4) d += st;
    int p = (nib & 8) ? *pred - d : *pred + d;
    *pred = p < -32768 ? -32768 : p > 32767 ? 32767 : p;
    int i = *idx + IDX[nib & 7];
    *idx = i < 0 ? 0 : i > 88 ? 88 : i;
    return nib;
}

/* pcm: blocks * 65 frames of ch interleaved samples; out: blocks * 36 * ch bytes; idx: ch step indices, carried
   from one call to the next (start at 0). Returns the bytes written. */
__declspec(dllexport) int xadpcm_encode(const int16_t *pcm, int blocks, int ch, uint8_t *out, int *idx)
{
    uint8_t *o = out;
    for (int b = 0; b < blocks; b++, pcm += 65 * ch, o += 36 * ch) {
        for (int c = 0; c < ch; c++) {
            int pred = pcm[c], ix = idx[c];
            o[4 * c] = (uint8_t)(pred & 0xff);
            o[4 * c + 1] = (uint8_t)((pred >> 8) & 0xff);
            o[4 * c + 2] = (uint8_t)ix;
            o[4 * c + 3] = 0;
            for (int k = 0; k < 8; k++) {
                uint8_t *q = o + 4 * ch + 4 * (k * ch + c);
                for (int j = 0; j < 4; j++) {
                    int lo = nibble(pcm[(1 + 8 * k + 2 * j) * ch + c], &pred, &ix);
                    int hi = nibble(pcm[(2 + 8 * k + 2 * j) * ch + c], &pred, &ix);
                    q[j] = (uint8_t)(lo | hi << 4);
                }
            }
            idx[c] = ix;
        }
    }
    return (int)(o - out);
}
