"""Split SUITE into a small core file and a rest file for the web.

The core holds Latin, punctuation, the Korean syllables that cover 99.9% of
the text across our projects (scripts/font-common.txt) and every character
this site's own text uses, so a first visit needs only that file. The rest
holds the other glyphs and loads only when a page shows one of them
(CSS unicode-range).

SUITE is licensed under the OFL with the Reserved Font Name "SUITE", so the
split files carry their own family name.

Run after adding text with new characters (needs fontTools and brotli):
  python3 scripts/split-font.py
"""
import glob
import os
import re
import sys
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# --- per-site settings -------------------------------------------------------
FAMILY = "Keyboard Sans"
SOURCE = "fonts-src/SUITE-Variable.woff2"
OUT = "public/fonts"
FILES = {"core": "KeyboardSans-Core.woff2", "rest": "KeyboardSans-Rest.woff2"}
TEXT_DIRS = ["src", "public"]
TEXT_FILES = ["index.html"]
CSS = ["src/App.css"]
WEIGHT = "100 900"
# -----------------------------------------------------------------------------
COMMON = "scripts/font-common.txt"
TEXT_EXT = (".js", ".jsx", ".mjs", ".ts", ".tsx", ".json", ".html", ".css", ".md")
BLOCK = re.compile(r"/\*\s*font:start\s*\*/.*?/\*\s*font:end\s*\*/", re.S)


def read(path):
    with open(path, encoding="utf-8", errors="ignore") as file:
        return file.read()


def used_characters():
    chars = {ord(c) for c in read(os.path.join(ROOT, COMMON))}
    paths = [p for pattern in TEXT_FILES for p in glob.glob(os.path.join(ROOT, pattern))]
    for folder in TEXT_DIRS:
        for base, _, names in os.walk(os.path.join(ROOT, folder)):
            paths += [os.path.join(base, n) for n in names if n.endswith(TEXT_EXT)]
    for path in paths:
        if os.path.isfile(path):
            chars |= {ord(c) for c in read(path)}
    return chars


def ranges(codes, avoid=frozenset()):
    """CSS unicode-range for codes. Neighbouring runs are joined across gaps
    that hold no character from avoid, which keeps the list short without
    claiming anything the page shows."""
    out, codes = [], sorted(codes)
    start = prev = codes[0]
    for code in codes[1:] + [None]:
        if code is not None and not any(c in avoid for c in range(prev + 1, code)):
            prev = code
            continue
        out.append("U+%X" % start if start == prev else "U+%X-%X" % (start, prev))
        if code is not None:
            start = prev = code
    return ",".join(out)


def write_font(codes, name):
    font = TTFont(os.path.join(ROOT, SOURCE))
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=codes)
    subsetter.subset(font)
    # Copyright (0) and license (13, 14) keep the original wording.
    for record in font["name"].names:
        text = record.toUnicode()
        if "SUITE" in text and record.nameID not in (0, 13, 14):
            plain = FAMILY.replace(" ", "") if record.nameID in (3, 6) else FAMILY
            record.string = text.replace("SUITE", plain)
    font.save(os.path.join(ROOT, OUT, name))


def main():
    cmap = set(TTFont(os.path.join(ROOT, SOURCE)).getBestCmap())
    used = used_characters()
    core = {c for c in cmap if c < 0x3000} | (used & cmap)
    rest = cmap - core
    write_font(core, FILES["core"])
    write_font(rest, FILES["rest"])
    face = (
        "@font-face{font-family:'%s';src:url('/fonts/%s') format('woff2');"
        "font-weight:" + WEIGHT + ";font-display:swap;unicode-range:%s}"
    )
    block = (
        "/*font:start*/"
        + face % (FAMILY, FILES["core"], ranges(core, cmap - core))
        + face % (FAMILY, FILES["rest"], ranges(rest, core | used))
        + "/*font:end*/"
    )
    for path in CSS:
        full = os.path.join(ROOT, path)
        css = read(full)
        if not BLOCK.search(css):
            sys.exit(path + " has no /*font:start*/ … /*font:end*/ block")
        with open(full, "w", encoding="utf-8") as file:
            file.write(BLOCK.sub(lambda _: block, css, count=1))
    print("core %d glyphs, rest %d glyphs" % (len(core), len(rest)))


if __name__ == "__main__":
    main()
