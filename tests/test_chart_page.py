"""The full technical chart page (/chart), its data and its drawings store.

The owner's request of 2026-12-06: candles or a line, every drawing tool and
indicator, and the bot's own supports, resistances, targets, last swing and
trend lines on the price. Pinned here:

    THE AUTOMATIC TREND LINES. Only unbroken lines, anchored on confirmed
    pivots, best first; a broken line never reaches the chart.

    THE DRAWINGS STORE. What the page sends is cleaned before it is kept,
    a file that cannot be read is set aside rather than overwritten, and the
    tests never touch the owner's real data/chart_drawings.json.

    THE ROUTES. Wired to chart_data and chart_store, refusing a missing or
    unknown symbol with the status the page expects.

    THE PAGE AND ITS SCRIPTS. Nothing the panel's policy forbids: no inline
    script or handler, no eval, nothing from another host, and the vendored
    library is the file its README names.
"""

import hashlib
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as panel                                             # noqa: E402
import chart_store                                              # noqa: E402
import levels                                                   # noqa: E402


def source(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def code_lines(text):
    return "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith(("//", "*", "/*")))


def frame_from(closes, spread=0.004):
    closes = np.asarray(closes, dtype=float)
    return pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=len(closes), freq="D"),
        "open": closes, "close": closes,
        "high": closes * (1 + spread), "low": closes * (1 - spread),
        "volume": np.full(len(closes), 1000.0),
    })


def zigzag(points, legs=10):
    """A piecewise-linear close series through `points`, `legs` bars a leg."""

    out = []
    for a, b in zip(points, points[1:]):
        out.extend(np.linspace(a, b, legs, endpoint=False))
    out.append(points[-1])
    return out


class TrendLines(unittest.TestCase):

    def test_rising_lows_give_one_support_line_under_the_price(self):
        # lows 100, 110, 120 on a straight rising line; highs well above. The
        # series opens with a leg down: a pivot needs bars on both sides.
        closes = zigzag([120, 100, 130, 110, 140, 120, 150, 135], legs=12)
        lines = levels.trendlines(frame_from(closes), depth=3)
        supports = [l for l in lines if l["kind"] == "support"]

        self.assertTrue(supports)
        best = supports[0]
        self.assertGreaterEqual(best["touches"], 3)
        self.assertLess(best["value_now"], closes[-1])
        self.assertLess(best["distance_pct"], 0)
        self.assertLess(best["from"]["price"], best["to"]["price"])

    def test_a_line_the_price_closed_through_is_not_drawn(self):
        # the same rising lows, then a collapse far below them
        closes = zigzag([100, 130, 110, 140, 120, 150, 70, 80], legs=12)
        lines = levels.trendlines(frame_from(closes), depth=3,
                                  max_distance_pct=100)
        for line in lines:
            if line["kind"] != "support":
                continue
            # any support line left must sit under every close since its anchor
            self.assertLess(line["value_now"], 80 * 1.011)

    def test_falling_highs_give_a_resistance_line_above(self):
        closes = zigzag([150, 120, 140, 110, 130, 100, 115], legs=12)
        lines = levels.trendlines(frame_from(closes), depth=3)
        res = [l for l in lines if l["kind"] == "resistance"]

        self.assertTrue(res)
        self.assertGreater(res[0]["value_now"], closes[-1])
        self.assertGreater(res[0]["from"]["price"], res[0]["to"]["price"])

    def test_two_kept_lines_share_no_anchor(self):
        closes = zigzag([100, 130, 105, 140, 112, 150, 120, 160, 140], legs=10)
        lines = [l for l in levels.trendlines(frame_from(closes), depth=3, per_side=3)
                 if l["kind"] == "support"]
        anchors = [(l["from"]["date"], l["to"]["date"]) for l in lines]
        flat = [d for pair in anchors for d in pair]
        self.assertEqual(len(flat), len(set(flat)), anchors)

    def test_too_short_or_empty_history_has_no_lines(self):
        self.assertEqual(levels.trendlines(frame_from([100, 101, 102])), [])
        self.assertEqual(levels.trendlines(None), [])


class DrawingsStore(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.patch = mock.patch.object(chart_store, "PATH",
                                       os.path.join(self.dir, "drawings.json"))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def test_the_tests_never_write_the_owners_file(self):
        self.assertNotEqual(os.path.abspath(chart_store.PATH),
                            os.path.join(ROOT, "data", "chart_drawings.json"))

    def test_a_drawing_keeps_only_what_the_library_reads(self):
        kept = chart_store.clean_drawing({
            "name": "segment", "id": "overlay_1",
            "points": [{"timestamp": 1.7e12, "value": 100.5, "dataIndex": 9},
                       {"timestamp": 1.8e12, "value": 120}],
            "styles": {"line": {"color": "#fff"}}, "extendData": "x" * 900,
            "lock": 1, "onDrawEnd": "steal()", "zLevel": 9,
        })
        self.assertEqual(set(kept), {"name", "id", "points", "styles",
                                     "extendData", "lock", "visible"})
        self.assertEqual(kept["points"][0], {"timestamp": 1700000000000, "value": 100.5})
        self.assertEqual(len(kept["extendData"]), chart_store.MAX_TEXT)
        self.assertIs(kept["lock"], True)

    def test_a_malformed_drawing_is_dropped(self):
        for bad in ({"name": "bad name", "points": [{"timestamp": 1, "value": 1}]},
                    {"name": "segment", "points": []},
                    {"name": "segment", "points": [{"timestamp": "nan", "value": 1}]},
                    {"name": "segment", "points": [{"timestamp": 1, "value": float("inf")}]},
                    {"name": "segment", "points": [{"timestamp": True, "value": 1}]},
                    "segment", None):
            with self.subTest(bad=bad):
                self.assertIsNone(chart_store.clean_drawing(bad))

    def test_drawings_round_trip_per_symbol_and_series(self):
        one = [{"name": "rayLine", "points": [{"timestamp": 1, "value": 2}]}]
        self.assertEqual(chart_store.put_drawings("123:adj", one + [{"name": "x y"}]), 1)
        self.assertEqual(chart_store.get_drawings("123:adj")[0]["name"], "rayLine")
        self.assertEqual(chart_store.get_drawings("123:raw"), [])
        self.assertEqual(chart_store.put_drawings("123:adj", []), 0)
        self.assertEqual(chart_store.get_drawings("123:adj"), [])

    def test_a_bad_key_is_refused(self):
        for key in ("../etc", "123", "123:adjusted", ""):
            with self.subTest(key=key), self.assertRaises(ValueError):
                chart_store.put_drawings(key, [])

    def test_an_unreadable_file_is_set_aside_not_overwritten(self):
        with open(chart_store.PATH, "w", encoding="utf-8") as fh:
            fh.write("{ not json")
        chart_store.put_drawings("1:adj", [{"name": "segment", "points": [{"timestamp": 1, "value": 1}]}])
        aside = [f for f in os.listdir(self.dir) if ".unreadable-" in f]
        self.assertEqual(len(aside), 1)
        with open(os.path.join(self.dir, aside[0]), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "{ not json")

    def test_settings_keep_known_keys_only(self):
        saved = chart_store.put_settings({
            "type": "area", "period": "W", "adjusted": False, "log": "yes",
            "magnet": "strong_magnet", "layers": {"levels": 0, "evil": True},
            "indicators": [{"name": "MACD", "params": [12, "26", None, "x"]},
                           {"name": "<script>"}],
            "html": "<b>",
        })
        self.assertEqual(saved, {
            "type": "area", "period": "W", "adjusted": False, "magnet": "strong_magnet",
            "layers": {"levels": False},
            "indicators": [{"name": "MACD", "params": [12.0, 26.0]}],
        })
        self.assertEqual(chart_store.get_settings(), saved)
        self.assertEqual(chart_store.clean_settings({"type": "pie"}), {})


class Routes(unittest.TestCase):

    def setUp(self):
        self.client = panel.app.test_client()
        self.dir = tempfile.mkdtemp()
        self.patches = [
            mock.patch.object(chart_store, "PATH", os.path.join(self.dir, "d.json")),
            mock.patch("technical.resolve_symbol",
                       side_effect=lambda s: {"ins_code": "42", "symbol_fa": s} if s == "فولاد" else None),
        ]
        for p in self.patches:
            p.start()
        panel.invalidate()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        panel.invalidate()

    def test_the_page_renders_with_its_scripts(self):
        body = self.client.get("/chart").get_data(as_text=True)
        self.assertIn("vendor/klinecharts/klinecharts.min.js", body)
        self.assertIn('type="module"', body)
        self.assertIn("js/tchart.js", body)

    def test_bars_and_layers_need_a_symbol(self):
        for path in ("/api/chart/bars", "/api/chart/layers", "/api/chart/drawings"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 400)

    def test_bars_are_what_chart_data_returns_and_unknown_is_404(self):
        with mock.patch("chart_data.bars", side_effect=lambda s, adjusted=True:
                        {"symbol": s, "adjusted": adjusted, "bars": [[1, 2, 3, 1, 2, 5, 9]]}
                        if s == "فولاد" else {"error": "unknown symbol", "symbol": s}):
            r = self.client.get("/api/chart/bars?symbol=فولاد&adj=0")
            self.assertEqual(r.status_code, 200)
            self.assertIs(r.get_json()["adjusted"], False)
            self.assertEqual(self.client.get("/api/chart/bars?symbol=xx").status_code, 404)

    def test_drawings_are_kept_per_symbol_and_series(self):
        post = self.client.post("/api/chart/drawings", json={
            "symbol": "فولاد", "adj": False,
            "drawings": [{"name": "segment", "points": [{"timestamp": 5, "value": 6}]}]})
        self.assertEqual(post.get_json(), {"saved": 1, "key": "42:raw"})
        raw = self.client.get("/api/chart/drawings?symbol=فولاد&adj=0").get_json()
        adj = self.client.get("/api/chart/drawings?symbol=فولاد").get_json()
        self.assertEqual(len(raw["drawings"]), 1)
        self.assertEqual(adj["drawings"], [])
        self.assertEqual(self.client.get("/api/chart/drawings?symbol=نیست").status_code, 404)
        self.assertEqual(self.client.post("/api/chart/drawings", json=["x"]).status_code, 400)
        self.assertEqual(self.client.post("/api/chart/drawings", json={
            "symbol": "فولاد", "drawings": "no"}).status_code, 400)

    def test_settings_round_trip(self):
        self.client.post("/api/chart/settings", json={"settings": {"type": "ohlc", "x": 1}})
        self.assertEqual(self.client.get("/api/chart/settings").get_json(),
                         {"settings": {"type": "ohlc"}})

    def test_a_post_from_another_site_is_refused(self):
        r = self.client.post("/api/chart/drawings", json={"symbol": "فولاد", "drawings": []},
                             headers={"Origin": "http://evil.example"})
        self.assertEqual(r.status_code, 403)


class ThePageNeedsNothingThePolicyForbids(unittest.TestCase):

    SCRIPTS = ("tchart.js", "tchart_tools.js", "tchart_ind.js")

    def test_scripts_come_from_static_only(self):
        html = source("templates", "chart.html")
        scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, flags=re.I | re.S)
        self.assertEqual(len(scripts), 2)
        for attributes, body in scripts:
            self.assertIn("url_for('static'", attributes)
            self.assertEqual(body.strip(), "")
        self.assertIsNone(re.search(r"\son[a-z]+\s*=\s*[\"']", html, re.I))
        loaded = re.findall(r"<(?:script|link|img)\b[^>]*?\b(?:src|href)\s*=\s*[\"']([^\"']*)", html, re.I)
        for address in loaded:
            self.assertFalse(re.match(r"(?:[a-z][a-z0-9+.-]*:)?//", address, re.I), address)

    def test_the_scripts_build_no_handler_and_evaluate_no_text(self):
        for name in self.SCRIPTS:
            code = code_lines(source("static", "js", name))
            with self.subTest(script=name):
                self.assertIsNone(re.search(r"<[a-z][^>`\n]*\son[a-z]+\s*=\s*\\?[\"'$]", code, re.I))
                for forbidden in ("eval(", "new Function", "document.write", "javascript:",
                                  "createObjectURL", "new Worker", "importScripts"):
                    self.assertNotIn(forbidden, code)
                self.assertIsNone(re.search(r"set(?:Timeout|Interval)\(\s*[\"'`]", code))
                self.assertIsNone(re.search(r"fetch\(\s*[\"'`](?!/)", code))
                self.assertIsNone(re.search(r"getJSON\(\s*[\"'`](?!/api/)", code))

    def test_the_vendored_library_is_the_file_its_readme_names(self):
        readme = source("static", "vendor", "klinecharts", "README.txt")
        want = re.search(r"SHA-256:\s*([0-9a-f]{64})", readme).group(1)
        with open(os.path.join(ROOT, "static", "vendor", "klinecharts", "klinecharts.min.js"), "rb") as fh:
            data = fh.read()
        self.assertEqual(hashlib.sha256(data).hexdigest(), want)
        text = data.decode("utf-8")
        for forbidden in ("eval(", "new Function", "document.write", "XMLHttpRequest", "fetch("):
            self.assertNotIn(forbidden, text)
        self.assertIn("Apache License", source("static", "vendor", "klinecharts", "LICENSE"))

    def test_every_tool_and_indicator_in_the_catalogues_exists(self):
        tools = source("static", "js", "tchart_tools.js")
        inds = source("static", "js", "tchart_ind.js")
        library = source("static", "vendor", "klinecharts", "klinecharts.min.js")
        builtin_tools = set(re.findall(r'name:"([a-zA-Z]+)",totalStep', library))
        builtin_inds = set(re.findall(r'name:"([A-Z]+)",shortName', library))
        own_tools = set(re.findall(r'^\s+name: "([a-zA-Z]+)", totalStep', tools, re.M))
        own_tools |= {"longPosition", "shortPosition"}
        own_inds = set(re.findall(r'^\s+name: "([A-Z]+)", shortName', inds, re.M))

        catalogue = tools.split("export const TOOL_GROUPS", 1)[1]
        for name in re.findall(r'\{ name: "([a-zA-Z]+)", fa:', catalogue):
            with self.subTest(tool=name):
                self.assertIn(name, builtin_tools | own_tools)
        picker = inds.split("export const INDICATOR_GROUPS", 1)[1]
        names = re.findall(r'\{ name: "([A-Z]+)", fa:', picker)
        self.assertGreaterEqual(len(names), 40)
        for name in names:
            with self.subTest(indicator=name):
                self.assertIn(name, builtin_inds | own_inds)


if __name__ == "__main__":
    unittest.main()
