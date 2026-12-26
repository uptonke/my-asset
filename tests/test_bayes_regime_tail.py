"""Offline deterministic tests for scripts/bayes_regime_tail.py (BAYES 0.4).

Synthetic fixtures only; no network, database, provider, or real financial data.
Covers explicit tail-event/horizon/currency/availability specs, forward-only HMM
filtered probabilities (NO smoothing), missing-signal propagation without zero
imputation, strict predict-then-update tail probability updates, insufficient
tail-event reporting, future-signal and future-label perturbation invariance,
a forward-backward smoothing mutation witness, STAT regression scoring, and CLI.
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

from scripts import stat_probability_calibration as stat_mod

TOL = 1e-12


def _default_regime_model():
    return {
        "states": ["CALM", "STRESS"],
        "initial_probs": {"CALM": 0.8, "STRESS": 0.2},
        "transition_matrix": {
            "CALM": {"CALM": 0.9, "STRESS": 0.1},
            "STRESS": {"CALM": 0.3, "STRESS": 0.7},
        },
        "emissions": {
            "CALM": {"mean": 0.0, "std": 1.0},
            "STRESS": {"mean": 3.0, "std": 1.5},
        },
        # Explicit rare-event priors (NOT Beta(5, 5)!) for synthetic tests only.
        "tail_priors": {
            "CALM": {"alpha": 0.5, "beta": 19.5},
            "STRESS": {"alpha": 2.0, "beta": 8.0},
        },
    }


def _default_event_spec():
    return {
        "event_id_prefix": "TAIL_SYN",
        "rule": "TOTAL_RETURN_LE_THRESHOLD",
        "threshold_return": -0.05,
        "horizon": "5TD",
        "currency": "TWD",
        "calendar": "SYN_TRADING",
        "source_id": "SYN_FEED_V1",
        "min_tail_events": 5,
        "min_state_effective_n": 3.0,
    }


def _make_observations():
    return [
        {
            "event_id": "E1",
            "cutoff": "2026-12-01T06:00:00Z",
            "target_at": "2026-12-08T06:00:00Z",
            "signal_available_at": "2026-12-01T05:55:00Z",
            "signal_value": 0.0,
            "observed_at": "2026-12-08T07:00:00Z",
            "resolution": "RESOLVED",
            "total_return": -0.01,
            "y": 0,
            "currency": "TWD",
            "horizon": "5TD",
            "calendar": "SYN_TRADING",
            "source_id": "SYN_FEED_V1",
        },
        {
            "event_id": "E2",
            "cutoff": "2026-12-10T06:00:00Z",
            "target_at": "2026-12-17T06:00:00Z",
            "signal_available_at": "2026-12-10T05:55:00Z",
            "signal_value": 3.5,
            "observed_at": "2026-12-17T07:00:00Z",
            "resolution": "RESOLVED",
            "total_return": -0.08,
            "y": 1,
            "currency": "TWD",
            "horizon": "5TD",
            "calendar": "SYN_TRADING",
            "source_id": "SYN_FEED_V1",
        },
        {
            "event_id": "E3",
            "cutoff": "2026-12-20T06:00:00Z",
            "target_at": "2026-12-27T06:00:00Z",
            "signal_available_at": "2026-12-20T05:55:00Z",
            "signal_value": None,  # missing signal -> predict-only, never impute 0.0!
            "observed_at": "2026-12-27T07:00:00Z",
            "resolution": "RESOLVED",
            "total_return": -0.06,
            "y": 1,
            "currency": "TWD",
            "horizon": "5TD",
            "calendar": "SYN_TRADING",
            "source_id": "SYN_FEED_V1",
        },
    ]


def _forward_backward_smoother_witness(signals, model):
    """Deliberately leaking full-sample smoother (forbidden in BAYES 0.4)."""
    states = model["states"]
    pi = model["initial_probs"]
    trans = model["transition_matrix"]
    em = model["emissions"]

    def gauss(x, mu, sd):
        return math.exp(-0.5 * ((x - mu) / sd) ** 2) / (sd * math.sqrt(2.0 * math.pi))

    n = len(signals)
    alphas = []
    for t, x in enumerate(signals):
        if t == 0:
            pred = {s: pi[s] for s in states}
        else:
            pred = {s: sum(alphas[-1][sp] * trans[sp][s] for sp in states) for s in states}
        raw = {s: pred[s] * (gauss(x, em[s]["mean"], em[s]["std"]) if x is not None else 1.0) for s in states}
        z = sum(raw.values())
        alphas.append({s: raw[s] / z for s in states})

    betas = [{s: 1.0 for s in states} for _ in range(n)]
    for t in range(n - 2, -1, -1):
        x_next = signals[t + 1]
        raw_b = {}
        for s in states:
            raw_b[s] = sum(
                trans[s][sn]
                * (gauss(x_next, em[sn]["mean"], em[sn]["std"]) if x_next is not None else 1.0)
                * betas[t + 1][sn]
                for sn in states
            )
        z = sum(raw_b.values())
        betas[t] = {s: raw_b[s] / z for s in states}

    smoothed = []
    for t in range(n):
        raw = {s: alphas[t][s] * betas[t][s] for s in states}
        z = sum(raw.values())
        smoothed.append({s: raw[s] / z for s in states})
    return smoothed


class TestBayesRegimeTail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import bayes_regime_tail as mod

        cls.mod = mod

    def _gauss_pdf(self, x, mu, sd):
        return math.exp(-0.5 * ((x - mu) / sd) ** 2) / (sd * math.sqrt(2.0 * math.pi))

    def test_hand_calculated_forward_filter_missing_signal_and_tail_update(self):
        spec = _default_event_spec()
        model = _default_regime_model()
        obs = _make_observations()

        rep = self.mod.evaluate_regime_tail(
            obs,
            event_spec=spec,
            regime_model=model,
            as_of="2026-12-28T00:00:00Z",
            baseline_p_fixed=0.05,
        )
        self.assertEqual(rep["filtering_mode"], "FORWARD_ONLY_FILTERED")
        self.assertIs(rep["smoothing_used"], False)
        self.assertIs(rep["research_only"], True)
        self.assertIs(rep["ranking_permission"], False)
        self.assertIs(rep["promotion_authorized"], False)
        self.assertIs(rep["econ_registry_modified"], False)
        self.assertEqual(rep["event_spec_hash"], stat_mod.sha256_hex(rep["event_spec"]))
        self.assertEqual(rep["protocol_hash"], self.mod.PROTOCOL_HASH)

        # Only 2 tail events (y=1) observed < min_tail_events=5 -> MUST report INSUFFICIENT_TAIL_EVENTS!
        self.assertEqual(rep["tail_event_count"], 2)
        self.assertEqual(rep["tail_evidence_status"], "INSUFFICIENT_TAIL_EVENTS")
        self.assertEqual(rep["evaluation_status"], "INSUFFICIENT_EVIDENCE")

        rows = {r["event_id"]: r for r in rep["steps"]}

        # Step 1 (E1): x=0.0, initial pi=(0.8, 0.2)
        l_c1 = self._gauss_pdf(0.0, 0.0, 1.0)
        l_s1 = self._gauss_pdf(0.0, 3.0, 1.5)
        u_c1, u_s1 = 0.8 * l_c1, 0.2 * l_s1
        p_c1, p_s1 = u_c1 / (u_c1 + u_s1), u_s1 / (u_c1 + u_s1)
        self.assertAlmostEqual(rows["E1"]["filtered_probs"]["CALM"], p_c1, delta=TOL)
        self.assertAlmostEqual(rows["E1"]["filtered_probs"]["STRESS"], p_s1, delta=TOL)
        self.assertAlmostEqual(sum(rows["E1"]["filtered_probs"].values()), 1.0, delta=TOL)
        self.assertEqual(rows["E1"]["signal_status"], "OBSERVED")
        # Prior tail probs: CALM = 0.5/20 = 0.025, STRESS = 2.0/10 = 0.20
        exp_t1 = p_c1 * 0.025 + p_s1 * 0.20
        self.assertAlmostEqual(rows["E1"]["predictive_tail_probability"], exp_t1, delta=TOL)

        # Step 2 (E2): x=3.5, E1 resolved y=0 at Dec 08 < Dec 10
        pred_c2 = p_c1 * 0.9 + p_s1 * 0.3
        pred_s2 = p_c1 * 0.1 + p_s1 * 0.7
        l_c2 = self._gauss_pdf(3.5, 0.0, 1.0)
        l_s2 = self._gauss_pdf(3.5, 3.0, 1.5)
        u_c2, u_s2 = pred_c2 * l_c2, pred_s2 * l_s2
        p_c2, p_s2 = u_c2 / (u_c2 + u_s2), u_s2 / (u_c2 + u_s2)
        self.assertAlmostEqual(rows["E2"]["filtered_probs"]["CALM"], p_c2, delta=TOL)
        self.assertAlmostEqual(rows["E2"]["filtered_probs"]["STRESS"], p_s2, delta=TOL)
        # Soft posterior after E1 (y=0, weights p_c1, p_s1):
        tc2 = 0.5 / (20.0 + p_c1)
        ts2 = 2.0 / (10.0 + p_s1)
        exp_t2 = p_c2 * tc2 + p_s2 * ts2
        self.assertAlmostEqual(rows["E2"]["predictive_tail_probability"], exp_t2, delta=TOL)

        # Step 3 (E3): x=None (MISSING_PREDICT_ONLY, never imputed as 0.0!)
        pred_c3 = p_c2 * 0.9 + p_s2 * 0.3
        pred_s3 = p_c2 * 0.1 + p_s2 * 0.7
        self.assertEqual(rows["E3"]["signal_status"], "MISSING_PREDICT_ONLY")
        self.assertAlmostEqual(rows["E3"]["filtered_probs"]["CALM"], pred_c3, delta=TOL)
        self.assertAlmostEqual(rows["E3"]["filtered_probs"]["STRESS"], pred_s3, delta=TOL)

        # Verify that imputing 0.0 would have shifted E3's STRESS probability dramatically.
        u_c3_zero = pred_c3 * self._gauss_pdf(0.0, 0.0, 1.0)
        u_s3_zero = pred_s3 * self._gauss_pdf(0.0, 3.0, 1.5)
        p_s3_zero = u_s3_zero / (u_c3_zero + u_s3_zero)
        self.assertGreater(abs(p_s3_zero - pred_s3), 0.1)

    def test_future_signal_and_label_perturbation_invariance_and_smoother_witness(self):
        spec = _default_event_spec()
        model = _default_regime_model()
        obs_base = _make_observations()
        rep_base = self.mod.evaluate_regime_tail(
            obs_base, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z"
        )

        # Dramatically shock future E2 signal (3.5 -> 10.0) and E3 label (y=1 -> y=0, total_return=-0.01)
        obs_shock = copy.deepcopy(obs_base)
        obs_shock[1]["signal_value"] = 10.0
        obs_shock[2]["signal_value"] = 9.0
        obs_shock[2]["y"] = 0
        obs_shock[2]["total_return"] = -0.01
        rep_shock = self.mod.evaluate_regime_tail(
            obs_shock, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z"
        )

        # Step 1 (E1) MUST remain bit-for-bit identical under future signal & label shocks!
        e1_base = rep_base["steps"][0]
        e1_shock = rep_shock["steps"][0]
        self.assertEqual(e1_base["filtered_probs"], e1_shock["filtered_probs"])
        self.assertEqual(e1_base["predictive_tail_probability"], e1_shock["predictive_tail_probability"])

        # Mutation witness: full-sample forward-backward smoother leaks future shocks back into E1!
        sm_calm = _forward_backward_smoother_witness([0.0, 0.0, 0.0], model)
        sm_shock = _forward_backward_smoother_witness([0.0, 10.0, 9.0], model)
        self.assertGreater(abs(sm_calm[0]["STRESS"] - sm_shock[0]["STRESS"]), 1e-2)

    def test_sufficient_tail_events_status_transition(self):
        spec = _default_event_spec()
        spec["min_tail_events"] = 2
        model = _default_regime_model()
        obs = _make_observations()  # has 2 resolved tail events (E2, E3)
        rep = self.mod.evaluate_regime_tail(
            obs, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z", baseline_p_fixed=0.05
        )
        self.assertEqual(rep["tail_event_count"], 2)
        self.assertEqual(rep["tail_evidence_status"], "SUFFICIENT_TAIL_EVENTS_DIAGNOSTIC")
        self.assertEqual(rep["evaluation_status"], "DESCRIPTIVE_DIAGNOSTIC_COMPLETE")
        self.assertEqual(rep["stat_metrics"]["n"], 3)
        self.assertEqual(rep["stat_metrics"]["brier"]["status"], "DEFINED")
        self.assertIs(rep["stat_metrics"]["ranking_permission"], False)

    def test_strict_validation_rejects_future_signal_mismatches_and_bad_probs(self):
        spec = _default_event_spec()
        model = _default_regime_model()
        obs = _make_observations()

        # Future signal_available_at > cutoff
        bad_sig = copy.deepcopy(obs)
        bad_sig[0]["signal_available_at"] = "2026-12-01T06:00:01Z"
        with self.assertRaisesRegex(ValueError, "FUTURE_DATA:signal"):
            self.mod.evaluate_regime_tail(bad_sig, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z")

        # Currency mismatch
        bad_ccy = copy.deepcopy(obs)
        bad_ccy[0]["currency"] = "USD"
        with self.assertRaisesRegex(ValueError, "CURRENCY_MISMATCH"):
            self.mod.evaluate_regime_tail(bad_ccy, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z")

        # Horizon mismatch
        bad_hz = copy.deepcopy(obs)
        bad_hz[0]["horizon"] = "20TD"
        with self.assertRaisesRegex(ValueError, "HORIZON_MISMATCH"):
            self.mod.evaluate_regime_tail(bad_hz, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z")

        # Tail label y contradicts total_return <= threshold_return
        bad_y = copy.deepcopy(obs)
        bad_y[0]["y"] = 1  # total_return=-0.01 is NOT <= -0.05!
        with self.assertRaisesRegex(ValueError, "OUTCOME_VALUE_MISMATCH"):
            self.mod.evaluate_regime_tail(bad_y, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z")

        # Future observed_at > as_of rejected unless hide_post_as_of_outcomes=True
        with self.assertRaisesRegex(ValueError, "FUTURE_DATA:outcome"):
            self.mod.evaluate_regime_tail(obs, event_spec=spec, regime_model=model, as_of="2026-12-15T00:00:00Z")

        # Invalid transition matrix row not summing to 1
        bad_model = copy.deepcopy(model)
        bad_model["transition_matrix"]["CALM"] = {"CALM": 0.5, "STRESS": 0.2}
        with self.assertRaises(ValueError):
            self.mod.evaluate_regime_tail(obs, event_spec=spec, regime_model=bad_model, as_of="2026-12-28T00:00:00Z")

        # Non-finite signal rejected
        bad_x = copy.deepcopy(obs)
        bad_x[0]["signal_value"] = math.nan
        with self.assertRaises(ValueError):
            self.mod.evaluate_regime_tail(bad_x, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z")

        # Equal-to-cutoff outcome excluded from prior update (E1 observed exactly at E2 cutoff)
        eq_obs = copy.deepcopy(obs)
        eq_obs[0]["observed_at"] = "2026-12-10T06:00:00Z"
        rep_eq = self.mod.evaluate_regime_tail(
            eq_obs, event_spec=spec, regime_model=model, as_of="2026-12-28T00:00:00Z"
        )
        self.assertGreaterEqual(rep_eq["training_exclusions"]["EQUAL_TO_CUTOFF"], 1)
        e2 = next(r for r in rep_eq["steps"] if r["event_id"] == "E2")
        self.assertEqual(e2["prior_resolved_count"], 0)

    def test_cli_offline_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "regime_tail.json"
            out1 = Path(tmp) / "o1.json"
            out2 = Path(tmp) / "o2.json"
            bundle.write_text(
                json.dumps({
                    "event_spec": _default_event_spec(),
                    "regime_model": _default_regime_model(),
                    "observations": _make_observations(),
                }),
                encoding="utf-8",
            )
            cmd = [
                sys.executable,
                str(SCRIPTS / "bayes_regime_tail.py"),
                "--input", str(bundle),
                "--as-of", "2026-12-28T00:00:00Z",
                "--baseline-p", "0.05",
            ]
            p1 = subprocess.run(cmd + ["--out", str(out1)], capture_output=True, text=True)
            p2 = subprocess.run(cmd + ["--out", str(out2)], capture_output=True, text=True)
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            payload = json.loads(out1.read_text(encoding="utf-8"))
            self.assertIs(payload["smoothing_used"], False)
            self.assertEqual(payload["tail_evidence_status"], "INSUFFICIENT_TAIL_EVENTS")

    def test_by04_rejects_calendar_mismatch_and_duplicate_cutoff(self):
        spec = _default_event_spec()
        model = _default_regime_model()
        obs_bad_cal = _make_observations()
        for row in obs_bad_cal:
            row["calendar"] = "SYN_TRADING"
        obs_bad_cal[0]["calendar"] = "NYSE_WRONG_CALENDAR"
        with self.assertRaisesRegex(ValueError, "CALENDAR_MISMATCH"):
            self.mod.evaluate_regime_tail(
                obs_bad_cal, event_spec=spec, regime_model=model, as_of="2026-12-30T00:00:00Z"
            )
        # Missing calendar also rejected fail-closed.
        obs_missing_cal = _make_observations()
        del obs_missing_cal[0]["calendar"]
        with self.assertRaisesRegex(ValueError, "CALENDAR_MISMATCH"):
            self.mod.evaluate_regime_tail(
                obs_missing_cal, event_spec=spec, regime_model=model, as_of="2026-12-30T00:00:00Z"
            )
        # Duplicate cutoff rejected to prevent ID-order-dependent dt=0 transitions.
        obs_dup_cut = _make_observations()
        for row in obs_dup_cut:
            row["calendar"] = "SYN_TRADING"
        obs_dup_cut[1]["cutoff"] = obs_dup_cut[0]["cutoff"]
        obs_dup_cut[1]["signal_available_at"] = obs_dup_cut[0]["signal_available_at"]
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CUTOFF_TIMESTAMP"):
            self.mod.evaluate_regime_tail(
                obs_dup_cut, event_spec=spec, regime_model=model, as_of="2026-12-30T00:00:00Z"
            )


if __name__ == "__main__":
    unittest.main()
