"""Refineries: the feed discount, the crack spread, and a forward profit read.

WHY THIS EXISTS
---------------
The owner (2026-11-26) asked for the six listed refineries (شپنا، شبندر، شتران،
شبریز، شراز، شاوان) to be read the way their business works: a refinery
earns the discount NIOC gives on its crude, plus the crack -- what its
products fetch above the crude's reference price. The generic outlook
(fundamental_outlook) multiplies the remaining sales by the trailing
margin, so it carried the exceptional Tir-Shahrivar 1405 margins into a
second half priced under a freeze. The model and its test were reported
that day; the owner approved points 1-4 of the proposal on 2026-12-05.

THE RULE (refinery_rules.json, by period, with sources)
-------------------------------------------------------
    feed $/bbl   = k x (benchmark - D)        k = 0.95; D by crude type
    products     = FOB Persian Gulf, no k     (or frozen, by period)
    rial         = the exchange-centre rate of the month (tgju "nima")
    discount     = benchmark - feed = feed x (1/k - 1) + D
    crack        = margin - discount          margin = (sales - purchases) / bbl

The discount is what the pricing rule gives; the crack is what is left of
the margin over the crude at its full reference price. Under a freeze
"benchmark" is the frozen dollar price, not the market's.

THE FORECAST (untested -- shown beside the generic number, never instead)
------------------------------------------------------------------------
The proposal of 2026-11-26, generalised:
  * the margin for the months still to come is the gross profit per barrel
    of the newest statement quarter priced the way the current period is
    priced (a freeze now: Q1 1405), at that quarter's own exchange rate,
    moved by the change in D since (the Mehr 1405 resolution's cut);
  * the volume is the months already reported where they are, else the
    median of the last three reported months;
  * the rate is the month's own where it has passed, else today's;
  * net profit keeps the share of gross profit it kept in the latest
    statement (owners' or total profit, clipped to 0.3..1);
  * the year = the latest statement's year-to-date net profit plus the
    rest; the next twelve months the same per-month read from the month
    after the newest monthly report.
An indicative test on 34 past statements (2026-11-26) gave a naive
structural forecast a median error of 30-35% against the generic method's
19.5%, which is why nothing here replaces the generic estimate. Both are
written to backtest_output/refinery_forward_log.jsonl every day, so the
1405 statements (Tir 1406) can say which was nearer.

NO NETWORK
----------
Reads the fundamental store, the stored dollar file and the raw Codal
archive (for a refinery's whole product slate: the store keeps twelve
products, Isfahan files forty). Nothing is fetched.
"""

import json
import os
import statistics

import jalali

ROOT = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(ROOT, "refinery_rules.json")

BBL_PER_M3 = 6.28981
CRUDE_WORDS = ("نفت خام",)
CONDENSATE_WORDS = ("میعانات",)

# A window whose feed volume implies a throughput outside this share of
# nameplate is read in another unit (شبریز's 1404 column of its Mehr 1405
# report reads 2.6 billion m3) and is not used.
PLAUSIBLE_UTILISATION = (0.05, 3.0)
# A month's margin outside this band ($/bbl) is a filing artefact, not a
# refinery's month.
PLAUSIBLE_MARGIN_USD = (-60.0, 80.0)
KEEP_BOUNDS = (0.3, 1.0)
RECENT_MONTHS = 3
RATE_OBSERVATIONS = 10
CONVERSION_BOUNDS_USD = (0.0, 10.0)
RATE_SCENARIOS = (-0.10, 0.10, 0.20)
# The base quarter's barrels are the year's average throughput x its days
# when its months are not stored; past this gap between that average and
# the recent run, the quarter's margin per barrel is not trusted.
UNEVEN_RUNS = 0.20

PRODUCT_GROUPS = (
    ("gasoline", "بنزین", ("بنزین",)),
    # Filed spellings seen 2026-12-05: «نفت گار» (شتران) and «نفت و گاز بورو»
    # (شبریز, Euro-grade) are gas oil.
    ("gasoil", "نفت گاز", ("نفت گاز", "نفت گار", "گازوئیل", "بورو", "یورو", "دیزل")),
    ("fuel_oil", "نفت کوره", ("نفت کوره", "کوره")),
    ("kero_jet", "نفت سفید و سوخت جت", ("نفت سفید", "سوخت جت", "جت", "ATK")),
    ("lpg", "گاز مایع", ("گاز مایع", "پروپان", "بوتان")),
    ("naphtha", "نفتا", ("نفتا", "هیدرو کربور", "هیدروکربور", "پلتفرمیت")),
    ("bitumen", "قیر و وکیوم باتوم", ("وکیوم", "قیر", "باتوم")),
    ("base_oil", "روغن پایه", ("روغن", "لوبکات")),
)


# ==============================
# RULES AND TIME
# ==============================

def load_rules(path=None):
    with open(path or RULES_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def refinery_for(ins_code, rules=None):
    """The rules' entry for one company, or None for a non-refinery."""

    rules = rules or load_rules()
    for ref in rules.get("refineries") or ():
        if str(ref.get("ins_code")) == str(ins_code):
            return ref
    return None


def _ymd(text):
    y, m, d = (int(p) for p in str(text).split("/")[:3])
    return y, m, d


def _ym(text):
    y, m = (int(p) for p in str(text).split("/")[:2])
    return y, m


def ym_label(ym):
    return "%04d/%02d" % ym


def month_days(y, m):
    if m <= 6:
        return 31
    if m <= 11:
        return 30
    return 30 if jalali.is_jalali_leap(y) else 29


def months_after(ym, count):
    return [jalali.add_months(ym[0], ym[1], k) for k in range(1, count + 1)]


def regime_days(rules, y, m):
    """[(regime, days)] for the days of one Jalali month each regime holds."""

    out = []
    last = month_days(y, m)
    for regime in rules.get("regimes") or ():
        start = _ymd(regime["from"])
        end = _ymd(regime["to"]) if regime.get("to") else (9999, 12, 31)
        lo = max(start, (y, m, 1))
        hi = min(end, (y, m, last))
        if lo > hi:
            continue
        days = hi[2] - lo[2] + 1 if (lo[0], lo[1]) == (hi[0], hi[1]) == (y, m) else 0
        if days > 0:
            out.append((regime, days))
    return out


def regime_of(rules, y, m):
    """The regime holding most of the month's days, or None."""

    spans = regime_days(rules, y, m)
    return max(spans, key=lambda s: s[1])[0] if spans else None


def crude_d(regime, crude):
    d = regime.get("discount_usd") or {}
    if crude == "mixed":
        return (float(d.get("light", 0)) + float(d.get("heavy", 0))) / 2
    return float(d.get(crude if crude in ("light", "heavy") else "light", 0))


def discount_terms(rules, months, crude, cond_share):
    """(D, 1/k - 1), weighted by the days of `months` each regime holds."""

    total = d_sum = k_sum = 0.0
    cs = cond_share or 0.0
    for y, m in months:
        for regime, days in regime_days(rules, y, m):
            d = (1 - cs) * crude_d(regime, crude) + cs * float(
                (regime.get("discount_usd") or {}).get("condensate", 0))
            k = float(regime.get("feed_factor") or 1.0)
            d_sum += d * days
            k_sum += (1.0 / k - 1.0) * days
            total += days
    if not total:
        return None, None
    return d_sum / total, k_sum / total


def window_months(period_end, column):
    """The Jalali months one column of a monthly report covers (the fiscal
    year ends in Esfand for all six refineries)."""

    y, m = _ym(period_end)
    if column == "month":
        return [(y, m)]
    months = [(y, k) for k in range(1, m + 1)]
    if column == "ytd_prev":
        months = [(yy - 1, mm) for yy, mm in months]
    return months


# ==============================
# RATES
# ==============================

def monthly_rates(series):
    """{'YYYY/MM': average} from fx.py's [(gregorian, jalali, value)]."""

    buckets = {}
    for row in series or ():
        try:
            key, value = str(row[1])[:7], float(row[2])
        except (IndexError, TypeError, ValueError):
            continue
        if value > 0:
            buckets.setdefault(key, []).append(value)
    return {k: sum(v) / len(v) for k, v in buckets.items()}


def rate_over(rates, months):
    vals = [rates[ym_label(ym)] for ym in months if ym_label(ym) in rates]
    return sum(vals) / len(vals) if vals else None


def rate_now(series):
    """(today's level, its Jalali date): the mean of the newest observations."""

    rows = [r for r in series or () if r and len(r) >= 3 and r[2]]
    if not rows:
        return None, None
    tail = rows[-RATE_OBSERVATIONS:]
    return sum(float(r[2]) for r in tail) / len(tail), str(rows[-1][1])


# ==============================
# ONE WINDOW OF ONE MONTHLY REPORT
# ==============================

def _has(name, words):
    name = str(name or "").replace("ي", "ی").replace("ك", "ک")
    return any(w in name for w in words)


def feed_of(report, column):
    """(crude m3, condensate m3, feed rials) from the purchase table."""

    crude = cond = rials = 0.0
    for item in report.get("purchase_items") or ():
        v = item.get(column) or {}
        qty, amount = v.get("sales_qty") or 0.0, v.get("amount") or 0.0
        if _has(item.get("name"), CONDENSATE_WORDS):
            cond += qty
            rials += amount
        elif _has(item.get("name"), CRUDE_WORDS):
            crude += qty
            rials += amount
    return crude, cond, rials


def read_window(report, column, ref, rules, rates, bbl_per_m3=BBL_PER_M3):
    """The economics of one column (month / ytd / ytd_prev) of one report.

    {"readable": False, "why": ...} when the volume, the rate or the totals
    are not there or not believable.
    """

    months = window_months(report["period_end"], column)
    out = {"column": column, "period_end": report.get("period_end"),
           "months": [ym_label(ym) for ym in months], "readable": False}
    crude, cond, feed_rials = feed_of(report, column)
    sales = (report.get("sales") or {}).get(column)
    purchases = (report.get("purchases") or {}).get(column)
    bbl = (crude + cond) * bbl_per_m3
    days = sum(month_days(*ym) for ym in months)
    if not bbl or sales is None or purchases is None:
        out["why"] = "حجم خوراک یا جمع فروش و خرید در گزارش نیست"
        return out
    kbd = bbl / days / 1e3
    nameplate = float(ref.get("nameplate_kbd") or 0)
    util = kbd / nameplate if nameplate else None
    if util is not None and not PLAUSIBLE_UTILISATION[0] <= util <= PLAUSIBLE_UTILISATION[1]:
        out["why"] = "حجم خوراک با ظرفیت نمی‌خواند (واحد دیگری گزارش شده)"
        out["kbd_raw"] = kbd
        return out
    rate = rate_over(rates, months)
    if not rate:
        out["why"] = "نرخ مرکز مبادله‌ی این ماه‌ها ذخیره نشده"
        return out
    cond_share = cond / (crude + cond)
    feed_usd = feed_rials / bbl / rate
    margin_usd = (sales - purchases) / bbl / rate
    if not PLAUSIBLE_MARGIN_USD[0] <= margin_usd <= PLAUSIBLE_MARGIN_USD[1]:
        out["why"] = "حاشیه‌ی این دوره باورپذیر نیست"
        return out
    d, kterm = discount_terms(rules, months, ref.get("crude"), cond_share)
    discount = feed_usd * kterm + d
    regimes = []
    for ym in months:
        reg = regime_of(rules, *ym)
        if reg and (not regimes or regimes[-1] != reg["key"]):
            regimes.append(reg["key"])
    out.update(readable=True, bbl=bbl, days=days, kbd=kbd, utilisation=util,
               cond_share=cond_share, rate=rate, feed_usd=feed_usd,
               sales_usd=sales / bbl / rate, margin_usd=margin_usd,
               discount_usd=discount, crack_usd=margin_usd - discount,
               d_usd=d, margin_rials=sales - purchases,
               discount_rials=discount * bbl * rate,
               crack_rials=(margin_usd - discount) * bbl * rate,
               regimes=regimes)
    return out


# ==============================
# STATEMENTS
# ==============================

def _profit(items):
    items = items or {}
    owners = items.get("net_profit_owners")
    return owners if owners is not None else items.get("net_profit")


def statement_quarters(statements):
    """Quarters from the cumulative statements, newest first.

    Q1 is the 3-month statement; Qn the n*3-month one less the (n-1)*3-month
    one of the same fiscal year and basis. Fiscal years end in Esfand.
    """

    by_key = {}
    for row in statements or ():
        try:
            y, m = _ym(row["period_end"])
        except (KeyError, ValueError, TypeError):
            continue
        months = int(row.get("period_months") or 0)
        if months not in (3, 6, 9, 12) or m != months:
            continue
        by_key[(y, months)] = row
    out = []
    for (y, months), row in by_key.items():
        items = row.get("items") or {}
        gp, np_ = items.get("gross_profit"), _profit(items)
        if gp is None or np_ is None:
            continue
        if months > 3:
            prev = by_key.get((y, months - 3))
            if not prev or bool(prev.get("consolidated")) != bool(row.get("consolidated")):
                continue
            p_items = prev.get("items") or {}
            if p_items.get("gross_profit") is None or _profit(p_items) is None:
                continue
            gp -= p_items["gross_profit"]
            np_ -= _profit(p_items)
        q = months // 3
        out.append({"fiscal_year": y, "quarter": q, "end": row["period_end"],
                    "months": [(y, k) for k in range(months - 2, months + 1)],
                    "gross_profit": gp, "net_profit": np_})
    out.sort(key=lambda r: (r["fiscal_year"], r["quarter"]), reverse=True)
    return out


def latest_statement(statements):
    rows = [r for r in statements or () if r.get("items")]
    if not rows:
        return None
    rows.sort(key=lambda r: (str(r["period_end"]), int(r.get("period_months") or 0)),
              reverse=True)
    return rows[0]


# ==============================
# ONE REFINERY
# ==============================

def _median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _quarter_volume(quarter, by_month, ytd_kbd):
    """(barrels, approximate?) of a quarter: its months' reports where all
    three are stored, else the fiscal year-to-date throughput x its days."""

    rows = [by_month.get(ym_label(ym)) for ym in quarter["months"]]
    if all(r and r.get("readable") for r in rows):
        return sum(r["bbl"] for r in rows), False
    if not ytd_kbd:
        return None, True
    return ytd_kbd * 1e3 * sum(month_days(*ym) for ym in quarter["months"]), True


def _quarter_margin(quarter, rules, rates, ref, by_month, ytd_kbd, cond_share,
                    feed_usd, target):
    """Gross profit $/bbl of one statement quarter, moved to the discount of
    the `target` regime months."""

    bbl, approx = _quarter_volume(quarter, by_month, ytd_kbd)
    rate = rate_over(rates, quarter["months"])
    if not bbl or not rate:
        return None
    gp_usd = quarter["gross_profit"] / bbl / rate
    d_q, k_q = discount_terms(rules, quarter["months"], ref.get("crude"), cond_share)
    d_t, k_t = discount_terms(rules, target, ref.get("crude"), cond_share)
    if d_q is None or d_t is None:
        return None
    shift = (d_t - d_q) + (feed_usd or 0.0) * (k_t - k_q)
    pricing = {regime_of(rules, *ym)["pricing"] for ym in quarter["months"]
               if regime_of(rules, *ym)}
    return {"label": "فصل %d سال %d" % (quarter["quarter"], quarter["fiscal_year"]),
            "end": quarter["end"], "gp_usd": gp_usd, "shift_usd": shift,
            "margin_usd": gp_usd + shift, "rate": rate, "bbl": bbl,
            "volume_approx": approx,
            "pricing": sorted(pricing)}


def analyse(ref, reports, statements, rules, rate_series, price=None, shares=None,
            generic=None, slate=None):
    """The full read of one refinery. Pure: every input is passed in.

    `reports` are codal_monthly.load()'s records (newest first, the latest
    correction of each month), `statements` load_metrics' rows, `rate_series`
    fx.py's nima series, `generic` the generic outlook's {"fy", "profit",
    "eps"} for the same company, `slate` product_slate()'s answer.
    """

    bbl_per_m3 = float(rules.get("barrels_per_m3") or BBL_PER_M3)
    rates = monthly_rates(rate_series)
    now_rate, now_date = rate_now(rate_series)
    out = {"ins_code": str(ref["ins_code"]), "symbol": ref.get("symbol"),
           "name": ref.get("name"), "nameplate_kbd": ref.get("nameplate_kbd"),
           "crude": ref.get("crude"), "note": ref.get("note"),
           "rate_now": now_rate, "rate_date": now_date, "available": False}
    reports = [r for r in reports or () if r.get("period_end")]
    if not reports:
        out["why"] = "گزارش ماهانه‌ای ذخیره نشده"
        return out

    # ---- month by month, oldest first ----
    months = []
    for rep in sorted(reports, key=lambda r: r["period_end"]):
        w = read_window(rep, "month", ref, rules, rates, bbl_per_m3)
        reg = regime_of(rules, *_ym(rep["period_end"]))
        w["regime"] = reg["key"] if reg else None
        w["regime_label"] = reg["label"] if reg else None
        months.append(w)
    by_month = {w["months"][0]: w for w in months}
    newest = reports[0]
    ytd = read_window(newest, "ytd", ref, rules, rates, bbl_per_m3)
    prev = read_window(newest, "ytd_prev", ref, rules, rates, bbl_per_m3)
    out.update(months=months, ytd=ytd, ytd_prev=prev,
               latest_report=newest["period_end"], slate=slate)

    readable = [w for w in months if w.get("readable")]
    recent = readable[-RECENT_MONTHS:]
    kbd_recent = _median([w["kbd"] for w in recent])
    ytd_kbd = ytd.get("kbd") if ytd.get("readable") else None
    cond_share = ((ytd.get("cond_share") if ytd.get("readable") else None)
                  or (recent[-1]["cond_share"] if recent else 0.0))
    feed_usd = (ytd.get("feed_usd") if ytd.get("readable") else None) or \
        (recent[-1]["feed_usd"] if recent else None)
    out.update(kbd_recent=kbd_recent,
               utilisation_recent=(kbd_recent / ref["nameplate_kbd"]
                                   if kbd_recent and ref.get("nameplate_kbd") else None))

    # ---- the statement the year builds on ----
    stmt = latest_statement(statements)
    if not stmt or not kbd_recent or not now_rate:
        out["why"] = ("صورت مالی ذخیره نشده" if not stmt else
                      "حجم خوراک ماه‌های اخیر خوانا نیست" if not kbd_recent else
                      "نرخ مرکز مبادله ذخیره نشده")
        return out
    s_ym = _ym(stmt["period_end"])
    s_months = int(stmt.get("period_months") or 0)
    items = stmt.get("items") or {}
    gp_ytd, np_ytd = items.get("gross_profit"), _profit(items)
    if s_months == 12:
        fiscal_year, np_known = s_ym[0] + 1, 0.0
    else:
        fiscal_year, np_known = s_ym[0], np_ytd
    if shares is None and items.get("capital"):
        shares = items["capital"] / 1000.0
    keep = None
    if gp_ytd and gp_ytd > 0 and np_ytd is not None:
        keep = _clip(np_ytd / gp_ytd, *KEEP_BOUNDS)
    if keep is None or np_known is None or not shares:
        out["why"] = "سود ناخالص یا خالص یا تعداد سهم در صورت مالی نیست"
        return out

    rest = [(fiscal_year, k) for k in range(1, 13)] if s_months == 12 else \
        months_after(s_ym, 12 - s_months)
    first_new = jalali.add_months(*_ym(newest["period_end"]), 1)
    current = regime_of(rules, *first_new)
    if not current:
        out["why"] = "قاعده‌ی قیمت‌گذاری ماه جاری در جدول قاعده‌ها نیست"
        return out
    ahead12 = months_after(_ym(newest["period_end"]), 12)

    # ---- the margin: newest quarter priced as now, moved to today's D ----
    quarters = statement_quarters(statements)
    base = None
    same = [q for q in quarters
            if all((regime_of(rules, *ym) or {}).get("pricing") == current["pricing"]
                   for ym in q["months"])]
    for q in same + [q for q in quarters if q not in same]:
        base = _quarter_margin(q, rules, rates, ref, by_month, ytd_kbd, cond_share,
                               feed_usd, [first_new])
        if base:
            base["same_pricing"] = q in same
            break
    if not base:
        out["why"] = "فصلی با سود ناخالص و حجم خوانا پیدا نشد"
        return out

    def year_profit(margin_usd, rate_factor=1.0, from_month=None):
        """Net profit of the months in `rest`; a month already reported keeps
        its volume and rate, the others take the recent run and `rate_factor`
        x today's rate. `from_month` applies the margin from then on only and
        the base margin before it."""

        total = 0.0
        for ym in rest:
            w = by_month.get(ym_label(ym))
            m_usd = margin_usd if (from_month is None or ym >= from_month) else base["margin_usd"]
            if w and w.get("readable"):
                total += m_usd * w["bbl"] * w["rate"]
            else:
                total += m_usd * kbd_recent * 1e3 * month_days(*ym) * now_rate * rate_factor
        return total * keep

    def twelve(margin_usd, rate_factor=1.0):
        return sum(margin_usd * kbd_recent * 1e3 * month_days(*ym) * now_rate * rate_factor
                   for ym in ahead12) * keep

    rest_np = year_profit(base["margin_usd"])
    fy_np = np_known + rest_np
    next12 = twelve(base["margin_usd"])

    # Why the number may not hold: the base quarter's barrels were spread
    # from the year's average while the year's runs were uneven (a stop, an
    # overhaul), or the rules of the current period are not confirmed.
    warnings = []
    uneven = (base["volume_approx"] and ytd_kbd and kbd_recent and
              abs(ytd_kbd - kbd_recent) / kbd_recent > UNEVEN_RUNS)
    if uneven:
        warnings.append("حجم خوراک %s تقریبی است (میانگین امسال %.0f در برابر %.0f هزار "
                        "بشکه در روز در ماه‌های اخیر)؛ حاشیه‌ی هر بشکه‌ی آن، و عدد مدل، "
                        "قابل اتکا نیست" % (base["label"], ytd_kbd, kbd_recent))
    if not base.get("same_pricing"):
        warnings.append("فصلی با همین شیوه‌ی قیمت‌گذاری در صورت‌ها نیست؛ حاشیه از %s است"
                        % base["label"])
    if not current.get("confirmed"):
        warnings.append("قاعده‌ی دوره‌ی جاری (%s) از یادداشت‌های صورت مالی تأیید نشده"
                        % current["label"])
    out.update(warnings=warnings, reliable=not uneven)
    out.update(
        available=True, fiscal_year=fiscal_year, fy=ym_label((fiscal_year, 12)),
        statement={"period_end": stmt["period_end"], "months": s_months,
                   "consolidated": bool(stmt.get("consolidated")),
                   "net_profit": np_ytd, "gross_profit": gp_ytd},
        keep=keep, shares=shares, price=price, base=base,
        regime={"key": current["key"], "label": current["label"],
                "pricing": current["pricing"], "confirmed": bool(current.get("confirmed"))},
        rest_months=[ym_label(ym) for ym in rest],
        rest_reported=[ym_label(ym) for ym in rest
                       if (by_month.get(ym_label(ym)) or {}).get("readable")],
        profit={"known": np_known, "rest": rest_np, "fiscal_year": fy_np,
                "next12": next12},
        eps={"fiscal_year": fy_np / shares, "next12": next12 / shares},
        pe={"fiscal_year": price / (fy_np / shares) if price and fy_np > 0 else None,
            "next12": price / (next12 / shares) if price and next12 > 0 else None})

    # ---- scenarios ----
    scen = []
    future = [ym for ym in rest if not (by_month.get(ym_label(ym)) or {}).get("readable")]
    for f in RATE_SCENARIOS:
        fy = np_known + year_profit(base["margin_usd"], rate_factor=1 + f)
        scen.append({"key": "rate%+d" % round(f * 100),
                     "label": "نرخ مرکز مبادله %+d٪ از امروز" % round(f * 100),
                     "eps_fy": fy / shares,
                     "eps_next12": twelve(base["margin_usd"], 1 + f) / shares})
    per_usd_fy = (year_profit(base["margin_usd"] + 1) - rest_np) / shares
    per_usd_12 = (twelve(base["margin_usd"] + 1) - next12) / shares
    out["per_usd"] = {"fiscal_year": per_usd_fy, "next12": per_usd_12}

    # The margins the current regime's own months showed, less the cost of
    # turning crude into products measured a year earlier (gross margin
    # less gross profit over the same months of the prior year; this
    # year's own gap is swollen by stock bought before the price rise).
    in_regime = [w for w in readable if w.get("regime") == current["key"]]
    if in_regime:
        bbl_r = sum(w["bbl"] for w in in_regime)
        out["current_months"] = {
            "months": [w["months"][0] for w in in_regime],
            **{k: sum(w[k] * w["bbl"] for w in in_regime) / bbl_r
               for k in ("margin_usd", "discount_usd", "crack_usd", "feed_usd")}}
    conv = conversion_usd(statements, reports, ref, rules, rates, bbl_per_m3,
                          stmt)
    out["conversion_usd"] = conv
    if in_regime and conv is not None:
        bbl_r = sum(w["bbl"] for w in in_regime)
        measured = sum(w["margin_usd"] * w["bbl"] for w in in_regime) / bbl_r - conv
        scen.append({"key": "measured",
                     "label": "حاشیه‌ی واقعی %s (%s)، منهای هزینه‌ی تبدیل"
                              % ("ماه" if len(in_regime) == 1 else "%d ماه" % len(in_regime),
                                 "، ".join(w["months"][0] for w in in_regime)),
                     "margin_usd": measured,
                     "eps_fy": (np_known + year_profit(measured, from_month=None)) / shares,
                     "eps_next12": twelve(measured) / shares})
    # The freeze lifted from the next month: the newest quarter priced at
    # Platts, moved to today's D.
    platts = [q for q in quarters
              if all((regime_of(rules, *ym) or {}).get("pricing") == "platts"
                     for ym in q["months"])]
    if current["pricing"] != "platts" and platts:
        lifted = _quarter_margin(platts[0], rules, rates, ref, by_month, ytd_kbd,
                                 cond_share, feed_usd, [first_new])
        if lifted:
            scen.append({"key": "lifted",
                         "label": "لغو قیمت ثابت از ماه آینده، با حاشیه‌ی %s" % lifted["label"],
                         "margin_usd": lifted["margin_usd"],
                         "eps_fy": (np_known + year_profit(lifted["margin_usd"],
                                                           from_month=first_new)) / shares,
                         "eps_next12": twelve(lifted["margin_usd"]) / shares})
    out["scenarios"] = scen

    # What the current regime's change of D does to the year, per share:
    # its months in the forecast year at the old regime's D instead.
    before = regime_before(rules, current)
    if before:
        d_new, _ = discount_terms(rules, [first_new], ref.get("crude"), cond_share)
        d_old = (1 - cond_share) * crude_d(before, ref.get("crude")) + cond_share * float(
            (before.get("discount_usd") or {}).get("condensate", 0))
        cut = d_new - d_old
        if abs(cut) > 1e-9:
            regime_months = [ym for ym in rest
                             if (regime_of(rules, *ym) or {}).get("key") == current["key"]]
            effect = 0.0
            for ym in regime_months:
                w = by_month.get(ym_label(ym))
                if w and w.get("readable"):
                    effect += cut * w["bbl"] * w["rate"]
                else:
                    effect += cut * kbd_recent * 1e3 * month_days(*ym) * now_rate
            out["d_change"] = {"usd": cut, "from": before["label"], "to": current["label"],
                               "eps_fy": effect * keep / shares,
                               "eps_next12": cut * kbd_recent * 1e3 * now_rate * keep *
                               sum(month_days(*ym) for ym in ahead12) / shares}

    # The year so far, per share, before conversion costs and tax: the part
    # of the gross refining margin the discount explains and the crack.
    if ytd.get("readable"):
        out["ytd_split"] = {"discount_eps": ytd["discount_rials"] / shares,
                            "crack_eps": ytd["crack_rials"] / shares,
                            "months": ytd["months"]}

    if generic:
        out["generic"] = dict(generic)
        g_eps = generic.get("eps")
        if g_eps and generic.get("fy") == out["fy"]:
            out["generic"]["gap_pct"] = (out["eps"]["fiscal_year"] / g_eps - 1) * 100
    return out


def regime_before(rules, regime):
    regimes = sorted(rules.get("regimes") or (), key=lambda r: _ymd(r["from"]))
    for i, r in enumerate(regimes):
        if r["key"] == regime["key"] and i > 0:
            return regimes[i - 1]
    return None


def conversion_usd(statements, reports, ref, rules, rates, bbl_per_m3, stmt):
    """$/bbl between the gross refining margin and gross profit, over the
    prior year's months matching the latest statement, or None."""

    if not stmt or int(stmt.get("period_months") or 0) in (0, 12):
        return None
    y, m = _ym(stmt["period_end"])
    rep = next((r for r in reports if _ym(r["period_end"]) == (y, m)), None)
    prior = next((r for r in statements or ()
                  if _ym(r["period_end"]) == (y - 1, m)
                  and int(r.get("period_months") or 0) == int(stmt["period_months"])),
                 None)
    if not rep or not prior:
        return None
    w = read_window(rep, "ytd_prev", ref, rules, rates, bbl_per_m3)
    gp = (prior.get("items") or {}).get("gross_profit")
    if not w.get("readable") or gp is None:
        return None
    value = (w["margin_rials"] - gp) / w["bbl"] / w["rate"]
    if not CONVERSION_BOUNDS_USD[0] <= value <= CONVERSION_BOUNDS_USD[1]:
        return None
    return value


# ==============================
# THE WHOLE PRODUCT SLATE (from the raw archive)
# ==============================

def product_group(name):
    """(key, label) of a product's group. A fuel named for its sulphur
    content («نفت گاز با گوگرد کمتر از 10PPM») is the fuel; only sulphur
    itself is sulphur."""

    n = str(name or "").replace("ي", "ی").replace("ك", "ک")
    for key, label, words in PRODUCT_GROUPS:
        if any(w in n for w in words):
            return key, label
    if "گوگرد" in n and "نفت" not in n and "گاز" not in n:
        return "sulfur", "گوگرد"
    return "other", "سایر"


_SLATE_CACHE = {}


def product_slate(report, read_body=None):
    """Every product of one monthly report, grouped, from its archived copy.

    {"products": n, "groups": [{key, label, value_share, volume_share}]},
    or None when the archive does not hold it. Volume shares count products
    filed in volume units (m3, litres, barrels); tonnes are left out of the
    volume share and kept in the value share.
    """

    tracing = report.get("tracing_no")
    if not tracing:
        return None
    if tracing in _SLATE_CACHE:
        return _SLATE_CACHE[tracing]
    import codal
    import monthly_reports

    body = (read_body or codal.archive_read)(tracing)
    if not body:
        return None
    try:
        if body[:8] == codal.XLS_MAGIC:
            sheets = codal.split_sheets_xls(body)
        else:
            sheets = codal.split_sheets(body.decode("utf-8", "replace"))
        rec = monthly_reports.parse(sheets, report.get("title") or
                                    "منتهی به %s" % report["period_end"],
                                    product_limit=None)
    except Exception:                                           # noqa: BLE001
        return None
    if not rec or not rec.get("products"):
        return None
    groups = {}
    value = volume = 0.0
    for item in rec["products"]:
        y = item.get("ytd") or {}
        amount = y.get("amount") or 0.0
        unit = str(item.get("unit") or "")
        qty = y.get("production") or y.get("sales_qty") or 0.0
        in_volume = ("متر" in unit or "لیتر" in unit or "بشکه" in unit) and "تن" not in unit
        key, label = product_group(item.get("name"))
        g = groups.setdefault(key, {"key": key, "label": label, "value": 0.0,
                                    "volume": 0.0, "products": 0})
        g["value"] += amount
        g["products"] += 1
        value += amount
        if in_volume and qty > 0:
            q = qty * (1e-3 if "لیتر" in unit else (1 / BBL_PER_M3 if "بشکه" in unit else 1.0))
            g["volume"] += q
            volume += q
    out = []
    for g in sorted(groups.values(), key=lambda g: -g["value"]):
        out.append({"key": g["key"], "label": g["label"], "products": g["products"],
                    "value_share": g["value"] / value if value else None,
                    "volume_share": g["volume"] / volume if volume else None})
    answer = {"products": len(rec["products"]), "groups": out,
              "period_end": rec.get("period_end")}
    _SLATE_CACHE[tracing] = answer
    return answer


# ==============================
# THE STORES
# ==============================

def _generic(result):
    """The generic outlook's year, profit and EPS for one analyse() result."""

    if not result:
        return None
    import outlook_forward_log
    fwd = result.get("forward") or {}
    return {"fy": outlook_forward_log.target_fiscal_year(result),
            "profit": fwd.get("profit"), "eps": fwd.get("eps"),
            "method": result.get("method"),
            "pe_forward": (result.get("valuation") or {}).get("pe_forward")}


def for_code(ins_code, result=None, rules=None):
    """One refinery's read for the stock detail and the PDF, or None for a
    company that is not one. `result` is the generic outlook's analyse()
    answer when the caller already has it."""

    rules = rules or load_rules()
    ref = refinery_for(ins_code, rules)
    if not ref:
        return None
    import codal_monthly
    import fundamental_db
    import fx

    reports = codal_monthly.load(ins_code, limit=24)
    statements = fundamental_db.load_metrics(ins_code, limit=16)
    series = ((fx.load() or {}).get("series") or {}).get("nima") or []
    valuation = (result or {}).get("valuation") or {}
    slate = product_slate(reports[0]) if reports else None
    return analyse(ref, reports, statements, rules, series,
                   price=valuation.get("price"), shares=valuation.get("shares"),
                   generic=_generic(result), slate=slate)


def summary(rules=None, analyse_fn=None):
    """All six for the panel's card: each refinery's read and the rules."""

    import fundamental_outlook as fo

    rules = rules or load_rules()
    prices = fo.latest_prices()
    rows = []
    for ref in rules.get("refineries") or ():
        code = str(ref["ins_code"])
        try:
            result = (analyse_fn or fo.analyse)(code, price=prices.get(code))
        except Exception:                                       # noqa: BLE001
            result = None
        try:
            rows.append(for_code(code, result=result, rules=rules))
        except Exception as exc:                                # noqa: BLE001
            rows.append({"ins_code": code, "symbol": ref.get("symbol"),
                         "available": False,
                         "why": "%s: %s" % (type(exc).__name__, str(exc)[:120])})
    rate = next((r.get("rate_now") for r in rows if r and r.get("rate_now")), None)
    date = next((r.get("rate_date") for r in rows if r and r.get("rate_date")), None)
    return {"refineries": rows, "rate_now": rate, "rate_date": date,
            "regimes": [{k: r.get(k) for k in ("key", "label", "from", "to", "pricing",
                                               "feed_factor", "discount_usd", "text",
                                               "sources", "confirmed", "open_questions")}
                        for r in rules.get("regimes") or ()],
            "crude_note": rules.get("crude_note")}


# ==============================
# CLI
# ==============================

def _print(rep):
    def n(v, d=0):
        return "-" if v is None else ("{:,.%df}" % d).format(v)
    for r in rep["refineries"]:
        print("==", r.get("symbol"), "" if r.get("available") else "-- %s" % r.get("why"))
        for w in r.get("months") or ():
            if w.get("readable"):
                print("   %s %-14s %5.0f kbd  feed $%5.1f  margin $%5.1f = discount %4.1f + crack %5.1f"
                      % (w["months"][0], w.get("regime"), w["kbd"], w["feed_usd"],
                         w["margin_usd"], w["discount_usd"], w["crack_usd"]))
            else:
                print("   %s  %s" % (w["months"][0], w.get("why")))
        if not r.get("available"):
            continue
        b = r["base"]
        print("   base %s: GP $%.1f/bbl %+.1f (D) = $%.1f%s; keep %.2f; recent %.0f kbd"
              % (b["label"], b["gp_usd"], b["shift_usd"], b["margin_usd"],
                 " (volume approx.)" if b["volume_approx"] else "", r["keep"], r["kbd_recent"]))
        g = r.get("generic") or {}
        print("   FY %s EPS %s (generic %s)  next12 EPS %s  P/E fy %s next12 %s"
              % (r["fy"], n(r["eps"]["fiscal_year"]), n(g.get("eps")),
                 n(r["eps"]["next12"]), n(r["pe"]["fiscal_year"], 1), n(r["pe"]["next12"], 1)))
        for s in r.get("scenarios") or ():
            print("     %-60s FY %8s  12m %8s" % (s["label"], n(s["eps_fy"]), n(s["eps_next12"])))
        if r.get("d_change"):
            print("   D change %+.2f $/bbl: EPS FY %s" % (r["d_change"]["usd"], n(r["d_change"]["eps_fy"])))


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    _print(summary())
