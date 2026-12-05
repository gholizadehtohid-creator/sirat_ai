"""refinery.py: the feed discount, the crack, and the refinery model's year
(approved by the owner 2026-12-05), and its forward log."""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import codal_monthly  # noqa: E402
import fundamental_db  # noqa: E402
import monthly_reports as mr  # noqa: E402
import refinery as rf  # noqa: E402
import refinery_forward_log as rfl  # noqa: E402

BBL = rf.BBL_PER_M3
RATE = 1_000_000.0
REF = {"ins_code": "9", "symbol": "شتست", "name": "پالایش آزمون",
       "nameplate_kbd": 100, "crude": "light"}


def rules():
    return rf.load_rules()


def series(months, rate=RATE):
    """fx.py's shape: a few days of each Jalali month at one rate."""

    return [("2026-01-01", "%04d/%02d/%02d" % (y, m, d), rate)
            for y, m in months for d in (5, 15)]


def m3_for(kbd, days):
    return kbd * 1e3 * days / BBL


def report(period_end, month_kbd=100, ytd_kbd=100, margin_usd=10.0, feed_usd=60.0,
           prev_kbd=100, cond_m3=0.0, rate=RATE):
    """A monthly report whose month and year-to-date columns run `kbd` and
    earn `margin_usd` a barrel over a feed of `feed_usd` a barrel."""

    y, m = (int(p) for p in period_end.split("/")[:2])
    cols = {}
    for col, kbd, months in (("month", month_kbd, [(y, m)]),
                             ("ytd", ytd_kbd, [(y, k) for k in range(1, m + 1)]),
                             ("ytd_prev", prev_kbd, [(y - 1, k) for k in range(1, m + 1)])):
        days = sum(rf.month_days(*ym) for ym in months)
        bbl = kbd * 1e3 * days
        feed = feed_usd * bbl * rate
        cols[col] = {"qty": bbl / BBL - cond_m3, "feed": feed,
                     "sales": feed + margin_usd * bbl * rate, "purchases": feed}
    items = [{"name": "نفت خام", "unit": "متر مکعب",
              **{c: {"sales_qty": v["qty"], "amount": v["feed"]} for c, v in cols.items()}}]
    if cond_m3:
        items.append({"name": "میعانات گازی", "unit": "متر مکعب",
                      **{c: {"sales_qty": cond_m3, "amount": 0.0} for c in cols}})
    return {"period_end": period_end, "title": "منتهی به %s" % period_end,
            "tracing_no": "t" + period_end.replace("/", ""),
            "sales": {c: v["sales"] for c, v in cols.items()},
            "purchases": {c: v["purchases"] for c, v in cols.items()},
            "purchase_items": items, "products": []}


def statement(period_end, months, gp, np_, capital=1e13, consolidated=False):
    return {"period_end": period_end, "period_months": months,
            "consolidated": consolidated,
            "items": {"gross_profit": gp, "net_profit": np_, "capital": capital}}


class RulesTests(unittest.TestCase):

    def test_the_shipped_rules_cover_time_without_a_gap_or_an_overlap(self):
        regs = sorted(rules()["regimes"], key=lambda r: rf._ymd(r["from"]))
        for a, b in zip(regs, regs[1:]):
            y, m, d = rf._ymd(a["to"])
            nxt = (y, m, d + 1) if d < rf.month_days(y, m) else (
                (y, m + 1, 1) if m < 12 else (y + 1, 1, 1))
            self.assertEqual(rf._ymd(b["from"]), nxt, (a["key"], b["key"]))
        self.assertIsNone(regs[-1]["to"])
        self.assertEqual(len(rules()["refineries"]), 6)
        for r in rules()["refineries"]:
            self.assertIn(r["crude"], ("light", "heavy", "mixed"))
        for g in regs:
            self.assertTrue(g["sources"], g["key"])

    def test_a_month_split_between_regimes_goes_by_its_days(self):
        spans = {r["key"]: d for r, d in rf.regime_days(rules(), 1405, 3)}
        self.assertEqual(spans, {"freeze_1405_q1": 22, "platts_1405": 9})
        self.assertEqual(rf.regime_of(rules(), 1405, 3)["key"], "freeze_1405_q1")
        self.assertEqual(rf.regime_of(rules(), 1405, 7)["key"], "res81312")
        self.assertEqual(rf.regime_of(rules(), 1406, 5)["key"], "res81312")

    def test_the_discount_weighs_crude_type_and_condensate(self):
        d, k = rf.discount_terms(rules(), [(1405, 7)], "light", 0.0)
        self.assertAlmostEqual(d, 2.0)
        self.assertAlmostEqual(k, 1 / 0.95 - 1)
        d, _ = rf.discount_terms(rules(), [(1405, 7)], "mixed", 0.0)
        self.assertAlmostEqual(d, (2.0 + 4.1) / 2)
        d, _ = rf.discount_terms(rules(), [(1405, 7)], "heavy", 0.25)
        self.assertAlmostEqual(d, 0.75 * 4.1 + 0.25 * 3.1)
        # Over a quarter split by the Khordad change: weighted by days.
        d, _ = rf.discount_terms(rules(), [(1405, 6), (1405, 7)], "light", 0.0)
        self.assertAlmostEqual(d, (5.0 * 31 + 2.0 * 30) / 61)


class WindowTests(unittest.TestCase):

    def test_margin_discount_and_crack_in_dollars_a_barrel(self):
        rates = rf.monthly_rates(series([(1405, 7)]))
        w = rf.read_window(report("1405/07/30", margin_usd=12.0, feed_usd=57.0),
                           "month", REF, rules(), rates)
        self.assertTrue(w["readable"])
        self.assertAlmostEqual(w["kbd"], 100.0)
        self.assertAlmostEqual(w["margin_usd"], 12.0)
        self.assertAlmostEqual(w["discount_usd"], 57.0 * (1 / 0.95 - 1) + 2.0)
        self.assertAlmostEqual(w["crack_usd"], 12.0 - w["discount_usd"])
        self.assertEqual(w["regimes"], ["res81312"])

    def test_a_volume_in_another_unit_is_not_read(self):
        """شبریز's Mehr 1405 report filed its 1404 column at 2.6 billion m3."""

        rates = rf.monthly_rates(series([(1404, k) for k in range(1, 8)]))
        rep = report("1405/07/30")
        rep["purchase_items"][0]["ytd_prev"]["sales_qty"] *= 1000
        w = rf.read_window(rep, "ytd_prev", REF, rules(), rates)
        self.assertFalse(w["readable"])
        self.assertIn("واحد", w["why"])

    def test_no_rate_no_reading(self):
        w = rf.read_window(report("1405/07/30"), "month", REF, rules(), {})
        self.assertFalse(w["readable"])


class StatementTests(unittest.TestCase):

    def test_quarters_from_cumulative_statements_on_one_basis(self):
        rows = [statement("1405/06/31", 6, 30.0, 20.0), statement("1405/03/31", 3, 10.0, 8.0),
                statement("1404/12/29", 12, 50.0, 40.0, consolidated=True),
                statement("1404/09/30", 9, 35.0, 30.0)]
        q = rf.statement_quarters(rows)
        self.assertEqual([(r["fiscal_year"], r["quarter"]) for r in q], [(1405, 2), (1405, 1)])
        self.assertEqual(q[0]["gross_profit"], 20.0)
        self.assertEqual(q[0]["net_profit"], 12.0)
        self.assertEqual(q[0]["months"], [(1405, 4), (1405, 5), (1405, 6)])


class AnalyseTests(unittest.TestCase):
    """One refinery, hand-built: 100 kbd all year, $10 a barrel of gross
    profit in Q1 1405 (a freeze), the Mehr cut of D (light 5 -> 2) since."""

    def setUp(self):
        months = [(1404, k) for k in range(1, 13)] + [(1405, k) for k in range(1, 10)]
        self.rates = series(months)
        q1_gp = 10.0 * 100e3 * 93 * RATE
        self.stmts = [statement("1405/06/31", 6, 2e14, 1.6e14),
                      statement("1405/03/31", 3, q1_gp, 0.7e14)]
        self.reports = [report("1405/08/30", margin_usd=8.0), report("1405/07/30", margin_usd=6.0)]

    def read(self, **kw):
        return rf.analyse(REF, self.reports, self.stmts, rules(), self.rates, **kw)

    def test_the_year_is_the_statement_plus_the_rest_at_the_moved_margin(self):
        r = self.read(price=10_000.0, generic={"fy": "1405/12", "profit": 1e15, "eps": 50_000.0})
        self.assertTrue(r["available"], r.get("why"))
        self.assertEqual(r["fy"], "1405/12")
        self.assertEqual(r["base"]["label"], "فصل 1 سال 1405")
        self.assertAlmostEqual(r["base"]["gp_usd"], 10.0)
        self.assertAlmostEqual(r["base"]["shift_usd"], -3.0)
        self.assertAlmostEqual(r["keep"], 0.8)
        days = 30 + 30 + 30 + 30 + 30 + rf.month_days(1405, 12)
        rest = 7.0 * 100e3 * days * RATE * 0.8
        self.assertAlmostEqual(r["profit"]["rest"] / rest, 1.0, places=9)
        self.assertAlmostEqual(r["eps"]["fiscal_year"], (1.6e14 + rest) / 1e10)
        ahead = sum(rf.month_days(*ym) for ym in rf.months_after((1405, 8), 12))
        self.assertAlmostEqual(r["eps"]["next12"], 7.0 * 100e3 * ahead * RATE * 0.8 / 1e10)
        self.assertAlmostEqual(r["pe"]["next12"], 10_000.0 / r["eps"]["next12"])
        self.assertEqual(r["rest_reported"], ["1405/07", "1405/08"])
        self.assertAlmostEqual(r["generic"]["gap_pct"],
                               (r["eps"]["fiscal_year"] / 50_000.0 - 1) * 100)

    def test_the_cut_of_d_and_the_scenarios(self):
        r = self.read()
        days = 30 + 30 + 30 + 30 + 30 + rf.month_days(1405, 12)
        self.assertAlmostEqual(r["d_change"]["usd"], -3.0)
        self.assertAlmostEqual(r["d_change"]["eps_fy"],
                               -3.0 * 100e3 * days * RATE * 0.8 / 1e10)
        keys = [s["key"] for s in r["scenarios"]]
        self.assertEqual(keys[:3], ["rate-10", "rate+10", "rate+20"])
        # The rate scenario moves only the months not yet reported.
        up = next(s for s in r["scenarios"] if s["key"] == "rate+10")
        future = 30 + 30 + 30 + rf.month_days(1405, 12)
        self.assertAlmostEqual(up["eps_fy"] - r["eps"]["fiscal_year"],
                               0.1 * 7.0 * 100e3 * future * RATE * 0.8 / 1e10)
        # The freeze lifted from Azar at Q2's margin (Platts), moved to today's D.
        lifted = next(s for s in r["scenarios"] if s["key"] == "lifted")
        q2 = (2e14 - 10.0 * 100e3 * 93 * RATE) / (100e3 * 93) / RATE
        self.assertAlmostEqual(lifted["margin_usd"], q2 - 3.0)
        self.assertAlmostEqual(r["per_usd"]["fiscal_year"], 100e3 * days * RATE * 0.8 / 1e10)
        self.assertEqual(r["current_months"]["months"], ["1405/07", "1405/08"])
        self.assertAlmostEqual(r["current_months"]["margin_usd"], 7.0)

    def test_the_regimes_own_months_less_the_prior_years_conversion(self):
        prior_gp = (10.0 - 2.5) * 100e3 * 186 * RATE      # $2.5/bbl of conversion in 1404
        self.stmts.append(statement("1404/06/31", 6, prior_gp, 1e14))
        rep6 = report("1405/06/30", margin_usd=10.0)
        rep6["period_end"] = "1405/06/31"
        self.reports.append(rep6)
        r = self.read()
        self.assertAlmostEqual(r["conversion_usd"], 2.5)
        measured = next(s for s in r["scenarios"] if s["key"] == "measured")
        self.assertAlmostEqual(measured["margin_usd"], 7.0 - 2.5)

    def test_uneven_runs_mark_the_number_unreliable(self):
        self.reports = [report("1405/08/30", month_kbd=100, ytd_kbd=60),
                        report("1405/07/30", month_kbd=100, ytd_kbd=60)]
        r = self.read()
        self.assertFalse(r["reliable"])
        self.assertTrue(any("قابل اتکا" in w for w in r["warnings"]))

    def test_nothing_stored_says_why(self):
        r = rf.analyse(REF, [], self.stmts, rules(), self.rates)
        self.assertFalse(r["available"])
        r = rf.analyse(REF, self.reports, [], rules(), self.rates)
        self.assertFalse(r["available"])
        self.assertIn("صورت مالی", r["why"])

    def test_a_company_not_in_the_rules_is_not_a_refinery(self):
        self.assertIsNone(rf.refinery_for("123", rules()))
        self.assertIsNone(rf.for_code("123", rules=rules()))


class ProductTests(unittest.TestCase):

    def test_groups_by_filed_spellings(self):
        g = lambda n: rf.product_group(n)[0]
        self.assertEqual(g("نفت گار با گوگرد بیشتر از 10PPM"), "gasoil")
        self.assertEqual(g("نفت و گاز بورو با گوگرد کمتر مساوی 10PPM"), "gasoil")
        self.assertEqual(g("نفت کوره"), "fuel_oil")
        self.assertEqual(g("گوگرد"), "sulfur")
        self.assertEqual(g("ATK"), "kero_jet")
        self.assertEqual(g("حلالها"), "other")

    def test_the_parser_keeps_every_product_when_asked(self):
        cols = pd.MultiIndex.from_tuples([
            ("شرح", "نام محصول"), ("شرح", "واحد"),
            ("از ابتدای سال مالی تا تاریخ ۱۴۰۵/۰۷/۳۰", "مبلغ فروش (میلیون ریال)")])
        rows = [["محصول %d" % i, "تن", str(100 - i)] for i in range(20)]
        frame = pd.DataFrame(rows + [["جمع", None, "1"]], columns=cols)
        sheets = {"گزارش فعالیت ماهانه": [frame]}
        title = "گزارش فعالیت ماهانه دوره ۱ ماهه منتهی به ۱۴۰۵/۰۷/۳۰"
        self.assertEqual(len(mr.parse(sheets, title)["products"]), 12)
        self.assertEqual(len(mr.parse(sheets, title, product_limit=None)["products"]), 20)

    def test_a_report_without_its_archived_copy_has_no_slate(self):
        self.assertIsNone(rf.product_slate({"tracing_no": "none", "period_end": "1405/07/30"},
                                           read_body=lambda _t: None))
        self.assertIsNone(rf.product_slate({"period_end": "1405/07/30"}))


class StoreTests(unittest.TestCase):

    def setUp(self):
        handle, self.store = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        os.unlink(self.store)
        self.previous = fundamental_db.set_path(self.store)
        codal_monthly._ensure_tables()

    def tearDown(self):
        fundamental_db.set_path(self.previous)
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(self.store + suffix):
                try:
                    os.unlink(self.store + suffix)
                except OSError:
                    pass

    def test_the_latest_correction_wins_and_carries_its_tracing_number(self):
        """شتران filed two corrections of Shahrivar 1405 the same evening."""

        for tracing, published, margin in (("a", "1405/07/07 15:00:00", 1.0),
                                           ("b", "1405/07/30 18:17:24", 2.0),
                                           ("c", "1405/07/30 20:41:02", 3.0)):
            codal_monthly.store("9", {"tracing_no": tracing, "published_at": published,
                                      "title": "t"},
                                {"period_end": "1405/06/31", "template": "m",
                                 "sales": {"month": margin}})
        got = codal_monthly.load("9")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["tracing_no"], "c")
        self.assertEqual(got[0]["sales"]["month"], 3.0)
        self.assertEqual(codal_monthly.load_many(["9"])["9"][0]["tracing_no"], "c")


class ForwardLogTests(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.log = os.path.join(self.dir, "log.jsonl")
        self.protocol = os.path.join(self.dir, "protocol.json")
        with open(self.protocol, "w", encoding="utf-8") as handle:
            json.dump({"protocol_id": "test"}, handle)
        months = [(1404, k) for k in range(1, 13)] + [(1405, k) for k in range(1, 10)]
        stmts = [statement("1405/06/31", 6, 2e14, 1.6e14),
                 statement("1405/03/31", 3, 10.0 * 100e3 * 93 * RATE, 0.7e14)]
        self.read = rf.analyse(REF, [report("1405/08/30")], stmts, rules(), series(months),
                               generic={"fy": "1405/12", "profit": 5e14, "eps": 50_000.0})
        self.now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def log_once(self, now=None, reads=None):
        return rfl.log_once(now=now or self.now, log_path=self.log,
                            protocol_path=self.protocol,
                            reads_fn=lambda: reads if reads is not None else [self.read])

    def test_one_entry_a_day_chained_with_both_numbers(self):
        self.assertIn(": logged ", self.log_once())
        self.assertIn("already logged", self.log_once())
        rows = rfl.ofl.read_log(self.log)
        self.assertEqual(len(rows), 1)
        name = rows[0]["names"][0]
        self.assertEqual(name["fy"], "1405/12")
        self.assertEqual(name["generic"]["eps"], 50_000.0)
        self.assertAlmostEqual(name["model"]["eps_fy"], round(self.read["eps"]["fiscal_year"], 2))
        self.assertTrue(rfl.ofl.verify_chain(rows, genesis=rfl.GENESIS)["intact"])
        self.assertIn(": logged ", self.log_once(now=datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)))
        self.assertTrue(rfl.ofl.verify_chain(rfl.ofl.read_log(self.log), genesis=rfl.GENESIS)["intact"])

    def test_a_changed_protocol_or_a_broken_chain_is_refused(self):
        self.log_once()
        with open(self.protocol, "w", encoding="utf-8") as handle:
            json.dump({"protocol_id": "edited"}, handle)
        self.assertIn("REFUSING", self.log_once(now=datetime(2026, 12, 6, tzinfo=timezone.utc)))
        with open(self.log, encoding="utf-8") as handle:
            text = handle.read()
        with open(self.log, "w", encoding="utf-8") as handle:
            handle.write(text.replace("1405/12", "1406/12"))
        self.assertIn("broken", self.log_once(now=datetime(2026, 12, 7, tzinfo=timezone.utc)))

    def test_nothing_read_nothing_logged(self):
        self.assertIn("nothing logged", self.log_once(reads=[{"available": False}]))
        self.assertFalse(os.path.exists(self.log))

    def test_the_suite_never_writes_the_live_log(self):
        out = rfl.log_once(reads_fn=lambda: [self.read])
        self.assertIn("never writes the live log", out)


class PanelTests(unittest.TestCase):

    def test_the_card_sits_in_the_market_tab_and_loads_with_it(self):
        with open(os.path.join(ROOT, "templates", "dashboard.html"), encoding="utf-8") as fh:
            page = fh.read()
        start = page.index('<section class="tab-panel" role="tabpanel" data-tab="market">')
        market = page[start:page.index("</section>", start)]
        self.assertIn('id="refineryCard"', market)
        with open(os.path.join(ROOT, "static", "js", "panel.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("() => loadRefineries()", js[js.index("const TAB_LOADERS"):])
        self.assertIn("refineryDetailHtml(r.refinery)", js)

    def test_the_route_serves_the_summary(self):
        import app
        app.invalidate()
        try:
            with mock.patch.object(rf, "summary", return_value={"refineries": [], "regimes": []}):
                body = app.app.test_client().get("/api/refineries").get_json()
        finally:
            app.invalidate()
        self.assertEqual(body, {"refineries": [], "regimes": []})


if __name__ == "__main__":
    unittest.main()
