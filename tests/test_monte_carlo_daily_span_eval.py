import math
import random
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from monte_carlo_daily_garch_fhs import LEVELS, MODEL_GARCH_FHS, MODEL_HS
from monte_carlo_daily_span_eval import (
    evaluate_span_stratified,
    summarize_span_risk_bias,
)


def _business_days_with_weekend_vol(n_days, *, base_sigma=0.01, weekend_mult=1.8, seed=101):
    """Generate weekday dates, returns (higher vol on Fri->Mon span=3), and exact calendar spans."""
    rng = random.Random(seed)
    dates = []
    returns = []
    spans = []
    curr = date(2024, 1, 2)  # Tuesday
    prev = None
    while len(dates) < n_days:
        if curr.weekday() < 5:
            span = 1 if prev is None else (curr - prev).days
            sigma = base_sigma if span == 1 else base_sigma * weekend_mult
            dates.append(curr.isoformat())
            returns.append(rng.gauss(0.0002, sigma))
            spans.append(span)
            prev = curr
        curr += timedelta(days=1)
    return dates, returns, spans


class DailySpanStratifiedEvalTests(unittest.TestCase):
    def test_stratifies_span_eq_1_vs_gt_1_and_forbids_non_contiguous_markov(self):
        # 560 business days, min_train=500 -> 60 out-of-sample folds (~48 span=1, ~12 span=3).
        dates, returns, spans = _business_days_with_weekend_vol(560, weekend_mult=2.0, seed=42)
        res = evaluate_span_stratified(
            dates,
            returns,
            spans,
            min_train=500,
            window=500,
            min_strict_train=350,
            strict_lookback_calendar_days=1095,
        )
        self.assertTrue(res["research_only"])
        self.assertFalse(res["execution_permission"])
        self.assertFalse(res["trade_signal_enabled"])
        self.assertEqual(res["strata"]["all"]["matched_origins"], 60)

        n1 = res["strata"]["span_eq_1"]["matched_origins"]
        n_gt = res["strata"]["span_gt_1"]["matched_origins"]
        self.assertEqual(n1 + n_gt, 60)
        self.assertGreater(n1, 0)
        self.assertGreater(n_gt, 0)

        # Non-contiguous strata MUST NOT report Markov independence tests.
        for model in (MODEL_HS, MODEL_GARCH_FHS):
            for level in LEVELS:
                k = str(level)
                s1 = res["strata"]["span_eq_1"]["models"][model]["levels"][k]
                sgt = res["strata"]["span_gt_1"]["models"][model]["levels"][k]
                self.assertEqual(s1["independence_status"], "NOT_APPLICABLE_NON_CONTIGUOUS_STRATUM")
                self.assertEqual(sgt["independence_status"], "NOT_APPLICABLE_NON_CONTIGUOUS_STRATUM")
                self.assertIsNotNone(s1["kupiec"])
                self.assertIsNotNone(sgt["kupiec"])
                self.assertIsNotNone(s1["matched_pinball"])
                self.assertIsNotNone(sgt["matched_pinball"])

        # Strict span=1-only control matches exact same span_eq_1 target dates!
        ctrl = res["strict_span1_only_control"]
        self.assertEqual(ctrl["matched_origins"], n1)
        self.assertEqual(ctrl["status"], "DESCRIPTIVE_ONLY" if n1 >= 26 else "INSUFFICIENT_SCORE_SAMPLE")
        self.assertFalse(ctrl["threshold_relaxed"])
        self.assertEqual(
            [f["target_date"] for f in ctrl["folds"]],
            [f["target_date"] for f in res["strata"]["span_eq_1"]["folds"]],
        )

        # Risk bias summary surfaces weekend vs weekday exception-rate & pinball gaps.
        bias = summarize_span_risk_bias(res)
        self.assertIn(MODEL_GARCH_FHS, bias["models"])
        b95 = bias["models"][MODEL_GARCH_FHS]["0.95"]
        self.assertIn("exception_rate_diff_gt1_minus_eq1", b95)
        self.assertIn("pinball_diff_gt1_minus_eq1", b95)
        self.assertTrue(math.isfinite(b95["exception_rate_diff_gt1_minus_eq1"]))
        # Higher weekend volatility produces higher exceedance rate on span>1 than span=1.
        self.assertGreater(b95["exception_rate_diff_gt1_minus_eq1"], 0.0)

    def test_strict_control_never_relaxes_insufficient_history(self):
        dates, returns, spans = _business_days_with_weekend_vol(530, seed=7)
        res = evaluate_span_stratified(
            dates,
            returns,
            spans,
            min_train=500,
            window=500,
            min_strict_train=500,  # ~400 span=1 rows in 500 business days -> insufficient!
            strict_lookback_calendar_days=1095,
        )
        ctrl = res["strict_span1_only_control"]
        self.assertEqual(ctrl["status"], "INSUFFICIENT_STRICT_CONTROL_HISTORY")
        self.assertEqual(ctrl["matched_origins"], 0)
        self.assertFalse(ctrl["threshold_relaxed"])

    def test_future_perturbation_invariance_for_primary_and_strict_control(self):
        dates, returns, spans = _business_days_with_weekend_vol(550, seed=99)
        base = evaluate_span_stratified(
            dates,
            returns,
            spans,
            min_train=500,
            window=500,
            min_strict_train=350,
            strict_lookback_calendar_days=1095,
        )
        pert_returns = list(returns)
        for i in range(540, 550):
            pert_returns[i] = 0.25 if i % 2 == 0 else -0.25
        pert = evaluate_span_stratified(
            dates,
            pert_returns,
            spans,
            min_train=500,
            window=500,
            min_strict_train=350,
            strict_lookback_calendar_days=1095,
        )
        # All folds targeting before index 540 must be bit-for-bit identical.
        cutoff_date = dates[539]
        base_prim = [f for f in base["strata"]["all"]["folds"] if f["target_date"] <= cutoff_date]
        pert_prim = [f for f in pert["strata"]["all"]["folds"] if f["target_date"] <= cutoff_date]
        self.assertEqual(base_prim, pert_prim)

        base_ctrl = [f for f in base["strict_span1_only_control"]["folds"] if f["target_date"] <= cutoff_date]
        pert_ctrl = [f for f in pert["strict_span1_only_control"]["folds"] if f["target_date"] <= cutoff_date]
        self.assertEqual(base_ctrl, pert_ctrl)

    def test_rejects_lying_span_mismatch_bool_zero_and_length_mismatch(self):
        dates, returns, spans = _business_days_with_weekend_vol(520, seed=5)
        # Lying span (claim Fri->Mon is span=1)
        bad_idx = next(i for i in range(1, len(spans)) if spans[i] == 3)
        bad_spans = list(spans)
        bad_spans[bad_idx] = 1
        with self.assertRaises(ValueError):
            evaluate_span_stratified(dates, returns, bad_spans, min_train=500, window=500)

        # Bool or zero span rejected
        for bad_val in (0, -1, True):
            s2 = list(spans)
            s2[0] = bad_val
            with self.subTest(bad_val=bad_val), self.assertRaises(ValueError):
                evaluate_span_stratified(dates, returns, s2, min_train=500, window=500)

        # Length mismatch rejected
        with self.assertRaises(ValueError):
            evaluate_span_stratified(dates, returns, spans[:-1], min_train=500, window=500)


if __name__ == "__main__":
    unittest.main()
