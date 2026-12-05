"""Peer groups and the forward reading of a company's value (2026-12-05).

The oil-products industry files refineries (P/E ~3.6) beside lubricant
makers (~9.6); one median valued شرانل 60% under its price. It is split in
two. The second reading puts the year's estimated EPS under the peer
group's FORWARD P/E, so a year's growth is counted once, not twice.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fundamental_outlook as fo  # noqa: E402

OIL = "فراورده هاي نفتي، كك و سوخت هسته اي"


class PeerGroupTests(unittest.TestCase):

    def setUp(self):
        patcher = mock.patch.object(fo, "_refinery_codes", return_value={"R1"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_oil_products_industry_is_two_groups(self):
        self.assertTrue(fo.peer_group("R1", OIL, "پالایش نفت").endswith("پالایشگاه‌ها"))
        self.assertTrue(fo.peer_group("L1", OIL, "نفت ایرانول").endswith("روغن و سایر فراورده‌های نفتی"))

    def test_the_folded_spelling_of_the_industry_is_the_same(self):
        self.assertTrue(fo.peer_group("R1", "فراورده های نفتی، کک و سوخت هسته ای").endswith("پالایشگاه‌ها"))

    def test_an_investment_company_in_it_is_in_neither(self):
        self.assertIsNone(fo.peer_group("V1", OIL, "سرمايه گذاري صنعت نفت"))

    def test_every_other_industry_is_itself(self):
        self.assertEqual(fo.peer_group("X", " فلزات اساسي "), "فلزات اساسي")

    def test_the_fair_value_reads_its_group(self):
        group = OIL + " — روغن و سایر فراورده‌های نفتی"
        peers = {"sector_pe": {group: 9.6, OIL: 4.3}, "sector_n": {group: 5},
                 "group_of": {"L1": group}}
        fv = fo.fair_value(fo.OPERATING, "L1", OIL, 100.0, 150.0, None, 1000.0, peers)
        self.assertAlmostEqual(fv["central"], 960.0)
        self.assertIn("روغن", fv["anchors"][0]["label"])

    def test_peers_without_groups_still_read_the_industry(self):
        peers = {"sector_pe": {"s": 6.0}, "sector_n": {"s": 9}}
        fv = fo.fair_value(fo.OPERATING, "c", "s", 100.0, 150.0, None, 1000.0, peers)
        self.assertAlmostEqual(fv["central"], 600.0)


def _result(pe_forward, eps, price, kind=None, doubts=(), sector="g"):
    return {"kind": kind or fo.OPERATING, "doubts": list(doubts), "sector": sector,
            "latest": {"age_months": 2}, "trading": {},
            "valuation": {"pe_forward": pe_forward, "price": price},
            "forward": {"eps": eps, "range": {"eps_low": eps * 0.8, "eps_high": eps * 1.2}}}


class ForwardReadingTests(unittest.TestCase):

    def test_estimate_at_the_groups_forward_multiple(self):
        analysed = {"a": _result(4.0, 25.0, 100.0), "b": _result(5.0, 20.0, 100.0),
                    "c": _result(6.0, 50.0, 300.0),
                    # A doubtful estimate is not a peer, and is not valued.
                    "d": _result(1.0, 500.0, 500.0, doubts=[{"label": "x"}])}
        with mock.patch.object(fo, "holding_by_value", return_value=False):
            out = fo._forward_from(analysed, {})
        self.assertEqual(out["c"]["multiple"], 5.0)            # median of 4, 5, 6
        self.assertAlmostEqual(out["c"]["central"], 250.0)       # 50 x 5
        self.assertAlmostEqual(out["c"]["low"], 200.0)
        self.assertEqual(out["c"]["upside_pct"], -16.7)
        self.assertNotIn("d", out)

    def test_too_few_peers_value_nothing(self):
        analysed = {"a": _result(4.0, 25.0, 100.0), "b": _result(5.0, 20.0, 100.0)}
        with mock.patch.object(fo, "holding_by_value", return_value=False):
            self.assertEqual(fo._forward_from(analysed, {}), {})

    def test_groups_come_from_the_peer_map(self):
        analysed = {c: _result(pe, 10.0, 50.0, sector=OIL)
                    for c, pe in (("r1", 3.0), ("r2", 3.5), ("r3", 4.0),
                                  ("l1", 9.0), ("l2", 10.0), ("l3", 11.0))}
        group_of = {c: OIL + (" — r" if c.startswith("r") else " — l") for c in analysed}
        with mock.patch.object(fo, "holding_by_value", return_value=False):
            out = fo._forward_from(analysed, group_of)
        self.assertEqual(out["r1"]["multiple"], 3.5)
        self.assertEqual(out["l1"]["multiple"], 10.0)


if __name__ == "__main__":
    unittest.main()
