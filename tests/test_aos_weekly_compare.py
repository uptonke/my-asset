from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

import test_automated_nav_v24 as nav
from aos.cloud_task_worker import run
from aos.weekly_compare import bridge
from aos.research_auditor import audit_weekly_bridge


def mark(q, p, fx=1):
    return dict(currency="USD" if fx != 1 else "TWD", shares=q, native_price=p, fx_to_twd=fx, market_value_twd=q*p*fx)


def metrics(before, after):
    stages = bridge(before, after)
    return [s["CIO"]["total_twd"] for s in stages], [s["CRO"]["hhi"] for s in stages]


class WeeklyComparison(TestCase):
    def test_price_fx_quantity_and_concentration(self):
        before = {"A": mark(2, 10, 30), "B": mark(1, 600)}
        after = {"A": mark(3, 15, 32), "B": mark(1, 600)}
        values, hhi = metrics(before, after)
        self.assertEqual(values, [1200, 1500, 1560, 2040])
        for actual, expected in zip(hhi, [.5, .52, 89/169, 169/289], strict=True):
            self.assertAlmostEqual(actual, expected, places=12)

    def test_auditor_rejects_swapped_intermediate_marks(self):
        before = {"A": mark(2, 10, 30), "B": mark(1, 600)}
        after = {"A": mark(3, 15, 32), "B": mark(1, 600)}
        stages = bridge(before, after)
        stages[1], stages[2] = stages[2], stages[1]
        with self.assertRaisesRegex(ValueError, "WEEKLY_ATTRIBUTION_MISMATCH"):
            audit_weekly_bridge(before, after, stages)

    def test_entry_exit_and_unchanged(self):
        first = {"X": mark(3, 20)}
        self.assertEqual(metrics(first, first), ([60]*4, [1]*4))
        self.assertEqual(metrics(first, {"Y": mark(2, 20)}), ([60, 60, 60, 40], [1]*4))
        self.assertEqual(metrics(first, {"X": mark(2, 10)}), ([60, 30, 30, 20], [1]*4))

    def setUp(self):
        sample = nav.AutomatedNavTests()
        sample.setUp()
        sample.row["history_data"].pop()
        sample.row["history_data"].insert(0, dict(date="2026-06-20", assets=100))
        sample.market["fx"].loc[nav.pd.Timestamp("2026-07-03")] = 32.
        sample.market["fx"] = sample.market["fx"].sort_index()
        self.previous = nav.make_snapshot(sample.row, sample.now - timedelta(days=7), sample.market)
        sample.row["history_data"].append(self.previous)
        self.current = sample.snapshot()
        sample.row["history_data"].append(self.current)
        self.row = dict(sample.row, id=1, weekly_compare=True)
        self.now = sample.now + timedelta(minutes=1)

    def report(self):
        receipts = []

        def rpc(action, request_id, **args):
            if action == "claim":
                return dict(kind="HOLDINGS", day="2026-07-11", rules=None, ticket=str(uuid4()),
                            risk_supported=True, meeting_supported=True)
            if action == "ledger":
                return [self.row]
            self.assertEqual(action, "finish")
            receipts.append(args)
            return True
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock:
            clock.now.return_value = self.now
            self.assertEqual(run(str(uuid4()), self.now, rpc), "DELIVERED")
        self.assertEqual(len(receipts[0]["meeting_us"]), 4)
        self.assertEqual(receipts[0]["risk_status"], "DISABLED")
        return receipts[0]["body"]

    def test_private_report(self):
        result = self.report()
        for text in ("2026-07-04 → 2026-07-11", "2026-07-03 → 2026-07-10", "500.00 → 550.00",
                     "價格 +50.00", "匯率 +0.00", "數量 +0.00", "5.00 → 5.50", "HHI 1.000000 → 1.000000"):
            self.assertIn(text, result)
        self.assertEqual(self.report(), result)
        del self.row["weekly_compare"]
        self.assertNotIn("跨週", self.report())

    def test_no_substitution_or_unverified_attribution(self):
        v = self.previous["valuation"]
        for change, text in [({"version": "v1"}, "版本"), ({"ledger_fingerprint": "bad"}, "核對失敗")]:
            with patch.dict(v, change):
                self.assertIn(text, self.report())
                self.assertNotIn("價格 +", self.report())
        with patch.dict(v["holdings"][0], instrument_id="other"):
            self.assertIn("標的或報價來源", self.report())
        self.row["history_data"].remove(self.previous)
        self.assertIn("缺少 2026-07-04", self.report())
