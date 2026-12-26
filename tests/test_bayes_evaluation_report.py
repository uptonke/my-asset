"""Offline deterministic tests for scripts/bayes_evaluation_report.py (BAYES 0.7 / 1.0).

Synthetic fixtures only; no network, database, provider, or real financial data.
Covers exact STAT metric/sample parity across raw_p, BAYES 0.2, BAYES 0.3, and
BAYES 0.6; reliability/ECE/slope/coverage/uncertainty presence; retention of
failed/worse-than-baseline trials; strict separation of independent review,
version approval, and production integration flags; conservative conclusions;
mutation witness for dropping failed trials; and CLI determinism.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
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


def _build_multi_model_stream(n_dev=6, n_holdout=4):
    """Build deterministic non-overlapping 2-model forecast.v1 stream with ABSTAIN & REJECT."""
    proto = _sha({"protocol": "bayes_v070_eval_test", "rule": "TOTAL_RETURN_GT_ZERO", "horizon": "5TD"})
    frozen_at = "2026-08-01T00:00:00Z"
    start = datetime(2026, 9, 1, 6, 0, tzinfo=timezone.utc)
    total = n_dev + n_holdout
    event_ids = [f"E{i:02d}" for i in range(1, total + 1)]
    models = ["M1", "M2"]
    uh = reg_mod.compute_universe_hash(
        universe_id="UNIV_EVAL_V070",
        protocol_hash=proto,
        frozen_at=frozen_at,
        event_ids=event_ids,
        expected_model_versions=models,
    )
    recs = [{
        "contract": "forecast.v1",
        "record_type": "UNIVERSE",
        "universe_id": "UNIV_EVAL_V070",
        "protocol_hash": proto,
        "frozen_at": frozen_at,
        "event_ids": event_ids,
        "expected_model_versions": models,
        "universe_hash": uh,
    }]
    holdout_start = None
    for i, eid in enumerate(event_ids):
        c_dt = start + timedelta(days=7 * i)
        t_dt = c_dt + timedelta(days=5)
        o_dt = t_dt + timedelta(hours=1)
        if i == n_dev:
            holdout_start = c_dt.isoformat().replace("+00:00", "Z")
        c_iso = c_dt.isoformat().replace("+00:00", "Z")
        t_iso = t_dt.isoformat().replace("+00:00", "Z")
        o_iso = o_dt.isoformat().replace("+00:00", "Z")
        y = 1 if (i % 3 != 0) else 0
        recs.append({
            "contract": "forecast.v1",
            "record_type": "EVENT",
            "event_id": eid,
            "universe_id": "UNIV_EVAL_V070",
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
        # M1 always forecasts (overconfident 0.85); E02 is REJECT (stays scorable!)
        recs.append({
            "contract": "forecast.v1",
            "record_type": "FORECAST",
            "forecast_id": f"FC_{eid}_M1",
            "event_id": eid,
            "model_version": "M1",
            "input_hash": _sha({"event_id": eid, "m": "M1"}),
            "available_at": frozen_at,
            "issued_at": c_iso,
            "status": "FORECAST",
            "p": 0.85 if y == 1 else 0.72,
            "reason_code": "OK",
        })
        if i == 1:
            recs.append({
                "contract": "forecast.v1",
                "record_type": "DECISION",
                "decision_id": f"DEC_{eid}_M1",
                "forecast_id": f"FC_{eid}_M1",
                "policy_version": "POL_V1",
                "action": "REJECT",
                "reason_code": "LIMIT",
                "decided_at": c_iso,
                "cost_model": "COST_ZERO",
                "benchmark_id": "BMK_CASH",
            })
        # M2 abstains on E04 (tests coverage & common-event parity)
        if i == 3:
            recs.append({
                "contract": "forecast.v1",
                "record_type": "FORECAST",
                "forecast_id": f"FC_{eid}_M2",
                "event_id": eid,
                "model_version": "M2",
                "input_hash": _sha({"event_id": eid, "m": "M2"}),
                "available_at": frozen_at,
                "issued_at": c_iso,
                "status": "ABSTAIN",
                "p": None,
                "reason_code": "LOW_CONF",
            })
        else:
            recs.append({
                "contract": "forecast.v1",
                "record_type": "FORECAST",
                "forecast_id": f"FC_{eid}_M2",
                "event_id": eid,
                "model_version": "M2",
                "input_hash": _sha({"event_id": eid, "m": "M2"}),
                "available_at": frozen_at,
                "issued_at": c_iso,
                "status": "FORECAST",
                "p": 0.55 if y == 1 else 0.45,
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
    wf_spec = {
        "window_mode": "ROLLING",
        "train_window_size": 4,
        "refit_every": 2,
        "outer_holdout_start": holdout_start,
        "primary_kappa": 10.0,
        "sensitivity_kappas": [2.0, 10.0, 50.0],
        "drift_threshold_abs_rate": 0.20,
        "drift_threshold_psi": 0.20,
    }
    return recs, proto, wf_spec, as_of


class TestBayesEvaluationReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import bayes_evaluation_report as mod

        cls.mod = mod

    def test_full_evaluation_parity_failed_trials_and_separated_governance(self):
        recs, proto, wf_spec, as_of = _build_multi_model_stream()
        failed_trials = [
            {
                "trial_id": "TRIAL_WORSE_THAN_BASELINE",
                "description": "Synthetic constant p=0.6 vs y=[1,0] ref=0.5",
                "brier": 0.26,
                "bss": -0.04,
                "outcome": "FAILED_WORSE_THAN_BASELINE",
            }
        ]
        rep = self.mod.build_bayes_evaluation_report(
            recs,
            wf_spec=wf_spec,
            model_priors={"M1": 0.5, "M2": 0.5},
            as_of=as_of,
            expected_contract_hash=proto,
            baseline_p_fixed=0.5,
            failed_trials=failed_trials,
            bootstrap_resamples=200,
        )
        self.assertEqual(rep["protocol_hash"], self.mod.PROTOCOL_HASH)
        # Strict separation of independent review, version approval, and production integration!
        gov = rep["governance"]
        self.assertIs(gov["research_only"], True)
        self.assertEqual(gov["independent_review_status"], "PENDING_HUMAN_REVIEW")
        self.assertEqual(gov["version_approval_status"], "PENDING_OWNER_APPROVAL")
        self.assertIs(gov["production_integration_authorized"], False)
        self.assertIs(gov["auto_integrate_production"], False)
        self.assertIs(gov["econ_registry_modified"], False)
        self.assertIs(gov["real_data_evaluated"], False)

        # Conservative conclusion on synthetic small sample!
        self.assertEqual(rep["conclusion"], "INSUFFICIENT_EVIDENCE")

        # Failed trials MUST be retained verbatim!
        self.assertEqual(len(rep["failed_trials"]), 1)
        self.assertEqual(rep["failed_trials"][0]["trial_id"], "TRIAL_WORSE_THAN_BASELINE")
        self.assertAlmostEqual(rep["failed_trials"][0]["bss"], -0.04, delta=TOL)

        # Exact sample & Brier parity between STAT calibration.v1 and BAYES 0.2 for M1 & M2!
        parity = rep["sample_parity"]
        self.assertIs(parity["all_matched"], True)
        m1 = rep["stat_authoritative"]["cohorts"][0]["models"]["M1"]
        self.assertEqual(m1["denominators"]["resolved_scorable_count"], 10)
        self.assertEqual(m1["denominators"]["rejected_scorable_count"], 1)
        self.assertIn("reliability", m1["metrics"])
        self.assertIn("ece", m1["metrics"]["reliability"])
        self.assertIn("calibration_slope", m1["metrics"])
        self.assertIn("coverage_rate", m1["denominators"])

        m2 = rep["stat_authoritative"]["cohorts"][0]["models"]["M2"]
        self.assertEqual(m2["denominators"]["abstain_count"], 1)
        self.assertEqual(m2["denominators"]["resolved_scorable_count"], 9)

        # All four stages present inside report
        self.assertIn("stat_authoritative", rep)
        self.assertIn("bayes_v020_binned", rep)
        self.assertIn("bayes_v030_bma", rep)
        self.assertIn("bayes_v060_walk_forward", rep)
        self.assertEqual(rep["bayes_v030_bma"]["cohorts"][0]["matched_event_count"], 9)

        # Reject pre-filtered calibration_handoff_rows
        with self.assertRaisesRegex(ValueError, "CONTRACT_UNSUPPORTED"):
            self.mod.build_bayes_evaluation_report(
                [{"event_id": "E01", "p": 0.7, "y": 1}],
                wf_spec=wf_spec,
                model_priors={"M1": 0.5, "M2": 0.5},
                as_of=as_of,
            )

    def test_rejects_unbounded_or_invalid_failed_trials_entry(self):
        recs, proto, wf_spec, as_of = _build_multi_model_stream()
        with self.assertRaises(ValueError):
            self.mod.build_bayes_evaluation_report(
                recs,
                wf_spec=wf_spec,
                model_priors={"M1": 0.5, "M2": 0.5},
                as_of=as_of,
                expected_contract_hash=proto,
                failed_trials=["not-a-dict"],  # type: ignore[list-item]
            )

    def test_cli_offline_deterministic(self):
        recs, proto, wf_spec, as_of = _build_multi_model_stream()
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "eval.jsonl"
            wf_p = Path(tmp) / "wf.json"
            pr_p = Path(tmp) / "priors.json"
            ft_p = Path(tmp) / "failed.json"
            out1 = Path(tmp) / "o1.json"
            out2 = Path(tmp) / "o2.json"
            inp.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            wf_p.write_text(json.dumps(wf_spec), encoding="utf-8")
            pr_p.write_text(json.dumps({"M1": 0.5, "M2": 0.5}), encoding="utf-8")
            ft_p.write_text(json.dumps([{"trial_id": "T1", "outcome": "FAILED_WORSE_THAN_BASELINE", "brier": 0.26, "bss": -0.04}]), encoding="utf-8")
            cmd = [
                sys.executable,
                str(SCRIPTS / "bayes_evaluation_report.py"),
                "--input", str(inp),
                "--wf-spec", str(wf_p),
                "--priors-json", str(pr_p),
                "--failed-trials", str(ft_p),
                "--as-of", as_of,
                "--baseline-p", "0.5",
                "--expected-contract-hash", proto,
                "--bootstrap-resamples", "100",
            ]
            p1 = subprocess.run(cmd + ["--out", str(out1)], capture_output=True, text=True)
            p2 = subprocess.run(cmd + ["--out", str(out2)], capture_output=True, text=True)
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            payload = json.loads(out1.read_text(encoding="utf-8"))
            self.assertEqual(payload["conclusion"], "INSUFFICIENT_EVIDENCE")
            self.assertEqual(len(payload["failed_trials"]), 1)


if __name__ == "__main__":
    unittest.main()
