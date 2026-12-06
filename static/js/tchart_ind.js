// The indicators of the full technical chart (/chart), and their catalogue.
//
// KLineChart ships 27 indicators; the ones the Iranian charting sites offer
// beyond those are written here as KLineChart indicators: `calc` turns the
// bars into one value object per bar, and `draw` paints what plain lines
// cannot (the Ichimoku cloud 26 sessions ahead, the ZigZag, the volume
// profile). Formulas are the textbook ones; each says which in a line.

// ---- small series helpers ---------------------------------------------------
const sma = (arr, n) => {
  const out = new Array(arr.length).fill(null);
  let sum = 0, count = 0;
  for (let i = 0; i < arr.length; i++) {
    const v = arr[i];
    if (v == null) { sum = 0; count = 0; continue; }
    sum += v; count++;
    if (count > n) { sum -= arr[i - n]; count = n; }
    if (count === n) out[i] = sum / n;
  }
  return out;
};
const ema = (arr, n) => {
  const out = new Array(arr.length).fill(null), k = 2 / (n + 1);
  let prev = null, seed = [], started = false;
  for (let i = 0; i < arr.length; i++) {
    const v = arr[i];
    if (v == null) continue;
    if (!started) {
      seed.push(v);
      if (seed.length === n) { prev = seed.reduce((s, x) => s + x, 0) / n; out[i] = prev; started = true; }
      continue;
    }
    prev = v * k + prev * (1 - k); out[i] = prev;
  }
  return out;
};
// Wilder's smoothing (RSI, ATR): an EMA with alpha 1/n.
const rma = (arr, n) => {
  const out = new Array(arr.length).fill(null);
  let prev = null, seed = [];
  for (let i = 0; i < arr.length; i++) {
    const v = arr[i];
    if (v == null) continue;
    if (prev == null) {
      seed.push(v);
      if (seed.length === n) { prev = seed.reduce((s, x) => s + x, 0) / n; out[i] = prev; }
      continue;
    }
    prev = (prev * (n - 1) + v) / n; out[i] = prev;
  }
  return out;
};
const wma = (arr, n) => {
  const out = new Array(arr.length).fill(null), denom = n * (n + 1) / 2;
  for (let i = n - 1; i < arr.length; i++) {
    let s = 0, ok = true;
    for (let k = 0; k < n; k++) { const v = arr[i - k]; if (v == null) { ok = false; break; } s += v * (n - k); }
    if (ok) out[i] = s / denom;
  }
  return out;
};
const sumN = (arr, n) => {
  const out = new Array(arr.length).fill(null);
  let s = 0;
  for (let i = 0; i < arr.length; i++) {
    s += arr[i] || 0;
    if (i >= n) s -= arr[i - n] || 0;
    if (i >= n - 1) out[i] = s;
  }
  return out;
};
const highest = (list, i, n, key) => {
  if (i < n - 1) return null;
  let h = -Infinity;
  for (let k = i - n + 1; k <= i; k++) h = Math.max(h, list[k][key]);
  return h;
};
const lowest = (list, i, n, key) => {
  if (i < n - 1) return null;
  let l = Infinity;
  for (let k = i - n + 1; k <= i; k++) l = Math.min(l, list[k][key]);
  return l;
};
const trueRange = list => list.map((b, i) => i === 0 ? b.high - b.low
  : Math.max(b.high - b.low, Math.abs(b.high - list[i - 1].close), Math.abs(b.low - list[i - 1].close)));
const rsiOf = (closes, n) => {
  const up = [null], dn = [null];
  for (let i = 1; i < closes.length; i++) {
    const d = closes[i] - closes[i - 1];
    up.push(Math.max(d, 0)); dn.push(Math.max(-d, 0));
  }
  const au = rma(up, n), ad = rma(dn, n);
  return au.map((u, i) => u == null || ad[i] == null ? null : (ad[i] === 0 ? 100 : 100 - 100 / (1 + u / ad[i])));
};
const stochOf = (vals, n) => vals.map((v, i) => {
  if (v == null || i < n - 1) return null;
  let h = -Infinity, l = Infinity;
  for (let k = i - n + 1; k <= i; k++) { if (vals[k] == null) return null; h = Math.max(h, vals[k]); l = Math.min(l, vals[k]); }
  return h === l ? 50 : (v - l) / (h - l) * 100;
});

const line = (key, title) => ({ key, title: title + ": ", type: "line" });

// The Jalali month of a bar, for monthly pivots.
const MONTH = new Intl.DateTimeFormat("en-u-ca-persian", { year: "numeric", month: "numeric", timeZone: "UTC" });
const monthKey = ts => MONTH.format(new Date(ts));

// Per-indicator state the draw hooks need beyond one value per bar.
const EXTRA = new Map();

const DEFS = [
  // ---------------- moving averages ----------------
  {
    name: "WMA", shortName: "WMA", series: "price", precision: 0, calcParams: [20],
    figures: [line("wma", "WMA")],
    calc: (list, ind) => wma(list.map(b => b.close), ind.calcParams[0]).map(v => ({ wma: v })),
  },
  {
    // Hull: WMA(2*WMA(n/2) - WMA(n), sqrt n).
    name: "HMA", shortName: "HMA", series: "price", precision: 0, calcParams: [20],
    figures: [line("hma", "HMA")],
    calc: (list, ind) => {
      const n = ind.calcParams[0], c = list.map(b => b.close);
      const half = wma(c, Math.max(1, Math.round(n / 2))), full = wma(c, n);
      const diff = half.map((h, i) => h == null || full[i] == null ? null : 2 * h - full[i]);
      return wma(diff, Math.max(1, Math.round(Math.sqrt(n)))).map(v => ({ hma: v }));
    },
  },
  {
    name: "VWMA", shortName: "VWMA", series: "price", precision: 0, calcParams: [20],
    figures: [line("vwma", "VWMA")],
    calc: (list, ind) => {
      const n = ind.calcParams[0];
      const pv = sumN(list.map(b => b.close * b.volume), n), v = sumN(list.map(b => b.volume), n);
      return pv.map((s, i) => ({ vwma: s == null || !v[i] ? null : s / v[i] }));
    },
  },

  // ---------------- trend systems ----------------
  {
    // Ichimoku Kinko Hyo: tenkan (9), kijun (26), senkou A and B plotted 26
    // ahead, chikou the close plotted 26 back. The cloud is drawn ahead of the
    // last bar, as the sites do; it is computed from past prices only.
    name: "ICHIMOKU", shortName: "Ichimoku", series: "price", precision: 0, calcParams: [9, 26, 52],
    figures: [line("tenkan", "Tenkan"), line("kijun", "Kijun"), line("chikou", "Chikou"),
      line("spanA", "Span A"), line("spanB", "Span B")],
    styles: { lines: [
      { color: "#ef8a3a", size: 1.4, style: "solid", smooth: false, dashedValue: [2, 2] },
      { color: "#4f8ff0", size: 1.6, style: "solid", smooth: false, dashedValue: [2, 2] },
      { color: "#b38df0", size: 1.1, style: "solid", smooth: false, dashedValue: [2, 2] },
      { color: "rgba(34,176,125,0.85)", size: 1, style: "solid", smooth: false, dashedValue: [2, 2] },
      { color: "rgba(229,83,75,0.85)", size: 1, style: "solid", smooth: false, dashedValue: [2, 2] },
    ] },
    calc: (list, ind) => {
      const [t, k, s] = ind.calcParams, n = list.length;
      const mid = (i, p) => { const h = highest(list, i, p, "high"), l = lowest(list, i, p, "low"); return h == null ? null : (h + l) / 2; };
      const a = new Array(n + k).fill(null), b = new Array(n + k).fill(null);
      const out = list.map((_, i) => {
        const tenkan = mid(i, t), kijun = mid(i, k), spanB = mid(i, s);
        if (tenkan != null && kijun != null) a[i + k] = (tenkan + kijun) / 2;
        if (spanB != null) b[i + k] = spanB;
        return { tenkan, kijun, chikou: i + k < n ? list[i + k].close : null };
      });
      out.forEach((o, i) => { o.spanA = a[i]; o.spanB = b[i]; });
      EXTRA.set(ind.id, { a, b });
      return out;
    },
    draw: ({ ctx, chart, indicator, xAxis, yAxis }) => {
      const cloud = EXTRA.get(indicator.id);
      if (!cloud) return false;
      const r = chart.getVisibleRange();
      const from = Math.max(0, r.from - 1), to = Math.min(cloud.a.length - 1, r.to + indicator.calcParams[1] + 1);
      const pts = [];
      for (let i = from; i <= to; i++) {
        if (cloud.a[i] == null || cloud.b[i] == null) continue;
        pts.push({ i, x: xAxis.convertToPixel(i), a: yAxis.convertToPixel(cloud.a[i]), b: yAxis.convertToPixel(cloud.b[i]), bull: cloud.a[i] >= cloud.b[i] });
      }
      for (let j = 1; j < pts.length; j++) {
        const p = pts[j - 1], q = pts[j];
        ctx.beginPath();
        ctx.moveTo(p.x, p.a); ctx.lineTo(q.x, q.a); ctx.lineTo(q.x, q.b); ctx.lineTo(p.x, p.b); ctx.closePath();
        ctx.fillStyle = q.bull ? "rgba(34,176,125,0.15)" : "rgba(229,83,75,0.15)";
        ctx.fill();
      }
      // the part ahead of the last bar, which the default line drawing omits
      const last = chart.getDataList().length - 1;
      const ahead = pts.filter(p => p.i >= last);
      [["a", "rgba(34,176,125,0.85)"], ["b", "rgba(229,83,75,0.85)"]].forEach(([key, color]) => {
        if (ahead.length < 2) return;
        ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = 1;
        ahead.forEach((p, j) => j ? ctx.lineTo(p.x, p[key]) : ctx.moveTo(p.x, p[key]));
        ctx.stroke();
      });
      return false;
    },
  },
  {
    // Supertrend: ATR bands around (high+low)/2 that only tighten while the trend holds.
    name: "SUPERTREND", shortName: "Supertrend", series: "price", precision: 0, calcParams: [10, 3],
    figures: [
      { key: "up", title: "صعودی: ", type: "line" },
      { key: "down", title: "نزولی: ", type: "line" },
    ],
    styles: { lines: [
      { color: "#22b07d", size: 1.6, style: "solid", smooth: false, dashedValue: [2, 2] },
      { color: "#e5534b", size: 1.6, style: "solid", smooth: false, dashedValue: [2, 2] },
    ] },
    calc: (list, ind) => {
      const [n, m] = ind.calcParams, atr = rma(trueRange(list), n);
      let upper = null, lower = null, dir = 1;
      return list.map((b, i) => {
        if (atr[i] == null) return {};
        const hl2 = (b.high + b.low) / 2;
        let u = hl2 + m * atr[i], l = hl2 - m * atr[i];
        const prevClose = i ? list[i - 1].close : b.close;
        if (upper != null && !(u < upper || prevClose > upper)) u = upper;
        if (lower != null && !(l > lower || prevClose < lower)) l = lower;
        if (upper != null) {
          if (dir === 1 && b.close < lower) dir = -1;
          else if (dir === -1 && b.close > upper) dir = 1;
        }
        upper = u; lower = l;
        return dir === 1 ? { up: l } : { down: u };
      });
    },
  },
  {
    // Keltner channel: EMA of the close with ATR bands.
    name: "KC", shortName: "Keltner", series: "price", precision: 0, calcParams: [20, 10, 2],
    figures: [line("upper", "بالا"), line("mid", "میانه"), line("lower", "پایین")],
    calc: (list, ind) => {
      const [n, an, m] = ind.calcParams, mid = ema(list.map(b => b.close), n), atr = rma(trueRange(list), an);
      return mid.map((v, i) => v == null || atr[i] == null ? {} : { upper: v + m * atr[i], mid: v, lower: v - m * atr[i] });
    },
  },
  {
    // Donchian channel: the highest high and lowest low of n bars.
    name: "DC", shortName: "Donchian", series: "price", precision: 0, calcParams: [20],
    figures: [line("upper", "سقف"), line("mid", "میانه"), line("lower", "کف")],
    calc: (list, ind) => list.map((_, i) => {
      const h = highest(list, i, ind.calcParams[0], "high"), l = lowest(list, i, ind.calcParams[0], "low");
      return h == null ? {} : { upper: h, mid: (h + l) / 2, lower: l };
    }),
  },
  {
    // ZigZag: a new leg once price reverses the given percent from the last extreme.
    name: "ZIGZAG", shortName: "ZigZag", series: "price", precision: 0, calcParams: [5],
    figures: [{ key: "zz", title: "ZigZag: ", type: "line" }],
    calc: (list, ind) => {
      const pct = ind.calcParams[0] / 100, piv = [];
      if (!list.length) return [];
      let dir = 0, ext = 0;
      for (let i = 1; i < list.length; i++) {
        const b = list[i];
        if (dir >= 0 && b.high > list[ext].high) { if (dir === 0) dir = 1; ext = i; }
        else if (dir <= 0 && b.low < list[ext].low) { if (dir === 0) dir = -1; ext = i; }
        if (dir === 1 && b.low <= list[ext].high * (1 - pct)) { piv.push({ i: ext, v: list[ext].high }); dir = -1; ext = i; }
        else if (dir === -1 && b.high >= list[ext].low * (1 + pct)) { piv.push({ i: ext, v: list[ext].low }); dir = 1; ext = i; }
      }
      const tail = { i: ext, v: dir === 1 ? list[ext].high : list[ext].low, live: true };
      EXTRA.set(ind.id, { piv, tail });
      const out = list.map(() => ({}));
      piv.forEach(p => { out[p.i] = { zz: p.v }; });
      return out;
    },
    draw: ({ ctx, chart, indicator, xAxis, yAxis }) => {
      const z = EXTRA.get(indicator.id);
      if (!z) return true;
      const r = chart.getVisibleRange(), pts = [...z.piv, z.tail];
      ctx.lineWidth = 1.5; ctx.strokeStyle = "#e0b84f";
      for (let j = 1; j < pts.length; j++) {
        const p = pts[j - 1], q = pts[j];
        if (q.i < r.from - 1 || p.i > r.to + 1) continue;
        ctx.setLineDash(q.live ? [5, 4] : []);
        ctx.beginPath();
        ctx.moveTo(xAxis.convertToPixel(p.i), yAxis.convertToPixel(p.v));
        ctx.lineTo(xAxis.convertToPixel(q.i), yAxis.convertToPixel(q.v));
        ctx.stroke();
      }
      ctx.setLineDash([]);
      return true;
    },
  },
  {
    // Classic floor pivots from the previous Jalali month's high, low and close.
    name: "PIVOT", shortName: "Pivot", series: "price", precision: 0, calcParams: [],
    figures: [line("r2", "R2"), line("r1", "R1"), line("p", "P"), line("s1", "S1"), line("s2", "S2")],
    styles: { lines: ["#e5534b", "#e8857f", "#c5cede", "#5fc79b", "#22b07d"].map(color => (
      { color, size: 1, style: "dashed", smooth: false, dashedValue: [4, 3] })) },
    calc: list => {
      let cur = null, prev = null;
      return list.map(b => {
        const key = monthKey(b.timestamp);
        let first = false;
        if (!cur || cur.key !== key) { prev = cur; cur = { key, h: b.high, l: b.low, c: b.close }; first = true; }
        else { cur.h = Math.max(cur.h, b.high); cur.l = Math.min(cur.l, b.low); cur.c = b.close; }
        if (!prev || first) return {};
        const p = (prev.h + prev.l + prev.c) / 3;
        return { p, r1: 2 * p - prev.l, s1: 2 * p - prev.h, r2: p + (prev.h - prev.l), s2: p - (prev.h - prev.l) };
      });
    },
  },

  // ---------------- oscillators ----------------
  {
    // The classic slow stochastic: %K smoothed, %D its average.
    name: "STOCH", shortName: "Stoch", series: "normal", precision: 1, calcParams: [14, 3, 3], minValue: 0, maxValue: 100,
    figures: [line("k", "%K"), line("d", "%D")],
    calc: (list, ind) => {
      const [n, sk, sd] = ind.calcParams;
      const raw = list.map((b, i) => {
        const h = highest(list, i, n, "high"), l = lowest(list, i, n, "low");
        return h == null ? null : (h === l ? 50 : (b.close - l) / (h - l) * 100);
      });
      const k = sma(raw, sk), d = sma(k, sd);
      return k.map((v, i) => ({ k: v, d: d[i] }));
    },
  },
  {
    name: "STOCHRSI", shortName: "StochRSI", series: "normal", precision: 1, calcParams: [14, 14, 3, 3], minValue: 0, maxValue: 100,
    figures: [line("k", "K"), line("d", "D")],
    calc: (list, ind) => {
      const [rn, sn, sk, sd] = ind.calcParams;
      const k = sma(stochOf(rsiOf(list.map(b => b.close), rn), sn), sk), d = sma(k, sd);
      return k.map((v, i) => ({ k: v, d: d[i] }));
    },
  },

  // ---------------- volume and money flow ----------------
  {
    // Money flow index: RSI built on typical price times volume.
    name: "MFI", shortName: "MFI", series: "normal", precision: 1, calcParams: [14], minValue: 0, maxValue: 100,
    figures: [line("mfi", "MFI")],
    calc: (list, ind) => {
      const n = ind.calcParams[0], tp = list.map(b => (b.high + b.low + b.close) / 3);
      const pos = [0], neg = [0];
      for (let i = 1; i < list.length; i++) {
        const f = tp[i] * list[i].volume;
        pos.push(tp[i] > tp[i - 1] ? f : 0); neg.push(tp[i] < tp[i - 1] ? f : 0);
      }
      const sp = sumN(pos, n), sn = sumN(neg, n);
      return sp.map((p, i) => ({ mfi: p == null || i < n ? null : (sn[i] === 0 ? 100 : 100 - 100 / (1 + p / sn[i])) }));
    },
  },
  {
    // Chaikin money flow: where the close sits in the bar's range, volume-weighted.
    name: "CMF", shortName: "CMF", series: "normal", precision: 3, calcParams: [20],
    figures: [{ key: "cmf", title: "CMF: ", type: "bar", baseValue: 0,
      styles: ({ data }) => ({ color: (data.current && data.current.cmf >= 0) ? "rgba(34,176,125,0.75)" : "rgba(229,83,75,0.75)" }) }],
    calc: (list, ind) => {
      const n = ind.calcParams[0];
      const mfv = list.map(b => b.high === b.low ? 0 : ((b.close - b.low) - (b.high - b.close)) / (b.high - b.low) * b.volume);
      const s = sumN(mfv, n), v = sumN(list.map(b => b.volume), n);
      return s.map((x, i) => ({ cmf: x == null || !v[i] ? null : x / v[i] }));
    },
  },
  {
    // Accumulation/distribution line: the running total of Chaikin's money flow volume.
    name: "ADL", shortName: "A/D", series: "normal", precision: 0, calcParams: [],
    figures: [line("adl", "A/D")],
    calc: list => {
      let run = 0;
      return list.map(b => {
        run += b.high === b.low ? 0 : ((b.close - b.low) - (b.high - b.close)) / (b.high - b.low) * b.volume;
        return { adl: run };
      });
    },
  },
  {
    // Volume profile of the bars on screen: volume per price row, spread over
    // each bar's high-low range; the busiest row (point of control) in gold.
    name: "VP", shortName: "پروفایل حجم", series: "price", precision: 0, calcParams: [24],
    figures: [],
    calc: list => list.map(() => ({})),
    draw: ({ ctx, chart, indicator, bounding, yAxis }) => {
      const list = chart.getDataList(), r = chart.getVisibleRange();
      const from = Math.max(0, r.from), to = Math.min(list.length - 1, r.to);
      if (to <= from) return true;
      let lo = Infinity, hi = -Infinity;
      for (let i = from; i <= to; i++) { lo = Math.min(lo, list[i].low); hi = Math.max(hi, list[i].high); }
      const rows = Math.max(6, Math.min(60, Math.round(indicator.calcParams[0] || 24)));
      if (!(hi > lo)) return true;
      const step = (hi - lo) / rows, up = new Array(rows).fill(0), dn = new Array(rows).fill(0);
      for (let i = from; i <= to; i++) {
        const b = list[i], span = Math.max(b.high - b.low, step / 10);
        const r0 = Math.max(0, Math.floor((b.low - lo) / step)), r1 = Math.min(rows - 1, Math.floor((b.high - lo) / step));
        for (let k = r0; k <= r1; k++) {
          const top = lo + (k + 1) * step, bot = lo + k * step;
          const share = (Math.min(top, b.high) - Math.max(bot, b.low)) / span || 1 / (r1 - r0 + 1);
          (b.close >= b.open ? up : dn)[k] += b.volume * Math.max(share, 0);
        }
      }
      const tot = up.map((u, k) => u + dn[k]), max = Math.max(...tot), poc = tot.indexOf(max);
      const width = bounding.width * 0.22;
      for (let k = 0; k < rows; k++) {
        if (!tot[k]) continue;
        const y0 = yAxis.convertToPixel(lo + (k + 1) * step), y1 = yAxis.convertToPixel(lo + k * step);
        const h = Math.max(1, y1 - y0 - 1), wu = up[k] / max * width, wd = dn[k] / max * width;
        const x = bounding.width - wu - wd;
        ctx.fillStyle = k === poc ? "rgba(217,164,65,0.55)" : "rgba(34,176,125,0.28)";
        ctx.fillRect(x, y0, wu, h);
        ctx.fillStyle = k === poc ? "rgba(217,164,65,0.4)" : "rgba(229,83,75,0.28)";
        ctx.fillRect(x + wu, y0, wd, h);
      }
      return true;
    },
  },

  // ---------------- volatility ----------------
  {
    name: "ATR", shortName: "ATR", series: "normal", precision: 0, calcParams: [14],
    figures: [line("atr", "ATR")],
    calc: (list, ind) => rma(trueRange(list), ind.calcParams[0]).map(v => ({ atr: v })),
  },
];

export function registerIndicators(kc) {
  DEFS.forEach(def => kc.registerIndicator(def));
}

// ---- the catalogue the picker is built from ---------------------------------
// onCandle: drawn over the price; otherwise in a pane of its own.
// params: labels for calcParams, in order (an empty list: no settings).
// defaults: what this page starts them with, where it differs from the library.
export const INDICATOR_GROUPS = [
  { id: "ma", fa: "میانگین‌های متحرک", items: [
    { name: "MA", fa: "میانگین متحرک ساده", onCandle: true, params: ["دوره‌ها"], multi: true, defaults: [20, 50] },
    { name: "EMA", fa: "میانگین متحرک نمایی", onCandle: true, params: ["دوره‌ها"], multi: true, defaults: [9, 21] },
    { name: "WMA", fa: "میانگین متحرک وزنی", onCandle: true, params: ["دوره"] },
    { name: "HMA", fa: "میانگین متحرک هال", onCandle: true, params: ["دوره"] },
    { name: "VWMA", fa: "میانگین متحرک وزنی حجم", onCandle: true, params: ["دوره"] },
    { name: "SMA", fa: "میانگین متحرک هموار (SMA چینی)", onCandle: true, params: ["دوره", "وزن"] },
    { name: "BBI", fa: "میانگین چندگانه (BBI)", onCandle: true, params: ["دوره ۱", "دوره ۲", "دوره ۳", "دوره ۴"] },
    { name: "AVP", fa: "میانگین قیمت معامله (AVP)", onCandle: true, params: [] },
  ] },
  { id: "bands", fa: "کانال‌ها و باندها", items: [
    { name: "BOLL", fa: "باندهای بولینگر", onCandle: true, params: ["دوره", "ضریب انحراف معیار"] },
    { name: "KC", fa: "کانال کلتنر", onCandle: true, params: ["دوره‌ی میانگین", "دوره‌ی ATR", "ضریب"] },
    { name: "DC", fa: "کانال دانچیان", onCandle: true, params: ["دوره"] },
  ] },
  { id: "systems", fa: "سیستم‌های روند", items: [
    { name: "ICHIMOKU", fa: "ایچیموکو", onCandle: true, params: ["تنکانسن", "کیجونسن", "سنکو B"] },
    { name: "SAR", fa: "پارابولیک SAR", onCandle: true, params: ["شتاب اولیه", "گام شتاب", "بیشینه‌ی شتاب"] },
    { name: "SUPERTREND", fa: "سوپرترند", onCandle: true, params: ["دوره‌ی ATR", "ضریب"] },
    { name: "ZIGZAG", fa: "زیگزاگ", onCandle: true, params: ["درصد برگشت"] },
    { name: "PIVOT", fa: "نقاط پیوت ماهانه", onCandle: true, params: [] },
  ] },
  { id: "osc", fa: "نوسان‌نماها و مومنتوم", items: [
    { name: "MACD", fa: "مکدی (MACD)", params: ["کوتاه", "بلند", "سیگنال"] },
    { name: "RSI", fa: "شاخص قدرت نسبی (RSI)", params: ["دوره‌ها"], multi: true, defaults: [14] },
    { name: "STOCH", fa: "استوکاستیک", params: ["دوره", "هموارسازی %K", "دوره‌ی %D"] },
    { name: "STOCHRSI", fa: "استوکاستیک RSI", params: ["دوره‌ی RSI", "دوره‌ی استوکاستیک", "%K", "%D"] },
    { name: "KDJ", fa: "استوکاستیک KDJ", params: ["دوره", "K", "D"] },
    { name: "CCI", fa: "شاخص کانال کالا (CCI)", params: ["دوره"], defaults: [20] },
    { name: "WR", fa: "ویلیامز ‎%R", params: ["دوره‌ها"], multi: true, defaults: [14] },
    { name: "MTM", fa: "مومنتوم", params: ["دوره", "میانگین"] },
    { name: "ROC", fa: "نرخ تغییر (ROC)", params: ["دوره", "میانگین"] },
    { name: "AO", fa: "نوسان‌نمای شگفت‌انگیز (AO)", params: ["کوتاه", "بلند"] },
    { name: "TRIX", fa: "تریکس (TRIX)", params: ["دوره", "میانگین"] },
    { name: "BIAS", fa: "انحراف از میانگین (BIAS)", params: ["دوره‌ها"], multi: true },
    { name: "PSY", fa: "خط روانی (PSY)", params: ["دوره", "میانگین"] },
    { name: "BRAR", fa: "شاخص احساسات (BRAR)", params: ["دوره"] },
    { name: "CR", fa: "شاخص انرژی (CR)", params: ["دوره", "م۱", "م۲", "م۳", "م۴"] },
    { name: "DMA", fa: "اختلاف میانگین‌ها (DMA)", params: ["کوتاه", "بلند", "میانگین"] },
  ] },
  { id: "trend", fa: "قدرت روند", items: [
    { name: "DMI", fa: "شاخص جهت‌دار و ADX", params: ["دوره", "دوره‌ی ADX"] },
  ] },
  { id: "volume", fa: "حجم و جریان پول", items: [
    { name: "VOL", fa: "حجم معاملات", params: ["میانگین‌های حجم"], multi: true, defaults: [20] },
    { name: "VP", fa: "پروفایل حجم (بازه‌ی دیده‌شده)", onCandle: true, params: ["تعداد ردیف"] },
    { name: "OBV", fa: "حجم تعادلی (OBV)", params: ["میانگین"] },
    { name: "MFI", fa: "شاخص جریان پول (MFI)", params: ["دوره"] },
    { name: "CMF", fa: "جریان پول چایکین (CMF)", params: ["دوره"] },
    { name: "ADL", fa: "انباشت و توزیع (A/D)", params: [] },
    { name: "PVT", fa: "روند قیمت و حجم (PVT)", params: [] },
    { name: "VR", fa: "نسبت حجم (VR)", params: ["دوره", "میانگین"] },
    { name: "EMV", fa: "سهولت حرکت (EMV)", params: ["دوره", "میانگین"] },
  ] },
  { id: "vol", fa: "نوسان", items: [
    { name: "ATR", fa: "میانگین دامنه‌ی واقعی (ATR)", params: ["دوره"] },
  ] },
];

export const INDICATOR_INDEX = new Map(
  INDICATOR_GROUPS.flatMap(g => g.items.map(item => [item.name, item])));
