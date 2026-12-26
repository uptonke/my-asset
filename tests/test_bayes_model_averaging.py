"""Offline deterministic tests for scripts/bayes_model_averaging.py (BAYES 0.3).

Synthetic fixtures only; no network, database, provider, or real financial data.
Covers exact Bernoulli BMA posterior weights, log-sum-exp stability, zero-likelihood
elimination without epsilon clipping, strict separation of score-weighted forecast
combinations from posterior model probabilities, sequential PIT forecast.v1 replay
with common-dataset likelihood enforcement, perturbation invariance, mutation
witness for dropping priors, and CLI determinism.
"""
from __future__ import annotations

import copy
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

from scripts import agent_forecast_registry as reg_mod
from scripts import stat_probability_calibration as stat_mod

TOL = 1e-12


def _sha(obj) -> str:
    return reg_mod.sha256_hex(obj)


def _make_bma_stream(specs, models=("M1", "M2"), universe_id="UNIV_BMA_V030", frozen_at="2026-11-01T00:00:00Z", extra_outcomes=None):
    proto = _sha({"protocol": "bayes_v030_test", "rule": "TOTAL_RETURN_GT_ZERO", "horizon": "5TD"})
    event_ids = [s["event_id"] for s in specs]
    uh = reg_mod.compute_universe_hash(
        universe_id=universe_id,
        protocol_hash=proto,
        frozen_at=frozen_at,
        event_ids=event_ids,
        expected_model_versions=list(models),
    )
    recs = [{
        "contract": "forecast.v1",
        "record_type": "UNIVERSE",
        "universe_id": universe_id,
        "protocol_hash": proto,
        "frozen_at": frozen_at,
        "event_ids": event_ids,
        "expected_model_versions": list(models),
        "universe_hash": uh,
    }]
    for s in specs:
        eid = s["event_id"]
        recs.append({
            "contract": "forecast.v1",
            "record_type": "EVENT",
            "event_id": eid,
            "universe_id": universe_id,
            "asset_id": f"SYN_{eid}",
            "event_definition": {
                "asset_id": f"SYN_{eid}",
                "metric": "total_return_index",
                "rule": "TOTAL_RETURN_GT_ZERO",
            },
            "currency": "TWD",
            "calendar": "SYN_TRADING",
            "cutoff": s["cutoff"],
            "horizon": "5TD",
            "target_at": s["target_at"],
            "source_id": "SYN_FEED_V1",
            "protocol_hash": proto,
        })
    for s in specs:
        eid = s["event_id"]
        for m, (status, p) in s["forecasts"].items():
            recs.append({
                "contract": "forecast.v1",
                "record_type": "FORECAST",
                "forecast_id": f"FC_{eid}_{m}",
                "event_id": eid,
                "model_version": m,
                "input_hash": _sha({"event_id": eid, "model": m}),
                "available_at": frozen_at,
                "issued_at": s["cutoff"],
                "status": status,
                "p": p,
                "reason_code": "OK" if status == "FORECAST" else status,
            })
    for s in specs:
        recs.append({
            "contract": "forecast.v1",
            "record_type": "OUTCOME",
            "event_id": s["event_id"],
            "outcome_version": 1,
            "observed_at": s["observed_at"],
            "source_hash": _sha({"event_id": s["event_id"], "y": s["y"], "v": 1}),
            "resolution": s.get("resolution", "RESOLVED"),
            "y": s["y"],
            "reason_code": "SETTLED",
        })
    if extra_outcomes:
        recs.extend(extra_outcomes)
    return recs, proto


class TestBayesModelAveraging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import bayes_model_averaging as mod

        cls.mod = mod

    def _assert_valid_weights(self, weights):
        self.assertGreater(len(weights), 0)
        for m, w in weights.items():
            self.assertTrue(math.isfinite(w), msg=f"non-finite weight for {m}")
            self.assertGreaterEqual(w, 0.0, msg=f"negative weight for {m}")
        self.assertAlmostEqual(math.fsum(weights.values()), 1.0, delta=TOL)

    def test_exact_bernoulli_bma_hand_calculations(self):
        # Uniform prior (0.5, 0.5); y=[1, 1]; M1 p=[0.8, 0.8] (L=0.64), M2 p=[0.5, 0.5] (L=0.25)
        res = self.mod.compute_bma_weights(
            model_priors={"M1": 0.5, "M2": 0.5},
            history_predictions={"M1": [0.8, 0.8], "M2": [0.5, 0.5]},
            history_outcomes=[1, 1],
        )
        self.assertEqual(res["status"], "POSTERIOR_UPDATED")
        self.assertEqual(res["method"], "EXACT_BERNOULLI_BMA")
        self.assertEqual(res["weighting_semantics"], "POSTERIOR_MODEL_PROBABILITY")
        self.assertIs(res["is_posterior_model_probability"], True)
        self._assert_valid_weights(res["weights"])
        self.assertAlmostEqual(res["weights"]["M1"], 0.64 / 0.89, delta=TOL)
        self.assertAlmostEqual(res["weights"]["M2"], 0.25 / 0.89, delta=TOL)

        # Predictive combination for next event: M1=0.9, M2=0.4
        pred = self.mod.predict_weighted_probability(
            weights=res["weights"],
            forecasts={"M1": 0.9, "M2": 0.4},
        )
        expected_pred = (0.64 / 0.89) * 0.9 + (0.25 / 0.89) * 0.4
        self.assertAlmostEqual(pred, expected_pred, delta=TOL)

        # Non-uniform prior (0.2, 0.8): unnorm M1=0.2*0.64=0.128, M2=0.8*0.25=0.200
        res_nu = self.mod.compute_bma_weights(
            model_priors={"M1": 0.2, "M2": 0.8},
            history_predictions={"M1": [0.8, 0.8], "M2": [0.5, 0.5]},
            history_outcomes=[1, 1],
        )
        self._assert_valid_weights(res_nu["weights"])
        self.assertAlmostEqual(res_nu["weights"]["M1"], 0.128 / 0.328, delta=TOL)
        self.assertAlmostEqual(res_nu["weights"]["M2"], 0.200 / 0.328, delta=TOL)

    def test_prior_only_and_zero_likelihood_without_clipping(self):
        prior_only = self.mod.compute_bma_weights(
            model_priors={"M1": 0.3, "M2": 0.7},
            history_predictions={"M1": [], "M2": []},
            history_outcomes=[],
        )
        self.assertEqual(prior_only["status"], "PRIOR_ONLY")
        self.assertEqual(prior_only["n_history"], 0)
        self._assert_valid_weights(prior_only["weights"])
        self.assertAlmostEqual(prior_only["weights"]["M1"], 0.3, delta=TOL)
        self.assertAlmostEqual(prior_only["weights"]["M2"], 0.7, delta=TOL)

        # M1 makes a certain-wrong prediction (p=0.0, y=1) -> exact weight 0.0 (no epsilon clipping!)
        elim = self.mod.compute_bma_weights(
            model_priors={"M1": 0.5, "M2": 0.5},
            history_predictions={"M1": [0.0], "M2": [0.6]},
            history_outcomes=[1],
        )
        self.assertEqual(elim["status"], "POSTERIOR_UPDATED")
        self._assert_valid_weights(elim["weights"])
        self.assertEqual(elim["weights"]["M1"], 0.0)
        self.assertEqual(elim["weights"]["M2"], 1.0)
        self.assertIsNone(elim["log_marginal_likelihoods"]["M1"])
        self.assertEqual(elim["zero_likelihood_models"], ["M1"])

        # ALL models certain-wrong (M1: p=0 on y=1; M2: p=1 on y=0) -> UNDEFINED_ALL_ZERO_LIKELIHOOD
        all_zero = self.mod.compute_bma_weights(
            model_priors={"M1": 0.5, "M2": 0.5},
            history_predictions={"M1": [0.0, 0.5], "M2": [0.5, 1.0]},
            history_outcomes=[1, 0],
        )
        self.assertEqual(all_zero["status"], "UNDEFINED_ALL_ZERO_LIKELIHOOD")
        self.assertIsNone(all_zero["weights"])
        self.assertEqual(all_zero["zero_likelihood_models"], ["M1", "M2"])

    def test_log_sum_exp_stability_long_horizon(self):
        # 1000 events: naive float64 product 0.5^1000 underflows to 0.0!
        n = 1000
        res = self.mod.compute_bma_weights(
            model_priors={"M1": 0.5, "M2": 0.5},
            history_predictions={"M1": [0.51] * n, "M2": [0.50] * n},
            history_outcomes=[1] * n,
        )
        self.assertEqual(res["status"], "POSTERIOR_UPDATED")
        self._assert_valid_weights(res["weights"])
        expected_ratio = math.exp(n * (math.log(0.51) - math.log(0.50)))
        self.assertAlmostEqual(res["weights"]["M1"], expected_ratio / (1.0 + expected_ratio), delta=1e-9)

    def test_score_weighted_combination_not_labeled_as_posterior(self):
        # Score-based weighting MUST explicitly label itself FORECAST_COMBINATION_NOT_POSTERIOR.
        res = self.mod.combine_weights_by_score(
            mean_brier_scores={"M1": 0.16, "M2": 0.25},
            eta=10.0,
        )
        self.assertEqual(res["method"], "SCORE_WEIGHTED_COMBINATION")
        self.assertEqual(res["weighting_semantics"], "FORECAST_COMBINATION_NOT_POSTERIOR")
        self.assertIs(res["is_posterior_model_probability"], False)
        self._assert_valid_weights(res["weights"])
        e1 = math.exp(-10.0 * 0.16)
        e2 = math.exp(-10.0 * 0.25)
        self.assertAlmostEqual(res["weights"]["M1"], e1 / (e1 + e2), delta=TOL)
        self.assertAlmostEqual(res["weights"]["M2"], e2 / (e1 + e2), delta=TOL)

    def test_validation_guards_and_mutation_witness(self):
        # Prior sum != 1, zero, negative, NaN, Inf, bool, empty
        bad_priors = [
            {},
            {"M1": 0.4, "M2": 0.4},
            {"M1": 0.0, "M2": 1.0},
            {"M1": -0.2, "M2": 1.2},
            {"M1": math.nan, "M2": 0.5},
            {"M1": math.inf, "M2": 0.5},
            {"M1": True, "M2": False},
            {"M1": "0.5", "M2": 0.5},
        ]
        for bp in bad_priors:
            with self.subTest(bad_prior=bp):
                with self.assertRaises(ValueError):
                    self.mod.compute_bma_weights(
                        model_priors=bp,
                        history_predictions={"M1": [0.6], "M2": [0.4]},
                        history_outcomes=[1],
                    )

        # Mismatched model keys or lengths
        with self.assertRaises(ValueError):
            self.mod.compute_bma_weights(
                model_priors={"M1": 0.5, "M2": 0.5},
                history_predictions={"M1": [0.6]},
                history_outcomes=[1],
            )
        with self.assertRaises(ValueError):
            self.mod.compute_bma_weights(
                model_priors={"M1": 0.5, "M2": 0.5},
                history_predictions={"M1": [0.6, 0.7], "M2": [0.4]},
                history_outcomes=[1],
            )

        # Bad eta in score combination
        for bad_eta in (0, -1, math.nan, math.inf, True, "5", None):
            with self.assertRaises(ValueError):
                self.mod.combine_weights_by_score(mean_brier_scores={"M1": 0.2, "M2": 0.25}, eta=bad_eta)

        # Pre-filtered calibration_handoff_rows rejected in replay
        with self.assertRaisesRegex(ValueError, "CONTRACT_UNSUPPORTED"):
            self.mod.evaluate_bma_replay(
                [{"event_id": "E1", "p": 0.7, "y": 1}],
                as_of="2026-12-28T00:00:00Z",
                model_priors={"M1": 0.5, "M2": 0.5},
            )

        # Mutation witness: ignoring prior (0.2, 0.8) -> (0.5, 0.5) diverges materially!
        actual = self.mod.compute_bma_weights(
            model_priors={"M1": 0.2, "M2": 0.8},
            history_predictions={"M1": [0.8, 0.8], "M2": [0.5, 0.5]},
            history_outcomes=[1, 1],
        )["weights"]["M1"]
        flawed_uniform = self.mod.compute_bma_weights(
            model_priors={"M1": 0.5, "M2": 0.5},
            history_predictions={"M1": [0.8, 0.8], "M2": [0.5, 0.5]},
            history_outcomes=[1, 1],
        )["weights"]["M1"]
        self.assertAlmostEqual(actual, 0.128 / 0.328, delta=TOL)
        self.assertGreater(abs(flawed_uniform - actual), 0.1)

    def test_sequential_bma_replay_common_dataset_and_perturbation_invariance(self):
        # E1: both forecast, y=1 (observed Dec 08)
        # E2: M2 ABSTAIN (excluded from likelihood update AND matched BMA eval!)
        # E3: both forecast, y=1 (cutoff Dec 20 -> sees E1 ONLY, NOT E2!)
        specs = [
            {
                "event_id": "E1",
                "cutoff": "2026-12-01T06:00:00Z",
                "target_at": "2026-12-08T06:00:00Z",
                "observed_at": "2026-12-08T07:00:00Z",
                "y": 1,
                "forecasts": {"M1": ("FORECAST", 0.8), "M2": ("FORECAST", 0.5)},
            },
            {
                "event_id": "E2_ABST",
                "cutoff": "2026-12-10T06:00:00Z",
                "target_at": "2026-12-17T06:00:00Z",
                "observed_at": "2026-12-17T07:00:00Z",
                "y": 0,
                "forecasts": {"M1": ("FORECAST", 0.9), "M2": ("ABSTAIN", None)},
            },
            {
                "event_id": "E3",
                "cutoff": "2026-12-20T06:00:00Z",
                "target_at": "2026-12-27T06:00:00Z",
                "observed_at": "2026-12-27T07:00:00Z",
                "y": 1,
                "forecasts": {"M1": ("FORECAST", 0.9), "M2": ("FORECAST", 0.4)},
            },
        ]
        recs, proto = _make_bma_stream(specs=specs)
        rep = self.mod.evaluate_bma_replay(
            recs,
            as_of="2026-12-28T00:00:00Z",
            model_priors={"M1": 0.5, "M2": 0.5},
            expected_contract_hash=proto,
            baseline_p_fixed=0.5,
        )
        self.assertEqual(rep["protocol_hash"], self.mod.PROTOCOL_HASH)
        self.assertIs(rep["research_only"], True)
        self.assertIs(rep["ranking_permission"], False)
        self.assertIs(rep["promotion_authorized"], False)
        self.assertIs(rep["econ_registry_modified"], False)

        cohort = rep["cohorts"][0]
        self.assertEqual(cohort["matched_event_ids"], ["E1", "E3"])
        self.assertEqual(cohort["excluded_events"]["E2_ABST"]["M2"], "ABSTAIN")

        rows = {r["event_id"]: r for r in cohort["predictions"]}
        # E1: PRIOR_ONLY (0.5, 0.5) -> 0.5*0.8 + 0.5*0.5 = 0.65
        self.assertEqual(rows["E1"]["bma_status"], "PRIOR_ONLY")
        self.assertAlmostEqual(rows["E1"]["bma_p"], 0.65, delta=TOL)

        # E3: sees E1 only (E2_ABST excluded for common dataset D!) -> w1 = 0.8/1.3, w2 = 0.5/1.3
        self.assertEqual(rows["E3"]["n_history_common"], 1)
        self.assertAlmostEqual(rows["E3"]["bma_weights"]["M1"], 0.8 / 1.3, delta=TOL)
        self.assertAlmostEqual(rows["E3"]["bma_weights"]["M2"], 0.5 / 1.3, delta=TOL)
        self.assertAlmostEqual(
            rows["E3"]["bma_p"],
            (0.8 / 1.3) * 0.9 + (0.5 / 1.3) * 0.4,
            delta=TOL,
        )
        self.assertEqual(cohort["methods"]["bma"]["weighting_semantics"], "POSTERIOR_MODEL_PROBABILITY")
        self.assertEqual(cohort["methods"]["score_combination"]["weighting_semantics"], "FORECAST_COMBINATION_NOT_POSTERIOR")
        self.assertEqual(cohort["methods"]["equal_weight"]["weighting_semantics"], "FORECAST_COMBINATION_NOT_POSTERIOR")

        # Late outcome_version=2 on E1 (Dec 25 > Dec 20) MUST NOT alter E1 or E3!
        late_v2 = {
            "contract": "forecast.v1",
            "record_type": "OUTCOME",
            "event_id": "E1",
            "outcome_version": 2,
            "supersedes": 1,
            "revision_reason": "LATE_RESTATEMENT",
            "observed_at": "2026-12-25T00:00:00Z",
            "source_hash": _sha({"event_id": "E1", "y": 0, "v": 2}),
            "resolution": "RESOLVED",
            "y": 0,
            "reason_code": "RESTATED",
        }
        recs_late, _ = _make_bma_stream(specs=specs, extra_outcomes=[late_v2])
        rep_late = self.mod.evaluate_bma_replay(
            recs_late,
            as_of="2026-12-28T00:00:00Z",
            model_priors={"M1": 0.5, "M2": 0.5},
            expected_contract_hash=proto,
            baseline_p_fixed=0.5,
        )
        late_rows = {r["event_id"]: r for r in rep_late["cohorts"][0]["predictions"]}
        for eid in ("E1", "E3"):
            self.assertEqual(rows[eid]["bma_p"], late_rows[eid]["bma_p"])
            self.assertEqual(rows[eid]["bma_weights"], late_rows[eid]["bma_weights"])

    def test_cli_offline_deterministic(self):
        specs = [
            {
                "event_id": "E1",
                "cutoff": "2026-12-01T06:00:00Z",
                "target_at": "2026-12-08T06:00:00Z",
                "observed_at": "2026-12-08T07:00:00Z",
                "y": 1,
                "forecasts": {"M1": ("FORECAST", 0.8), "M2": ("FORECAST", 0.5)},
            },
            {
                "event_id": "E2",
                "cutoff": "2026-12-10T06:00:00Z",
                "target_at": "2026-12-17T06:00:00Z",
                "observed_at": "2026-12-17T07:00:00Z",
                "y": 1,
                "forecasts": {"M1": ("FORECAST", 0.8), "M2": ("FORECAST", 0.5)},
            },
        ]
        recs, proto = _make_bma_stream(specs=specs)
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "bma.jsonl"
            priors = Path(tmp) / "priors.json"
            out1 = Path(tmp) / "o1.json"
            out2 = Path(tmp) / "o2.json"
            inp.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            priors.write_text(json.dumps({"M1": 0.5, "M2": 0.5}), encoding="utf-8")
            cmd = [
                sys.executable,
                str(SCRIPTS / "bayes_model_averaging.py"),
                "--input", str(inp),
                "--as-of", "2026-12-20T00:00:00Z",
                "--priors-json", str(priors),
                "--baseline-p", "0.5",
                "--expected-contract-hash", proto,
            ]
            p1 = subprocess.run(cmd + ["--out", str(out1)], capture_output=True, text=True)
            p2 = subprocess.run(cmd + ["--out", str(out2)], capture_output=True, text=True)
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            payload = json.loads(out1.read_text(encoding="utf-8"))
            self.assertEqual(payload["protocol_hash"], self.mod.PROTOCOL_HASH)
            self.assertIs(payload["research_only"], True)

    def test_by03_all_zero_likelihood_reports_matched_defined_subset(self):
        # Probe C1: E1 (M1=0.0, y=1) kills M1; E2 (M2=1.0, y=0) kills M2; E3 has UNDEFINED_ALL_ZERO_LIKELIHOOD.
        specs = [
            {
                "event_id": "E1",
                "cutoff": "2026-12-01T06:00:00Z",
                "target_at": "2026-12-08T06:00:00Z",
                "observed_at": "2026-12-08T07:00:00Z",
                "y": 1,
                "forecasts": {"M1": ("FORECAST", 0.0), "M2": ("FORECAST", 0.5)},
            },
            {
                "event_id": "E2",
                "cutoff": "2026-12-10T06:00:00Z",
                "target_at": "2026-12-17T06:00:00Z",
                "observed_at": "2026-12-17T07:00:00Z",
                "y": 0,
                "forecasts": {"M1": ("FORECAST", 0.6), "M2": ("FORECAST", 1.0)},
            },
            {
                "event_id": "E3",
                "cutoff": "2026-12-20T06:00:00Z",
                "target_at": "2026-12-27T06:00:00Z",
                "observed_at": "2026-12-27T07:00:00Z",
                "y": 1,
                "forecasts": {"M1": ("FORECAST", 0.6), "M2": ("FORECAST", 0.7)},
            },
        ]
        recs, proto = _make_bma_stream(specs)
        rep = self.mod.evaluate_bma_replay(
            recs,
            as_of="2026-12-30T00:00:00Z",
            model_priors={"M1": 0.5, "M2": 0.5},
            expected_contract_hash=proto,
            baseline_p_fixed=0.5,
        )
        c0 = rep["cohorts"][0]
        self.assertEqual(c0["matched_event_count"], 3)
        self.assertEqual(c0["n_excluded_all_zero_likelihood"], 1)
        self.assertEqual(c0["matched_defined_bma_event_count"], 2)
        self.assertIs(c0["methods"]["bma"]["sample_mismatch_with_comparators"], True)
        self.assertEqual(c0["methods"]["bma"]["matched_defined_event_count"], 2)
        cmp_def = c0["common_defined_bma_comparison"]
        self.assertEqual(cmp_def["bma"]["n"], 2)
        self.assertEqual(cmp_def["equal_weight"]["n"], 2)
        self.assertEqual(cmp_def["score_combination"]["n"], 2)
        self.assertEqual(cmp_def["individual_models"]["M1"]["n"], 2)
        self.assertEqual(cmp_def["individual_models"]["M2"]["n"], 2)


if __name__ == "__main__":
    unittest.main()
