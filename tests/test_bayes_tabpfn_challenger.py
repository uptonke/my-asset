"""Offline deterministic tests for scripts/bayes_tabpfn_challenger.py (BAYES 0.5).

Pure stdlib; does NOT import, install, download, or call TabPFN or any network API.
Covers fail-closed TabPFN admission governance gate, strict chronological train/test
feature standardization without leakage, pure-stdlib L2 logistic regression baseline,
identical-window matched challenger comparison via STAT calibration.v1, mutation
witness for leaking test rows into scaler/fit, and CLI determinism.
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

TOL = 1e-12


def _approved_offline_manifest():
    return {
        "package_name": "tabpfn",
        "package_version": "10.5.0",
        "model_version": "TabPFN-3.5",
        "weight_filename": "tabpfn-v3.5-20260909.safetensors",
        "weight_sha256": "a" * 64,
        "weight_source": "LOCAL_OFFLINE_VERIFIED",
        "license_id": "TABPFN-3.5-License-v1.0",
        "use_scope": "PERSONAL_RESEARCH",
        "license_accepted": True,
        "dependency_isolated": True,
        "auto_download_enabled": False,
        "remote_api_enabled": False,
        "paid_service_enabled": False,
        "data_egress_allowed": False,
        "hardware_mode": "CPU",
        "hardware_verified": True,
        "sample_rows": 500,
        "sample_features": 20,
        "owner_explicit_approval": True,
        "approved_model_version": "TabPFN-3.5",
        "approved_weight_sha256": "a" * 64,
    }


def _make_dataset():
    """6 chronological events with 2 features and binary outcomes (no overlap)."""
    rows = [
        {"event_id": "E1", "cutoff": "2026-11-01T06:00:00Z", "target_at": "2026-11-05T06:00:00Z", "observed_at": "2026-11-05T07:00:00Z", "features": [-2.0, -1.0], "y": 0},
        {"event_id": "E2", "cutoff": "2026-11-08T06:00:00Z", "target_at": "2026-11-12T06:00:00Z", "observed_at": "2026-11-12T07:00:00Z", "features": [-1.0, -0.5], "y": 0},
        {"event_id": "E3", "cutoff": "2026-11-15T06:00:00Z", "target_at": "2026-11-19T06:00:00Z", "observed_at": "2026-11-19T07:00:00Z", "features": [1.0, 0.5], "y": 1},
        {"event_id": "E4", "cutoff": "2026-11-22T06:00:00Z", "target_at": "2026-11-26T06:00:00Z", "observed_at": "2026-11-26T07:00:00Z", "features": [2.0, 1.0], "y": 1},
        {"event_id": "E5", "cutoff": "2026-12-01T06:00:00Z", "target_at": "2026-12-05T06:00:00Z", "observed_at": "2026-12-05T07:00:00Z", "features": [-1.5, -0.8], "y": 0},
        {"event_id": "E6", "cutoff": "2026-12-10T06:00:00Z", "target_at": "2026-12-14T06:00:00Z", "observed_at": "2026-12-14T07:00:00Z", "features": [1.8, 0.9], "y": 1},
    ]
    # Precomputed synthetic mock challenger predictions for the evaluation window (E5, E6).
    mock_preds = {"E5": 0.25, "E6": 0.80}
    return rows, mock_preds


class TestBayesTabpfnChallenger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import bayes_tabpfn_challenger as mod

        cls.mod = mod

    def test_admission_gate_default_blocked_and_enforces_every_guard(self):
        # Default / empty manifest MUST fail closed!
        default_res = self.mod.evaluate_tabpfn_admission({})
        self.assertEqual(default_res["status"], "TABPFN_ADMISSION_BLOCKED")
        self.assertIs(default_res["admitted"], False)
        self.assertGreater(len(default_res["blocking_reasons"]), 0)

        # Fully compliant offline local manifest passes ONLY as offline sandbox admission.
        ok_manifest = _approved_offline_manifest()
        ok_res = self.mod.evaluate_tabpfn_admission(ok_manifest)
        self.assertEqual(ok_res["status"], "ADMITTED_OFFLINE_SANDBOX_ONLY")
        self.assertIs(ok_res["admitted"], True)
        self.assertEqual(ok_res["blocking_reasons"], [])
        self.assertIs(ok_res["auto_download_permitted"], False)
        self.assertIs(ok_res["paid_api_permitted"], False)
        self.assertIs(ok_res["production_permitted"], False)

        # Every single violation MUST block admission!
        violations = [
            ("auto_download", {"auto_download_enabled": True}, "AUTO_DOWNLOAD_FORBIDDEN"),
            ("remote_api", {"remote_api_enabled": True}, "REMOTE_API_FORBIDDEN"),
            ("paid_service", {"paid_service_enabled": True}, "PAID_SERVICE_FORBIDDEN"),
            ("data_egress", {"data_egress_allowed": True}, "DATA_EGRESS_FORBIDDEN"),
            ("not_isolated", {"dependency_isolated": False}, "DEPENDENCY_NOT_ISOLATED"),
            ("license_not_accepted", {"license_accepted": False}, "LICENSE_NOT_ACCEPTED"),
            ("commercial_scope", {"use_scope": "PRODUCTION_COMMERCIAL"}, "LICENSE_SCOPE_FORBIDDEN"),
            ("no_owner_approval", {"owner_explicit_approval": False}, "OWNER_APPROVAL_REQUIRED"),
            ("api_only_v4", {"model_version": "TabPFN-4"}, "MODEL_API_ONLY_NO_LOCAL_WEIGHTS"),
            ("cpu_row_limit", {"hardware_mode": "CPU", "sample_rows": 5001}, "CPU_SAMPLE_LIMIT_EXCEEDED"),
            ("missing_sha256", {"weight_sha256": "bad"}, "WEIGHT_SHA256_REQUIRED"),
            ("hw_unverified", {"hardware_verified": False}, "HARDWARE_NOT_VERIFIED"),
        ]
        for label, patch, expected_reason in violations:
            with self.subTest(violation=label):
                mut = dict(ok_manifest, **patch)
                res = self.mod.evaluate_tabpfn_admission(mut)
                self.assertEqual(res["status"], "TABPFN_ADMISSION_BLOCKED")
                self.assertIs(res["admitted"], False)
                self.assertIn(expected_reason, res["blocking_reasons"])

    def test_matched_comparison_vs_simple_baselines_and_no_test_leakage(self):
        rows, mock_preds = _make_dataset()
        rep = self.mod.compare_challenger_vs_simple_baselines(
            rows,
            eval_cutoff="2026-12-01T06:00:00Z",
            as_of="2026-12-20T00:00:00Z",
            challenger_predictions=mock_preds,
            challenger_source="SYNTHETIC_MOCK_CHALLENGER",
            baseline_p_fixed=0.5,
            l2_lambda=1.0,
        )
        self.assertEqual(rep["protocol_hash"], self.mod.PROTOCOL_HASH)
        self.assertIs(rep["research_only"], True)
        self.assertIs(rep["real_weights_executed"], False)
        self.assertIs(rep["ranking_permission"], False)
        self.assertIs(rep["promotion_authorized"], False)
        self.assertEqual(rep["challenger_source"], "SYNTHETIC_MOCK_CHALLENGER")
        self.assertEqual(rep["train_event_ids"], ["E1", "E2", "E3", "E4"])
        self.assertEqual(rep["eval_event_ids"], ["E5", "E6"])

        # Base rate on E1..E4 = 2/4 = 0.5 -> Brier = 0.25 on E5, E6
        self.assertAlmostEqual(rep["methods"]["historical_base_rate"]["metrics"]["brier"]["value"], 0.25, delta=TOL)
        # Mock challenger: E5 (0.25 vs 0 => 0.0625), E6 (0.80 vs 1 => 0.04) => mean 0.05125
        expected_ch_brier = (0.0625 + 0.04) / 2.0
        self.assertAlmostEqual(rep["methods"]["challenger"]["metrics"]["brier"]["value"], expected_ch_brier, delta=TOL)
        # L2 logistic on clean separable features should beat base rate (Brier < 0.25)
        log_brier = rep["methods"]["l2_logistic"]["metrics"]["brier"]["value"]
        self.assertLess(log_brier, 0.25)
        # Exact ΔBrier = challenger - baseline
        self.assertAlmostEqual(
            rep["deltas"]["challenger_minus_l2_logistic_brier"],
            expected_ch_brier - log_brier,
            delta=TOL,
        )
        self.assertAlmostEqual(
            rep["deltas"]["challenger_minus_base_rate_brier"],
            expected_ch_brier - 0.25,
            delta=TOL,
        )

        # Perturbing E6's future label/features MUST NOT change E5's logistic prediction or scaler!
        rows_mut = copy.deepcopy(rows)
        rows_mut[5]["features"] = [99.0, 99.0]
        rows_mut[5]["y"] = 0
        rep_mut = self.mod.compare_challenger_vs_simple_baselines(
            rows_mut,
            eval_cutoff="2026-12-01T06:00:00Z",
            as_of="2026-12-20T00:00:00Z",
            challenger_predictions=mock_preds,
            baseline_p_fixed=0.5,
            l2_lambda=1.0,
        )
        self.assertEqual(
            rep["per_event"]["E5"]["l2_logistic_p"],
            rep_mut["per_event"]["E5"]["l2_logistic_p"],
        )
        self.assertEqual(rep["scaler_fit_on"], "TRAIN_WINDOW_ONLY")
        self.assertEqual(rep["scaler_stats"], rep_mut["scaler_stats"])

    def test_overlap_purge_and_validation_guards(self):
        rows, mock_preds = _make_dataset()
        # Make E4 overlap eval_cutoff (target_at >= 2026-12-01) -> purged from training!
        ov = copy.deepcopy(rows)
        ov[3]["target_at"] = "2026-12-02T06:00:00Z"
        ov[3]["observed_at"] = "2026-12-02T07:00:00Z"
        rep_ov = self.mod.compare_challenger_vs_simple_baselines(
            ov,
            eval_cutoff="2026-12-01T06:00:00Z",
            as_of="2026-12-20T00:00:00Z",
            challenger_predictions=mock_preds,
        )
        self.assertEqual(rep_ov["train_event_ids"], ["E1", "E2", "E3"])
        self.assertGreaterEqual(rep_ov["training_exclusions"]["POST_CUTOFF_OUTCOME"], 1)

        # Reject missing challenger prediction on eval event
        with self.assertRaisesRegex(ValueError, "CHALLENGER_EVENT_MISMATCH"):
            self.mod.compare_challenger_vs_simple_baselines(
                rows,
                eval_cutoff="2026-12-01T06:00:00Z",
                as_of="2026-12-20T00:00:00Z",
                challenger_predictions={"E5": 0.25},
            )

        # Reject non-finite feature values
        bad_feat = copy.deepcopy(rows)
        bad_feat[0]["features"] = [math.nan, 0.0]
        with self.assertRaises(ValueError):
            self.mod.compare_challenger_vs_simple_baselines(
                bad_feat,
                eval_cutoff="2026-12-01T06:00:00Z",
                as_of="2026-12-20T00:00:00Z",
                challenger_predictions=mock_preds,
            )

    def test_cli_offline_gate_and_comparison(self):
        rows, mock_preds = _make_dataset()
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "tabpfn_eval.json"
            out1 = Path(tmp) / "r1.json"
            out2 = Path(tmp) / "r2.json"
            bundle.write_text(
                json.dumps({
                    "manifest": {},  # default blocked!
                    "rows": rows,
                    "eval_cutoff": "2026-12-01T06:00:00Z",
                    "challenger_predictions": mock_preds,
                }),
                encoding="utf-8",
            )
            cmd = [
                sys.executable,
                str(SCRIPTS / "bayes_tabpfn_challenger.py"),
                "--input", str(bundle),
                "--as-of", "2026-12-20T00:00:00Z",
                "--baseline-p", "0.5",
            ]
            p1 = subprocess.run(cmd + ["--out", str(out1)], capture_output=True, text=True)
            p2 = subprocess.run(cmd + ["--out", str(out2)], capture_output=True, text=True)
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            payload = json.loads(out1.read_text(encoding="utf-8"))
            self.assertEqual(payload["admission"]["status"], "TABPFN_ADMISSION_BLOCKED")
            self.assertIs(payload["comparison"]["real_weights_executed"], False)

    def test_by07_and_by11_feature_limit_approval_binding_and_challenger_source(self):
        # Probe E1: feature ceiling enforced.
        m_feat = _approved_offline_manifest()
        m_feat["model_version"] = "TabPFNv2"
        m_feat["approved_model_version"] = "TabPFNv2"
        m_feat["license_id"] = "Prior-Labs-License-v1.0"
        m_feat["sample_features"] = 999999
        r_feat = self.mod.evaluate_tabpfn_admission(m_feat)
        self.assertIs(r_feat["admitted"], False)
        self.assertIn("FEATURE_LIMIT_EXCEEDED", r_feat["blocking_reasons"])

        # Probe E4: unverified package_version, license_id, weight_filename, and approval binding mismatch.
        m_bad = _approved_offline_manifest()
        m_bad["package_version"] = "0.0.1-unverified"
        m_bad["license_id"] = "COMMERCIAL_PROHIBITED"
        m_bad["weight_filename"] = "evil.bin"
        m_bad["approved_weight_sha256"] = "b" * 64
        m_bad["approved_model_version"] = "TabPFN-3"
        r_bad = self.mod.evaluate_tabpfn_admission(m_bad)
        self.assertIs(r_bad["admitted"], False)
        for reason in (
            "PACKAGE_VERSION_INVALID",
            "LICENSE_ID_UNVERIFIED",
            "WEIGHT_FILENAME_INVALID",
            "APPROVAL_WEIGHT_SHA256_MISMATCH",
            "APPROVAL_MODEL_MISMATCH",
        ):
            self.assertIn(reason, r_bad["blocking_reasons"])

        # Probe E3: BY-11 rejects unverified challenger_source string.
        rows = _make_dataset()
        with self.assertRaisesRegex(ValueError, "CHALLENGER_SOURCE_INVALID"):
            self.mod.compare_challenger_vs_simple_baselines(
                rows,
                eval_cutoff="2026-12-08T00:00:00Z",
                as_of="2026-12-20T00:00:00Z",
                challenger_predictions={"E5": 0.5, "E6": 0.5},
                challenger_source="REAL_TABPFN_WEIGHTS_VERIFIED",
                baseline_p_fixed=0.5,
            )


if __name__ == "__main__":
    unittest.main()
