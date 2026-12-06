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


PICTURES = {
    "banner.svg": lambda: banner(True),
    "band.svg": lambda: banner(False),
    "statements.svg": statements,
    "lookup.svg": lookup,
    "ranking.svg": ranking,
    "funds.svg": funds,
}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, draw in PICTURES.items():
        with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(draw())
        print("wrote", os.path.join("static", "img", "hub", name))


if __name__ == "__main__":
    main()
