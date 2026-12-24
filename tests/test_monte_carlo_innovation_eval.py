"""Synthetic tests for offline OFAT innovation walk-forward evaluation & schema checks."""
import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import monte_carlo_innovation_diagnostics as diag  # noqa: E402
import monte_carlo_innovation_eval as ev  # noqa: E402


def _make_daily_weekday_series(n=220, seed=3101):
    rng = np.random.default_rng(seed)
    dates = []
    spans = []
    curr = date(2025, 1, 2)
    prev = None
    while len(dates) < n:
        if curr.weekday() < 5:
            dates.append(curr.isoformat())
            spans.append(1 if prev is None else (curr - prev).days)
            prev = curr
        curr += timedelta(days=1)
    u = rng.uniform(1e-6, 1.0 - 1e-6, size=n)
    z = diag.candidate_ppf("SKEWED_T", u, {"nu": 5.5, "lam": -0.25})
    h = np.empty(n)
    r = np.empty(n)
    h[0] = 0.00018
    for i in range(n):
        scale = math.sqrt(float(spans[i]))
        r[i] = 0.0002 + math.sqrt(h[i]) * scale * z[i]
        if i + 1 < n:
            h[i + 1] = 0.00001 + 0.09 * ((r[i] - 0.0002) ** 2) + 0.86 * h[i]
    return dates, r.tolist(), spans


def _make_weekly_series(n=125, seed=3102):
    rng = np.random.default_rng(seed)
    start = date(2024, 1, 6)
    dates = [(start + timedelta(days=7 * i)).isoformat() for i in range(n)]
    cov = np.array([[1.0, 0.65], [0.65, 1.0]])
    chol = np.linalg.cholesky(cov)
    z = rng.normal(size=(n, 2)) @ chol.T
    sig = np.full((n, 2), 0.022)
    r = np.empty((n, 2))
    for i in range(n):
        r[i] = 0.001 + sig[i] * z[i]
        if i + 1 < n:
            sig[i + 1] = np.sqrt(0.00004 + 0.09 * (r[i] ** 2) + 0.83 * (sig[i] ** 2))
    return dates, np.clip(r, -0.5, 0.5), [0.55, 0.35]


class DailyOfatWalkForwardEvalTests(unittest.TestCase):
    def test_daily_ofat_walkforward_schema_valid_and_span_stratified(self):
        dates, returns, spans = _make_daily_weekday_series(n=290, seed=3201)
        models = ("GARCH11_NORMAL", "GARCH11_T", "GARCH11_SKEWT", "GARCH11_GED", "GARCH11_FHS", "GARCH11_EVT")
        res = ev.run_daily_ofat_walkforward(
            dates,
            returns,
            calendar_span_days=spans,
            min_train=250,
            window=250,
            models=models,
            research_innovation_candidates=True,
        )
        # Must validate against proposed JSON Schema
        ev.validate_walkforward_payload(res)
        self.assertTrue(res["research_only"])
        self.assertFalse(res["execution_permission"])
        self.assertFalse(res["promotion_authorized"])
        self.assertFalse(res["winner_selected"])
        self.assertEqual(res["loss_convention"], "POSITIVE_FRACTIONAL_LOSS")
        self.assertEqual(res["comparator_axis"], "INNOVATION_DISTRIBUTION_ONLY")
        self.assertEqual(res["planned_origins"], 40)
        self.assertEqual(res["matched_origins"], 40)
        # Span-stratified strata present and non-contiguous strata forbid Markov independence
        for key in ("all", "span_eq_1", "span_gt_1"):
            self.assertIn(key, res["strata"])
        for key in ("span_eq_1", "span_gt_1"):
            self.assertFalse(res["strata"][key]["contiguous"])
            for m in models:
                ind_status = res["strata"][key]["models"][m]["levels"]["0.95"]["independence_status"]
                self.assertEqual(ind_status, "NOT_APPLICABLE_NON_CONTIGUOUS_STRATUM")
        # MCS must be BLOCKED when n < 100
        self.assertTrue(all(x["status"] == "BLOCKED" for x in res["mcs"]))

        # Short window (140 obs - 26 burn = 114 residuals -> ~11 exceedances < 20) must fail closed on GPD
        short_res = ev.run_daily_ofat_walkforward(
            dates[:150],
            returns[:150],
            calendar_span_days=spans[:150],
            min_train=140,
            window=140,
            models=("GARCH11_NORMAL", "GARCH11_EVT"),
            research_innovation_candidates=True,
        )
        ev.validate_walkforward_payload(short_res)
        self.assertEqual(short_res["per_model_completion"]["GARCH11_EVT"]["valid"], 0)
        self.assertIn("INSUFFICIENT_GPD_EXCEEDANCES", short_res["per_model_completion"]["GARCH11_EVT"]["failure_reasons"])

    def test_future_perturbation_invariance_proves_zero_lookahead(self):
        dates, returns, spans = _make_daily_weekday_series(n=155, seed=3202)
        models = ("GARCH11_NORMAL", "GARCH11_T", "GARCH11_SKEWT", "GARCH11_GED", "GARCH11_FHS")
        base = ev.run_daily_ofat_walkforward(
            dates,
            returns,
            calendar_span_days=spans,
            min_train=140,
            window=140,
            models=models,
            research_innovation_candidates=True,
            include_folds=True,
        )
        # Perturb returns strictly after fold index 5 (target index > 145)
        mutated = list(returns)
        for i in range(146, len(mutated)):
            mutated[i] = -0.35 if i % 2 == 0 else 0.25
        alt = ev.run_daily_ofat_walkforward(
            dates,
            mutated,
            calendar_span_days=spans,
            min_train=140,
            window=140,
            models=models,
            research_innovation_candidates=True,
            include_folds=True,
        )
        # First 6 folds (origins 139..144, targets 140..145) must have bit-for-bit identical forecasts
        for idx in range(6):
            self.assertEqual(base["folds"][idx]["forecasts"], alt["folds"][idx]["forecasts"])
            self.assertEqual(base["folds"][idx]["realized_loss"], alt["folds"][idx]["realized_loss"])

    def test_fz0_withheld_across_all_models_when_any_es_nonpositive(self):
        # Directly test matched scoring boundary when one model has nonpositive ES
        folds = [
            {
                "origin_date": "2026-01-02",
                "target_date": "2026-01-03",
                "realized_loss": 0.01,
                "forecasts": {
                    "GARCH11_NORMAL": {
                        "0.95": {"var_loss": -0.005, "es_loss": -0.001, "expected_tail_count": None},
                        "0.975": {"var_loss": 0.01, "es_loss": 0.02, "expected_tail_count": None},
                        "0.99": {"var_loss": 0.02, "es_loss": 0.03, "expected_tail_count": None},
                    },
                    "GARCH11_T": {
                        "0.95": {"var_loss": 0.01, "es_loss": 0.02, "expected_tail_count": None},
                        "0.975": {"var_loss": 0.015, "es_loss": 0.025, "expected_tail_count": None},
                        "0.99": {"var_loss": 0.025, "es_loss": 0.035, "expected_tail_count": None},
                    },
                },
                "failures": {},
            }
        ]
        summary = ev.summarize_ofat_folds(folds, ("GARCH11_NORMAL", "GARCH11_T"), contiguous=True)
        for m in ("GARCH11_NORMAL", "GARCH11_T"):
            # Level 0.95 has nonpositive ES in GARCH11_NORMAL -> withheld for BOTH models
            self.assertFalse(summary["models"][m]["levels"]["0.95"]["fz0_domain_valid"])
            self.assertIsNone(summary["models"][m]["levels"]["0.95"]["matched_fz0"])
            self.assertIsNotNone(summary["models"][m]["levels"]["0.95"]["matched_pinball"])
            # Level 0.99 has positive ES in both -> valid
            self.assertTrue(summary["models"][m]["levels"]["0.99"]["fz0_domain_valid"])
            self.assertIsNotNone(summary["models"][m]["levels"]["0.99"]["matched_fz0"])


class WeeklyOfatWalkForwardAndDiagnosticsSchemaTests(unittest.TestCase):
    def test_weekly_ofat_walkforward_schema_valid_and_deterministic(self):
        dates, r, w = _make_weekly_series(n=112, seed=3301)
        models = ("GARCH_CONSTRAINED_NORMAL", "GARCH_CONSTRAINED_T_COPULA_GAUSS", "GARCH_CONSTRAINED_FHS_BLOCK")
        res1 = ev.run_weekly_ofat_walkforward(
            dates,
            r,
            w,
            train_weeks=104,
            horizon_weeks=1,
            models=models,
            n_sims=1500,
            base_seed=25100,
            research_innovation_candidates=True,
        )
        res2 = ev.run_weekly_ofat_walkforward(
            dates,
            r,
            w,
            train_weeks=104,
            horizon_weeks=1,
            models=models,
            n_sims=1500,
            base_seed=25100,
            research_innovation_candidates=True,
        )
        self.assertEqual(res1, res2)
        ev.validate_walkforward_payload(res1)
        self.assertEqual(res1["frequency"], "weekly")
        self.assertEqual(res1["planned_origins"], 8)
        self.assertEqual(res1["status"], "INCONCLUSIVE")  # 8 origins < MIN_SCORE_N=26

    def test_diagnostics_schema_validator_accepts_valid_and_rejects_promotion_flag(self):
        rng = np.random.default_rng(3302)
        z = rng.normal(size=200)
        payload = diag.diagnose_innovations(
            z,
            as_of="2026-12-22",
            train_start="2025-01-01",
            train_end="2026-12-22",
            n_raw=226,
            source_identity={
                "series_id": "SYNTH_TEST",
                "frequency": "daily",
                "currency": "TWD",
                "return_basis": "ADJUSTED_TOTAL_RETURN_PROXY",
                "pit_certified": False,
            },
            conditional_spec={
                "mean_model": "SAMPLE_MEAN",
                "variance_model": "GARCH11_QML_VT",
                "burn_in": 26,
                "variance_params": {"alpha": 0.08, "beta": 0.88},
            },
        )
        ev.validate_diagnostics_payload(payload)
        bad = dict(payload, promotion_authorized=True)
        with self.assertRaises(Exception):
            ev.validate_diagnostics_payload(bad)


if __name__ == "__main__":
    unittest.main()
