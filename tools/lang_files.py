"""The translated texts for the data folder: lang/index.txt and, for each language, lang/<code>.txt and lang/<code>.glyphs.

    python -I tools/lang_files.py <output folder> [recomp folder] [disc folder]

Out of the community's translations in Gumpolas' TooTawersRecomp (twotowers/lang/<code>/, MIT, docs/third-party.md): every pack
there (38 languages beside English). They carry no game text: each is found by the FNV-1a hash of the English text's UTF-16 bytes.

A pack's game.txt has each text in the game's own character codes: the letters the game's fonts have as they are (32 - 255), the
others as codes from 0xE000 on, whose pictures are in the pack's glyphs.bin for each of the game's four font sizes (the format:
src/platform/hud_gl.c). So a language needs no font of the port's own, and Arabic, Hindi and Thai come already joined up.

Added here, from the user's own discs: the PS2 texts that differ from the Xbox's only by the buttons' names (the Vita shows those):
the Xbox's translation with the Vita's buttons. German, French, Spanish and Italian have the words for it below; in the other
languages the letters "A" and "Y" are changed where they are plainly the button (as often in the translation as in the English).

Output, none of it in git:
  index.txt       a line a language, in the order they are offered: code, "rtl" or "-", the spoken lines' prefix on the Xbox disc
                  or "-", the name in English, the name in its own letters (the game's codes) - separated by tabs
  <code>.txt      "<hash, 8 hex digits><TAB><text>", sorted by the hash, UTF-8
  <code>.glyphs   the pack's glyphs.bin, as it is but for letters that are only an empty box there (mended: all of the Greek ones)
  names.glyphs    tools/lang/names.glyphs as it is: the title's pictures of the names not in Latin letters
"""
import json
import os
import re
import struct
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/formats")
import bfutil  # noqa: E402
import text  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRIANGLE = {"de": "Dreieck", "fr": "Triangle", "es": "Triángulo", "it": "Triangolo"}
TRIGGER = {"de": "den linken Trigger", "fr": "la gâchette gauche", "es": "el gatillo izquierdo", "it": "il grilletto sinistro"}
VOICE = {"de": "DE_", "fr": "FR_", "es": "ES_", "es-419": "ES_", "it": "IT_"}

SHORT = {
    "de": {7: "Nochmal", 69: "Spiel speichern", 70: "Spiel laden"},
    "fr": {47: "Musique :", 50: "Jeu :", 46: "Voix :", 69: "Sauvegarder", 70: "Charger une partie", 401: "Expérience :"},
    "es": {47: "Música:", 50: "Juego:", 46: "Voces:", 69: "Guardar partida", 70: "Cargar partida", 53: "Elige la partida:", 401: "Experiencia:"},
    "it": {69: "Salva partita", 70: "Carica partita", 53: "Scegli la partita:", 401: "Esperienza:"},
}

# the names in English: what the title shows for a language whose own letters are not loaded
ENGLISH = {
    "fr": "French", "de": "German", "es": "Spanish (Spain)", "es-419": "Spanish (Latin America)", "it": "Italian",
    "pt-BR": "Portuguese (Brazil)", "pt-PT": "Portuguese (Portugal)", "nl": "Dutch", "sv": "Swedish", "da": "Danish",
    "nb": "Norwegian", "fi": "Finnish", "pl": "Polish", "cs": "Czech", "sk": "Slovak", "hu": "Hungarian", "ro": "Romanian",
    "hr": "Croatian", "tr": "Turkish", "el": "Greek", "bg": "Bulgarian", "ru": "Russian", "uk": "Ukrainian", "vi": "Vietnamese",
    "id": "Indonesian", "ja": "Japanese", "ko": "Korean", "zh-Hans": "Chinese (Simplified)", "zh-Hant": "Chinese (Traditional)",
    "th": "Thai", "hi": "Hindi", "he": "Hebrew", "ar": "Arabic", "cy": "Welsh", "ang": "Old English",
    "ang-Runr": "Old English (runes)", "non": "Old Norse", "la": "Latin",
}
# the order when the packs' own list (tools/lang/languages.json) is not there
ORDER = ["de", "fr", "es", "es-419", "it"]


def key(s):
    h = 0x811C9DC5
    for c in s.encode("utf-16-le"):
        h = ((h ^ c) * 0x01000193) & 0xFFFFFFFF
    return h


def strings(path):
    _, assets = bfutil.read_bundle(path)
    return [text.strings(bytes(a.data)) for a in assets if a.tag == 900][0]


def lone(t, letter):
    """the places where a capital stands alone: a button's name"""
    return [m.start() for m in re.finditer(r"(?<![A-Za-zÀ-ÿ])%s(?![A-Za-zÀ-ÿ])" % letter, t)]


def buttons(t, code, english):
    if code in TRIGGER:
        t = t.replace(TRIGGER[code], "L")
        t = re.sub(r"(?<=[ ])A(?=[ ,.\-]|$)", "X", t)
        return re.sub(r"(?<=[ ])Y(?=[ ,.\-]|$)", TRIANGLE[code], t)
    for letter, new in (("A", "X"), ("Y", "Triangle")):
        at = lone(t, letter)
        if at and len(at) == len(lone(english, letter)):
            for i in reversed(at):
                t = t[:i] + new + t[i + 1:]
    return t


def pack(folder):
    t = {}
    name = ""
    for line in open(folder + "/game.txt", encoding="utf-8").read().splitlines():
        m = re.match(r"G([0-9A-F]{8})\t(.*)$", line)
        if m:
            t[int(m[1], 16)] = m[2]
        elif line.startswith("# ") and not name:
            name = line[2:].split(", in the game's characters")[0]
    for line in open(folder + "/game.txt", encoding="utf-8").read().splitlines():
        m = re.match(r"P:([^\t]+)\t(.+)$", line)   # (the recompilation's own menu words, by their English: the port asks for some)
        if m:
            t.setdefault(key(m[1]), m[2])
    code = letter_codes(folder, t)
    return t, own_letters(code, name), code


def letter_codes(folder, t):
    """which code a letter has in the pack: seen where a text of text.txt (plain letters) and of game.txt are equally long"""
    code = {}
    for line in open(folder + "/text.txt", encoding="utf-8").read().splitlines():
        m = re.match(r"G([0-9A-F]{8})	(.*)$", line)
        g = t.get(int(m[1], 16)) if m else None
        if g and len(g) == len(m[2]):
            for a, b in zip(m[2], g):
                if ord(a) > 0xFF and 0xE000 <= ord(b) < 0xF900:
                    code.setdefault(a, b)
    return code


def own_letters(code, name):
    """the language's name in the game's codes, or "" when a letter of it is not known"""
    out = "".join(c if ord(c) <= 0xFF else code.get(c, "?") for c in name)
    joined = any(0x600 <= ord(c) < 0x700 or 0x900 <= ord(c) < 0x980 for c in name)   # (Arabic, Hindi: a letter's form depends on its neighbours)
    return "" if "?" in out or joined else out


# the game's four fonts by their line height: the baseline and the capitals' top, rows from the cell's top (as lang_names.py)
SIZES = {22: (17, 5), 26: (20, 6), 40: (31, 9), 30: (23, 7)}


def mended(b, code, font, log=None, name=""):
    """a pack's glyphs.bin (the format: src/platform/hud_gl.c) with the letters drawn that are only an empty box in it: the packs'
    letters outside the game's fonts are drawn with Lora, which has no Greek ones, so 56 of the Greek pack's 65 are the same box
    (2026-12). code: which code each letter has; font: a font file with the letters (EB Garamond). A pack without boxes is not
    changed. One with boxes that cannot be drawn (no Pillow, no font) is kept as it is, and log is told so (name: the language)"""
    letter = {ord(c): a for a, c in code.items()}
    try:                                                    # the pack's sizes and letters, and which are the box (no Pillow needed)
        sizes, at, table = struct.unpack_from("<I", b, 4)[0], 8, []
        for _ in range(sizes):
            lh, count = struct.unpack_from("<II", b, at)
            at += 8
            glyphs, seen = [], {}
            for _ in range(count):
                first = at
                c, kind = struct.unpack_from("<HB", b, at)
                at += 4
                if kind == 0:
                    at += 4 + struct.unpack_from("<H", b, at + 2)[0] * lh
                    if any(b[first + 8:at]):
                        seen.setdefault(b[first + 4:at], []).append(c)
                elif kind == 1:
                    marks = b[at + 2]
                    at += 3
                    for _ in range(marks):
                        at += 5 + b[at + 3] * b[at + 4]
                else:
                    at += 2
                glyphs.append((c, b[first:at]))
            box = next((set(cs) for cs in seen.values() if len(cs) >= 8), set())       # (other packs: 3 alike at the most)
            table.append((lh, count, glyphs, box))
    except (struct.error, IndexError):                      # (another format: as it is)
        return b
    boxed = [box & set(letter) for lh, _, _, box in table if lh in SIZES and box & set(letter)]
    if not boxed:
        return b

    def unmended(why):
        if log:
            log("warning: %s: %d letters stay empty boxes in the game (in %d of its fonts) - %s"
                % (name or "a language", len(set().union(*boxed)), len(boxed), why))
        return b
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return unmended("Pillow could not be loaded (python -I leaves out the packages installed for the user only: "
                        "pip install pillow for this Python, or run it without -I)")
    try:
        out, drawn = b[:8], 0
        for lh, count, glyphs, box in table:
            out += struct.pack("<II", lh, count)
            if box and lh in SIZES:
                base, top = SIZES[lh]
                f = None
                for size in range(8, 80):                   # the size whose capitals are as high as the game's
                    g = ImageFont.truetype(font, size)
                    g.set_variation_by_axes([800])
                    if -g.getbbox("H", anchor="ls")[1] > base - top + 1:
                        break
                    f = g
            for c, g in glyphs:
                if c in box and c in letter and lh in SIZES:
                    x0, _, x1, _ = f.getbbox(letter[c], anchor="ls")
                    x0, adv = int(min(x0, 0)), round(f.getlength(letter[c]))
                    w = int(max(adv, x1) - x0)
                    im = Image.new("L", (w, lh), 0)
                    ImageDraw.Draw(im).text((-x0, base + 1), letter[c], font=f, fill=255, anchor="ls")
                    g = struct.pack("<HBBHH", c, 0, 0, adv - x0, w) + im.tobytes()
                    drawn += 1
                out += g
        return out if drawn else b
    except OSError as e:
        return unmended("the font %s could not be read (%s)" % (font, e))
    except (NotImplementedError, AttributeError, ValueError) as e:
        return unmended("the font could not be drawn at its weight with this Pillow (%s)" % e)


def build(out, recomp, disc, names=None, log=print, font=None):
    """the language files into out; recomp: a folder holding twotowers/lang/ (and twotowers/tools/lang/languages.json);
    disc: a folder holding xbox/ and (optional) ps2/files/ - without the PS2 disc the button-name texts are left out;
    font: EBGaramond.ttf (mended)"""
    packs = recomp + "/twotowers/lang"
    xb = strings(disc + "/xbox/UI/startup.BFF")
    ps2 = disc + "/ps2/files/UI/STARTUP.BFF"
    ps = strings(ps2) if os.path.isfile(ps2) else {}
    os.makedirs(out, exist_ok=True)
    order = list(ORDER)
    try:
        order = [c for c in json.load(open(recomp + "/twotowers/tools/lang/languages.json", encoding="utf-8")) if c != "en"]
    except OSError:
        pass
    have = sorted(d for d in os.listdir(packs) if os.path.isfile("%s/%s/game.txt" % (packs, d)))
    codes = [c for c in order if c in have] + [c for c in have if c not in order]
    index = []
    for code in codes:
        t, name, letters = pack("%s/%s" % (packs, code))
        info = open("%s/%s/info.txt" % (packs, code), encoding="utf-8").read()
        for i, s in ps.items():
            x = xb.get(i)
            if key(s) in t or not x or key(x) not in t or "MEMORY CARD" in s or "Memory Card" in s:
                continue
            if i == 802:        # (the PS2 has its three sentences in two)
                parts = re.split(r"(?<=[.。]) *", t[key(x)], maxsplit=1)
                a, b = parts if len(parts) == 2 and parts[1] else (t[key(x)], "")
                t[key(s)], t[key(ps[803])] = buttons(a, code, x), buttons(b, code, x)
            elif i != 230:
                t[key(s)] = buttons(t[key(x)], code, x)
        # (the options' rows have less room for their names)
        for i, s in SHORT.get(code, {}).items():
            t[key(xb[i])] = s
        with open("%s/%s.txt" % (out, code), "w", encoding="utf-8", newline="\n") as f:
            for k in sorted(t):
                f.write("%08x\t%s\n" % (k, t[k]))
        glyphs = "%s/%s/glyphs.bin" % (packs, code)
        if os.path.isfile(glyphs):
            with open("%s/%s.glyphs" % (out, code), "wb") as f:
                f.write(mended(open(glyphs, "rb").read(), letters, font or ROOT + "/tools/installer/fonts/EBGaramond.ttf", log, code))
        index.append("%s\t%s\t%s\t%s\t%s" % (code, "rtl" if "rtl=1" in info else "-", VOICE.get(code, "-"),
                                             ENGLISH.get(code, code), name or ENGLISH.get(code, code)))
        log("%s %d texts" % (code, len(t)))
    names = names or ROOT + "/tools/lang/names.glyphs"      # (the names not in Latin letters as pictures: tools/lang_names.py)
    if os.path.isfile(names):
        shutil.copyfile(names, out + "/names.glyphs")
    with open(out + "/index.txt", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(index) + "\n")
    log("%d languages" % len(index))
    return len(index)


def main():
    build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ROOT + "/recomp", sys.argv[3] if len(sys.argv) > 3 else ROOT + "/disc")


if __name__ == "__main__":
    main()
