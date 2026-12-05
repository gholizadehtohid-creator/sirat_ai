"""E39/E40's arithmetic: peer medians, gaps, exits past a shut market, and
the statistics (examples/peer_readings_study.py). No store is read."""

import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for path in (ROOT, os.path.join(ROOT, "examples")):
    if path not in sys.path:
        sys.path.insert(0, path)

import peer_readings_study as study  # noqa: E402


def _company(group, pe_ttm, pe_forward, liquid=True, suspect=False, method="year_completed"):
    return {"group": group, "industry": group, "pe_ttm": pe_ttm, "pe_forward": pe_forward,
            "method": method, "suspect": suspect, "liquid": liquid}


class MedianAndGapTests(unittest.TestCase):

    def setUp(self):
        self.companies = {
            "a": _company("g", 4.0, 3.0), "b": _company("g", 5.0, 4.0),
            "c": _company("g", 6.0, 5.0),
            # A P/E over 60 is no peer, but is valued.
            "d": _company("g", 80.0, 70.0),
            # A suspect filing is neither.
            "e": _company("g", 0.5, 0.5, suspect=True),
            # Illiquid: a peer, not tested.
            "f": _company("g", 5.0, 4.0, liquid=False),
            # Only two peers: no median.
            "x": _company("h", 5.0, 5.0), "y": _company("h", 6.0, 6.0),
            # No group (an investment company in oil products).
            "z": _company(None, 5.0, 5.0),
        }

    def test_the_median_is_of_peers_only(self):
        self.assertEqual(study.medians(self.companies, "trailing"), {"g": 5.0})

    def test_gaps_are_median_over_own_less_one(self):
        g = study.gaps(self.companies, "trailing")
        self.assertEqual(set(g), {"a", "b", "c", "d"})
        self.assertAlmostEqual(g["a"], 0.25)
        self.assertAlmostEqual(g["d"], 5.0 / 80.0 - 1)

    def test_suspect_names_only_in_the_diagnostic(self):
        g = study.gaps(self.companies, "trailing", with_suspect=True)
        self.assertIn("e", g)

    def test_annualised_estimates_are_out_of_the_forward_reading(self):
        companies = dict(self.companies)
        companies["c"] = _company("g", 6.0, 5.0, method="annualised")
        # Peers 3, 4 (and f's 4): median 4; c is neither peer nor tested.
        self.assertEqual(study.medians(companies, "forward"), {"g": 4.0})
        self.assertNotIn("c", study.gaps(companies, "forward"))
        self.assertIn("c", study.gaps(companies, "forward", with_annualised=True))
        # The trailing reading ignores the method.
        self.assertIn("c", study.gaps(companies, "trailing"))


class ExitTests(unittest.TestCase):

    def test_an_exit_on_a_shut_market_moves_to_the_reopening(self):
        sessions = list(pd.date_range("2026-02-25", periods=6))
        is_open = {s: True for s in sessions}
        is_open[sessions[2]] = is_open[sessions[3]] = False
        self.assertEqual(study.exit_session(sessions, is_open, 2), sessions[4])
        self.assertEqual(study.exit_session(sessions, is_open, 1), sessions[1])


class StatisticTests(unittest.TestCase):

    def test_spearman_needs_twenty_names(self):
        x = list(range(19))
        self.assertIsNone(study.spearman(x, x))
        x = list(range(25))
        self.assertAlmostEqual(study.spearman(x, x), 1.0)
        self.assertAlmostEqual(study.spearman(x, x[::-1]), -1.0)

    def test_block_bootstrap_p(self):
        rng = np.random.default_rng(1)
        strong = 0.2 + 0.05 * rng.standard_normal(54)
        _, p, ci = study.block_bootstrap(strong, 12, 2000, 7)
        self.assertLess(p, 0.001)
        self.assertGreater(ci[0], 0)
        noise = 0.1 * rng.standard_normal(54)
        noise -= noise.mean()
        _, p, _ = study.block_bootstrap(noise + 1e-9, 12, 2000, 7)
        self.assertGreater(p, 0.3)

    def test_permutation_null_is_centred_on_zero(self):
        rng = np.random.default_rng(2)
        pairs = [(list(rng.standard_normal(40)), list(rng.standard_normal(40)))
                 for _ in range(10)]
        null = study.permutation_null(pairs, 300, 3)
        self.assertEqual(len(null), 300)
        self.assertLess(abs(float(np.mean(null))), 0.02)


class PreregistrationTests(unittest.TestCase):

    def test_both_files_pass_the_ci_rules_and_name_the_script_constants(self):
        import json
        from sirat.experiments import multiplicity
        for short in ("E39", "E40"):
            path = os.path.join(ROOT, "backtest_output", "%s_preregistration.json" % short)
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
            self.assertEqual(multiplicity.prereg_completeness(doc), [])
            self.assertEqual(multiplicity.window_rule(doc), [])
            self.assertEqual(doc["seed"], study.SEED)
            self.assertEqual(doc["window_end"], study.END)
            self.assertIn("0.008", doc["test"]["family"])
            # The check E37/E38 wrote backwards: blocked reads are the
            # firewall working.
            self.assertIn("blocked_future_reads > 0", doc["stage_1_checks"]["point_in_time"])
            self.assertEqual(multiplicity.FAMILY_OF[short], "selection")


if __name__ == "__main__":
    unittest.main()
