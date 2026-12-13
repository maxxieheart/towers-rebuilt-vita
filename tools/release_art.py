"""Pictures of the port's own for the public download: the bubble, the LiveArea and the trophies' icons.

    python tools/release_art.py <out folder>
        <out>/sce_sys/icon0.png, livearea/contents/bg.png, startup.png, template.xml   (the bubble and LiveArea)
        <out>/trophy/ICON0.PNG, TROP000.PNG ...                                         (for tools/vita_trophies.py --plain)

Nothing here comes from the game: everything is drawn (two towers at dusk; a medallion per trophy in its grade's colour,
with the group's sign: towers for the levels, sword and arrow for the heroes, chevrons for the hero levels, a peak
for Impossible, a ring of stars for the extra heroes, two shields for co-op, crossed swords for Versus, a club for
Troll Battle, a banner for Free-for-all and Team Deathmatch, a star for the platinum) and the
words are written with a Windows serif font (Palatino Linotype, else Georgia). They can be published with the code.
tools/vita_livearea.py and tools/vita_trophies.py make the game's own pictures from the player's discs instead.
"""
import io
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/tools")

GOLD = (222, 178, 92)
GOLD_DARK = (150, 106, 40)
TITLE = "The Towers Rebuilt"


def font(size, bold=True):
    names = ["palab.ttf", "georgiab.ttf"] if bold else ["pala.ttf", "georgia.ttf"]
    for n in names:
        for d in (os.environ.get("WINDIR", "C:/Windows") + "/Fonts", "/usr/share/fonts/truetype/dejavu"):
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def sky(w, h):
    """dusk: deep blue at the top, a red-orange glow at the horizon (2/3 down)"""
    im = Image.new("RGB", (w, h))
    px = im.load()
    hz = h * 0.68
    for y in range(h):
        t = y / hz if y < hz else 1.0
        top, low = (14, 18, 38), (168, 72, 34)
        k = t ** 2.2
        c = tuple(round(top[i] + (low[i] - top[i]) * k) for i in range(3))
        for x in range(w):
            px[x, y] = c
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse((w * 0.2, hz - h * 0.25, w * 0.8, hz + h * 0.25), fill=110)
    glow = glow.filter(ImageFilter.GaussianBlur(h / 8))
    im = Image.composite(Image.new("RGB", (w, h), (240, 150, 70)), im, glow)
    return im


def hills(d, w, h, base, colour, seed):
    pts = [(0, h)]
    for i in range(0, 41):
        x = w * i / 40
        y = base - h * (0.05 * math.sin(i * 0.7 + seed) + 0.03 * math.sin(i * 1.9 + seed * 2) + 0.02)
        pts.append((x, y))
    pts.append((w, h))
    d.polygon(pts, fill=colour)


def tower(d, cx, ground, height, width, colour, outline=None, horns=False, windows=None):
    """a slender stone tower: a tapering body, a band near the top, a pointed or horned crown"""
    top = ground - height
    bw, tw = width, width * 0.62
    body = [(cx - bw / 2, ground), (cx - tw / 2, top + height * 0.16), (cx + tw / 2, top + height * 0.16), (cx + bw / 2, ground)]
    d.polygon(body, fill=colour, outline=outline)
    band = height * 0.05
    d.rectangle((cx - tw * 0.62, top + height * 0.12, cx + tw * 0.62, top + height * 0.12 + band), fill=colour, outline=outline)
    if horns:
        for s in (-1, 1):
            d.polygon([(cx + s * tw * 0.6, top + height * 0.13), (cx + s * tw * 0.15, top + height * 0.13),
                       (cx + s * tw * 0.42, top - height * 0.02)], fill=colour, outline=outline)
    else:
        d.polygon([(cx - tw * 0.55, top + height * 0.12), (cx + tw * 0.55, top + height * 0.12), (cx, top - height * 0.06)],
                  fill=colour, outline=outline)
    if windows:
        for f in (0.32, 0.5, 0.68):
            y = top + height * f
            d.rectangle((cx - width * 0.06, y, cx + width * 0.06, y + height * 0.035), fill=windows)


def two_towers(d, w, h, ground, scale, colour, outline=None, windows=None):
    tower(d, w * 0.36, ground, h * 0.62 * scale, w * 0.07 * scale, colour, outline, horns=False, windows=windows)
    tower(d, w * 0.64, ground, h * 0.74 * scale, w * 0.08 * scale, colour, outline, horns=True, windows=windows)


def text_centred(d, w, y, s, f, fill, shadow=(0, 0, 0)):
    tw = d.textlength(s, font=f)
    x = (w - tw) / 2
    d.text((x + 2, y + 2), s, font=f, fill=shadow)
    d.text((x, y), s, font=f, fill=fill)


def png8(im, path):
    """the Vita's bubble and LiveArea want 8-bit (256-colour) PNGs"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.convert("RGB").quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).save(path, "PNG", optimize=True)
    print(path, im.size, os.path.getsize(path) // 1024, "KB")


def scene(w, h, title_size=None, sub=None):
    im = sky(w, h)
    d = ImageDraw.Draw(im)
    hills(d, w, h, h * 0.80, (40, 22, 26), 1.0)
    two_towers(d, w, h, h * 0.80, 0.78 if title_size else 1.0, (18, 14, 20), windows=(250, 190, 90))
    hills(d, w, h, h * 0.90, (22, 14, 18), 2.5)
    if title_size:
        f = font(title_size)
        text_centred(d, w, h * 0.06, TITLE, f, GOLD)
        if sub:
            text_centred(d, w, h * 0.06 + title_size * 1.25, sub, font(max(10, title_size // 3), False), (235, 215, 180))
    return im


def icon():
    w = h = 512
    im = sky(w, h)
    d = ImageDraw.Draw(im)
    hills(d, w, h, h * 0.86, (40, 22, 26), 1.0)
    two_towers(d, w, h, h * 0.86, 1.18, GOLD, outline=GOLD_DARK)
    hills(d, w, h, h * 0.94, (22, 14, 18), 2.5)
    return im.resize((128, 128), Image.LANCZOS)


def sword(kd, c, w):
    """an upright sword, point up, centred on c across a w x w square"""
    bw = w * 0.05
    kd.polygon([(c - bw, w * 0.70), (c - bw, w * 0.16), (c, w * 0.08), (c + bw, w * 0.16), (c + bw, w * 0.70)], fill=255)
    kd.rectangle((c - w * 0.15, w * 0.68, c + w * 0.15, w * 0.72), fill=255)                  # the guard
    kd.rectangle((c - bw * 0.8, w * 0.72, c + bw * 0.8, w * 0.86), fill=255)                  # the grip
    kd.ellipse((c - bw * 1.5, w * 0.85, c + bw * 1.5, w * 0.91), fill=255)                    # the pommel


def emblem(group, w):
    """the white shape of a trophy group on a w x w square (L mode, 255 = the shape)"""
    m = Image.new("L", (w, w), 0)
    d = ImageDraw.Draw(m)
    c = w / 2
    if group == "levels":                       # the two towers
        two_towers(d, w, w, w * 0.84, 1.0, 255)
    elif group == "heroes":                     # a sword crossed with an arrow
        k = Image.new("L", (w, w), 0)
        sword(ImageDraw.Draw(k), c, w)
        m.paste(255, (0, 0), k.rotate(40, resample=Image.BICUBIC, center=(c, c)))
        k = Image.new("L", (w, w), 0)
        kd = ImageDraw.Draw(k)
        sw = w * 0.018
        kd.rectangle((c - sw, w * 0.16, c + sw, w * 0.88), fill=255)                              # the shaft
        kd.polygon([(c, w * 0.06), (c - w * 0.07, w * 0.20), (c + w * 0.07, w * 0.20)], fill=255)  # the head
        for s in (-1, 1):                                                                         # the feathers
            kd.polygon([(c, w * 0.74), (c + s * w * 0.07, w * 0.80), (c + s * w * 0.07, w * 0.92), (c, w * 0.86)], fill=255)
        m.paste(255, (0, 0), k.rotate(-40, resample=Image.BICUBIC, center=(c, c)))
    elif group == "growth":                     # three rising chevrons
        for i in range(3):
            y = w * (0.62 - 0.17 * i)
            t = w * 0.07
            d.polygon([(c - w * 0.26, y + w * 0.12), (c, y - w * 0.06), (c + w * 0.26, y + w * 0.12),
                       (c + w * 0.26, y + w * 0.12 + t), (c, y - w * 0.06 + t), (c - w * 0.26, y + w * 0.12 + t)], fill=255)
    elif group == "impossible":                 # a mountain's peak, its snow line drawn across
        d.polygon([(w * 0.12, w * 0.80), (w * 0.42, w * 0.22), (w * 0.56, w * 0.46), (w * 0.66, w * 0.34),
                   (w * 0.90, w * 0.80)], fill=255)
        t = max(1, int(w * 0.025))
        d.line([(w * 0.31, w * 0.44), (w * 0.37, w * 0.39), (w * 0.42, w * 0.45), (w * 0.47, w * 0.38),
                (w * 0.53, w * 0.44)], fill=0, width=t, joint="curve")
    elif group == "company":                    # the extra heroes: nine stars in a ring
        for i in range(9):
            a = 2 * math.pi * i / 9 - math.pi / 2
            x, y, r = c + w * 0.27 * math.cos(a), c + w * 0.27 * math.sin(a), w * 0.06
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        d.ellipse((c - w * 0.09, c - w * 0.09, c + w * 0.09, c + w * 0.09), fill=255)
    elif group == "coop":                       # two shields side by side
        for s in (-1, 1):
            x = c + s * w * 0.15
            d.polygon([(x - w * 0.15, w * 0.24), (x + w * 0.15, w * 0.24), (x + w * 0.15, w * 0.50),
                       (x, w * 0.78), (x - w * 0.15, w * 0.50)], fill=255)
            d.line([(x, w * 0.30), (x, w * 0.66)], fill=0, width=max(1, int(w * 0.02)))
        d.line([(c, w * 0.22), (c, w * 0.80)], fill=0, width=max(1, int(w * 0.025)))
    elif group == "versus":                     # two swords crossed, points up
        for angle in (35, -35):
            k = Image.new("L", (w, w), 0)
            sword(ImageDraw.Draw(k), c, w)
            m.paste(255, (0, 0), k.rotate(angle, resample=Image.BICUBIC, center=(c, c)))
    elif group == "troll":                      # a troll's club: a thick knotted log, a few nails in its head
        k = Image.new("L", (w, w), 0)
        kd = ImageDraw.Draw(k)
        kd.polygon([(c - w * 0.05, w * 0.88), (c - w * 0.17, w * 0.30), (c + w * 0.17, w * 0.30),
                    (c + w * 0.05, w * 0.88)], fill=255)
        kd.ellipse((c - w * 0.19, w * 0.10, c + w * 0.19, w * 0.42), fill=255)
        kd.ellipse((c - w * 0.07, w * 0.85, c + w * 0.07, w * 0.92), fill=255)
        r = w * 0.025
        for x, y in ((-0.08, 0.20), (0.07, 0.17), (0.0, 0.29), (-0.09, 0.36), (0.09, 0.34)):
            kd.ellipse((c + w * x - r, w * y - r, c + w * x + r, w * y + r), fill=0)
        m.paste(255, (0, 0), k.rotate(-30, resample=Image.BICUBIC, center=(c, c)))
    elif group == "banner":                     # Free-for-all and Team Deathmatch: a banner on its pole
        d.rectangle((w * 0.30, w * 0.14, w * 0.34, w * 0.88), fill=255)
        d.ellipse((w * 0.285, w * 0.10, w * 0.355, w * 0.17), fill=255)
        d.polygon([(w * 0.34, w * 0.20), (w * 0.74, w * 0.20), (w * 0.74, w * 0.56), (w * 0.54, w * 0.46),
                   (w * 0.34, w * 0.56)], fill=255)
    else:                                       # platinum: an eight-pointed star
        pts = []
        for i in range(16):
            r = w * (0.36 if i % 2 == 0 else 0.15)
            a = math.pi * i / 8 - math.pi / 2
            pts.append((c + r * math.cos(a), c + r * math.sin(a)))
        d.polygon(pts, fill=255)
    return m


def group_of(i):
    """the trophy's group by its place in vita_trophies.TROPHIES (the order there is fixed)"""
    if i < 22:
        return "platinum" if i == 0 else "levels" if i <= 14 else "heroes" if i <= 19 else "growth"
    if i <= 24:
        return "impossible"
    if i <= 26:
        return "company"
    if i <= 28 or i >= 87:
        return "coop"
    if 48 <= i <= 55 or i == 86:
        return "troll"
    if 72 <= i <= 85:
        return "banner"
    return "versus"


def medallion(grade, group="levels"):
    colours = {"B": ((205, 127, 50), (120, 66, 22)), "S": ((214, 218, 226), (120, 126, 140)),
               "G": ((238, 196, 84), (150, 106, 26)), "P": ((200, 230, 245), (90, 140, 170))}
    face, edge = colours[grade]
    s = 960
    im = Image.new("RGB", (s, s), (12, 14, 24))
    d = ImageDraw.Draw(im)
    d.ellipse((60, 60, s - 60, s - 60), fill=edge)
    d.ellipse((100, 100, s - 100, s - 100), fill=face)
    d.ellipse((150, 150, s - 150, s - 150), fill=edge)
    inner = sky(s - 320, s - 320)
    mask = Image.new("L", inner.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, inner.width - 1, inner.height - 1), fill=255)
    im.paste(inner, (160, 160), mask)
    d = ImageDraw.Draw(im)
    w2 = inner.width
    shape = emblem(group, w2)
    shadow = shape.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(10)).point(lambda v: v * 0.75)
    im.paste(Image.new("RGB", (w2, w2), (10, 8, 14)), (160, 160), Image.composite(shadow, Image.new("L", (w2, w2), 0), mask))
    tw = Image.new("RGB", (w2, w2), face)
    im.paste(tw, (160, 160), Image.composite(shape, Image.new("L", (w2, w2), 0), mask))
    return im.resize((240, 240), Image.LANCZOS)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else ROOT + "/build/release_art"
    sce = out + "/sce_sys"
    png8(icon(), sce + "/icon0.png")
    png8(scene(840, 500, 64, "An unofficial PS Vita port"), sce + "/livearea/contents/bg.png")
    png8(scene(280, 158, 26), sce + "/livearea/contents/startup.png")
    with open(sce + "/livearea/contents/template.xml", "w", newline="\n") as f:   # as tools/vita_livearea.py writes it
        f.write('<?xml version="1.0" encoding="utf-8"?>\n'
                '<livearea style="a1" format-ver="01.00" content-rev="1">\n'
                '  <livearea-background>\n    <image>bg.png</image>\n  </livearea-background>\n'
                '  <gate>\n    <startup-image>startup.png</startup-image>\n  </gate>\n'
                '</livearea>\n')
    trophy = out + "/trophy"
    os.makedirs(trophy, exist_ok=True)
    scene(320, 176, 30).save(trophy + "/ICON0.PNG", optimize=True)
    import vita_trophies
    for i, t in enumerate(vita_trophies.TROPHIES):
        medallion(t[0], group_of(i)).save(trophy + "/TROP%03d.PNG" % i, optimize=True)
    print(trophy, len(vita_trophies.TROPHIES) + 1, "pictures")


if __name__ == "__main__":
    main()
