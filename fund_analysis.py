"""Funds and holdings read by what they hold: the automatic daily report
(2026-12-05).

WHY
---
The owner: "analyse funds -- and shares like تاصیکو, جهش, توان, پالایش -- in
the fundamental section; it should evaluate them automatically and prepare a
report." A fund's or a holding's earnings are not what it is worth; what it
holds is. Both are read the same way, each listed share it holds valued at:

    today      its price today (capital increases and dividends since the
               report carried, portfolio_value.value_today)
    forward    the bot's own fundamental value of that share: trailing EPS at
               its industry's P/E (fundamental_outlook.fair_value). A share
               without one -- a loss-maker, a bank, a holding, a doubtful
               read -- stays at today's price; the covered share is reported.

A FUND
------
fund_portfolio.py keeps each fund's monthly portfolio (Codal), its NAV per
unit and price (TSETMC). For a fund:

    g          the change from today's value to the forward value of its
               SHARES (uncovered shares count at zero change)
    exposure   how far the unit moves with its shares. An ordinary fund: its
               share of assets in stock. A leveraged fund: measured -- the
               slope of the unit's weekly returns on its own portfolio's
               (BETA_SESSIONS sessions, prices adjusted for the exchange's
               events); the preferred units' claim is what makes it above 1.
               Once 30 days of NAV are logged the slope is taken on NAV, which
               carries no bubble.
    forward NAV = NAV today x (1 + exposure x g), low/high likewise
    bubble     price / NAV today - 1

A refinery fund (پالایش) also gets the refinery model's view: by how much the
model's year differs from the generic estimate, weighted over its refiners
(refinery.py). Described, not applied: the model is untested.

A HOLDING
---------
fundamental_outlook does it (holding_fair_value): the report lists every
company whose listed portfolio is at least half its market value, and every
investment company with a NAV, at today's and forward value.

WHAT IT IS NOT
--------------
Tested. The fundamental values behind "forward" ranked operating companies no
better than the index (E30-E33); funds and holdings were never tested on
them. A ranking here describes; it does not select. Each day's numbers are
written to a hash-chained forward log (FUND-FORWARD-v1) so that they can be.

    python fund_analysis.py              build today's report (no fetch)
    python fund_analysis.py --daily      NAV + bars + report + log (once a day)
    python fund_analysis.py --symbol جهش one fund, as the panel shows it
"""

import argparse
import bisect
import json
import math
import os
import sys
from datetime import datetime, timezone

import fund_portfolio as fp

ROOT = os.path.dirname(os.path.abspath(__file__))
REPORT_DIR = os.path.join(ROOT, "reports", "funds")
LOG_PATH = os.path.join(ROOT, "backtest_output", "fund_forward_log.jsonl")
PROTOCOL_PATH = os.path.join(ROOT, "backtest_output", "FUND_FORWARD_PROTOCOL.json")
GENESIS = "FUND-FORWARD-v1"
SPEC = "ffl-v1"
# Which peer groups the fundamental value used (logged per entry).
FAIR_PEERS = "industry; oil products split into refineries and the rest (2026-12-05)"

# The slope of a unit on its portfolio: weekly returns over this many sessions.
BETA_SESSIONS = 150
BETA_STEP = 5
BETA_MIN_OBS = 20
# Daily NAV returns, once this many are logged (no bubble in them).
NAV_BETA_MIN_OBS = 30
# Below this R² the slope says little; an ordinary fund then uses its stock
# share, a leveraged one gets no forward NAV.
BETA_MIN_R2 = 0.3
# A leveraged unit's slope outside this is a misfit, not a fund.
LEVERAGED_BETA = (0.8, 4.0)
# A move this large in a week is an adjustment the lists missed, not a price.
WEEKLY_CAP = 0.25
# At least this share of the portfolio has to be priced on both dates.
PRICED_SHARE = 0.5
# Below this, the forward value is mostly today's prices: said so.
COVERED_LOW_PCT = 40.0
# A price this far from NAV is not a bubble anyone trades away (a redeemable
# fund) but most likely a NAV or unit mismatch at the source (پالایش read
# -32% on 2026-11-05 and -22.5% on 12-05): the forward value is then given
# against NAV only, never as an "upside" on the price.
BUBBLE_SUSPECT_PCT = 15.0
# A refiner share of the stock this large gets the refinery model's view.
REFINERY_SHARE = 0.15
# The report is built once a Tehran day, after the close (12:30).
DAILY_AFTER = (13, 0)
TOP = 8


def _runtime_dir():
    return os.environ.get("SIRAT_RUNTIME_DIR") or os.path.join(ROOT, "data")


def report_path():
    return os.path.join(_runtime_dir(), "fund_report.json")


def stamp_path():
    """The Tehran date of the last daily run. Its own file: the panel may
    build a report from the stores (no fetch, no log entry) before the daily
    run, and that report must not count as the day's."""

    return os.path.join(_runtime_dir(), "fund_daily_stamp")


def _stamped():
    try:
        with open(stamp_path(), encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return None


def _stamp(day):
    try:
        with open(stamp_path(), "w", encoding="utf-8") as handle:
            handle.write(day)
    except OSError:
        pass


def _f(value):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _r(value, digits=2):
    value = _f(value)
    return None if value is None else round(value, digits)


def _pct(value, digits=1):
    value = _f(value)
    return None if value is None else round(value * 100, digits)


# ==============================
# INPUTS, READ ONCE
# ==============================

def _latest_nav(codes):
    series = fp.load_series("fund_nav_history", codes)
    return {c: rows[-1] for c, rows in series.items() if rows}, series


def _stock_closes(codes, sessions):
    """{ins_code: (dates, adjusted closes)} for the holdings, oldest first."""

    import corporate_actions
    import database

    frames = database.load_history_tail(list(codes), sessions)
    out = {}
    for code, frame in (frames or {}).items():
        if frame is None or len(frame) == 0:
            continue
        try:
            frame = corporate_actions.exchange_adjust(frame, ins_code=code)
        except Exception:                                       # noqa: BLE001
            pass
        dates = [str(d)[:10] for d in frame["date"]]
        closes = [_f(v) for v in frame["close"]]
        keep = [(d, c) for d, c in zip(dates, closes) if c]
        if keep:
            out[str(code)] = ([d for d, _ in keep], [c for _, c in keep])
    return out


def inputs(funds=None):
    """Everything the analysis reads, for every fund at once."""

    import fundamental_outlook as fo
    import portfolio_value

    funds = fp.targets() if funds is None else funds
    codes = [f["ins_code"] for f in funds]
    portfolios = fp.load_latest(codes)
    nav, nav_series = _latest_nav(codes)
    bars = fp.load_series("fund_price_history", codes)
    prices = fo.latest_prices()

    # Every holding matched once, so the fair values and bars are read for
    # the union of them.
    valued = {}
    for code, record in portfolios.items():
        rows = [{"section": "listed", "name": r["name"], "shares": r["shares"],
                 "value_per_share": r["price"], "market": r["value"],
                 "cost": r["value"]} for r in record["rows"]]
        got = portfolio_value.value_today(
            {"period_end": record["period_end"]}, rows,
            record.get("total_assets") or record.get("stock_value") or 0.0,
            None, None, prices)
        if got:
            valued[code] = got
    held = sorted({r["ins_code"] for _t, rows in valued.values() for r in rows
                   if r.get("ins_code")})
    fair = fo.fair_values(held) if held else {}
    # The second reading: each share on the year's estimate at its peer
    # group's forward P/E (fundamental_outlook.forward_values).
    forward = fo.forward_values(held) if held else {}
    closes = _stock_closes(held, BETA_SESSIONS + 40) if held else {}
    refiners = {}
    try:
        import refinery
        for read in refinery.summary().get("refineries") or ():
            model = ((read or {}).get("eps") or {}).get("fiscal_year")
            generic = ((read or {}).get("generic") or {}).get("eps")
            if read and read.get("ins_code") and model and generic and generic > 0:
                refiners[str(read["ins_code"])] = {
                    "symbol": read.get("symbol"), "gap": model / generic - 1.0,
                    "reliable": bool(read.get("reliable"))}
    except Exception:                                           # noqa: BLE001
        pass
    return {"funds": funds, "portfolios": portfolios, "nav": nav,
            "nav_series": nav_series, "bars": bars, "prices": prices,
            "valued": valued, "fair": fair, "forward": forward, "closes": closes,
            "refiners": refiners, "bill": fo.opportunity_rate(),
            "expected_period": fp.expected_period()}


# ==============================
# EXPOSURE
# ==============================

def _asof(series, day):
    dates, values = series
    i = bisect.bisect_right(dates, day) - 1
    return values[i] if i >= 0 else None


def slope(unit, weights, closes, step=BETA_STEP, sessions=BETA_SESSIONS):
    """The slope of the unit's returns on its portfolio's, or None.

    `unit`: [(date, value)] oldest first; `weights`: {ins_code: weight};
    `closes`: {ins_code: (dates, closes)}. Returns over `step` sessions of
    the unit's own dates; a return beyond WEEKLY_CAP (for a step of 5) is
    dropped as an unlisted adjustment. {"beta", "r2", "n"}.
    """

    points = [(d, v) for d, v in unit if v][-(sessions + 1):]
    if len(points) < step * BETA_MIN_OBS // 2:
        return None
    sample = points[::-1][::step][::-1]
    cap = WEEKLY_CAP if step > 1 else WEEKLY_CAP / 2
    total = sum(w for w in weights.values() if w and w > 0)
    if total <= 0:
        return None
    xs, ys = [], []
    for (a, va), (b, vb) in zip(sample, sample[1:]):
        rf = vb / va - 1.0
        if abs(rf) > cap:
            continue
        num = den = 0.0
        for code, weight in weights.items():
            series = closes.get(code)
            if not series or not weight or weight <= 0:
                continue
            pa, pb = _asof(series, a), _asof(series, b)
            if not pa or not pb:
                continue
            r = pb / pa - 1.0
            if abs(r) > cap:
                continue
            num += weight * r
            den += weight
        if den < PRICED_SHARE * total:
            continue
        xs.append(num / den)
        ys.append(rf)
    n = len(xs)
    if n < (BETA_MIN_OBS if step > 1 else NAV_BETA_MIN_OBS):
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    if sxx <= 0 or syy <= 0:
        return None
    beta = sxy / sxx
    return {"beta": beta, "r2": sxy * sxy / (sxx * syy), "n": n}


def exposure(fund, stock_weight, weights, data):
    """How far the unit moves with its shares: {"value", "method", ...}."""

    code = fund["ins_code"]
    nav_rows = [(d, v) for d, v, _c in data["nav_series"].get(code) or ()]
    measured = None
    if len(nav_rows) > NAV_BETA_MIN_OBS:
        measured = slope(nav_rows, weights, data["closes"], step=1)
        if measured:
            measured["source"] = "nav"
    if not measured:
        measured = slope(data["bars"].get(code) or (), weights, data["closes"])
        if measured:
            measured["source"] = "price"
    ok = bool(measured and measured["r2"] >= BETA_MIN_R2)
    if fund["category"] == "leveraged":
        if ok and LEVERAGED_BETA[0] <= measured["beta"] <= LEVERAGED_BETA[1]:
            return dict(measured, value=measured["beta"], method="measured")
        return dict(measured or {}, value=None, method="unmeasured")
    # An ordinary fund holds what it holds: its stock share is its exposure.
    return dict(measured or {}, value=stock_weight, method="stock_share",
                agrees=bool(ok and stock_weight and
                            abs(measured["beta"] - stock_weight) <= 0.35))


# ==============================
# ONE FUND
# ==============================

def analyse_fund(fund, data):
    """The read of one fund, or a record saying why there is none."""

    code = fund["ins_code"]
    base = {"ins_code": code, "symbol": fund["symbol"], "name": fund["name"],
            "category": fund["category"],
            "category_fa": fp.CATEGORY_FA.get(fund["category"], fund["category"])}
    nav_row = data["nav"].get(code)
    nav = nav_row[1] if nav_row else None
    price = (nav_row[2] if nav_row else None) or (
        (data["bars"].get(code) or [(None, None)])[-1][1])
    base.update(nav=nav, price=price, nav_date=nav_row[0] if nav_row else None,
                bubble_pct=_pct(price / nav - 1.0) if nav and price else None)
    record = data["portfolios"].get(code)
    got = data["valued"].get(code)
    if not record or not got:
        base.update(available=False, why="گزارش پرتفوی ماهانه‌اش هنوز از کدال گرفته نشده")
        return base

    import portfolio_value

    today, valued = got
    forward = portfolio_value.fundamental(today, valued, data["fair"])
    listed_today = today.get("listed_today") or 0.0
    assets_today = today.get("nav") or 0.0
    stock_weight = listed_today / assets_today if assets_today > 0 else None
    weights = {}
    for row in valued:
        if row.get("ins_code") and row.get("priced"):
            weights[row["ins_code"]] = weights.get(row["ins_code"], 0.0) + row["value_today"]
    g = {}
    if forward and listed_today > 0:
        for key, part in (("central", "nav"), ("low", "low"), ("high", "high")):
            g[key] = (forward[part] - assets_today) / listed_today
    exp = exposure(fund, stock_weight, weights, data)
    forward_nav = {}
    if nav and exp.get("value") is not None and g:
        for key in ("central", "low", "high"):
            forward_nav[key] = nav * (1.0 + exp["value"] * g[key])

    # The second reading: the same arithmetic on the year's estimate at each
    # share's peer group forward P/E. Shares without one stay at today's
    # price, as in the first.
    fy = data.get("forward") or {}
    fy_gain = fy_covered = 0.0
    for row in valued:
        reading = fy.get(row.get("ins_code")) if row.get("ins_code") else None
        if not (reading and row.get("priced") and row.get("match") != "underlying"):
            continue
        count = (row.get("shares") or 0.0) * (row.get("factor") or 1.0)
        fy_gain += count * reading["central"] - row["value_today"]
        fy_covered += row["value_today"]
    fy_g = fy_gain / listed_today if listed_today > 0 and fy_covered else None
    fy_nav = (nav * (1.0 + exp["value"] * fy_g)
              if nav and exp.get("value") is not None and fy_g is not None else None)

    # Trailing P/E of the covered shares, from each one's fundamental value.
    earnings = covered_value = 0.0
    for row in valued:
        fair = data["fair"].get(row.get("ins_code")) if row.get("ins_code") else None
        if not (fair and row.get("fair_per_share") and fair.get("central_multiple")):
            continue
        eps = fair["central"] / fair["central_multiple"]
        count = (row.get("shares") or 0.0) * (row.get("factor") or 1.0)
        if eps > 0 and count:
            earnings += count * eps
            covered_value += row["value_today"]
    pe = covered_value / earnings if earnings > 0 else None

    top = []
    for row in sorted(valued, key=lambda r: -(r.get("value_today") or 0.0))[:TOP]:
        price_now = row.get("price")
        top.append({"name": row.get("name"), "symbol": row.get("symbol"),
                    "weight_pct": _pct(row["value_today"] / listed_today) if listed_today else None,
                    "change_pct": _pct(row["value_today"] / row["period_value"] - 1.0)
                    if row.get("period_value") and row.get("priced") else None,
                    "fair_upside_pct": _pct(row["fair_per_share"] / price_now - 1.0)
                    if row.get("fair_per_share") and price_now else None,
                    "fy_upside_pct": _pct(fy[row["ins_code"]]["central"] / price_now - 1.0)
                    if row.get("ins_code") in fy and price_now else None})

    refinery_view = None
    refiner_value = sum(r["value_today"] for r in valued
                        if r.get("ins_code") in data["refiners"])
    if listed_today and refiner_value / listed_today >= REFINERY_SHARE:
        gap = sum(r["value_today"] * data["refiners"][r["ins_code"]]["gap"]
                  for r in valued if r.get("ins_code") in data["refiners"]) / refiner_value
        refinery_view = {"share_pct": _pct(refiner_value / listed_today),
                         "gap_pct": _pct(gap),
                         "symbols": sorted({data["refiners"][r["ins_code"]]["symbol"]
                                            for r in valued
                                            if r.get("ins_code") in data["refiners"]})}

    notes = []
    if record["period_end"] < data["expected_period"]:
        notes.append("پرتفوی %s است؛ گزارش ماه بعد هنوز گرفته نشده" % record["period_end"])
    covered = (forward or {}).get("covered_pct")
    if covered is not None and covered < COVERED_LOW_PCT:
        notes.append("ارزش بنیادی برای فقط %d٪ سهام صندوق هست؛ بقیه به قیمت امروز"
                     % round(covered))
    if fund["category"] == "leveraged" and exp.get("value") is None:
        notes.append("ضریب اهرم اندازه‌گیری نشد (رابطه‌ی قیمت واحد و پرتفوی ضعیف یا ناکافی)؛"
                     " ارزش آینده‌نگر واحد ساخته نشد")
    suspect = base["bubble_pct"] is not None and abs(base["bubble_pct"]) >= BUBBLE_SUSPECT_PCT
    if suspect:
        notes.append("فاصله‌ی قیمت و NAV (%+.0f٪) غیرعادی است؛ پیش از هر برداشتی NAV را "
                     "در سایت صندوق ببینید" % base["bubble_pct"])
    if today.get("unpriced"):
        notes.append("%d سهم پرتفوی قیمت امروز نداشت (به ارزش پایان ماه)" % today["unpriced"])

    central = forward_nav.get("central")
    base.update(
        available=True,
        period_end=record["period_end"], published_at=record.get("published_at"),
        tracing_no=record.get("tracing_no"),
        total_assets=record.get("total_assets"),
        stock_weight_pct=_pct(stock_weight),
        mix={k: _pct(v) for k, v in (record.get("mix") or {}).items()},
        holdings=len(record["rows"]),
        since_report_pct=_pct(listed_today / today["listed_period"] - 1.0)
        if today.get("listed_period") else None,
        priced_pct=_r(today.get("priced_pct"), 1),
        covered_pct=_r(covered, 1),
        stock_change_pct={k: _pct(v) for k, v in g.items()},
        exposure={"value": _r(exp.get("value"), 3), "method": exp.get("method"),
                  "beta": _r(exp.get("beta"), 3), "r2": _r(exp.get("r2"), 3),
                  "n": exp.get("n"), "source": exp.get("source"),
                  "agrees": exp.get("agrees")},
        forward_nav={k: _r(v, 0) for k, v in forward_nav.items()},
        nav_change_pct=_pct(central / nav - 1.0) if central and nav else None,
        upside_pct=_pct(central / price - 1.0) if central and price and not suspect else None,
        price_to_forward=_r(price / central, 3) if central and price and not suspect else None,
        price_suspect=suspect,
        forward_fy={"stock_change_pct": _pct(fy_g),
                    "forward_nav": _r(fy_nav, 0),
                    "nav_change_pct": _pct(fy_nav / nav - 1.0) if fy_nav and nav else None,
                    "upside_pct": _pct(fy_nav / price - 1.0)
                    if fy_nav and price and not suspect else None,
                    "covered_pct": _pct(fy_covered / listed_today) if listed_today else None},
        pe_trailing=_r(pe, 1), top=top, refinery=refinery_view, notes=notes)
    return base


# ==============================
# HOLDINGS AND INVESTMENT COMPANIES
# ==============================

def holdings():
    """Every company read by its portfolio: a holding by value, or an
    investment company with a NAV at today's prices."""

    import database
    import fundamental_outlook as fo

    codes = list(database.load_codal_portfolio_latest().keys())
    if not codes:
        return []
    batch = fo._inputs(codes)
    results = {}
    for code in codes:
        if code in batch["halted"] or code not in batch["instruments"]:
            continue
        try:
            result = fo._analyse_with(code, batch)
        except Exception:                                       # noqa: BLE001
            result = None
        if result:
            results[code] = result
    held = sorted({r.get("ins_code") for res in results.values()
                   for r in res.get("_valued") or () if r.get("ins_code")})
    fair = fo.fair_values(held) if held else {}
    out = []
    for code, result in results.items():
        fo.attach_forward(result, fair)
        v = result.get("valuation") or {}
        today = v.get("nav_today") or {}
        forward = v.get("nav_forward") or {}
        holding = fo.holding_by_value(result)
        if not (holding or (result.get("kind") == fo.FINANCIAL and today.get("per_share"))):
            continue
        inst = batch["instruments"].get(code) or {}
        price = v.get("price")
        out.append({
            "ins_code": code, "symbol": inst.get("symbol_fa"), "name": inst.get("name_fa"),
            "kind": "holding" if holding else "investment",
            "kind_fa": "هلدینگ (ارزش از پرتفوی)" if holding else "سرمایه‌گذاری",
            "price": price, "period_end": today.get("period_end"),
            "nav_today": _r(today.get("per_share"), 0),
            "price_to_nav": _r(today.get("price_to_nav"), 2),
            "forward": _r(forward.get("per_share"), 0),
            "price_to_forward": _r(forward.get("price_to_value"), 2),
            "upside_pct": _pct(forward["per_share"] / price - 1.0)
            if forward.get("per_share") and price else None,
            "covered_pct": _r(forward.get("covered_pct"), 1),
            "listed_share_pct": (result.get("fair_value") or {}).get("listed_share_pct"),
            "unlisted_share_pct": _r(today.get("unlisted_share_pct"), 1),
            "pe_reference": ((result.get("fair_value") or {}).get("pe_reference") or {}).get("upside_pct"),
        })
    out.sort(key=lambda r: (r["price_to_forward"] is None, r["price_to_forward"] or 0))
    return out


# ==============================
# THE REPORT
# ==============================

def _tehran(now=None):
    import outlook_forward_log as ofl
    return ofl.tehran(now)


def build(now=None, funds=None, with_holdings=True):
    """Today's read of every fund and holding. Reads the stores only."""

    import jalali

    moment = now or datetime.now(timezone.utc)
    local = _tehran(moment)
    data = inputs(funds)
    reads = [analyse_fund(f, data) for f in data["funds"]]
    ready = [r for r in reads if r.get("available")]
    ready.sort(key=lambda r: (r.get("upside_pct") is None, -(r.get("upside_pct") or 0),
                              -(r.get("nav_change_pct") or 0)))
    jy, jm, jd = jalali.today_jalali(local.date())
    report = {
        "date": local.date().isoformat(),
        "date_jalali": "%04d/%02d/%02d" % (jy, jm, jd),
        "built_at": moment.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "bill": data["bill"],
        "expected_period": data["expected_period"],
        "funds": ready,
        "waiting": [{"symbol": r["symbol"], "category_fa": r["category_fa"],
                     "why": r.get("why")} for r in reads if not r.get("available")],
        "counts": {"targets": len(reads), "read": len(ready),
                   "leveraged": sum(1 for r in ready if r["category"] == "leveraged"),
                   "with_forward": sum(1 for r in ready if r.get("upside_pct") is not None)},
        "holdings": holdings() if with_holdings else [],
    }
    return report


def fund_detail(ins_code):
    """One fund, as the panel's outlook view shows it (no fetch)."""

    fund = next((f for f in fp.targets() if f["ins_code"] == str(ins_code)), None)
    if not fund:
        return None
    data = inputs([fund])
    read = analyse_fund(fund, data)
    read["kind"] = "fund"
    read["bill"] = data["bill"]
    return read


def save(report):
    path = report_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False)
    os.replace(temp, path)
    return path


def load():
    try:
        with open(report_path(), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


# ---- HTML -------------------------------------------------------------------

def _n(value, digits=0):
    value = _f(value)
    if value is None:
        return "—"
    return "{:,.{d}f}".format(value, d=digits)


def _s(value, digits=0):
    value = _f(value)
    if value is None:
        return "—"
    return ("+" if value > 0 else "") + "{:,.{d}f}".format(value, d=digits)


def _e(text):
    import html
    return html.escape(str(text if text is not None else ""))


def render_html(report, font_url=None):
    """The report as one self-contained Persian page.

    font_url: where the page's font is read from. The file on disk by
    default, for the saved page and its PDF; the panel serves the page with
    its own /static/ path, since its policy allows no file: URL."""

    font = font_url or "file:///" + os.path.join(ROOT, "static", "fonts",
                                                 "VazirmatnFD-wght.woff").replace("\\", "/")
    bill = report.get("bill") or {}
    rows = []
    groups = (("leveraged", "صندوق‌های اهرمی"), ("equity", "صندوق‌های سهامی و بخشی"),
              ("mixed", "صندوق‌های مختلط"))
    for key, title in groups:
        funds = [f for f in report["funds"] if f["category"] == key]
        if not funds:
            continue
        rows.append('<h2>%s <span class="hint">(%d صندوق)</span></h2>' % (title, len(funds)))
        rows.append('<table><tr><th>نماد</th><th>قیمت</th><th>NAV</th><th>حباب</th>'
                    '<th>سهم سهام</th><th>تغییر سهام از گزارش</th><th>P/E پرتفوی</th>'
                    '<th>تغییر بنیادی سهام</th><th>ضریب حرکت</th><th>NAV آینده‌نگر <span class="hint">(نسبت به NAV)</span></th>'
                    '<th>نسبت به قیمت</th><th>پوشش</th><th>بزرگ‌ترین‌ها</th></tr>')
        for f in funds:
            ex = f.get("exposure") or {}
            ex_text = "—" if ex.get("value") is None else _n(ex["value"], 2)
            if ex.get("method") == "measured":
                ex_text += ' <span class="hint">(R² %s)</span>' % _n(ex.get("r2"), 2)
            elif ex.get("method") == "unmeasured":
                ex_text = '<span class="hint">اندازه‌گیری نشد</span>'
            fwd = f.get("forward_nav") or {}
            sc = f.get("stock_change_pct") or {}
            tops = "، ".join("%s %s٪" % (_e(t.get("symbol") or t.get("name")), _n(t.get("weight_pct"), 0))
                            for t in (f.get("top") or [])[:4])
            fy = f.get("forward_fy") or {}
            fy_text = ("<br><span class='hint'>با سود سال جاری: %s (%s٪)</span>"
                       % (_n(fy.get("forward_nav")), _s(fy.get("nav_change_pct"), 0))
                       if fy.get("forward_nav") else "")
            rows.append(
                "<tr><td><b>%s</b>%s</td><td>%s</td><td>%s</td><td class='%s'>%s٪</td>"
                "<td>%s٪</td><td>%s٪</td><td>%s</td><td>%s٪ <span class='hint'>(%s تا %s)</span></td>"
                "<td>%s</td><td>%s <span class='hint'>(%s٪)</span>%s</td><td class='%s'>%s٪</td><td>%s٪</td><td class='hint'>%s</td></tr>" % (
                    _e(f["symbol"]), (' <span class="hint">%s</span>' % _e(f["period_end"])),
                    _n(f.get("price")), _n(f.get("nav")),
                    "down" if (f.get("bubble_pct") or 0) > 0 else "up", _s(f.get("bubble_pct"), 1),
                    _n(f.get("stock_weight_pct"), 0), _s(f.get("since_report_pct"), 1),
                    _n(f.get("pe_trailing"), 1),
                    _s(sc.get("central"), 0), _s(sc.get("low"), 0), _s(sc.get("high"), 0),
                    ex_text, _n(fwd.get("central")), _s(f.get("nav_change_pct"), 0), fy_text,
                    "up" if (f.get("upside_pct") or 0) >= 0 else "down", _s(f.get("upside_pct"), 0),
                    _n(f.get("covered_pct"), 0), tops))
            extra = list(f.get("notes") or [])
            if f.get("refinery"):
                rv = f["refinery"]
                extra.insert(0, "پالایشگاه‌ها %s٪ سهام صندوق‌اند (%s)؛ مدل پالایشی (آزمون‌نشده) سود "
                             "امسالشان را به‌طور وزنی %s٪ نسبت به روش عمومی برآورد می‌کند" % (
                                 _n(rv["share_pct"], 0), "، ".join(rv["symbols"]), _s(rv["gap_pct"], 0)))
            if extra:
                rows.append('<tr class="note"><td></td><td colspan="12">%s</td></tr>'
                            % "<br>".join(_e(x) for x in extra))
        rows.append("</table>")

    hold = report.get("holdings") or []
    if hold:
        rows.append('<h2>هلدینگ‌ها و شرکت‌های سرمایه‌گذاری <span class="hint">(%d شرکت)</span></h2>'
                    % len(hold))
        rows.append("<table><tr><th>نماد</th><th>نوع</th><th>قیمت</th><th>NAV امروز</th>"
                    "<th>P/NAV</th><th>ارزش آینده‌نگر</th><th>نسبت به قیمت</th><th>پوشش</th>"
                    "<th>غیربورسی</th><th>پرتفوی</th></tr>")
        for h in hold:
            rows.append("<tr><td><b>%s</b></td><td class='hint'>%s</td><td>%s</td><td>%s</td>"
                        "<td>%s</td><td>%s</td><td class='%s'>%s٪</td><td>%s٪</td><td>%s٪</td>"
                        "<td class='hint'>%s</td></tr>" % (
                            _e(h["symbol"]), _e(h["kind_fa"]), _n(h.get("price")),
                            _n(h.get("nav_today")), _n(h.get("price_to_nav"), 2),
                            _n(h.get("forward")),
                            "up" if (h.get("upside_pct") or 0) >= 0 else "down",
                            _s(h.get("upside_pct"), 0), _n(h.get("covered_pct"), 0),
                            _n(h.get("unlisted_share_pct"), 0), _e(h.get("period_end"))))
        rows.append("</table>")

    waiting = report.get("waiting") or []
    counts = report.get("counts") or {}
    return """<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<title>گزارش صندوق‌ها و هلدینگ‌ها — %(date)s</title>
<style>
@font-face { font-family: "Vazirmatn FD"; src: url("%(font)s") format("woff"); font-weight: 100 900; }
body { font-family: "Vazirmatn FD", Tahoma, sans-serif; color: #14213d; margin: 24px; font-size: 12.5px; }
h1 { font-size: 20px; margin: 0 0 4px; } h2 { font-size: 15px; margin: 22px 0 6px; color: #1d4e89; }
table { border-collapse: collapse; width: 100%%; margin-top: 4px; }
th, td { border-bottom: 1px solid #d8dee9; padding: 4px 6px; text-align: right; vertical-align: top; }
th { background: #eef3fa; font-weight: 600; }
td:nth-child(n+2) { white-space: nowrap; } td:last-child { white-space: normal; }
.hint { color: #5b6b82; font-size: 11px; } .up { color: #11795a; } .down { color: #b3261e; }
tr.note td { color: #5b6b82; font-size: 11px; border-bottom: 1px solid #eef1f5; }
.box { background: #f6f8fb; border: 1px solid #d8dee9; border-radius: 8px; padding: 10px 14px; margin: 10px 0; }
</style></head><body>
<h1>صندوق‌ها و هلدینگ‌ها: ارزش از روی دارایی</h1>
<div class="hint">%(date_jalali)s — ساخته‌شده خودکار؛ %(read)d صندوق از %(targets)d خوانده شد،
%(fwd)d با ارزش آینده‌نگر. بازده اخزا %(bill)s٪.</div>
<div class="box">
<b>روش.</b> هر سهمی که صندوق یا هلدینگ نگه می‌دارد دو بار قیمت می‌خورد: با قیمت امروز، و با ارزش بنیادی خود ربات
(سود ۱۲ ماه گذشته × P/E صنعت). «تغییر بنیادی سهام» فاصله‌ی این دو است. «ضریب حرکت» می‌گوید واحد صندوق با هر ۱٪
حرکت سهامش چقدر حرکت می‌کند: در صندوق عادی سهم سهام از دارایی‌ها، در صندوق اهرمی شیب اندازه‌گیری‌شده‌ی بازده هفتگی
واحد روی بازده پرتفوی خودش (۱۵۰ جلسه‌ی اخیر). NAV آینده‌نگر = NAV امروز × (۱ + ضریب × تغییر بنیادی سهام).
زیر آن، «با سود سال جاری» همین حساب است با ارزش دیگری برای هر سهم: سود برآوردی سال جاری × میانه‌ی P/E آینده‌نگر
همان گروه (هر دو بر پایه‌ی برآورد، تا رشد یک سال دو بار شمرده نشود)؛ خطای برآورد سود هم به آن اضافه می‌شود.
در صنعت «فراورده‌های نفتی» پالایشگاه‌ها و روغن‌سازها دو گروه جدا حساب می‌شوند.
<b>آزمون‌نشده:</b> ارزش بنیادی‌ای که پشت این اعداد است در رتبه‌بندی شرکت‌ها از شاخص بهتر نبود (E30 تا E33)؛ این گزارش
توصیف است، نه پیشنهاد خرید. هر روز در دفتر پیش‌رو (FUND-FORWARD-v1) ثبت می‌شود تا روزی بشود سنجیدش.
</div>
%(body)s
%(waiting)s
</body></html>""" % {
        "date": _e(report["date"]), "date_jalali": _e(report["date_jalali"]), "font": font,
        "read": counts.get("read", 0), "targets": counts.get("targets", 0),
        "fwd": counts.get("with_forward", 0), "bill": _n(bill.get("rate_pct"), 1),
        "body": "\n".join(rows),
        "waiting": ('<p class="hint">در انتظار گزارش پرتفوی از کدال (%d صندوق): %s</p>'
                    % (len(waiting), "، ".join(_e(w["symbol"]) for w in waiting)))
        if waiting else ""}


def write_html(report):
    os.makedirs(REPORT_DIR, exist_ok=True)
    page = render_html(report)
    dated = os.path.join(REPORT_DIR, "funds_%s.html" % report["date"])
    latest = os.path.join(REPORT_DIR, "latest.html")
    for path in (dated, latest):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(page)
    return latest


# ---- the forward log --------------------------------------------------------

def log_entry(report, protocol_hash):
    funds = []
    for f in report.get("funds") or ():
        funds.append({"ins_code": f["ins_code"], "symbol": f["symbol"],
                      "price": _r(f.get("price"), 0), "nav": _r(f.get("nav"), 0),
                      "nav_date": f.get("nav_date"), "period_end": f.get("period_end"),
                      "forward_nav": f.get("forward_nav") or None,
                      "exposure": (f.get("exposure") or {}).get("value"),
                      "exposure_method": (f.get("exposure") or {}).get("method"),
                      "stock_change_pct": (f.get("stock_change_pct") or {}).get("central"),
                      "covered_pct": f.get("covered_pct"),
                      # Beside the protocol's reading, not instead of it
                      # (added 2026-12-05, after entry 1).
                      "forward_nav_fy": (f.get("forward_fy") or {}).get("forward_nav")})
    holds = [{"ins_code": h["ins_code"], "symbol": h["symbol"], "kind": h["kind"],
              "price": _r(h.get("price"), 0), "nav_today": h.get("nav_today"),
              "forward": h.get("forward"), "covered_pct": h.get("covered_pct")}
             for h in report.get("holdings") or ()]
    funds.sort(key=lambda r: r["ins_code"])
    holds.sort(key=lambda r: r["ins_code"])
    # What "the bot's fundamental value" meant on the day: from the second
    # entry on, the oil-products industry is two peer groups (refineries,
    # lubricants and the rest; fundamental_outlook.SPLIT_SECTORS).
    return {"spec": SPEC, "date": report["date"], "logged_at": report["built_at"],
            "protocol_sha256": protocol_hash, "fair_peers": FAIR_PEERS,
            "funds": funds, "holdings": holds}


def log_once(report, log_path=None, protocol_path=None):
    """Append the report's entry, once a Tehran date. Never raises."""

    import outlook_forward_log as ofl

    log_path = log_path or LOG_PATH
    if os.path.abspath(log_path) == os.path.abspath(LOG_PATH) and ofl._suite_running():
        return "fund forward log: the test suite never writes the live log"
    try:
        with ofl._WriterLock(log_path) as lock:
            if lock is None:
                return "fund forward log: another writer holds the log"
            digest = ofl.protocol_sha256(protocol_path or PROTOCOL_PATH)
            if digest is None:
                return "fund forward log: protocol file missing; nothing logged"
            rows = ofl.read_log(log_path)
            chain = ofl.verify_chain(rows, genesis=GENESIS)
            if not chain["intact"]:
                return "fund forward log: REFUSING a broken chain (entry %s)" % chain["broken_at"]
            if rows and rows[0].get("protocol_sha256") != digest:
                return "fund forward log: REFUSING -- the protocol changed since entry 1"
            if any(r.get("date") == report["date"] for r in rows):
                return "fund forward log: %s already logged" % report["date"]
            entry = log_entry(report, digest)
            if not entry["funds"] and not entry["holdings"]:
                return "fund forward log: nothing to log"
            prev = rows[-1]["entry_hash"] if rows else GENESIS
            entry["entry_hash"] = ofl.entry_hash(prev, entry)
            os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(ofl.canonical(entry) + "\n")
            return "fund forward log: logged %s, %d funds, %d holdings" % (
                report["date"], len(entry["funds"]), len(entry["holdings"]))
    except Exception as exc:                                    # noqa: BLE001
        return "fund forward log failed: %s: %s" % (type(exc).__name__, str(exc)[:160])


# ---- once a day ---------------------------------------------------------------

def daily(verbose=False, now=None, force=False, fetch=True, pdf=True):
    """NAV and bars from TSETMC, then the report, its page, PDF and log.
    Once a Tehran date, after the close. Never raises; returns a message."""

    import outlook_forward_log as ofl

    def out(message):
        if verbose:
            print(message, flush=True)
        return message

    if ofl._suite_running():
        return out("fund report: not from the test suite")
    moment = now or datetime.now(timezone.utc)
    local = _tehran(moment)
    if not force and (local.hour, local.minute) < DAILY_AFTER:
        return out("fund report: before the close")
    today = local.date().isoformat()
    if not force and _stamped() == today:
        return out("fund report: %s already built" % today)
    import codal_monthly
    lock = codal_monthly._single_instance("fund_report.lock")
    if lock is None:
        return out("fund report: another build is running")
    try:
        if fetch:
            try:
                out("fund NAV: %d rows" % fp.record_nav())
            except Exception as exc:                            # noqa: BLE001
                out("fund NAV failed: %s" % exc)
            try:
                fp.update_bars(verbose=verbose)
            except Exception as exc:                            # noqa: BLE001
                out("fund bars failed: %s" % exc)
        report = build(now=moment)
        save(report)
        _stamp(today)
        page = write_html(report)
        if pdf:
            try:
                import stock_report
                stock_report.html_to_pdf(open(page, encoding="utf-8").read(),
                                         os.path.join(REPORT_DIR, "latest.pdf"))
            except Exception as exc:                            # noqa: BLE001
                out("fund report PDF failed: %s" % exc)
        out(log_once(report))
        return out("fund report: %s, %d funds (%d with a forward value), %d holdings" % (
            report["date"], report["counts"]["read"], report["counts"]["with_forward"],
            len(report["holdings"])))
    except Exception as exc:                                    # noqa: BLE001
        return out("fund report failed: %s: %s" % (type(exc).__name__, str(exc)[:200]))
    finally:
        lock.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--daily", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--symbol")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:                                           # noqa: BLE001
        pass
    if args.symbol:
        import persian
        want = persian.normalize(args.symbol)
        fund = next((f for f in fp.targets() if persian.normalize(f["symbol"] or "") == want), None)
        if not fund:
            print("not a fund read here: %s" % args.symbol)
            return 1
        print(json.dumps(fund_detail(fund["ins_code"]), ensure_ascii=False, indent=1))
        return 0
    if args.daily:
        message = daily(verbose=True, force=args.force)
        return 0 if "failed" not in message else 1
    report = build()
    save(report)
    print(write_html(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
