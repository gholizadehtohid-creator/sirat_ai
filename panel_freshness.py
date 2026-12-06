"""How fresh each part of the fundamental section is: the panel's sub-buttons.

The owner, 2026-12-06: the fundamental section opens as a row of buttons,
one per part, and each button says whether its data is current and changes
when new data lands. This module answers both halves for each part, from
what is already stored -- no request to Codal or TSETMC, ever:

  state    "fresh", "behind" or "unknown". Behind means the data could be
           newer than it is: the Codal watch has not read the feed for a
           while, or the prices miss a session the market has had.
  version  an opaque string that moves exactly when the part's data does.
           The panel keeps the version a part was last seen at; a newer
           one marks the button «تازه».

The parts and what they rest on:

  statements  the statements and scores card. The Codal feed watch
              (codal_watch.py, every two hours) is what brings new filings
              in: fresh while it has polled within WATCH_HOURS and fewer
              than STALL_POLLS of its polls in a row failed to read the
              feed. A quiet night or a holiday is NOT a stall -- the watch
              counts only failed reads -- so the button stays green when
              there is simply nothing new to file.
  outlook     the single-symbol lookup and the ranking. Statements, the
              monthly reports and the prices: fresh when the statements
              are and neither the market watch nor the daily bars miss a
              session (bootstrap's own "behind").
  funds       the funds and holdings card: the daily report
              (fund_analysis.py), fresh when built within FUND_HOURS.
  prices      the market's prices alone -- the market watch and the daily
              bars (bootstrap's "behind") -- for the panel's home page
              (2026-12-06), whose cards for today, the assets, the market
              and the basket all stand on them.
"""

import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone

FRESH, BEHIND, UNKNOWN = "fresh", "behind", "unknown"

# codal-watch runs every two hours: two missed polls and a margin.
WATCH_HOURS = 5.0
# The fund report is built once a Tehran day after the close.
FUND_HOURS = 26.0
# The answer is cheap but polled by every open panel; half a minute is
# far inside the slowest thing it reports on.
CACHE_SECONDS = 30.0

_CACHE = {"at": None, "value": None}
_LOCK = threading.Lock()


def _parse(stamp):
    """An ISO stamp as an aware UTC datetime, or None. A naive stamp is UTC:
    the stores write UTC (metrics.updated_at has no offset)."""

    if not stamp:
        return None
    try:
        at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _hours(stamp, now):
    at = _parse(stamp)
    return None if at is None else round((now - at).total_seconds() / 3600, 2)


def _read(sql, args=(), path=None):
    """Rows from the fundamental store opened read-only; [] when it or the
    table is not there yet."""

    import fundamental_db

    path = path or fundamental_db.path()
    if not os.path.exists(path):
        return []
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=5)
    except sqlite3.Error:
        return []
    try:
        return conn.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()


# ---- the parts ---------------------------------------------------------------

def statements(now, rows=None, stored=None):
    """The statements and scores card. `rows` and `stored` stand in for
    the store in tests: watch_state as {key: (value, updated_at)} and the
    newest statement's updated_at."""

    import codal_watch

    if rows is None:
        rows = {k: (v, at) for k, v, at in _read(
            "SELECT key, value, updated_at FROM watch_state")}
    if stored is None:
        found = _read("SELECT MAX(updated_at) FROM metrics")
        stored = found[0][0] if found else None

    through, polled = rows.get("through", (None, None))
    try:
        stall = json.loads(rows.get("stall", ("", None))[0] or "{}")
    except ValueError:
        stall = {}
    polls = int((stall or {}).get("polls") or 0)
    age = _hours(polled, now)

    if not through or age is None:
        state, why = UNKNOWN, "no-watch"
    elif polls >= codal_watch.STALL_POLLS:
        state, why = BEHIND, "stalled"
    elif age > WATCH_HOURS:
        state, why = BEHIND, "not-polled"
    else:
        state, why = FRESH, None
    return {"state": state, "why": why, "through": through or None,
            "polled_hours": age, "failed_polls": polls,
            "stored_at": stored,
            # The watch's mark moves with each new letter it has read, and
            # the newest statement with each one it stored.
            "version": "%s|%s" % (through or "", stored or "")}


def outlook(now, statements_part, status=None, monthly=None):
    """The lookup and the ranking: statements, monthly reports and prices."""

    if status is None:
        import bootstrap
        status = bootstrap.status()
    if monthly is None:
        found = _read("SELECT MAX(parsed_at) FROM monthly_reports")
        monthly = found[0][0] if found else None

    prices = {name: status.get(name) or {} for name in ("snapshot", "history")}
    missing = [name for name, s in prices.items()
               if not s.get("present") or s.get("behind")]

    if statements_part["state"] == UNKNOWN and not prices["history"].get("present"):
        state = UNKNOWN
    elif statements_part["state"] != FRESH or missing:
        state = BEHIND
    else:
        state = FRESH
    return {"state": state,
            "why": ("statements" if statements_part["state"] != FRESH
                    else ("prices" if missing else None)),
            "prices_behind": missing,
            "snapshot_at": prices["snapshot"].get("updated_at"),
            "bars_at": prices["history"].get("updated_at"),
            "monthly_at": monthly,
            "version": "|".join(str(x or "") for x in (
                statements_part["version"], monthly,
                prices["snapshot"].get("updated_at"),
                prices["history"].get("updated_at")))}


def prices(now, status=None):
    """The market watch and the daily bars: fresh unless one misses a
    session the market has had (bootstrap's own "behind")."""

    if status is None:
        import bootstrap
        status = bootstrap.status()
    parts = {name: status.get(name) or {} for name in ("snapshot", "history")}
    missing = [name for name, s in parts.items()
               if not s.get("present") or s.get("behind")]
    if not parts["history"].get("present"):
        state = UNKNOWN
    elif missing:
        state = BEHIND
    else:
        state = FRESH
    return {"state": state, "why": "missing" if missing else None,
            "prices_behind": missing,
            "snapshot_at": parts["snapshot"].get("updated_at"),
            "bars_at": parts["history"].get("updated_at"),
            "version": "|".join(str(parts[n].get("updated_at") or "")
                                for n in ("snapshot", "history"))}


def funds(now, report=None):
    """The funds and holdings card: the daily report."""

    if report is None:
        import fund_analysis
        try:
            with open(fund_analysis.report_path(), encoding="utf-8") as handle:
                report = json.load(handle)
        except (OSError, ValueError):
            report = {}
    built = report.get("built_at")
    age = _hours(built, now)
    if age is None:
        state = UNKNOWN
    elif age > FUND_HOURS:
        state = BEHIND
    else:
        state = FRESH
    return {"state": state, "why": "old-report" if state == BEHIND else None,
            "date": report.get("date"), "date_jalali": report.get("date_jalali"),
            "built_hours": age, "version": built or ""}


def fundamental(now=None, fresh=False):
    """{"now", "parts": {statements, outlook, funds, prices}}; cached
    CACHE_SECONDS. bootstrap.status() is read once for both its readers."""

    with _LOCK:
        cached, at = _CACHE["value"], _CACHE["at"]
        if not fresh and cached is not None and time.monotonic() - at < CACHE_SECONDS:
            return cached

    now = now or datetime.now(timezone.utc)
    parts = {}
    status = {}

    def market_status():
        if "value" not in status:
            import bootstrap
            status["value"] = bootstrap.status()
        return status["value"]

    for name, build in (("statements", lambda: statements(now)),
                        ("outlook", lambda: outlook(now, parts["statements"],
                                                    status=market_status())),
                        ("funds", lambda: funds(now)),
                        ("prices", lambda: prices(now, status=market_status()))):
        try:
            parts[name] = build()
        except Exception as exc:                                # noqa: BLE001
            # One part that cannot be read must not cost the others theirs.
            parts[name] = {"state": UNKNOWN, "why": "error",
                           "error": "%s: %s" % (type(exc).__name__, str(exc)[:160]),
                           "version": ""}
    import jalali
    # Tehran's date, so the panel can say "تا ساعت ۲۲:۱۹" for today's mark.
    value = {"now": now.isoformat(timespec="seconds"),
             "today_jalali": "%04d/%02d/%02d" % tuple(jalali.today_jalali()[:3]),
             "parts": parts}
    with _LOCK:
        _CACHE.update(at=time.monotonic(), value=value)
    return value
