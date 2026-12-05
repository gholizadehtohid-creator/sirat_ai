"""fund_analysis: a fund's forward NAV from what it holds, and its log.

forward NAV = NAV x (1 + exposure x g), g the change of the fund's shares if
each reached the bot's fundamental value. Exposure is the stock share for an
ordinary fund, and the measured slope of the unit on its own portfolio for a
leveraged one. Upside against the board price is withheld when price and
NAV disagree by BUBBLE_SUSPECT_PCT or more (پالایش, 2026-12-05).
"""

import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import codal_backfill as cb  # noqa: E402
import fund_analysis as fa  # noqa: E402
import fundamental_outlook as fo  # noqa: E402


def _days(n, start=date(2026, 1, 3)):
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def _paths(beta, n=200, seed=7):
    """A share's closes and a unit that moves `beta` times as far each day."""

    rnd = random.Random(seed)
    days = _days(n)
    stock, unit = [1000.0], [5000.0]
    for _ in range(n - 1):
        r = rnd.gauss(0.0, 0.012)
        stock.append(stock[-1] * (1 + r))
        unit.append(unit[-1] * (1 + beta * r))
    return days, stock, unit


class SlopeTests(unittest.TestCase):

    def test_a_leveraged_unit_shows_its_multiple(self):
        days, stock, unit = _paths(2.0)
        got = fa.slope(list(zip(days, unit)), {"S": 1.0}, {"S": (days, stock)})
        self.assertAlmostEqual(got["beta"], 2.0, delta=0.15)
        self.assertGreater(got["r2"], 0.95)

    def test_too_short_a_history_measures_nothing(self):
        days, stock, unit = _paths(2.0, n=30)
        self.assertIsNone(fa.slope(list(zip(days, unit)), {"S": 1.0},
                                   {"S": (days, stock)}))

    def test_an_unpriced_portfolio_measures_nothing(self):
        days, stock, unit = _paths(2.0)
        self.assertIsNone(fa.slope(list(zip(days, unit)), {"S": 1.0}, {}))


class ExposureTests(unittest.TestCase):

    def data(self, beta):
        days, stock, unit = _paths(beta)
        return {"nav_series": {}, "bars": {"F": list(zip(days, unit))},
                "closes": {"S": (days, stock)}}

    def test_a_leveraged_fund_uses_its_measured_slope(self):
        fund = {"ins_code": "F", "category": "leveraged"}
        got = fa.exposure(fund, 0.9, {"S": 1.0}, self.data(1.9))
        self.assertEqual(got["method"], "measured")
        self.assertAlmostEqual(got["value"], 1.9, delta=0.15)
        self.assertEqual(got["source"], "price")

    def test_an_implausible_multiple_is_not_used(self):
        fund = {"ins_code": "F", "category": "leveraged"}
        got = fa.exposure(fund, 0.9, {"S": 1.0}, self.data(6.0))
        self.assertEqual(got["method"], "unmeasured")
        self.assertIsNone(got["value"])

    def test_an_ordinary_fund_moves_with_its_stock_share(self):
        fund = {"ins_code": "F", "category": "equity"}
        got = fa.exposure(fund, 0.8, {"S": 1.0}, self.data(0.8))
        self.assertEqual((got["method"], got["value"]), ("stock_share", 0.8))
        self.assertTrue(got["agrees"])


def _fund_data(price, nav=10000.0):
    today = {"listed_today": 800.0, "nav": 1000.0, "listed_period": 760.0,
             "priced_pct": 100.0, "unpriced": 0}
    valued = [{"ins_code": "S", "priced": True, "value_today": 800.0, "shares": 8.0,
               "factor": 1.0, "price": 100.0, "period_value": 760.0,
               "fair_per_share": 110.0, "name": "سهم", "symbol": "سهم"}]
    return {
        "funds": [], "nav": {"F": ("2026-12-05", nav, price)}, "nav_series": {},
        "bars": {}, "portfolios": {"F": {"period_end": "1405/08/30", "rows": [{}] * 3,
                                         "mix": {"deposits": 0.2}}},
        "valued": {"F": (today, valued)},
        "fair": {"S": {"central": 110.0, "central_multiple": 5.5}},
        "closes": {}, "refiners": {}, "expected_period": "1405/08/30"}


FUND = {"ins_code": "F", "symbol": "صندوق", "name": "صندوق آزمایشی", "category": "equity"}
# Every share valued 10% up: assets 1000 -> 1080, g = 80 / 800 = 0.10.
FORWARD = {"nav": 1080.0, "low": 1040.0, "high": 1120.0, "covered_pct": 100.0}


class AnalyseFundTests(unittest.TestCase):

    def read(self, price):
        with mock.patch("portfolio_value.fundamental", return_value=dict(FORWARD)):
            return fa.analyse_fund(FUND, _fund_data(price))

    def test_forward_nav_is_nav_times_exposure_times_the_change(self):
        r = self.read(10500.0)
        self.assertTrue(r["available"])
        self.assertEqual(r["stock_weight_pct"], 80.0)
        self.assertEqual(r["stock_change_pct"], {"central": 10.0, "low": 5.0, "high": 15.0})
        self.assertEqual(r["forward_nav"]["central"], 10800)     # 10000 x (1 + 0.8 x 0.1)
        self.assertEqual(r["nav_change_pct"], 8.0)
        self.assertEqual(r["bubble_pct"], 5.0)
        self.assertEqual(r["upside_pct"], 2.9)                  # 10800 / 10500 - 1
        self.assertEqual(r["since_report_pct"], 5.3)
        self.assertEqual(r["pe_trailing"], 5.0)                 # 800 / (8 x 20)
        self.assertFalse(r["price_suspect"])

    def test_a_price_far_from_nav_withholds_the_upside(self):
        r = self.read(7700.0)
        self.assertTrue(r["price_suspect"])
        self.assertIsNone(r["upside_pct"])
        self.assertIsNone(r["price_to_forward"])
        self.assertEqual(r["forward_nav"]["central"], 10800)    # still read from NAV
        self.assertTrue(any("NAV" in n for n in r["notes"]))

    def test_the_years_estimate_is_read_beside_it(self):
        data = _fund_data(10500.0)
        # 8 shares at 120 on the year's estimate: 960 against 800 today.
        data["forward"] = {"S": {"central": 120.0}}
        with mock.patch("portfolio_value.fundamental", return_value=dict(FORWARD)):
            r = fa.analyse_fund(FUND, data)
        fy = r["forward_fy"]
        self.assertEqual(fy["stock_change_pct"], 20.0)
        self.assertEqual(fy["forward_nav"], 11600)              # 10000 x (1 + 0.8 x 0.2)
        self.assertEqual(fy["nav_change_pct"], 16.0)
        self.assertEqual(fy["covered_pct"], 100.0)
        self.assertEqual(r["top"][0]["fy_upside_pct"], 20.0)
        self.assertEqual(r["forward_nav"]["central"], 10800)    # the first reading unchanged

    def test_without_estimates_there_is_no_second_reading(self):
        r = self.read(10500.0)
        self.assertIsNone(r["forward_fy"]["forward_nav"])

    def test_a_fund_without_a_portfolio_says_why(self):
        data = _fund_data(10500.0)
        data["portfolios"] = {}
        r = fa.analyse_fund(FUND, data)
        self.assertFalse(r["available"])
        self.assertIn("کدال", r["why"])


def _report(day="2026-12-05", symbol="صندوق"):
    return {"date": day, "date_jalali": "1405/09/14", "built_at": day + "T10:00:00+00:00",
            "bill": {"rate_pct": 38.0}, "expected_period": "1405/08/30",
            "funds": [{"ins_code": "F", "symbol": symbol, "category": "equity",
                       "category_fa": "سهامی", "price": 10500.0, "nav": 10000.0,
                       "nav_date": day, "period_end": "1405/08/30",
                       "forward_nav": {"central": 10800}, "exposure": {"value": 0.8},
                       "stock_change_pct": {"central": 10.0}, "covered_pct": 100.0,
                       "upside_pct": 2.9, "notes": []}],
            "waiting": [], "counts": {"targets": 1, "read": 1, "with_forward": 1},
            "holdings": []}


class LogTests(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.log = os.path.join(self.dir, "log.jsonl")
        self.protocol = os.path.join(self.dir, "protocol.json")
        with open(self.protocol, "w", encoding="utf-8") as handle:
            json.dump({"protocol_id": "FUND-FORWARD-v1"}, handle)

    def tearDown(self):
        shutil.rmtree(self.dir, True)

    def test_once_a_date_and_a_chain(self):
        first = fa.log_once(_report(), self.log, self.protocol)
        self.assertIn("logged 2026-12-05", first)
        self.assertIn("already logged", fa.log_once(_report(), self.log, self.protocol))
        self.assertIn("logged 2026-12-06",
                      fa.log_once(_report("2026-12-06"), self.log, self.protocol))
        with open(self.log, encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["funds"][0]["forward_nav"], {"central": 10800})

    def test_a_tampered_log_is_refused(self):
        fa.log_once(_report(), self.log, self.protocol)
        with open(self.log, encoding="utf-8") as handle:
            text = handle.read()
        with open(self.log, "w", encoding="utf-8") as handle:
            handle.write(text.replace("10800", "12000"))
        self.assertIn("REFUSING", fa.log_once(_report("2026-12-06"), self.log, self.protocol))

    def test_a_changed_protocol_is_refused(self):
        fa.log_once(_report(), self.log, self.protocol)
        with open(self.protocol, "w", encoding="utf-8") as handle:
            json.dump({"protocol_id": "changed"}, handle)
        self.assertIn("protocol changed",
                      fa.log_once(_report("2026-12-06"), self.log, self.protocol))

    def test_the_suite_never_writes_the_live_log(self):
        self.assertIn("test suite", fa.log_once(_report()))

    def test_the_daily_build_refuses_under_the_suite(self):
        self.assertIn("test suite", fa.daily())

    def test_only_the_daily_runs_stamp_counts_as_built(self):
        from datetime import datetime, timezone
        now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)      # 15:30 Tehran
        stamp = os.path.join(self.dir, "stamp")
        with mock.patch("outlook_forward_log._suite_running", return_value=False), \
                mock.patch.object(fa, "stamp_path", return_value=stamp), \
                mock.patch.object(fa, "load", return_value=_report()), \
                mock.patch.object(fa, "build", side_effect=RuntimeError("built")), \
                mock.patch("codal_monthly._single_instance", return_value=mock.Mock()):
            # A report the panel built today is not the day's run.
            self.assertIn("RuntimeError: built", fa.daily(now=now, fetch=False, pdf=False))
            fa._stamp("2026-12-05")
            self.assertIn("already built", fa.daily(now=now, fetch=False, pdf=False))


class HtmlTests(unittest.TestCase):

    def test_the_page_escapes_and_takes_the_panel_font(self):
        page = fa.render_html(_report(symbol="<b>x"), font_url="/static/fonts/f.woff")
        self.assertIn('url("/static/fonts/f.woff")', page)
        self.assertNotIn("<b>x", page)
        self.assertIn("&lt;b&gt;x", page)
        self.assertIn("file:///", fa.render_html(_report()))


class HoldingFairValueTests(unittest.TestCase):

    def result(self, covered=80.0, listed=600.0):
        return {"kind": fo.OPERATING,
                "fair_value": {"basis": "pe", "central": 50.0, "central_multiple": 6.0,
                               "central_basis": "ttm", "upside_pct": -50.0},
                "valuation": {"price": 100.0, "shares": 10.0, "market_cap": 1000.0,
                              "nav_today": {"listed_today": listed, "per_share": 120.0,
                                            "unlisted_cost": True},
                              "nav_forward": {"per_share": 130.0, "low": 1100.0,
                                              "high": 1500.0, "covered_pct": covered}}}

    def test_a_holding_is_valued_on_its_portfolio(self):
        r = self.result()
        self.assertTrue(fo.holding_by_value(r))
        fv = fo.holding_fair_value(r)
        self.assertEqual((fv["basis"], fv["central"], fv["low"], fv["high"]),
                         ("holding", 130.0, 110.0, 150.0))
        self.assertEqual(fv["upside_pct"], 30.0)
        self.assertEqual(fv["listed_share_pct"], 60.0)
        self.assertTrue(fv["floor"])
        self.assertEqual(fv["pe_reference"]["central"], 50.0)

    def test_a_small_portfolio_is_not_a_holding(self):
        self.assertFalse(fo.holding_by_value(self.result(listed=400.0)))

    def test_too_little_covered_values_nothing(self):
        self.assertIsNone(fo.holding_fair_value(self.result(covered=30.0)))


class CampaignFundRoundTests(unittest.TestCase):

    def setUp(self):
        self.saved = list(cb._last_funds)
        cb._last_funds[:] = [None, cb.FUND_SECONDS]

    def tearDown(self):
        cb._last_funds[:] = self.saved

    def test_the_suite_never_asks_codal(self):
        with mock.patch("fund_portfolio.update") as update:
            self.assertIsNone(cb._funds_due())
        update.assert_not_called()

    def test_hourly_and_a_refusal_doubles_the_wait(self):
        clock = [1000.0]
        answers = [{"asked": 3, "stored": 1, "refused": True},
                   {"asked": 1, "stored": 1, "refused": False}]
        with mock.patch("outlook_forward_log._suite_running", return_value=False), \
                mock.patch.object(cb, "_evening", return_value=False), \
                mock.patch.object(cb.time, "monotonic", side_effect=lambda: clock[0]), \
                mock.patch("fund_portfolio.update", side_effect=answers) as update:
            cb._funds_due()
            self.assertEqual(cb._last_funds[1], 2 * cb.FUND_SECONDS)
            clock[0] += cb.FUND_SECONDS + 1                     # not yet: 2 h now
            self.assertIsNone(cb._funds_due())
            clock[0] += cb.FUND_SECONDS
            cb._funds_due()
            self.assertEqual(cb._last_funds[1], cb.FUND_SECONDS)
        self.assertEqual(update.call_count, 2)

    def test_the_evening_tasks_hours_are_left_alone(self):
        with mock.patch("outlook_forward_log._suite_running", return_value=False), \
                mock.patch.object(cb, "_evening", return_value=True), \
                mock.patch("fund_portfolio.update") as update:
            self.assertIsNone(cb._funds_due())
        update.assert_not_called()
        self.assertIsNone(cb._last_funds[0])        # the next hour may still ask


if __name__ == "__main__":
    unittest.main()
