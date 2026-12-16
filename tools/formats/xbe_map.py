"""Where the USA Default.xbe's tables are in another build of the game (the European disc): the addresses the port reads.

    python -I tools/formats/xbe_map.py <USA Default.xbe> <other Default.xbe> [--c]

The port reads its menus' tables, the HUD's layout, the cheat codes, the music's timing and the echoes from fixed addresses of
the USA program (src/platform/game_tables.c, src/game/hud/hud.c, src/game/frontend/cheats.c, src/game/world/music.c). Another
build has the same tables at other addresses: its code grew, its sections moved. Two ways to find each one, which must agree:
  - by the code: every table's address is in an instruction of the USA code; the same instructions in the other build (found by
    their bytes, the image addresses in them left out) hold its address there;
  - by the data: the table's own bytes in the other build's data (pointers left out: they move too), near where its section moved.
Prints each address, both answers and whether they agree; --c prints the C table for the port (src/platform/xbe_regions.c).
Only addresses come out of this, nothing of the programs.
"""
import struct
import sys

# (name, USA address, bytes to compare, kind: "data" or "code")
TPL_AT = [0x1AC978, 0x1AD058, 0x1A4B90, 0x1A8B28, 0x1A98E8, 0x1A0018, 0x1AD580, 0x1ABC30, 0x1AFC48, 0x1A1938, 0x1B0948, 0x1B2110]
HUD_EL = [0x1b2110, 0x1b3848, 0x1b4608, 0x1b4a58, 0x1b4ea8, 0x1b52f8, 0x1b5748, 0x1b5b98, 0x1b5fe8, 0x1b6438, 0x1b6888,
          0x1b7808, 0x1b7e10, 0x1b7200, 0x1b8a20, 0x1b9028, 0x1b8260, 0x1b9630, 0x1baa00, 0x1b9c38, 0x1ba240]
ROOTS = ([("tpl%d" % i, v, 0xdc, "data") for i, v in enumerate(TPL_AT)] +
         [("ls_str", 0x1A46C4, 28, "data"), ("ls_pic", 0x1A49D4, 16, "data"), ("buy_pic", 0x19FF54, 28, "data"),
          ("buy_combo", 0x19D278, 36, "data"), ("buy_demo", 0x19D4B4, 32, "data"), ("pfx", 0x1B1668, 0x20, "data"),
          ("pfx_lo", 0x1B1660, 8, "data"), ("load", 0x1BB1D8, 24, "data"), ("load_map", 0x1BB250, 64, "data"),
          ("help_page", 0x1B151C, 80, "data"), ("help_line", 0x1B160C, 36, "data"), ("pad_map", 0x1B0C68, 64, "data"),
          ("cheat_codes", 0x1b13d0, 0x18, "data"), ("music_timing", 0x1d7c80, 16, "data"),
          ("echo_pick", 0x1d7da8, 40, "data"), ("echo_presets", 0x1d7dd0, 16, "data")] +
         [("hud%d" % i, v, 0x34, "data") for i, v in enumerate(HUD_EL)] +
         [("pfx_code0", 0x111EB0, 32, "code"), ("pfx_code0_end", 0x1121B4, 16, "code"),
          ("pfx_code1", 0x1121C0, 32, "code"), ("pfx_code1_end", 0x1122FD, 16, "code")])


class Xbe:
    def __init__(self, path):
        self.d = open(path, "rb").read()
        if self.d[:4] != b"XBEH":
            raise SystemExit("%s is not an XBE" % path)
        base = struct.unpack_from("<I", self.d, 0x104)[0]
        n, hdr = struct.unpack_from("<II", self.d, 0x11c)
        self.sec = []
        for i in range(n):
            _, va, vsz, raw, rsz, name = struct.unpack_from("<IIIIII", self.d, hdr - base + i * 0x38)
            nm = self.d[name - base:self.d.index(b"\0", name - base)].decode()
            self.sec.append((nm, va, vsz, raw, rsz))
        self.lo = min(s[1] for s in self.sec)
        self.hi = max(s[1] + s[2] for s in self.sec)

    def section(self, va):
        for s in self.sec:
            if s[1] <= va < s[1] + s[2]:
                return s
        return None

    def off(self, va):
        s = self.section(va)
        if not s or va - s[1] >= s[4]:
            return None
        return s[3] + va - s[1]

    def read(self, va, n):
        o = self.off(va)
        return self.d[o:o + n] if o is not None else None

    def is_ptr(self, v):
        return self.lo <= v < self.hi


def masked(x, data):
    """the words of data, pointers into the image as None"""
    words = []
    for i in range(0, len(data) - 3, 4):
        v = struct.unpack_from("<I", data, i)[0]
        words.append(None if x.is_ptr(v) else v)
    return words


def by_data(us, eu, va, n):
    """the address in eu whose bytes match va's in us (pointers left out), searched near where va's section moved"""
    want = us.read(va, n)
    if want is None:
        return None, "not in the file"
    mw = masked(us, want)
    if sum(w is not None for w in mw) < 2:
        return None, "only pointers"
    s = us.section(va)
    es = next((e for e in eu.sec if e[0] == s[0]), None)
    if not es:
        return None, "no such section"
    hits = []
    start = es[1] + (va - s[1]) - 0x8000
    for cand in range(max(es[1], start - start % 4), min(es[1] + es[4] - n, start + 0x10000), 4):
        got = eu.read(cand, n)
        if got is None:
            continue
        mg = masked(eu, got)
        if all(a is None and b is None or a == b for a, b in zip(mw, mg)):
            hits.append(cand)
    if len(hits) == 1:
        return hits[0], "unique"
    return (hits[0] if hits else None), ("%d matches" % len(hits))


def code_refs(x, va):
    """the places in .text where the 4 bytes of va (or va + small offsets) stand"""
    text = next(s for s in x.sec if s[0] == ".text")
    blob = x.d[text[3]:text[3] + text[4]]
    out = []
    key = struct.pack("<I", va)
    i = blob.find(key)
    while i >= 0:
        out.append(text[1] + i)
        i = blob.find(key, i + 1)
    return out


def code_pattern(x, at, before=24, after=24):
    """the bytes around an instruction's address field, each 4-byte image address in them left out"""
    o = x.off(at)
    b = bytearray(x.d[o - before:o + 4 + after])
    mask = [True] * len(b)
    for i in range(0, len(b) - 3):
        if x.is_ptr(struct.unpack_from("<I", b, i)[0]):
            for k in range(4):
                mask[i + k] = False
    return bytes(b), mask


def find_code(eu, pat, mask):
    text = next(s for s in eu.sec if s[0] == ".text")
    blob = eu.d[text[3]:text[3] + text[4]]
    # anchor on the longest run of kept bytes
    best, run, start = (0, 0), 0, 0
    for i, m in enumerate(mask + [False]):
        if m:
            if run == 0:
                start = i
            run += 1
        else:
            if run > best[1]:
                best = (start, run)
            run = 0
    a0, alen = best
    if alen < 6:
        return []
    anchor = pat[a0:a0 + alen]
    out = []
    i = blob.find(anchor)
    while i >= 0:
        s = i - a0
        if s >= 0 and s + len(pat) <= len(blob) and all(not m or blob[s + k] == pat[k] for k, m in enumerate(mask)):
            out.append(text[1] + s)
        i = blob.find(anchor, i + 1)
    return out


def by_code(us, eu, va):
    """eu's address for va, read from the same instructions in eu's code"""
    answers = {}
    for ref in code_refs(us, va)[:8]:
        pat, mask = code_pattern(us, ref)
        for at in find_code(eu, pat, mask):
            o = eu.off(at + 24)
            v = struct.unpack_from("<I", eu.d, o)[0]
            answers[v] = answers.get(v, 0) + 1
    if not answers:
        return None, "no code match"
    v = max(answers, key=answers.get)
    return v, "%d agree%s" % (answers[v], "" if len(answers) == 1 else ", %d other answers" % (len(answers) - 1))


def code_start(us, eu, va):
    """a place in the code itself (a function's start or end): the same bytes in eu"""
    o = us.off(va)
    pat = us.d[o - 8:o + 24]
    mask = [True] * len(pat)
    for i in range(len(pat) - 3):
        if us.is_ptr(struct.unpack_from("<I", pat, i)[0]):
            for k in range(4):
                mask[i + k] = False
    hits = find_code(eu, pat, mask)
    return (hits[0] + 8 if len(hits) == 1 else None), ("%d matches" % len(hits))


def main():
    us, eu = Xbe(sys.argv[1]), Xbe(sys.argv[2])
    rows, bad = [], 0
    for name, va, n, kind in ROOTS:
        if kind == "code":
            got, how = code_start(us, eu, va)
            rows.append((name, va, got, how, None, ""))
            bad += got is None
            continue
        d, dhow = by_data(us, eu, va, n)
        c, chow = by_code(us, eu, va)
        final = c if c is not None else d
        agree = c is not None and d is not None and c == d
        if c is not None and d is not None and c != d:
            bad += 1
        if final is None:
            bad += 1
        rows.append((name, va, final, "code: %s %s; data: %s %s" % (hex(c) if c else "-", chow, hex(d) if d else "-", dhow),
                     agree, ""))
    for name, va, got, how, agree, _ in rows:
        print("%-14s %08x -> %-10s %s%s" % (name, va, ("%08x" % got) if got else "?", how,
                                             "" if agree is None else ("  AGREE" if agree else "")))
    print("%d of %d found%s" % (sum(r[2] is not None for r in rows), len(rows), "" if not bad else ", %d to look at" % bad))
    if "--c" in sys.argv:
        print("static const uint32_t XBE_EU_MAP[][2] = {")
        for name, va, got, *_ in rows:
            print("    { 0x%06x, 0x%06x },   /* %s */" % (va, got or 0, name))
        print("};")


if __name__ == "__main__":
    main()
