"""E39 and E40: do the outlook's two peer readings rank the next quarter?

Implements backtest_output/E39_preregistration.json (the trailing reading)
and backtest_output/E40_preregistration.json (the forward reading) exactly;
read them first. They succeed E37 and E38, which this script ran first and
whose Stage 1 point-in-time check was written the wrong way round (it asked
the firewall's count of BLOCKED reads to be zero); nothing else differs. Every constant below is theirs; nothing here is a
parameter to tune.

    python examples/peer_readings_study.py --smoke      names per reading on three dates; no return
    python examples/peer_readings_study.py --register   freeze both preregistrations (once)
    python examples/peer_readings_study.py --run        compute, write, decide

Each decision session D on E30's grid (every 21 sessions from 2021-06-01),
from the filings public by D's close (backtesting/pit.py): every operating
company's trailing and forward P/E at D's printed close, the median of each
in its peer group (fundamental_outlook.peer_group: the exchange industry,
oil products split into refineries and the rest), and its gap to that
median, median / own - 1 -- what the panel shows as each reading's upside.
The statistic is the Spearman rank correlation, across the liquid names of
D, between the gap and the return from the D+1 close to the close 63
sessions later (adjusted closes: capital increases and dividends folded in).
The PIT machinery -- shares, rows, entry, mark -- is E30's
(examples/outlook_backtest.py), imported, not copied.
"""

import argparse
import json
import math
import os
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for path in (ROOT, os.path.join(ROOT, "examples")):
    if path not in sys.path:
        sys.path.insert(0, path)

import backtest_config                                          # noqa: E402
import config                                                   # noqa: E402
import database                                                 # noqa: E402
import fundamental_outlook as fo                                # noqa: E402
import outlook_backtest as ob                                   # noqa: E402
from backtesting.execution import ExecutionModel                # noqa: E402
from backtesting.pit import PointInTimeData                     # noqa: E402

IDS = {"trailing": "E39-trailing-peer-reading",
       "forward": "E40-forward-peer-reading"}
SHORT = {"trailing": "E39", "forward": "E40"}
PREREG = {k: os.path.join(backtest_config.OUTPUT_DIR, "%s_preregistration.json" % s)
          for k, s in SHORT.items()}
OUT = {k: os.path.join(backtest_config.OUTPUT_DIR, "%s_results.json" % s)
       for k, s in SHORT.items()}

# The window: E30's decision grid, ending before the reservation
# R-FORWARD-2027 (2026-08-19 .. 2027-08-19), which no exit may reach.
START, END = "2021-06-01", "2026-08-18"
EVERY = 21
HORIZON = 63                     # sessions held after the D+1 entry
SHORT_HORIZON = 21               # the diagnostic horizon, and the decay split
MIN_VALUE = 5e9                  # rials of 20-session average value (E30's floor)
MIN_NAMES = 20                   # a decision's IC needs this many names
BLOCK = 12                       # decisions per bootstrap block (12 x 21 sessions: a year)
SHORT_BLOCK = 6                  # the diagnostic block
RESAMPLES = 10000
PERMUTATIONS = 1000
SEED = 20261205
ALPHA = 0.008                    # Bonferroni: 0.05 / 6 selection hypotheses on this window
RANDOM_PERCENTILE = 99.0
NEWEY_WEST_LAG = 3               # 63-session returns overlap over three decisions
RETURN_BOUNDS = (-0.95, 5.0)     # a 63-session return outside is a data fault, dropped
DROPPED_MAX_SHARE = 0.005
MEDIAN_NAMES_MIN = 40
DECISIONS_WITH_IC_MIN = 0.90
ROUND_TRIP = 1.2512 / 100.0      # the real equity round trip (review of 2026-11-11)
# The store fills a session nobody traded with a flat, zero-value bar, so a
# bar is not a trade. The exchange was shut 2025-06-15..06-25 and
# 2026-02-28..05-18 (14 names traded in the second stretch): a session with
# fewer names traded than this is a shut market.
MARKET_OPEN_MIN = 100
# Half a year's profit doubled: the forward method the panel uses for 17% of
# names today and the point-in-time store forces on ~40% (no comparable
# period, no monthly reports). E30 left it out; so does E38.
EXCLUDED_FORWARD_METHOD = "annualised"
# The forward estimate grows the year's remaining months toward inflation;
# past years are read with the rate outlook_calibration scores them at, not
# today's (config.BACKTEST_INFLATION_RATE, 40%).
INFLATION = float(getattr(config, "BACKTEST_INFLATION_RATE", 40.0))

READINGS = ("trailing", "forward")
PE_KEY = {"trailing": "pe_ttm", "forward": "pe_forward"}


# ---- one decision -----------------------------------------------------------

def _names():
    return {str(r["ins_code"]): r.get("name_fa")
            for r in database.load_instruments(equities_only=True, with_superseded=True)}


def companies_on(data, decision, names):
    """{code: {...}} for every operating company with a bar on D, a fresh
    point-in-time filing and no doubt on its multiple: the peers, and among
    them (liquid, not suspect) the names tested."""

    out = {}
    for code, inst in data.instruments().items():
        if inst["sector"] in config.EARNINGS_MULTIPLE_NOT_MEANINGFUL:
            continue
        bar = data.bar_on(code, decision)
        if bar is None or not (data.average_value(code, decision, sessions=20) or 0) > 0:
            continue                    # not traded in the 20 sessions to D
        history = data.fundamental_history(code, decision, periods=12)
        if not history:
            continue
        newest = max(history, key=lambda r: (str(r["period_end"]), r["period_months"] or 0))
        result = fo.analyse(
            code, price=data.valuation_price(code, decision), rows=ob._rows(history),
            today=ob._jalali(decision), monthly_rows=[], dividend=None,
            shares=ob._shares(data, code, newest, decision), sector=inst["sector"],
            portfolio=None, opportunity=ob.NO_HURDLE, inflation_pct=INFLATION)
        if not result or result["kind"] != fo.OPERATING or result.get("doubts"):
            continue
        age = result["latest"]["age_months"]
        if age is not None and age > fo.STALE_MONTHS:
            continue
        v = result["valuation"]
        out[code] = {
            "group": fo.peer_group(code, inst["sector"], names.get(code)),
            "industry": inst["sector"],
            "pe_ttm": v.get("pe_ttm"), "pe_forward": v.get("pe_forward"),
            "method": result["method"],
            "suspect": bool(fo.suspect_reason(result)),
            # Tested only when it traded on D (its P/E is on D's price) and
            # clears E30's floor.
            "liquid": (float(bar.get("value") or 0) > 0 and
                       (data.average_value(code, decision, sessions=20) or 0) >= MIN_VALUE),
        }
    return out


def _counted(c, reading, with_annualised=False):
    return not (reading == "forward" and not with_annualised
                and c["method"] == EXCLUDED_FORWARD_METHOD)


def medians(companies, reading, key="group", with_annualised=False):
    """{group: median P/E} over the peers of a reading, 3+ peers each."""

    by = {}
    for c in companies.values():
        pe = c[PE_KEY[reading]]
        if not _counted(c, reading, with_annualised):
            continue
        if c[key] and not c["suspect"] and pe and 0 < pe <= fo.PEER_PE_MAX:
            by.setdefault(c[key], []).append(pe)
    return {g: fo._median(v) for g, v in by.items() if len(v) >= fo.SECTOR_PEERS_MIN}


def gaps(companies, reading, key="group", with_suspect=False, with_annualised=False):
    """{code: median / own - 1} for the liquid names this reading values."""

    m = medians(companies, reading, key, with_annualised)
    out = {}
    for code, c in companies.items():
        pe = c[PE_KEY[reading]]
        if not c["liquid"] or (c["suspect"] and not with_suspect):
            continue
        if not _counted(c, reading, with_annualised):
            continue
        if c[key] in m and pe and pe > 0:
            out[code] = m[c[key]] / pe - 1.0
    return out


def market_open(sessions):
    """{session: did the market trade} from the count of names with value."""

    import sqlite3
    con = sqlite3.connect("file:%s?mode=ro" % config.DATABASE_NAME, uri=True)
    try:
        counts = dict(con.execute("SELECT date, SUM(CASE WHEN value > 0 THEN 1 "
                                  "ELSE 0 END) FROM price_history GROUP BY date"))
    finally:
        con.close()
    return {s: (counts.get(str(s.date())) or 0) >= MARKET_OPEN_MIN for s in sessions}


def exit_session(sessions, is_open, i):
    """sessions[i], or the first later session the market traded: a holder
    who meets a shut market sells when it reopens."""

    while i < len(sessions) - 1 and not is_open.get(sessions[i], True):
        i += 1
    return sessions[i]


def returns(data, execution, sessions, is_open, code, decision):
    """(63-session, 21-session, 21-to-63) returns from the D+1 close, or
    None when the name cannot be bought then (not traded, or a buy queue)."""

    i = ob._index(sessions, decision) + 1
    bar = data.bar_on(code, sessions[i])
    if bar is None or not float(bar.get("value") or 0) > 0:
        return None
    price = ob.entry(data, execution, sessions, code, decision)
    if price is None:
        return None
    mid = ob.mark(data, code, exit_session(sessions, is_open, i + SHORT_HORIZON))
    end = ob.mark(data, code, exit_session(sessions, is_open, i + HORIZON))
    if not (mid and end):
        return "no_exit"
    return end / price - 1.0, mid / price - 1.0, end / mid - 1.0


# ---- statistics -------------------------------------------------------------

def spearman(x, y):
    if len(x) < MIN_NAMES:
        return None
    a, b = pd.Series(x).rank(), pd.Series(y).rank()
    if a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def block_bootstrap(series, block, resamples, seed):
    """Circular block bootstrap of the mean: (mean, one-sided p, 95% CI)."""

    x = np.asarray(series, dtype=float)
    n = len(x)
    mean = float(x.mean())
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(resamples, int(math.ceil(n / float(block)))))
    idx = ((starts[:, :, None] + np.arange(block)[None, None, :]) % n).reshape(resamples, -1)[:, :n]
    means = x[idx].mean(axis=1)
    p = (1 + int(np.sum(means - mean >= mean))) / (1.0 + resamples)
    return mean, p, (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def permutation_null(pairs, draws, seed):
    """Mean IC under within-decision shuffles of the gaps: the null's
    percentile values. `pairs` is [(gaps, returns)] per decision."""

    rng = np.random.default_rng(seed)
    z = []
    for g, r in pairs:
        a = pd.Series(g).rank().to_numpy()
        b = pd.Series(r).rank().to_numpy()
        if a.std() == 0 or b.std() == 0:
            continue
        a = (a - a.mean()) / a.std()
        b = (b - b.mean()) / b.std()
        z.append((a, b))
    out = np.empty(draws)
    for k in range(draws):
        out[k] = np.mean([float(np.mean(rng.permutation(a) * b)) for a, b in z])
    return out


def newey_west(series, lag):
    mean, t, p = ob.newey_west_t(series, lags=lag)
    return {"mean": round(float(mean), 4), "t": round(float(t), 2), "p_one_sided": round(float(p), 5)}


# ---- the run ----------------------------------------------------------------

def decision_grid(data, sessions, is_open):
    """E30's decisions whose exit, moved past a shut market, is on or
    before END; a decision with the market shut on D or D+1 is skipped."""

    position = {s: i for i, s in enumerate(sessions)}
    end = pd.Timestamp(END)
    out, shut = [], []
    for d in data.rebalance_dates(START, END, EVERY):
        i = position[d] + 1
        if i + HORIZON >= len(sessions) or exit_session(sessions, is_open, i + HORIZON) > end:
            continue
        if not (is_open[d] and is_open[sessions[i]]):
            shut.append(d)
            continue
        out.append(d)
    return out, shut


def collect(data, execution, sessions, is_open, decisions, names, verbose=True):
    """Per decision: the companies, every reading's gaps, and the returns."""

    panel = []
    started = time.time()
    for n, d in enumerate(decisions, 1):
        companies = companies_on(data, d, names)
        g = {r: gaps(companies, r) for r in READINGS}
        diag = {"%s_unsplit" % r: gaps(companies, r, key="industry") for r in READINGS}
        diag.update({"%s_with_suspect" % r: gaps(companies, r, with_suspect=True)
                     for r in READINGS})
        diag["forward_with_annualised"] = gaps(companies, "forward", with_annualised=True)
        wanted = set().union(*[set(x) for x in g.values()], *[set(x) for x in diag.values()])
        rets, no_exit = {}, 0
        for code in wanted:
            got = returns(data, execution, sessions, is_open, code, d)
            if got == "no_exit":
                no_exit += 1
            elif got is not None:
                rets[code] = got
        i = ob._index(sessions, d) + 1
        panel.append({"decision": d, "entry": sessions[i],
                      "exit": exit_session(sessions, is_open, i + HORIZON),
                      "companies": len(companies),
                      "groups": {r: len(medians(companies, r)) for r in READINGS},
                      "gaps": g, "diag": diag, "returns": rets, "no_exit": no_exit,
                      "symbols": {c: data.instruments()[c]["symbol"] for c in rets}})
        if verbose and n % 5 == 0:
            print("  %d/%d %s: %d companies, %d trailing, %d forward (%.0fs)"
                  % (n, len(decisions), d.date(), len(companies), len(g["trailing"]),
                     len(g["forward"]), time.time() - started), flush=True)
    return panel


def _bounded(r):
    return RETURN_BOUNDS[0] <= r <= RETURN_BOUNDS[1]


def ic_series(panel, pick, which=0):
    """[(decision, ic, n)] for a gap map chosen by `pick(p)`; `which` picks
    the 63-session (0), 21-session (1) or 21-to-63 (2) return."""

    out = []
    for p in panel:
        g = pick(p)
        codes = [c for c in g if c in p["returns"] and _bounded(p["returns"][c][0])]
        ic = spearman([g[c] for c in codes], [p["returns"][c][which] for c in codes])
        out.append((p["decision"], ic, len(codes)))
    return out


def _values(series):
    return [ic for _, ic, _ in series if ic is not None]


def quintiles(panel, reading):
    """Mean 63-session return of each fifth by gap, largest gap first."""

    sums = [[] for _ in range(5)]
    for p in panel:
        g = p["gaps"][reading]
        codes = sorted((c for c in g if c in p["returns"] and _bounded(p["returns"][c][0])),
                       key=lambda c: -g[c])
        if len(codes) < MIN_NAMES:
            continue
        size = len(codes) / 5.0
        for q in range(5):
            part = codes[int(q * size):int((q + 1) * size)]
            sums[q].append(float(np.mean([p["returns"][c][0] for c in part])))
    return [round(float(np.mean(s)) * 100, 2) if s else None for s in sums]


def quintile_book(data, panel, reading):
    """The largest-gap fifth against every name the reading values, held 63
    sessions from every third decision (no overlap), net of a round trip on
    the share of names changed. Reported, not tested."""

    frame = data.index_series(backtest_config.BENCHMARK_TEDPIX)
    index = dict(zip(frame["date"], frame["close"].astype(float)))
    rows, before_top, before_all = [], set(), set()
    for p in panel[::3]:
        g = p["gaps"][reading]
        codes = sorted((c for c in g if c in p["returns"] and _bounded(p["returns"][c][0])),
                       key=lambda c: -g[c])
        if len(codes) < MIN_NAMES:
            continue
        top = codes[:max(1, int(round(len(codes) / 5.0)))]

        def net(chosen, before):
            gross = float(np.mean([p["returns"][c][0] for c in chosen]))
            changed = 1.0 - len(set(chosen) & before) / float(len(chosen))
            return gross, (1 + gross) * (1 - changed * ROUND_TRIP) - 1

        tg, tn = net(top, before_top)
        ag, an = net(codes, before_all)
        before_top, before_all = set(top), set(codes)
        rows.append({"decision": p["decision"], "entry": p["entry"], "exit": p["exit"],
                     "top_gross": tg, "top_net": tn,
                     "all_gross": ag, "all_net": an, "top": [p["symbols"][c] for c in top]})
    if not rows:
        return None
    tedpix = []
    for r in rows:
        a, b = index.get(r["entry"]), index.get(r["exit"])
        tedpix.append(b / a - 1 if a and b else 0.0)
    years = (rows[-1]["exit"] - rows[0]["entry"]).days / 365.25

    def ann(xs):
        total = float(np.prod([1 + x for x in xs]))
        return round((total ** (1 / years) - 1) * 100, 1) if total > 0 and years > 0 else None

    return {"periods": len(rows), "years": round(years, 2),
            "top_fifth_net_annual_pct": ann([r["top_net"] for r in rows]),
            "all_valued_net_annual_pct": ann([r["all_net"] for r in rows]),
            "tedpix_annual_pct": ann(tedpix),
            "top_fifth_beat_all_share": round(float(np.mean(
                [r["top_net"] > r["all_net"] for r in rows])), 3),
            "per_period": [{"decision": str(r["decision"].date()),
                            "top_net_pct": round(r["top_net"] * 100, 2),
                            "all_net_pct": round(r["all_net"] * 100, 2),
                            "tedpix_pct": round(t * 100, 2), "top": r["top"]}
                           for r, t in zip(rows, tedpix)]}


def by_year(series):
    years = {}
    for d, ic, _ in series:
        if ic is not None:
            years.setdefault(d.year, []).append(ic)
    return {str(y): {"mean_ic": round(float(np.mean(v)), 4), "decisions": len(v)}
            for y, v in sorted(years.items())}


def evaluate(panel, reading):
    """The preregistered test of one reading, and its diagnostics."""

    main = ic_series(panel, lambda p: p["gaps"][reading])
    values = _values(main)
    mean, p, ci = block_bootstrap(values, BLOCK, RESAMPLES, SEED)
    half = len(values) // 2
    first, second = float(np.mean(values[:half])), float(np.mean(values[half:]))
    pairs = []
    for p_ in panel:
        g = p_["gaps"][reading]
        codes = [c for c in g if c in p_["returns"] and _bounded(p_["returns"][c][0])]
        if len(codes) >= MIN_NAMES:
            pairs.append(([g[c] for c in codes], [p_["returns"][c][0] for c in codes]))
    null = permutation_null(pairs, PERMUTATIONS, SEED)
    percentile = 100.0 * float(np.mean(null < mean))
    late = _values(ic_series(panel, lambda p: p["gaps"][reading], which=2))
    late_mean = float(np.mean(late)) if late else None

    stage2 = {"ic": bool(mean > 0 and p < ALPHA),
              "rank_correlation": bool(first > 0 and second > 0),
              "random_baseline": bool(percentile >= RANDOM_PERCENTILE),
              "factor_decay": bool(late_mean is not None and late_mean > 0)}

    short = _values(ic_series(panel, lambda p: p["gaps"][reading], which=1))
    s_mean, s_p, _ = block_bootstrap(short, BLOCK, RESAMPLES, SEED)
    _, p6, _ = block_bootstrap(values, SHORT_BLOCK, RESAMPLES, SEED)
    unsplit = _values(ic_series(panel, lambda p: p["diag"]["%s_unsplit" % reading]))
    suspect = _values(ic_series(panel, lambda p: p["diag"]["%s_with_suspect" % reading]))
    common = _values(ic_series(panel, lambda p: {c: v for c, v in p["gaps"][reading].items()
                                                 if c in p["gaps"]["trailing"]
                                                 and c in p["gaps"]["forward"]}))
    agree = []
    for p_ in panel:
        both = [c for c in p_["gaps"]["trailing"] if c in p_["gaps"]["forward"]]
        rho = spearman([p_["gaps"]["trailing"][c] for c in both],
                       [p_["gaps"]["forward"][c] for c in both])
        if rho is not None:
            agree.append(rho)

    test = {"mean_ic": round(mean, 4), "p_one_sided": round(p, 5),
            "ci95": [round(ci[0], 4), round(ci[1], 4)], "alpha": ALPHA,
            "block_decisions": BLOCK, "resamples": RESAMPLES, "seed": SEED,
            "decisions_with_ic": len(values), "decisions": len(panel),
            "median_names": float(np.median([n for _, _, n in main])),
            "first_half_mean_ic": round(first, 4), "second_half_mean_ic": round(second, 4),
            "permutation": {"draws": PERMUTATIONS, "percentile": round(percentile, 1),
                            "null_p99": round(float(np.percentile(null, 99)), 4)},
            "late_leg_mean_ic_21_to_63": round(late_mean, 4) if late_mean is not None else None,
            "ic_positive_share": round(float(np.mean([v > 0 for v in values])), 3)}

    diagnostics = {
        "ic_21_sessions": {"mean_ic": round(s_mean, 4), "p_one_sided": round(s_p, 5)},
        "p_with_6_decision_blocks": round(p6, 5),
        "newey_west_lag3": newey_west(values, NEWEY_WEST_LAG),
        "ic_by_year": by_year(main),
        "quintiles_mean_63_session_return_pct_largest_gap_first": quintiles(panel, reading),
        "quintile_book_every_63_sessions": None,     # filled by run()
        "oil_products_unsplit_mean_ic": round(float(np.mean(unsplit)), 4) if unsplit else None,
        "with_suspect_names_mean_ic": round(float(np.mean(suspect)), 4) if suspect else None,
        "names_with_both_readings_mean_ic": round(float(np.mean(common)), 4) if common else None,
        "median_rank_agreement_of_the_two_gaps": round(float(np.median(agree)), 3) if agree else None,
    }
    per_decision = [{"decision": str(d.date()), "names": n,
                     "ic": round(ic, 4) if ic is not None else None}
                    for d, ic, n in main]
    return test, stage2, diagnostics, per_decision


def stage_one(data, panel, shut):
    names = {r: [len([c for c in p["gaps"][r] if c in p["returns"]]) for p in panel]
             for r in READINGS}
    with_ic = {r: sum(1 for _, ic, _ in ic_series(panel, lambda p, r=r: p["gaps"][r])
                      if ic is not None) / float(len(panel)) for r in READINGS}
    total = sum(len(p["returns"]) for p in panel)
    dropped = sum(1 for p in panel for r in p["returns"].values() if not _bounded(r[0]))
    no_exit = sum(p["no_exit"] for p in panel)
    last_exit = max(p["exit"] for p in panel)
    checks = {
        # The firewall's count of reads it REFUSED: positive means it ran.
        # E37/E38 asked it to be zero and closed at Stage 1 on that.
        "point_in_time": bool(data.blocked_future_reads > 0 and last_exit <= pd.Timestamp(END)),
        "survivorship": no_exit == 0,
        "universe_valid": all(float(np.median(v)) >= MEDIAN_NAMES_MIN for v in names.values()),
        "missing_data": all(v >= DECISIONS_WITH_IC_MIN for v in with_ic.values()),
        "price_sanity": total > 0 and dropped <= DROPPED_MAX_SHARE * total,
    }
    detail = {"decisions": len(panel), "last_exit": str(last_exit.date()),
              "decisions_skipped_market_shut": [str(d.date()) for d in shut],
              "blocked_future_reads": data.blocked_future_reads,
              "median_names": {r: float(np.median(v)) for r, v in names.items()},
              "decisions_with_ic_share": {r: round(v, 3) for r, v in with_ic.items()},
              "name_periods": total, "dropped_out_of_bounds": dropped,
              "no_exit_mark": no_exit,
              "median_companies_read": float(np.median([p["companies"] for p in panel])),
              "median_groups_with_median": {r: float(np.median([p["groups"][r] for p in panel]))
                                            for r in READINGS}}
    return checks, detail


# ---- governance -------------------------------------------------------------

def _prereg(reading):
    with open(PREREG[reading], encoding="utf-8") as fh:
        return json.load(fh)


def _manager_prereg(doc):
    return {
        "parameters": doc,
        "validation_gates": doc["stage_1_checks"],
        "expected_metrics": {"decisions": "54 (2021-06-01..2026-02-23, every 21 sessions; 3 skipped, market shut)",
                             "statistic": doc["statistic"]},
        "rejection_thresholds": {"alpha_one_sided": ALPHA,
                                 "permutation_percentile_min": RANDOM_PERCENTILE,
                                 "median_names_min": MEDIAN_NAMES_MIN,
                                 "decisions_with_ic_min_share": DECISIONS_WITH_IC_MIN,
                                 "dropped_returns_max_share": DROPPED_MAX_SHARE},
        "seed": SEED,
    }


def register():
    from sirat.experiments.manager import GovernanceError, Manager

    status = 0
    for reading in READINGS:
        doc = _prereg(reading)
        try:
            manager = Manager.register(
                experiment_id=IDS[reading],
                hypothesis=" | ".join("%s: %s" % kv for kv in doc["hypotheses"].items()),
                strategy_version="peer-reading-%s-v1" % reading,
                researcher=doc["researcher"],
                notes=(doc["question"] + " " + doc["written_before"] +
                       " The working tree carries unrelated uncommitted data files "
                       "(the forward logs), so git_dirty is expected; this "
                       "experiment's own files are committed."),
                expected_failure=" | ".join(doc["expected_failure"]),
                acceptance_criteria=doc["test"]["family"] + " " + doc["test"]["accept"],
                preregistration=_manager_prereg(doc),
            )
        except GovernanceError as exc:
            print("REFUSED %s: %s" % (IDS[reading], exc))
            status = 1
            continue
        manager.touch_window(START, END, "evaluation")
        print("registered %s; prereg hash %s; next stage %s"
              % (IDS[reading], manager.record()["provenance"].get("prereg_hash"),
                 manager.next_stage()))
    return status


def _registered(reading):
    from sirat.experiments.manager import Manager
    try:
        manager = Manager.load(IDS[reading])
        frozen = manager.preregistration()
    except Exception as exc:                                    # noqa: BLE001
        raise SystemExit("%s is not registered (%s). Run --register first."
                         % (IDS[reading], exc))
    if frozen["parameters"] != _prereg(reading):
        raise SystemExit("the preregistration on disk differs from the frozen "
                         "record; register a new id instead of editing it.")
    return manager


def _close(manager, reading, stage1, detail, result):
    from sirat.experiments import manager as mgr

    by = "SIRAT-AI Research (%s script)" % IDS[reading]
    manager.run_stage(1, stage1, detail=detail)
    if not all(stage1.values()):
        out = manager.decide(mgr.REJECT, "Stage 1 failed: %s. The preregistration "
                             "says the experiment then says nothing."
                             % ", ".join(k for k, v in stage1.items() if not v), by=by)
        print("decision:", json.dumps(out, ensure_ascii=False))
        return
    t = result["test"]
    manager.run_stage(2, result["stage_2"], detail=t)
    words = ("The %s peer reading on 2021-06..2026-08 (%d decisions): mean "
             "Spearman IC %.4f with the next 63 sessions' return, block-bootstrap "
             "p %.5f against alpha %.3f (Bonferroni over six selection hypotheses "
             "on this window), halves %.4f / %.4f, permutation percentile %.1f, "
             "21-to-63 leg IC %s. Results: backtest_output/%s_results.json."
             % (reading, t["decisions"], t["mean_ic"], t["p_one_sided"], ALPHA,
                t["first_half_mean_ic"], t["second_half_mean_ic"],
                t["permutation"]["percentile"], t["late_leg_mean_ic_21_to_63"],
                SHORT[reading]))
    if all(result["stage_2"].values()):
        out = manager.decide(mgr.ARCHIVE, "ACCEPTED at Stage 2. " + words +
                             " Recorded as evidence for the panel's reading, not a "
                             "strategy: stages 3-6 were not run.", by=by)
    else:
        failed = ", ".join(k for k, v in result["stage_2"].items() if not v)
        out = manager.decide(mgr.REJECT, "REJECT at Stage 2 (%s). " % failed + words, by=by)
    print("decision:", json.dumps(out, ensure_ascii=False))


# ---- entry points -----------------------------------------------------------

def _setup():
    data = PointInTimeData(backtest_config.BacktestConfig(), verbose=False)
    execution = ExecutionModel(backtest_config.BacktestConfig())
    sessions = list(data.sessions())
    return data, execution, sessions, market_open(sessions)


def smoke():
    """Names per reading on three dates. Reads no return."""

    data, _, sessions, is_open = _setup()
    decisions, shut = decision_grid(data, sessions, is_open)
    names = _names()
    print("decisions:", len(decisions), decisions[0].date(), "..", decisions[-1].date(),
          "| skipped, market shut:", [str(d.date()) for d in shut])
    for d in (decisions[0], decisions[len(decisions) // 2], decisions[-1]):
        started = time.time()
        companies = companies_on(data, d, names)
        print(d.date(), "companies:", len(companies),
              "| groups with a median: trailing %d, forward %d"
              % (len(medians(companies, "trailing")), len(medians(companies, "forward"))),
              "| names valued: trailing %d, forward %d (%d with annualised)"
              % (len(gaps(companies, "trailing")), len(gaps(companies, "forward")),
                 len(gaps(companies, "forward", with_annualised=True))),
              "| %.0fs" % (time.time() - started), flush=True)
    return 0


def run(record_decision=True):
    managers = {r: _registered(r) for r in READINGS} if record_decision else {}
    data, execution, sessions, is_open = _setup()
    decisions, shut = decision_grid(data, sessions, is_open)
    panel = collect(data, execution, sessions, is_open, decisions, _names())
    stage1, detail = stage_one(data, panel, shut)
    window = [str(panel[0]["entry"].date()), detail["last_exit"]]
    results = {}
    for reading in READINGS:
        result = {"experiment_id": IDS[reading],
                  "run_at": datetime.now().isoformat(timespec="seconds"),
                  "reading": reading, "window": window, "stage_1": stage1,
                  "stage_1_detail": detail}
        if all(stage1.values()):
            test, stage2, diagnostics, per_decision = evaluate(panel, reading)
            diagnostics["quintile_book_every_63_sessions"] = quintile_book(data, panel, reading)
            result.update({"test": test, "stage_2": stage2,
                           "verdict": "ACCEPT" if all(stage2.values()) else "NOT ACCEPTED",
                           "diagnostics_not_decisive": diagnostics,
                           "per_decision": per_decision})
        else:
            result["verdict"] = "STAGE 1 FAIL"
        with open(OUT[reading], "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=1, default=str)
        results[reading] = result
        if reading in managers:
            _close(managers[reading], reading, stage1, detail, result)
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    if args.smoke:
        return smoke()
    if args.register:
        return register()
    if args.run:
        results = run()
        for reading, r in results.items():
            print(reading, json.dumps({k: v for k, v in r.items()
                                       if k not in ("per_decision", "diagnostics_not_decisive")},
                                      ensure_ascii=False, indent=1, default=str))
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
