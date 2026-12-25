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


class InnovationCliAndPrivateBundleTests(unittest.TestCase):
    def test_daily_cli_writes_0600_schema_valid_json_and_refuses_overwrite(self):
        import csv
        import io
        import json
        import os
        import stat
        import tempfile
        from contextlib import redirect_stdout

        dates, returns, spans = _make_daily_weekday_series(n=180, seed=3401)
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "daily.csv"
            out_path = Path(tmp) / "daily_out.json"
            with csv_path.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["date", "return", "calendar_span_days"])
                for d, r, s in zip(dates, returns, spans):
                    w.writerow([d, f"{r:.10f}", s])

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = ev.main([
                    "--mode", "daily",
                    "--csv", str(csv_path),
                    "--output", str(out_path),
                    "--min-train", "140",
                    "--window", "140",
                    "--models", "GARCH11_NORMAL", "GARCH11_T", "GARCH11_FHS",
                ])
            self.assertEqual(rc, 0)
            self.assertIn("MC_INNOVATION_EVAL_COMPLETE mode=daily", buf.getvalue())
            # Must not leak raw CSV values or dates to stdout
            self.assertNotIn(dates[0], buf.getvalue())
            mode = stat.S_IMODE(os.stat(out_path).st_mode)
            self.assertEqual(mode, 0o600)

            report = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertTrue(report["research_only"])
            self.assertFalse(report["execution_permission"])
            ev.validate_diagnostics_payload(report["diagnostics"])
            ev.validate_walkforward_payload(report["walkforward"])
            self.assertEqual(report["walkforward"]["planned_origins"], 40)

            # Exclusive create must refuse to overwrite an existing file
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = ev.main([
                    "--mode", "daily",
                    "--csv", str(csv_path),
                    "--output", str(out_path),
                    "--min-train", "140",
                    "--window", "140",
                    "--models", "GARCH11_NORMAL", "GARCH11_T",
                ])
            self.assertEqual(rc2, 1)
            self.assertEqual(buf2.getvalue().strip(), "MC_INNOVATION_EVAL_FAILED reason=OUTPUT_WRITE_FAILED")

    def test_weekly_cli_writes_0600_schema_valid_json(self):
        import csv
        import io
        import json
        import os
        import stat
        import tempfile
        from contextlib import redirect_stdout

        dates, mat, weights = _make_weekly_series(n=112, seed=3402)
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "weekly.csv"
            out_path = Path(tmp) / "weekly_out.json"
            with csv_path.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["date", "SYNTH_A", "SYNTH_B"])
                for d, row in zip(dates, mat):
                    w.writerow([d, f"{row[0]:.10f}", f"{row[1]:.10f}"])

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = ev.main([
                    "--mode", "weekly",
                    "--csv", str(csv_path),
                    "--weights", json.dumps({"SYNTH_A": weights[0], "SYNTH_B": weights[1]}),
                    "--output", str(out_path),
                    "--horizon", "1",
                    "--n-sims", "1500",
                    "--seed", "25100",
                    "--models", "GARCH_CONSTRAINED_NORMAL", "GARCH_CONSTRAINED_T_COPULA_GAUSS", "GARCH_CONSTRAINED_FHS_BLOCK",
                ])
            self.assertEqual(rc, 0)
            self.assertIn("MC_INNOVATION_EVAL_COMPLETE mode=weekly", buf.getvalue())
            self.assertNotIn("SYNTH_A", buf.getvalue())
            self.assertEqual(stat.S_IMODE(os.stat(out_path).st_mode), 0o600)

            report = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertTrue(report["research_only"])
            self.assertFalse(report["execution_permission"])
            self.assertEqual(set(report["asset_diagnostics"]), {"SYNTH_A", "SYNTH_B"})
            for aid in ("SYNTH_A", "SYNTH_B"):
                ev.validate_diagnostics_payload(report["asset_diagnostics"][aid])
            ev.validate_walkforward_payload(report["walkforward"])
            self.assertEqual(report["walkforward"]["planned_origins"], 8)

    def test_private_panel_bundle_handles_sufficient_and_short_cohort(self):
        dates, r, w = _make_weekly_series(n=112, seed=3403)
        assets = [
            {"asset_id": "asset:A:TWD", "ticker": "A", "kind": "asset", "identity_status": "VERIFIED_PROVIDER_ID", "currency": "TWD"},
            {"asset_id": "asset:B:TWD", "ticker": "B", "kind": "asset", "identity_status": "VERIFIED_PROVIDER_ID", "currency": "TWD"},
        ]
        holdings = [
            {"ticker": "A", "currency": "TWD", "bucket": "taiwan_equity", "weight": w[0], "market_value_twd": w[0] * 100.0},
            {"ticker": "B", "currency": "TWD", "bucket": "taiwan_equity", "weight": w[1], "market_value_twd": w[1] * 100.0},
        ]
        panel = {
            "timestamps": dates,
            "observed_at": "2026-12-23T00:00:00Z",
            "assets": assets,
            "columns": ["asset_id", "timestamp", "twd_total_return_proxy"],
            "rows": [[a["asset_id"], d, float(r[i, j])] for i, d in enumerate(dates) for j, a in enumerate(assets)],
        }
        inputs = (dates, r, w, holdings, assets, {"as_of": dates[-1]})
        bundle = ev.build_private_panel_innovation_report(
            panel,
            inputs,
            n_sims=1000,
            cap=4,
            horizons=(1,),
        )
        self.assertTrue(bundle["research_only"])
        self.assertFalse(bundle["execution_permission"])
        self.assertFalse(bundle["promotion_authorized"])
        self.assertFalse(bundle["winner_selected"])
        self.assertIn("asset:A:TWD", bundle["asset_diagnostics"])
        self.assertIn("asset:B:TWD", bundle["asset_diagnostics"])
        self.assertEqual(bundle["asset_diagnostics_status"], "PARTIAL_RESEARCH")
        for aid, d_payload in bundle["asset_diagnostics"].items():
            ev.validate_diagnostics_payload(d_payload)
        ev.validate_walkforward_payload(bundle["walkforward"]["1"])

        # Short cohort (<104 weeks) must return BLOCKED without fabricating forecasts
        short_panel = {
            **panel,
            "timestamps": dates[-70:],
            "rows": [row for row in panel["rows"] if row[1] in dates[-70:]],
        }
        short_inputs = (dates[-70:], r[-70:], w, holdings, assets, {"as_of": dates[-1]})
        blocked = ev.build_private_panel_innovation_report(short_panel, short_inputs, n_sims=1000, cap=4, horizons=(1,))
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["reason"], "INSUFFICIENT_COHORT_HISTORY")

    def test_weekly_asset_diagnostics_status_rollup(self):
        from unittest import mock

        dates, r, w = _make_weekly_series(n=112, seed=3404)
        ids = ["asset:A:TWD", "asset:B:TWD"]
        cases = [
            (("RESEARCH_ONLY", "RESEARCH_ONLY"), "RESEARCH_ONLY"),
            (("RESEARCH_ONLY", "PARTIAL_RESEARCH"), "PARTIAL_RESEARCH"),
            (("PARTIAL_RESEARCH", "PARTIAL_RESEARCH"), "PARTIAL_RESEARCH"),
            (("PARTIAL_RESEARCH", "BLOCKED"), "PARTIAL_RESEARCH"),
            (("BLOCKED", "BLOCKED"), "BLOCKED"),
        ]
        for asset_statuses, expected in cases:
            with self.subTest(asset_statuses=asset_statuses):
                fake_payloads = [{"status": s} for s in asset_statuses]
                with mock.patch.object(ev.diag, "diagnose_innovations", side_effect=fake_payloads), \
                        mock.patch.object(ev, "validate_diagnostics_payload"):
                    _, status, reason = ev._build_weekly_asset_diagnostics(dates, r, w, ids)
                self.assertEqual(status, expected)
                self.assertIsNone(reason)


if __name__ == "__main__":
    unittest.main()
