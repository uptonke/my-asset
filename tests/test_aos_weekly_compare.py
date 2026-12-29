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

    def recovered_pair(self, latest=False):
        from nav_capture_recovery_v246 import recover_exact

        old, new = [record["valuation"]["holdings"][0] for record in (self.previous, self.current)]
        recovered, primary = (new, old) if latest else (old, new)
        source = "yfinance Close (no dividend adjustment) + TWSE verified emergency-closure reconciliation"
        primary["price_provider"] = source
        expected = nav.pd.Timestamp(recovered["quote_as_of"])
        dates = nav.pd.bdate_range(end=expected, periods=6)
        prices = nav.pd.Series(100., index=dates[:-1])
        candidate = nav.pd.Series([100.]*5 + [recovered["native_price"]], index=dates)
        meta = dict(source=source, instrument_id="X.TW", currency="TWD", price=prices, splits=[], split_ratios={})
        marks, _ = recover_exact("X", "台股", meta, expected, dates[0],
                                 chart=lambda *a, **kw: (prices, {}, "TWD"), official=lambda *a: candidate)
        recovered.update(price_provider=marks["source"], quote_recovery=marks["nav_quote_recovery"])
        return recovered, primary

    def test_verified_exchange_close_previous_week(self):
        self.check_verified_close(latest=False)

    def test_verified_exchange_close_current_week(self):
        self.check_verified_close(latest=True)

    def check_verified_close(self, latest):
        recovered, primary = self.recovered_pair(latest)
        report = self.report()
        self.assertIn("價格 +50.00", report)
        self.assertIn("來源差異", report)
        self.assertIn("TWSE STOCK_DAY", report)
        self.assertIn(recovered["quote_as_of"], report)
        self.assertIn("重疊 5 筆", report)
        self.assertIn("本期補價" if latest else "前期補價", report)
        self.assertEqual(report, self.report())
        self.assertTrue(recovered["price_provider"].startswith(primary["price_provider"]))


    def test_source_label_alone_cannot_authorize_comparison(self):
        recovered, primary = self.recovered_pair()
        receipt = recovered.pop("quote_recovery")
        for change in [None, {"version": "unknown"}, {"source": "other"}, {"currency": "USD"},
                       {"basis": "adjusted"}, {"instrument_id": "Y.TW"}, {"expected_session": "2026-07-02"},
                       {"overlap_count": 4}, {"overlap_count": True}, {"overlap_count": 5.5}]:
            with self.subTest(change=change):
                if change:
                    recovered["quote_recovery"] = {**receipt, **change}
                self.assertIn("無法比較", self.report())
        recovered["quote_recovery"] = receipt
        for change in [dict(price_provider="other"), dict(quote_recovery=receipt), dict(instrument_id="Y.TW")]:
            with patch.dict(primary, change):
                self.assertIn("無法比較", self.report())
        with patch.dict(self.current["valuation"], fx_price_source="other"):
            self.assertIn("無法比較", self.report())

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

    def test_weekly_brief_publication(self):
        from aos.weekly_brief import build
        from hashlib import sha256
        import json

        day = self.current["date"]
        panel = dict(timestamps=[day], columns=["timestamp", "asset_id", "twd_total_return_proxy"],
                     rows=[[day, "benchmark:global_equity", .012]])
        digest = sha256(json.dumps(panel, sort_keys=True).encode()).hexdigest()
        model = dict(status="RESEARCH_ONLY", tail={"0.95": dict(var_loss=.08, es_loss=.13)})
        flags = dict(status="RESEARCH_ONLY", execution_permission=False, trade_signal_enabled=False)
        sim = dict(**flags, as_of=day, horizon_weeks=13, simulation_count=20000,
                   models={"STUDENT_T_SHRINK": model})
        mc = dict(**flags, research_only=True, source=dict(end=day, panel_sha256=digest),
                  exposure=dict(as_of=day), simulation=sim)
        report = dict(nav_as_of=day, generated_at=self.now.isoformat(),
                      financial_econometrics=dict(status="RESEARCH_ONLY", panel=panel),
                      monte_carlo_research=mc)
        result = build(self.row, report)
        self.assertEqual(result["status"], "DELIVERED")
        for text in ("500.00 → 550.00", "5.50", "+1.20%", "8.00%", "13.00%", "分歧"):
            self.assertIn(text, result["body"])
        for target, key, bad in ((sim, "as_of", "2026-07-04"), (sim, "execution_permission", True),
                                 (mc["source"], "panel_sha256", "a"*64), (sim, "simulation_count", 100),
                                 (model["tail"]["0.95"], "var_loss", .2)):
            with self.subTest(key=key):
                with patch.dict(target, {key: bad}):
                    partial = build(self.row, report)
                    self.assertEqual(partial["status"], "PARTIAL")
                    self.assertNotIn("13.00%", partial["body"])
        self.row["history_data"].remove(self.previous)
        self.assertEqual(build(self.row, report)["status"], "PARTIAL")
        report["nav_as_of"] = "2026-07-04"
        self.assertEqual(build(self.row, report)["status"], "BLOCKED")
