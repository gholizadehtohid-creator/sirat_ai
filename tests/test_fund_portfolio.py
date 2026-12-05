"""fund_portfolio: a fund's monthly Codal portfolio read from its workbook.

The workbooks differ by fund (2026-12-05): the holdings sheet's name, merged
two-row headers, a start-of-month and an end-of-month share count, extra
columns. Columns are found by their header text at the cell's own reference,
never by order, and a sheet whose rows do not add up is refused.
"""

import os
import sys
import unittest
import zipfile
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from unittest import mock
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fund_portfolio as fp  # noqa: E402

_M = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _sheet_xml(rows):
    """rows: [{ref: value}] -> a worksheet with inline strings."""

    out = []
    for i, cells in enumerate(rows, 1):
        parts = []
        for ref, value in cells.items():
            if isinstance(value, str):
                parts.append('<c r="%s%d" t="inlineStr"><is><t>%s</t></is></c>'
                             % (ref, i, escape(value)))
            else:
                parts.append('<c r="%s%d"><v>%s</v></c>' % (ref, i, value))
        out.append('<row r="%d">%s</row>' % (i, "".join(parts)))
    return ('<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>'
            % (_M, "".join(out)))


def workbook(sheets):
    """{name: rows} -> the bytes of a minimal .xlsx."""

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        entries, rels = [], []
        for n, (name, rows) in enumerate(sheets.items(), 1):
            entries.append('<sheet name="%s" sheetId="%d" r:id="rId%d"/>'
                           % (escape(name, {'"': "&quot;"}), n, n))
            rels.append('<Relationship Id="rId%d" Target="worksheets/sheet%d.xml" '
                        'Type="%s/worksheet"/>' % (n, n, _R))
            book.writestr("xl/worksheets/sheet%d.xml" % n, _sheet_xml(rows))
        book.writestr("xl/workbook.xml",
                      '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>'
                      % (_M, _R, "".join(entries)))
        book.writestr("xl/_rels/workbook.xml.rels",
                      '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
                      '2006/relationships">%s</Relationships>' % "".join(rels))
    return buffer.getvalue()


# A two-row header: the month's start and end share counts both say «تعداد»;
# the count read is the last one before the market price.
STOCKS = [
    {"A": "صورت وضعیت پورتفوی"},
    {"B": "ابتدای دوره", "D": "انتهای دوره"},
    {"A": "شرکت", "B": "تعداد", "C": "بهای تمام شده", "D": "تعداد",
     "E": "قیمت بازار هر سهم", "F": "بهای تمام شده", "G": "خالص ارزش فروش",
     "H": "درصد به کل دارایی‌ها"},
    {"A": "فولاد مبارکه", "B": 900000, "C": 1, "D": 1000000, "E": 50,
     "F": 1, "G": 50000000, "H": 25},
    {"A": "ملی صنایع مس", "D": 2000000, "E": 25, "G": 50000000, "H": 25},
    {"A": "سهم فروخته‌شده", "B": 5000, "D": 0, "E": 10, "G": 0, "H": 0},
    {"A": "جمع", "G": 100000000, "H": 50},
]
DEPOSITS = [
    {"A": "شرح", "B": "مبلغ", "C": "درصد از کل دارایی‌ها"},
    {"A": "بانک ملت", "B": 60000000, "C": 30},
    {"A": "جمع", "B": 60000000, "C": 30},
]


class WorkbookTests(unittest.TestCase):

    def test_cells_are_placed_by_their_reference(self):
        sheets = fp.read_xlsx(workbook({"x": [{"A": "a", "D": 4}]}))
        self.assertEqual(sheets["x"][0], ["a", None, None, "4"])

    def test_header_takes_the_last_count_before_the_price(self):
        rows = fp.read_xlsx(workbook({" سهام": STOCKS}))[" سهام"]
        start, cols = fp._header(rows)
        self.assertEqual(start, 2)
        self.assertEqual((cols["name"], cols["count"], cols["price"],
                          cols["value"], cols["weight"]), (0, 3, 4, 6, 7))

    def test_parse_reads_holdings_weights_and_the_mix(self):
        parsed = fp.parse_portfolio(fp.read_xlsx(workbook(
            {" سهام": STOCKS, "سپرده بانکی": DEPOSITS})))
        self.assertEqual([r["name"] for r in parsed["rows"]],
                         ["فولاد مبارکه", "ملی صنایع مس"])     # sold-out row dropped
        self.assertEqual(parsed["rows"][0]["shares"], 1000000)
        self.assertAlmostEqual(parsed["rows"][0]["weight"], 0.25)
        self.assertEqual(parsed["stock_value"], 100000000)
        self.assertAlmostEqual(parsed["total_assets"], 200000000)
        self.assertAlmostEqual(parsed["stock_weight"], 0.5)
        self.assertEqual(parsed["agreement"], 1.0)
        self.assertAlmostEqual(parsed["mix"]["deposits"], 0.30)

    def test_a_sheet_whose_rows_do_not_add_up_is_refused(self):
        bad = [dict(r) for r in STOCKS]
        bad[3]["G"] = 90000000          # 1,000,000 x 50 is not 90,000,000
        bad[4]["G"] = 10000000
        self.assertIsNone(fp.parse_portfolio(fp.read_xlsx(workbook({" سهام": bad}))))

    def test_a_commodity_deposit_is_not_a_bank_deposit(self):
        parsed = fp.parse_portfolio(fp.read_xlsx(workbook(
            {" سهام": STOCKS, "سپرده کالا": DEPOSITS})))
        self.assertNotIn("deposits", parsed["mix"])
        self.assertAlmostEqual(parsed["mix"]["commodity"], 0.30)

    def test_no_price_column_reads_nothing(self):
        self.assertIsNone(fp.parse_portfolio({"x": [["شرکت", "تعداد"], ["الف", "1"]]}))


class PeriodTests(unittest.TestCase):

    def test_period_of_a_title(self):
        title = ("صورت وضعیت پورتفوی صندوق سرمایه گذاری دوره 1 ماهه منتهی به "
                 "1405/08/30 (حسابرسی نشده)")
        self.assertEqual(fp.period_of(title), "1405/08/30")
        self.assertIsNone(fp.period_of("اطلاعیه"))

    def test_month_ends(self):
        self.assertEqual(fp.month_end(1405, 6), "1405/06/31")
        self.assertEqual(fp.month_end(1405, 7), "1405/07/30")

    def test_the_expected_period_is_the_last_finished_month(self):
        # 2026-12-05 is 1405/09/14: Aban's portfolio is the newest a fund has.
        self.assertEqual(fp.expected_period(date(2026, 12, 5)), "1405/08/30")


class DueTests(unittest.TestCase):

    def test_due_skips_the_current_and_the_recently_asked(self):
        now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
        funds = [{"ins_code": c, "symbol": c} for c in ("held", "asked", "old", "new")]
        latest = {"held": {"period_end": "1405/08/30"}, "old": {"period_end": "1405/07/30"}}
        state = {"asked": {"searched_at": (now - timedelta(hours=2)).isoformat()},
                 "old": {"searched_at": (now - timedelta(hours=30)).isoformat()}}
        with mock.patch.object(fp, "load_latest", return_value=latest), \
                mock.patch.object(fp, "_state", return_value=state):
            due = fp.due(now, funds)
        self.assertEqual([f["ins_code"] for f in due], ["old", "new"])


if __name__ == "__main__":
    unittest.main()
