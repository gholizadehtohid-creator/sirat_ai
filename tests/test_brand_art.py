"""The name فرابین (the owner, 2026-12-06, in place of SIRAT): the wordmark
is drawn by tools/brand_art.py into templates/_wordmark.html, and the pages
call it. A hand edit to the drawing, a page that still says the old name, or
two copies of the drawing on one page with the same ids (the second would
paint with the first one's gradients) would each show on the owner's
screen."""

import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

PAGES = ("dashboard.html", "welcome.html", "bot_admin.html", "report.html",
         "chart.html")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def shown(html):
    """The page's text as served, without its comments."""
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    return re.sub(r"\{#.*?#\}", "", html, flags=re.S)


class WordmarkTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        try:
            import brand_art
        except ImportError as err:  # fontTools comes with matplotlib
            raise unittest.SkipTest(f"fontTools missing: {err}")
        cls.art = brand_art

    def test_the_template_is_what_the_drawing_makes(self):
        self.assertEqual(read("templates", "_wordmark.html"), self.art.macro(),
                         "run: python tools/brand_art.py")

    def test_the_word_has_its_five_suns(self):
        # ف one, ب one, ی two, ن one: a dot taken for a letter, or a piece of
        # a letter taken for a dot, changes the count.
        (w, h), path, suns = self.art.drawing()
        self.assertEqual(len(suns), 5)
        self.assertTrue(path.startswith("M"))
        for x, y, r in suns:
            self.assertTrue(0 < x - r and x + r < w and 0 < y - r and y + r < h)
        # the two under ی stand apart
        low = sorted(suns, key=lambda s: -s[1])[:3]
        for a in low:
            for b in low:
                if a is not b:
                    self.assertGreater(abs(a[0] - b[0]), a[2] + b[2])

    def test_the_drawing_is_well_formed_svg(self):
        import jinja2
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(os.path.join(ROOT, "templates")))
        svg = str(env.get_template("_wordmark.html").module.wordmark("t"))
        root = ET.fromstring(svg)  # inline in HTML: no xmlns needed
        self.assertEqual(root.tag, "svg")
        self.assertEqual(root.get("aria-label"), "فرابین")


class PagesTests(unittest.TestCase):

    def test_each_page_calls_the_wordmark_with_its_own_ids(self):
        for page in PAGES:
            with self.subTest(page=page):
                html = read("templates", page)
                self.assertIn('{% from "_wordmark.html" import wordmark', html)
                uids = re.findall(r'wordmark\("(\w+)"', html)
                self.assertTrue(uids)
                self.assertEqual(len(uids), len(set(uids)), uids)

    def test_no_page_still_says_the_old_name(self):
        for page in PAGES:
            with self.subTest(page=page):
                text = shown(read("templates", page))
                self.assertNotRegex(text, r"\bSIRAT\b")
                self.assertNotIn("صراط", text)
                self.assertIn("فرابین", text)

    def test_the_bot_says_the_new_name(self):
        import bot_content
        self.assertIn("ربات فرابین", bot_content.welcome_pending())
        self.assertIn("ربات فرابین", bot_content.help_text())
        self.assertNotIn("صراط", read("bot_content.py"))

    def test_the_report_carries_the_logo_inside_it(self):
        # The PDF page may load images only as data: (its own CSP).
        import stock_report
        self.assertTrue(stock_report.logo_uri().startswith("data:image/svg+xml;base64,"))
        self.assertIn('src="{{ logo_uri }}"', read("templates", "report.html"))

    def test_the_pages_render(self):
        import app
        client = app.app.test_client()
        for path in ("/", "/panel", "/chart"):
            with self.subTest(path=path):
                body = client.get(path).get_data(as_text=True)
                self.assertIn('aria-label="فرابین"', body)
                self.assertNotRegex(shown(body), r"\bSIRAT\b")


if __name__ == "__main__":
    unittest.main()
