"""Offline deterministic tests for scripts/bayes_walk_forward.py (BAYES 0.6).

Synthetic fixtures only; no network, database, provider, or real financial data.
Covers fixed rolling/expanding windows, refit_every freeze schedule, strict
dev/outer-holdout separation, future-label perturbation invariance, prior
sensitivity sign consistency, distribution drift (base-rate shift, support
mismatch, shared-support PSI without fake epsilon), random-split rejection,
a mutation witness for leaking holdout labels into dev metrics, and CLI.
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

TOL = 1e-12


def _sha(obj) -> str:
    return reg_mod.sha256_hex(obj)


def _build_wf_stream(n_dev=6, n_holdout=4, *, shift_holdout_y=False, shift_holdout_bin=False):
    """Build chronological non-overlapping forecast.v1 stream spanning dev + outer holdout."""
    from datetime import datetime, timedelta, timezone

    proto = _sha({"protocol": "bayes_v060_wf_test", "rule": "TOTAL_RETURN_GT_ZERO", "horizon": "5TD"})
    frozen_at = "2026-08-01T00:00:00Z"
    start = datetime(2026, 9, 1, 6, 0, tzinfo=timezone.utc)
    total = n_dev + n_holdout
    event_ids = [f"E{i:02d}" for i in range(1, total + 1)]
    uh = reg_mod.compute_universe_hash(
        universe_id="UNIV_WF_V060",
        protocol_hash=proto,
        frozen_at=frozen_at,
        event_ids=event_ids,
        expected_model_versions=["MODEL_A"],
    )
    recs = [{
        "contract": "forecast.v1",
        "record_type": "UNIVERSE",
        "universe_id": "UNIV_WF_V060",
        "protocol_hash": proto,
        "frozen_at": frozen_at,
        "event_ids": event_ids,
        "expected_model_versions": ["MODEL_A"],
        "universe_hash": uh,
    }]
    holdout_cutoff = None
    for i, eid in enumerate(event_ids):
        cutoff_dt = start + timedelta(days=7 * i)
        target_dt = cutoff_dt + timedelta(days=5)
        obs_dt = target_dt + timedelta(hours=1)
        if i == n_dev:
            holdout_cutoff = cutoff_dt.isoformat().replace("+00:00", "Z")
        is_holdout = i >= n_dev
        if is_holdout and shift_holdout_y:
            y = 0
        else:
            y = 1 if (i % 2 == 0) else 0
        p = 0.25 if (is_holdout and shift_holdout_bin) else 0.72
        c_iso = cutoff_dt.isoformat().replace("+00:00", "Z")
        t_iso = target_dt.isoformat().replace("+00:00", "Z")
        o_iso = obs_dt.isoformat().replace("+00:00", "Z")
        recs.append({
            "contract": "forecast.v1",
            "record_type": "EVENT",
            "event_id": eid,
            "universe_id": "UNIV_WF_V060",
            "asset_id": f"SYN_{eid}",
            "event_definition": {
                "asset_id": f"SYN_{eid}",
                "metric": "total_return_index",
                "rule": "TOTAL_RETURN_GT_ZERO",
            },
            "currency": "TWD",
            "calendar": "SYN_TRADING",
            "cutoff": c_iso,
            "horizon": "5TD",
            "target_at": t_iso,
            "source_id": "SYN_FEED_V1",
            "protocol_hash": proto,
        })
        recs.append({
            "contract": "forecast.v1",
            "record_type": "FORECAST",
            "forecast_id": f"FC_{eid}",
            "event_id": eid,
            "model_version": "MODEL_A",
            "input_hash": _sha({"event_id": eid}),
            "available_at": frozen_at,
            "issued_at": c_iso,
            "status": "FORECAST",
            "p": p,
            "reason_code": "OK",
        })
        recs.append({
            "contract": "forecast.v1",
            "record_type": "OUTCOME",
            "event_id": eid,
            "outcome_version": 1,
            "observed_at": o_iso,
            "source_hash": _sha({"event_id": eid, "y": y}),
            "resolution": "RESOLVED",
            "y": y,
            "reason_code": "SETTLED",
        })
    as_of = (start + timedelta(days=7 * total + 2)).isoformat().replace("+00:00", "Z")
    return recs, proto, holdout_cutoff, as_of


def _wf_spec(outer_holdout_start, **overrides):
    spec = {
        "window_mode": "ROLLING",
        "train_window_size": 3,
        "refit_every": 2,
        "outer_holdout_start": outer_holdout_start,
        "primary_kappa": 10.0,
        "sensitivity_kappas": [2.0, 10.0, 50.0],
        "drift_threshold_abs_rate": 0.20,
        "drift_threshold_psi": 0.20,
    }
    spec.update(overrides)
    return spec


class TestBayesWalkForward(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import bayes_walk_forward as mod

        cls.mod = mod

    def test_rolling_refit_schedule_holdout_separation_and_perturbation(self):
        recs, proto, holdout_start, as_of = _build_wf_stream(n_dev=6, n_holdout=4)
        spec = _wf_spec(holdout_start)
        rep = self.mod.evaluate_walk_forward_robustness(
            recs,
            wf_spec=spec,
            as_of=as_of,
            expected_contract_hash=proto,
            baseline_p_fixed=0.5,
        )
        self.assertEqual(rep["protocol_hash"], self.mod.PROTOCOL_HASH)
        self.assertEqual(rep["wf_spec_hash"], reg_mod.sha256_hex(rep["wf_spec"]))
        self.assertIs(rep["research_only"], True)
        self.assertIs(rep["ranking_permission"], False)
        self.assertIs(rep["promotion_authorized"], False)
        self.assertIs(rep["random_split_used"], False)
        self.assertIs(rep["econ_registry_modified"], False)

        m = rep["cohorts"][0]["models"]["MODEL_A"]
        self.assertEqual(m["dev_segment"]["n_scored"], 6)
        self.assertEqual(m["outer_holdout"]["n_scored"], 4)

        # Verify rolling window cap (train_window_size=3) and refit_every=2 freeze schedule!
        preds = m["predictions"]
        self.assertTrue(all(r["train_n_used"] <= 3 for r in preds))
        # Step 0 (refit), step 1 (frozen = step 0), step 2 (refit), step 3 (frozen = step 2)...
        self.assertIs(preds[0]["is_refit_step"], True)
        self.assertIs(preds[1]["is_refit_step"], False)
        self.assertIs(preds[2]["is_refit_step"], True)
        self.assertIs(preds[3]["is_refit_step"], False)
        # Frozen step 1 uses identical snapshot as refit step 0 (both p=0.72 -> identical calibrated_p).
        self.assertEqual(preds[0]["calibrated_p"], preds[1]["calibrated_p"])
        self.assertEqual(preds[2]["calibrated_p"], preds[3]["calibrated_p"])
        self.assertEqual(preds[1]["refit_anchor_event_id"], preds[0]["event_id"])
        self.assertEqual(preds[3]["refit_anchor_event_id"], preds[2]["event_id"])

        # Future perturbation check embedded in report MUST pass with exact 0.0 diff!
        pert = m["future_perturbation_check"]
        self.assertEqual(pert["status"], "PASS_INVARIANT")
        self.assertEqual(pert["max_abs_diff"], 0.0)

        # Prior sensitivity covers all 3 kappas without mutating primary_kappa.
        sens = m["prior_sensitivity"]
        self.assertEqual(len(sens["rows"]), 3)
        self.assertEqual(sens["primary_kappa"], 10.0)
        self.assertIn("sign_consistent", sens)
        self.assertIn("delta_brier_range", sens)

        # No drift on stationary stream.
        drift = m["distribution_drift"]
        self.assertEqual(drift["drift_status"], "NO_MATERIAL_DRIFT_DETECTED")
        self.assertAlmostEqual(drift["abs_base_rate_shift"], 0.0, delta=TOL)
        self.assertIs(drift["support_mismatch"], False)

    def test_expanding_window_uses_all_eligible_history(self):
        recs, proto, holdout_start, as_of = _build_wf_stream(n_dev=6, n_holdout=2)
        spec = _wf_spec(holdout_start, window_mode="EXPANDING", refit_every=1, train_window_size=2)
        rep = self.mod.evaluate_walk_forward_robustness(
            recs, wf_spec=spec, as_of=as_of, expected_contract_hash=proto, baseline_p_fixed=0.5
        )
        preds = rep["cohorts"][0]["models"]["MODEL_A"]["predictions"]
        # Last event (index 7) sees all 7 prior non-overlapping events (> rolling cap 2).
        self.assertEqual(preds[-1]["train_n_used"], 7)

    def test_drift_detection_base_rate_shift_and_support_mismatch(self):
        # Case A: sharp base-rate shift (dev 0.5 -> holdout 0.0 => shift 0.5 >= 0.20)
        recs_y, proto_y, h_y, as_of_y = _build_wf_stream(n_dev=6, n_holdout=4, shift_holdout_y=True)
        rep_y = self.mod.evaluate_walk_forward_robustness(
            recs_y, wf_spec=_wf_spec(h_y), as_of=as_of_y, expected_contract_hash=proto_y, baseline_p_fixed=0.5
        )
        dy = rep_y["cohorts"][0]["models"]["MODEL_A"]["distribution_drift"]
        self.assertEqual(dy["drift_status"], "DRIFT_DETECTED")
        self.assertAlmostEqual(dy["abs_base_rate_shift"], 0.5, delta=TOL)

        # Case B: holdout shifts entirely into a bin unseen in dev (support mismatch; NO fake epsilon PSI!)
        recs_b, proto_b, h_b, as_of_b = _build_wf_stream(n_dev=6, n_holdout=4, shift_holdout_bin=True)
        rep_b = self.mod.evaluate_walk_forward_robustness(
            recs_b, wf_spec=_wf_spec(h_b), as_of=as_of_b, expected_contract_hash=proto_b, baseline_p_fixed=0.5
        )
        db = rep_b["cohorts"][0]["models"]["MODEL_A"]["distribution_drift"]
        self.assertEqual(db["drift_status"], "DRIFT_DETECTED")
        self.assertIs(db["support_mismatch"], True)
        self.assertEqual(db["psi_basis"], "PSI_SHARED_POSITIVE_SUPPORT")
        self.assertIsNone(db["psi_shared_support"])
        self.assertGreater(db["zero_count_bins_excluded"], 0)

    def test_validation_guards_reject_random_split_and_bad_specs(self):
        recs, proto, h, as_of = _build_wf_stream(n_dev=4, n_holdout=2)
        bad_specs = [
            {"window_mode": "RANDOM_SPLIT"},
            {"train_window_size": 0},
            {"train_window_size": True},
            {"refit_every": 0},
            {"primary_kappa": -1.0},
            {"sensitivity_kappas": []},
            {"drift_threshold_abs_rate": 0.0},
            {"drift_threshold_psi": math.nan},
        ]
        for patch in bad_specs:
            with self.subTest(patch=patch):
                with self.assertRaises(ValueError):
                    self.mod.evaluate_walk_forward_robustness(
                        recs, wf_spec=_wf_spec(h, **patch), as_of=as_of, expected_contract_hash=proto
                    )

    def test_mutation_witness_holdout_flip_cannot_alter_dev(self):
        recs, proto, h, as_of = _build_wf_stream(n_dev=6, n_holdout=4)
        spec = _wf_spec(h)
        r_base = self.mod.evaluate_walk_forward_robustness(
            recs, wf_spec=spec, as_of=as_of, expected_contract_hash=proto, baseline_p_fixed=0.5
        )
        # Set ALL holdout labels to 0 (breaks symmetry vs alternating [1, 0, 1, 0])!
        recs_flip = copy.deepcopy(recs)
        for rec in recs_flip:
            if rec.get("record_type") == "OUTCOME" and rec["event_id"] in {"E07", "E08", "E09", "E10"}:
                rec["y"] = 0
        r_flip = self.mod.evaluate_walk_forward_robustness(
            recs_flip, wf_spec=spec, as_of=as_of, expected_contract_hash=proto, baseline_p_fixed=0.5
        )
        dev_base = r_base["cohorts"][0]["models"]["MODEL_A"]["dev_segment"]
        dev_flip = r_flip["cohorts"][0]["models"]["MODEL_A"]["dev_segment"]
        self.assertEqual(dev_base, dev_flip)

        # Holdout Brier DID change (proving flip actually happened!)
        hb = r_base["cohorts"][0]["models"]["MODEL_A"]["outer_holdout"]["bayes_binned"]["brier"]["value"]
        hf = r_flip["cohorts"][0]["models"]["MODEL_A"]["outer_holdout"]["bayes_binned"]["brier"]["value"]
        self.assertNotAlmostEqual(hb, hf, delta=1e-4)

    def test_cli_offline_deterministic(self):
        recs, proto, h, as_of = _build_wf_stream(n_dev=6, n_holdout=4)
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "wf.jsonl"
            spec_p = Path(tmp) / "wf_spec.json"
            out1 = Path(tmp) / "o1.json"
            out2 = Path(tmp) / "o2.json"
            inp.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            spec_p.write_text(json.dumps(_wf_spec(h)), encoding="utf-8")
            cmd = [
                sys.executable,
                str(SCRIPTS / "bayes_walk_forward.py"),
                "--input", str(inp),
                "--spec", str(spec_p),
                "--as-of", as_of,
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
            self.assertIs(payload["random_split_used"], False)

    def test_by09_shared_mass_fraction_dev_sensitivity_and_midpoint_perturbation(self):
        recs, proto, holdout_start, as_of = _build_wf_stream(n_dev=6, n_holdout=4, shift_holdout_y=True)
        rep = self.mod.evaluate_walk_forward_robustness(
            recs, wf_spec=_wf_spec(holdout_start), as_of=as_of, expected_contract_hash=proto, baseline_p_fixed=0.5
        )
        m1 = rep["cohorts"][0]["models"]["MODEL_A"]
        drift = m1["distribution_drift"]
        self.assertIn("shared_mass_fraction_dev", drift)
        self.assertIn("shared_mass_fraction_holdout", drift)
        self.assertAlmostEqual(drift["shared_mass_fraction_dev"], 1.0, delta=1e-12)
        self.assertAlmostEqual(drift["shared_mass_fraction_holdout"], 1.0, delta=1e-12)

        sens = m1["prior_sensitivity"]
        self.assertIn("dev_sign_consistent", sens)

        pert = m1["future_perturbation_check"]
        self.assertIn("midpoint_check", pert)
        self.assertEqual(pert["midpoint_check"]["status"], "PASS_INVARIANT")
        self.assertEqual(pert["midpoint_check"]["max_abs_diff"], 0.0)


if __name__ == "__main__":
    unittest.main()
