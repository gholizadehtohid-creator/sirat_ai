"""codal_monthly's deep history for the refineries (2026-12-06): their ن-۳۰
letters paged back to 1400 once, and their missing months ahead of the
fifteen-month history of every other company."""

import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import codal  # noqa: E402
import codal_monthly  # noqa: E402
import database  # noqa: E402
import fundamental_db  # noqa: E402

TITLE = "گزارش فعالیت ماهانه دوره 1 ماهه منتهی به %s"


def letter(tracing, period, published=None):
    return {"tracing_no": tracing, "symbol": "s", "letter_code": "ن-30",
            "title": TITLE % period, "published_at": published or period,
            "url": "u", "excel_url": "x/" + tracing, "has_excel": True}


def pages_of(*pages):
    """A search() whose page N answers pages[N-1], then empty pages."""

    asked = []

    def search(_client, symbol, page=1):
        asked.append((symbol, page))
        if page <= len(pages):
            answer = pages[page - 1]
            if answer is None:
                return None, codal.KIND_TRANSIENT, "429"
            return answer, None, None
        return [], None, None

    return search, asked


class Pace:
    """A pacer that never waits: stop after `stop_after` refusals in a row."""

    def __init__(self, stop_after=3):
        self.stop_after, self.refused, self.stop = stop_after, 0, False

    def __call__(self, transient):
        self.refused = self.refused + 1 if transient else 0
        if self.refused >= self.stop_after:
            self.stop = True


class DeepTests(unittest.TestCase):

    def setUp(self):
        handle, self.store = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        os.unlink(self.store)
        handle, self.market = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.previous = fundamental_db.set_path(self.store)
        conn = sqlite3.connect(self.market)
        conn.execute("""CREATE TABLE codal_letters (tracing_no TEXT PRIMARY KEY,
            ins_code TEXT, symbol TEXT, letter_code TEXT, title TEXT,
            published_at TEXT, url TEXT, excel_url TEXT, has_excel INTEGER,
            parsed INTEGER, seen_at TEXT)""")
        rows = [
            # the refinery: one recent month known, two older ones known
            ("r1", "7", TITLE % "1405/07/30", "1405/08/05"),
            ("r2", "7", TITLE % "1402/03/31", "1402/04/05"),
            ("r3", "7", TITLE % "1399/12/30", "1400/01/20"),   # before 1400
            # an ordinary company: a month inside the window, one outside
            ("o1", "1", TITLE % "1405/06/31", "1405/07/05"),
            ("o2", "1", TITLE % "1402/03/31", "1402/04/05"),
        ]
        conn.executemany(
            "INSERT INTO codal_letters VALUES (?,?,?,?,?,?,?,?,1,0,'')",
            [(t, c, "s" + c, "ن-30", title, pub, "u", "x/" + t)
             for t, c, title, pub in rows])
        conn.commit()
        conn.close()
        self.saved = []
        self.patches = [
            mock.patch.object(database, "DATABASE_NAME", self.market),
            mock.patch.object(database, "load_instruments",
                              return_value=[{"ins_code": "1"}, {"ins_code": "7"}]),
            mock.patch.object(database, "save_codal_letters",
                              side_effect=lambda code, ls: self.saved.extend(
                                  (code, l["tracing_no"]) for l in ls)),
            mock.patch.object(codal_monthly, "last_closed_month",
                              return_value=(1405, 8)),
            mock.patch("codal_sync.codal_symbol",
                       side_effect=lambda inst: "s" + str(inst["ins_code"])),
        ]
        for p in self.patches:
            p.start()
        codal_monthly._ensure_tables()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        fundamental_db.set_path(self.previous)
        for path in (self.store, self.market):
            for suffix in ("", "-wal", "-shm"):
                if os.path.exists(path + suffix):
                    try:
                        os.unlink(path + suffix)
                    except OSError:
                        pass

    def state(self):
        conn = sqlite3.connect(self.store)
        try:
            return conn.execute(
                "SELECT ins_code, pages, oldest, complete FROM monthly_deep"
            ).fetchall()
        finally:
            conn.close()

    # ---- the window -------------------------------------------------------

    def test_a_deep_company_reaches_back_to_1400_and_comes_first(self):
        due = codal_monthly.history_due(15, deep={"7"})
        self.assertEqual([c for c, _l in due], ["7", "1"])
        self.assertEqual([l["tracing_no"] for l in due[0][1]], ["r1", "r2"])
        # the ordinary company keeps its fifteen months
        self.assertEqual([l["tracing_no"] for l in due[1][1]], ["o1"])

    def test_without_deep_nothing_changes(self):
        due = dict(codal_monthly.history_due(15))
        self.assertEqual([l["tracing_no"] for l in due["7"]], ["r1"])
        self.assertEqual([l["tracing_no"] for l in due["1"]], ["o1"])

    # ---- the search -------------------------------------------------------

    def test_it_pages_until_the_letters_pass_1400_and_is_then_done(self):
        search, asked = pages_of(
            [letter("a", "1405/07/30"), letter("b", "1403/01/31")],
            [letter("c", "1401/02/31"), letter("d", "1399/11/30")],
            [letter("e", "1398/01/31")])
        with mock.patch.object(codal_monthly, "search", side_effect=search):
            out = codal_monthly.deep_search(None, {"7": {"ins_code": "7"}},
                                            Pace(), verbose=False)
            self.assertEqual(asked, [("s7", 1), ("s7", 2)])
            self.assertEqual([t for _c, t in self.saved], ["a", "b", "c", "d"])
            self.assertEqual(self.state(), [("7", 2, "1399/11", 1)])
            self.assertEqual(out["complete"], 1)
            # complete: never asked again
            codal_monthly.deep_search(None, {"7": {"ins_code": "7"}},
                                      Pace(), verbose=False)
        self.assertEqual(len(asked), 2)

    def test_the_end_of_the_list_completes_it(self):
        search, asked = pages_of([letter("a", "1403/07/30")])
        with mock.patch.object(codal_monthly, "search", side_effect=search):
            codal_monthly.deep_search(None, {"7": {"ins_code": "7"}},
                                      Pace(), verbose=False)
        self.assertEqual(asked, [("s7", 1), ("s7", 2)])
        self.assertEqual(self.state(), [("7", 2, "1403/07", 1)])

    def test_a_refused_page_is_asked_again_next_run_not_page_one(self):
        first, asked = pages_of([letter("a", "1404/07/30")], None)
        with mock.patch.object(codal_monthly, "search", side_effect=first):
            codal_monthly.deep_search(None, {"7": {"ins_code": "7"}},
                                      Pace(stop_after=3), verbose=False)
        # a refusal ends the company's turn at once: no retry inside a throttle
        self.assertEqual(asked, [("s7", 1), ("s7", 2)])
        self.assertEqual(self.state(), [("7", 1, "1404/07", 0)])

        second, asked = pages_of([letter("a", "1404/07/30")],
                                 [letter("b", "1399/12/30")])
        with mock.patch.object(codal_monthly, "search", side_effect=second):
            codal_monthly.deep_search(None, {"7": {"ins_code": "7"}},
                                      Pace(), verbose=False)
        self.assertEqual(asked, [("s7", 2)])
        self.assertEqual(self.state()[0][1:], (2, "1399/12", 1))

    def test_a_list_that_never_reaches_1400_stops_at_the_page_cap(self):
        full = [[letter("p%d" % n, "1405/01/31")] for n in range(20)]
        search, asked = pages_of(*full)
        with mock.patch.object(codal_monthly, "search", side_effect=search):
            codal_monthly.deep_search(None, {"7": {"ins_code": "7"}},
                                      Pace(), verbose=False)
        self.assertEqual(len(asked), codal_monthly.DEEP_MAX_PAGES)
        self.assertEqual(self.state()[0][3], 1)

    # ---- which companies, and the run ------------------------------------

    def test_the_targets_are_the_rules_refineries_that_are_listed(self):
        import refinery
        rules = {"refineries": [{"ins_code": "7"}, {"ins_code": "99"}]}
        with mock.patch.object(refinery, "load_rules", return_value=rules):
            self.assertEqual(list(codal_monthly.deep_targets()), ["7"])
        with mock.patch.object(refinery, "load_rules", side_effect=OSError):
            self.assertEqual(codal_monthly.deep_targets(), {})

    def test_the_run_searches_deep_first_then_fills_the_refinery_first(self):
        search, asked = pages_of([letter("r2", "1402/03/31"),
                                  letter("r3", "1399/12/30")])
        client = mock.Mock()
        client.fetch_sheets.return_value = mock.Mock(
            ok=True, data={"s": []}, transient=False, error=None)
        fetched = []
        client.fetch_sheets.side_effect = lambda url, archive_key=None: (
            fetched.append(archive_key) or client.fetch_sheets.return_value)
        with mock.patch.object(codal_monthly, "due_companies", return_value=[]), \
                mock.patch.object(codal_monthly, "search", side_effect=search), \
                mock.patch.object(codal_monthly.monthly_reports, "parse",
                                  side_effect=lambda _d, title: {
                                      "period_end": title[-10:], "template": "m"}):
            totals = codal_monthly.run(verbose=False, client=client,
                                       deep={"7": {"ins_code": "7"}})
        self.assertEqual(asked, [("s7", 1)])
        self.assertEqual(totals["deep"]["complete"], 1)
        self.assertEqual(fetched, ["r1", "r2", "o1"])

    def test_the_report_says_how_far_each_deep_company_has_got(self):
        import contextlib
        import io
        codal_monthly.store("7", letter("r2", "1402/03/31"),
                            {"period_end": "1402/03/31", "template": "m"})
        codal_monthly._deep_save("7", 1, "1402/03", False)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            codal_monthly.report()
        self.assertIn("deep 7: 1 months since 1400/01 stored; letters known "
                      "back to 1402/03 (search unfinished)", printed.getvalue())

    def test_with_the_history_off_there_is_no_deep_search(self):
        with mock.patch.object(codal_monthly, "due_companies", return_value=[]), \
                mock.patch.object(codal_monthly, "search",
                                  side_effect=AssertionError("searched")), \
                mock.patch.object(codal_monthly, "deep_targets",
                                  side_effect=AssertionError("asked")):
            totals = codal_monthly.run(verbose=False, client=mock.Mock(),
                                       history_months=0)
        self.assertNotIn("deep", totals)


if __name__ == "__main__":
    unittest.main()
