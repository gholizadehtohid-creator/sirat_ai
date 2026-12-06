// The full technical chart page (/chart): one symbol, every bar, candles or a
// line, every drawing tool and indicator, and the bot's own layers over it.
// The owner's request of 2026-12-06; the engine is KLineChart
// (static/vendor/klinecharts), the tools and extra indicators are in
// tchart_tools.js and tchart_ind.js, the data in chart_data.py, and the
// reader's drawings and settings are kept on this laptop (chart_store.py).

import { registerTools, TOOL_GROUPS, TEXT_TOOLS, FONT, rtl, fmtPrice } from "./tchart_tools.js";
import { registerIndicators, INDICATOR_GROUPS, INDICATOR_INDEX } from "./tchart_ind.js";

const kc = window.klinecharts;
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---- theme: the panel's own choice, or ?theme= ------------------------------
const params = new URLSearchParams(location.search);
const savedTheme = params.get("theme") || localStorage.getItem("sirat-theme");
if (savedTheme) document.documentElement.setAttribute("data-theme", savedTheme);
const isDark = () => {
  const t = document.documentElement.getAttribute("data-theme");
  return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
};

// ---- dates in the Persian calendar (bars are 00:00 UTC of the session) ------
const JAL = new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-latn", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: "UTC" });
const JAL_MONTH = new Intl.DateTimeFormat("fa-IR-u-ca-persian-nu-latn", { month: "long", timeZone: "UTC" });
const WEEKDAY = new Intl.DateTimeFormat("fa-IR", { weekday: "long", timeZone: "UTC" });
function jparts(ts) {
  const o = {};
  JAL.formatToParts(new Date(ts)).forEach(p => { o[p.type] = p.value; });
  return o;
}
const jdate = ts => { const p = jparts(ts); return p.year + "/" + p.month + "/" + p.day; };
function formatDate({ timestamp, template, type }) {
  const p = jparts(timestamp);
  if (type === "xAxis") {
    if (template === "YYYY") return p.year;
    if (template === "YYYY-MM") return JAL_MONTH.format(new Date(timestamp)) + " " + p.year;
    return p.month + "/" + p.day;
  }
  return p.year + "/" + p.month + "/" + p.day;
}
const tsOf = iso => { const [y, m, d] = String(iso).split("-").map(Number); return Date.UTC(y, m - 1, d); };

// Big volumes the way Persian readers say them.
function bigNum(v) {
  if (v == null || !isFinite(v)) return "—";
  const a = Math.abs(v);
  if (a >= 1e12) return (v / 1e12).toFixed(2) + " هزار میلیارد";
  if (a >= 1e9) return (v / 1e9).toFixed(2) + " میلیارد";
  if (a >= 1e6) return (v / 1e6).toFixed(2) + " میلیون";
  if (a >= 1e3) return (v / 1e3).toFixed(1) + " هزار";
  return String(Math.round(v));
}

// ---- colours ----------------------------------------------------------------
function palette() {
  const css = getComputedStyle(document.documentElement);
  const v = (name, fb) => (css.getPropertyValue(name).trim() || fb);
  const dark = isDark();
  return {
    dark,
    up: dark ? "#22b07d" : "#079455",
    down: dark ? "#e5534b" : "#d92d20",
    text: v("--text-secondary", dark ? "#a7b3c7" : "#475467"),
    muted: v("--text-muted", "#8592a8"),
    grid: v("--grid", dark ? "#1e2940" : "#eaedf2"),
    frame: v("--frame", dark ? "#55698f" : "#8792a6"),
    accent: v("--accent", "#2f6fe0"),
    accentText: v("--accent-text", "#7fb0f5"),
    gold: dark ? "#e0b84f" : "#b7791f",
    surface: v("--surface-1", dark ? "#111a2b" : "#ffffff"),
    draw: dark ? "#c5cede" : "#344054",
  };
}

function chartStyles(c) {
  const tick = { color: c.text, family: FONT, size: 11.5, weight: 400 };
  const crossText = { family: FONT, color: "#fff", backgroundColor: c.accent, borderColor: c.accent };
  return {
    grid: { horizontal: { color: c.grid }, vertical: { color: c.grid } },
    candle: {
      bar: { upColor: c.up, downColor: c.down, noChangeColor: c.muted,
             upBorderColor: c.up, downBorderColor: c.down, noChangeBorderColor: c.muted,
             upWickColor: c.up, downWickColor: c.down, noChangeWickColor: c.muted },
      area: { lineColor: c.accentText, lineSize: 2, smooth: false,
              backgroundColor: settings.type === "line" ? "rgba(0,0,0,0)"
                : [{ offset: 0, color: c.dark ? "rgba(127,176,245,0.02)" : "rgba(37,99,214,0.02)" },
                   { offset: 1, color: c.dark ? "rgba(127,176,245,0.24)" : "rgba(37,99,214,0.18)" }] },
      priceMark: {
        high: { color: c.text, textFamily: FONT }, low: { color: c.text, textFamily: FONT },
        last: { upColor: c.up, downColor: c.down, noChangeColor: c.muted, text: { family: FONT } },
      },
      tooltip: { showRule: "none" },
    },
    indicator: {
      tooltip: { title: { color: c.text, family: FONT, size: 11.5 }, legend: { color: c.text, family: FONT, size: 11.5 } },
      lastValueMark: { show: false },
    },
    xAxis: { axisLine: { color: c.frame }, tickText: tick, tickLine: { color: c.frame } },
    yAxis: { axisLine: { color: c.frame }, tickText: tick, tickLine: { color: c.frame } },
    separator: { color: c.frame, activeBackgroundColor: c.dark ? "rgba(127,176,245,0.15)" : "rgba(37,99,214,0.10)" },
    crosshair: {
      horizontal: { line: { color: c.muted }, text: crossText },
      vertical: { line: { color: c.muted }, text: crossText },
    },
    overlay: {
      line: { color: c.draw, size: 1.4 },
      polygon: { color: c.dark ? "rgba(127,176,245,0.12)" : "rgba(37,99,214,0.10)", borderColor: c.draw, borderSize: 1.2 },
      rect: { color: c.dark ? "rgba(127,176,245,0.12)" : "rgba(37,99,214,0.10)", borderColor: c.draw },
      circle: { color: c.dark ? "rgba(127,176,245,0.10)" : "rgba(37,99,214,0.08)", borderColor: c.draw },
      arc: { color: c.draw },
      text: { color: c.draw, family: FONT, size: 11.5, weight: 500, backgroundColor: "rgba(0,0,0,0)", borderColor: "rgba(0,0,0,0)",
              borderSize: 0, paddingLeft: 2, paddingRight: 2, paddingTop: 1, paddingBottom: 1 },
      point: { color: c.accentText, borderColor: c.dark ? "rgba(127,176,245,0.35)" : "rgba(37,99,214,0.3)",
               activeColor: c.accentText, activeBorderColor: c.dark ? "rgba(127,176,245,0.45)" : "rgba(37,99,214,0.4)" },
    },
  };
}

// ---- the bot's own overlays ---------------------------------------------------
// Where the labels of the horizontal levels go. Each one sits at the price
// axis unless a label placed before it is on the same line of text at the
// current zoom; then it moves left just far enough to clear it. Worked out in
// pixels on every redraw, because two levels 3% apart share a line of text on
// a five-year chart and not on a three-month one.
const LABEL_ROW = 17, LABEL_GAP = 8;
const measure = document.createElement("canvas").getContext("2d");
function labelWidth(text) {
  measure.font = `600 12px "${FONT}"`;
  return measure.measureText(text).width + 8;     // the label's own padding
}
function labelRight(rows, idx, yAxis, right) {
  const placed = [];
  for (let i = 0; i <= idx; i++) {
    const y = yAxis.convertToPixel(rows[i].value), w = labelWidth(rtl(rows[i].label || ""));
    let r = right;
    for (let moved = true; moved;) {
      moved = false;
      placed.forEach(p => {
        if (Math.abs(p.y - y) < LABEL_ROW && r - w < p.r + LABEL_GAP && r + LABEL_GAP > p.l) {
          r = p.l - LABEL_GAP;
          moved = true;
        }
      });
    }
    placed.push({ y, l: r - w, r });
  }
  return placed[idx].r;
}

// A full-width dashed line with its label near the price axis.
kc.registerOverlay({
  name: "botLevel", totalStep: 2, needDefaultPointFigure: false,
  needDefaultXAxisFigure: false, needDefaultYAxisFigure: true,
  createPointFigures: ({ coordinates, bounding, overlay, yAxis }) => {
    const y = coordinates[0].y, e = overlay.extendData || {};
    const right = bounding.width - 12;
    const x = e.rows && yAxis ? labelRight(e.rows, e.idx || 0, yAxis, right) : right;
    return [
      { type: "line", ignoreEvent: true, attrs: { coordinates: [{ x: 0, y }, { x: bounding.width, y }] },
        styles: { style: "dashed", dashedValue: e.dash || [7, 5], color: e.color, size: e.size || 1.2 } },
      { type: "text", ignoreEvent: true,
        attrs: { x, y: y - 3, text: rtl(e.label || ""), align: "right", baseline: "bottom" },
        styles: { color: e.color, size: 12, family: FONT, weight: 600, backgroundColor: e.bg,
                  borderRadius: 3, paddingLeft: 4, paddingRight: 4, paddingTop: 1, paddingBottom: 1 } },
    ];
  },
});
// The last swing with the bot's own Fibonacci ratios of it.
kc.registerOverlay({
  name: "botFib", totalStep: 3, needDefaultPointFigure: false,
  needDefaultXAxisFigure: false, needDefaultYAxisFigure: false,
  createPointFigures: ({ coordinates, bounding, overlay, yAxis }) => {
    if (coordinates.length < 2) return [];
    const e = overlay.extendData || {}, x0 = Math.min(coordinates[0].x, coordinates[1].x);
    const lines = [], texts = [], ext = [];
    let lastY = -Infinity;
    Object.entries(e.levels || {}).filter(([, v]) => v != null)
      .map(([key, value]) => ({ key, value, y: yAxis.convertToPixel(value) }))
      .sort((a, b) => a.y - b.y)
      .forEach(({ key, value, y }) => {
        (key.startsWith("ext_") ? ext : lines).push({ coordinates: [{ x: x0, y }, { x: bounding.width, y }] });
        // to the left of the swing, clear of the labels at the price axis;
        // a label that would sit on the one above it is left out, its line stays
        if (y - lastY < 12) return;
        lastY = y;
        texts.push({ x: x0 - 6, y, text: key.replace(/^(retr|ext)_/, "") + " · " + fmtPrice(value), align: "right", baseline: "middle" });
      });
    return [
      { type: "line", ignoreEvent: true, attrs: { coordinates }, styles: { style: "dashed", color: e.color, size: 1.2 } },
      { type: "line", ignoreEvent: true, attrs: lines, styles: { style: "solid", color: e.color, size: 1 } },
      { type: "line", ignoreEvent: true, attrs: ext, styles: { style: "dashed", dashedValue: [3, 4], color: e.color, size: 1 } },
      { type: "text", ignoreEvent: true, attrs: texts, styles: { color: e.color, size: 11, family: FONT } },
      { type: "text", ignoreEvent: true,
        attrs: { x: coordinates[0].x, y: coordinates[0].y + (coordinates[0].y > coordinates[1].y ? 10 : -10),
                 text: rtl("آغاز موج آخر ربات"), align: "center", baseline: coordinates[0].y > coordinates[1].y ? "top" : "bottom" },
        styles: { color: e.color, size: 11.5, family: FONT, weight: 600 } },
    ];
  },
});
// An automatic trend line, from its first anchor out past the last bar.
kc.registerOverlay({
  name: "botTrend", totalStep: 3, needDefaultPointFigure: false,
  needDefaultXAxisFigure: false, needDefaultYAxisFigure: false,
  createPointFigures: ({ coordinates, bounding, overlay }) => {
    if (coordinates.length < 2) return [];
    const e = overlay.extendData || {}, [p, q] = coordinates;
    const slope = (q.y - p.y) / ((q.x - p.x) || 1);
    const end = { x: bounding.width, y: p.y + slope * (bounding.width - p.x) };
    // Midway between the anchors, on the side the price is not: the second
    // anchor is often the pivot the last swing starts from, whose own label
    // sits right there.
    const below = e.kind !== "resistance";
    const lx = (p.x + q.x) / 2, ly = (p.y + q.y) / 2 + (below ? 8 : -8);
    return [
      { type: "line", ignoreEvent: true, attrs: { coordinates: [p, end] }, styles: { style: "solid", color: e.color, size: 1.6 } },
      { type: "circle", ignoreEvent: true, attrs: [{ x: p.x, y: p.y, r: 3 }, { x: q.x, y: q.y, r: 3 }],
        styles: { style: "fill", color: e.color } },
      { type: "text", ignoreEvent: true,
        attrs: { x: lx, y: ly, text: rtl(e.label || ""), align: "center", baseline: below ? "top" : "bottom" },
        styles: { color: e.color, size: 11.5, family: FONT, weight: 600, backgroundColor: e.bg, borderRadius: 3,
                  paddingLeft: 4, paddingRight: 4, paddingTop: 1, paddingBottom: 1 } },
    ];
  },
});

registerTools(kc);
registerIndicators(kc);

// ---- settings -----------------------------------------------------------------
const DEFAULTS = {
  type: "candle_solid", period: "D", adjusted: true, log: false, magnet: "weak_magnet",
  indicators: [{ name: "VOL", params: [20] }, { name: "MACD", params: [12, 26, 9] }, { name: "RSI", params: [14] }],
  layers: { levels: true, targets: true, fib: true, trend: true },
};
let settings = JSON.parse(JSON.stringify(DEFAULTS));

// Indicator figures print with these decimals; the library's defaults are 2-4.
const PRECISION = { MA: 0, EMA: 0, SMA: 0, BBI: 0, BOLL: 0, SAR: 0, AVP: 0, VOL: 0, MACD: 0, RSI: 1, KDJ: 1,
  CCI: 1, WR: 1, MTM: 0, ROC: 2, AO: 0, TRIX: 3, BIAS: 2, PSY: 1, BRAR: 1, CR: 1, DMA: 0, DMI: 1, OBV: 0,
  PVT: 0, VR: 1, EMV: 2 };

const state = {
  symbol: null, info: null, daily: [], layers: null,
  ind: new Map(),         // indicator name -> {id, paneId}
  drawing: null,          // the overlay id being drawn, until its last point
  selected: null,
  undo: [], snap: "[]", restoring: false,
  mouse: { x: 200, y: 120 },
};

// ---- the chart -------------------------------------------------------------------
const chart = kc.init("tcChart", {
  locale: "en-US",
  formatter: { formatDate },
  styles: chartStyles(palette()),
});
// Room past the last bar: for the labels at the price axis and the cloud ahead.
chart.setOffsetRightDistance(210);
chart.setBarSpace(7);

function aggregate(list, period) {
  const out = [];
  list.forEach(b => {
    let key;
    if (period === "M") { const p = jparts(b.timestamp); key = p.year + p.month; }
    else key = Math.floor((Math.floor(b.timestamp / 864e5) + 5) / 7);   // weeks from Saturday
    const last = out[out.length - 1];
    if (last && last._k === key) {
      last.high = Math.max(last.high, b.high); last.low = Math.min(last.low, b.low);
      last.close = b.close; last.volume += b.volume; last.turnover += b.turnover;
    } else out.push({ ...b, _k: key });
  });
  return out;
}
function heikinAshi(list) {
  const out = [];
  list.forEach((b, i) => {
    const close = (b.open + b.high + b.low + b.close) / 4;
    const open = i ? (out[i - 1].open + out[i - 1].close) / 2 : (b.open + b.close) / 2;
    out.push({ ...b, open, close, high: Math.max(b.high, open, close), low: Math.min(b.low, open, close) });
  });
  return out;
}
function series() {
  let list = state.daily;
  if (settings.period !== "D") list = aggregate(list, settings.period);
  if (settings.type === "heikin_ashi") list = heikinAshi(list);
  return list;
}
chart.setDataLoader({ getBars: ({ callback }) => callback(series(), false) });

const nextFrame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

// ---- talking to the panel ---------------------------------------------------------
async function getJSON(url, opts) {
  const res = await fetch(url, opts);
  let body = {};
  try { body = await res.json(); } catch (e) { body = { error: "HTTP " + res.status }; }
  if (!res.ok || body.error) {
    const msg = body.error || ("HTTP " + res.status);
    if (/^NotFound: 404/.test(msg)) {
      throw new Error("این نسخه‌ی در حال اجرای پنل، صفحه‌ی نمودار را نمی‌شناسد. پنل را ببندید و دوباره اجرا کنید (python app.py).");
    }
    if (msg === "unknown symbol") throw new Error("نماد «" + (body.symbol || "") + "» پیدا نشد.");
    if (msg === "no price history") throw new Error("برای این نماد سابقه‌ی قیمتی ذخیره نشده است.");
    throw new Error(msg);
  }
  return body;
}
const postJSON = (url, body) => getJSON(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function debounce(fn, ms) {
  let t = null;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
function flashSaved(text, bad) {
  const node = $("tcSaved");
  node.textContent = text;
  node.style.color = bad ? "var(--danger-text)" : "";
}
const saveSettings = debounce(() => {
  postJSON("/api/chart/settings", { settings }).catch(() => flashSaved("تنظیمات ذخیره نشد", true));
}, 500);

function status(text, kind) {
  const node = $("tcStatus");
  if (!text) { node.hidden = true; return; }
  node.hidden = false;
  node.className = "tc-status" + (kind ? " is-" + kind : "");
  node.textContent = text;
}

// ---- the header quote and the legend ------------------------------------------------
function renderQuote() {
  const info = state.info, d = state.daily;
  if (!info || !d.length) { $("tcQuote").innerHTML = ""; return; }
  const last = d[d.length - 1], prev = d[d.length - 2];
  const chg = prev ? (last.close - prev.close) / prev.close * 100 : null;
  const cls = chg == null ? "" : chg >= 0 ? "up" : "down";
  $("tcQuote").innerHTML =
    `<span class="sym">${esc(info.symbol)}</span>` +
    `<span class="name">${esc(info.name || "")}${info.sector ? " · " + esc(info.sector) : ""}</span>` +
    `<span class="px">${fmtPrice(last.close)}</span>` +
    (chg == null ? "" : `<span class="chg ${cls}">${chg >= 0 ? "+" : "−"}${Math.abs(chg).toFixed(2)}%</span>`) +
    `<span class="asof">آخرین جلسه‌ی معامله: ${jdate(last.timestamp)}${settings.adjusted ? " · تعدیل‌شده" : " · بدون تعدیل"}</span>` +
    (info.halted ? `<span class="warn">⚠ نماد متوقف است${info.halted_since ? " از " + esc(info.halted_since) : ""}</span>` : "");
}

function renderLegend(bar, prevBar) {
  const node = $("tcLegend");
  if (!bar) { node.innerHTML = ""; return; }
  const chg = prevBar ? (bar.close - prevBar.close) / prevBar.close * 100 : null;
  const cls = chg == null ? "" : chg >= 0 ? "up" : "down";
  node.innerHTML =
    `<span>${esc(WEEKDAY.format(new Date(bar.timestamp)))} <b>${jdate(bar.timestamp)}</b></span>` +
    `<span>باز <b>${fmtPrice(bar.open)}</b></span>` +
    `<span>بیشترین <b>${fmtPrice(bar.high)}</b></span>` +
    `<span>کمترین <b>${fmtPrice(bar.low)}</b></span>` +
    `<span>پایانی <b class="${cls}">${fmtPrice(bar.close)}</b>` +
    (chg == null ? "" : ` <b class="${cls}">(${chg >= 0 ? "+" : "−"}${Math.abs(chg).toFixed(2)}%)</b>`) + `</span>` +
    `<span>حجم <b>${bigNum(bar.volume)}</b></span>` +
    (bar.turnover ? `<span>ارزش <b>${bigNum(bar.turnover)} ریال</b></span>` : "");
}
function legendForLast() {
  const list = chart.getDataList();
  renderLegend(list[list.length - 1], list[list.length - 2]);
}
chart.subscribeAction("onCrosshairChange", data => {
  const list = chart.getDataList();
  const i = data && Number.isFinite(data.dataIndex) ? data.dataIndex : null;
  if (i == null || !list[i]) { legendForLast(); return; }
  renderLegend(list[i], list[i - 1]);
});
$("tcChart").addEventListener("mouseleave", legendForLast);
$("tcChart").addEventListener("mousemove", e => {
  const r = $("tcChart").getBoundingClientRect();
  state.mouse = { x: e.clientX - r.left, y: e.clientY - r.top };
});

// ---- indicators ---------------------------------------------------------------------
function addIndicator(entry) {
  const meta = INDICATOR_INDEX.get(entry.name) || {};
  const create = { name: entry.name, paneId: meta.onCandle ? "candle_pane" : "pane_" + entry.name };
  if (entry.params && entry.params.length) create.calcParams = entry.params.slice();
  if (PRECISION[entry.name] != null) create.precision = PRECISION[entry.name];
  const id = chart.createIndicator(create, !!meta.onCandle);
  if (!id) return null;
  if (!meta.onCandle) chart.setPaneOptions({ id: create.paneId, height: entry.name === "VOL" ? 90 : 115, minHeight: 50 });
  state.ind.set(entry.name, { id, paneId: create.paneId });
  if (!entry.params || !entry.params.length) {
    const made = chart.getIndicators({ id })[0];
    if (made && made.calcParams) entry.params = made.calcParams.slice();
  }
  return id;
}
function removeIndicator(name) {
  const rec = state.ind.get(name);
  if (rec) chart.removeIndicator({ id: rec.id });
  state.ind.delete(name);
}
function applyIndicators() {
  [...state.ind.keys()].forEach(removeIndicator);
  settings.indicators = settings.indicators.filter(e => INDICATOR_INDEX.has(e.name));
  settings.indicators.forEach(addIndicator);
  $("tcIndCount").textContent = settings.indicators.length ? "(" + settings.indicators.length + ")" : "";
}

function renderIndicatorList() {
  const filter = ($("tcIndFilter").value || "").trim().toLowerCase();
  const active = new Map(settings.indicators.map(e => [e.name, e]));
  const html = INDICATOR_GROUPS.map(group => {
    const items = group.items.filter(it => !filter || it.fa.toLowerCase().includes(filter) || it.name.toLowerCase().includes(filter));
    if (!items.length) return "";
    return `<h4>${esc(group.fa)}</h4>` + items.map(it => {
      const on = active.get(it.name);
      let paramsHtml = "";
      if (on && it.params.length) {
        if (it.multi) {
          paramsHtml = `<div class="params"><label>${esc(it.params[0])} (با ویرگول جدا کنید)` +
            `<input class="wide" data-param="all" data-ind="${it.name}" value="${esc((on.params || []).join(", "))}"></label></div>`;
        } else {
          paramsHtml = `<div class="params">` + it.params.map((label, k) =>
            `<label>${esc(label)}<input type="number" step="any" data-param="${k}" data-ind="${it.name}" value="${esc((on.params || [])[k] ?? "")}"></label>`
          ).join("") + `</div>`;
        }
      }
      return `<div class="tc-ind${on ? " is-on" : ""}">` +
        `<label><input type="checkbox" data-toggle="${it.name}"${on ? " checked" : ""}> ${esc(it.fa)} <small>${esc(it.name)}</small></label>` +
        paramsHtml + `</div>`;
    }).join("");
  }).join("");
  $("tcIndList").innerHTML = html || `<p class="hint">اندیکاتوری با این نام نیست.</p>`;
}
$("tcIndList").addEventListener("change", e => {
  const t = e.target;
  if (t.dataset.toggle) {
    const name = t.dataset.toggle, meta = INDICATOR_INDEX.get(name);
    if (t.checked) {
      const entry = { name, params: meta.defaults ? meta.defaults.slice() : [] };
      settings.indicators.push(entry);
      addIndicator(entry);
    } else {
      settings.indicators = settings.indicators.filter(x => x.name !== name);
      removeIndicator(name);
    }
    $("tcIndCount").textContent = settings.indicators.length ? "(" + settings.indicators.length + ")" : "";
    renderIndicatorList();
    saveSettings();
    return;
  }
  if (t.dataset.ind) {
    const entry = settings.indicators.find(x => x.name === t.dataset.ind);
    if (!entry) return;
    if (t.dataset.param === "all") {
      const list = t.value.split(/[,،\s]+/).map(Number).filter(v => isFinite(v) && v > 0).slice(0, 6);
      if (!list.length) return;
      entry.params = list;
    } else {
      const v = Number(t.value);
      if (!isFinite(v)) return;
      entry.params = (entry.params || []).slice();
      entry.params[Number(t.dataset.param)] = v;
    }
    // Re-create rather than override: a changed count of periods changes the figures.
    removeIndicator(entry.name);
    addIndicator(entry);
    saveSettings();
  }
});
$("tcIndFilter").addEventListener("input", renderIndicatorList);
function toggleDrawer(open) {
  const drawer = $("tcDrawer");
  drawer.hidden = open === undefined ? !drawer.hidden : !open;
  $("tcIndBtn").setAttribute("aria-expanded", String(!drawer.hidden));
  if (!drawer.hidden) renderIndicatorList();
  requestAnimationFrame(() => chart.resize());
}
$("tcIndBtn").addEventListener("click", () => toggleDrawer());
$("tcDrawerClose").addEventListener("click", () => toggleDrawer(false));

// ---- the bot's layers ---------------------------------------------------------------
const LAYER_NOTES = {};
function drawLayers() {
  chart.removeOverlay({ groupId: "bot" });
  const L = state.layers, c = palette(), on = settings.layers, d = state.daily;
  const bg = c.dark ? "rgba(17,26,43,0.82)" : "rgba(255,255,255,0.85)";
  const chips = {};
  document.querySelectorAll(".tc-bot").forEach(b => { chips[b.dataset.layer] = b; });
  Object.keys(LAYER_NOTES).forEach(k => delete LAYER_NOTES[k]);
  if (!L || !d.length) return;
  const last = d[d.length - 1].timestamp;
  const add = (name, points, extendData) => chart.createOverlay({
    name, groupId: "bot", lock: true, mode: "normal", points, extendData,
  });

  // Every horizontal level shares one list, so each label can see the ones
  // placed before it (labelRight). They are created last, so their labels
  // print over the trend lines and the swing instead of under them.
  const horiz = [], labelled = [];
  const level = (value, ext) => {
    const idx = horiz.push({ value, label: ext.label }) - 1;
    labelled.push(() => add("botLevel", [{ timestamp: last, value }], { ...ext, rows: horiz, idx }));
  };
  const sup = (L.levels && L.levels.supports) || [], res = (L.levels && L.levels.resistances) || [];
  LAYER_NOTES.levels = sup.length + res.length ? "" : "ربات در این محدوده حمایت یا مقاومتی نیافته است.";
  if (on.levels) {
    sup.forEach(s => level(s.price, { color: c.up, bg,
      label: "حمایت " + fmtPrice(s.price) + " · " + s.touches + " برخورد · " + Math.abs(s.distance_pct).toFixed(1) + "% پایین‌تر" }));
    res.forEach(s => level(s.price, { color: c.down, bg,
      label: "مقاومت " + fmtPrice(s.price) + " · " + s.touches + " برخورد · " + Math.abs(s.distance_pct).toFixed(1) + "% بالاتر" }));
  }

  const T = L.targets;
  LAYER_NOTES.targets = T ? "" : (L.targets_note || "ربات برای این نماد حد ضرر و هدفی نداده است.");
  if (on.targets && T) {
    const rows = [["حد ضرر", T.stop_loss, [3, 3]], ["هدف ۱", T.target_1, [8, 4]], ["هدف ۲", T.target_2, [8, 4]]];
    rows.forEach(([label, v, dash]) => {
      if (v == null) return;
      const pct = T.price ? (v - T.price) / T.price * 100 : null;
      level(v, { color: c.gold, bg, dash, size: 1.1,
        label: label + " " + fmtPrice(v) + (pct == null ? "" : " (" + (pct >= 0 ? "+" : "−") + Math.abs(pct).toFixed(1) + "%)") });
    });
  }

  const asPrinted = !settings.adjusted;
  LAYER_NOTES.fib = asPrinted ? "روی قیمت بدون تعدیل نشان داده نمی‌شود؛ ربات موج را روی قیمت تعدیل‌شده می‌سنجد."
    : (L.swing ? "" : "ربات هنوز موج کاملی پیدا نکرده است.");
  if (on.fib && L.swing && !asPrinted) {
    const price = L.price || d[d.length - 1].close;
    const shown = {};
    Object.entries(L.swing.levels || {}).forEach(([k, v]) => { if (k.startsWith("retr_")) shown[k] = v; });
    Object.entries(L.swing.levels || {}).filter(([k, v]) => k.startsWith("ext_") && v > price)
      .sort((a, b) => a[1] - b[1]).slice(0, 2).forEach(([k, v]) => { shown[k] = v; });
    add("botFib", [{ timestamp: tsOf(L.swing.from.date), value: L.swing.from.price },
                   { timestamp: tsOf(L.swing.to.date), value: L.swing.to.price }],
      { color: c.gold, levels: shown });
  }

  const lines = L.trendlines || [];
  LAYER_NOTES.trend = asPrinted ? "روی قیمت بدون تعدیل نشان داده نمی‌شود؛ خطوط روی قیمت تعدیل‌شده کشیده شده‌اند."
    : (lines.length ? "" : "خط روندی که قیمت از آن عبور نکرده باشد پیدا نشد.");
  if (on.trend && !asPrinted) {
    lines.forEach(t => add("botTrend", [{ timestamp: tsOf(t.from.date), value: t.from.price },
                                        { timestamp: tsOf(t.to.date), value: t.to.price }], {
      color: t.kind === "support" ? c.up : c.down, bg, kind: t.kind,
      label: (t.kind === "support" ? "خط روند حمایتی" : "خط روند مقاومتی") + " · " + t.touches + " برخورد" }));
  }
  labelled.forEach(draw => draw());

  Object.entries(chips).forEach(([k, chip]) => {
    const note = LAYER_NOTES[k];
    chip.classList.toggle("is-empty", !!note);
    chip.title = note || "";
  });
  const notes = Object.values(LAYER_NOTES).filter(Boolean);
  $("tcNote").textContent = (L.caveat || "") + (notes.length ? " " + notes.join(" ") : "");
}
document.querySelectorAll(".tc-bot").forEach(chip => chip.addEventListener("click", () => {
  const k = chip.dataset.layer;
  settings.layers[k] = !settings.layers[k];
  chip.setAttribute("aria-pressed", String(settings.layers[k]));
  drawLayers();
  saveSettings();
}));

// ---- the reader's drawings: create, edit, undo, keep ---------------------------------
function serialize() {
  return chart.getOverlays({ groupId: "user" }).map(o => ({
    id: o.id, name: o.name,
    points: (o.points || []).map(p => ({ timestamp: p.timestamp, value: p.value })),
    styles: o.styles || undefined, extendData: o.extendData, lock: !!o.lock, visible: o.visible !== false,
  })).filter(o => o.points.length && o.points.every(p => Number.isFinite(p.timestamp) && Number.isFinite(p.value)));
}

const persistDrawings = debounce(async () => {
  if (!state.symbol) return;
  try {
    const r = await postJSON("/api/chart/drawings", { symbol: state.symbol, adj: settings.adjusted, drawings: serialize() });
    flashSaved("ذخیره شد ✓ (" + r.saved + ")");
  } catch (e) {
    flashSaved("ذخیره نشد: " + e.message, true);
  }
}, 600);

function changed() {
  if (state.restoring) return;
  const now = JSON.stringify(serialize());
  if (now === state.snap) return;
  state.undo.push(state.snap);
  if (state.undo.length > 60) state.undo.shift();
  state.snap = now;
  flashSaved("در حال ذخیره…");
  persistDrawings();
}

const userEvents = {
  onDrawEnd: e => {
    state.drawing = null;
    markTool(null);
    if (TEXT_TOOLS.has(e.overlay.name)) editText(e.overlay);
    setTimeout(changed, 0);
    return false;
  },
  onPressedMoveEnd: () => { setTimeout(changed, 0); return false; },
  onRemoved: e => {
    if (state.selected === (e.overlay && e.overlay.id)) selectOverlay(null);
    setTimeout(changed, 0);
    return false;
  },
  onSelected: e => { selectOverlay(e.overlay); return false; },
  onDeselected: () => { selectOverlay(null); return false; },
  onDoubleClick: e => { if (TEXT_TOOLS.has(e.overlay.name)) editText(e.overlay); return false; },
};

function createUser(def) {
  return chart.createOverlay(Object.assign({ groupId: "user", mode: settings.magnet }, def, userEvents));
}

async function restoreDrawings(list) {
  state.restoring = true;
  chart.removeOverlay({ groupId: "user" });
  (list || []).forEach(d => createUser({
    id: d.id, name: d.name, points: d.points, styles: d.styles, extendData: d.extendData,
    lock: d.lock, visible: d.visible !== false,
  }));
  await nextFrame();
  state.restoring = false;
}

async function loadDrawings() {
  state.undo = [];
  try {
    const r = await getJSON(`/api/chart/drawings?symbol=${encodeURIComponent(state.symbol)}&adj=${settings.adjusted ? 1 : 0}`);
    await restoreDrawings(r.drawings);
  } catch (e) {
    await restoreDrawings([]);
    flashSaved("رسم‌ها خوانده نشد", true);
  }
  state.snap = JSON.stringify(serialize());
}

async function undo() {
  if (!state.undo.length) { flashSaved("چیزی برای برگرداندن نیست"); return; }
  const prev = state.undo.pop();
  await restoreDrawings(JSON.parse(prev));
  state.snap = JSON.stringify(serialize());
  flashSaved("برگردانده شد");
  persistDrawings();
}
$("tcUndo").addEventListener("click", undo);

// The bar that edits the selected drawing: colour, width, dash, lock, delete.
const SWATCHES = ["#c5cede", "#344054", "#2f6fe0", "#22b07d", "#e5534b", "#e0b84f", "#b38df0", "#ef8a3a"];
function selectOverlay(o) {
  const bar = $("tcSelect");
  state.selected = o ? o.id : null;
  if (!o || o.groupId !== "user") { bar.hidden = true; return; }
  const color = (o.styles && o.styles.line && o.styles.line.color) || "";
  const size = (o.styles && o.styles.line && o.styles.line.size) || 1.4;
  const dashed = o.styles && o.styles.line && o.styles.line.style === "dashed";
  const tool = TOOL_GROUPS.flatMap(g => g.tools).find(t => t.name === o.name);
  bar.innerHTML =
    `<span class="name">${esc(tool ? tool.fa : o.name)}</span>` +
    SWATCHES.map(s => `<button type="button" class="sw${s === color ? " is-on" : ""}" data-color="${s}" style="background:${s}" title="رنگ"></button>`).join("") +
    [1, 2, 3].map(w => `<button type="button" class="opt${Math.round(size) === w ? " is-on" : ""}" data-size="${w}">${w}px</button>`).join("") +
    `<button type="button" class="opt${dashed ? " is-on" : ""}" data-dash="1">خط‌چین</button>` +
    `<button type="button" class="opt${o.lock ? " is-on" : ""}" data-lock="1">${o.lock ? "🔒 قفل" : "قفل"}</button>` +
    (TEXT_TOOLS.has(o.name) ? `<button type="button" class="opt" data-text="1">ویرایش متن</button>` : "") +
    `<button type="button" class="opt" data-del="1" title="حذف (Delete)">🗑 حذف</button>`;
  bar.hidden = false;
}
function restyle(id, patch) {
  const o = chart.getOverlays({ id })[0];
  if (!o) return;
  const s = JSON.parse(JSON.stringify(o.styles || {}));
  if (patch.color) {
    const fill = patch.color + "26";
    s.line = Object.assign({}, s.line, { color: patch.color });
    s.polygon = Object.assign({}, s.polygon, { borderColor: patch.color, color: fill });
    s.rect = Object.assign({}, s.rect, { borderColor: patch.color, color: fill });
    s.circle = Object.assign({}, s.circle, { borderColor: patch.color, color: fill });
    s.arc = Object.assign({}, s.arc, { color: patch.color });
    s.text = Object.assign({}, s.text, { color: patch.color });
  }
  if (patch.size) {
    s.line = Object.assign({}, s.line, { size: patch.size });
    s.polygon = Object.assign({}, s.polygon, { borderSize: patch.size });
  }
  if (patch.dash !== undefined) s.line = Object.assign({}, s.line, { style: patch.dash ? "dashed" : "solid", dashedValue: [6, 4] });
  chart.overrideOverlay({ id, styles: s });
  changed();
  selectOverlay(chart.getOverlays({ id })[0]);
}
$("tcSelect").addEventListener("click", e => {
  const b = e.target.closest("button");
  const id = state.selected;
  if (!b || !id) return;
  const o = chart.getOverlays({ id })[0];
  if (!o) return;
  if (b.dataset.color) restyle(id, { color: b.dataset.color });
  else if (b.dataset.size) restyle(id, { size: Number(b.dataset.size) });
  else if (b.dataset.dash) restyle(id, { dash: !(o.styles && o.styles.line && o.styles.line.style === "dashed") });
  else if (b.dataset.lock) { chart.overrideOverlay({ id, lock: !o.lock }); changed(); selectOverlay(chart.getOverlays({ id })[0]); }
  else if (b.dataset.text) editText(o);
  else if (b.dataset.del) { chart.removeOverlay({ id }); selectOverlay(null); }
});

// Typing a note's text, in a small box where the mouse last was.
function editText(o) {
  const box = $("tcTextEdit"), input = $("tcTextInput");
  box.style.left = Math.max(8, state.mouse.x - 20) + "px";
  box.style.top = Math.max(8, state.mouse.y - 50) + "px";
  input.value = typeof o.extendData === "string" ? o.extendData : "";
  box.hidden = false;
  input.dataset.id = o.id;
  setTimeout(() => input.focus(), 0);
}
$("tcTextInput").addEventListener("keydown", e => {
  const input = e.target;
  if (e.key === "Enter") {
    chart.overrideOverlay({ id: input.dataset.id, extendData: input.value.trim().slice(0, 200) });
    $("tcTextEdit").hidden = true;
    changed();
  } else if (e.key === "Escape") {
    $("tcTextEdit").hidden = true;
  }
  e.stopPropagation();
});
$("tcTextInput").addEventListener("blur", () => { $("tcTextEdit").hidden = true; });

// ---- the drawing toolbar -------------------------------------------------------------
const svg = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
const groupChoice = {};
let fly = null;
function closeFly() { if (fly) { fly.remove(); fly = null; } }
function markTool(name) {
  document.querySelectorAll(".tc-tool[data-group]").forEach(b => {
    const g = TOOL_GROUPS.find(x => x.id === b.dataset.group);
    b.classList.toggle("is-on", !!name && g.tools.some(t => t.name === name));
  });
}
function startTool(name) {
  closeFly();
  if (state.drawing) { chart.removeOverlay({ id: state.drawing }); state.drawing = null; }
  state.drawing = createUser({ name, extendData: TEXT_TOOLS.has(name) ? "" : undefined });
  markTool(name);
}
function buildToolbar() {
  const bar = $("tcTools");
  const parts = TOOL_GROUPS.map(g => {
    const first = g.tools[0];
    groupChoice[g.id] = first.name;
    return `<button type="button" class="tc-tool" data-group="${g.id}" title="${esc(g.fa)}">${svg(first.icon)}<span class="more"></span></button>`;
  });
  parts.push("<hr>");
  parts.push(`<button type="button" class="tc-tool" id="tcMagnet" title="آهنربا">${svg("M6 4v8a6 6 0 0 0 12 0V4h-4v8a2 2 0 0 1-4 0V4z")}<span class="badge" id="tcMagnetBadge"></span></button>`);
  parts.push(`<button type="button" class="tc-tool" id="tcLockAll" title="قفل یا باز کردن همه‌ی رسم‌ها">${svg("M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5z")}</button>`);
  parts.push(`<button type="button" class="tc-tool" id="tcHideAll" title="پنهان یا نمایان کردن همه‌ی رسم‌ها">${svg("M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 9a3 3 0 1 0 0 6 3 3 0 1 0 0-6")}</button>`);
  parts.push(`<button type="button" class="tc-tool" id="tcClearAll" title="پاک کردن همه‌ی رسم‌های این نماد">${svg("M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13")}</button>`);
  bar.innerHTML = parts.join("");

  bar.querySelectorAll(".tc-tool[data-group]").forEach(btn => btn.addEventListener("click", () => {
    if (fly && fly.dataset.group === btn.dataset.group) { closeFly(); return; }
    closeFly();
    const g = TOOL_GROUPS.find(x => x.id === btn.dataset.group);
    fly = document.createElement("div");
    fly.className = "tc-fly";
    fly.dataset.group = g.id;
    fly.innerHTML = `<h4>${esc(g.fa)}</h4>` + g.tools.map(t =>
      `<button type="button" data-tool="${t.name}" class="${groupChoice[g.id] === t.name ? "is-on" : ""}">${svg(t.icon)}<span>${esc(t.fa)}</span></button>`).join("");
    document.body.appendChild(fly);
    const r = btn.getBoundingClientRect();
    fly.style.top = Math.min(r.top, innerHeight - fly.offsetHeight - 10) + "px";
    fly.style.right = (innerWidth - r.left + 6) + "px";
    fly.addEventListener("click", e => {
      const t = e.target.closest("button[data-tool]");
      if (!t) return;
      groupChoice[g.id] = t.dataset.tool;
      const tool = g.tools.find(x => x.name === t.dataset.tool);
      btn.innerHTML = svg(tool.icon) + `<span class="more"></span>`;
      btn.title = g.fa + ": " + tool.fa;
      startTool(tool.name);
    });
  }));

  const magnetBadge = () => {
    const m = settings.magnet;
    $("tcMagnet").classList.toggle("is-on", m !== "normal");
    $("tcMagnetBadge").textContent = m === "strong_magnet" ? "۲" : m === "weak_magnet" ? "۱" : "";
    $("tcMagnet").title = "آهنربا: " + (m === "strong_magnet" ? "قوی (چسبیدن به سقف و کف کندل)" : m === "weak_magnet" ? "ملایم" : "خاموش");
  };
  magnetBadge();
  $("tcMagnet").addEventListener("click", () => {
    const order = ["normal", "weak_magnet", "strong_magnet"];
    settings.magnet = order[(order.indexOf(settings.magnet) + 1) % order.length];
    magnetBadge();
    chart.overrideOverlay({ groupId: "user", mode: settings.magnet });
    saveSettings();
  });
  $("tcLockAll").addEventListener("click", () => {
    const list = chart.getOverlays({ groupId: "user" });
    const lock = !list.every(o => o.lock);
    chart.overrideOverlay({ groupId: "user", lock });
    $("tcLockAll").classList.toggle("is-on", lock);
    changed();
  });
  $("tcHideAll").addEventListener("click", () => {
    const list = chart.getOverlays({ groupId: "user" });
    const visible = !list.every(o => o.visible !== false);
    chart.overrideOverlay({ groupId: "user", visible });
    $("tcHideAll").classList.toggle("is-on", !visible);
    changed();
  });
  let armed = null;
  $("tcClearAll").addEventListener("click", () => {
    const btn = $("tcClearAll");
    if (!chart.getOverlays({ groupId: "user" }).length) { flashSaved("رسمی برای پاک کردن نیست"); return; }
    if (!armed) {
      btn.classList.add("is-on");
      btn.title = "برای پاک کردن همه، دوباره بزنید";
      flashSaved("برای پاک کردن همه، دوباره بزنید");
      armed = setTimeout(() => { armed = null; btn.classList.remove("is-on"); }, 3000);
      return;
    }
    clearTimeout(armed); armed = null; btn.classList.remove("is-on");
    chart.removeOverlay({ groupId: "user" });
    changed();
  });
}
document.addEventListener("click", e => {
  if (fly && !fly.contains(e.target) && !e.target.closest(".tc-tool[data-group]")) closeFly();
});
document.addEventListener("keydown", e => {
  if (e.target.matches("input, textarea")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undo(); return; }
  if ((e.key === "Delete" || e.key === "Backspace") && state.selected) {
    chart.removeOverlay({ id: state.selected });
    selectOverlay(null);
  }
  if (e.key === "Escape") {
    closeFly();
    if (state.drawing) { chart.removeOverlay({ id: state.drawing }); state.drawing = null; markTool(null); }
  }
});

// ---- the settings bar ---------------------------------------------------------------
function setSeg(id, value) {
  document.querySelectorAll(`#${id} button`).forEach(b => b.setAttribute("aria-checked", String(b.dataset.v === String(value))));
}
function applyType() {
  const t = settings.type;
  const kind = t === "heikin_ashi" ? "candle_solid" : t === "line" ? "area" : t;
  chart.setStyles(chartStyles(palette()));
  chart.setStyles({ candle: { type: kind } });
}
function applyLog() {
  try { chart.overrideYAxis({ paneId: "candle_pane", name: settings.log ? "logarithm" : "normal" }); } catch (e) { /* keep linear */ }
  $("tcLog").setAttribute("aria-pressed", String(settings.log));
}
$("tcType").addEventListener("click", e => {
  const b = e.target.closest("button[data-v]");
  if (!b) return;
  const was = settings.type;
  settings.type = b.dataset.v;
  setSeg("tcType", settings.type);
  applyType();
  if ((was === "heikin_ashi") !== (settings.type === "heikin_ashi")) chart.resetData();
  saveSettings();
});
$("tcPeriod").addEventListener("click", e => {
  const b = e.target.closest("button[data-v]");
  if (!b) return;
  settings.period = b.dataset.v;
  setSeg("tcPeriod", settings.period);
  chart.setPeriod({ span: 1, type: settings.period === "D" ? "day" : settings.period === "W" ? "week" : "month" });
  saveSettings();
  setTimeout(legendForLast, 50);
});
$("tcAdjust").addEventListener("click", e => {
  const b = e.target.closest("button[data-v]");
  if (!b) return;
  const adjusted = b.dataset.v === "1";
  if (adjusted === settings.adjusted) return;
  settings.adjusted = adjusted;
  setSeg("tcAdjust", adjusted ? "1" : "0");
  saveSettings();
  if (state.symbol) loadSymbol(state.symbol);
});
$("tcLog").addEventListener("click", () => { settings.log = !settings.log; applyLog(); saveSettings(); });

// ---- header actions ------------------------------------------------------------------
$("tcTheme").addEventListener("click", () => {
  const next = isDark() ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("sirat-theme", next);
  applyType();
  drawLayers();
});
$("tcFull").addEventListener("click", () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(() => {});
});
document.addEventListener("fullscreenchange", () => setTimeout(() => chart.resize(), 50));
$("tcShot").addEventListener("click", () => {
  const url = chart.getConvertPictureUrl(true, "png", palette().surface);
  const a = document.createElement("a");
  const last = state.daily[state.daily.length - 1];
  a.href = url;
  a.download = "farabin-" + (state.symbol || "chart") + "-" + (last ? jdate(last.timestamp).replace(/\//g, "") : "") + ".png";
  document.body.appendChild(a);
  a.click();
  a.remove();
});
addEventListener("resize", () => chart.resize());

// ---- loading a symbol ----------------------------------------------------------------
let loadSeq = 0;
async function loadSymbol(symbol) {
  symbol = String(symbol || "").trim();
  if (!symbol) { status("یک نماد وارد کنید، مثل فولاد."); return; }
  const seq = ++loadSeq;
  status("در حال خواندن «" + symbol + "»…");
  selectOverlay(null);
  let rep;
  try {
    rep = await getJSON(`/api/chart/bars?symbol=${encodeURIComponent(symbol)}&adj=${settings.adjusted ? 1 : 0}`);
  } catch (e) {
    if (seq === loadSeq) status(e.message, "error");
    return;
  }
  if (seq !== loadSeq) return;
  state.info = rep;
  state.symbol = rep.symbol || symbol;
  state.daily = (rep.bars || []).map(r => ({ timestamp: r[0], open: r[1], high: r[2], low: r[3], close: r[4], volume: r[5], turnover: r[6] }));
  if (!state.daily.length) { status("برای این نماد کندلی نیست.", "error"); return; }
  status(null);
  $("tcSymbol").value = state.symbol;
  document.title = "فرابین — نمودار " + state.symbol;
  localStorage.setItem("farabin-chart-symbol", state.symbol);
  const url = new URL(location.href);
  url.searchParams.set("symbol", state.symbol);
  history.replaceState(null, "", url);
  renderQuote();

  // The ticker carries the series, so switching adjusted/as-printed reloads the bars.
  chart.setSymbol({ ticker: state.symbol + (settings.adjusted ? "" : ":raw"), pricePrecision: 0, volumePrecision: 0 });
  await nextFrame();
  if (!state.sized) { chart.setBarSpace(9); chart.scrollToRealTime(); state.sized = true; }
  legendForLast();
  await loadDrawings();

  state.layers = null;
  drawLayers();
  try {
    const layers = await getJSON(`/api/chart/layers?symbol=${encodeURIComponent(state.symbol)}`);
    if (seq !== loadSeq) return;
    state.layers = layers;
  } catch (e) {
    if (seq !== loadSeq) return;
    state.layers = null;
    $("tcNote").textContent = "لایه‌های ربات خوانده نشد: " + e.message;
  }
  drawLayers();
}

$("tcSearch").addEventListener("submit", e => {
  e.preventDefault();
  loadSymbol($("tcSymbol").value);
});

// ---- start -------------------------------------------------------------------------
async function start() {
  try {
    const r = await getJSON("/api/chart/settings");
    if (r.settings && Object.keys(r.settings).length) {
      settings = Object.assign(JSON.parse(JSON.stringify(DEFAULTS)), r.settings);
      settings.layers = Object.assign({}, DEFAULTS.layers, r.settings.layers || {});
      if (!Array.isArray(settings.indicators)) settings.indicators = DEFAULTS.indicators.slice();
    }
  } catch (e) { /* the defaults stand */ }

  setSeg("tcType", settings.type);
  setSeg("tcPeriod", settings.period);
  setSeg("tcAdjust", settings.adjusted ? "1" : "0");
  document.querySelectorAll(".tc-bot").forEach(b => b.setAttribute("aria-pressed", String(!!settings.layers[b.dataset.layer])));
  buildToolbar();
  applyType();
  chart.setPeriod({ span: 1, type: settings.period === "D" ? "day" : settings.period === "W" ? "week" : "month" });
  applyIndicators();
  applyLog();

  getJSON("/api/universe?list=1&limit=4000&equities=0").then(r => {
    $("tcSymbolList").innerHTML = (r.instruments || [])
      .map(x => `<option value="${esc((x.symbol_fa || "").trim())}">${esc(x.name_fa || "")}</option>`).join("");
  }).catch(() => {});

  await document.fonts.load(`12px "${FONT}"`).catch(() => {});
  const first = params.get("symbol") || localStorage.getItem("farabin-chart-symbol");
  if (first) loadSymbol(first);
  else status("یک نماد وارد کنید، مثل فولاد.");
}
start();
