"""Equity, sector, mixed and leveraged funds: what they hold (2026-12-05).

WHY
---
The owner: "analyse funds -- and shares like تاصیکو, جهش, توان, پالایش -- in
the fundamental section, automatically, with a report." A fund has no
earnings of its own to put a P/E on; what it is worth is what it holds. Every
fund files a monthly «صورت وضعیت پورتفوی صندوق» on Codal: each share it holds,
the count, the month-end price and value, and its share of total assets.
This module keeps those filings, and the two series the analysis needs beside
them: the fund's NAV per unit (TSETMC, once a day) and its daily price.
fund_analysis.py reads them.

SOURCES (measured 2026-12-05)
-----------------------------
  * Codal search by the fund's symbol lists the portfolio letters (no letter
    code, no Excel export): their Attachment.aspx page links one workbook
    through DownloadFile.aspx -- a real .xlsx (openpyxl is not installed, so
    read_xlsx reads the XML itself). No CAPTCHA on that page that day; if one
    comes back the round stops, as for a throttle. Three requests a fund a
    month: search, attachment page, file.
  * The workbook's layout differs between fund managers: sheet names (« سهام»
    with a space), merged headers, extra columns. Columns are found by their
    header text at their real position (cell references, not order), and a
    row is believed only where count x price agrees with its value.
  * TSETMC: NAV (GetETFByInsCode) and price per fund (gold._fund_nav); daily
    bars through the provider. The bars go to fund_price_history, NOT
    price_history: several market-wide reads of that table do not filter to
    equities, and 170 funds there would be counted as the market (the lesson
    of the gold-fund bars, 2026-08-24, and of fund_flows).

WHEN
----
The Codal part runs inside the backfill campaign (codal_backfill._funds_due),
the one process that paces Codal all day: a few funds a round, a round an
hour, stopping at the first refusal. A fund is asked again only when its
stored month is behind the last finished month and it was not asked in the
last SEARCH_INTERVAL_HOURS. NAV and bars run once a day after the close, from
bootstrap's post-run (fund_analysis.daily).
"""

import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from io import BytesIO

import database
import jalali
import persian

# The kinds of fund read here (fund_flows.category): what they hold is
# mostly shares. Fixed-income, gold, commodity and property funds are not --
# a look-through to listed shares says nothing about them.
TARGET_CATEGORIES = ("leveraged", "equity", "mixed")
CATEGORY_FA = {"leveraged": "اهرمی", "equity": "سهامی/بخشی", "mixed": "مختلط"}

PORTFOLIO_TITLE = "صورت وضعیت پورتفوی صندوق"

# A fund whose stored month is behind is asked again after this long.
SEARCH_INTERVAL_HOURS = 20
# Funds per campaign round (at most three requests each) and rounds' gap.
PER_ROUND = 12
ROUND_SECONDS = 3600

# A row is believed when count x price is within this of its value (net
# sale value is the market value less ~1% selling cost).
ROW_AGREEMENT = 0.05
# ... and a sheet when this share of its rows agree.
SHEET_AGREEMENT = 0.6

CODAL = "https://codal.ir"


class Refused(Exception):
    """Codal said stop (throttle, CAPTCHA, a route failure): end the round."""


# ==============================
# STORE
# ==============================

def ensure_tables():
    conn = database._connect()
    try:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS fund_portfolio (
            ins_code TEXT NOT NULL, period_end TEXT NOT NULL,
            tracing_no TEXT, published_at TEXT, title TEXT,
            total_assets REAL, stock_value REAL, stock_weight REAL,
            holdings INTEGER, mix TEXT, agreement REAL, updated_at TEXT,
            PRIMARY KEY (ins_code, period_end));
        CREATE TABLE IF NOT EXISTS fund_portfolio_rows (
            ins_code TEXT NOT NULL, period_end TEXT NOT NULL,
            row_no INTEGER NOT NULL, name TEXT, shares REAL, price REAL,
            value REAL, weight REAL,
            PRIMARY KEY (ins_code, period_end, row_no));
        CREATE TABLE IF NOT EXISTS fund_portfolio_state (
            ins_code TEXT PRIMARY KEY, searched_at TEXT, outcome TEXT,
            tracing_no TEXT, error TEXT);
        CREATE TABLE IF NOT EXISTS fund_nav_history (
            ins_code TEXT NOT NULL, date TEXT NOT NULL, nav_redeem REAL,
            nav_issue REAL, close REAL, recorded_at TEXT,
            PRIMARY KEY (ins_code, date));
        CREATE TABLE IF NOT EXISTS fund_price_history (
            ins_code TEXT NOT NULL, date TEXT NOT NULL, close REAL,
            volume REAL, PRIMARY KEY (ins_code, date));
        """)
        conn.commit()
    finally:
        conn.close()


def _now():
    return datetime.now(timezone.utc)


def save_portfolio(ins_code, period_end, parsed, letter=None):
    """Store one fund-month; its rows replace any held for that month."""

    ensure_tables()
    letter = letter or {}
    conn = database._connect()
    try:
        conn.execute("""INSERT OR REPLACE INTO fund_portfolio VALUES
            (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
            str(ins_code), period_end, str(letter.get("tracing_no") or "") or None,
            letter.get("published_at"), letter.get("title"),
            parsed.get("total_assets"), parsed.get("stock_value"),
            parsed.get("stock_weight"), len(parsed.get("rows") or ()),
            json.dumps(parsed.get("mix") or {}, ensure_ascii=False),
            parsed.get("agreement"), _now().isoformat(timespec="seconds")))
        conn.execute("DELETE FROM fund_portfolio_rows WHERE ins_code = ? AND "
                     "period_end = ?", (str(ins_code), period_end))
        conn.executemany(
            "INSERT INTO fund_portfolio_rows VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(str(ins_code), period_end, k, r["name"], r.get("shares"),
              r.get("price"), r.get("value"), r.get("weight"))
             for k, r in enumerate(parsed.get("rows") or ())])
        conn.commit()
    finally:
        conn.close()


def load_latest(ins_codes=None):
    """{ins_code: {portfolio..., "rows": [...]}} for each fund's newest month."""

    ensure_tables()
    conn = database._connect()
    try:
        heads = conn.execute("""
            SELECT p.* FROM fund_portfolio p JOIN (
                SELECT ins_code, MAX(period_end) AS m FROM fund_portfolio
                GROUP BY ins_code) q
              ON q.ins_code = p.ins_code AND q.m = p.period_end""").fetchall()
        names = [d[0] for d in conn.execute(
            "SELECT * FROM fund_portfolio LIMIT 0").description]
        rows = conn.execute("""
            SELECT r.ins_code, r.period_end, r.name, r.shares, r.price, r.value,
                   r.weight FROM fund_portfolio_rows r JOIN (
                SELECT ins_code, MAX(period_end) AS m FROM fund_portfolio
                GROUP BY ins_code) q
              ON q.ins_code = r.ins_code AND q.m = r.period_end
            ORDER BY r.ins_code, r.row_no""").fetchall()
    finally:
        conn.close()
    wanted = None if ins_codes is None else {str(c) for c in ins_codes}
    out = {}
    for head in heads:
        record = dict(zip(names, head))
        if wanted is not None and record["ins_code"] not in wanted:
            continue
        try:
            record["mix"] = json.loads(record.get("mix") or "{}")
        except ValueError:
            record["mix"] = {}
        record["rows"] = []
        out[record["ins_code"]] = record
    for code, _period, name, shares, price, value, weight in rows:
        if code in out:
            out[code]["rows"].append({"name": name, "shares": shares, "price": price,
                                      "value": value, "weight": weight})
    return out


def _state():
    ensure_tables()
    conn = database._connect()
    try:
        return {r[0]: {"searched_at": r[1], "outcome": r[2], "tracing_no": r[3],
                       "error": r[4]}
                for r in conn.execute("SELECT * FROM fund_portfolio_state")}
    finally:
        conn.close()


def _record_state(ins_code, outcome, tracing_no=None, error=None, now=None):
    conn = database._connect()
    try:
        conn.execute("INSERT OR REPLACE INTO fund_portfolio_state VALUES (?, ?, ?, ?, ?)",
                     (str(ins_code), (now or _now()).isoformat(timespec="seconds"),
                      outcome, tracing_no, (error or "")[:300] or None))
        conn.commit()
    finally:
        conn.close()


# ==============================
# WHICH FUNDS
# ==============================

def targets():
    """The funds read here, most worth reading first: leveraged, then by the
    rials the public traded in them over the last 20 stored sessions.

    [{"ins_code", "symbol", "symbol_raw", "name", "category"}]
    """

    import fund_flows

    kinds = {c: f for c, f in fund_flows.funds().items()
             if f["category"] in TARGET_CATEGORIES}
    raw = {str(r["ins_code"]): r for r in database.load_instruments(equities_only=False)
           if str(r["ins_code"]) in kinds}
    traded = {}
    try:
        conn = database._connect()
        try:
            for code, value in conn.execute("""
                SELECT ins_code, SUM(COALESCE(individual_buy_value, 0) +
                                     COALESCE(individual_sell_value, 0))
                FROM fund_flow_history
                WHERE date >= date((SELECT MAX(date) FROM fund_flow_history), '-30 days')
                GROUP BY ins_code"""):
                traded[str(code)] = value or 0.0
        finally:
            conn.close()
    except Exception:                                           # noqa: BLE001
        pass
    out = []
    for code, fund in kinds.items():
        inst = raw.get(code) or {}
        out.append({"ins_code": code, "symbol": fund["symbol"],
                    "symbol_raw": inst.get("symbol_raw") or fund["symbol"],
                    "name": fund["name"], "category": fund["category"]})
    out.sort(key=lambda f: (f["category"] != "leveraged", -traded.get(f["ins_code"], 0.0),
                            f["symbol"] or ""))
    return out


def month_end(jy, jm):
    if jm <= 6:
        day = 31
    elif jm <= 11:
        day = 30
    else:
        day = 30 if jalali.is_jalali_leap(jy) else 29
    return "%04d/%02d/%02d" % (jy, jm, day)


def expected_period(today=None):
    """The last finished Jalali month's end: the newest portfolio a fund can
    have filed."""

    jy, jm, _jd = jalali.today_jalali(today or date.today())
    py, pm = jalali.add_months(jy, jm, -1)
    return month_end(py, pm)


def due(now=None, funds=None):
    """The funds to ask Codal about, in targets() order."""

    now = now or _now()
    expected = expected_period(now.date())
    stored = {c: r["period_end"] for c, r in load_latest().items()}
    state = _state()
    out = []
    for fund in (targets() if funds is None else funds):
        held = stored.get(fund["ins_code"])
        if held and held >= expected:
            continue
        asked = (state.get(fund["ins_code"]) or {}).get("searched_at")
        if asked:
            try:
                age = (now - datetime.fromisoformat(asked)).total_seconds() / 3600
            except ValueError:
                age = None
            if age is not None and age < SEARCH_INTERVAL_HOURS:
                continue
        out.append(fund)
    return out


# ==============================
# THE WORKBOOK
# ==============================

_M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS = {"m": _M}
_REF = re.compile(r"([A-Z]+)(\d+)")


def _column(ref):
    letters = _REF.match(ref or "")
    if not letters:
        return None
    n = 0
    for ch in letters.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(content):
    """{sheet name: [[cell, ...], ...]} -- each row a list placed by column
    (a cell's reference, not its order), None where nothing is."""

    book = zipfile.ZipFile(BytesIO(content))
    names = set(book.namelist())
    shared = []
    if "xl/sharedStrings.xml" in names:
        for item in ET.fromstring(book.read("xl/sharedStrings.xml")).findall("m:si", _NS):
            shared.append("".join(t.text or "" for t in item.iter("{%s}t" % _M)))
    rels = {r.get("Id"): r.get("Target")
            for r in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for sheet in ET.fromstring(book.read("xl/workbook.xml")).find("m:sheets", _NS):
        target = (rels.get(sheet.get("{%s}id" % _R)) or "").lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        if target not in names:
            continue
        data = ET.fromstring(book.read(target)).find("m:sheetData", _NS)
        rows = []
        for row in data if data is not None else ():
            cells = {}
            for cell in row:
                col = _column(cell.get("r"))
                if col is None:
                    col = len(cells)
                kind = cell.get("t")
                value = cell.find("m:v", _NS)
                if kind == "inlineStr":
                    node = cell.find("m:is", _NS)
                    text = "".join(t.text or "" for t in node.iter("{%s}t" % _M)) \
                        if node is not None else None
                elif value is None:
                    text = None
                elif kind == "s":
                    try:
                        text = shared[int(value.text)]
                    except (ValueError, IndexError):
                        text = None
                else:
                    text = value.text
                cells[col] = text
            rows.append([cells.get(i) for i in range(max(cells) + 1)] if cells else [])
        out[sheet.get("name")] = rows
    return out


_MARKS = re.compile(r"[‎‏‪-‮﻿]")


def _clean(text):
    """A cell's text without direction marks, Persian letters folded."""

    if text is None:
        return ""
    return persian.normalize(_MARKS.sub("", str(text))).strip()


def _key(text):
    """Header text for matching: no spaces, no zero-width joiners."""

    return re.sub(r"[\s‌]", "", _clean(text))


def _number(text):
    if text is None:
        return None
    s = _clean(text).replace(",", "").replace("٬", "")
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        value = float(s)
    except ValueError:
        return None
    return -value if negative else value


def _cell(row, col):
    return row[col] if col is not None and col < len(row) else None


def _header(rows, limit=40):
    """(row index, columns) of a holdings header: the row naming the market
    price per share. None if there is none."""

    for i, row in enumerate(rows[:limit]):
        keys = [_key(c) for c in row]
        prices = [k for k, c in enumerate(keys) if "قیمتبازار" in c]
        if not prices:
            continue
        price = max(prices)
        values = [k for k, c in enumerate(keys) if "خالصارزشفروش" in c
                  or c in ("ارزشبازار", "ارزشروز")]
        weights = [k for k, c in enumerate(keys) if c.startswith("درصد")]
        counts = [k for k, c in enumerate(keys) if c == "تعداد" and k < price]
        names = [k for k, c in enumerate(keys)
                 if c in ("شرکت", "نامشرکت", "شرح", "نامسهام", "سهام", "نام")]
        if not values:
            continue
        name = names[0] if names else next((k for k, c in enumerate(keys) if c), 0)
        return i, {"name": name, "count": max(counts) if counts else None,
                   "price": price, "value": max(values),
                   "weight": max(weights) if weights else None}
    return None


def _total_assets(rows):
    """The «کل دارایی» figure a sheet states, or None."""

    for row in rows[:40]:
        if any("کلدارایی" in _key(c) for c in row):
            numbers = [_number(c) for c in row]
            numbers = [n for n in numbers if n and n > 1e6]
            if numbers:
                return max(numbers)
    return None


def _holdings(rows, start, cols):
    out = []
    for row in rows[start + 1:]:
        name = _clean(_cell(row, cols["name"]))
        if not name:
            continue
        if _key(name).startswith("جمع"):
            break
        value = _number(_cell(row, cols["value"]))
        if value is None:
            continue
        shares = _number(_cell(row, cols["count"]))
        price = _number(_cell(row, cols["price"]))
        weight = _number(_cell(row, cols["weight"]))
        if not value and not shares:
            continue                    # sold out during the month
        out.append({"name": name, "shares": shares, "price": price,
                    "value": value, "weight": weight})
    return out


def _agrees(row):
    if not (row.get("shares") and row.get("price") and row.get("value")):
        return None
    return abs(row["shares"] * row["price"] / row["value"] - 1.0) <= ROW_AGREEMENT


# The rest of the assets, by the sheet that lists them (a fund's money in
# other funds, bonds, deposits, commodity certificates, options).
_MIX_SHEETS = (("funds", ("صندوق",)), ("bonds", ("اوراق",)), ("deposits", ("سپرده",)),
               ("commodity", ("کالا", "گواهی")), ("derivatives", ("مشتقه", "اختیار")))


def _sheet_weight(rows):
    """The share of total assets one asset sheet states (its «جمع» row at
    the percent column), or None."""

    for i, row in enumerate(rows[:40]):
        keys = [_key(c) for c in row]
        weights = [k for k, c in enumerate(keys) if c.startswith("درصد")]
        if not weights:
            continue
        col = max(weights)
        total = 0.0
        for later in rows[i + 1:]:
            first = next((_key(c) for c in later if _clean(c)), "")
            value = _number(_cell(later, col))
            if first.startswith("جمع"):
                return value if value is not None else total
            if value is not None:
                total += value
        return total
    return None


def parse_portfolio(sheets):
    """The share holdings of one fund-month, or None when no sheet reads.

    {"rows": [{"name", "shares", "price", "value", "weight"}],
     "stock_value", "total_assets", "stock_weight", "agreement", "mix"}.
    `weight` is each holding's share of total assets (a fraction).
    """

    found = []
    for name, rows in sheets.items():
        title = _key(name)
        if "درآمد" in title or "سود" in title:
            continue
        head = _header(rows)
        if not head:
            continue
        found.append((0 if "سهام" in title else 1, name, head))
    if not found:
        return None
    found.sort(key=lambda x: x[0])
    _rank, name, (start, cols) = found[0]
    rows = sheets[name]
    holdings = _holdings(rows, start, cols)
    if not holdings:
        return None
    checks = [a for a in (_agrees(r) for r in holdings) if a is not None]
    agreement = (sum(checks) / len(checks)) if checks else None
    if agreement is not None and agreement < SHEET_AGREEMENT:
        return None
    weights = [r["weight"] for r in holdings if r.get("weight") is not None]
    if weights and sum(weights) > 1.5:          # written as percent
        for r in holdings:
            if r.get("weight") is not None:
                r["weight"] /= 100.0
    stock_value = sum(r["value"] for r in holdings if r.get("value"))
    stock_weight = sum(r["weight"] for r in holdings if r.get("weight")) or None
    total = _total_assets(rows)
    if not total and stock_weight:
        total = stock_value / stock_weight
    if total and stock_value:
        stock_weight = stock_value / total
    mix = {}
    for key, words in _MIX_SHEETS:
        for sheet, sheet_rows in sheets.items():
            title = _key(sheet)
            if "درآمد" in title or "سود" in title or "تعدیل" in title or sheet == name:
                continue
            if key == "deposits" and ("کالا" in title or "گواهی" in title):
                continue                # «سپرده کالا»: commodity, not a bank
            if any(w in title for w in words):
                try:
                    weight = _sheet_weight(sheet_rows)
                except Exception:                               # noqa: BLE001
                    weight = None
                if weight is not None:
                    mix[key] = (mix.get(key) or 0.0) + (weight / 100.0 if weight > 1.5
                                                       else weight)
                break
    return {"rows": holdings, "stock_value": stock_value, "total_assets": total,
            "stock_weight": stock_weight, "agreement": agreement, "mix": mix}


_PERIOD = re.compile(r"(1[34]\d\d/\d\d/\d\d)")


def period_of(title):
    found = _PERIOD.findall(persian.normalize(title or ""))
    return found[-1] if found else None


# ==============================
# CODAL
# ==============================

_DOWNLOAD = re.compile(r"DownloadFile\.aspx\?id=([^&'\"\s)]+)")
_CAPTCHA = ("تأیید کاربر", "تایید کاربر", "Captcha", "captcha")


def newest_letter(client, fund):
    """The fund's newest portfolio letter on Codal, or None. Raises Refused."""

    result = client.search_letters(fund["symbol_raw"], pages=1)
    if not result.ok:
        if getattr(result, "transient", False):
            raise Refused(str(result.error)[:200])
        return None
    want = _key(PORTFOLIO_TITLE)
    letters = [l for l in result.data or ()
               if want in _key(l.get("title")) and period_of(l.get("title"))
               and _clean(l.get("symbol")) == _clean(fund["symbol_raw"])]
    if not letters:
        return None
    return max(letters, key=lambda l: (period_of(l["title"]), l.get("published_at") or ""))


def _get(client, url):
    try:
        return client._get(url)
    except Exception as exc:                                    # noqa: BLE001
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (404, 410):
            return None
        raise Refused("%s: %s" % (type(exc).__name__, str(exc)[:160]))


def download(client, letter):
    """The letter's workbook bytes, from the archive or Codal. Raises Refused."""

    import codal

    tracing = str(letter.get("tracing_no") or "")
    held = codal.archive_read("fund_" + tracing) if tracing else None
    if held and held[:2] == b"PK":
        return held
    page_url = letter.get("attachment_url") or letter.get("url") or ""
    if not page_url:
        return None
    page = _get(client, page_url if page_url.startswith("http") else CODAL + page_url)
    if page is None:
        return None
    text = page.text or ""
    if any(word in text for word in _CAPTCHA) and "DownloadFile" not in text:
        raise Refused("captcha")
    for file_id in _DOWNLOAD.findall(text):
        response = _get(client, CODAL + "/Reports/DownloadFile.aspx?id=" +
                        file_id.replace("&#39;", ""))
        body = response.content if response is not None else b""
        if body[:2] == b"PK":
            if tracing:
                codal.archive_write("fund_" + tracing, body)
            return body
    return None


def fetch_one(client, fund, now=None):
    """Bring one fund's newest portfolio into the store.

    {"outcome": stored|current|none|unreadable|refused, ...}. Raises
    nothing; a refusal is the outcome the caller stops on.
    """

    out = {"symbol": fund["symbol"], "outcome": None}
    try:
        letter = newest_letter(client, fund)
        if not letter:
            out["outcome"] = "none"
        else:
            period = period_of(letter["title"])
            held = load_latest([fund["ins_code"]]).get(fund["ins_code"])
            if held and held["period_end"] >= period and \
                    str(held.get("tracing_no")) == str(letter.get("tracing_no")):
                out["outcome"] = "current"
            else:
                body = download(client, letter)
                parsed = None
                if body:
                    try:
                        parsed = parse_portfolio(read_xlsx(body))
                    except Exception as exc:                    # noqa: BLE001
                        out["error"] = "read: %s" % exc
                if parsed:
                    save_portfolio(fund["ins_code"], period, parsed, letter)
                    out.update(outcome="stored", period=period,
                               holdings=len(parsed["rows"]))
                else:
                    out["outcome"] = "unreadable"
            out["tracing_no"] = str(letter.get("tracing_no") or "") or None
    except Refused as exc:
        out.update(outcome="refused", error=str(exc))
    except Exception as exc:                                    # noqa: BLE001
        out.update(outcome="unreadable", error="%s: %s" % (type(exc).__name__, exc))
    if out["outcome"] != "refused":
        _record_state(fund["ins_code"], out["outcome"], out.get("tracing_no"),
                      out.get("error"), now)
    return out


def update(limit=PER_ROUND, client=None, verbose=False, now=None, funds=None):
    """One round: the due funds, up to `limit`, stopping at the first
    refusal. {"asked", "stored", "outcomes": {...}, "refused": bool}."""

    import codal
    import codal_monthly

    ensure_tables()
    lock = codal_monthly._single_instance("fund_portfolio.lock")
    if lock is None:
        return {"asked": 0, "stored": 0, "outcomes": {}, "refused": False,
                "skipped": "another round is running"}
    try:
        client = client or codal.CodalClient()
        todo = due(now, funds)[:limit]
        totals = {"asked": 0, "stored": 0, "outcomes": {}, "refused": False,
                  "due": len(due(now, funds))}
        for fund in todo:
            got = fetch_one(client, fund, now)
            totals["asked"] += 1
            totals["outcomes"][got["outcome"]] = totals["outcomes"].get(got["outcome"], 0) + 1
            if verbose:
                print("  fund %s: %s%s" % (fund["symbol"], got["outcome"],
                                           (" " + got["period"]) if got.get("period") else ""),
                      flush=True)
            if got["outcome"] == "stored":
                totals["stored"] += 1
            if got["outcome"] == "refused":
                totals["refused"] = True
                break
        return totals
    finally:
        lock.close()


# ==============================
# TSETMC: NAV AND PRICE
# ==============================

def _iso(deven):
    text = str(deven or "")
    if len(text) == 8 and text.isdigit():
        return "%s-%s-%s" % (text[:4], text[4:6], text[6:])
    return None


def record_nav(codes=None, snapshot=None):
    """Store today's NAV and price for the target funds; rows written."""

    ensure_tables()
    codes = [f["ins_code"] for f in targets()] if codes is None else list(codes)
    if snapshot is None:
        import gold
        snapshot = gold.nav_snapshot(codes)
    stamp = _now().isoformat(timespec="seconds")
    rows = []
    for code, row in (snapshot or {}).items():
        day = _iso((row or {}).get("date"))
        if not day or not row.get("nav_redeem"):
            continue
        rows.append((str(code), day, row.get("nav_redeem"), row.get("nav_issue"),
                     row.get("close") or row.get("last"), stamp))
    if rows:
        conn = database._connect()
        try:
            conn.executemany("INSERT OR REPLACE INTO fund_nav_history VALUES "
                             "(?, ?, ?, ?, ?, ?)", rows)
            conn.commit()
        finally:
            conn.close()
    return len(rows)


def load_series(table, ins_codes, since=None):
    """{ins_code: [(date, value...)]} from fund_nav_history or fund_price_history."""

    ensure_tables()
    if table not in ("fund_nav_history", "fund_price_history"):
        raise ValueError(table)
    column = "nav_redeem, close" if table == "fund_nav_history" else "close"
    codes = [str(c) for c in ins_codes]
    out = {c: [] for c in codes}
    if not codes:
        return out
    conn = database._connect()
    try:
        marks = ",".join("?" * len(codes))
        query = "SELECT ins_code, date, %s FROM %s WHERE ins_code IN (%s)" % (
            column, table, marks)
        params = list(codes)
        if since:
            query += " AND date >= ?"
            params.append(since)
        for row in conn.execute(query + " ORDER BY ins_code, date", params):
            out[row[0]].append(tuple(row[1:]))
    finally:
        conn.close()
    return out


def update_bars(codes=None, verbose=False):
    """The funds' daily closes into fund_price_history; series stored."""

    import pandas as pd
    import seed_import

    ensure_tables()
    codes = [f["ins_code"] for f in targets()] if codes is None else list(codes)
    held = load_series("fund_price_history", codes)
    fresh = [c for c in codes if not held.get(c)]
    stale = [c for c in codes if held.get(c)]
    provider = seed_import.get_provider()
    stored = 0
    for batch, count in ((fresh, 300), (stale, 30)):
        if not batch:
            continue
        results = provider.get_histories(batch, count=count)
        for code, result in results.items():
            if not seed_import._live(result):
                continue
            frame = result.data
            if frame is None or frame.empty or "close" not in frame:
                continue
            frame = frame.copy()
            frame["date"] = pd.to_datetime(frame["date"], errors="coerce").dt.strftime("%Y-%m-%d")
            volume = frame["volume"] if "volume" in frame else None
            rows = [(str(code), d, float(c), (float(v) if v is not None and not pd.isna(v) else None))
                    for d, c, v in zip(frame["date"], frame["close"],
                                       volume if volume is not None else [None] * len(frame))
                    if isinstance(d, str) and c and not pd.isna(c)]
            if not rows:
                continue
            conn = database._connect()
            try:
                conn.executemany("INSERT OR REPLACE INTO fund_price_history VALUES "
                                 "(?, ?, ?, ?)", rows)
                conn.commit()
            finally:
                conn.close()
            stored += 1
    if verbose:
        print("fund bars: %d of %d series stored" % (stored, len(codes)), flush=True)
    return stored


# ==============================
# CLI
# ==============================

def status():
    ensure_tables()
    funds = targets()
    latest = load_latest()
    state = _state()
    by_period = {}
    for code, rec in latest.items():
        by_period[rec["period_end"]] = by_period.get(rec["period_end"], 0) + 1
    outcomes = {}
    for code, s in state.items():
        outcomes[s["outcome"]] = outcomes.get(s["outcome"], 0) + 1
    return {"targets": len(funds), "with_portfolio": len(latest),
            "by_period": dict(sorted(by_period.items(), reverse=True)),
            "outcomes": outcomes, "due": len(due(funds=funds)),
            "expected_period": expected_period()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update", action="store_true", help="one Codal round")
    parser.add_argument("--limit", type=int, default=PER_ROUND)
    parser.add_argument("--nav", action="store_true", help="record today's NAV")
    parser.add_argument("--bars", action="store_true", help="update daily closes")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args(argv)
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:                                       # noqa: BLE001
            pass
    if args.update:
        print(json.dumps(update(limit=args.limit, verbose=True), ensure_ascii=False))
    if args.nav:
        print("fund NAV: %d rows" % record_nav())
    if args.bars:
        update_bars(verbose=True)
    if args.status or not (args.update or args.nav or args.bars):
        print(json.dumps(status(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
