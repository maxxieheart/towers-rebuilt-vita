"""The Towers Rebuilt - installer: the European disc's WMA music and ambience back into Xbox ADPCM.

The European Xbox disc keeps 127 of its stream tracks (music, ambience: SOUND/S_WB_<level>.xwb) as WMA, each a complete
ASF file, where the USA disc has Xbox ADPCM, the only format the port plays. convert_bank() rewrites such a bank: every
WMA entry is decoded with FFmpeg to 16-bit PCM and encoded to Xbox ADPCM (xadpcm.c, built into xadpcm.dll; the same in
Python here when the DLL is missing, much slower), the other entries are kept as they are.

Bank (WBND, version 2): header u32s {"WBND", 2, bank header offset, length, entries offset, entries length, names
offset, length, data offset, data length}; entries of 24 bytes {u32 flags, u32 format, u32 data offset (from the data
offset), u32 length, u32 loop start, u32 loop length}; format bits 0-1 the kind (1 Xbox ADPCM, 2 WMA), 2-4 the channels,
5-22 the rate; bit 31 set on WMA. The data 0x800-aligned.
"""
import ctypes
import os
import struct
import subprocess
import sys

ALIGN = 0x800
_STEP = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97,
         107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796,
         876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428,
         4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350,
         22385, 24623, 27086, 29794, 32767]
_IDX = [-1, -1, -1, -1, 2, 4, 6, 8]
_dll = None


def _load_dll():
    global _dll
    if _dll is None:
        _dll = False
        here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        for p in (os.path.join(here, "xadpcm.dll"),
                  os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "build", "installer", "xadpcm.dll")):
            if os.path.isfile(p):
                try:
                    d = ctypes.CDLL(os.path.abspath(p))
                    d.xadpcm_encode.restype = ctypes.c_int
                    d.xadpcm_encode.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_char_p,
                                                ctypes.POINTER(ctypes.c_int)]
                    _dll = d
                    break
                except OSError:
                    pass
    return _dll or None


def _encode_py(pcm, blocks, ch, idx):
    smp = struct.unpack("<%dh" % (blocks * 65 * ch), pcm)
    out = bytearray(36 * ch * blocks)
    step, tab = _STEP, _IDX
    for b in range(blocks):
        base, o = b * 65 * ch, b * 36 * ch
        for c in range(ch):
            pred, ix = smp[base + c], idx[c]
            struct.pack_into("<hBB", out, o + 4 * c, pred, ix, 0)
            nibs = []
            for n in range(1, 65):
                s = smp[base + n * ch + c]
                st = step[ix]
                diff = s - pred
                nib = 0
                if diff < 0:
                    nib, diff = 8, -diff
                if diff >= st:
                    nib |= 4
                    diff -= st
                if diff >= st >> 1:
                    nib |= 2
                    diff -= st >> 1
                if diff >= st >> 2:
                    nib |= 1
                d = st >> 3
                if nib & 1:
                    d += st >> 2
                if nib & 2:
                    d += st >> 1
                if nib & 4:
                    d += st
                pred = pred - d if nib & 8 else pred + d
                pred = -32768 if pred < -32768 else 32767 if pred > 32767 else pred
                ix += tab[nib & 7]
                ix = 0 if ix < 0 else 88 if ix > 88 else ix
                nibs.append(nib)
            for k in range(8):
                q = o + 4 * ch + 4 * (k * ch + c)
                for j in range(4):
                    out[q + j] = nibs[8 * k + 2 * j] | nibs[8 * k + 2 * j + 1] << 4
            idx[c] = ix
    return bytes(out)


def encode(pcm, ch, idx):
    """Whole blocks of 65 frames (len(pcm) a multiple of 130 * ch) -> Xbox ADPCM; idx: the channels' step indices."""
    blocks = len(pcm) // (130 * ch)
    if not blocks:
        return b""
    dll = _load_dll()
    if dll:
        out = ctypes.create_string_buffer(36 * ch * blocks)
        arr = (ctypes.c_int * ch)(*idx)
        n = dll.xadpcm_encode(pcm, blocks, ch, out, arr)
        idx[:] = list(arr)
        return out.raw[:n]
    return _encode_py(pcm, blocks, ch, idx)


def wma_to_adpcm(ffmpeg, wma_path, ch, rate, dst, cancel=None):
    """Decode one WMA file with FFmpeg and write its Xbox ADPCM to the open file dst; returns the bytes written."""
    flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
    p = subprocess.Popen([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", wma_path, "-f", "s16le",
                          "-acodec", "pcm_s16le", "-ac", str(ch), "-ar", str(rate), "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         creationflags=flags)
    unit = 130 * ch                    # 65 frames of 16-bit samples
    chunk = unit * 4096
    idx, left, written = [0] * ch, b"", 0
    try:
        while True:
            if cancel and cancel():
                p.kill()
                raise InterruptedError("stopped")
            data = p.stdout.read(chunk)
            if not data:
                break
            data = left + data
            whole = len(data) - len(data) % unit
            enc = encode(data[:whole], ch, idx)
            dst.write(enc)
            written += len(enc)
            left = data[whole:]
    finally:
        p.stdout.close()
        p.wait()
    if p.returncode:
        raise RuntimeError("FFmpeg could not decode %s" % os.path.basename(wma_path))
    if left:                           # (the last block padded with silence)
        enc = encode(left + b"\0" * (unit - len(left)), ch, idx)
        dst.write(enc)
        written += len(enc)
    return written


def has_wma(bank):
    """bank: its bytes (at least up to the end of its entries) or a file's path"""
    if isinstance(bank, str):
        with open(bank, "rb") as f:
            h = f.read(0x28)
            if len(h) < 0x28:
                return False
            eo, el = struct.unpack_from("<II", h, 16)
            f.seek(0)
            bank = f.read(eo + el)
    if len(bank) < 0x28 or bank[:4] != b"WBND" or struct.unpack_from("<I", bank, 4)[0] != 2:
        return False
    eo, el = struct.unpack_from("<II", bank, 16)
    if eo + el > len(bank):
        return False
    return any(struct.unpack_from("<I", bank, eo + 24 * i + 4)[0] & 3 == 2 for i in range(el // 24))


def convert_bank(src_bytes, dst_path, ffmpeg, work, cancel=None, progress=None):
    """A stream bank with WMA entries -> the same bank with them in Xbox ADPCM, written to dst_path."""
    b = src_bytes
    eo, el = struct.unpack_from("<II", b, 16)
    d0 = struct.unpack_from("<I", b, 32)[0]
    n = el // 24
    head = bytearray(b[:d0])
    tmp = os.path.join(work, "track.wma")
    wma = [i for i in range(n) if struct.unpack_from("<I", b, eo + 24 * i + 4)[0] & 3 == 2]
    done = 0
    with open(dst_path, "wb") as f:
        f.write(head)                                     # (rewritten at the end with the new entries)
        pos = 0
        for i in range(n):
            flags, fmt, off, ln, ls, ll = struct.unpack_from("<6I", b, eo + 24 * i)
            if pos % ALIGN:
                f.write(b"\0" * (ALIGN - pos % ALIGN))
                pos += ALIGN - pos % ALIGN
            if fmt & 3 == 2:
                ch, rate = (fmt >> 2) & 7, (fmt >> 5) & 0x3FFFF
                with open(tmp, "wb") as t:
                    t.write(b[d0 + off:d0 + off + ln])
                new_len = wma_to_adpcm(ffmpeg, tmp, ch, rate, f, cancel)
                fmt = (fmt & 0x7FFFFFFC) | 1
                done += 1
                if progress:
                    progress(done / len(wma))
            else:
                f.write(b[d0 + off:d0 + off + ln])
                new_len = ln
            struct.pack_into("<6I", head, eo + 24 * i, flags, fmt, pos, new_len, ls, ll)
            pos += new_len
        if pos % ALIGN:
            f.write(b"\0" * (ALIGN - pos % ALIGN))
            pos += ALIGN - pos % ALIGN
        struct.pack_into("<I", head, 36, pos)
        f.seek(0)
        f.write(head)
    if os.path.isfile(tmp):
        os.remove(tmp)
    return len(wma)
