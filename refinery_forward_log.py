"""The refinery model's estimates, written down before their outcome exists.

refinery.py reads the six listed refineries by their feed discount and
crack and puts a fiscal-year profit beside the generic outlook's. Neither
has been tested on years their author had not seen (an indicative test of
2026-11-26 favoured the generic method). This module writes both down once
a day, hash-chained, under the rules fixed before the first entry in
backtest_output/REFINERY_FORWARD_PROTOCOL.json, so the 1405 statements
(published about Tir 1406) can say which was nearer.

The chain is outlook_forward_log's (same canonical form, same hash, same
writer lock) with its own genesis; that log is not touched.

    python refinery_forward_log.py            append today's entry (once a day)
    python refinery_forward_log.py --status   verify the chain, show the head
"""

import argparse
import os
import sys
from datetime import datetime, timezone

import outlook_forward_log as ofl

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(ROOT, "backtest_output", "refinery_forward_log.jsonl")
PROTOCOL_PATH = os.path.join(ROOT, "backtest_output", "REFINERY_FORWARD_PROTOCOL.json")
GENESIS = "REFINERY-FORWARD-v1"
SPEC = "rfl-v1"


def rules_sha256(path=None):
    import refinery
    return ofl.protocol_sha256(path or refinery.RULES_PATH)


def append_entry(entry, path=None):
    """Chain `entry` onto the log and write it. Returns its hash."""

    path = path or LOG_PATH
    rows = ofl.read_log(path)
    prev = rows[-1]["entry_hash"] if rows else GENESIS
    entry = dict(entry)
    entry["entry_hash"] = ofl.entry_hash(prev, entry)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(ofl.canonical(entry) + "\n")
    return entry["entry_hash"]


def record(read):
    """One logged refinery, or None when its read names no year."""

    if not read or not read.get("available") or not read.get("fy"):
        return None
    base = read.get("base") or {}
    generic = read.get("generic") or {}
    r = ofl._round
    return {
        "ins_code": str(read["ins_code"]),
        "symbol": read.get("symbol"),
        "fy": read["fy"],
        "statement": {"end": (read.get("statement") or {}).get("period_end"),
                      "months": (read.get("statement") or {}).get("months")},
        "latest_report": read.get("latest_report"),
        "model": {"profit_fy": ofl._int((read.get("profit") or {}).get("fiscal_year")),
                  "eps_fy": r((read.get("eps") or {}).get("fiscal_year"), 2),
                  "eps_next12": r((read.get("eps") or {}).get("next12"), 2),
                  "reliable": bool(read.get("reliable"))},
        "inputs": {"base": base.get("label"), "base_end": base.get("end"),
                   "margin_usd": r(base.get("margin_usd"), 3),
                   "shift_usd": r(base.get("shift_usd"), 3),
                   "volume_approx": bool(base.get("volume_approx")),
                   "kbd_recent": r(read.get("kbd_recent"), 2),
                   "rate_now": r(read.get("rate_now"), 0),
                   "keep": r(read.get("keep"), 4),
                   "shares": ofl._int(read.get("shares")),
                   "regime": (read.get("regime") or {}).get("key")},
        "generic": {"fy": generic.get("fy"), "profit": ofl._int(generic.get("profit")),
                    "eps": r(generic.get("eps"), 2), "method": generic.get("method")},
    }


def build_entry(reads, now=None, protocol_hash=None, rules_hash=None):
    """The day's entry from refinery.summary()'s reads. Pure: no I/O."""

    moment = now or datetime.now(timezone.utc)
    names, skipped = [], 0
    for read in reads or ():
        rec = record(read)
        if rec is None:
            skipped += 1
            continue
        names.append(rec)
    names.sort(key=lambda r: r["ins_code"])
    return {"spec": SPEC,
            "date": ofl.tehran(moment).date().isoformat(),
            "logged_at": moment.astimezone(timezone.utc).isoformat(timespec="seconds"),
            "logged_at_jalali": ofl.jalali_stamp(moment),
            "protocol_sha256": protocol_hash,
            "rules_sha256": rules_hash,
            "skipped": skipped,
            "names": names}


def _default_reads():
    import refinery
    return refinery.summary()["refineries"]


def log_once(verbose=False, now=None, log_path=None, protocol_path=None,
             reads_fn=None):
    """Append today's entry, at most once per Tehran date. Never raises."""

    log_path = log_path or LOG_PATH

    def out(message):
        if verbose:
            ofl.say(message)
        return message

    if os.path.abspath(log_path) == os.path.abspath(LOG_PATH) and ofl._suite_running():
        return out("refinery forward log: the test suite never writes the live log")

    try:
        with ofl._WriterLock(log_path) as lock:
            if lock is None:
                return out("refinery forward log: another writer holds the log; "
                           "skipping this attempt")
            digest = ofl.protocol_sha256(protocol_path or PROTOCOL_PATH)
            if digest is None:
                return out("refinery forward log: protocol file missing; "
                           "refusing to log without the rules")
            rows = ofl.read_log(log_path)
            chain = ofl.verify_chain(rows, genesis=GENESIS)
            if not chain["intact"]:
                return out("refinery forward log: REFUSING to append to a broken "
                           "chain (entry %s)" % chain["broken_at"])
            if rows and rows[0].get("protocol_sha256") != digest:
                return out("refinery forward log: REFUSING -- the protocol changed "
                           "since entry 1; a changed protocol is a new log")
            moment = now or datetime.now(timezone.utc)
            today = ofl.tehran(moment).date().isoformat()
            if any(r.get("date") == today for r in rows):
                return out("refinery forward log: %s already logged" % today)
            entry = build_entry((reads_fn or _default_reads)(), now=moment,
                                protocol_hash=digest, rules_hash=rules_sha256())
            if not entry["names"]:
                return out("refinery forward log: no refinery read today; nothing logged")
            head = append_entry(entry, log_path)
            return out("refinery forward log: logged %s, %d names, head %s"
                       % (today, len(entry["names"]), head[:16]))
    except Exception as exc:                                    # noqa: BLE001
        return out("refinery forward log failed: %s: %s"
                   % (type(exc).__name__, str(exc)[:160]))


def status(log_path=None, protocol_path=None):
    rows = ofl.read_log(log_path or LOG_PATH)
    chain = ofl.verify_chain(rows, genesis=GENESIS)
    digest = ofl.protocol_sha256(protocol_path or PROTOCOL_PATH)
    return {"entries": len(rows), "chain": chain,
            "first_date": rows[0].get("date") if rows else None,
            "last_date": rows[-1].get("date") if rows else None,
            "protocol_sha256": digest,
            "protocol_matches": (not rows) or rows[0].get("protocol_sha256") == digest}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args(argv)
    if args.status:
        s = status()
        ofl.say("entries : %d (%s .. %s)" % (s["entries"], s["first_date"], s["last_date"]))
        ofl.say("chain   : %s" % ("intact" if s["chain"]["intact"]
                                  else "BROKEN at entry %s" % s["chain"]["broken_at"]))
        ofl.say("protocol: %s (%s)" % ((s["protocol_sha256"] or "MISSING")[:16],
                                       "matches entry 1" if s["protocol_matches"]
                                       else "DIFFERS from entry 1"))
        return 0 if s["chain"]["intact"] and s["protocol_matches"] else 1
    outcome = log_once(verbose=True)
    return 0 if (": logged " in outcome or "already logged" in outcome) else 1


if __name__ == "__main__":
    sys.exit(main(None))
