"""bootstrap.wait_for_held: the scheduled run waits for a held session step.

2026-12-05: the panel's keeper asked for the index at 18:52 and found it a
session behind, so its next try was due at 19:07. The 19:00 scheduled run
read "indices ... behind, tried recently", printed "nothing to fetch" and
exited 0; the market P/E, the forward log and every later evening step ran
on the session before, and the 12-05 forward entry was lost. The run now
waits for that try (never past the cut-off, never long) and fetches as usual.
"""

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bootstrap  # noqa: E402

SATURDAY_1900 = datetime(2026, 12, 5, 19, 0)     # the scheduled run, local


def at_utc(local):
    """A next_try as status() writes it: aware UTC ISO, from local time."""

    return local.astimezone(timezone.utc).isoformat(timespec="seconds")


def row(session=True, behind=True, next_try=None):
    return {"present": True, "detail": "", "behind": behind,
            "session": session, "next_try": next_try, "needs_fetch": False}


class WaitForHeldTests(unittest.TestCase):

    def run_wait(self, report, start=SATURDAY_1900):
        clock = [start]
        slept = []

        def sleep(seconds):
            slept.append(seconds)
            clock[0] += timedelta(seconds=seconds)

        with mock.patch("builtins.print"):
            waited = bootstrap.wait_for_held(report, now=lambda: clock[0],
                                             sleep=sleep)
        return waited, clock[0], slept

    def test_waits_for_the_held_try_then_says_fetch(self):
        report = {"indices": row(next_try=at_utc(datetime(2026, 12, 5, 19, 7))),
                  "history": row(behind=False)}
        waited, clock, slept = self.run_wait(report)
        self.assertTrue(waited)
        self.assertGreaterEqual(clock, datetime(2026, 12, 5, 19, 7))
        self.assertLess(clock, datetime(2026, 12, 5, 19, 8))
        # In short slices, so a suspended laptop wakes on time.
        self.assertTrue(slept and max(slept) <= 30.0)

    def test_the_earliest_held_try_is_the_one_waited_for(self):
        report = {"indices": row(next_try=at_utc(datetime(2026, 12, 5, 19, 20))),
                  "flow": row(next_try=at_utc(datetime(2026, 12, 5, 19, 7)))}
        waited, clock, _ = self.run_wait(report)
        self.assertTrue(waited)
        self.assertLess(clock, datetime(2026, 12, 5, 19, 8))

    def test_a_try_already_due_is_not_slept_for(self):
        report = {"history": row(next_try=at_utc(datetime(2026, 12, 5, 18, 50)))}
        waited, clock, _ = self.run_wait(report)
        self.assertTrue(waited)
        self.assertLess(clock - SATURDAY_1900, timedelta(seconds=10))

    def test_nothing_held_is_no_wait(self):
        report = {"indices": row(behind=False), "history": row(behind=False)}
        self.assertEqual(self.run_wait(report), (False, SATURDAY_1900, []))

    def test_only_session_steps_are_waited_for(self):
        report = {"codal": row(session=False,
                               next_try=at_utc(datetime(2026, 12, 5, 19, 7)))}
        self.assertEqual(self.run_wait(report), (False, SATURDAY_1900, []))

    def test_a_try_past_the_cut_off_is_left_to_the_next_run(self):
        late = datetime(2026, 12, 5, 22, 20)
        report = {"flow": row(next_try=at_utc(datetime(2026, 12, 5, 22, 45)))}
        self.assertEqual(self.run_wait(report, start=late), (False, late, []))

    def test_a_long_hold_is_not_waited_for(self):
        report = {"history": row(next_try=at_utc(SATURDAY_1900 + timedelta(hours=2)))}
        self.assertEqual(self.run_wait(report), (False, SATURDAY_1900, []))


if __name__ == "__main__":
    unittest.main()
