"""panel_freshness: whether each part of the fundamental section is current,
for the buttons that now open it (the owner, 2026-12-06)."""

import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import panel_freshness as pf  # noqa: E402

NOW = datetime(2026, 12, 5, 20, 0, tzinfo=timezone.utc)


def ago(hours):
    return (NOW - timedelta(hours=hours)).isoformat(timespec="seconds")


def watch(polled_hours=0.5, failed=0, through="1405/09/14 22:19:30"):
    rows = {"through": (through, ago(polled_hours))}
    if failed:
        rows["stall"] = (json.dumps({"polls": failed, "reason": "429"}), ago(polled_hours))
    return rows


class StatementsTests(unittest.TestCase):

    def test_a_watch_that_polled_lately_is_fresh(self):
        part = pf.statements(NOW, rows=watch(), stored="2026-12-05T19:00:00")
        self.assertEqual(part["state"], pf.FRESH)
        self.assertEqual(part["through"], "1405/09/14 22:19:30")

    def test_one_or_two_failed_polls_are_not_yet_behind(self):
        self.assertEqual(pf.statements(NOW, rows=watch(failed=2), stored=None)["state"],
                         pf.FRESH)

    def test_a_stall_is_behind(self):
        part = pf.statements(NOW, rows=watch(failed=3), stored=None)
        self.assertEqual((part["state"], part["why"]), (pf.BEHIND, "stalled"))

    def test_a_watch_that_has_not_run_for_hours_is_behind(self):
        part = pf.statements(NOW, rows=watch(polled_hours=pf.WATCH_HOURS + 1), stored=None)
        self.assertEqual((part["state"], part["why"]), (pf.BEHIND, "not-polled"))

    def test_no_watch_yet_is_unknown(self):
        self.assertEqual(pf.statements(NOW, rows={}, stored=None)["state"], pf.UNKNOWN)

    def test_the_version_moves_with_the_mark_and_with_a_stored_statement(self):
        a = pf.statements(NOW, rows=watch(), stored="2026-12-05T19:00:00")["version"]
        b = pf.statements(NOW, rows=watch(through="1405/09/14 23:00:00"),
                          stored="2026-12-05T19:00:00")["version"]
        c = pf.statements(NOW, rows=watch(), stored="2026-12-05T19:30:00")["version"]
        self.assertEqual(len({a, b, c}), 3)
        # ...and not with the poll alone (a quiet night)
        d = pf.statements(NOW, rows=watch(polled_hours=0.1), stored="2026-12-05T19:00:00")
        self.assertEqual(d["version"], a)


class OutlookTests(unittest.TestCase):

    def status(self, snapshot_behind=False, history_behind=False):
        return {"snapshot": {"present": True, "behind": snapshot_behind,
                             "updated_at": "2026-12-05T16:43:40+00:00"},
                "history": {"present": True, "behind": history_behind,
                            "updated_at": "2026-12-05T00:00:00+00:00"}}

    def fresh_statements(self):
        return pf.statements(NOW, rows=watch(), stored="2026-12-05T19:00:00")

    def test_fresh_statements_and_prices_are_fresh(self):
        part = pf.outlook(NOW, self.fresh_statements(), status=self.status(),
                          monthly="2026-12-05T16:38:28+00:00")
        self.assertEqual(part["state"], pf.FRESH)
        self.assertEqual(part["snapshot_at"], "2026-12-05T16:43:40+00:00")

    def test_a_missing_session_is_behind_on_prices(self):
        part = pf.outlook(NOW, self.fresh_statements(),
                          status=self.status(history_behind=True), monthly=None)
        self.assertEqual((part["state"], part["why"]), (pf.BEHIND, "prices"))
        self.assertEqual(part["prices_behind"], ["history"])

    def test_statements_behind_make_it_behind(self):
        stalled = pf.statements(NOW, rows=watch(failed=3), stored=None)
        part = pf.outlook(NOW, stalled, status=self.status(), monthly=None)
        self.assertEqual((part["state"], part["why"]), (pf.BEHIND, "statements"))

    def test_new_prices_move_the_version(self):
        st = self.fresh_statements()
        a = pf.outlook(NOW, st, status=self.status(), monthly="m")["version"]
        later = self.status()
        later["snapshot"]["updated_at"] = "2026-12-05T17:00:00+00:00"
        b = pf.outlook(NOW, st, status=later, monthly="m")["version"]
        self.assertNotEqual(a, b)


class PricesTests(unittest.TestCase):
    """The home page's cards for today, the assets, the market and the basket."""

    def status(self, snapshot=None, history=None):
        base = {"present": True, "behind": False, "updated_at": "2026-12-05T16:43:40+00:00"}
        return {"snapshot": dict(base, **(snapshot or {})),
                "history": dict(base, **(history or {}))}

    def test_both_present_and_current_is_fresh(self):
        part = pf.prices(NOW, status=self.status())
        self.assertEqual((part["state"], part["why"]), (pf.FRESH, None))

    def test_a_missing_session_is_behind(self):
        part = pf.prices(NOW, status=self.status(snapshot={"behind": True}))
        self.assertEqual((part["state"], part["prices_behind"]), (pf.BEHIND, ["snapshot"]))

    def test_no_bars_at_all_is_unknown(self):
        part = pf.prices(NOW, status=self.status(history={"present": False}))
        self.assertEqual(part["state"], pf.UNKNOWN)

    def test_the_version_moves_with_either_stamp(self):
        a = pf.prices(NOW, status=self.status())["version"]
        b = pf.prices(NOW, status=self.status(snapshot={"updated_at": "x"}))["version"]
        c = pf.prices(NOW, status=self.status(history={"updated_at": "y"}))["version"]
        self.assertEqual(len({a, b, c}), 3)

    def test_the_market_status_is_read_once_for_both_its_readers(self):
        pf._CACHE.update(at=None, value=None)
        calls = []

        def status():
            calls.append(1)
            return self.status()

        import bootstrap
        with mock.patch.object(bootstrap, "status", side_effect=status), \
                mock.patch.object(pf, "statements",
                                  return_value={"state": pf.FRESH, "version": "s"}), \
                mock.patch.object(pf, "funds", return_value={"state": pf.FRESH, "version": "v"}):
            answer = pf.fundamental(now=NOW, fresh=True)
        pf._CACHE.update(at=None, value=None)
        self.assertEqual(len(calls), 1)
        self.assertEqual(answer["parts"]["prices"]["state"], pf.FRESH)


class FundsTests(unittest.TestCase):

    def test_todays_report_is_fresh_and_an_old_one_behind(self):
        today = {"built_at": ago(3), "date": "2026-12-05", "date_jalali": "1405/09/14"}
        self.assertEqual(pf.funds(NOW, report=today)["state"], pf.FRESH)
        old = dict(today, built_at=ago(pf.FUND_HOURS + 1))
        self.assertEqual(pf.funds(NOW, report=old)["state"], pf.BEHIND)
        self.assertEqual(pf.funds(NOW, report={})["state"], pf.UNKNOWN)


class AnswerTests(unittest.TestCase):

    def setUp(self):
        pf._CACHE.update(at=None, value=None)

    def tearDown(self):
        pf._CACHE.update(at=None, value=None)

    def test_one_part_that_fails_does_not_cost_the_others(self):
        with mock.patch.object(pf, "statements", side_effect=RuntimeError("boom")), \
                mock.patch.object(pf, "funds", return_value={"state": pf.FRESH, "version": "v"}), \
                mock.patch.object(pf, "outlook", return_value={"state": pf.BEHIND, "version": "o"}), \
                mock.patch.object(pf, "prices", return_value={"state": pf.FRESH, "version": "p"}):
            answer = pf.fundamental(now=NOW, fresh=True)
        self.assertEqual(answer["parts"]["statements"]["state"], pf.UNKNOWN)
        self.assertIn("boom", answer["parts"]["statements"]["error"])
        self.assertEqual(answer["parts"]["funds"]["state"], pf.FRESH)
        self.assertRegex(answer["today_jalali"], r"^\d{4}/\d{2}/\d{2}$")

    def test_the_answer_is_cached(self):
        calls = []

        def statements(now):
            calls.append(now)
            return {"state": pf.FRESH, "version": "s"}

        with mock.patch.object(pf, "statements", side_effect=statements), \
                mock.patch.object(pf, "funds", return_value={"state": pf.FRESH, "version": "v"}), \
                mock.patch.object(pf, "outlook", return_value={"state": pf.FRESH, "version": "o"}), \
                mock.patch.object(pf, "prices", return_value={"state": pf.FRESH, "version": "p"}):
            pf.fundamental(now=NOW)
            pf.fundamental(now=NOW)
        self.assertEqual(len(calls), 1)

    def test_the_route_answers_json(self):
        import app
        fixed = {"now": "x", "today_jalali": "1405/09/15", "parts": {}}
        with mock.patch.object(pf, "fundamental", return_value=fixed):
            response = app.app.test_client().get("/api/freshness")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), fixed)


if __name__ == "__main__":
    unittest.main()
