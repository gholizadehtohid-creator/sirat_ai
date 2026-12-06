"""The fundamental section's entry page (design «الف», 2026-12-06): its
pictures are drawn by tools/hub_art.py, and the panel names each one it
shows. A picture edited by hand, or one the code names but nobody drew,
would show as a broken image on the owner's screen."""

import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import hub_art  # noqa: E402


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class HubArtTests(unittest.TestCase):

    def test_each_picture_on_disk_is_what_the_drawing_makes(self):
        for name, draw in hub_art.PICTURES.items():
            with self.subTest(name=name):
                self.assertEqual(read("static", "img", "hub", name), draw(),
                                 "run: python tools/hub_art.py")

    def test_each_picture_is_well_formed_svg(self):
        for name, draw in hub_art.PICTURES.items():
            with self.subTest(name=name):
                root = ET.fromstring(draw())
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")

    def test_the_drawing_does_not_change_between_runs(self):
        self.assertEqual(hub_art.banner(True), hub_art.banner(True))
        self.assertEqual(hub_art.lookup(), hub_art.lookup())

    def test_the_banner_carries_labels_not_values(self):
        # Words of the trade, never a number that could pass for the market's.
        texts = re.findall(r"<text[^>]*>([^<]*)</text>", hub_art.banner(True))
        self.assertEqual(sorted(texts), ["EPS", "NAV", "P/E"])

    def test_every_picture_the_panel_names_exists(self):
        js = read("static", "js", "panel.js")
        names = set(re.findall(r'\bart: "(\w+)"', js))
        self.assertEqual(names, {"statements", "lookup", "ranking", "funds"})
        for name in names | {"banner", "band"}:
            with self.subTest(name=name):
                self.assertIn(f"{name}.svg", hub_art.PICTURES)
                self.assertTrue(os.path.exists(
                    os.path.join(ROOT, "static", "img", "hub", f"{name}.svg")))
        self.assertIn('HUB_ART}banner.svg', js)
        self.assertIn('HUB_ART}band.svg', js)

    def test_every_picture_of_the_panel_home_exists(self):
        # The panel's home page (2026-12-06) names its pictures in the template.
        html = read("templates", "dashboard.html")
        names = set(re.findall(r'img/hub/(home[\w-]*)\.svg', html))
        self.assertEqual(len(names), 9, names)
        for name in names:
            with self.subTest(name=name):
                self.assertIn(f"{name}.svg", hub_art.PICTURES)
        # ...and each card opens a tab that the template has.
        for tab in re.findall(r'class="home-card[^"]*" data-open="(\w+)"', html):
            with self.subTest(tab=tab):
                self.assertIn(f'data-tab="{tab}"', html)

    def test_the_analysis_page_names_only_drawn_pictures(self):
        # The analysis tab as a page (2026-12-06): a card per analysis, each
        # with its picture, under its own banner and over its band.
        js = read("static", "js", "panel.js")
        names = set(re.findall(r'\bpic: "([\w-]+)"', js))
        self.assertEqual(len(names), 10, names)
        for name in names | {"an-banner", "an-band"}:
            with self.subTest(name=name):
                self.assertIn(f"{name}.svg", hub_art.PICTURES)
                self.assertTrue(os.path.exists(
                    os.path.join(ROOT, "static", "img", "hub", f"{name}.svg")))
        self.assertIn('HUB_ART}an-banner.svg', js)
        self.assertIn('HUB_ART}an-band.svg', js)
        texts = re.findall(r"<text[^>]*>([^<]*)</text>", hub_art.an_banner(True))
        self.assertEqual(sorted(texts), ["MA", "MACD", "RSI"])
        self.assertEqual(re.findall(r"<text", hub_art.an_banner(False)), [])

    def test_every_fold_of_the_analysis_tab_has_its_card(self):
        js = read("static", "js", "panel.js")
        html = read("templates", "dashboard.html")
        start = html.index('<section class="tab-panel" role="tabpanel" data-tab="analysis">')
        nxt = html.find('<section class="tab-panel"', start + 10)
        tab = html[start:nxt if nxt > 0 else None]
        folds = re.findall(r'<details class="evidence-group" id="(\w+)"', tab)
        groups = re.search(r"const AN_GROUPS = \[(.*?)\n\];", js, re.S).group(1)
        in_rows = re.findall(r'"(evidence\w+)"', groups)
        self.assertEqual(sorted(in_rows), sorted(folds))
        launch = re.search(r"const LAUNCH = \{(.*?)\n\};", js, re.S).group(1)
        for fold in folds:
            with self.subTest(fold=fold):
                self.assertRegex(launch, rf"\b{fold}:\s*\{{ pic: ")

    def test_the_home_card_of_the_analysis_tab_names_every_analysis(self):
        # 2026-12-06: the home card read «وضعیت بازار، شاخص‌ها، صنایع، بنیادی
        # کدال و …» and left «تکنیکال یک نماد» and five others out, while the
        # tab itself showed all ten. Its names now come from the list the
        # tab's page is built from, so the two cannot drift apart again.
        html = read("templates", "dashboard.html")
        js = read("static", "js", "panel.js")
        card = re.search(r'<button type="button" class="home-card[^"]*" data-open="analysis">(.*?)</button>',
                         html, re.S).group(1)
        self.assertIn('data-home-subs="analysis"', card)
        self.assertNotIn("hm-desc", card)    # no hand-written list to fall behind
        fn = re.search(r"function homeAnalysisList\(\) \{(.*?)\n\}", js, re.S).group(1)
        self.assertIn("anIds(", fn)
        self.assertIn("anSpec(", fn)
        self.assertIn("homeAnalysisList();", js)

    def test_every_part_of_the_page_is_a_card_of_the_template(self):
        js = read("static", "js", "panel.js")
        html = read("templates", "dashboard.html")
        for pane in re.findall(r'pane: "(\w+)", art:', js):
            with self.subTest(pane=pane):
                self.assertIn(f'id="{pane}"', html)


if __name__ == "__main__":
    unittest.main()
