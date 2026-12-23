"""The Towers Rebuilt - installer: makes the folder for the Vita from the player's own disc images, nothing to build.

    towers_installer.exe                      a window: choose the images and a folder, press Install
    python tools/installer/towers_installer.py --xbox <image or folder> [--ps2 <image or folder>] --out <folder>
           [--no-films] [--no-languages] [--no-game] [--ffmpeg <ffmpeg.exe>] [--hd <GameCube HD pack folder>]
           [--no-pictures] [--vpk <a LOTR.vpk to use instead of downloading it>]
                                                                               (the same without a window)

What it makes, in <folder>:
    LOTR.vpk                   the game, the latest release from the project's GitHub (install it with VitaShell); with the game's
                                  pictures (the default) your own copy of it: the bubble, the LiveArea and the trophies' pictures
                                  from the Xbox disc's menus (tools/vita_livearea.py, tools/vita_trophies.py), sharper from the HD pack
    lotr\\                      -> ux0:data/lotr: the Xbox disc's levels, menus, sounds and tables; from the PS2 disc (optional)
                                  the button names and loading pictures of the DualShock; the films as MP4; the other languages
    READ ME - how to copy.txt

Steps: the disc images are read directly (Xbox XDVDFS / ISO 9660, tools/formats/xiso.py and iso9660.py) and their programs'
checksums compared with the retail ones the port knows (USA; Europe, whose levels are put together as
the USA disc's and whose WMA music is made Xbox ADPCM: xbox_adpcm.py, xadpcm.c;
the PS2 disc USA or European, SLES_512.52, its films in FMV/UK). The films are converted with FFmpeg (tools/formats/video.py),
downloaded from its official builds (github.com/BtbN/FFmpeg-Builds, GPL) only when films are wanted and none is given. The
languages are made from the translations in TooTawersRecomp (github.com/Gumpolas/TooTawersRecomp, MIT; tools/lang_files.py),
fetched file by file. Nothing from the discs leaves the PC; the folder holds the player's own game data: not to be shared.

Made into one program with PyInstaller (tools/installer/build_installer.ps1). Only Python's own library is used, with
xadpcm.dll (xadpcm.c) for speed and two open fonts (fonts/, SIL Open Font License).
"""
import hashlib
import json
import os
import shutil
import struct
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile

if getattr(sys, "frozen", False):                       # (inside the PyInstaller program: its files are unpacked here)
    BASE = sys._MEIPASS
    sys.path.insert(0, os.path.join(BASE, "formats"))
    sys.path.insert(0, BASE)
    NAMES_GLYPHS = os.path.join(BASE, "names.glyphs")
    FONTS = os.path.join(BASE, "fonts")
else:
    TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(TOOLS, "formats"))
    sys.path.insert(0, TOOLS)
    NAMES_GLYPHS = os.path.join(TOOLS, "lang", "names.glyphs")
    FONTS = os.path.join(TOOLS, "installer", "fonts")

import iso9660  # noqa: E402
import xbox_adpcm  # noqa: E402
import xiso  # noqa: E402

VERSION = "2.0"
XBE_SHA = "ae2d1b5304b3e9572339b693a6a45ad0869bdaeec89aae374b5c14feebbb8d30"     # Default.xbe, USA retail
XBE_EU_SHA = "6bcf4cd9f3fa8983b5beea426cd225e0c7e55df5d316ca0a071a3fae3a1003f4"  # Default.xbe, Europe (En, Fr, De, Es, It, Nl)
SLUS_SHA = "ab1577b4882e0dc11038a5aa6dd9757c8f7571acbd47305620967be217fb37af"    # SLUS_205.78, USA retail
SLES_SHA = "ff9bedd07fc667d36aba3411544b04eebfdeea297d66ecda300cc14612d57476"    # SLES_512.52, Europe (En, Nl, Sv)
RELEASES = "https://api.github.com/repos/maxxieheart/towers-rebuilt-vita/releases/latest"
FFMPEG_ZIP = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
RECOMP_RAW = "https://raw.githubusercontent.com/Gumpolas/TooTawersRecomp/main/twotowers/"
LANG_FILES = ("game.txt", "text.txt", "info.txt", "glyphs.bin")
PS2_ONLY_FILMS = ("NEWLINE", "SFSLOGO", "TITLECRD")
PS2_UI = ("STARTUP", "UPGRADEA", "LOADL2", "LOADL3", "LOADL4", "LOADL5", "LOADL6")
USER_AGENT = "TowersRebuiltInstaller/" + VERSION


class Stop(Exception):
    """a problem the player can fix: shown as it is, without a trace"""


# ---- the disc images: a list of (name, offset, length), read straight from the image or from a folder

class Disc:
    def __init__(self, path, kind):
        self.path, self.kind, self.files = path, kind, {}
        if os.path.isdir(path):
            for root, _, names in os.walk(path):
                for n in names:
                    full = os.path.join(root, n)
                    rel = os.path.relpath(full, path).replace("\\", "/")
                    self.files[rel.upper()] = (rel, None, os.path.getsize(full))
            return
        with open(path, "rb") as f:
            listed = []
            if kind == "xbox":
                try:
                    base = xiso.find_base(f)
                except ValueError:
                    raise Stop("%s is not an Xbox disc image." % os.path.basename(path))
                f.seek(base + 32 * xiso.SECTOR + 20)
                root_sector, root_size = struct.unpack("<II", f.read(8))
                xiso.walk(f, base, root_sector, root_size, "", listed)
                for name, pos, length in listed:
                    self.files[name.upper()] = (name, pos, length)
            else:
                f.seek(16 * iso9660.SECTOR)
                pvd = f.read(iso9660.SECTOR)
                if pvd[1:6] != b"CD001":
                    raise Stop("%s is not a PS2 disc image (ISO 9660)." % os.path.basename(path))
                root = pvd[156:156 + 34]
                iso9660.walk(f, struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0], "", listed)
                for name, lba, length in listed:
                    self.files[name.upper()] = (name, lba * iso9660.SECTOR, length)

    def has(self, name):
        return name.upper() in self.files

    def names(self, folder, ext=None):
        """the files directly in a folder (their names as on the disc)"""
        pre = folder.upper() + "/"
        out = []
        for key, (name, _, _) in self.files.items():
            if key.startswith(pre) and "/" not in key[len(pre):] and (not ext or key.endswith(ext.upper())):
                out.append(name)
        return sorted(out)

    def size(self, name):
        return self.files[name.upper()][2]

    def copy(self, name, dst, progress=None):
        rel, pos, length = self.files[name.upper()]
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if pos is None:                                   # (a folder: the file as it is)
            shutil.copyfile(os.path.join(self.path, rel), dst)
            if progress:
                progress(length)
            return
        with open(self.path, "rb") as f, open(dst + ".part", "wb") as o:
            f.seek(pos)
            left = length
            while left:
                chunk = f.read(min(left, 1 << 22))
                if not chunk:
                    raise Stop("The disc image ends early: %s is damaged or incomplete." % os.path.basename(self.path))
                o.write(chunk)
                left -= len(chunk)
                if progress:
                    progress(len(chunk))
        os.replace(dst + ".part", dst)

    def sha256(self, name):
        rel, pos, length = self.files[name.upper()]
        h = hashlib.sha256()
        if pos is None:
            with open(os.path.join(self.path, rel), "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        else:
            with open(self.path, "rb") as f:
                f.seek(pos)
                left = length
                while left:
                    chunk = f.read(min(left, 1 << 20))
                    if not chunk:                         # (it went round here for ever: "checking..." and no way out)
                        raise Stop("The disc image ends early: %s is damaged or incomplete." % os.path.basename(self.path))
                    h.update(chunk)
                    left -= len(chunk)
        return h.hexdigest()


# ---- downloads

def fetch_curl(url, dst, progress):
    """the same with Windows' own curl.exe: it fetches missing intermediate certificates, which Python's SSL does not (the
    release downloads' servers failed with "unable to get issuer certificate" on a PC where api.github.com worked)"""
    import subprocess
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if not curl:
        return False
    target = dst + ".part" if dst else None
    cmd = [curl, "-L", "-f", "-sS", "-A", USER_AGENT] + (["-o", target] if target else []) + [url]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if not target:                                        # (into memory: read as it comes, or a long answer fills the pipe)
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
        data, err = p.communicate()
    else:
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=flags)
        while p.poll() is None:
            time.sleep(0.5)
            if progress and os.path.isfile(target):
                progress(os.path.getsize(target), 0)
        data, err = None, p.stderr.read()
    if p.returncode == 22:                                # (HTTP error: 404 and the like)
        return None
    if p.returncode:
        raise Stop("Download failed: %s (%s)" % (url, err.decode(errors="replace").strip()[:200]))
    if not dst:
        return data
    os.replace(target, dst)
    return dst


def fetch(url, dst=None, progress=None):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            if dst is None:
                return r.read()
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            with open(dst + ".part", "wb") as o:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    o.write(chunk)
                    got += len(chunk)
                    if progress:
                        progress(got, total)
            if got < total:                               # (a connection that ends early is no error to urllib: half a LOTR.vpk)
                raise Stop("The download broke off after %.1f of %.1f MB: %s. Please try again." % (got / 1e6, total / 1e6, url.split("/")[-1]))
            os.replace(dst + ".part", dst)
            return dst
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Stop("Download failed (%s): %s" % (e.code, url))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if "CERTIFICATE" in str(getattr(e, "reason", e)).upper():
            got = fetch_curl(url, dst, progress)
            if got is not False:
                return got
        raise Stop("No connection to %s (%s). Check the internet connection, or untick that part." %
                   (url.split("/")[2], getattr(e, "reason", e)))


# ---- the European disc's levels

def unpack_sf(packed):
    """a European language file (.SF?): u32 1, the unpacked size, the packed size, then zlib"""
    import zlib
    one, size, csize = struct.unpack_from("<III", packed, 0)
    if one != 1 or csize + 12 > len(packed):
        raise Stop("A European level file is not as expected.")
    data = zlib.decompress(packed[12:12 + csize])
    if len(data) != size or struct.unpack_from("<I", data, 0)[0] != 9:
        raise Stop("A European level file did not unpack as expected.")
    return data


def merge_level(xbw, packed):
    """the bundle of the language file with the world (tag 0) put after the scripts (tag 400), each asset at the alignment it
    had (the largest power of two up to 4096 its place was a multiple of), the world at 4096 - the USA disc's layout"""
    if xbw[:4] != b"XBWB":
        raise Stop("A European world file is not as expected.")
    data = unpack_sf(packed)
    tab = struct.unpack_from("<I", data, 4)[0]
    n = struct.unpack_from("<I", data, tab)[0]
    ents = [struct.unpack_from("<III", data, tab + 4 + 12 * i) for i in range(n)]
    order = sorted(range(n), key=lambda i: ents[i][1])
    ends = {}
    for k, i in enumerate(order):
        ends[i] = ents[order[k + 1]][1] if k + 1 < len(order) else tab

    def align_of(off):
        a = 4096
        while a > 1 and off % a:
            a //= 2
        return a
    out = bytearray(8)
    table = []

    def put(tag, h, blob, a):
        while len(out) % a:
            out.append(0)
        table.append((tag, len(out), h))
        out.extend(blob)
    world_done = False
    for i in range(n):
        tag, off, h = ents[i]
        if not world_done and tag != 400:
            put(0, 0, xbw, 4096)
            world_done = True
        put(tag, h, data[off:ends[i]], align_of(off))
    if not world_done:
        put(0, 0, xbw, 4096)
    while len(out) % 16:
        out.append(0)
    struct.pack_into("<II", out, 0, 9, len(out))
    out.extend(struct.pack("<I", len(table)))
    for tag, off, h in table:
        out.extend(struct.pack("<III", tag, off, h))
    return bytes(out)


# ---- the installation

class Installer:
    def __init__(self, xbox, ps2, out, films=True, languages=True, game=True, ffmpeg=None, log=print, step=None, bar=None,
                 hd_pack=None, pictures=True, vpk=None):
        self.xbox_path, self.ps2_path, self.out = xbox, ps2, os.path.abspath(out)
        self.hd_pack = hd_pack
        self.pictures, self.vpk = pictures, vpk
        self.hd_P = None            # (the HD pack's index, once made: the pictures take the sharper ones from it)
        self.personal = False
        self.films, self.languages, self.game, self.ffmpeg = films, languages, game, ffmpeg
        self.log, self.step, self.bar = log, step or (lambda s: log("== " + s)), bar or (lambda f: None)
        self.cancelled = False
        self.problems = []
        self.europe = False

    def check_cancel(self):
        if self.cancelled:
            raise Stop("Stopped.")

    def run(self):
        t0 = time.time()
        lotr = os.path.join(self.out, "lotr")
        work = os.path.join(self.out, "_work")
        os.makedirs(lotr, exist_ok=True)
        os.makedirs(work, exist_ok=True)

        self.step("Reading the disc images")
        xb = Disc(self.xbox_path, "xbox")
        if not xb.has("Default.xbe"):
            raise Stop("No Default.xbe on the Xbox disc: is it the right image?")
        ps = Disc(self.ps2_path, "ps2") if self.ps2_path else None
        # (the PS2 disc: the USA one, SLUS_205.78, or the European one, SLES_512.52 - the same pictures and texts, its
        #  loading screens' heights 32 lower on the PAL picture, which the game takes off; its films in FMV/UK)
        ps_prog = None
        if ps:
            ps_prog = "SLUS_205.78" if ps.has("SLUS_205.78") else "SLES_512.52" if ps.has("SLES_512.52") else None
            if not ps_prog:
                raise Stop("No SLUS_205.78 or SLES_512.52 on the PS2 disc: is it The Two Towers for the PS2 (USA or Europe)?")

        self.step("Checking which versions the discs are")
        xsha = xb.sha256("Default.xbe")
        if xsha not in (XBE_SHA, XBE_EU_SHA):
            raise Stop("The Xbox disc is not a version the port knows (USA or Europe retail): Default.xbe differs.")
        self.europe = xsha == XBE_EU_SHA
        if ps and ps.sha256(ps_prog) != (SLUS_SHA if ps_prog == "SLUS_205.78" else SLES_SHA):
            raise Stop("The PS2 disc is not a version the port knows (USA or European retail): %s differs." % ps_prog)
        self.log("Xbox disc: %s." % ("Europe (En, Fr, De, Es, It, Nl): its levels are put together as the USA disc's"
                                     if self.europe else "USA") +
                 ("  PS2 disc: %s." % ("USA" if ps_prog == "SLUS_205.78" else "Europe (En, Nl, Sv)") if ps else "  No PS2 disc: the Xbox pad's buttons will show."))

        # what goes where: ("copy", disc, name on the disc, place in lotr\) or ("level", world, language file, place)
        plan = [("copy", xb, "Default.xbe", "xbox/default.xbe")]
        if not self.europe:
            for sub, ext in (("Worlds", None), ("UI", ".BFF"), ("SOUND", None)):
                for name in xb.names(sub, ext):
                    plan.append(("copy", xb, name, "xbox/%s/%s" % (sub, name.split("/")[-1])))
        else:   # (the European disc: a level's world in WORLDS/<level>.XBW, the rest per language and hero in <lang>/Worlds/
                #  <level>.SF<hero>, zlib-packed; the menus partly in UI/, partly in <lang>/UI/; English is "uk")
            for name in xb.names("WORLDS", ".XBW"):
                level = name.split("/")[-1][:-4]
                for hero in "AGIL":
                    sf = "UK/WORLDS/%s.SF%s" % (level, hero)
                    if xb.has(sf):
                        plan.append(("level", xb, (name, sf), "xbox/Worlds/%s.bf%s" % (level.lower(), hero.lower())))
            for sub in ("UI", "UK/UI"):
                for name in xb.names(sub, ".BFF"):
                    plan.append(("copy", xb, name, "xbox/UI/%s" % name.split("/")[-1]))
            for name in xb.names("SOUND"):
                short = name.split("/")[-1]       # (the music and ambience banks: their WMA tracks made Xbox ADPCM)
                plan.append(("bank" if short.upper().startswith("S_WB_") else "copy", xb, name, "xbox/SOUND/%s" % short))
        if ps:
            plan.append(("copy", ps, ps_prog, ps_prog))
            if ps.has("WORLDS/00ISUL1.BFA"):
                plan.append(("copy", ps, "WORLDS/00ISUL1.BFA", "WORLDS/00ISUL1.BFA"))
            for ui in PS2_UI:
                if ps.has("UI/%s.BFF" % ui):
                    plan.append(("copy", ps, "UI/%s.BFF" % ui, "UI/%s.BFF" % ui))
        films = []
        if self.films:
            for name in xb.names("FMV", ".bik"):
                base = name.split("/")[-1][:-4].upper()
                if self.europe and base[-3:] in ("_DE", "_ES", "_FR", "_IT"):
                    continue                               # (Europe: each language's own; the English one is "_UK")
                films.append((xb, name))
            if ps:
                for name in ps.names("FMV" if ps_prog == "SLUS_205.78" else "FMV/UK", ".FMV"):
                    if name.split("/")[-1][:-4].upper() in PS2_ONLY_FILMS:
                        films.append((ps, name))

        def size(item):
            kind, disc, name, _ = item
            return disc.size(name[0]) + disc.size(name[1]) * 3 if kind == "level" else disc.size(name)
        need = sum(size(i) for i in plan) + sum(d.size(n) for d, n in films) + (600 << 20 if films else 0) + (200 << 20)
        need += (1200 << 20) + (200 << 20) if self.europe else 0     # (the music made ADPCM, FFmpeg)
        free = shutil.disk_usage(self.out).free
        if free < need:
            raise Stop("Not enough free space in %s: %.1f GB needed, %.1f GB free." % (self.out, need / 1e9, free / 1e9))

        self.step("Copying the game's files from the discs")
        total = sum(size(i) for i in plan)
        done = [0]

        def moved(n):
            done[0] += n
            self.bar(done[0] / total if total else 1)
        for item in plan:
            self.check_cancel()
            kind, disc, name, place = item
            dst = os.path.join(lotr, *place.split("/"))
            if kind == "level":
                if not os.path.exists(dst):
                    self.build_level(disc, name[0], name[1], dst, work)
                moved(size(item))
                continue
            if kind == "bank":
                if not os.path.exists(dst) or xbox_adpcm.has_wma(dst):
                    self.build_bank(disc, name, dst, work)
                moved(disc.size(name))
                continue
            if os.path.exists(dst) and os.path.getsize(dst) == disc.size(name):
                moved(disc.size(name))
                continue
            disc.copy(name, dst, moved)
        self.log("%d files, %.1f GB." % (len(plan), total / 1e9))

        if films:
            self.make_films(films, work, os.path.join(lotr, "video"))
        if self.hd_pack:
            self.make_hd(lotr, work)
        if self.languages:
            self.make_languages(xb, ps, work, os.path.join(lotr, "lang"))
        if self.vpk:
            self.step("The game: the LOTR.vpk given")
            if os.path.abspath(self.vpk) != os.path.abspath(os.path.join(self.out, "LOTR.vpk")):
                shutil.copyfile(self.vpk, os.path.join(self.out, "LOTR.vpk"))
        elif self.game:
            self.get_game()
        if self.pictures:
            self.make_pictures(lotr, work)
        self.write_readme(ps is not None)
        shutil.rmtree(work, ignore_errors=True)
        self.bar(1)
        mins = (time.time() - t0) / 60
        self.step("Done in %.0f minutes" % max(mins, 1))
        if self.problems:
            self.log("Finished with these notes:")
            for p in self.problems:
                self.log("  - " + p)
        self.log("Your folder: %s\nOpen \"READ ME - how to copy.txt\" there for the next steps." % self.out)

    # -- the European disc's levels

    def build_level(self, disc, world, langfile, dst, work):
        """a USA disc's level file (.bf?) from the European disc's world (.XBW) and language file (.SF?): the language file
        unpacked is the same bundle without the world; the world goes after the scripts, as on the USA disc"""
        tmp = os.path.join(work, "level.tmp")
        disc.copy(world, tmp)
        with open(tmp, "rb") as f:
            xbw = f.read()
        disc.copy(langfile, tmp)
        with open(tmp, "rb") as f:
            packed = f.read()
        os.remove(tmp)
        data = merge_level(xbw, packed)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst + ".part", "wb") as f:
            f.write(data)
        os.replace(dst + ".part", dst)

    def build_bank(self, disc, name, dst, work):
        """a music / ambience bank: as on the disc, its WMA tracks (the European disc's) made Xbox ADPCM"""
        tmp = os.path.join(work, "bank.tmp")
        disc.copy(name, tmp)
        with open(tmp, "rb") as f:
            data = f.read()
        os.remove(tmp)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not xbox_adpcm.has_wma(data):
            with open(dst + ".part", "wb") as f:
                f.write(data)
        else:
            ffmpeg = self.find_ffmpeg(work)
            try:
                n = xbox_adpcm.convert_bank(data, dst + ".part", ffmpeg, work, cancel=lambda: self.cancelled)
            except InterruptedError:
                raise Stop("Stopped.")
            self.log("  %s: %d music tracks converted" % (name.split("/")[-1], n))
        os.replace(dst + ".part", dst)

    # -- films

    def find_ffmpeg(self, work):
        if self.ffmpeg and os.path.isfile(self.ffmpeg):
            return self.ffmpeg
        found = shutil.which("ffmpeg")
        if found:
            return found
        here = os.path.join(work, "ffmpeg.exe")
        if os.path.isfile(here):
            return here
        self.step("Downloading FFmpeg (to convert the films and the European music, about 200 MB)")
        zpath = os.path.join(work, "ffmpeg.zip")
        fetch(FFMPEG_ZIP, zpath, lambda got, tot: self.bar(got / tot if tot else 0))
        with zipfile.ZipFile(zpath) as z:
            member = next((m for m in z.namelist() if m.endswith("/bin/ffmpeg.exe")), None)
            if not member:
                raise Stop("The FFmpeg download holds no ffmpeg.exe.")
            with z.open(member) as src, open(here, "wb") as dst:
                shutil.copyfileobj(src, dst)
        os.remove(zpath)
        return here

    def make_films(self, films, work, out):
        import video                                       # (tools/formats/video.py)
        ff = self.find_ffmpeg(work)
        self.step("Converting the films (this takes a while)")
        for i, (disc, name) in enumerate(films):
            self.check_cancel()
            base = name.split("/")[-1]
            stem = base[:-4]
            if stem.upper().endswith("_UK"):                 # (Europe: the English one under the USA disc's name)
                stem = stem[:-3]
            dst = os.path.join(out, stem.lower() + ".mp4")
            self.bar(i / len(films))
            if os.path.isfile(dst) and os.path.getsize(dst) > 0:
                continue
            src = os.path.join(work, "fmv", base)
            disc.copy(name, src)
            part = dst[:-4] + ".part.mp4"                  # (its own name only when whole: half a film was taken for done the next time)
            try:
                video.convert(ff, src, part)
                os.replace(part, dst)
                self.log("%s (%.0f MB)" % (base[:-4].lower(), os.path.getsize(dst) / 1e6))
            except Exception as e:                         # (one film less is no reason to stop)
                self.problems.append("film %s could not be converted: %s" % (base, str(e).strip()[:200]))
                self.log("film %s: not converted" % base)
            finally:
                for left in (src, part):
                    if os.path.isfile(left):
                        os.remove(left)
        self.bar(1)

    # -- languages

    # -- sharper textures (the player's own copy of the GameCube HD pack)

    def find_pack(self):
        """the HD pack's picture folder (GLOS69: tex1_<w>x<h>_<hash>_<n>.dds / .png), the one given or one inside it"""
        import hd_pack
        best, most = None, 0
        for root, _, names in os.walk(self.hd_pack):
            n = sum(1 for x in names if hd_pack.NAME.match(x))
            if n > most:
                best, most = root, n
        if most < 100:
            raise Stop("No GameCube HD pack pictures (tex1_....dds) found in %s." % self.hd_pack)
        return best, most

    def make_hd(self, lotr, work):
        """hd/<level>.htp (Textures: 4x) and hd/2x/<level>.htp (2x), as tools/hd_pack.py and tools/hd_textures.py make them,
        from the pack's pictures only: a texture the pack has no picture for keeps the disc's own"""
        import hd_pack
        import hd_textures
        pack, n = self.find_pack()
        self.step("Sharper textures: reading the HD pack (%d pictures)" % n)
        texts = {}
        for name in ("pairs.txt", "recipe.txt"):       # (the pairs checked by eye, TooTawersRecomp's, MIT)
            texts[name] = fetch(RECOMP_RAW + "tools/ultra_textures/" + name).decode("utf-8")
        hd = os.path.join(work, "hd")
        os.makedirs(hd, exist_ok=True)
        idx = os.path.join(hd, "index.npz")
        hd_pack.index(pack, idx)
        self.check_cancel()
        hd_textures.WORLDS = os.path.join(lotr, "xbox", "Worlds")
        levels = hd_textures.levels(["all"])
        P = hd_pack.Pack(pack, idx, texts)
        self.hd_P = P
        self.step("Sharper textures: matching the pack's pictures to the game's textures")
        for i, lv in enumerate(levels):
            try:
                hd_pack.x4(pack, None, hd, [lv], P, log=lambda s: self.log("  " + s), cancel=lambda: self.cancelled)
            except InterruptedError:
                raise Stop("Stopped.")
            self.bar((i + 1) / len(levels) * 0.5)
        self.step("Sharper textures: packing them for the Vita")
        for k, (big, sub) in enumerate(((True, "hd"), (False, os.path.join("hd", "2x")))):
            hd_textures.BIG = big                         # (4x: the levels' 128-wide ones four times too; 2x: twice)
            for i, lv in enumerate(levels):
                self.check_cancel()
                hd_textures.pack(hd, [lv], os.path.join(lotr, sub), log=lambda s: None)
                self.bar(0.5 + (k * len(levels) + i + 1) / (2 * len(levels)) * 0.5)
        size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(os.path.join(lotr, "hd")) for f in fs)
        self.log("Sharper textures: %d levels, %.0f MB (hd and hd/2x)." % (len(levels), size / 1e6))

    def make_languages(self, xb, ps, work, out):
        import lang_files                                  # (tools/lang_files.py)
        self.step("Downloading the translations (TooTawersRecomp)")
        recomp = os.path.join(work, "recomp")
        packs = os.path.join(recomp, "twotowers", "lang")
        conf = os.path.join(recomp, "twotowers", "tools", "lang")
        os.makedirs(conf, exist_ok=True)
        if not fetch(RECOMP_RAW + "tools/lang/languages.json", os.path.join(conf, "languages.json")):
            raise Stop("The list of languages was not found on TooTawersRecomp's GitHub.")
        codes = [c for c in json.load(open(os.path.join(conf, "languages.json"), encoding="utf-8")) if c != "en"]
        for i, code in enumerate(codes):
            self.check_cancel()
            self.bar(i / len(codes))
            folder = os.path.join(packs, code)
            os.makedirs(folder, exist_ok=True)
            for f in LANG_FILES:
                fetch(RECOMP_RAW + "lang/%s/%s" % (code, f), os.path.join(folder, f))
            if not os.path.isfile(os.path.join(folder, "game.txt")):
                shutil.rmtree(folder, ignore_errors=True)
        # the strings of both discs' start-up bundles (the PS2's: the Vita's buttons in the texts)
        disc = os.path.join(work, "disc")
        xb.copy("UK/UI/startup.BFF" if self.europe else "UI/startup.BFF", os.path.join(disc, "xbox", "UI", "startup.BFF"))
        if ps and ps.has("UI/STARTUP.BFF"):
            ps.copy("UI/STARTUP.BFF", os.path.join(disc, "ps2", "files", "UI", "STARTUP.BFF"))
        self.step("Making the language files")
        os.makedirs(out, exist_ok=True)
        def warned(s):                                     # (its warnings go into the notes at the end; the rest is quiet)
            if s.startswith("warning: "):
                self.problems.append(s[9:])
        n = lang_files.build(out, recomp, disc, NAMES_GLYPHS, log=warned, font=os.path.join(FONTS, "EBGaramond.ttf"))
        self.log("%d languages beside English." % n)
        self.bar(1)

    # -- the game

    def get_game(self):
        self.step("Downloading the game (LOTR.vpk, the latest release)")
        info = fetch(RELEASES)
        if not info:
            raise Stop("No release found on the project's GitHub.")
        rel = json.loads(info)
        asset = next((a for a in rel.get("assets", []) if a.get("name", "").lower() == "lotr.vpk"), None)
        if not asset:
            raise Stop("The latest release has no LOTR.vpk.")
        fetch(asset["browser_download_url"], os.path.join(self.out, "LOTR.vpk"),
              lambda got, tot: self.bar(got / tot if tot else 0))
        self.log("LOTR.vpk, version %s." % rel.get("tag_name", "?"))

    # -- your own LOTR.vpk: the game's pictures

    def make_pictures(self, lotr, work):
        """LOTR.vpk (a zip) with four entries rewritten from the Xbox disc's menus, as the port's private build has them:
        the bubble (the One Ring), the LiveArea's background (Legolas, Aragorn and Gimli), its start button (the start
        screen with its title; without the Fellowship's figures, which need the port's character viewer) and the trophy
        pack (the galleries' film stills and the shop's portraits). Every other entry is copied as it is."""
        vpk = os.path.join(self.out, "LOTR.vpk")
        if not os.path.isfile(vpk):
            self.problems.append("No LOTR.vpk in the folder, so no copy with the game's pictures was made.")
            return
        self.step("Your own LOTR.vpk: the game's pictures on the bubble, the LiveArea and the trophies")
        import io
        import vita_livearea
        import vita_trophies
        ui = os.path.join(lotr, "xbox", "UI")
        vita_livearea.UI = vita_trophies.UI = ui
        vita_livearea.pack = self.hd_P
        vita_livearea.PACK = os.path.join(work, "no-pack", "GLOS69")      # (without the pack: the disc's own pictures)
        trp = "sce_sys/trophy/%s_00/TROPHY.TRP" % vita_trophies.COMM_ID
        try:
            zin = zipfile.ZipFile(vpk)
        except (zipfile.BadZipFile, OSError):
            raise Stop("LOTR.vpk is not a .vpk (a zip): download it again.")
        with zin:
            names = zin.namelist()
            if "eboot.bin" not in names or b"LOTR00002" not in zin.read("sce_sys/param.sfo") or trp not in names:
                raise Stop("LOTR.vpk is not The Towers Rebuilt's (no LOTR00002 game with its trophy pack).")
            try:
                new = vita_livearea.personal()
                self.bar(0.4)
                new[trp] = vita_trophies.personal()
            except SystemExit as e:                     # (a picture the menus did not have)
                raise Stop("The game's pictures could not be made: %s." % e)
            self.bar(0.8)
            with zipfile.ZipFile(vpk + ".part", "w") as zout:
                for info in zin.infolist():
                    data = new.get(info.filename)
                    zout.writestr(info, data if data is not None else zin.read(info.filename),
                                  compress_type=info.compress_type)
        os.replace(vpk + ".part", vpk)
        self.personal = True
        self.bar(1)
        self.log("LOTR.vpk: your own copy, with the game's pictures%s." % (" (sharper, from the HD pack)" if self.hd_P else ""))

    def write_readme(self, have_ps2):
        text = """THE TOWERS REBUILT - for your PS Vita
=====================================

This folder holds your own game files: keep it to yourself, don't share it.

WHAT YOU NEED ON THE VITA (once)
- A Vita (or PS TV) that runs homebrew (HENkaku / Enso), with VitaShell.
- The shader compiler ur0:data/libshacccg.suprx (make it from your own Vita with ShaRKF00D).
- About 4 GB free on the memory card.
- Recommended: the CapUnlocker plugin (the fourth CPU core). Optional: NoTrpDrm (trophies).

COPYING
1. On the Vita start VitaShell and press SELECT to connect it to the PC (USB cable, or FTP over Wi-Fi).
2. Copy the file  LOTR.vpk  to  ux0:   (the top of the memory card).
3. Copy the folder  lotr  into  ux0:data   so that you get  ux0:data/lotr/xbox/Worlds/01weat1.bfa  and so on.
   If ux0:data/lotr is already there (an older version), let it be merged / overwritten: your saves are elsewhere.
4. Disconnect. In VitaShell highlight ux0:LOTR.vpk, press CROSS and choose Install.
5. Start the bubble "The Towers Rebuilt".

Saved games go to ux0:data/LOTR00002. How to play: the project's docs/how-to-play.md and its wiki.
"""
        if self.personal:
            text += """
YOUR OWN LOTR.vpk
The LOTR.vpk in this folder is your own copy of the game: the bubble, the screen after tapping it (the LiveArea) and the
trophies show pictures from your Xbox disc. It holds your game's pictures: keep it to yourself, like the folder.
- The trophies: install it BEFORE you start the game for the first time. The first start sets up the trophy list on the
  Vita with the pictures of the VPK installed then, and they cannot be changed afterwards (installing another VPK later
  does not change them; never delete the trophy folders in ur0:user/00/trophy to try - the Vita then refuses the
  trophies for good). If you already played with the download, install this one only for the bubble and the LiveArea.
- The LiveArea: if the bubble was first installed without one, delete the bubble (your saves stay) and install fresh.
"""
        if not have_ps2:
            text += "\n(Made without the PS2 disc: the game shows the Xbox controller's buttons in its texts and pictures.)\n"
        if not os.path.isfile(os.path.join(self.out, "LOTR.vpk")):
            text += "\n(LOTR.vpk was not downloaded: get it from the project's Releases page on GitHub.)\n"
        with open(os.path.join(self.out, "READ ME - how to copy.txt"), "w", encoding="utf-8") as f:
            f.write(text)


# ---- the window
# Dusk over the mountains: a deep blue sky with stars, snow-capped peaks, silver lines and pale gold. Uncial Antiqua for
# the headings (like the game's own menu lettering) and EB Garamond for the rest, both SIL Open Font License
# (tools/installer/fonts). All drawn on one canvas with Python's own Tk: no pictures, nothing from the game.

TEXT, DIM, GOLD, GOLD_H, SILVER = "#e4e8ef", "#97a3b6", "#c9b77a", "#ece0ae", "#aab8cc"
GOOD, BAD = "#8fc7a0", "#e07a6a"
PANEL, PANEL_LINE, FIELD, FIELD_LINE = "#0d1320", "#4b5d7a", "#161f30", "#33425d"


def _mix(a, b, t):
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _peaks(width, seed, step):
    """a jagged mountain line: heights 0..1 every step pixels"""
    import math
    out = []
    for i in range(int(width / step) + 2):
        x = i * step
        r = abs(math.sin(i * 12.9898 + seed * 78.233)) % 1.0
        base = 0.5 + 0.35 * math.sin(x * 0.006 + seed) + 0.15 * math.sin(x * 0.017 + seed * 2.1)
        out.append(max(0.0, min(1.0, base * (0.55 + 0.45 * r))))
    return out


def _load_fonts():
    """Uncial Antiqua and EB Garamond for this program only (Windows: private to the process)."""
    try:
        import ctypes
        for f in ("UncialAntiqua.ttf", "EBGaramond.ttf"):
            p = os.path.join(FONTS, f)
            if os.path.isfile(p):
                ctypes.windll.gdi32.AddFontResourceExW(p, 0x10, 0)      # FR_PRIVATE
    except Exception:
        pass


def window():
    import tkinter as tk
    from tkinter import filedialog, messagebox
    import tkinter.font as tkfont
    import math

    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)    # (sharp on high-DPI screens; everything is scaled by k)
    except Exception:
        pass
    _load_fonts()
    root = tk.Tk()
    root.title("The Towers Rebuilt - installer " + VERSION)
    k = root.winfo_fpixels("1i") / 96.0

    def S(v):
        return int(round(v * k))
    W, H = 880, 730
    root.geometry("%dx%d" % (S(W), S(H)))
    root.resizable(False, False)
    root.configure(bg="#05070e")
    fams = set(tkfont.families(root))
    serif = "EB Garamond" if "EB Garamond" in fams else "Georgia"
    caps = "Uncial Antiqua" if "Uncial Antiqua" in fams else serif     # (like the game's own menu lettering)
    F_TITLE = (caps, 28)
    F_HEAD = (caps, 13)
    F_BTN = (caps, 12)
    F_BIG = (caps, 15)
    F_BODY = (serif, 12)
    F_SMALL = (serif, 11)
    F_ITAL = (serif, 12, "italic")
    F_LOG = (serif, 10)

    cv = tk.Canvas(root, width=S(W), height=S(H), highlightthickness=0, bd=0, bg="#05070e")
    cv.pack()

    def rect(x0, y0, x1, y1, **kw):
        return cv.create_rectangle(S(x0), S(y0), S(x1), S(y1), **kw)

    def text(x, y, s, **kw):
        return cv.create_text(S(x), S(y), text=s, **kw)

    def rounded(x0, y0, x1, y1, r, **kw):
        x0, y0, x1, y1, r = S(x0), S(y0), S(x1), S(y1), S(r)
        pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1, x0, y1,
               x0, y1 - r, x0, y0 + r, x0, y0]
        return cv.create_polygon(pts, smooth=True, **kw)

    # -- the backdrop: a dusk sky with stars, three ranges of mountains, the far one snow-capped
    sky_top, sky_mid, sky_low = (5, 8, 17), (20, 28, 50), (52, 50, 72)
    for y in range(0, H, 2):
        t = y / H
        c = _mix(sky_top, sky_mid, t / 0.45) if t < 0.45 else _mix(sky_mid, sky_low, min(1.0, (t - 0.45) / 0.2))
        rect(0, y, W, y + 2, fill=c, width=0)
    for i in range(140):
        x = (math.sin(i * 91.7) * 0.5 + 0.5) * W
        y = (math.sin(i * 37.3 + 1.1) * 0.5 + 0.5) * H * 0.5
        r = 0.6 + 0.9 * (math.sin(i * 7.7) * 0.5 + 0.5)
        c = _mix((70, 82, 110), (220, 228, 240), math.sin(i * 3.3) * 0.5 + 0.5)
        cv.create_oval(S(x - r), S(y - r), S(x + r), S(y + r), fill=c, width=0)
    ranges = ((0.30, 0.22, 2.0, 22, (44, 54, 80), True), (0.44, 0.16, 5.3, 16, (25, 32, 52), False),
              (0.60, 0.12, 8.1, 12, (12, 17, 30), False), (0.76, 0.08, 3.6, 9, (6, 9, 18), False))
    for top, amp, seed, step, col, snow in ranges:
        hs = _peaks(W, seed, step)
        pts = [S(0), S(H)]
        for i, h in enumerate(hs):
            pts += [S(i * step), S(H * (top + amp * (1 - h)))]
        pts += [S(W + step), S(H)]
        cv.create_polygon(pts, fill=_mix(col, col, 0), width=0)
        if snow:            # (white on the peaks above the snow line)
            line = H * (top + amp * 0.35)
            for i in range(1, len(hs) - 1):
                y = H * (top + amp * (1 - hs[i]))
                if y < line and hs[i] >= hs[i - 1] and hs[i] >= hs[i + 1]:
                    d = line - y
                    cv.create_polygon(S(i * step), S(y), S(i * step + d * 0.55), S(y + d * 0.6),
                                      S(i * step + d * 0.2), S(y + d * 0.45), S(i * step - d * 0.15), S(y + d * 0.62),
                                      S(i * step - d * 0.55), S(y + d * 0.6), fill="#9aa8c0", width=0)

    # -- the frame: two silver lines, four-pointed stars at the corners
    rect(0, 0, W, 6, fill="#05070e", width=0)
    rect(0, H - 6, W, H, fill="#05070e", width=0)
    rect(0, 0, 6, H, fill="#05070e", width=0)
    rect(W - 6, 0, W, H, fill="#05070e", width=0)
    rect(6, 6, W - 6, H - 6, outline=SILVER, width=max(1, S(1)))
    rect(10, 10, W - 10, H - 10, outline="#3b4863", width=max(1, S(1)))

    def star(cx, cy, R, fill):
        r = R * 0.28
        cv.create_polygon(S(cx), S(cy - R), S(cx + r), S(cy - r), S(cx + R), S(cy), S(cx + r), S(cy + r),
                          S(cx), S(cy + R), S(cx - r), S(cy + r), S(cx - R), S(cy), S(cx - r), S(cy - r),
                          fill=fill, width=0)
    for cx, cy in ((10, 10), (W - 10, 10), (10, H - 10), (W - 10, H - 10)):
        star(cx, cy, 9, GOLD_H)

    # -- the banner
    text(W / 2 + 2, 52 + 2, "The Towers Rebuilt", font=F_TITLE, fill="#000000")
    text(W / 2, 52, "The Towers Rebuilt", font=F_TITLE, fill=GOLD_H)
    text(W / 2, 88, "Makes the files for your PS Vita from your own copies of the game", font=F_ITAL, fill=TEXT)

    def divider(y, half):
        cx = W / 2
        cv.create_line(S(cx - half), S(y), S(cx - 10), S(y), fill=GOLD, width=max(1, S(1)))
        cv.create_line(S(cx + 10), S(y), S(cx + half), S(y), fill=GOLD, width=max(1, S(1)))
        cv.create_polygon(S(cx), S(y - 5), S(cx + 6), S(y), S(cx), S(y + 5), S(cx - 6), S(y), fill=GOLD_H, width=0)
        for sx in (-1, 1):
            x = cx + sx * half
            cv.create_polygon(S(x), S(y - 3), S(x + 3), S(y), S(x), S(y + 3), S(x - 3), S(y), fill=GOLD, width=0)
    divider(110, 220)

    def panel(x0, y0, x1, y1, title):
        rect(x0 + 3, y0 + 3, x1 + 3, y1 + 3, fill="#03050b", width=0)
        rect(x0, y0, x1, y1, fill=PANEL, outline=PANEL_LINE, width=max(1, S(1)))
        for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            cv.create_polygon(S(cx), S(cy - 4), S(cx + 4), S(cy), S(cx), S(cy + 4), S(cx - 4), S(cy), fill=SILVER, width=0)
        if title:
            t = text(x0 + 20, y0 + 16, title, font=F_HEAD, fill=GOLD, anchor="w")
            bx = cv.bbox(t)
            cv.create_line(bx[2] + S(10), S(y0 + 16), S(x1 - 20), S(y0 + 16), fill="#283450", width=max(1, S(1)))

    # -- buttons drawn on the canvas
    class Button:
        def __init__(self, x0, y0, x1, y1, label, command, primary=False, font=None):
            self.command, self.enabled, self.primary, self.hover = command, True, primary, False
            self.shape = rounded(x0, y0, x1, y1, 4, width=max(1, S(1)))
            self.label = text((x0 + x1) / 2, (y0 + y1) / 2, label, font=font or F_BTN)
            for item in (self.shape, self.label):
                cv.tag_bind(item, "<Enter>", lambda e: self.set_hover(True))
                cv.tag_bind(item, "<Leave>", lambda e: self.set_hover(False))
                cv.tag_bind(item, "<Button-1>", lambda e: self.enabled and self.command())
            self.paint()

        def set_hover(self, h):
            self.hover = h
            cv.configure(cursor="hand2" if h and self.enabled else "")
            self.paint()

        def set_enabled(self, on):
            self.enabled = on
            self.paint()

        def paint(self):
            if self.primary:
                fill = ("#d6c486" if self.hover else "#bba86a") if self.enabled else "#2a2f3c"
                line, fg = (GOLD_H if self.enabled else "#444c5e"), ("#0b1120" if self.enabled else "#6c7486")
            else:
                fill = ("#2c3a5c" if self.hover else "#1b2640") if self.enabled else "#121826"
                line, fg = (SILVER if self.enabled else "#36425a"), (TEXT if self.enabled else "#5c667a")
            cv.itemconfigure(self.shape, fill=fill, outline=line)
            cv.itemconfigure(self.label, fill=fg)

    # -- the discs and the folder
    xbox, ps2 = tk.StringVar(), tk.StringVar()
    out = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Desktop", "TowersRebuilt for Vita"))
    films, langs, game = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.BooleanVar(value=True)
    pics = tk.BooleanVar(value=True)
    hd, hd_on = tk.StringVar(), tk.BooleanVar(value=False)
    panel(40, 126, 840, 344, "Your game")
    field_font = tkfont.Font(root, font=F_SMALL)
    fields = {}

    def field_row(y, label, hint, var, choose):
        text(60, y, label, font=F_BODY, fill=TEXT, anchor="w")
        box = rect(250, y - 15, 700, y + 15, fill=FIELD, outline=FIELD_LINE, width=max(1, S(1)))
        shown = text(262, y, "", font=F_SMALL, anchor="w")
        dot = cv.create_oval(0, 0, 0, 0, width=0, state="hidden")
        badge = text(688, y, "", font=F_SMALL, anchor="e")
        fields[str(var)] = (shown, hint, dot, badge, y)
        for item in (box, shown):
            cv.tag_bind(item, "<Button-1>", lambda e: choose())
            cv.tag_bind(item, "<Enter>", lambda e: cv.configure(cursor="hand2"))
            cv.tag_bind(item, "<Leave>", lambda e: cv.configure(cursor=""))
        Button(712, y - 15, 820, y + 15, "Browse", choose, font=(caps, 10))
        var.trace_add("write", lambda *a: show_field(var))
        show_field(var)

    def show_field(var):
        shown, hint, dot, badge, y = fields[str(var)]
        room = S(700 - 262 - 14) - (cv.bbox(badge)[2] - cv.bbox(badge)[0] + S(20) if cv.itemcget(badge, "text") else 0)
        s = var.get()
        if not s:
            cv.itemconfigure(shown, text=hint, fill="#66728a", font=(serif, 11, "italic"))
            return
        s = os.path.normpath(s)
        while field_font.measure(s) > room and len(s) > 8:
            s = "…" + s[2:]
        cv.itemconfigure(shown, text=s, fill=TEXT, font=F_SMALL)

    def set_badge(var, ok, msg):
        shown, hint, dot, badge, y = fields[str(var)]
        if ok is None:
            cv.itemconfigure(badge, text="")
            cv.itemconfigure(dot, state="hidden")
        else:
            col = {True: GOOD, False: BAD, "wait": DIM}[ok]
            cv.itemconfigure(badge, text=msg, fill=col)
            bx = cv.bbox(badge)
            cv.coords(dot, bx[0] - S(12), S(y - 4), bx[0] - S(4), S(y + 4))
            cv.itemconfigure(dot, fill=col, state="normal")
        show_field(var)

    def check_disc(var, kind):
        path = var.get()
        if not path:
            set_badge(var, None, "")
            return
        set_badge(var, "wait", "checking…")

        def work():
            try:
                d = Disc(path, kind)
                if kind == "xbox":
                    sha = d.sha256("Default.xbe") if d.has("Default.xbe") else ""
                    res = (True, "USA disc") if sha == XBE_SHA else (True, "European disc") if sha == XBE_EU_SHA \
                        else (False, "not a known version")
                else:
                    sha = d.sha256("SLUS_205.78") if d.has("SLUS_205.78") else \
                        d.sha256("SLES_512.52") if d.has("SLES_512.52") else ""
                    res = (True, "USA disc") if sha == SLUS_SHA else (True, "European disc") if sha == SLES_SHA \
                        else (False, "not a known version")
            except Exception:
                res = (False, "cannot be read")
            if var.get() == path:
                root.after(0, lambda: set_badge(var, *res))
        threading.Thread(target=work, daemon=True).start()

    def pick_file(var, title, kind):
        p = filedialog.askopenfilename(title=title, filetypes=[("Disc images", "*.iso *.xiso *.img *.bin"), ("All files", "*.*")])
        if p:
            var.set(p)
            check_disc(var, kind)

    def pick_dir(var, title):
        p = filedialog.askdirectory(title=title)
        if p:
            var.set(p)

    def pick_pack():
        p = filedialog.askdirectory(title="Your GameCube HD pack (its folder, e.g. GLOS69)")
        if not p:
            return
        hd.set(p)
        set_badge(hd, "wait", "checking…")

        def work():
            import hd_pack
            n = 0
            for _, _, names in os.walk(p):
                n += sum(1 for x in names if hd_pack.NAME.match(x))
            res = (True, "%d pictures" % n) if n >= 100 else (False, "no pack pictures")
            if hd.get() == p:
                root.after(0, lambda: (set_badge(hd, *res), hd_on.set(res[0])))
        threading.Thread(target=work, daemon=True).start()

    field_row(170, "Xbox disc image", "USA or European disc - needed", xbox,
              lambda: pick_file(xbox, "Your Xbox disc image (USA or Europe)", "xbox"))
    field_row(214, "PS2 disc image", "USA or European disc - optional: the PlayStation's buttons", ps2,
              lambda: pick_file(ps2, "Your PS2 disc image (USA or Europe)", "ps2"))
    field_row(258, "Folder to make", "", out, lambda: pick_dir(out, "Where to make the folder for the Vita"))
    field_row(302, "GameCube HD pack", "your own copy - optional: sharper textures", hd, pick_pack)

    # -- what to make
    panel(40, 358, 840, 493, "What to make")

    def check_row(y, var, label, note):
        box = rect(62, y - 8, 78, y + 8, fill=FIELD, outline=SILVER, width=max(1, S(1)))
        mark = cv.create_line(S(65), S(y), S(69), S(y + 4), S(76), S(y - 5), fill=GOLD_H, width=S(2.2),
                              capstyle="round", joinstyle="round")
        t1 = text(90, y, label, font=F_BODY, fill=TEXT, anchor="w")
        t2 = text(cv.bbox(t1)[2] / k + 10, y + 1, note, font=(serif, 11, "italic"), fill=DIM, anchor="w")

        def paint(*a):
            cv.itemconfigure(mark, state="normal" if var.get() else "hidden")
            cv.itemconfigure(t1, fill=TEXT if var.get() else DIM)
        for item in (box, mark, t1, t2):
            cv.tag_bind(item, "<Button-1>", lambda e: running.get("inst") is None and var.set(not var.get()))
            cv.tag_bind(item, "<Enter>", lambda e: cv.configure(cursor="hand2"))
            cv.tag_bind(item, "<Leave>", lambda e: cv.configure(cursor=""))
        var.trace_add("write", paint)
        paint()

    check_row(395, films, "The films", "made into MP4 with FFmpeg (downloaded if needed) - about 20 minutes")
    check_row(414, langs, "38 more languages", "the community's translations, downloaded")
    check_row(433, game, "The game itself", "LOTR.vpk, the latest release, downloaded")
    check_row(452, hd_on, "Sharper textures", "from your GameCube HD pack (chosen above)")
    check_row(471, pics, "The game's pictures", "on the bubble, the LiveArea and the trophies: your own LOTR.vpk")

    # -- progress and the log
    status = text(42, 513, "Choose your disc images and a folder, then press Install.", font=F_BODY, fill=TEXT, anchor="w")
    percent = text(838, 513, "", font=(caps, 10), fill=GOLD, anchor="e")
    rect(40, 527, 840, 537, fill=FIELD, outline=FIELD_LINE, width=max(1, S(1)))
    fill_bar = rect(41, 528, 41, 536, fill=GOLD, width=0)
    shine = rect(41, 528, 41, 531, fill=GOLD_H, width=0)
    panel(40, 551, 840, 655, None)
    logbox = tk.Text(root, wrap="word", state="disabled", bg=PANEL, fg=DIM, font=F_LOG, relief="flat", bd=0,
                     highlightthickness=0, insertbackground=TEXT, selectbackground="#4b5d7a", padx=S(4), pady=S(2))
    cv.create_window(S(52), S(559), anchor="nw", window=logbox, width=S(776), height=S(88))
    logbox.tag_configure("step", foreground=GOLD, font=(caps, 10))
    logbox.tag_configure("bad", foreground=BAD)

    text(42, 689, "Your game files stay on this PC: the folder is yours, not to be shared.", font=(serif, 10, "italic"),
         fill="#7d889c", anchor="w")
    running = {"inst": None}

    def ui(fn):
        root.after(0, fn)

    def log(s, tag=None):
        def add():
            logbox.configure(state="normal")
            logbox.insert("end", s + "\n", tag or ())
            logbox.see("end")
            logbox.configure(state="disabled")
        ui(add)

    def step(s):
        log(s, "step")
        ui(lambda: cv.itemconfigure(status, text=s + "…", fill=TEXT))

    def setbar(f):
        f = max(0.0, min(1.0, f))

        def paint():
            x1 = S(41 + 798 * f)
            cv.coords(fill_bar, S(41), S(528), x1, S(536))
            cv.coords(shine, S(41), S(528), x1, S(531))
            cv.itemconfigure(percent, text="%d%%" % round(f * 100) if f > 0 else "")
        ui(paint)

    def finish(ok, msg):
        running["inst"] = None
        go.set_enabled(True)
        stop.set_enabled(False)
        cv.itemconfigure(status, text=msg, fill=GOOD if ok else BAD)
        (messagebox.showinfo if ok else messagebox.showerror)("The Towers Rebuilt", msg)

    def start():
        if not xbox.get() or not os.path.exists(xbox.get()):
            messagebox.showerror("The Towers Rebuilt", "Choose your Xbox disc image first.")
            return
        if ps2.get() and not os.path.exists(ps2.get()):
            messagebox.showerror("The Towers Rebuilt", "The PS2 disc image was not found.")
            return
        if hd_on.get() and (not hd.get() or not os.path.isdir(hd.get())):
            messagebox.showerror("The Towers Rebuilt", "For sharper textures, choose the folder of your GameCube HD pack first.")
            return
        os.makedirs(out.get(), exist_ok=True)
        inst = Installer(xbox.get(), ps2.get() or None, out.get(), films.get(), langs.get(), game.get(),
                         log=log, step=step, bar=setbar, hd_pack=hd.get() if hd_on.get() else None, pictures=pics.get())
        running["inst"] = inst
        go.set_enabled(False)
        stop.set_enabled(True)
        setbar(0)

        def work():
            try:
                inst.run()
                ui(lambda: finish(True, "Done. Your folder is ready: " + inst.out))
            except Stop as e:
                msg = str(e)
                ui(lambda: finish(False, msg))
            except Exception:
                log(traceback.format_exc(), "bad")
                ui(lambda: finish(False, "Something went wrong; the details are in the box above."))
        threading.Thread(target=work, daemon=True).start()

    def cancel():
        if running.get("inst"):
            running["inst"].cancelled = True
            cv.itemconfigure(status, text="Stopping after this step…", fill=DIM)

    stop = Button(592, 671, 700, 707, "Stop", cancel)
    go = Button(712, 669, 840, 709, "Install", start, primary=True, font=F_BIG)
    stop.set_enabled(False)
    if os.environ.get("TOWERS_INSTALLER_SHOT"):     # (a picture of the window for checking its look, then close)
        def shot():
            try:
                from PIL import ImageGrab
                root.update()
                x, y = cv.winfo_rootx(), cv.winfo_rooty()
                ImageGrab.grab((x, y, x + cv.winfo_width(), y + cv.winfo_height())).save(os.environ["TOWERS_INSTALLER_SHOT"])
            finally:
                root.destroy()
        root.after(1500, shot)
    root.mainloop()


def main():
    args = sys.argv[1:]
    if not args:
        window()
        return

    def val(flag):
        return args[args.index(flag) + 1] if flag in args else None
    if not val("--xbox") or not val("--out"):
        print(__doc__)
        sys.exit(2)
    inst = Installer(val("--xbox"), val("--ps2"), val("--out"), "--no-films" not in args, "--no-languages" not in args,
                     "--no-game" not in args, val("--ffmpeg"), hd_pack=val("--hd"), pictures="--no-pictures" not in args,
                     vpk=val("--vpk"))
    try:
        inst.run()
    except Stop as e:
        print("STOPPED: %s" % e)
        sys.exit(1)


if __name__ == "__main__":
    main()
