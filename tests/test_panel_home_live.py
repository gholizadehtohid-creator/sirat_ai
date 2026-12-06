"""The home page's index and the live card, both current without waiting.

The owner, 2026-12-06: the panel is slow to open and its home page is not
current. Two causes are pinned here:

    TODAY'S INDEX. The banner read only the stored series, which the
    exchange publishes in the evening, so hours after the close it still
    showed the session before. /api/welcome now carries today's figure from
    today_provisional while the series lacks it, labelled on the page.

    THE SESSION PROBE. /api/live asked TSETMC whether a session is running
    and made the caller wait for it -- 36 s once that day. The probe now
    runs in the background; a caller gets the last answer at once, and only
    the first probe after a start is waited for, briefly.
"""

import os
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as panel                                             # noqa: E402
import market_session                                           # noqa: E402

READING = {"session": "2026-12-06", "fetched_at": "2026-12-06T14:46:30+03:30",
           "market_state": "N", "official": {"indices": "2026-12-05"},
           "indices": {"TEDPIX": {"value": 9619064.13, "change": 75436.77,
                                  "change_pct": 0.79}}}


class WelcomeProvisionalTests(unittest.TestCase):

    def provisional(self, reading, index):
        with mock.patch.object(panel, "_provisional", return_value=reading):
            return panel._welcome_provisional(index)

    def test_todays_index_while_the_series_ends_the_session_before(self):
        got = self.provisional(READING, {"date": "2026-12-05", "close": 9543627.4})
        self.assertEqual(got, {"session": "2026-12-06",
                               "fetched_at": READING["fetched_at"],
                               "close": 9619064.13, "change_pct": 0.79})

    def test_nothing_once_the_series_has_the_session(self):
        self.assertIsNone(self.provisional(READING, {"date": "2026-12-06"}))

    def test_nothing_without_a_reading_or_without_the_index(self):
        self.assertIsNone(self.provisional(None, {"date": "2026-12-05"}))
        self.assertIsNone(self.provisional(dict(READING, indices={"TEDPIX_EW": {}}),
                                           {"date": "2026-12-05"}))

    def test_the_route_carries_it_beside_the_stored_figures(self):
        stored = {"index": {"date": "2026-12-05", "close": 9543627.4,
                            "change_pct": 1.63, "series": []}}
        with mock.patch.object(panel, "memoise", return_value=stored), \
                mock.patch.object(panel, "_provisional", return_value=READING):
            body = panel.app.test_client().get("/api/welcome").get_json()
        self.assertEqual(body["index"]["date"], "2026-12-05")
        self.assertEqual(body["provisional"]["close"], 9619064.13)
        # The memoised answer itself is not written into.
        self.assertNotIn("provisional", stored)


class SessionProbeTests(unittest.TestCase):

    def setUp(self):
        self.saved = dict(panel._SESSION_PROBE)
        panel._SESSION_PROBE.update(at=0.0, value=None, started=None, done=None)
        self.release = threading.Event()
        self.calls = 0

    def tearDown(self):
        self.release.set()
        panel._SESSION_PROBE.update(self.saved)

    def slow(self):
        self.calls += 1
        self.release.wait(5)
        return {"trading": False, "traded": 0, "last_trade": None,
                "reason": "closed (test)"}

    def finish(self):
        done = panel._SESSION_PROBE["done"]
        self.release.set()
        if done is not None:
            self.assertTrue(done.wait(5))

    def test_the_first_answer_is_waited_for_briefly_then_pending(self):
        with mock.patch.object(market_session, "is_trading_now", side_effect=self.slow), \
                mock.patch.object(panel, "SESSION_PROBE_FIRST_WAIT", 0.05):
            began = time.monotonic()
            first = panel._session_probe()
            self.assertLess(time.monotonic() - began, 2.0)
            self.assertTrue(first["pending"])
            self.assertIsNone(first["trading"])
            self.finish()
            second = panel._session_probe()
        self.assertIs(second["trading"], False)
        self.assertNotIn("pending", second)
        self.assertIn("probed_seconds_ago", second)
        self.assertEqual(self.calls, 1)

    def test_a_stale_answer_comes_back_at_once_while_one_probe_runs(self):
        old = {"trading": True, "traded": 600, "last_trade": None, "reason": "x"}
        panel._SESSION_PROBE.update(at=time.monotonic() - 120, value=old)
        with mock.patch.object(market_session, "is_trading_now", side_effect=self.slow):
            began = time.monotonic()
            answers = [panel._session_probe() for _ in range(3)]
            self.assertLess(time.monotonic() - began, 2.0)
            self.assertTrue(all(a["trading"] is True for a in answers))
            self.assertGreaterEqual(answers[0]["probed_seconds_ago"], 120)
            self.finish()
        self.assertEqual(self.calls, 1)
        self.assertIs(panel._session_probe()["trading"], False)

    def test_a_fresh_answer_asks_nothing(self):
        panel._SESSION_PROBE.update(at=time.monotonic(), value={"trading": False})
        with mock.patch.object(market_session, "is_trading_now",
                               side_effect=AssertionError("asked")):
            self.assertIs(panel._session_probe()["trading"], False)

    def test_a_failed_probe_is_unknown_not_closed(self):
        with mock.patch.object(market_session, "is_trading_now",
                               side_effect=ConnectionError("unreachable")):
            first = panel._session_probe()
        self.assertIsNone(first["trading"])
        self.assertIn("ConnectionError", first["reason"])


if __name__ == "__main__":
    unittest.main()
