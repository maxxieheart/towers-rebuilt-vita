"""The function index: every function in src/ with its file, whether other files can call it, the original's function it
replaces (Xbox address, its name where the comments give one) and a line on what it does - for docs/wiki/09-function-index.md.

    python tools/function_index.py [out.md]        (default: docs/wiki/09-function-index.md)
    python tools/function_index.py --count         only the numbers

Read from the code itself: a definition starts at the line's start (a return type, the name, its parameters, then "{"
on that line or the next). The original's address is the first 0x... (4 - 6 hex digits) in the comment on the
definition's line, else in the comment just above it; an "Xbox 0x..." wins over a "PS2 0x...". The original's name is a
Class::method in that comment (or a word of the form fooBar right before the address). The description is the first
sentence of the comment above. Nothing is guessed beyond the comments: no address in them, none in the list.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEF = re.compile(r"^(?!(?:if|for|while|switch|return|else|do|case|typedef|struct|enum|union|extern)\b)"
                 r"([A-Za-z_][\w \*]*?[\s\*])([A-Za-z_]\w*)\s*\(")
ADDR = re.compile(r"\b0x([0-9a-fA-F]{4,6})\b")
QUAL = re.compile(r"\b([A-Z][A-Za-z0-9_]*::~?[A-Za-z_][A-Za-z0-9_]*)")
CAMEL = re.compile(r"\b([a-z]+[A-Z][A-Za-z0-9]*)\s*\(?\s*(?:\(?Xbox\s*)?0x[0-9a-fA-F]{4,6}")


def comments_above(lines, i):
    """the comment block that ends right above line i (blank lines end it)"""
    j, block = i - 1, []
    while j >= 0 and lines[j].strip() == "":
        return ""
    if j >= 0 and lines[j].rstrip().endswith("*/"):
        k = j
        while k >= 0 and "/*" not in lines[k]:
            k -= 1
        if k < 0 or not lines[k].lstrip().startswith("/*"):
            return ""                   # (a comment at the end of a line of code: about that line)
        block = lines[k:j + 1]
        j = k
    while j - 1 >= 0 and lines[j - 1].lstrip().startswith("//"):
        j -= 1
        block.insert(0, lines[j])
    return "\n".join(block)


def clean(c):
    c = re.sub(r"/\*+|\*+/|^\s*\*\s?|^\s*//\s?", " ", c, flags=re.M)
    c = re.sub(r"-{3,}", " ", c)
    return re.sub(r"\s+", " ", c).strip()


def first_sentence(c, limit=150):
    c = clean(c)
    m = re.search(r"(.+?[a-z0-9\)])[.:;](\s|$)", c)
    s = m.group(1) if m else c
    s = s.replace("|", "/")
    return s if len(s) <= limit else s[:limit - 1].rsplit(" ", 1)[0] + " ..."


def what(above, own):
    """the first sentence, unless it is only the address (or nothing but a name and an address)"""
    t = first_sentence(above) if above else first_sentence(own) if own else ""
    bare = re.sub(r"\(?(Xbox|PS2)?\s*0x[0-9a-fA-F]+\)?|[A-Za-z_:~]+::[A-Za-z_~]+|[,;/()]|Xbox|PS2", "", t).strip()
    return t if len(bare) > 3 else ""


def address(c):
    if "->" in c:           # ("0x67d60 -> ClPlayer::cameraHasCut 0x97e10": the call's target is what it stands for)
        after = address(c.split("->")[-1].split(")")[0])
        if after:
            return after
    m = re.search(r"Xbox\s*\)?\s*(?:[A-Za-z_:~]+\s*)?0x([0-9a-fA-F]{4,6})", c)
    if m:
        return m.group(1)
    for m in ADDR.finditer(c):
        before = c[max(0, m.start() - 6):m.start()]
        if "PS2" in before:
            continue
        return m.group(1)
    return None


def original_name(c, addr):
    if "->" in c:
        m = QUAL.search(c.split("->")[-1])
        if m:
            return m.group(1)
    m = QUAL.search(c)
    if m:
        return m.group(1)
    m = CAMEL.search(c)
    return m.group(1) if m else ""


def functions():
    out = []
    for path in sorted(glob.glob(ROOT + "/src/**/*.c", recursive=True)):
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
        depth = 0
        for i, line in enumerate(lines):
            if depth == 0 and line and not line[0].isspace() and not line.startswith(("#", "/", "}", "{")):
                m = DEF.match(line)
                if m and "=" not in line[:m.end()]:
                    name = m.group(2)
                    nc = lambda t: re.sub(r"/\*.*?(\*/|$)|//.*$", "", t)      # (a comment's ';' is no declaration's end)
                    head, k = nc(line), i
                    while "{" not in head and ";" not in head and k < len(lines) - 1 and k - i < 8:
                        k += 1
                        head += " " + nc(lines[k]).strip()
                    if "{" in head and ";" not in head.split("{")[0]:
                        tail = re.search(r"/\*(.*?)(\*/|$)", line[line.find(")"):] if ")" in line else "")
                        own = tail.group(1) if tail else ""
                        above = comments_above(lines, i)
                        # (from the comment above only when its first sentence holds the address: a comment that names other
                        #  functions further on is not about this one's original)
                        lead = first_sentence(above, 10000) if above else ""
                        addr = address(own) or address(lead)
                        out.append({
                            "name": name, "file": rel, "line": i + 1, "static": line.startswith("static"),
                            "addr": addr, "orig": original_name(own + " " + lead, addr) if addr else "",
                            "what": what(above, own),
                        })
            depth += line.count("{") - line.count("}")
            if depth < 0:
                depth = 0
    return out


def ps2_names():
    """Xbox address -> the PS2 disc's symbol for it (demangled), from tools/ghidra's maps, only the firm matches: by a
    string, a vtable slot, an oracle test, or two votes and more of the call graph (one vote is too often wrong)"""
    import csv
    sys.path.insert(0, ROOT + "/tools/formats")
    try:
        import demangle
    except ImportError:
        return {}
    out = {}
    for name in ("ps2_xbox_map.csv", "verified_pairs.csv"):
        path = ROOT + "/tools/ghidra/" + name
        if not os.path.exists(path):
            continue
        for row in csv.DictReader(open(path, encoding="utf-8")):
            ev = row.get("evidence", "")
            m = re.match(r"calls \((\d+) vote", ev)
            if m and int(m.group(1)) < 2:
                continue
            try:
                nm = demangle.pretty(row["ps2_name"])
            except Exception:
                nm = row["ps2_name"]
            nm = re.sub(r"\(.*", "", nm or "")
            if nm:
                out["%x" % int(row["xbox_va"], 16)] = nm
    return out


def write(fs, out):
    syms = ps2_names()
    for f in fs:
        if f["addr"] and not f["orig"]:
            n = syms.get(f["addr"].lower().lstrip("0") or "0")
            if n:
                f["orig"] = n + " *(PS2 symbol)*"
    by_dir = {}
    for f in fs:
        by_dir.setdefault(os.path.dirname(f["file"]), {}).setdefault(os.path.basename(f["file"]), []).append(f)
    n_addr = sum(1 for f in fs if f["addr"])
    lines = [
        "# 9. Function index",
        "",
        "[Home](README.md) · previous: [Tips and tricks](08-tips-for-future-sessions.md) · next: [Hidden content](10-hidden-content.md)",
        "",
        "Every function in the port's C code (`src/`), folder by folder and file by file, with the original's function it",
        "replaces where the code's comments name it. Made by `python tools/function_index.py` from the code itself: run it",
        "again after changes (it rewrites this page). **%d functions** in %d files, **%d** with the original Xbox function's"
        % (len(fs), sum(len(v) for v in by_dir.values()), n_addr),
        "address (the rest are the port's own: drawing, the Vita, the menus' extras, tests' helpers, or small helpers of a",
        "ported function).",
        "",
        "How to read it:",
        "",
        "- **Function**: its C name; *(file)* means only that file can call it (`static`).",
        "- **Original**: the Xbox program's address of the function it replaces (`sub_XXXXXXXX` in the recompiled original,",
        "  `recomp/twotowers/src/recomp/gen/`), and the original's own name where the comments give it.",
        "- **What it does**: the first sentence of its comment, as written in the code (cut short when long).",
        "",
        "## Folders",
        "",
    ]
    for d in sorted(by_dir):
        n = sum(len(v) for v in by_dir[d].values())
        anchor = re.sub(r"[^a-z0-9 -]", "", d.lower()).replace(" ", "-")
        lines.append("- [`%s`](#%s) - %d functions" % (d, anchor, n))
    for d in sorted(by_dir):
        lines += ["", "## %s" % d]
        for fn in sorted(by_dir[d]):
            lines += ["", "### %s" % fn, "", "| Function | Original | What it does |", "|---|---|---|"]
            for f in by_dir[d][fn]:
                name = "`%s`%s" % (f["name"], " *(file)*" if f["static"] else "")
                orig = ("`0x%s`" % f["addr"].lower()) if f["addr"] else ""
                if f["orig"]:
                    orig += (" " if orig else "") + f["orig"]
                lines.append("| %s | %s | %s |" % (name, orig, f["what"]))
    lines += ["", "[Home](README.md) · previous: [Tips and tricks](08-tips-for-future-sessions.md) · next: [Hidden content](10-hidden-content.md)", ""]
    with open(out, "w", encoding="utf-8", newline="\n") as fo:
        fo.write("\n".join(lines))


if __name__ == "__main__":
    fs = functions()
    if "--count" in sys.argv:
        print(len(fs), "functions,", sum(1 for f in fs if f["addr"]), "with an Xbox address,",
              sum(1 for f in fs if not f["static"]), "callable from other files")
        sys.exit()
    write(fs, sys.argv[1] if len(sys.argv) > 1 else ROOT + "/docs/wiki/09-function-index.md")
