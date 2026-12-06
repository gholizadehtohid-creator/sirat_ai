"""Draw the illustrations of the fundamental section's entry page.

The owner (2026-12-06) chose design «الف» of reports/fundamental-hub-concepts.html:
pressing «بنیادی کدال» opens a page with a banner and four large cards, each
with a picture of what is behind it. The pictures are drawn here rather than
taken from stock photography: the panel works offline, and nothing here has
a licence to trace. They are plain SVG in the logo's colours (navy, azure,
gold), and the same on light and dark pages -- they are panels of their own.

    python tools/hub_art.py        # writes static/img/hub/*.svg

Deterministic: the candles come from a seeded walk, so a rebuild changes
nothing unless this file does. No figure in a picture is data: the banner
carries labels only (P/E, EPS, NAV), never values that could be read as the
market's.
"""

import math
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(os.path.dirname(HERE), "static", "img", "hub")

UP, DN = "#3ccb7f", "#f27a7a"
AZ, AZL, GOLD, GOLD2, NAVY = "#2f6fe0", "#7fb0f5", "#f7c948", "#c9922a", "#0e1f4a"
FONT = "Tahoma, 'Segoe UI', sans-serif"


def series(n, seed, bias=0.32, vol=1.0):
    """A seeded random walk as (open, high, low, close) bars."""
    rnd = random.Random(seed)
    price, out = 0.0, []
    for _ in range(n):
        o = price
        c = o + rnd.gauss(bias, vol)
        h = max(o, c) + abs(rnd.gauss(0, 0.55 * vol))
        lo = min(o, c) - abs(rnd.gauss(0, 0.55 * vol))
        out.append((o, h, lo, c))
        price = c
    return out


def candles(pts, x0, x1, ybot, ytop, up=UP, dn=DN, ratio=0.58, op_up=1, op_dn=1, wick=1.2):
    """SVG for the bars between x0..x1, and each close's point."""
    lo = min(p[2] for p in pts)
    hi = max(p[1] for p in pts)

    def y_of(v):
        return ybot - (v - lo) / (hi - lo) * (ybot - ytop)

    step = (x1 - x0) / len(pts)
    w = step * ratio
    svg, closes = [], []
    for i, (o, h, l, c) in enumerate(pts):
        x = x0 + step * i + step / 2
        col, op = (up, op_up) if c >= o else (dn, op_dn)
        # Solid strokes only: a gradient on a vertical line has no box to
        # span and is not drawn (the logo's trap, 2026-11-26).
        svg.append(f'<line x1="{x:.1f}" y1="{y_of(h):.1f}" x2="{x:.1f}" y2="{y_of(l):.1f}" '
                   f'stroke="{col}" stroke-opacity="{op}" stroke-width="{wick}"/>')
        top, bot = y_of(max(o, c)), y_of(min(o, c))
        svg.append(f'<rect x="{x - w / 2:.1f}" y="{top:.1f}" width="{w:.1f}" '
                   f'height="{max(bot - top, 1.4):.1f}" rx="{min(w / 4, 1.5):.1f}" '
                   f'fill="{col}" fill-opacity="{op}"/>')
        closes.append((x, y_of(c)))
    return "".join(svg), closes


def smooth(points, k=4):
    out = []
    for i in range(len(points)):
        a = points[max(0, i - k):i + 1]
        out.append((points[i][0], sum(p[1] for p in a) / len(a)))
    return out


def poly(points):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in points)


def doc(w, h, body, aspect="xMidYMid slice"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'preserveAspectRatio="{aspect}" font-family="{FONT}">{body}</svg>\n')


# ------------------------------------------------------------------ banner

def banner(tags_on=True):
    """The entry page's banner: a rising market under a gold sun. Dense on
    the left; the right is left dark for the title (the page is RTL)."""
    pts = series(64, 7, bias=0.30)
    body, closes = candles(pts, 30, 900, 205, 40, up=AZL, dn="#41598a",
                           op_up=.85, op_dn=.75, ratio=.55)
    ma = smooth(closes, 6)
    rnd = random.Random(3)
    step = 870 / 64
    vols = "".join(
        f'<rect x="{30 + step * i + step / 2 - step * .27:.1f}" y="{250 - hgt:.1f}" '
        f'width="{step * .54:.1f}" height="{hgt:.1f}" fill="{AZL}" fill-opacity=".14"/>'
        for i, hgt in ((i, 8 + rnd.random() * 26) for i in range(64)))
    grid = "".join(f'<line x1="0" y1="{y}" x2="1200" y2="{y}" stroke="{AZL}" stroke-opacity=".06"/>'
                   for y in range(30, 260, 36))
    grid += "".join(f'<line x1="{x}" y1="0" x2="{x}" y2="260" stroke="{AZL}" stroke-opacity=".045"/>'
                    for x in range(40, 1200, 72))
    area = poly(ma) + f" {ma[-1][0]:.1f},260 {ma[0][0]:.1f},260"
    glass = ""
    for name, x, y in ([("P/E", 140, 52), ("EPS", 380, 150), ("NAV", 640, 40)] if tags_on else []):
        glass += (f'<g transform="translate({x},{y})">'
                  f'<rect width="104" height="40" rx="10" fill="#ffffff" fill-opacity=".06" '
                  f'stroke="{AZL}" stroke-opacity=".28"/>'
                  f'<text x="80" y="25" text-anchor="middle" font-size="13" font-weight="700" '
                  f'fill="#cfe0fb" font-family="Segoe UI, sans-serif">{name}</text>'
                  f'<polyline points="10,29 19,25 28,27 37,18 46,20 55,11" fill="none" stroke="{GOLD}" '
                  f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></g>')
    end = ma[-1]
    return doc(1200, 260, f'''<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#081128"/><stop offset=".55" stop-color="{NAVY}"/><stop offset="1" stop-color="#14306a"/></linearGradient>
<radialGradient id="sun" cx="210" cy="40" r="260" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".30"/><stop offset=".45" stop-color="{GOLD2}" stop-opacity=".08"/><stop offset="1" stop-color="{GOLD2}" stop-opacity="0"/></radialGradient>
<linearGradient id="area" x1="0" y1="40" x2="0" y2="260" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".22"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></linearGradient>
<linearGradient id="fade" x1="0" y1="0" x2="1200" y2="0" gradientUnits="userSpaceOnUse"><stop offset=".45" stop-color="#0b1733" stop-opacity="0"/><stop offset=".78" stop-color="#0b1733" stop-opacity=".92"/><stop offset="1" stop-color="#0b1733"/></linearGradient>
<filter id="glow" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="5"/></filter>
</defs>
<rect width="1200" height="260" fill="url(#bg)"/><rect width="1200" height="260" fill="url(#sun)"/>
{grid}{vols}<polygon points="{area}" fill="url(#area)"/>{body}
<polyline points="{poly(ma)}" fill="none" stroke="{GOLD}" stroke-width="6" stroke-opacity=".45" filter="url(#glow)"/>
<polyline points="{poly(ma)}" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linejoin="round"/>
<circle cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="5" fill="{GOLD}"/><circle cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="11" fill="{GOLD}" fill-opacity=".22"/>
{glass}<rect width="1200" height="260" fill="url(#fade)"/>''', aspect="xMinYMid slice")


# ------------------------------------------------------------------ cards

def frame(inner, c1="#0c1a3d", c2="#173a7a", defs=""):
    lines = "".join(f'<line x1="0" y1="{y}" x2="320" y2="{y}" stroke="{AZL}" stroke-opacity=".07"/>'
                    for y in range(20, 170, 25))
    return doc(320, 170, f'''<defs>
<linearGradient id="g" x1="0" y1="0" x2="320" y2="170" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
<radialGradient id="r" cx="250" cy="20" r="190" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".22"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>{defs}
</defs><rect width="320" height="170" fill="url(#g)"/><rect width="320" height="170" fill="url(#r)"/>{lines}{inner}''')


def statements():
    """A statement sheet with its figures, a score gauge, a check seal."""
    rows = "".join(
        f'<rect x="126" y="{70 + i * 13}" width="{70 - (i % 3) * 14}" height="5" rx="2.5" fill="#9fb0cc" fill-opacity=".55"/>'
        f'<rect x="214" y="{70 + i * 13}" width="{22 + (i * 7) % 16}" height="5" rx="2.5" fill="#9fb0cc" fill-opacity=".8"/>'
        for i in range(5))
    bars = "".join(f'<rect x="{130 + i * 17}" y="{150 - h}" width="11" height="{h}" rx="2" fill="{AZ if i < 4 else GOLD}"/>'
                   for i, h in enumerate([12, 17, 15, 22, 28]))
    cx, cy, r = 86, 92, 38

    def at(t):
        a = math.radians(135 + 270 * t)
        return cx + r * math.cos(a), cy + r * math.sin(a)
    (x0, y0), (x1, y1), (xv, yv) = at(0), at(1), at(.85)
    gauge = (f'<path d="M{x0:.1f},{y0:.1f} A{r},{r} 0 1 1 {x1:.1f},{y1:.1f}" fill="none" stroke="#ffffff" stroke-opacity=".12" stroke-width="9" stroke-linecap="round"/>'
             f'<path d="M{x0:.1f},{y0:.1f} A{r},{r} 0 1 1 {xv:.1f},{yv:.1f}" fill="none" stroke="url(#gg)" stroke-width="9" stroke-linecap="round"/>'
             f'<text x="{cx}" y="{cy + 6}" text-anchor="middle" font-size="21" font-weight="700" fill="#ffffff">۸۵</text>'
             f'<text x="{cx}" y="{cy + 22}" text-anchor="middle" font-size="9" fill="{AZL}">از ۱۰۰</text>')
    inner = (f'<g transform="rotate(-6 200 90)"><rect x="128" y="34" width="132" height="122" rx="8" fill="#ffffff" fill-opacity=".07" stroke="{AZL}" stroke-opacity=".25"/></g>'
             f'<rect x="114" y="40" width="140" height="120" rx="9" fill="#13254f" stroke="{AZL}" stroke-opacity=".55"/>'
             f'<rect x="114" y="40" width="140" height="20" rx="9" fill="{AZ}"/><rect x="114" y="52" width="140" height="8" fill="{AZ}"/>'
             f'<rect x="124" y="47" width="54" height="5" rx="2.5" fill="#ffffff" fill-opacity=".85"/>'
             f'<rect x="230" y="46" width="16" height="8" rx="4" fill="{GOLD}"/>'
             f'{rows}{bars}{gauge}'
             f'<circle cx="270" cy="134" r="17" fill="{GOLD}" fill-opacity=".14" stroke="{GOLD}" stroke-width="1.5"/>'
             f'<path d="M262 134 l6 6 l11 -12" fill="none" stroke="{GOLD}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    return frame(inner, defs=f'<linearGradient id="gg" x1="40" y1="0" x2="130" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{AZL}"/><stop offset="1" stop-color="{GOLD}"/></linearGradient>')


def lookup():
    """One symbol under the lens, on its own candles."""
    pts = series(26, 11, bias=.25)
    body, closes = candles(pts, 22, 300, 150, 40, op_up=.9, op_dn=.85)
    sx, sy = closes[17]
    lx, ly = sx - 4, sy + 2
    inner = (body +
             f'<line x1="{sx:.1f}" y1="20" x2="{sx:.1f}" y2="160" stroke="{GOLD}" stroke-opacity=".55" stroke-dasharray="3 4"/>'
             f'<line x1="10" y1="{sy:.1f}" x2="310" y2="{sy:.1f}" stroke="{GOLD}" stroke-opacity=".55" stroke-dasharray="3 4"/>'
             f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="30" fill="#0b1733" fill-opacity=".35" stroke="#ffffff" stroke-width="3.5"/>'
             f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="30" fill="none" stroke="{GOLD}" stroke-width="1.2" stroke-opacity=".9"/>'
             f'<line x1="{lx + 21:.1f}" y1="{ly + 21:.1f}" x2="{lx + 42:.1f}" y2="{ly + 42:.1f}" stroke="#ffffff" stroke-width="7" stroke-linecap="round"/>'
             f'<line x1="{lx + 21:.1f}" y1="{ly + 21:.1f}" x2="{lx + 42:.1f}" y2="{ly + 42:.1f}" stroke="{GOLD}" stroke-width="3" stroke-linecap="round"/>'
             f'<g transform="translate(22,30)"><rect width="92" height="30" rx="15" fill="#ffffff" fill-opacity=".1" stroke="{AZL}" stroke-opacity=".45"/>'
             f'<circle cx="76" cy="15" r="5" fill="{UP}"/>'
             f'<text x="40" y="20" text-anchor="middle" font-size="13" font-weight="700" fill="#ffffff">نماد</text></g>')
    return frame(inner, "#0b1838", "#16336b")


def ranking():
    """A podium under a rising arrow, and the list it heads."""
    podium = ""
    for x, h, n, col in [(70, 58, "۲", "#c7d2e3"), (130, 86, "۱", GOLD), (190, 40, "۳", "#d9a066")]:
        podium += (f'<rect x="{x}" y="{150 - h}" width="54" height="{h}" rx="6" fill="{AZ}" fill-opacity="{.55 + h / 300:.2f}" stroke="{AZL}" stroke-opacity=".45"/>'
                   f'<circle cx="{x + 27}" cy="{150 - h - 18}" r="13" fill="{col}"/>'
                   f'<circle cx="{x + 27}" cy="{150 - h - 18}" r="13" fill="none" stroke="#ffffff" stroke-opacity=".6"/>'
                   f'<text x="{x + 27}" y="{150 - h - 13}" text-anchor="middle" font-size="13" font-weight="700" fill="{NAVY}">{n}</text>')
    arrow = (f'<path d="M24 140 C 80 130, 120 120, 160 70 S 250 30, 292 22" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-opacity=".9"/>'
             f'<path d="M282 16 L296 21 L286 32" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')
    rows = "".join(f'<rect x="258" y="{70 + i * 16}" width="44" height="9" rx="4.5" fill="#ffffff" fill-opacity="{.22 - i * .04:.2f}"/>'
                   f'<rect x="246" y="{70 + i * 16}" width="8" height="9" rx="2" fill="{GOLD if i == 0 else AZL}" fill-opacity=".8"/>'
                   for i in range(5))
    return frame(arrow + podium + rows +
                 f'<line x1="40" y1="150.5" x2="300" y2="150.5" stroke="{AZL}" stroke-opacity=".5"/>',
                 "#0d1a3e", "#1b3d7d")


def funds():
    """A fund's portfolio as a ring around a coin, and a holding's tree."""
    cx, cy, r, w = 92, 88, 46, 18
    a0, segs = -90.0, ""
    for frac, col in [(.34, AZ), (.22, AZL), (.18, GOLD), (.14, "#5b7fc4"), (.12, "#9fb0cc")]:
        a1 = a0 + 360 * frac - 2.5
        p0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
        p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
        segs += (f'<path d="M{p0[0]:.1f},{p0[1]:.1f} A{r},{r} 0 {1 if a1 - a0 > 180 else 0} 1 {p1[0]:.1f},{p1[1]:.1f}" '
                 f'fill="none" stroke="{col}" stroke-width="{w}"/>')
        a0 = a1 + 2.5
    coin = (f'<circle cx="{cx}" cy="{cy}" r="24" fill="{GOLD}" fill-opacity=".16" stroke="{GOLD}" stroke-width="1.6"/>'
            f'<path d="M{cx - 9},{cy + 6} l6 -8 l5 4 l8 -11" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>')
    px, py = 222, 48
    links, kids = "", ""
    for kx, ky in [(186, 120), (232, 128), (278, 116)]:
        links += (f'<path d="M{px},{py + 15} C {px},{(py + ky) / 2} {kx},{(py + ky) / 2} {kx},{ky - 12}" '
                  f'fill="none" stroke="{GOLD}" stroke-opacity=".7" stroke-width="1.6"/>')
        kids += (f'<rect x="{kx - 19}" y="{ky - 12}" width="38" height="24" rx="7" fill="#ffffff" fill-opacity=".1" stroke="{AZL}" stroke-opacity=".5"/>'
                 f'<rect x="{kx - 10}" y="{ky - 2}" width="20" height="4" rx="2" fill="#9fb0cc"/>')
    parent = (f'<rect x="{px - 26}" y="{py - 15}" width="52" height="30" rx="8" fill="{AZ}" stroke="{AZL}" stroke-opacity=".6"/>'
              f'<rect x="{px - 14}" y="{py - 3}" width="28" height="6" rx="3" fill="#ffffff" fill-opacity=".85"/>')
    return frame(segs + coin + links + parent + kids, "#0c1838", "#18366f")


# ------------------------------------------------------------------ the panel's home (2026-12-06)
# The owner asked for the same page for the whole panel: a banner and a card
# per tab. The cards are landscape with the picture at their side, so the
# pictures are portrait (160 x 200), their subject kept in the middle.

def home_banner():
    """The «طلوع» sunrise of the logo, wide: a banded sun on a gold horizon,
    water below, stars above. Its left is left open for the panel to draw
    the real index over it (the line rising toward the sun)."""
    rnd = random.Random(5)
    stars = "".join(
        f'<circle cx="{rnd.uniform(20, 1180):.1f}" cy="{rnd.uniform(8, 150):.1f}" '
        f'r="{rnd.choice([0.7, 0.9, 1.2, 1.6]):.1f}" fill="#ffffff" fill-opacity="{rnd.uniform(.25, .8):.2f}"/>'
        for _ in range(70))
    cx, cy, r = 340, 214, 150
    bands = ""
    # Art-deco bands: the sun cut by horizontal gaps that widen toward the
    # horizon, as on the logo's medallion.
    y, gap = cy - r, 2.0
    while y < cy:
        h = 16 - (y - (cy - r)) / r * 9
        bands += f'<rect x="{cx - r}" y="{y:.1f}" width="{2 * r}" height="{h:.1f}"/>'
        y += h + gap
        gap += 0.9
    reflect = "".join(
        f'<rect x="{cx - w / 2:.1f}" y="{yy}" width="{w:.1f}" height="2.2" rx="1.1" fill="{GOLD}" fill-opacity="{op:.2f}"/>'
        for yy, w, op in [(222, 230, .55), (229, 190, .42), (236, 150, .32), (243, 110, .24), (250, 70, .16)])
    return doc(1200, 260, f'''<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#060d22"/><stop offset=".6" stop-color="{NAVY}"/><stop offset="1" stop-color="#1c3f86"/></linearGradient>
<radialGradient id="glow" cx="{cx}" cy="{cy}" r="420" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".38"/><stop offset=".5" stop-color="{GOLD2}" stop-opacity=".10"/><stop offset="1" stop-color="{GOLD2}" stop-opacity="0"/></radialGradient>
<linearGradient id="sun" x1="0" y1="{cy - r}" x2="0" y2="{cy}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#fff4cc"/><stop offset=".45" stop-color="#fde68a"/><stop offset="1" stop-color="{GOLD2}"/></linearGradient>
<clipPath id="disc"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>
<linearGradient id="water" x1="0" y1="214" x2="0" y2="260" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#14306a"/><stop offset="1" stop-color="#060d22"/></linearGradient>
<linearGradient id="fade" x1="0" y1="0" x2="1200" y2="0" gradientUnits="userSpaceOnUse"><stop offset=".5" stop-color="#081128" stop-opacity="0"/><stop offset=".8" stop-color="#081128" stop-opacity=".88"/><stop offset="1" stop-color="#081128"/></linearGradient>
</defs>
<rect width="1200" height="260" fill="url(#sky)"/>{stars}
<rect width="1200" height="260" fill="url(#glow)"/>
<g clip-path="url(#disc)" fill="url(#sun)">{bands}</g>
<rect y="214" width="1200" height="46" fill="url(#water)"/>
<rect y="213" width="1200" height="2" fill="{GOLD}" fill-opacity=".85"/>
{reflect}
<rect width="1200" height="260" fill="url(#fade)"/>''', aspect="xMinYMid slice")


def tall(inner, c1="#0c1a3d", c2="#173a7a", defs=""):
    lines = "".join(f'<line x1="0" y1="{y}" x2="160" y2="{y}" stroke="{AZL}" stroke-opacity=".07"/>'
                    for y in range(20, 200, 24))
    return doc(160, 200, f'''<defs>
<linearGradient id="g" x1="0" y1="0" x2="160" y2="200" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
<radialGradient id="r" cx="130" cy="18" r="150" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".22"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>{defs}
</defs><rect width="160" height="200" fill="url(#g)"/><rect width="160" height="200" fill="url(#r)"/>{lines}{inner}''')


def home_today():
    """«امروز»: the sun up over the horizon, and the day's list."""
    sun = "".join(f'<rect x="44" y="{y}" width="72" height="{h}"/>' for y, h in
                  [(34, 9), (45, 8), (55, 7), (64, 6), (72, 5)])
    rows = ""
    for i, done in enumerate([True, True, False]):
        y = 112 + i * 20
        rows += (f'<circle cx="122" cy="{y}" r="6.5" fill="{GOLD if done else "none"}" '
                 f'stroke="{GOLD}" stroke-width="1.6"/>' +
                 (f'<path d="M118.8 {y} l2.4 2.4 l4.2 -4.6" fill="none" stroke="{NAVY}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>' if done else "") +
                 f'<rect x="{40 + i * 8}" y="{y - 3}" width="{70 - i * 8}" height="6" rx="3" fill="#ffffff" fill-opacity="{.75 - i * .2:.2f}"/>')
    meter = (f'<rect x="34" y="171" width="100" height="7" rx="3.5" fill="#ffffff" fill-opacity=".12"/>'
             f'<rect x="64" y="171" width="70" height="7" rx="3.5" fill="{AZ}"/>'
             f'<circle cx="64" cy="174.5" r="5.5" fill="{GOLD}" stroke="#ffffff" stroke-width="1.5"/>')
    return tall(f'''<circle cx="80" cy="80" r="56" fill="url(#halo)"/>
<g clip-path="url(#disc)" fill="url(#sun)">{sun}</g>
<rect x="14" y="79" width="132" height="2" fill="{GOLD}"/>
<rect x="56" y="85" width="48" height="1.8" rx=".9" fill="{GOLD}" fill-opacity=".45"/>
<rect x="24" y="96" width="112" height="88" rx="10" fill="#ffffff" fill-opacity=".07" stroke="{AZL}" stroke-opacity=".35"/>
{rows}{meter}''', defs=f'''
<radialGradient id="halo" cx="80" cy="80" r="56" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".35"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>
<linearGradient id="sun" x1="0" y1="34" x2="0" y2="80" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#fff4cc"/><stop offset="1" stop-color="{GOLD2}"/></linearGradient>
<clipPath id="disc"><circle cx="80" cy="80" r="36"/></clipPath>''')


def ring(cx, cy, r, w, parts, gap=3.0):
    a0, out = -90.0, ""
    for frac, col in parts:
        a1 = a0 + 360 * frac - gap
        p0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
        p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
        out += (f'<path d="M{p0[0]:.1f},{p0[1]:.1f} A{r},{r} 0 {1 if a1 - a0 > 180 else 0} 1 {p1[0]:.1f},{p1[1]:.1f}" '
                f'fill="none" stroke="{col}" stroke-width="{w}" stroke-linecap="butt"/>')
        a0 = a1 + gap
    return out


def home_assets():
    """«دارایی و صندوق‌ها»: the split between shares, gold and bills, and
    what each holds -- a candle card, gold bars, a bill."""
    donut = ring(80, 62, 34, 14, [(.55, AZ), (.27, GOLD), (.18, "#c7d2e3")])
    bars = "".join(f'<path d="M{x} {y} h26 l-4 -9 h-18 z" fill="{GOLD}" stroke="#a8761c" stroke-width=".8"/>'
                   for x, y in [(18, 176), (46, 176), (32, 166)])
    card = (f'<rect x="64" y="128" width="34" height="48" rx="5" fill="{AZ}" stroke="{AZL}" stroke-opacity=".6"/>'
            + "".join(f'<line x1="{72 + i * 6}" y1="{y1}" x2="{72 + i * 6}" y2="{y2}" stroke="#ffffff" stroke-width="1.2"/>'
                      f'<rect x="{70.5 + i * 6}" y="{y1 + 3}" width="3" height="{y2 - y1 - 6}" fill="#ffffff"/>'
                      for i, (y1, y2) in enumerate([(156, 170), (150, 166), (142, 160), (136, 152)])))
    bill = (f'<rect x="106" y="134" width="40" height="42" rx="5" fill="#e9eef7" fill-opacity=".92"/>'
            f'<rect x="112" y="141" width="28" height="4" rx="2" fill="{NAVY}" fill-opacity=".5"/>'
            f'<text x="126" y="167" text-anchor="middle" font-size="16" font-weight="700" fill="{NAVY}">٪</text>')
    return tall(f'''{donut}<circle cx="80" cy="62" r="18" fill="{GOLD}" fill-opacity=".14" stroke="{GOLD}" stroke-width="1.4"/>
<path d="M72 66 l5 -6 l4 3 l7 -9" fill="none" stroke="{GOLD}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
{bars}{card}{bill}''')


def home_market():
    """«بازار و پول»: a valuation gauge, and the dollar, oil and gold."""
    cx, cy, r = 80, 92, 54
    segs = ""
    cols = [UP, "#9bd36a", GOLD, "#f59e3d", DN]
    for i, col in enumerate(cols):
        a0 = math.radians(180 + i * 36 + 2)
        a1 = math.radians(180 + (i + 1) * 36 - 2)
        p0 = (cx + r * math.cos(a0), cy + r * math.sin(a0))
        p1 = (cx + r * math.cos(a1), cy + r * math.sin(a1))
        segs += (f'<path d="M{p0[0]:.1f},{p0[1]:.1f} A{r},{r} 0 0 1 {p1[0]:.1f},{p1[1]:.1f}" '
                 f'fill="none" stroke="{col}" stroke-width="11"/>')
    a = math.radians(180 + 70)
    needle = (f'<line x1="{cx}" y1="{cy}" x2="{cx + 44 * math.cos(a):.1f}" y2="{cy + 44 * math.sin(a):.1f}" '
              f'stroke="#ffffff" stroke-width="3" stroke-linecap="round"/>'
              f'<circle cx="{cx}" cy="{cy}" r="6" fill="#ffffff"/><circle cx="{cx}" cy="{cy}" r="2.5" fill="{NAVY}"/>')
    chips = (f'<circle cx="38" cy="146" r="17" fill="{UP}" fill-opacity=".18" stroke="{UP}" stroke-width="1.5"/>'
             f'<text x="38" y="152" text-anchor="middle" font-size="17" font-weight="700" fill="{UP}" font-family="Segoe UI, sans-serif">$</text>'
             f'<path d="M80 128 C 72 140, 66 146, 66 153 a14 14 0 0 0 28 0 C 94 146, 88 140, 80 128 z" fill="#1a1f2e" stroke="{AZL}" stroke-opacity=".6"/>'
             f'<ellipse cx="75" cy="150" rx="3" ry="5" fill="#ffffff" fill-opacity=".35"/>'
             f'<circle cx="122" cy="146" r="17" fill="{GOLD}" stroke="#a8761c" stroke-width="1.2"/>'
             f'<circle cx="122" cy="146" r="11.5" fill="none" stroke="#fff4cc" stroke-opacity=".8"/>')
    flow = "".join(f'<rect x="{24 + i * 15}" y="{190 - h}" width="9" height="{h}" rx="2" fill="{AZL}" fill-opacity="{.35 + i * .07:.2f}"/>'
                   for i, h in enumerate([5, 8, 6, 11, 9, 14, 17, 20]))
    return tall(segs + needle + chips + flow, "#0b1838", "#16336b")


def home_codal():
    """«کدال و رویدادها»: the calendar of meetings, the bell of a filing."""
    cells = ""
    for row in range(3):
        for col in range(4):
            x, y = 34 + col * 23, 82 + row * 22
            hot = (row, col) == (1, 2)
            cells += (f'<rect x="{x}" y="{y}" width="17" height="16" rx="3" '
                      f'fill="{GOLD if hot else "#ffffff"}" fill-opacity="{1 if hot else .14}"/>')
    cells += '<circle cx="88.5" cy="98" r="2.2" fill="#0e1f4a"/>'
    return tall(f'''<rect x="38" y="44" width="96" height="120" rx="8" fill="#ffffff" fill-opacity=".06" stroke="{AZL}" stroke-opacity=".3" transform="rotate(8 86 104)"/>
<rect x="26" y="50" width="104" height="122" rx="9" fill="#13254f" stroke="{AZL}" stroke-opacity=".6"/>
<rect x="26" y="50" width="104" height="24" rx="9" fill="{AZ}"/><rect x="26" y="64" width="104" height="10" fill="{AZ}"/>
<rect x="44" y="42" width="5" height="16" rx="2.5" fill="#e9eef7"/><rect x="107" y="42" width="5" height="16" rx="2.5" fill="#e9eef7"/>
{cells}
<g transform="translate(122,46)"><path d="M0 -16 a12 12 0 0 1 12 12 v9 l5 6 h-34 l5 -6 v-9 a12 12 0 0 1 12 -12 z" fill="{GOLD}" stroke="#a8761c" stroke-width="1"/>
<circle cx="0" cy="14" r="4" fill="{GOLD}"/><circle cx="11" cy="-12" r="5.5" fill="{DN}" stroke="#0e1f4a" stroke-width="1.5"/></g>
<rect x="36" y="150" width="60" height="5" rx="2.5" fill="#9fb0cc" fill-opacity=".6"/>''')


def home_stocks():
    """«سهام و سبد»: a portfolio case and the tickets it carries."""
    tickets = ""
    for x, y, up, pts in [(18, 28, True, "6,20 14,16 22,18 30,10 38,12 46,5"),
                          (92, 22, True, "6,18 14,19 22,13 30,14 38,8 46,6"),
                          (56, 58, False, "6,6 14,9 22,8 30,14 38,13 46,19")]:
        col = UP if up else DN
        tickets += (f'<g transform="translate({x},{y})"><rect width="52" height="30" rx="7" fill="#ffffff" fill-opacity=".1" stroke="{AZL}" stroke-opacity=".45"/>'
                    f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" transform="translate(0,3)"/></g>')
    case = (f'<path d="M62 112 v-8 a6 6 0 0 1 6 -6 h24 a6 6 0 0 1 6 6 v8" fill="none" stroke="{AZL}" stroke-width="4"/>'
            f'<rect x="22" y="110" width="116" height="72" rx="10" fill="{AZ}" stroke="{AZL}" stroke-opacity=".7"/>'
            f'<rect x="22" y="138" width="116" height="4" fill="#0e1f4a" fill-opacity=".35"/>'
            f'<rect x="70" y="132" width="20" height="16" rx="3" fill="{GOLD}" stroke="#a8761c"/>')
    return tall(tickets + case, "#0d1a3e", "#1b3d7d")


def home_live():
    """«بازار زنده»: the board with its pulse, and the queues under it."""
    pulse = "18,72 40,72 48,60 56,86 64,48 72,80 80,66 92,66 100,58 108,74 116,62 142,62"
    book = ""
    for i, w in enumerate([46, 38, 30, 20]):
        y = 146 + i * 11
        book += (f'<rect x="{78 - w}" y="{y}" width="{w}" height="7" rx="2" fill="{UP}" fill-opacity="{.85 - i * .15:.2f}"/>'
                 f'<rect x="82" y="{y}" width="{[22, 34, 42, 48][i]}" height="7" rx="2" fill="{DN}" fill-opacity="{.4 + i * .15:.2f}"/>')
    return tall(f'''<rect x="12" y="30" width="136" height="96" rx="9" fill="#0a1430" stroke="{AZL}" stroke-opacity=".55"/>
{"".join(f'<line x1="18" y1="{y}" x2="142" y2="{y}" stroke="{AZL}" stroke-opacity=".12"/>' for y in (52, 72, 92, 112))}
<polyline points="{pulse}" fill="none" stroke="{UP}" stroke-width="5" stroke-opacity=".25" stroke-linejoin="round"/>
<polyline points="{pulse}" fill="none" stroke="{UP}" stroke-width="2.2" stroke-linejoin="round"/>
<circle cx="142" cy="62" r="3.5" fill="{UP}"/>
<g transform="translate(20,38)"><rect width="44" height="16" rx="8" fill="{DN}" fill-opacity=".2" stroke="{DN}"/><circle cx="35" cy="8" r="3.5" fill="{DN}"/>
<text x="17" y="12" text-anchor="middle" font-size="9.5" font-weight="700" fill="#ffffff">زنده</text></g>
<rect x="64" y="126" width="32" height="8" fill="{AZL}" fill-opacity=".35"/><rect x="50" y="133" width="60" height="4" rx="2" fill="{AZL}" fill-opacity=".5"/>
{book}<line x1="80" y1="144" x2="80" y2="190" stroke="#ffffff" stroke-opacity=".5"/>''', "#0b1838", "#16336b")


def home_analysis():
    """«تحلیل‌ها»: candles in their band, and an oscillator under them."""
    pts = series(14, 21, bias=.3)
    body, closes = candles(pts, 14, 146, 104, 40, op_up=.95, op_dn=.85, ratio=.55)
    upper = [(x, y - 14) for x, y in smooth(closes, 3)]
    lower = [(x, y + 14) for x, y in smooth(closes, 3)]
    band = poly(upper) + " " + poly(list(reversed(lower)))
    osc = "14,170 26,160 38,166 50,150 62,156 74,140 86,148 98,136 110,146 122,132 134,140 146,128"
    return tall(f'''<polygon points="{band}" fill="{AZL}" fill-opacity=".12"/>
<polyline points="{poly(upper)}" fill="none" stroke="{AZL}" stroke-opacity=".55" stroke-dasharray="3 3"/>
<polyline points="{poly(lower)}" fill="none" stroke="{AZL}" stroke-opacity=".55" stroke-dasharray="3 3"/>
{body}
<polyline points="{poly(smooth(closes, 3))}" fill="none" stroke="{GOLD}" stroke-width="2"/>
<rect x="8" y="118" width="144" height="66" rx="8" fill="#ffffff" fill-opacity=".05" stroke="{AZL}" stroke-opacity=".3"/>
<line x1="14" y1="134" x2="146" y2="134" stroke="{DN}" stroke-opacity=".6" stroke-dasharray="4 3"/>
<line x1="14" y1="170" x2="146" y2="170" stroke="{UP}" stroke-opacity=".6" stroke-dasharray="4 3"/>
<polyline points="{osc}" fill="none" stroke="#ffffff" stroke-width="2" stroke-linejoin="round"/>''')


def home_guide():
    """«راهنما»: an open book under a lit lamp."""
    rays = "".join(
        f'<line x1="{80 + 30 * math.cos(math.radians(a)):.1f}" y1="{56 + 30 * math.sin(math.radians(a)):.1f}" '
        f'x2="{80 + 40 * math.cos(math.radians(a)):.1f}" y2="{56 + 40 * math.sin(math.radians(a)):.1f}" '
        f'stroke="{GOLD}" stroke-width="2.4" stroke-linecap="round"/>'
        for a in range(-180, 1, 30))
    lines = "".join(f'<rect x="{x}" y="{y}" width="40" height="3.5" rx="1.75" fill="{NAVY}" fill-opacity=".35"/>'
                    for x in (28, 92) for y in (128, 138, 148, 158))
    return tall(f'''<circle cx="80" cy="56" r="44" fill="url(#lamp)"/>{rays}
<path d="M80 34 a20 20 0 0 1 12 36 v8 h-24 v-8 a20 20 0 0 1 12 -36 z" fill="#fde68a" stroke="{GOLD2}" stroke-width="1.4"/>
<rect x="70" y="80" width="20" height="5" rx="2" fill="#9fb0cc"/><rect x="72" y="87" width="16" height="4" rx="2" fill="#9fb0cc"/>
<path d="M80 112 C 62 104, 36 104, 18 110 v68 c 18 -6 44 -6 62 2 z" fill="#e9eef7"/>
<path d="M80 112 C 98 104, 124 104, 142 110 v68 c -18 -6 -44 -6 -62 2 z" fill="#ffffff"/>
<path d="M80 112 v68" stroke="{GOLD2}" stroke-width="1.6"/>
<path d="M18 178 c 18 -6 44 -6 62 2 c 18 -8 44 -8 62 -2 v6 c -18 -6 -44 -6 -62 2 c -18 -8 -44 -8 -62 -2 z" fill="{AZ}"/>
{lines}''', defs=f'''
<radialGradient id="lamp" cx="80" cy="56" r="44" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".4"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>''')


# ------------------------------------------------------------------ the analysis tab (2026-12-06)
# The owner asked for the analysis tab to be designed like the fundamental
# section's page: a banner and a large illustrated card per analysis. The
# cards are the same landscape 320 x 170 as that page's, their subject kept
# within y 18..152 (a card shows them a little wider than drawn).

def _glass(name, x, y, w=104):
    """A frosted label chip with a small gold rise, as on the first banner."""
    return (f'<g transform="translate({x},{y})">'
            f'<rect width="{w}" height="40" rx="10" fill="#ffffff" fill-opacity=".06" '
            f'stroke="{AZL}" stroke-opacity=".28"/>'
            f'<text x="{w - 24}" y="25" text-anchor="middle" font-size="13" font-weight="700" '
            f'fill="#cfe0fb" font-family="Segoe UI, sans-serif">{name}</text>'
            f'<polyline points="10,29 19,25 28,27 37,18 46,20 55,11" fill="none" stroke="{GOLD}" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></g>')


def _wave(n, seed, lo, hi, x0, x1):
    """A seeded oscillator line between y=lo..hi over x0..x1."""
    rnd = random.Random(seed)
    out, v = [], 0.5
    for i in range(n):
        v = min(.95, max(.05, v + rnd.gauss(0, .16) + (0.5 - v) * .18))
        out.append((x0 + (x1 - x0) * i / (n - 1), hi - v * (hi - lo)))
    return out


def an_banner(tags_on=True):
    """The analysis tab's banner: candles inside their band, the average in
    gold, an oscillator under them and a scanner's rings. Dense on the left;
    the right is left dark for the title (the page is RTL)."""
    pts = series(58, 31, bias=.27)
    body, closes = candles(pts, 30, 860, 172, 36, up=AZL, dn="#41598a",
                           op_up=.85, op_dn=.75, ratio=.55)
    mid = smooth(closes, 5)
    upper = [(x, y - 24) for x, y in mid]
    lower = [(x, y + 24) for x, y in mid]
    band = poly(upper) + " " + poly(list(reversed(lower)))
    osc = _wave(58, 5, 200, 248, 30, 860)
    grid = "".join(f'<line x1="0" y1="{y}" x2="1200" y2="{y}" stroke="{AZL}" stroke-opacity=".06"/>'
                   for y in range(30, 190, 36))
    grid += "".join(f'<line x1="{x}" y1="0" x2="{x}" y2="260" stroke="{AZL}" stroke-opacity=".045"/>'
                    for x in range(40, 1200, 72))
    rings = "".join(f'<circle cx="760" cy="96" r="{r}" fill="none" stroke="{AZL}" stroke-opacity="{o}"/>'
                    for r, o in ((38, .22), (74, .16), (110, .1)))
    a0, a1 = math.radians(-52), math.radians(-12)
    sweep = (f'<path d="M760 96 L{760 + 110 * math.cos(a0):.1f} {96 + 110 * math.sin(a0):.1f} '
             f'A110 110 0 0 1 {760 + 110 * math.cos(a1):.1f} {96 + 110 * math.sin(a1):.1f} Z" fill="url(#sweep)"/>')
    tags = "".join(_glass(n, x, y) for n, x, y in
                   [("RSI", 96, 52), ("MACD", 360, 150), ("MA", 610, 36)]) if tags_on else ""
    end = mid[-1]
    return doc(1200, 260, f'''<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#081128"/><stop offset=".55" stop-color="{NAVY}"/><stop offset="1" stop-color="#14306a"/></linearGradient>
<radialGradient id="sun" cx="240" cy="30" r="280" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".26"/><stop offset=".45" stop-color="{GOLD2}" stop-opacity=".07"/><stop offset="1" stop-color="{GOLD2}" stop-opacity="0"/></radialGradient>
<radialGradient id="sweep" cx="760" cy="96" r="110" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".05"/><stop offset="1" stop-color="{GOLD}" stop-opacity=".28"/></radialGradient>
<linearGradient id="fade" x1="0" y1="0" x2="1200" y2="0" gradientUnits="userSpaceOnUse"><stop offset=".45" stop-color="#0b1733" stop-opacity="0"/><stop offset=".78" stop-color="#0b1733" stop-opacity=".92"/><stop offset="1" stop-color="#0b1733"/></linearGradient>
<filter id="glow" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="5"/></filter>
</defs>
<rect width="1200" height="260" fill="url(#bg)"/><rect width="1200" height="260" fill="url(#sun)"/>
{grid}{rings}{sweep}
<polygon points="{band}" fill="{AZL}" fill-opacity=".08"/>
<polyline points="{poly(upper)}" fill="none" stroke="{AZL}" stroke-opacity=".45" stroke-dasharray="4 4"/>
<polyline points="{poly(lower)}" fill="none" stroke="{AZL}" stroke-opacity=".45" stroke-dasharray="4 4"/>
{body}
<polyline points="{poly(mid)}" fill="none" stroke="{GOLD}" stroke-width="6" stroke-opacity=".45" filter="url(#glow)"/>
<polyline points="{poly(mid)}" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linejoin="round"/>
<circle cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="5" fill="{GOLD}"/><circle cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="11" fill="{GOLD}" fill-opacity=".22"/>
<rect x="24" y="192" width="842" height="62" rx="10" fill="#ffffff" fill-opacity=".03" stroke="{AZL}" stroke-opacity=".14"/>
<line x1="30" y1="208" x2="860" y2="208" stroke="{DN}" stroke-opacity=".5" stroke-dasharray="5 4"/>
<line x1="30" y1="240" x2="860" y2="240" stroke="{UP}" stroke-opacity=".5" stroke-dasharray="5 4"/>
<polyline points="{poly(osc)}" fill="none" stroke="#ffffff" stroke-opacity=".8" stroke-width="1.8" stroke-linejoin="round"/>
{tags}<rect width="1200" height="260" fill="url(#fade)"/>''', aspect="xMinYMid slice")


def an_regime():
    """«دمای بازار»: a thermometer beside the market's curve, and its breadth
    as a bar of risers against fallers."""
    _, closes = candles(series(30, 41, bias=.3), 116, 300, 112, 34)
    line = smooth(closes, 2)
    area = poly(line) + f" {line[-1][0]:.1f},120 {line[0][0]:.1f},120"
    ticks = "".join(f'<line x1="76" y1="{y}" x2="{84 if i % 2 == 0 else 81}" y2="{y}" stroke="{AZL}" stroke-opacity=".7" stroke-width="1.4"/>'
                    for i, y in enumerate(range(38, 122, 12)))
    return frame(f'''<polygon points="{area}" fill="url(#ar)"/>
<polyline points="{poly(line)}" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/>
<circle cx="{line[-1][0]:.1f}" cy="{line[-1][1]:.1f}" r="4" fill="{GOLD}"/>
<rect x="48" y="24" width="24" height="112" rx="12" fill="#ffffff" fill-opacity=".08" stroke="{AZL}" stroke-opacity=".6"/>
<rect x="54" y="52" width="12" height="96" rx="6" fill="url(#merc)"/>
<circle cx="60" cy="142" r="19" fill="{DN}" stroke="#ffffff" stroke-opacity=".7" stroke-width="2"/>
<circle cx="54" cy="136" r="5" fill="#ffffff" fill-opacity=".35"/>{ticks}
<rect x="116" y="134" width="184" height="12" rx="6" fill="{DN}" fill-opacity=".75"/>
<rect x="116" y="134" width="116" height="12" rx="6" fill="{UP}"/>
<rect x="226" y="134" width="6" height="12" fill="{UP}"/>
<circle cx="232" cy="140" r="7.5" fill="#ffffff" stroke="{NAVY}" stroke-width="2"/>''',
                 defs=f'''
<linearGradient id="merc" x1="0" y1="52" x2="0" y2="148" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}"/><stop offset="1" stop-color="{DN}"/></linearGradient>
<linearGradient id="ar" x1="0" y1="34" x2="0" y2="120" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".3"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></linearGradient>''')


def an_indices():
    """«شاخص‌ها»: the market index and its equal-weight twin, with an
    average under them, and their two names."""
    _, a = candles(series(40, 51, bias=.32), 22, 298, 128, 40)
    _, b = candles(series(40, 52, bias=.22, vol=1.2), 22, 298, 150, 62)
    ma = smooth(a, 8)
    area = poly(a) + f" {a[-1][0]:.1f},156 {a[0][0]:.1f},156"
    chips = ""
    for i, (name, col, w) in enumerate([("کل", GOLD, 52), ("هم‌وزن", AZL, 70)]):
        x = 24 + i * 60
        chips += (f'<g transform="translate({x},18)"><rect width="{w}" height="24" rx="12" fill="#ffffff" fill-opacity=".09" '
                  f'stroke="{col}" stroke-opacity=".6"/><circle cx="{w - 13}" cy="12" r="4.5" fill="{col}"/>'
                  f'<text x="{(w - 18) / 2 + 2:.0f}" y="16.5" text-anchor="middle" font-size="11.5" font-weight="700" fill="#ffffff">{name}</text></g>')
    return frame(f'''<polygon points="{area}" fill="url(#ia)"/>
<polyline points="{poly(ma)}" fill="none" stroke="#ffffff" stroke-opacity=".55" stroke-width="1.4" stroke-dasharray="4 4"/>
<polyline points="{poly(b)}" fill="none" stroke="{AZL}" stroke-width="2.2" stroke-linejoin="round"/>
<polyline points="{poly(a)}" fill="none" stroke="{GOLD}" stroke-width="2.6" stroke-linejoin="round"/>
<circle cx="{a[-1][0]:.1f}" cy="{a[-1][1]:.1f}" r="4.5" fill="{GOLD}"/><circle cx="{a[-1][0]:.1f}" cy="{a[-1][1]:.1f}" r="10" fill="{GOLD}" fill-opacity=".22"/>
<circle cx="{b[-1][0]:.1f}" cy="{b[-1][1]:.1f}" r="4" fill="{AZL}"/>{chips}''',
                 "#0b1838", "#16336b",
                 defs=f'<linearGradient id="ia" x1="0" y1="40" x2="0" y2="156" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".22"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></linearGradient>')


def an_sectors():
    """«صنایع»: the market as a map of its industries, each tile risen or
    fallen, a factory on the largest."""
    tiles = [(24, 20, 112, 82, UP, .8), (24, 106, 112, 46, DN, .45), (140, 20, 78, 56, UP, .5),
             (222, 20, 76, 56, DN, .7), (140, 80, 56, 72, UP, .35), (200, 80, 98, 34, UP, .65),
             (200, 118, 48, 34, DN, .9), (252, 118, 46, 34, "#9fb0cc", .3)]
    out = ""
    for x, y, w, h, col, op in tiles:
        out += (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{col}" fill-opacity="{op}" '
                f'stroke="#0b1838" stroke-width="2"/>'
                f'<rect x="{x + w - 8 - min(w * .45, 40):.1f}" y="{y + 8}" width="{min(w * .45, 40):.1f}" height="4" rx="2" fill="#ffffff" fill-opacity=".8"/>')
    factory = ('<g transform="translate(40,52)" fill="#ffffff" fill-opacity=".9">'
               '<path d="M0 40 V18 l14 8 V18 l14 8 V18 l14 8 V4 h8 v-4 h6 v4 h2 V40 z"/>'
               '<rect x="8" y="30" width="6" height="5" fill="#0b1838" fill-opacity=".6"/>'
               '<rect x="22" y="30" width="6" height="5" fill="#0b1838" fill-opacity=".6"/>'
               '<rect x="36" y="30" width="6" height="5" fill="#0b1838" fill-opacity=".6"/></g>')
    arrows = (f'<path d="M168 60 l7 -9 l7 9 z" fill="#ffffff" fill-opacity=".85"/>'
              f'<path d="M253 46 l7 9 l7 -9 z" fill="#ffffff" fill-opacity=".85"/>')
    return frame(out + factory + arrows, "#0d1a3e", "#1b3d7d")


def an_flow():
    """«جریان پول»: each session's individual buying above the line and
    selling under it, and the running sum in gold."""
    rnd = random.Random(71)
    bars, run, total = "", [], 0.0
    for i in range(15):
        x = 30 + i * 18
        up = 10 + rnd.random() * 34 + i * .9
        dn = 8 + rnd.random() * 30
        total += up - dn
        bars += (f'<rect x="{x}" y="{92 - up:.1f}" width="11" height="{up:.1f}" rx="2" fill="{UP}" fill-opacity=".85"/>'
                 f'<rect x="{x}" y="96" width="11" height="{dn:.1f}" rx="2" fill="{DN}" fill-opacity=".7"/>')
        run.append((x + 5.5, total))
    lo, hi = min(v for _, v in run), max(v for _, v in run)
    line = [(x, 140 - (v - lo) / (hi - lo or 1) * 104) for x, v in run]
    chip = (f'<g transform="translate(24,16)"><rect width="66" height="24" rx="12" fill="#ffffff" fill-opacity=".1" stroke="{UP}" stroke-opacity=".7"/>'
            f'<circle cx="53" cy="12" r="4.5" fill="{UP}"/>'
            f'<text x="26" y="16.5" text-anchor="middle" font-size="11.5" font-weight="700" fill="#ffffff">حقیقی</text></g>')
    return frame(f'''<line x1="24" y1="94" x2="300" y2="94" stroke="#ffffff" stroke-opacity=".45"/>{bars}
<polyline points="{poly(line)}" fill="none" stroke="{GOLD}" stroke-width="5" stroke-opacity=".3" stroke-linejoin="round"/>
<polyline points="{poly(line)}" fill="none" stroke="{GOLD}" stroke-width="2.2" stroke-linejoin="round"/>
<circle cx="{line[-1][0]:.1f}" cy="{line[-1][1]:.1f}" r="4.5" fill="{GOLD}"/>{chip}''', "#0b1838", "#16336b")


def an_codal():
    """«بنیادی کدال»: a fan of filed statements, their figures and a seal,
    and the ratios read off them."""
    rows = "".join(
        f'<rect x="{150}" y="{66 + i * 12}" width="{60 - (i % 3) * 12}" height="4.5" rx="2.25" fill="#9fb0cc" fill-opacity=".55"/>'
        f'<rect x="{228}" y="{66 + i * 12}" width="{18 + (i * 5) % 12}" height="4.5" rx="2.25" fill="#9fb0cc" fill-opacity=".85"/>'
        for i in range(4))
    bars = "".join(f'<rect x="{152 + i * 15}" y="{148 - h}" width="10" height="{h}" rx="2" fill="{AZ if i < 4 else GOLD}"/>'
                   for i, h in enumerate([10, 14, 13, 19, 25]))
    tags = ""
    for i, name in enumerate(["P/E", "EPS"]):
        y = 40 + i * 50
        tags += (f'<g transform="translate(22,{y})"><rect width="84" height="34" rx="9" fill="#ffffff" fill-opacity=".07" stroke="{AZL}" stroke-opacity=".35"/>'
                 f'<text x="60" y="22" text-anchor="middle" font-size="12.5" font-weight="700" fill="#cfe0fb" font-family="Segoe UI, sans-serif">{name}</text>'
                 f'<polyline points="9,25 16,21 23,23 30,15 37,17" fill="none" stroke="{GOLD}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></g>')
    return frame(f'''<g transform="rotate(-11 200 96)"><rect x="140" y="32" width="122" height="120" rx="8" fill="#ffffff" fill-opacity=".05" stroke="{AZL}" stroke-opacity=".2"/></g>
<g transform="rotate(-5 200 96)"><rect x="140" y="32" width="122" height="120" rx="8" fill="#ffffff" fill-opacity=".08" stroke="{AZL}" stroke-opacity=".3"/></g>
<rect x="140" y="32" width="122" height="122" rx="9" fill="#13254f" stroke="{AZL}" stroke-opacity=".6"/>
<rect x="140" y="32" width="122" height="20" rx="9" fill="{AZ}"/><rect x="140" y="44" width="122" height="8" fill="{AZ}"/>
<rect x="150" y="39" width="48" height="5" rx="2.5" fill="#ffffff" fill-opacity=".85"/>
{rows}{bars}
<circle cx="262" cy="140" r="18" fill="{NAVY}" stroke="{GOLD}" stroke-width="1.6"/>
<circle cx="262" cy="140" r="13" fill="{GOLD}" fill-opacity=".16" stroke="{GOLD}" stroke-opacity=".6" stroke-dasharray="2 2"/>
<path d="M255 140 l5 5 l10 -11" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
{tags}<path d="M106 57 C 122 57, 126 70, 140 70" fill="none" stroke="{GOLD}" stroke-opacity=".6" stroke-dasharray="3 3"/>
<path d="M106 107 C 122 107, 126 96, 140 96" fill="none" stroke="{GOLD}" stroke-opacity=".6" stroke-dasharray="3 3"/>''')


def an_screen():
    """«پایش کل بازار»: every symbol as a tile, run through a filter; the
    few that pass come out gold."""
    rnd = random.Random(83)
    tiles = ""
    for row in range(6):
        for col in range(10):
            x, y = 22 + col * 20, 22 + row * 21
            r = rnd.random()
            fill, op = ((GOLD, .95) if r > .93 else (AZ, .75) if r > .72 else ("#ffffff", .1))
            tiles += f'<rect x="{x}" y="{y}" width="15" height="15" rx="3" fill="{fill}" fill-opacity="{op}"/>'
    funnel = (f'<path d="M232 34 h76 l-28 40 v40 l-20 12 v-52 z" fill="#ffffff" fill-opacity=".1" stroke="{AZL}" stroke-width="1.6" stroke-linejoin="round"/>'
              f'<path d="M240 42 h60" stroke="{AZL}" stroke-opacity=".6"/>'
              f'<path d="M222 70 h10 M222 92 h10" stroke="{AZL}" stroke-opacity=".45" stroke-dasharray="2 3"/>')
    drops = "".join(f'<rect x="{256 + dx}" y="{134 + dy}" width="12" height="12" rx="3" fill="{GOLD}"/>'
                    for dx, dy in [(-14, 4), (2, 10), (18, 2)])
    return frame(tiles + funnel + drops +
                 f'<path d="M270 128 v4" stroke="{GOLD}" stroke-width="2" stroke-linecap="round"/>',
                 "#0d1a3e", "#1b3d7d")


def an_technical():
    """«تکنیکال یک نماد»: candles with what a hand draws on them -- a
    trend line, the supports and resistances, Fibonacci's levels -- and the
    pencil drawing them."""
    pts = series(30, 61, bias=.28)
    body, closes = candles(pts, 20, 300, 146, 34, op_up=.9, op_dn=.85)
    ys = [y for _, y in closes]
    top, bot = min(ys), max(ys)
    fib = "".join(f'<line x1="20" y1="{bot - (bot - top) * f:.1f}" x2="300" y2="{bot - (bot - top) * f:.1f}" '
                  f'stroke="{AZL}" stroke-opacity=".45" stroke-dasharray="3 4"/>' for f in (.382, .5, .618))
    lo_i = max(range(0, 10), key=lambda i: ys[i])      # the deepest early close (largest y)
    lo_j = max(range(14, 24), key=lambda i: ys[i])
    (x0, y0), (x1, y1) = closes[lo_i], closes[lo_j]
    slope = (y1 - y0) / (x1 - x0)
    tx = 292
    trend = (f'<line x1="{x0:.1f}" y1="{y0 + 6:.1f}" x2="{tx}" y2="{y0 + 6 + slope * (tx - x0):.1f}" '
             f'stroke="{GOLD}" stroke-width="2.2" stroke-linecap="round"/>'
             f'<circle cx="{x0:.1f}" cy="{y0 + 6:.1f}" r="3.5" fill="{GOLD}"/><circle cx="{x1:.1f}" cy="{y1 + 6:.1f}" r="3.5" fill="{GOLD}"/>')
    levels = (f'<line x1="20" y1="{top - 6:.1f}" x2="300" y2="{top - 6:.1f}" stroke="{DN}" stroke-width="1.6"/>'
              f'<line x1="20" y1="{bot + 8:.1f}" x2="300" y2="{bot + 8:.1f}" stroke="{UP}" stroke-width="1.6"/>')
    ex, ey = tx, y0 + 6 + slope * (tx - x0)
    pencil = (f'<g transform="translate({ex:.1f},{ey:.1f}) rotate(-35)">'
              f'<path d="M0 0 l8 -4 h34 v8 h-34 z" fill="{GOLD}" stroke="#a8761c" stroke-width=".8"/>'
              f'<path d="M0 0 l8 -4 v8 z" fill="#fde68a"/><rect x="42" y="-4" width="8" height="8" rx="1.5" fill="#e9eef7"/></g>')
    return frame(fib + levels + body + trend + pencil, "#0b1838", "#16336b")


def an_smartmoney():
    """«پویشگر ورود پول»: a scanner's sweep over a price that has made its
    floor, and the large buy found at the bottom."""
    cx, cy = 168, 84
    rings = "".join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{AZL}" stroke-opacity="{o}"/>'
                    for r, o in ((26, .35), (52, .25), (78, .16)))
    cross = (f'<line x1="{cx - 84}" y1="{cy}" x2="{cx + 84}" y2="{cy}" stroke="{AZL}" stroke-opacity=".18"/>'
             f'<line x1="{cx}" y1="{cy - 84}" x2="{cx}" y2="{cy + 84}" stroke="{AZL}" stroke-opacity=".18"/>')
    a0, a1 = math.radians(-70), math.radians(-20)
    sweep = (f'<path d="M{cx} {cy} L{cx + 78 * math.cos(a0):.1f} {cy + 78 * math.sin(a0):.1f} '
             f'A78 78 0 0 1 {cx + 78 * math.cos(a1):.1f} {cy + 78 * math.sin(a1):.1f} Z" fill="url(#sw)"/>')
    price = "20,34 46,42 70,58 92,76 112,96 130,110 148,118 166,121 182,116 200,102 222,88 246,78 272,62 300,50"
    bx, by = 166, 121
    vols = "".join(f'<rect x="{x}" y="{150 - h}" width="9" height="{h}" rx="1.5" fill="{AZL}" fill-opacity=".35"/>'
                   for x, h in [(108, 7), (124, 9), (140, 8), (178, 6), (194, 10)])
    vols += f'<rect x="{bx - 5}" y="{150 - 22}" width="10" height="22" rx="1.5" fill="{UP}"/>'
    return frame(f'''{rings}{cross}{sweep}{vols}
<polyline points="{price}" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linejoin="round"/>
<circle cx="{bx}" cy="{by}" r="20" fill="none" stroke="{GOLD}" stroke-opacity=".3"/>
<circle cx="{bx}" cy="{by}" r="12" fill="none" stroke="{GOLD}" stroke-opacity=".6"/>
<circle cx="{bx}" cy="{by}" r="5.5" fill="{GOLD}" stroke="#ffffff" stroke-width="1.5"/>''',
                 defs=f'<radialGradient id="sw" cx="{cx}" cy="{cy}" r="78" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".04"/><stop offset="1" stop-color="{GOLD}" stop-opacity=".42"/></radialGradient>')


def an_gold():
    """«صندوق‌های طلا»: a stack of bullion, a coin, and the fund's rise."""
    def bar(x, y):
        return (f'<path d="M{x} {y} h44 l-7 -16 h-30 z" fill="{GOLD}" stroke="#a8761c" stroke-width="1"/>'
                f'<path d="M{x + 9} {y - 13} h26" stroke="#fff4cc" stroke-opacity=".8" stroke-width="1.4"/>')
    stack = "".join(bar(x, y) for x, y in [(28, 152), (74, 152), (120, 152), (51, 136), (97, 136), (74, 120)])
    coin = (f'<circle cx="226" cy="58" r="30" fill="{GOLD}" stroke="#a8761c" stroke-width="1.4"/>'
            f'<circle cx="226" cy="58" r="22" fill="none" stroke="#fff4cc" stroke-opacity=".85" stroke-width="1.4"/>'
            f'<path d="M214 66 l7 -8 l6 5 l10 -13" fill="none" stroke="#a8761c" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    rise = "158,140 184,132 204,136 230,118 252,112 274,94 298,80"
    return frame(f'''<circle cx="226" cy="58" r="46" fill="url(#gh)"/>{coin}
<polyline points="{rise}" fill="none" stroke="{GOLD}" stroke-width="6" stroke-opacity=".25" stroke-linejoin="round"/>
<polyline points="{rise}" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linejoin="round"/>
<path d="M290 76 l10 3 l-5 9" fill="none" stroke="{GOLD}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
{stack}''', "#0c1838", "#18366f",
                 defs=f'<radialGradient id="gh" cx="226" cy="58" r="46" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{GOLD}" stop-opacity=".35"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>')


def an_intel():
    """«هوش بازار»: the day's news sheet, read for what moves gold, oil and
    the dollar."""
    lines = "".join(f'<rect x="38" y="{y}" width="{w}" height="4.5" rx="2.25" fill="#9fb0cc" fill-opacity=".6"/>'
                    for y, w in [(98, 96), (108, 88), (118, 98), (128, 70), (138, 90)])
    sheet = (f'<rect x="26" y="24" width="122" height="130" rx="9" fill="#e9eef7"/>'
             f'<rect x="26" y="24" width="122" height="130" rx="9" fill="none" stroke="{AZL}" stroke-opacity=".5"/>'
             f'<rect x="38" y="34" width="70" height="8" rx="4" fill="{NAVY}" fill-opacity=".85"/>'
             f'<rect x="114" y="34" width="22" height="8" rx="4" fill="{DN}" fill-opacity=".8"/>'
             f'<rect x="38" y="50" width="98" height="38" rx="5" fill="{AZ}" fill-opacity=".85"/>'
             f'<polyline points="44,80 58,72 70,76 84,62 98,66 112,56 130,58" fill="none" stroke="#ffffff" stroke-width="2" stroke-linejoin="round"/>'
             + lines.replace("#9fb0cc", NAVY).replace('fill-opacity=".6"', 'fill-opacity=".35"'))
    coin = (f'<circle cx="250" cy="36" r="17" fill="{GOLD}" stroke="#a8761c" stroke-width="1.2"/>'
            f'<circle cx="250" cy="36" r="11.5" fill="none" stroke="#fff4cc" stroke-opacity=".8"/>')
    drop = (f'<path d="M276 70 C 268 82, 262 88, 262 95 a14 14 0 0 0 28 0 C 290 88, 284 82, 276 70 z" fill="#1a1f2e" stroke="{AZL}" stroke-opacity=".7"/>'
            f'<ellipse cx="271" cy="92" rx="3" ry="5" fill="#ffffff" fill-opacity=".35"/>')
    dollar = (f'<circle cx="250" cy="134" r="17" fill="{UP}" fill-opacity=".18" stroke="{UP}" stroke-width="1.5"/>'
              f'<text x="250" y="140" text-anchor="middle" font-size="17" font-weight="700" fill="{UP}" font-family="Segoe UI, sans-serif">$</text>')
    links = "".join(f'<path d="M148 {y0} C 190 {y0}, 200 {y1}, {x1} {y1}" fill="none" stroke="{GOLD}" stroke-opacity=".65" stroke-dasharray="3 3"/>'
                    for y0, x1, y1 in [(56, 232, 36), (92, 260, 92), (128, 232, 134)])
    return frame(links + sheet + coin + drop + dollar, "#0b1838", "#16336b")


PICTURES = {
    "banner.svg": lambda: banner(True),
    "band.svg": lambda: banner(False),
    "statements.svg": statements,
    "lookup.svg": lookup,
    "ranking.svg": ranking,
    "funds.svg": funds,
    "home.svg": home_banner,
    "home-today.svg": home_today,
    "home-assets.svg": home_assets,
    "home-market.svg": home_market,
    "home-codal.svg": home_codal,
    "home-stocks.svg": home_stocks,
    "home-live.svg": home_live,
    "home-analysis.svg": home_analysis,
    "home-guide.svg": home_guide,
    "an-banner.svg": lambda: an_banner(True),
    "an-band.svg": lambda: an_banner(False),
    "an-regime.svg": an_regime,
    "an-indices.svg": an_indices,
    "an-sectors.svg": an_sectors,
    "an-flow.svg": an_flow,
    "an-codal.svg": an_codal,
    "an-screen.svg": an_screen,
    "an-technical.svg": an_technical,
    "an-smartmoney.svg": an_smartmoney,
    "an-gold.svg": an_gold,
    "an-intel.svg": an_intel,
}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, draw in PICTURES.items():
        with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(draw())
        print("wrote", os.path.join("static", "img", "hub", name))


if __name__ == "__main__":
    main()
