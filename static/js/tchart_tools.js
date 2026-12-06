// The drawing tools of the full technical chart (/chart), and their catalogue.
//
// KLineChart ships 16 tools (lines, channels, Fibonacci retracement, notes);
// the owner asked for every tool the charting sites offer (2026-12-06), so the
// rest are drawn here as KLineChart overlays. Each `createPointFigures` turns
// the points the reader clicked into lines, polygons, arcs and text. Colours
// come from the overlay's own styles (line / polygon / text / circle / arc),
// so the selection bar's colour and width apply to every tool alike; only
// meaning-carrying colours (a long position's profit and loss boxes) are fixed.
//
// Labels drawn on the canvas are Persian with Latin digits: the bundled
// Vazirmatn FD draws those digits as Persian. A Persian label is wrapped in an
// RTL isolate (U+2067..U+2069), or the canvas's LTR bidi moves its numbers.

export const FONT = "Vazirmatn FD";
const RLI = "⁧", PDI = "⁩";
export const rtl = s => RLI + s + PDI;
export const fmtPrice = v => (v == null || !isFinite(v)) ? "—"
  : Math.round(v).toLocaleString("en-US");
const fmtPct = v => (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(2) + "%";

const PHI = (1 + Math.sqrt(5)) / 2;

// A point far along the ray p -> q: the canvas clips it at the pane's edge.
function far(p, q, reach = 6000) {
  const dx = q.x - p.x, dy = q.y - p.y;
  const len = Math.hypot(dx, dy) || 1;
  return { x: p.x + dx / len * reach, y: p.y + dy / len * reach };
}

function mid(p, q) { return { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }; }

// The data index of a drawing's point, whether the library filled it in or not.
function indexOf(chart, point) {
  if (point && Number.isFinite(point.dataIndex)) return point.dataIndex;
  const list = chart.getDataList();
  if (!list.length || !point) return 0;
  let lo = 0, hi = list.length - 1;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (list[m].timestamp < point.timestamp) lo = m + 1; else hi = m;
  }
  return lo;
}

const label = (x, y, text, extra = {}) => ({
  type: "text", ignoreEvent: true,
  attrs: { x, y, text: rtl(text), align: extra.align || "left", baseline: extra.baseline || "bottom" },
  styles: extra.styles,
});

function arrowHead(p, q, size = 10) {
  const a = Math.atan2(q.y - p.y, q.x - p.x);
  return [
    { x: q.x, y: q.y },
    { x: q.x - size * Math.cos(a - Math.PI / 7), y: q.y - size * Math.sin(a - Math.PI / 7) },
    { x: q.x - size * Math.cos(a + Math.PI / 7), y: q.y - size * Math.sin(a + Math.PI / 7) },
  ];
}

// A polyline through the clicked points with a letter (or number) at each.
function waveFigures(coordinates, names, above) {
  const figs = [];
  if (coordinates.length > 1) figs.push({ type: "line", attrs: { coordinates } });
  coordinates.forEach((c, i) => {
    if (!names[i]) return;
    const up = above ? above(i, coordinates) : (i % 2 === 1);
    figs.push({ type: "text", ignoreEvent: true,
      attrs: { x: c.x, y: up ? c.y - 6 : c.y + 6, text: names[i], align: "center", baseline: up ? "bottom" : "top" },
      styles: { size: 12, weight: 700 } });
  });
  return figs;
}

const ratio = (a, b) => (b === 0 ? null : Math.abs(a / b));

const OVERLAYS = [
  // ---------------- lines ----------------
  {
    name: "arrow", totalStep: 3,
    createPointFigures: ({ coordinates }) => coordinates.length < 2 ? [] : [
      { type: "line", attrs: { coordinates } },
      { type: "polygon", attrs: { coordinates: arrowHead(coordinates[0], coordinates[1]) }, styles: { style: "fill" } },
    ],
  },
  {
    name: "crossLine", totalStep: 2,
    createPointFigures: ({ coordinates, bounding }) => [
      { type: "line", attrs: [
        { coordinates: [{ x: 0, y: coordinates[0].y }, { x: bounding.width, y: coordinates[0].y }] },
        { coordinates: [{ x: coordinates[0].x, y: 0 }, { x: coordinates[0].x, y: bounding.height }] },
      ] },
    ],
  },
  {
    // A trend line that states its own move: price change, percent and bars.
    name: "infoLine", totalStep: 3,
    createPointFigures: ({ chart, overlay, coordinates }) => {
      if (coordinates.length < 2) return [];
      const [a, b] = overlay.points;
      const bars = indexOf(chart, b) - indexOf(chart, a);
      const change = b.value - a.value;
      return [
        { type: "line", attrs: { coordinates } },
        label(coordinates[1].x + 6, coordinates[1].y,
          fmtPrice(change) + " (" + fmtPct(change / a.value * 100) + ") · " + bars + " جلسه", { baseline: "middle" }),
      ];
    },
  },

  // ---------------- channels ----------------
  {
    // Linear regression of closes between the two clicked bars, with bands at
    // two standard deviations of the residuals.
    name: "regressionChannel", totalStep: 3,
    createPointFigures: ({ chart, overlay, coordinates, xAxis, yAxis }) => {
      if (coordinates.length < 2) return [];
      let i0 = indexOf(chart, overlay.points[0]), i1 = indexOf(chart, overlay.points[1]);
      if (i1 < i0) [i0, i1] = [i1, i0];
      const list = chart.getDataList();
      const xs = [], ys = [];
      for (let i = Math.max(0, i0); i <= Math.min(list.length - 1, i1); i++) { xs.push(i); ys.push(list[i].close); }
      if (xs.length < 3) return [{ type: "line", attrs: { coordinates } }];
      const n = xs.length, mx = xs.reduce((s, v) => s + v, 0) / n, my = ys.reduce((s, v) => s + v, 0) / n;
      let sxy = 0, sxx = 0;
      xs.forEach((x, k) => { sxy += (x - mx) * (ys[k] - my); sxx += (x - mx) ** 2; });
      const slope = sxx ? sxy / sxx : 0, icpt = my - slope * mx;
      const sd = Math.sqrt(ys.reduce((s, y, k) => s + (y - (icpt + slope * xs[k])) ** 2, 0) / n);
      const at = (i, off) => ({ x: xAxis.convertToPixel(i), y: yAxis.convertToPixel(icpt + slope * i + off) });
      const a = xs[0], b = xs[n - 1];
      return [
        { type: "line", attrs: { coordinates: [at(a, 0), at(b, 0)] } },
        { type: "line", attrs: [
          { coordinates: [at(a, 2 * sd), at(b, 2 * sd)] },
          { coordinates: [at(a, -2 * sd), at(b, -2 * sd)] },
        ], styles: { style: "dashed" } },
        { type: "polygon", ignoreEvent: true, attrs: { coordinates: [at(a, 2 * sd), at(b, 2 * sd), at(b, -2 * sd), at(a, -2 * sd)] },
          styles: { style: "fill" } },
      ];
    },
  },
  {
    // Andrews' pitchfork: a median line from the handle through the middle of
    // the next two pivots, and parallels through those pivots.
    name: "pitchfork", totalStep: 4,
    createPointFigures: ({ coordinates }) => {
      if (coordinates.length < 2) return [];
      if (coordinates.length < 3) return [{ type: "line", attrs: { coordinates } }];
      const [p0, p1, p2] = coordinates;
      const m = mid(p1, p2), dx = m.x - p0.x, dy = m.y - p0.y;
      return [
        { type: "line", attrs: [
          { coordinates: [p0, far(p0, m)] },
          { coordinates: [p1, far(p1, { x: p1.x + dx, y: p1.y + dy })] },
          { coordinates: [p2, far(p2, { x: p2.x + dx, y: p2.y + dy })] },
          { coordinates: [p1, p2] },
        ] },
      ];
    },
  },

  // ---------------- Fibonacci ----------------
  {
    // Trend-based extension: the move A->B projected from C.
    name: "fibExtension", totalStep: 4,
    createPointFigures: ({ overlay, coordinates, bounding, yAxis }) => {
      if (coordinates.length < 2) return [];
      const figs = [{ type: "line", attrs: { coordinates }, styles: { style: "dashed" } }];
      if (coordinates.length < 3) return figs;
      const [a, b, c] = overlay.points;
      const move = b.value - a.value;
      const lines = [], texts = [];
      [0, 0.382, 0.618, 1, 1.272, 1.618, 2, 2.618].forEach(r => {
        const v = c.value + move * r, y = yAxis.convertToPixel(v);
        lines.push({ coordinates: [{ x: coordinates[2].x, y }, { x: bounding.width, y }] });
        texts.push({ x: coordinates[2].x, y, text: r.toFixed(3).replace(/0+$/, "").replace(/\.$/, "") + " (" + fmtPrice(v) + ")", baseline: "bottom" });
      });
      figs.push({ type: "line", attrs: lines }, { type: "text", ignoreEvent: true, attrs: texts });
      return figs;
    },
  },
  {
    // Speed-resistance fan: rays from the start through fractions of the move.
    name: "fibFan", totalStep: 3,
    createPointFigures: ({ coordinates }) => {
      if (coordinates.length < 2) return [];
      const [p, q] = coordinates, dy = q.y - p.y;
      const rays = [], texts = [];
      [0.236, 0.382, 0.5, 0.618, 0.786, 1].forEach(r => {
        const t = { x: q.x, y: p.y + dy * r };
        rays.push({ coordinates: [p, far(p, t)] });
        texts.push({ x: q.x + 4, y: t.y, text: String(r), baseline: "middle" });
      });
      return [{ type: "line", attrs: rays }, { type: "text", ignoreEvent: true, attrs: texts },
        { type: "line", attrs: { coordinates: [p, q] }, styles: { style: "dashed" } }];
    },
  },
  {
    name: "fibCircles", totalStep: 3,
    createPointFigures: ({ coordinates }) => {
      if (coordinates.length < 2) return [];
      const [c, p] = coordinates, r0 = Math.hypot(p.x - c.x, p.y - c.y);
      return [
        { type: "circle", attrs: [0.382, 0.618, 1, 1.618, 2.618].map(r => ({ x: c.x, y: c.y, r: r0 * r })),
          styles: { style: "stroke" } },
        { type: "line", attrs: { coordinates }, styles: { style: "dashed" } },
      ];
    },
  },
  {
    // The golden spiral: its radius grows by phi each quarter turn.
    name: "fibSpiral", totalStep: 3,
    createPointFigures: ({ coordinates }) => {
      if (coordinates.length < 2) return [];
      const [c, p] = coordinates, R = Math.hypot(p.x - c.x, p.y - c.y);
      const base = Math.atan2(p.y - c.y, p.x - c.x), path = [];
      for (let th = -6 * Math.PI; th <= 2.5 * Math.PI; th += Math.PI / 36) {
        const r = R * Math.pow(PHI, th / (Math.PI / 2));
        path.push({ x: c.x + r * Math.cos(base + th), y: c.y + r * Math.sin(base + th) });
      }
      return [{ type: "line", attrs: { coordinates: path } }, { type: "line", attrs: { coordinates }, styles: { style: "dashed" } }];
    },
  },
  {
    // Vertical lines at Fibonacci counts of bars from the start.
    name: "fibTimeZones", totalStep: 2,
    createPointFigures: ({ chart, overlay, bounding, xAxis }) => {
      const i0 = indexOf(chart, overlay.points[0]);
      const lines = [], texts = [];
      [0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233].forEach(n => {
        const x = xAxis.convertToPixel(i0 + n);
        lines.push({ coordinates: [{ x, y: 0 }, { x, y: bounding.height }] });
        texts.push({ x: x + 3, y: 14, text: String(n), baseline: "bottom" });
      });
      return [{ type: "line", attrs: lines }, { type: "text", ignoreEvent: true, attrs: texts }];
    },
  },

  // ---------------- Gann ----------------
  {
    name: "gannBox", totalStep: 3,
    createPointFigures: ({ coordinates }) => {
      if (coordinates.length < 2) return [];
      const [a, b] = coordinates, w = b.x - a.x, h = b.y - a.y;
      const grid = [];
      [0, 0.25, 0.382, 0.5, 0.618, 0.75, 1].forEach(r => {
        grid.push({ coordinates: [{ x: a.x + w * r, y: a.y }, { x: a.x + w * r, y: b.y }] });
        grid.push({ coordinates: [{ x: a.x, y: a.y + h * r }, { x: b.x, y: a.y + h * r }] });
      });
      return [
        { type: "polygon", ignoreEvent: true, attrs: { coordinates: [a, { x: b.x, y: a.y }, b, { x: a.x, y: b.y }] }, styles: { style: "fill" } },
        { type: "line", attrs: grid, styles: { style: "dashed" } },
        { type: "line", attrs: [{ coordinates: [a, b] }, { coordinates: [{ x: a.x, y: b.y }, { x: b.x, y: a.y }] }] },
      ];
    },
  },
  {
    // Gann fan: the clicked move is 1x1; the other angles are its multiples.
    name: "gannFan", totalStep: 3,
    createPointFigures: ({ coordinates }) => {
      if (coordinates.length < 2) return [];
      const [p, q] = coordinates, dx = q.x - p.x, dy = q.y - p.y;
      const rays = [], texts = [];
      // t x s: t units of time for s units of price, 1x1 being the click.
      [[1, 8], [1, 4], [1, 3], [1, 2], [1, 1], [2, 1], [3, 1], [4, 1], [8, 1]].forEach(([t, s]) => {
        const e = { x: p.x + dx, y: p.y + dy * s / t };
        rays.push({ coordinates: [p, far(p, e)] });
        texts.push({ x: e.x + 3, y: e.y, text: t + "x" + s, baseline: "middle" });
      });
      return [{ type: "line", attrs: rays }, { type: "text", ignoreEvent: true, attrs: texts }];
    },
  },

  // ---------------- patterns and waves ----------------
  {
    name: "xabcd", totalStep: 6,
    createPointFigures: ({ overlay, coordinates }) => {
      const figs = waveFigures(coordinates, ["X", "A", "B", "C", "D"]);
      const v = overlay.points.map(p => p.value), c = coordinates;
      if (c.length >= 3) {
        figs.push({ type: "polygon", ignoreEvent: true, attrs: { coordinates: [c[0], c[1], c[2]] }, styles: { style: "fill" } });
        figs.push({ type: "line", attrs: { coordinates: [c[0], c[2]] }, styles: { style: "dashed" } });
        const r = ratio(v[2] - v[1], v[1] - v[0]);
        if (r != null) figs.push(label((c[0].x + c[2].x) / 2, (c[0].y + c[2].y) / 2, r.toFixed(3), { align: "center" }));
      }
      if (c.length >= 4) {
        figs.push({ type: "line", attrs: { coordinates: [c[1], c[3]] }, styles: { style: "dashed" } });
        const r = ratio(v[3] - v[2], v[2] - v[1]);
        if (r != null) figs.push(label((c[1].x + c[3].x) / 2, (c[1].y + c[3].y) / 2, r.toFixed(3), { align: "center" }));
      }
      if (c.length >= 5) {
        figs.push({ type: "polygon", ignoreEvent: true, attrs: { coordinates: [c[2], c[3], c[4]] }, styles: { style: "fill" } });
        figs.push({ type: "line", attrs: [{ coordinates: [c[2], c[4]] }, { coordinates: [c[0], c[4]] }], styles: { style: "dashed" } });
        const r1 = ratio(v[4] - v[3], v[3] - v[2]), r2 = ratio(v[4] - v[1], v[1] - v[0]);
        if (r1 != null) figs.push(label((c[2].x + c[4].x) / 2, (c[2].y + c[4].y) / 2, r1.toFixed(3), { align: "center" }));
        if (r2 != null) figs.push(label((c[0].x + c[4].x) / 2, (c[0].y + c[4].y) / 2, r2.toFixed(3), { align: "center" }));
      }
      return figs;
    },
  },
  {
    name: "abcd", totalStep: 5,
    createPointFigures: ({ overlay, coordinates }) => {
      const figs = waveFigures(coordinates, ["A", "B", "C", "D"]);
      const v = overlay.points.map(p => p.value), c = coordinates;
      if (c.length >= 3) {
        figs.push({ type: "line", attrs: { coordinates: [c[0], c[2]] }, styles: { style: "dashed" } });
        const r = ratio(v[2] - v[1], v[1] - v[0]);
        if (r != null) figs.push(label((c[0].x + c[2].x) / 2, (c[0].y + c[2].y) / 2, r.toFixed(3), { align: "center" }));
      }
      if (c.length >= 4) {
        figs.push({ type: "line", attrs: { coordinates: [c[1], c[3]] }, styles: { style: "dashed" } });
        const r = ratio(v[3] - v[2], v[2] - v[1]);
        if (r != null) figs.push(label((c[1].x + c[3].x) / 2, (c[1].y + c[3].y) / 2, r.toFixed(3), { align: "center" }));
      }
      return figs;
    },
  },
  {
    // Seven points: start, left shoulder, trough, head, trough, right shoulder, end.
    name: "headShoulders", totalStep: 8,
    createPointFigures: ({ coordinates }) => {
      const c = coordinates;
      const figs = c.length > 1 ? [{ type: "line", attrs: { coordinates: c } }] : [];
      const names = { 1: "شانه‌ی چپ", 3: "سر", 5: "شانه‌ی راست" };
      c.forEach((p, i) => {
        if (!names[i]) return;
        const up = p.y < (c[i - 1] || p).y;
        figs.push(label(p.x, up ? p.y - 6 : p.y + 6, names[i], { align: "center", baseline: up ? "bottom" : "top" }));
      });
      if (c.length >= 5) {
        const a = c[2], b = c[4];
        figs.push({ type: "line", attrs: { coordinates: [far(b, a), far(a, b)] }, styles: { style: "dashed" } });
        figs.push(label(b.x + 4, b.y + 4, "خط گردن", { baseline: "top" }));
      }
      if (c.length >= 4) figs.push({ type: "polygon", ignoreEvent: true, attrs: { coordinates: c.slice(1, Math.min(c.length, 6)) }, styles: { style: "fill" } });
      return figs;
    },
  },
  {
    // A triangle pattern: four alternating touches; its two sides converge.
    name: "trianglePattern", totalStep: 5,
    createPointFigures: ({ coordinates }) => {
      const c = coordinates;
      const figs = waveFigures(c, ["A", "B", "C", "D"]);
      if (c.length >= 3) figs.push({ type: "line", attrs: { coordinates: [c[0], c[2]] } });
      if (c.length >= 4) {
        figs.push({ type: "line", attrs: { coordinates: [c[1], c[3]] } });
        figs.push({ type: "polygon", ignoreEvent: true, attrs: { coordinates: [c[0], c[1], c[3], c[2]] }, styles: { style: "fill" } });
      }
      return figs;
    },
  },
  {
    name: "impulseWaves", totalStep: 7,
    createPointFigures: ({ coordinates }) => waveFigures(coordinates, ["(0)", "(1)", "(2)", "(3)", "(4)", "(5)"],
      (i, c) => i > 0 && c[i].y < c[i - 1].y),
  },
  {
    name: "correctionWaves", totalStep: 5,
    createPointFigures: ({ coordinates }) => waveFigures(coordinates, ["(0)", "(A)", "(B)", "(C)"],
      (i, c) => i > 0 && c[i].y < c[i - 1].y),
  },
  {
    // A double top or bottom: three points and the line through the middle one.
    name: "doubleTop", totalStep: 4,
    createPointFigures: ({ coordinates }) => {
      const c = coordinates;
      const figs = c.length > 1 ? [{ type: "line", attrs: { coordinates: c } }] : [];
      if (c.length >= 3) {
        figs.push({ type: "line", attrs: { coordinates: [{ x: c[0].x, y: c[1].y }, { x: c[2].x + (c[2].x - c[0].x) * 0.5, y: c[1].y }] },
          styles: { style: "dashed" } });
        const top = c[0].y < c[1].y;
        figs.push(label(c[0].x, top ? c[0].y - 6 : c[0].y + 6, "۱", { align: "center", baseline: top ? "bottom" : "top" }));
        figs.push(label(c[2].x, top ? c[2].y - 6 : c[2].y + 6, "۲", { align: "center", baseline: top ? "bottom" : "top" }));
      }
      return figs;
    },
  },

  // ---------------- shapes ----------------
  {
    name: "rect", totalStep: 3,
    createPointFigures: ({ coordinates }) => coordinates.length < 2 ? [] : [{
      type: "polygon",
      attrs: { coordinates: [coordinates[0], { x: coordinates[1].x, y: coordinates[0].y }, coordinates[1], { x: coordinates[0].x, y: coordinates[1].y }] },
      styles: { style: "stroke_fill" },
    }],
  },
  {
    name: "circle", totalStep: 3,
    createPointFigures: ({ coordinates }) => coordinates.length < 2 ? [] : [{
      type: "circle",
      attrs: { x: coordinates[0].x, y: coordinates[0].y, r: Math.hypot(coordinates[1].x - coordinates[0].x, coordinates[1].y - coordinates[0].y) },
      styles: { style: "stroke_fill" },
    }],
  },
  {
    name: "triangle", totalStep: 4,
    createPointFigures: ({ coordinates }) => coordinates.length < 2 ? [] : [{
      type: coordinates.length < 3 ? "line" : "polygon", attrs: { coordinates }, styles: { style: "stroke_fill" } }],
  },
  {
    name: "parallelogram", totalStep: 4,
    createPointFigures: ({ coordinates }) => {
      const c = coordinates;
      if (c.length < 2) return [];
      if (c.length < 3) return [{ type: "line", attrs: { coordinates: c } }];
      const d = { x: c[0].x + c[2].x - c[1].x, y: c[0].y + c[2].y - c[1].y };
      return [{ type: "polygon", attrs: { coordinates: [c[0], c[1], c[2], d] }, styles: { style: "stroke_fill" } }];
    },
  },

  // ---------------- forecasting and measuring ----------------
  ...["longPosition", "shortPosition"].map(name => ({
    // Entry, then stop, then target: two boxes and the reward-to-risk ratio.
    name, totalStep: 4, needDefaultYAxisFigure: true,
    createPointFigures: ({ overlay, coordinates }) => {
      const c = coordinates;
      if (c.length < 2) return [];
      const [entry, stop, target] = overlay.points;
      const x0 = c[0].x;
      const x1 = Math.max(c[0].x + 120, ...c.map(p => p.x));
      const figs = [];
      const box = (ya, yb, fill) => ({ type: "polygon", ignoreEvent: true,
        attrs: { coordinates: [{ x: x0, y: ya }, { x: x1, y: ya }, { x: x1, y: yb }, { x: x0, y: yb }] },
        styles: { style: "fill", color: fill } });
      figs.push(box(c[0].y, c[1].y, "rgba(229,83,75,0.22)"));
      const risk = Math.abs(entry.value - stop.value);
      figs.push({ type: "line", attrs: { coordinates: [{ x: x0, y: c[0].y }, { x: x1, y: c[0].y }] } });
      figs.push(label(x0 + 4, c[1].y, "حد ضرر " + fmtPrice(stop.value) + " (" + fmtPct((stop.value - entry.value) / entry.value * 100) + ")",
        { baseline: c[1].y > c[0].y ? "top" : "bottom", styles: { color: "#e5534b" } }));
      if (c.length >= 3) {
        figs.push(box(c[0].y, c[2].y, "rgba(34,176,125,0.22)"));
        const reward = Math.abs(target.value - entry.value);
        figs.push(label(x0 + 4, c[2].y, "هدف " + fmtPrice(target.value) + " (" + fmtPct((target.value - entry.value) / entry.value * 100) + ")",
          { baseline: c[2].y < c[0].y ? "bottom" : "top", styles: { color: "#22b07d" } }));
        figs.push(label(x0 + 4, c[0].y - 3, "ورود " + fmtPrice(entry.value) + " · سود به زیان " + (risk ? (reward / risk).toFixed(2) : "—")));
      }
      return figs;
    },
  })),
  {
    // Measure: the box between two points with its change, percent, sessions and days.
    name: "priceRange", totalStep: 3,
    createPointFigures: ({ chart, overlay, coordinates }) => {
      if (coordinates.length < 2) return [];
      const [a, b] = overlay.points, [p, q] = coordinates;
      const change = b.value - a.value;
      const sessions = indexOf(chart, b) - indexOf(chart, a);
      const days = Math.round((b.timestamp - a.timestamp) / 864e5);
      const up = change >= 0;
      return [
        { type: "polygon", ignoreEvent: true, attrs: { coordinates: [p, { x: q.x, y: p.y }, q, { x: p.x, y: q.y }] },
          styles: { style: "fill", color: up ? "rgba(34,176,125,0.16)" : "rgba(229,83,75,0.16)" } },
        { type: "line", attrs: { coordinates: [{ x: (p.x + q.x) / 2, y: p.y }, { x: (p.x + q.x) / 2, y: q.y }] } },
        { type: "polygon", attrs: { coordinates: arrowHead({ x: (p.x + q.x) / 2, y: p.y }, { x: (p.x + q.x) / 2, y: q.y }, 8) }, styles: { style: "fill" } },
        label((p.x + q.x) / 2, Math.min(p.y, q.y) - 4,
          fmtPrice(change) + " (" + fmtPct(change / a.value * 100) + ") · " + sessions + " جلسه · " + days + " روز",
          { align: "center", styles: { color: up ? "#22b07d" : "#e5534b", size: 12, weight: 600 } }),
      ];
    },
  },

  // ---------------- text ----------------
  {
    name: "textLabel", totalStep: 2,
    createPointFigures: ({ overlay, coordinates }) => [{
      type: "text",
      attrs: { x: coordinates[0].x, y: coordinates[0].y, text: rtl(String(overlay.extendData || "متن")), align: "left", baseline: "middle" },
      styles: { size: 13, paddingLeft: 6, paddingRight: 6, paddingTop: 3, paddingBottom: 3, borderRadius: 4,
        backgroundColor: "rgba(47,111,224,0.18)" },
    }],
  },
];

export function registerTools(kc) {
  OVERLAYS.forEach(def => kc.registerOverlay(Object.assign({
    needDefaultPointFigure: true, needDefaultXAxisFigure: true, needDefaultYAxisFigure: true,
  }, def)));
}

// ---- the catalogue the toolbar is built from -------------------------------
// icon: SVG path data on a 24x24 grid, drawn as a stroke.
export const TOOL_GROUPS = [
  { id: "lines", fa: "خطوط", tools: [
    { name: "segment", fa: "خط روند", icon: "M4 19 20 5" },
    { name: "rayLine", fa: "نیم‌خط", icon: "M4 19 22 3" },
    { name: "straightLine", fa: "خط بی‌انتها", icon: "M2 21 22 3" },
    { name: "infoLine", fa: "خط روند با اندازه", icon: "M4 18 18 6M14 4h6v6" },
    { name: "arrow", fa: "پیکان", icon: "M4 20 19 5M12 5h7v7" },
    { name: "horizontalStraightLine", fa: "خط افقی", icon: "M2 12h20" },
    { name: "horizontalRayLine", fa: "نیم‌خط افقی", icon: "M6 12h16M6 10v4" },
    { name: "horizontalSegment", fa: "پاره‌خط افقی", icon: "M5 12h14M5 10v4M19 10v4" },
    { name: "verticalStraightLine", fa: "خط عمودی", icon: "M12 2v20" },
    { name: "verticalRayLine", fa: "نیم‌خط عمودی", icon: "M12 6v16M10 6h4" },
    { name: "verticalSegment", fa: "پاره‌خط عمودی", icon: "M12 5v14M10 5h4M10 19h4" },
    { name: "crossLine", fa: "خط متقاطع", icon: "M2 12h20M12 2v20" },
    { name: "priceLine", fa: "خط قیمت", icon: "M4 14h12M16 11h5v6h-5z" },
  ] },
  { id: "channels", fa: "کانال‌ها", tools: [
    { name: "parallelStraightLine", fa: "کانال موازی", icon: "M3 15 15 3M9 21 21 9" },
    { name: "priceChannelLine", fa: "کانال قیمت", icon: "M3 17 21 7M3 12 21 2M3 22 21 12" },
    { name: "regressionChannel", fa: "کانال رگرسیون", icon: "M3 16 21 8M3 11 21 3M3 21 21 13" },
    { name: "pitchfork", fa: "چنگال اندروز", icon: "M3 12h6M9 12 21 4M9 12h12M9 12l12 8M9 7v10" },
  ] },
  { id: "fib", fa: "فیبوناچی", tools: [
    { name: "fibonacciLine", fa: "فیبوناچی اصلاحی", icon: "M3 4h18M3 9h18M3 13h18M3 20h18" },
    { name: "fibExtension", fa: "فیبوناچی گسترشی", icon: "M3 20 9 8l4 7M13 4h8M13 9h8M13 15h8" },
    { name: "fibFan", fa: "بادبزن فیبوناچی", icon: "M3 21 21 3M3 21 21 9M3 21 21 15" },
    { name: "fibCircles", fa: "دایره‌های فیبوناچی", icon: "M12 12m-3 0a3 3 0 1 0 6 0a3 3 0 1 0-6 0M12 12m-8 0a8 8 0 1 0 16 0a8 8 0 1 0-16 0" },
    { name: "fibSpiral", fa: "مارپیچ فیبوناچی", icon: "M12 12a2 2 0 0 1 2 2 4 4 0 0 1-4 4 6 6 0 0 1-6-6 8 8 0 0 1 8-8 10 10 0 0 1 10 10" },
    { name: "fibTimeZones", fa: "مناطق زمانی فیبوناچی", icon: "M3 3v18M6 3v18M9 3v18M13 3v18M20 3v18" },
  ] },
  { id: "gann", fa: "گن", tools: [
    { name: "gannBox", fa: "جعبه‌ی گن", icon: "M4 4h16v16H4zM4 20 20 4M4 4l16 16M12 4v16M4 12h16" },
    { name: "gannFan", fa: "بادبزن گن", icon: "M3 21 21 3M3 21 21 11M3 21 13 3M3 21 21 17M3 21 7 3" },
  ] },
  { id: "patterns", fa: "الگوها و امواج", tools: [
    { name: "xabcd", fa: "الگوی هارمونیک XABCD", icon: "M2 16 7 6l4 8 5-10 6 14" },
    { name: "abcd", fa: "الگوی ABCD", icon: "M3 18 9 6l5 7 7-10" },
    { name: "headShoulders", fa: "سر و شانه", icon: "M2 18 6 10l3 4 3-9 3 9 3-4 4 8" },
    { name: "trianglePattern", fa: "الگوی مثلث", icon: "M3 4 21 12 3 20M3 4l5 14 5-11 4 8" },
    { name: "doubleTop", fa: "سقف یا کف دوقلو", icon: "M2 20 7 5l5 9 5-9 5 15" },
    { name: "impulseWaves", fa: "امواج الیوت (۱ تا ۵)", icon: "M2 18 6 10l3 4 5-10 3 6 5-6" },
    { name: "correctionWaves", fa: "موج اصلاحی ABC", icon: "M3 5l6 10 5-5 7 10" },
  ] },
  { id: "shapes", fa: "شکل‌ها", tools: [
    { name: "rect", fa: "مستطیل", icon: "M4 6h16v12H4z" },
    { name: "circle", fa: "دایره", icon: "M12 12m-8 0a8 8 0 1 0 16 0a8 8 0 1 0-16 0" },
    { name: "triangle", fa: "مثلث", icon: "M4 19 12 5l8 14z" },
    { name: "parallelogram", fa: "متوازی‌الاضلاع", icon: "M7 6h14l-4 12H3z" },
    { name: "brush", fa: "قلم آزاد", icon: "M4 18c3-6 5 2 8-4s5-2 8-8" },
  ] },
  { id: "measure", fa: "پیش‌بینی و اندازه", tools: [
    { name: "longPosition", fa: "موقعیت خرید", icon: "M4 4h16v8H4zM4 12h16v8H4z" },
    { name: "shortPosition", fa: "موقعیت فروش", icon: "M4 4h16v8H4zM4 12h16v8H4zM12 7v10" },
    { name: "priceRange", fa: "اندازه‌گیری قیمت و زمان", icon: "M5 5h14v14H5zM12 8v8M9 13l3 3 3-3" },
  ] },
  { id: "text", fa: "متن و یادداشت", tools: [
    { name: "textLabel", fa: "متن", icon: "M5 6h14M12 6v13" },
    { name: "simpleAnnotation", fa: "یادداشت", icon: "M5 5h14v10H10l-5 4z" },
    { name: "simpleTag", fa: "برچسب قیمت", icon: "M3 12h10l4-4h4v8h-4l-4-4" },
  ] },
];

// Tools whose text the reader types after placing them.
export const TEXT_TOOLS = new Set(["textLabel", "simpleAnnotation", "simpleTag"]);
