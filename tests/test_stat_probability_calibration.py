"""Offline deterministic tests for scripts/stat_probability_calibration.py (calibration.v1)."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TOL = 1e-9


def _canon_hash(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")
    ).hexdigest()


def _universe_hash(universe_id: str, protocol_hash: str, frozen_at_utc: str, event_ids, models) -> str:
    return _canon_hash({
        "contract": "forecast.v1",
        "universe_id": universe_id,
        "protocol_hash": protocol_hash,
        "frozen_at": frozen_at_utc,
        "event_ids": sorted(event_ids),
        "expected_model_versions": sorted(models),
    })


def _make_sample_forecast_v1(
    *,
    protocol_hash: str = "a" * 64,
    currency: str = "TWD",
    horizon: str = "5TD",
    universe_id: str = "UNIV_SYN_CAL_1",
    event_ids=None,
    models=None,
    frozen_at: str = "2026-12-01T13:30:00+08:00",
    frozen_at_utc: str = "2026-12-01T05:30:00Z",
    cutoff: str = "2026-12-01T14:00:00+08:00",
    target_at: str = "2026-12-08T14:00:00+08:00",
    observed_at: str = "2026-12-08T15:00:00+08:00",
):
    event_ids = list(event_ids or ["EVT_1", "EVT_2", "EVT_3", "EVT_4"])
    models = list(models or ["MODEL_A", "MODEL_B"])
    uh = _universe_hash(universe_id, protocol_hash, frozen_at_utc, event_ids, models)
    records = [{
        "contract": "forecast.v1",
        "record_type": "UNIVERSE",
        "universe_id": universe_id,
        "protocol_hash": protocol_hash,
        "frozen_at": frozen_at,
        "event_ids": event_ids,
        "expected_model_versions": models,
        "universe_hash": uh,
    }]
    for i, eid in enumerate(event_ids, start=1):
        records.append({
            "contract": "forecast.v1",
            "record_type": "EVENT",
            "event_id": eid,
            "universe_id": universe_id,
            "asset_id": f"SYN_{i}",
            "event_definition": {
                "asset_id": f"SYN_{i}",
                "metric": "total_return_index",
                "rule": "TOTAL_RETURN_GT_ZERO",
            },
            "currency": currency,
            "calendar": "SYN_TRADING",
            "cutoff": cutoff,
            "horizon": horizon,
            "target_at": target_at,
            "source_id": "SYN_FEED_V1",
            "protocol_hash": protocol_hash,
        })
    return records


def _add_fc(records, fid, eid, model, status, p, *, avail="2026-12-01T05:35:00Z", issued="2026-12-01T05:40:00Z", reason="OK"):
    records.append({
        "contract": "forecast.v1",
        "record_type": "FORECAST",
        "forecast_id": fid,
        "event_id": eid,
        "model_version": model,
        "input_hash": "b" * 64,
        "available_at": avail,
        "issued_at": issued,
        "status": status,
        "p": p,
        "reason_code": reason,
    })


def _add_outcome(records, eid, resolution, y, *, observed_at="2026-12-08T15:00:00+08:00", version=1, reason="SETTLED", base_index=100.0, target_index=None, supersedes=None, revision_reason=None):
    if resolution == "RESOLVED" and target_index is None:
        target_index = 105.0 if y == 1 else 100.0
    rec = {
        "contract": "forecast.v1",
        "record_type": "OUTCOME",
        "event_id": eid,
        "outcome_version": version,
        "observed_at": observed_at,
        "source_hash": "c" * 64,
        "resolution": resolution,
        "y": y,
        "reason_code": reason,
        "base_index": base_index,
        "target_index": target_index,
    }
    if supersedes is not None:
        rec["supersedes"] = supersedes
    if revision_reason is not None:
        rec["revision_reason"] = revision_reason
    records.append(rec)


def _add_decision(records, did, fid, action, *, decided_at="2026-12-01T05:50:00Z", policy="POL_1", reason="POLICY_RULE"):
    records.append({
        "contract": "forecast.v1",
        "record_type": "DECISION",
        "decision_id": did,
        "forecast_id": fid,
        "policy_version": policy,
        "action": action,
        "reason_code": reason,
        "decided_at": decided_at,
        "cost_model": "COST_ZERO_V1",
        "benchmark_id": "BMK_CASH",
    })


class TestStatProbabilityCalibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import stat_probability_calibration as mod
        cls.mod = mod

    def test_spec_synthetic_example_exact_metrics(self):
        # Spec: p=[0.7, 0.7], y=[1, 0], fixed baseline 0.5
        # => BS=0.29, display=25-100*0.29=-4.0, BSS=-0.16, Log Loss≈0.7803238741
        res = self.mod.score_binary_predictions([0.7, 0.7], [1, 0], reference_probability=0.5)
        self.assertEqual(res["status"], "DESCRIPTIVE_COMPLETE")
        self.assertEqual(res["n"], 2)
        self.assertAlmostEqual(res["brier"]["value"], 0.29, delta=TOL)
        self.assertEqual(res["brier"]["status"], "DEFINED")
        self.assertAlmostEqual(res["display_score"]["value"], -4.0, delta=TOL)
        self.assertAlmostEqual(res["bss"]["value"], -0.16, delta=TOL)
        self.assertEqual(res["bss"]["status"], "DEFINED")
        self.assertAlmostEqual(res["bss"]["reference_brier"], 0.25, delta=TOL)
        expected_ll = (-math.log(0.7) - math.log(0.3)) / 2.0
        self.assertAlmostEqual(expected_ll, 0.7803238741, delta=1e-9)
        self.assertAlmostEqual(res["log_loss"]["value"], expected_ll, delta=TOL)
        self.assertEqual(res["log_loss"]["status"], "DEFINED")
        self.assertEqual(res["log_loss"]["infinite_error_count"], 0)
        self.assertFalse(res["bss_is_value_of_information"])
        self.assertFalse(res["ranking_permission"])
        self.assertTrue(res["research_only"])

    def test_certain_probabilities_exact_zero_and_infinite_log_loss(self):
        # Perfect certain predictions: log loss = 0.0, Brier = 0.0
        ok = self.mod.score_binary_predictions([0.0, 1.0], [0, 1], reference_probability=0.5)
        self.assertAlmostEqual(ok["brier"]["value"], 0.0, delta=TOL)
        self.assertAlmostEqual(ok["display_score"]["value"], 25.0, delta=TOL)
        self.assertAlmostEqual(ok["bss"]["value"], 1.0, delta=TOL)
        self.assertAlmostEqual(ok["log_loss"]["value"], 0.0, delta=TOL)
        self.assertEqual(ok["log_loss"]["status"], "DEFINED")
        self.assertEqual(ok["log_loss"]["infinite_error_count"], 0)

        # Certain wrong predictions: JSON null + INFINITE + exact error count (no clipping!)
        bad = self.mod.score_binary_predictions([0.0, 1.0], [1, 0], reference_probability=0.5)
        self.assertAlmostEqual(bad["brier"]["value"], 1.0, delta=TOL)
        self.assertIsNone(bad["log_loss"]["value"])
        self.assertEqual(bad["log_loss"]["status"], "INFINITE")
        self.assertEqual(bad["log_loss"]["infinite_error_count"], 2)
        rendered = json.dumps(bad, allow_nan=False)
        self.assertIn('"value": null', rendered)

        # Partial certain wrong: still INFINITE with count 1
        mixed = self.mod.score_binary_predictions([0.0, 0.7], [1, 1], reference_probability=0.5)
        self.assertAlmostEqual(mixed["brier"]["value"], (1.0 + 0.09) / 2.0, delta=TOL)
        self.assertIsNone(mixed["log_loss"]["value"])
        self.assertEqual(mixed["log_loss"]["status"], "INFINITE")
        self.assertEqual(mixed["log_loss"]["infinite_error_count"], 1)

    def test_bss_undefined_when_reference_brier_zero_or_empty(self):
        zero_ref = self.mod.score_binary_predictions([0.0, 1.0], [0, 1], reference_probability=[0.0, 1.0])
        self.assertIsNone(zero_ref["bss"]["value"])
        self.assertEqual(zero_ref["bss"]["status"], "UNDEFINED")
        self.assertEqual(zero_ref["bss"]["reason"], "ZERO_REFERENCE_BRIER")

        empty = self.mod.score_binary_predictions([], [], reference_probability=0.5)
        self.assertEqual(empty["status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(empty["n"], 0)
        self.assertIsNone(empty["brier"]["value"])
        self.assertEqual(empty["brier"]["status"], "UNDEFINED")
        self.assertIsNone(empty["bss"]["value"])
        self.assertEqual(empty["bss"]["status"], "UNDEFINED")
        self.assertEqual(empty["bss"]["reason"], "NO_SCORABLE_EVENTS")
        self.assertIsNone(empty["log_loss"]["value"])
        self.assertEqual(empty["log_loss"]["status"], "UNDEFINED")

    def test_rejects_nan_inf_bool_out_of_range_and_duplicate_keys(self):
        for bad_p in (float("nan"), float("inf"), float("-inf"), True, False, -0.01, 1.01, "0.7", None):
            with self.assertRaises(ValueError):
                self.mod.score_binary_predictions([bad_p], [1], reference_probability=0.5)

        for bad_y in (True, False, 0.5, 2, -1, "1", None):
            with self.assertRaises(ValueError):
                self.mod.score_binary_predictions([0.5], [bad_y], reference_probability=0.5)

        for bad_ref in (float("nan"), True, False, -0.1, 1.1, None):
            with self.assertRaises(ValueError):
                self.mod.score_binary_predictions([0.5], [1], reference_probability=bad_ref)

        with self.assertRaises(ValueError):
            self.mod.score_binary_predictions([0.5, 0.6], [1], reference_probability=0.5)

        with self.assertRaisesRegex(ValueError, "DUPLICATE_JSON_KEY"):
            self.mod.loads_strict_json('{"p": 0.5, "p": 0.7}')

        with self.assertRaisesRegex(ValueError, "NON_STANDARD_JSON_CONSTANT"):
            self.mod.loads_strict_json('{"p": NaN}')

        with self.assertRaisesRegex(ValueError, "NON_STANDARD_JSON_CONSTANT"):
            self.mod.loads_strict_json('{"p": Infinity}')

        with tempfile.TemporaryDirectory() as tmp:
            bad_jsonl = Path(tmp) / "dup.jsonl"
            bad_jsonl.write_text('{"a": 1, "a": 2}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "DUPLICATE_JSON_KEY"):
                self.mod.load_strict_jsonl(bad_jsonl)

    def test_reliability_bins_ece_and_binned_brier_not_exact_raw(self):
        # Test exact decimal bin edges: 0.0 -> bin 0, 0.1 -> bin 1, 0.3 -> bin 3, 0.9 & 1.0 -> bin 9
        # Put two distinct probs inside bin 1: 0.11 and 0.19 with y=[0, 1]
        probs = [0.0, 0.11, 0.19, 0.3, 0.9, 1.0]
        ys = [0, 0, 1, 0, 1, 1]
        res = self.mod.score_binary_predictions(probs, ys, reference_probability=0.5)
        rel = res["reliability"]
        bins = rel["bins"]
        self.assertEqual(len(bins), 10)
        # Check half-open intervals [a, b) and closed last bin [0.9, 1.0]
        for idx, b in enumerate(bins):
            self.assertEqual(b["bin_index"], idx)
            self.assertTrue(b["lower_inclusive"])
            self.assertEqual(b["upper_inclusive"], idx == 9)
            self.assertAlmostEqual(b["lower"], idx / 10.0, delta=TOL)
            self.assertAlmostEqual(b["upper"], (idx + 1) / 10.0, delta=TOL)

        # Empty bins must NOT be imputed with 0
        for empty_idx in (2, 4, 5, 6, 7, 8):
            self.assertEqual(bins[empty_idx]["n"], 0)
            self.assertIsNone(bins[empty_idx]["mean_p"])
            self.assertIsNone(bins[empty_idx]["observed_rate"])
            self.assertIsNone(bins[empty_idx]["gap"])
            self.assertIsNone(bins[empty_idx]["abs_gap"])

        # Populated bins
        self.assertEqual(bins[0]["n"], 1)
        self.assertAlmostEqual(bins[0]["gap"], 0.0, delta=TOL)
        self.assertEqual(bins[1]["n"], 2)
        self.assertAlmostEqual(bins[1]["mean_p"], 0.15, delta=TOL)
        self.assertAlmostEqual(bins[1]["observed_rate"], 0.5, delta=TOL)
        self.assertAlmostEqual(bins[1]["gap"], -0.35, delta=TOL)
        self.assertEqual(bins[3]["n"], 1)
        self.assertAlmostEqual(bins[3]["mean_p"], 0.3, delta=TOL)
        self.assertAlmostEqual(bins[3]["gap"], 0.3, delta=TOL)
        self.assertEqual(bins[9]["n"], 2)
        self.assertAlmostEqual(bins[9]["mean_p"], 0.95, delta=TOL)
        self.assertAlmostEqual(bins[9]["observed_rate"], 1.0, delta=TOL)
        self.assertAlmostEqual(bins[9]["gap"], -0.05, delta=TOL)

        # Hand ECE = (1*0 + 2*0.35 + 1*0.3 + 2*0.05) / 6 = 1.1 / 6
        self.assertAlmostEqual(rel["ece"]["value"], 1.1 / 6.0, delta=TOL)

        # Binned Brier decomposition MUST be marked non-exact when raw p varies inside bins
        bb = rel["binned_brier"]
        self.assertEqual(bb["basis"], "BINNED_MEAN_SCORE_NOT_EXACT_RAW_DECOMPOSITION")
        self.assertFalse(bb["exact_raw_decomposition"])
        expected_raw = res["brier"]["value"]
        reconstructed = bb["binned_reliability"] - bb["binned_resolution"] + bb["binned_uncertainty"]
        self.assertAlmostEqual(bb["binned_brier_score"], reconstructed, delta=TOL)
        self.assertAlmostEqual(bb["raw_brier"], expected_raw, delta=TOL)
        self.assertAlmostEqual(bb["within_bin_difference"], expected_raw - bb["binned_brier_score"], delta=TOL)
        self.assertNotAlmostEqual(bb["binned_brier_score"], expected_raw, delta=1e-6)

    def test_calibration_slope_estimable_and_not_estimable(self):
        # Constant predictions
        c = self.mod.estimate_calibration_slope([0.6, 0.6, 0.6, 0.6], [0, 1, 0, 1])
        self.assertEqual(c["status"], "NOT_ESTIMABLE")
        self.assertEqual(c["reason"], "CONSTANT_PREDICTIONS")

        # All same outcome
        same_y = self.mod.estimate_calibration_slope([0.2, 0.8], [1, 1])
        self.assertEqual(same_y["status"], "NOT_ESTIMABLE")
        self.assertEqual(same_y["reason"], "ALL_SAME_OUTCOME")

        # Boundary probabilities (0 or 1 -> infinite logit)
        bnd = self.mod.estimate_calibration_slope([0.0, 0.5, 1.0], [0, 1, 1])
        self.assertEqual(bnd["status"], "NOT_ESTIMABLE")
        self.assertEqual(bnd["reason"], "BOUNDARY_PROBABILITY_INFINITE_LOGIT")

        # Complete separation
        sep = self.mod.estimate_calibration_slope([0.2, 0.3, 0.7, 0.8], [0, 0, 1, 1])
        self.assertEqual(sep["status"], "NOT_ESTIMABLE")
        self.assertEqual(sep["reason"], "SEPARATION_DETECTED")

        # Symmetric well-calibrated non-separated data:
        # at p=0.2 empirical=1/3, at p=0.8 empirical=2/3 -> exact slope = ln(2)/ln(4) = 0.5, intercept = 0.0
        est = self.mod.estimate_calibration_slope(
            [0.2, 0.2, 0.2, 0.8, 0.8, 0.8],
            [0, 0, 1, 0, 1, 1],
        )
        self.assertEqual(est["status"], "ESTIMATED")
        self.assertAlmostEqual(est["intercept"], 0.0, delta=1e-7)
        self.assertAlmostEqual(est["slope"], 0.5, delta=1e-7)

    def test_historical_pre_cutoff_baseline_and_leakage_rejection(self):
        hist = [
            {"event_id": "H1", "resolution": "RESOLVED", "y": 1, "observed_at": "2026-11-20T08:00:00Z"},
            {"event_id": "H2", "resolution": "RESOLVED", "y": 0, "observed_at": "2026-11-21T08:00:00Z"},
            {"event_id": "H3", "resolution": "RESOLVED", "y": 1, "observed_at": "2026-11-22T08:00:00Z"},
            {"event_id": "H4", "resolution": "UNRESOLVED", "y": None, "observed_at": "2026-11-23T08:00:00Z"},
        ]
        b = self.mod.compute_historical_baseline(
            hist,
            cutoff="2026-12-01T06:00:00Z",
            as_of="2026-12-08T08:00:00Z",
        )
        self.assertEqual(b["status"], "DEFINED")
        self.assertEqual(b["method"], "HISTORICAL_PRE_CUTOFF")
        self.assertEqual(b["resolved_count"], 3)
        self.assertEqual(b["excluded_non_resolved_count"], 1)
        self.assertAlmostEqual(b["p_ref"], 2.0 / 3.0, delta=TOL)

        # Outcome observed at or after cutoff -> leakage!
        leak = hist + [{"event_id": "H5", "resolution": "RESOLVED", "y": 0, "observed_at": "2026-12-01T06:00:00Z"}]
        with self.assertRaisesRegex(ValueError, "BASELINE_POST_CUTOFF_LEAKAGE"):
            self.mod.compute_historical_baseline(
                leak,
                cutoff="2026-12-01T06:00:00Z",
                as_of="2026-12-08T08:00:00Z",
            )

        # Future baseline observation > as_of -> rejected
        future = [{"event_id": "H6", "resolution": "RESOLVED", "y": 0, "observed_at": "2026-12-09T08:00:00Z"}]
        with self.assertRaisesRegex(ValueError, "FUTURE_DATA"):
            self.mod.compute_historical_baseline(
                future,
                cutoff="2026-12-10T06:00:00Z",
                as_of="2026-12-08T08:00:00Z",
            )

        # FULL_SAMPLE baseline explicitly forbidden in evaluate_forecast_v1_calibration
        recs = _make_sample_forecast_v1(event_ids=["EVT_1"], models=["MODEL_A"])
        _add_fc(recs, "F1", "EVT_1", "MODEL_A", "FORECAST", 0.7)
        _add_outcome(recs, "EVT_1", "RESOLVED", 1)
        with self.assertRaisesRegex(ValueError, "FULL_SAMPLE_BASELINE_FORBIDDEN"):
            self.mod.evaluate_forecast_v1_calibration(
                recs,
                as_of="2026-12-08T08:00:00Z",
                baseline_spec={"method": "FULL_SAMPLE"},
            )

    def test_forecast_v1_coverage_intersection_reject_and_abstention(self):
        # 4 events x 2 models:
        # MODEL_A: 2 FORECAST (EVT_1 REJECT keeps p=0.7, EVT_2 INCLUDE p=0.7), 1 ABSTAIN (EVT_3), 1 ERROR (EVT_4)
        #   => expected=4, valid_forecast=2, coverage=0.5 (matches spec example!)
        # MODEL_B: 3 FORECAST (EVT_1 p=0.6, EVT_2 p=0.4, EVT_3 p=0.8), 1 MISSING (EVT_4)
        # Outcomes: EVT_1 y=1 RESOLVED, EVT_2 y=0 RESOLVED, EVT_3 y=1 RESOLVED, EVT_4 UNRESOLVED
        # Cross-model intersection of valid FORECAST & RESOLVED: {EVT_1, EVT_2} only!
        recs = _make_sample_forecast_v1()
        _add_fc(recs, "FA1", "EVT_1", "MODEL_A", "FORECAST", 0.7)
        _add_decision(recs, "DA1", "FA1", "REJECT", reason="CONCENTRATION_LIMIT")
        _add_fc(recs, "FA2", "EVT_2", "MODEL_A", "FORECAST", 0.7)
        _add_decision(recs, "DA2", "FA2", "INCLUDE")
        _add_fc(recs, "FA3", "EVT_3", "MODEL_A", "ABSTAIN", None, reason="LOW_CONFIDENCE")
        _add_fc(recs, "FA4", "EVT_4", "MODEL_A", "ERROR", None, reason="MODEL_TIMEOUT")

        _add_fc(recs, "FB1", "EVT_1", "MODEL_B", "FORECAST", 0.6)
        _add_fc(recs, "FB2", "EVT_2", "MODEL_B", "FORECAST", 0.4)
        _add_fc(recs, "FB3", "EVT_3", "MODEL_B", "FORECAST", 0.8)
        # MODEL_B EVT_4 intentionally omitted => derived MISSING

        _add_outcome(recs, "EVT_1", "RESOLVED", 1)
        _add_outcome(recs, "EVT_2", "RESOLVED", 0)
        _add_outcome(recs, "EVT_3", "RESOLVED", 1)
        _add_outcome(recs, "EVT_4", "UNRESOLVED", None, reason="MISSING_QUOTE")

        report = self.mod.evaluate_forecast_v1_calibration(
            recs,
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
            expected_contract_hash="a" * 64,
        )
        self.assertEqual(report["contract"], "calibration.v1")
        self.assertEqual(report["source_contract"], "forecast.v1")
        self.assertTrue(report["contract_hash_verified"])
        self.assertEqual(len(report["cohorts"]), 1)
        cohort = report["cohorts"][0]

        ma = cohort["models"]["MODEL_A"]
        den_a = ma["denominators"]
        self.assertEqual(den_a["expected_count"], 4)
        self.assertEqual(den_a["valid_forecast_count"], 2)
        self.assertEqual(den_a["resolved_scorable_count"], 2)
        self.assertEqual(den_a["rejected_scorable_count"], 1)
        self.assertEqual(den_a["abstain_count"], 1)
        self.assertEqual(den_a["no_data_count"], 0)
        self.assertEqual(den_a["error_count"], 1)
        self.assertEqual(den_a["missing_count"], 0)
        self.assertEqual(den_a["unresolved_count"], 1)
        self.assertEqual(den_a["pending_count"], 0)
        self.assertAlmostEqual(den_a["coverage_rate"], 0.5, delta=TOL)
        # Spec numbers for MODEL_A on [EVT_1, EVT_2]: p=[0.7,0.7], y=[1,0]
        self.assertAlmostEqual(ma["metrics"]["brier"]["value"], 0.29, delta=TOL)
        self.assertAlmostEqual(ma["metrics"]["bss"]["value"], -0.16, delta=TOL)
        self.assertAlmostEqual(ma["metrics"]["log_loss"]["value"], 0.7803238741, delta=TOL)
        self.assertEqual(ma["abstention_scenario"]["status"], "NOT_EVALUABLE_NO_PRE_SAVED_FALLBACK")
        self.assertTrue(ma["abstention_scenario"]["separated_from_main_sample"])

        mb = cohort["models"]["MODEL_B"]
        den_b = mb["denominators"]
        self.assertEqual(den_b["expected_count"], 4)
        self.assertEqual(den_b["valid_forecast_count"], 3)
        self.assertEqual(den_b["resolved_scorable_count"], 3)
        self.assertEqual(den_b["missing_count"], 1)
        self.assertAlmostEqual(den_b["coverage_rate"], 0.75, delta=TOL)

        # Matched intersection = {EVT_1, EVT_2}
        mc = cohort["matched_comparison"]
        self.assertEqual(mc["matched_event_ids"], ["EVT_1", "EVT_2"])
        self.assertEqual(mc["matched_event_count"], 2)
        self.assertAlmostEqual(mc["models"]["MODEL_A"]["brier"]["value"], 0.29, delta=TOL)
        # MODEL_B on [EVT_1, EVT_2]: p=[0.6, 0.4], y=[1, 0] => ((0.16+0.16)/2)=0.16
        self.assertAlmostEqual(mc["models"]["MODEL_B"]["brier"]["value"], 0.16, delta=TOL)
        # MODEL_B full sample includes EVT_3: (0.16 + 0.16 + 0.04)/3 = 0.12
        self.assertAlmostEqual(mb["metrics"]["brier"]["value"], 0.36 / 3.0, delta=TOL)
        self.assertEqual(mc["excluded_events"]["EVT_3"]["MODEL_A"], "ABSTAIN")
        self.assertEqual(mc["excluded_events"]["EVT_4"]["MODEL_A"], "ERROR")
        self.assertEqual(mc["excluded_events"]["EVT_4"]["MODEL_B"], "MISSING")
        self.assertFalse(mc["ranking_permission"])

        # Pre-saved fallback for MODEL_A EVT_3 (ABSTAIN) stays strictly separated
        fallback = [{
            "event_id": "EVT_3",
            "model_version": "MODEL_A",
            "p": 0.9,
            "saved_at": "2026-12-01T05:45:00Z",
            "pre_saved": True,
        }]
        report_fb = self.mod.evaluate_forecast_v1_calibration(
            recs,
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
            fallback_forecasts=fallback,
        )
        ma_fb = report_fb["cohorts"][0]["models"]["MODEL_A"]
        # Main sample MUST remain untouched!
        self.assertAlmostEqual(ma_fb["metrics"]["brier"]["value"], 0.29, delta=TOL)
        self.assertEqual(ma_fb["denominators"]["valid_forecast_count"], 2)
        scen = ma_fb["abstention_scenario"]
        self.assertEqual(scen["status"], "EVALUATED_SEPARATE_FALLBACK")
        self.assertTrue(scen["separated_from_main_sample"])
        self.assertEqual(scen["substituted_abstain_count"], 1)
        # Combined [0.7, 0.7, 0.9] vs [1, 0, 1] => (0.09 + 0.49 + 0.01)/3 = 0.59/3
        self.assertAlmostEqual(scen["metrics"]["brier"]["value"], 0.59 / 3.0, delta=TOL)

        # Post-cutoff fallback MUST be rejected
        late_fb = [dict(fallback[0], saved_at="2026-12-01T06:00:01Z")]
        with self.assertRaisesRegex(ValueError, "FALLBACK_TIME_INVALID"):
            self.mod.evaluate_forecast_v1_calibration(
                recs,
                as_of="2026-12-08T08:00:00Z",
                baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
                fallback_forecasts=late_fb,
            )

    def test_temporal_contract_and_grouping_guards(self):
        # Future outcome in strict mode MUST be rejected
        recs = _make_sample_forecast_v1(event_ids=["EVT_1"], models=["MODEL_A"])
        _add_fc(recs, "F1", "EVT_1", "MODEL_A", "FORECAST", 0.7)
        _add_outcome(recs, "EVT_1", "RESOLVED", 1, observed_at="2026-12-09T08:00:00Z")
        with self.assertRaisesRegex(ValueError, "FUTURE_DATA"):
            self.mod.evaluate_forecast_v1_calibration(
                recs,
                as_of="2026-12-08T08:00:00Z",
                baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
            )

        # Explicit replay mode hides post-as_of outcome as PENDING without leaking y
        replay_rep = self.mod.evaluate_forecast_v1_calibration(
            recs,
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
            hide_post_as_of_outcomes=True,
        )
        den = replay_rep["cohorts"][0]["models"]["MODEL_A"]["denominators"]
        self.assertEqual(den["pending_count"], 1)
        self.assertEqual(den["resolved_scorable_count"], 0)
        self.assertEqual(replay_rep["cohorts"][0]["models"]["MODEL_A"]["metrics"]["status"], "INSUFFICIENT_EVIDENCE")

        # Contract hash mismatch rejected
        with self.assertRaisesRegex(ValueError, "CONTRACT_HASH_MISMATCH"):
            self.mod.evaluate_forecast_v1_calibration(
                recs,
                as_of="2026-12-10T08:00:00Z",
                baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
                expected_contract_hash="f" * 64,
            )

        # Future input available_at > issued_at rejected
        bad_avail = _make_sample_forecast_v1(event_ids=["EVT_1"], models=["MODEL_A"])
        _add_fc(bad_avail, "F1", "EVT_1", "MODEL_A", "FORECAST", 0.7, avail="2026-12-01T05:45:00Z", issued="2026-12-01T05:40:00Z")
        with self.assertRaisesRegex(ValueError, "FORECAST_TIME_INVALID"):
            self.mod.evaluate_forecast_v1_calibration(
                bad_avail,
                as_of="2026-12-08T08:00:00Z",
                baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
            )

        # Separate currencies & overlapping periods stay grouped separately
        twd_recs = _make_sample_forecast_v1(
            protocol_hash="a" * 64,
            currency="TWD",
            horizon="5TD",
            universe_id="UNIV_TWD",
            event_ids=["EVT_T1", "EVT_T2"],
            models=["MODEL_A"],
        )
        # Modify EVT_T2 to have overlapping period (cutoff 2026-12-02 < target 2026-12-08 of EVT_T1)
        twd_recs[2]["cutoff"] = "2026-12-02T14:00:00+08:00"
        twd_recs[2]["target_at"] = "2026-12-09T14:00:00+08:00"
        _add_fc(twd_recs, "FT1", "EVT_T1", "MODEL_A", "FORECAST", 0.7)
        _add_fc(twd_recs, "FT2", "EVT_T2", "MODEL_A", "FORECAST", 0.3, avail="2026-12-02T05:35:00Z", issued="2026-12-02T05:40:00Z")
        _add_outcome(twd_recs, "EVT_T1", "RESOLVED", 1)
        _add_outcome(twd_recs, "EVT_T2", "RESOLVED", 0, observed_at="2026-12-09T15:00:00+08:00")

        usd_recs = _make_sample_forecast_v1(
            protocol_hash="a" * 64,
            currency="USD",
            horizon="5TD",
            universe_id="UNIV_USD",
            event_ids=["EVT_U1"],
            models=["MODEL_A"],
        )
        _add_fc(usd_recs, "FU1", "EVT_U1", "MODEL_A", "FORECAST", 0.8)
        _add_outcome(usd_recs, "EVT_U1", "RESOLVED", 1)

        grouped = self.mod.evaluate_forecast_v1_calibration(
            twd_recs + usd_recs,
            as_of="2026-12-10T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
        )
        self.assertEqual(len(grouped["cohorts"]), 2)
        currencies = {c["group"]["currency"] for c in grouped["cohorts"]}
        self.assertEqual(currencies, {"TWD", "USD"})
        twd_cohort = next(c for c in grouped["cohorts"] if c["group"]["currency"] == "TWD")
        self.assertTrue(twd_cohort["models"]["MODEL_A"]["date_blocks"]["has_overlapping_periods"])
        self.assertEqual(twd_cohort["models"]["MODEL_A"]["date_blocks"]["block_count"], 2)

    def test_cohort_hash_determinism_and_cli(self):
        recs = _make_sample_forecast_v1(event_ids=["EVT_1", "EVT_2"], models=["MODEL_A", "MODEL_B"])
        _add_fc(recs, "FA1", "EVT_1", "MODEL_A", "FORECAST", 0.7)
        _add_fc(recs, "FA2", "EVT_2", "MODEL_A", "FORECAST", 0.7)
        _add_fc(recs, "FB1", "EVT_1", "MODEL_B", "FORECAST", 0.5)
        _add_fc(recs, "FB2", "EVT_2", "MODEL_B", "FORECAST", 0.5)
        _add_outcome(recs, "EVT_1", "RESOLVED", 1)
        _add_outcome(recs, "EVT_2", "RESOLVED", 0)

        r1 = self.mod.evaluate_forecast_v1_calibration(
            recs,
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
        )
        r2 = self.mod.evaluate_forecast_v1_calibration(
            copy.deepcopy(recs),
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
        )
        self.assertEqual(r1["cohort_hash"], r2["cohort_hash"])
        self.assertEqual(json.dumps(r1, sort_keys=True), json.dumps(r2, sort_keys=True))

        # Changing baseline shifts cohort_hash
        r3 = self.mod.evaluate_forecast_v1_calibration(
            recs,
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.6},
        )
        self.assertNotEqual(r1["cohort_hash"], r3["cohort_hash"])

        # CLI determinism check
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "sample.jsonl"
            out1 = Path(tmp) / "cal1.json"
            out2 = Path(tmp) / "cal2.json"
            inp.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            cmd = [
                sys.executable,
                str(SCRIPTS / "stat_probability_calibration.py"),
                "--input", str(inp),
                "--as-of", "2026-12-08T08:00:00Z",
                "--baseline-p", "0.5",
                "--expected-contract-hash", "a" * 64,
            ]
            p1 = subprocess.run(cmd + ["--out", str(out1)], capture_output=True, text=True)
            p2 = subprocess.run(cmd + ["--out", str(out2)], capture_output=True, text=True)
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            payload = json.loads(out1.read_text(encoding="utf-8"))
            self.assertEqual(payload["contract"], "calibration.v1")
            self.assertTrue(payload["research_only"])
            self.assertFalse(payload["ranking_permission"])
            self.assertFalse(payload["bss_is_value_of_information"])

    def test_unmaterialized_universe_events_report_full_universe_coverage(self):
        # AS-01: UNIVERSE declares 2 events x 2 models (4 slots), only EVT_1 materialized.
        proto = "a" * 64
        event_ids = ["EVT_1", "EVT_2"]
        models = ["MODEL_A", "MODEL_B"]
        uh = _universe_hash("UNIV_PARTIAL", proto, "2026-12-01T05:30:00Z", event_ids, models)
        recs = [
            {
                "contract": "forecast.v1",
                "record_type": "UNIVERSE",
                "universe_id": "UNIV_PARTIAL",
                "protocol_hash": proto,
                "frozen_at": "2026-12-01T05:30:00Z",
                "event_ids": event_ids,
                "expected_model_versions": models,
                "universe_hash": uh,
            },
            {
                "contract": "forecast.v1",
                "record_type": "EVENT",
                "event_id": "EVT_1",
                "universe_id": "UNIV_PARTIAL",
                "asset_id": "SYN_1",
                "event_definition": {
                    "asset_id": "SYN_1",
                    "metric": "total_return_index",
                    "rule": "TOTAL_RETURN_GT_ZERO",
                },
                "currency": "TWD",
                "calendar": "SYN_TRADING",
                "cutoff": "2026-12-01T06:00:00Z",
                "horizon": "5TD",
                "target_at": "2026-12-08T06:00:00Z",
                "source_id": "SYN_FEED_V1",
                "protocol_hash": proto,
            },
        ]
        _add_fc(recs, "FA1", "EVT_1", "MODEL_A", "FORECAST", 0.6)
        _add_outcome(recs, "EVT_1", "RESOLVED", 1)

        rep = self.mod.evaluate_forecast_v1_calibration(
            recs,
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
        )
        den = rep["denominators"]
        self.assertEqual(den["coverage_basis"], "MATERIALIZED_EVENTS_ONLY")
        self.assertEqual(den["unmaterialized_universe_event_count"], 1)
        self.assertEqual(den["total_expected_count"], 2)
        self.assertEqual(den["total_valid_forecast_count"], 1)
        self.assertAlmostEqual(den["overall_coverage_rate"], 0.5, delta=TOL)
        self.assertEqual(den["total_declared_slot_count"], 4)
        self.assertEqual(den["unmaterialized_slot_count"], 2)
        self.assertAlmostEqual(den["universe_coverage_rate"], 0.25, delta=TOL)
        for m in models:
            self.assertEqual(
                rep["cohorts"][0]["models"][m]["denominators"]["coverage_basis"],
                "MATERIALIZED_EVENTS_ONLY",
            )

        # All declared events unmaterialized: universe_coverage_rate is 0.0, overall_coverage_rate is None.
        empty_rep = self.mod.evaluate_forecast_v1_calibration(
            [recs[0]],
            as_of="2026-12-08T08:00:00Z",
            baseline_spec={"method": "FIXED_CONSTANT", "p_ref": 0.5},
        )
        eden = empty_rep["denominators"]
        self.assertEqual(eden["total_expected_count"], 0)
        self.assertIsNone(eden["overall_coverage_rate"])
        self.assertEqual(eden["total_declared_slot_count"], 4)
        self.assertEqual(eden["unmaterialized_slot_count"], 4)
        self.assertAlmostEqual(eden["universe_coverage_rate"], 0.0, delta=TOL)


if __name__ == "__main__":
    unittest.main()
