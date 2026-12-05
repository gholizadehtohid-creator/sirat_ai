"""Post-hoc checks on E39/E40 -- EXPLORATORY, written and run after their
decisions were recorded (2026-12-05); nothing here can change them. They ask
whether the accepted ICs come from a fault or from something other than the
readings. Writes backtest_output/E39_E40_posthoc.json.

    python examples/peer_readings_posthoc.py

1. IC on capital-only returns (raw close x share_factor: bonus/rights
   adjusted, dividends NOT added) -- does dividend handling drive it?
2. IC of the gap with the PAST 63 sessions' return -- is it reversal?
3. IC of the gap with the future return, among names with own P/E <= 60.
4. IC without the most expensive fifth (smallest gap).
5. IC of the past-63 return itself with the future return (reversal's own IC).
6. Partial: IC of the gap on the future return's rank after removing the
   past return's rank (residual of a rank regression).
"""

import json
import sys

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "examples"))

import numpy as np
import pandas as pd

import outlook_backtest as ob
import peer_readings_study as s

data, execution, sessions, is_open = s._setup()
decisions, shut = s.decision_grid(data, sessions, is_open)
names = s._names()
position = {x: i for i, x in enumerate(sessions)}


def cap_close(code, when):
    frame = data.bars(code)
    i = data.position(code, when)
    if frame is None or i < 0:
        return None
    return float(frame["raw_close"].iloc[i]) * float(frame["share_factor"].iloc[i])


def adj_close(code, when):
    return ob.mark(data, code, when)


rows = {r: [] for r in s.READINGS}
for n, d in enumerate(decisions, 1):
    companies = s.companies_on(data, d, names)
    i = position[d] + 1
    entry, exit_ = sessions[i], s.exit_session(sessions, is_open, i + s.HORIZON)
    past = sessions[max(0, position[d] - s.HORIZON)]
    for r in s.READINGS:
        g = s.gaps(companies, r)
        recs = []
        for code, gap in g.items():
            got = s.returns(data, execution, sessions, is_open, code, d)
            if not got or got == "no_exit" or not s._bounded(got[0]):
                continue
            c0, c1 = cap_close(code, entry), cap_close(code, exit_)
            p0, p1 = adj_close(code, past), adj_close(code, d)
            recs.append({"gap": gap, "ret": got[0],
                         "cap": c1 / c0 - 1 if c0 and c1 else None,
                         "past": p1 / p0 - 1 if p0 and p1 else None,
                         "pe": companies[code][s.PE_KEY[r]]})
        rows[r].append(recs)
    if n % 10 == 0:
        print(n, flush=True)


def ic(recs, x, y, keep=lambda q: True):
    sel = [q for q in recs if keep(q) and q[x] is not None and q[y] is not None]
    return s.spearman([q[x] for q in sel], [q[y] for q in sel])


def mean(vals):
    vals = [v for v in vals if v is not None]
    return round(float(np.mean(vals)), 4) if vals else None, len(vals)


def partial(recs):
    sel = [q for q in recs if q["past"] is not None]
    if len(sel) < s.MIN_NAMES:
        return None
    g = pd.Series([q["gap"] for q in sel]).rank().to_numpy()
    f = pd.Series([q["ret"] for q in sel]).rank().to_numpy()
    p = pd.Series([q["past"] for q in sel]).rank().to_numpy()
    def resid(a, b):
        b1 = np.vstack([b, np.ones_like(b)]).T
        coef, *_ = np.linalg.lstsq(b1, a, rcond=None)
        return a - b1 @ coef
    rg, rf = resid(g, p), resid(f, p)
    return float(np.corrcoef(rg, rf)[0, 1])


out = {}
for r in s.READINGS:
    per = rows[r]
    def no_bottom(recs):
        if len(recs) < s.MIN_NAMES:
            return None
        cut = np.percentile([q["gap"] for q in recs], 20)
        return ic(recs, "gap", "ret", lambda q: q["gap"] > cut)
    out[r] = {
        "total_return_ic (reproduces the test)": mean([ic(x, "gap", "ret") for x in per]),
        "capital_only_return_ic (no dividends)": mean([ic(x, "gap", "cap") for x in per]),
        "gap_vs_past_63_ic": mean([ic(x, "gap", "past") for x in per]),
        "past_63_vs_future_ic (reversal alone)": mean([ic(x, "past", "ret") for x in per]),
        "partial_ic_given_past_return": mean([partial(x) for x in per]),
        "ic_pe_le_60": mean([ic(x, "gap", "ret", lambda q: q["pe"] and q["pe"] <= 60) for x in per]),
        "ic_without_most_expensive_fifth": mean([no_bottom(x) for x in per]),
    }
result = {"exploratory": True,
          "note": "run after E39/E40's decisions; diagnostics only",
          "run_at": pd.Timestamp.now().isoformat(timespec="seconds"),
          "values": "[mean IC over decisions, decisions with an IC]",
          "readings": out}
with open(os.path.join(ROOT, "backtest_output", "E39_E40_posthoc.json"), "w",
          encoding="utf-8") as fh:
    json.dump(result, fh, indent=1)
print(json.dumps(out, indent=1))
