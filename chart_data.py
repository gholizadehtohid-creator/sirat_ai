"""What the full technical chart page (/chart) draws: every bar of one symbol,
and the bot's own layers over them.

WHY A SEPARATE PAGE AND MODULE (the owner, 2026-12-06)
------------------------------------------------------
The owner asked for what رهاورد, سهام‌یاب and بورس‌ویو offer on a symbol's
chart: candles or a line at the reader's choice, every drawing tool, every
indicator drawn when it is picked, and the bot's supports and resistances on
the price itself. Those sites all embed TradingView's Advanced Charts, which is
licensed only to companies for public sites, so the page is built on the open
KLineChart library (static/vendor/klinecharts). The owner chose a full-screen
page of its own; the technical card keeps its summary charts.

This module only reads. `bars()` is the whole traded history; `layers()` is
the bot's reading of it. The indicators themselves are computed in the
browser from the bars, as every charting site does: they are drawings of the
price, and the bot's own technical reading stays in technical.py.

Layers are the SAME numbers the technical card prints: levels and targets come
from technical.analyse(), so the chart can never show a support the card does
not list. The last swing and the trend lines are computed here on the full
adjusted history; levels.swings is local, so the last swing is the one
technical.price_targets measures its structural targets from.
"""

import math

import pandas as pd

import database
import levels
import technical


# The bar fields the page needs, in order. `value` is the rial turnover: two
# of the library's indicators (EMV, AVP) are defined on it.
BAR_FIELDS = ("timestamp", "open", "high", "low", "close", "volume", "value")


def _iso(value):
    """A date-like value as YYYY-MM-DD, or None."""

    if value is None:
        return None
    try:
        stamp = pd.Timestamp(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(stamp):
        return None
    return stamp.strftime("%Y-%m-%d")


def _num(value, digits=2):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, digits) if math.isfinite(number) else None


def _instrument(symbol):
    instrument = technical.resolve_symbol(symbol)
    if instrument is None:
        return None, {"error": "unknown symbol", "symbol": symbol}
    return instrument, None


def _history(ins_code):
    return database.load_history_by_inscode(ins_code, limit=1_000_000)


def _traded(history, ins_code, adjusted):
    """Traded sessions only, adjusted or as printed.

    Untraded sessions are frozen closes (halts, AGMs, the 2026 closure) and
    the store fills them with flat bars; technical._adjusted drops them, and
    the as-printed series drops them the same way so the two line up.
    """

    if adjusted:
        return technical._adjusted(history, ins_code)
    frame = history
    if "volume" in frame.columns:
        frame = frame[frame["volume"].fillna(0) > 0]
    return frame.reset_index(drop=True)


def bars(symbol, adjusted=True):
    """Every traded bar of one symbol, as compact rows for the chart.

    Rows are [timestamp_ms, open, high, low, close, volume, value]. The
    timestamp is the session's date at 00:00 UTC; the page formats it in the
    Persian calendar with the UTC zone, so no day shifts.
    """

    instrument, error = _instrument(symbol)
    if error:
        return error

    ins_code = instrument["ins_code"]
    history = _history(ins_code)
    if history is None or history.empty:
        return {"error": "no price history", "symbol": symbol,
                "ins_code": ins_code}

    frame = _traded(history, ins_code, adjusted)

    rows = []
    dates = pd.to_datetime(frame["date"], errors="coerce")
    for when, o, h, l, c, v, val in zip(
            dates, frame["open"], frame["high"], frame["low"], frame["close"],
            frame["volume"],
            frame["value"] if "value" in frame.columns else [None] * len(frame)):
        if pd.isna(when):
            continue
        prices = [_num(o), _num(h), _num(l), _num(c)]
        if any(p is None or p <= 0 for p in prices):
            continue
        rows.append([int(pd.Timestamp(when).value // 1_000_000), *prices,
                     _num(v, 0) or 0, _num(val, 0) or 0])

    halted = database.halted_codes().get(str(ins_code), False)

    return {
        "symbol": instrument.get("symbol_fa"),
        "name": instrument.get("name_fa"),
        "sector": instrument.get("sector_name"),
        "kind": instrument.get("kind"),
        "ins_code": ins_code,
        "adjusted": bool(adjusted),
        "fields": list(BAR_FIELDS),
        "bars": rows,
        "as_of": _iso(dates.iloc[-1]) if len(dates) else None,
        # A halted name still has a chart; the page says since when.
        "halted_since": (halted if halted not in (False, True) else None),
        "halted": halted is not False,
    }


def _target_layer(targets):
    """The card's stop and targets, or None when the card gives none."""

    if not targets:
        return None
    out = {
        "price": _num(targets.get("price")),
        "stop_loss": _num(targets.get("stop_loss")),
        "target_1": _num(targets.get("target_1")),
        "target_2": _num(targets.get("target_2")),
        "risk_reward": _num(targets.get("risk_reward")),
        "risk_reward_net": _num(targets.get("risk_reward_net")),
        "structural": [
            {"ratio": s.get("ratio"), "price": _num(s.get("price"))}
            for s in (targets.get("structural") or [])
            if _num(s.get("price")) is not None
        ],
    }
    return out if any(out[k] for k in ("stop_loss", "target_1")) else None


def layers(symbol, params=None):
    """The bot's layers for one symbol: the card's levels and targets, the
    last swing with its Fibonacci ratios, and the automatic trend lines.

    Always computed on the adjusted series: on an as-printed chart the page
    keeps the horizontal layers (they are prices in today's terms) and hides
    the ones anchored to past dates, which sit on different candles there.
    """

    report = technical.analyse(symbol, params=params)
    if report.get("error"):
        return report

    ins_code = report["ins_code"]
    history = _history(ins_code)
    frame = _traded(history, ins_code, adjusted=True)

    swing = levels.last_swing(frame)
    fib = levels.fibonacci(frame)
    swing_layer = None
    if swing:
        swing_layer = {
            "direction": swing["direction"],
            "from": {"date": _iso(swing["from_date"]), "price": _num(swing["from"])},
            "to": {"date": _iso(swing["to_date"]), "price": _num(swing["to"])},
            "levels": {k: _num(v) for k, v in ((fib or {}).get("levels") or {}).items()},
        }

    lines = []
    for line in levels.trendlines(frame):
        lines.append({
            "kind": line["kind"],
            "from": {"date": _iso(line["from"]["date"]), "price": _num(line["from"]["price"])},
            "to": {"date": _iso(line["to"]["date"]), "price": _num(line["to"]["price"])},
            "touches": line["touches"],
            "value_now": line["value_now"],
            "distance_pct": line["distance_pct"],
        })

    tradability = report.get("tradability") or {}

    return {
        "symbol": report.get("symbol"),
        "ins_code": ins_code,
        "as_of": report.get("as_of"),
        "price": _num((report.get("latest") or {}).get("close")),
        "levels": report.get("levels") or {"supports": [], "resistances": []},
        "targets": _target_layer(report.get("targets")),
        "targets_note": tradability.get("note"),
        "swing": swing_layer,
        "trendlines": lines,
        "caveat": ("این لایه‌ها خوانش ربات‌اند، نه پیش‌بینی. خطوط روند خودکار "
                   "فقط کمک دیداری‌اند و به‌عنوان سیگنال آزموده نشده‌اند."),
    }
