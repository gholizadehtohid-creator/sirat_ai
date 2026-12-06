"""The wordmark «فرابین» (the owner, 2026-12-06: the new name, in place of
SIRAT, "with a very beautiful design").

The word is the panel's own font, Vazirmatn (static/fonts), at weight 800,
turned into outlines so it can be drawn as a picture: the letters in one
colour, and each of the word's five dots -- one over ف, one under ب, two
under ی, one over ن -- redrawn as a small gold sun, the sun of the logo
rising over the horizon. "فرابین" is one who sees beyond; the logo is the
sun coming up over the line where sight ends.

Writes templates/_wordmark.html, a Jinja macro the pages call. The colours
are not in it: each page sets them in CSS (--wm-ink-a/b, --wm-sun-a/b,
--wm-halo), so one drawing serves the dark banner and the light header.

    python tools/brand_art.py

Shaping is done here, not by a shaping engine (none is installed): the six
letters take their joined forms from the font's own init/medi/fina tables,
and stand at the font's advances and kerning, right to left. The page's
own text in the same font is the check (see the test).
"""

import os

from fontTools.pens.areaPen import AreaPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen, RecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, "static", "fonts", "VazirmatnFD-wght.woff")
OUT = os.path.join(ROOT, "templates", "_wordmark.html")

WORD = "فرابین"
WEIGHT = 800
# How each letter joins: ف starts a run, ر ends it; ا stands alone (ر does
# not join to its left); ب starts the next run, ی is in its middle, ن ends it.
FORMS = ["init", "fina", None, "init", "medi", "fina"]
PAD = 60          # font units of air round the ink
SUN_GROW = 0.86   # a round sun of about the diamond dot's weight; two under ی must not touch


def _lookups(font, table, tag):
    t = font[table].table
    out = []
    for fr in t.FeatureList.FeatureRecord:
        if fr.FeatureTag == tag:
            out += [t.LookupList.Lookup[i] for i in fr.Feature.LookupListIndex]
    return out


def _subtables(lookup):
    for st in lookup.SubTable:
        yield st.ExtSubTable if lookup.LookupType in (7, 9) else st


def _form(font, glyph, tag):
    if tag is None:
        return glyph
    for lookup in _lookups(font, "GSUB", tag):
        for st in _subtables(lookup):
            mapping = getattr(st, "mapping", None)
            if mapping and glyph in mapping:
                return mapping[glyph]
    return glyph


def _kern(font, left, right):
    """The x-advance the font adds between two glyphs in logical order."""
    for lookup in _lookups(font, "GPOS", "kern"):
        for st in _subtables(lookup):
            if getattr(st, "Format", None) == 1 and hasattr(st, "PairSet"):
                cov = st.Coverage.glyphs
                if left in cov:
                    for rec in st.PairSet[cov.index(left)].PairValueRecord:
                        if rec.SecondGlyph == right and rec.Value1:
                            return getattr(rec.Value1, "XAdvance", 0) or 0
            elif getattr(st, "Format", None) == 2 and hasattr(st, "Class1Record"):
                if left not in st.Coverage.glyphs:
                    continue
                c1 = st.ClassDef1.classDefs.get(left, 0)
                c2 = st.ClassDef2.classDefs.get(right, 0)
                v = st.Class1Record[c1].Class2Record[c2].Value1
                if v is not None and getattr(v, "XAdvance", 0):
                    return v.XAdvance
    return 0


def _contours(glyphset, name):
    pen = DecomposingRecordingPen(glyphset)
    glyphset[name].draw(pen)
    cur, out = [], []
    for op, args in pen.value:
        cur.append((op, args))
        if op in ("closePath", "endPath"):
            out.append(cur)
            cur = []
    return out


def _measure(contour, glyphset):
    rec = RecordingPen()
    rec.value = contour
    area, box = AreaPen(), BoundsPen(glyphset)
    rec.replay(area)
    rec.replay(box)
    return area.value, box.bounds


def _is_dot(area, bounds):
    """A dot: a filled, nearly square piece some 300-400 units across. Not a
    counter (the hole in ف, wound the other way) and not the thin joining
    strokes (tall and narrow)."""
    x0, y0, x1, y1 = bounds
    w, h = x1 - x0, y1 - y0
    return area > 0 and 250 < w < 480 and 250 < h < 480 and abs(w - h) < 0.25 * max(w, h)


def drawing():
    """(size, body path, suns) of the word, in font units, y down."""
    font = instantiateVariableFont(TTFont(FONT), {"wght": WEIGHT})
    glyphset = font.getGlyphSet()
    cmap = font.getBestCmap()
    names = [_form(font, cmap[ord(ch)], tag) for ch, tag in zip(WORD, FORMS)]

    # Right to left: the first letter's right edge at x = 0.
    placed, x = [], 0
    for i, name in enumerate(names):
        x -= font["hmtx"][name][0]
        if i + 1 < len(names):
            x -= _kern(font, name, names[i + 1])
        placed.append((name, x))

    body, suns, boxes = [], [], []
    for name, gx in placed:
        for contour in _contours(glyphset, name):
            area, (x0, y0, x1, y1) = _measure(contour, glyphset)
            boxes.append((x0 + gx, y0, x1 + gx, y1))
            if _is_dot(area, (x0, y0, x1, y1)):
                r = max(x1 - x0, y1 - y0) / 2 * SUN_GROW
                suns.append(((x0 + x1) / 2 + gx, -(y0 + y1) / 2, r))
            else:
                body.append((contour, gx))

    left = min(b[0] for b in boxes) - PAD
    right = max(b[2] for b in boxes) + PAD
    top = -max(b[3] for b in boxes) - PAD
    bottom = -min(b[1] for b in boxes) + PAD
    # Keep every sun, and its halo's core, inside the box.
    for cx, cy, r in suns:
        left, right = min(left, cx - r - PAD), max(right, cx + r + PAD)
        top, bottom = min(top, cy - r - PAD), max(bottom, cy + r + PAD)

    svg = SVGPathPen(glyphset, ntos=lambda v: str(int(round(v))))
    for contour, gx in body:
        rec = RecordingPen()
        rec.value = contour
        rec.replay(TransformPen(svg, (1, 0, 0, -1, gx - left, -top)))
    suns = [(round(cx - left), round(cy - top), round(r)) for cx, cy, r in suns]
    return (round(right - left), round(bottom - top)), svg.getCommands(), suns


def macro():
    (w, h), path, suns = drawing()
    circles = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in suns)
    halos = "".join(f'<circle cx="{x}" cy="{y}" r="{round(r * 1.9)}"/>' for x, y, r in suns)
    return (
        "{#- Drawn by tools/brand_art.py: do not edit by hand. -#}\n"
        "{% macro wordmark(uid, cls=\"\") -%}\n"
        f'<svg class="wordmark {{{{ cls }}}}" viewBox="0 0 {w} {h}" '
        f'style="aspect-ratio: {w} / {h}" role="img" aria-label="فرابین" focusable="false">'
        "<defs>"
        '<linearGradient id="wm-ink-{{ uid }}" x1="0" y1="0" x2="0" y2="1">'
        '<stop class="wm-ink-a" offset="0.15"/><stop class="wm-ink-b" offset="1"/>'
        "</linearGradient>"
        '<radialGradient id="wm-sun-{{ uid }}" cx="0.4" cy="0.36" r="0.75">'
        '<stop class="wm-sun-a" offset="0"/><stop class="wm-sun-b" offset="1"/>'
        "</radialGradient>"
        '<filter id="wm-blur-{{ uid }}" x="-50%" y="-50%" width="200%" height="200%">'
        '<feGaussianBlur stdDeviation="70"/></filter>'
        "</defs>"
        f'<g class="wm-halo" filter="url(#wm-blur-{{{{ uid }}}})">{halos}</g>'
        f'<path class="wm-body" fill="url(#wm-ink-{{{{ uid }}}})" d="{path}"/>'
        f'<g class="wm-suns" fill="url(#wm-sun-{{{{ uid }}}})">{circles}</g>'
        "</svg>\n"
        "{%- endmacro %}\n"
    )


def main():
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(macro())
    (w, h), _, suns = drawing()
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {w}x{h} units, {len(suns)} suns")


if __name__ == "__main__":
    main()
