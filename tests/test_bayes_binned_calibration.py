"""Offline deterministic tests for scripts/bayes_binned_calibration.py (BAYES 0.2).

Synthetic fixtures only; no network, database, provider, or real financial data.
Covers frozen protocol integrity, sequential predict-then-update bin calibration,
empty-bin fallback, strict observed_at < cutoff and overlap purge, future-label
and late-revision perturbation invariance, multi-model event deduplication,
source/calendar cohort isolation, matched comparators, deterministic time-block
bootstrap, stop rules, an update-then-predict leakage mutation witness, and CLI.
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


def _make_stream(
    *,
    specs,
    models=("MODEL_A",),
    universe_id="UNIV_BAYES_V020",
    frozen_at="2026-11-01T00:00:00Z",
    currency="TWD",
    horizon="5TD",
    calendar="SYN_TRADING",
    source_id="SYN_FEED_V1",
    rule="TOTAL_RETURN_GT_ZERO",
    extra_events=None,
    extra_outcomes=None,
):
    """Build a valid forecast.v1 stream from concise event specs.

    Each spec dict has: event_id, cutoff, target_at, observed_at, resolution, y,
    and optional forecasts: dict[model -> (status, p)].
    """
    proto = _sha({"protocol": "bayes_v020_test", "rule": rule, "horizon": horizon})
    all_specs = list(specs) + list(extra_events or [])
    event_ids = [s["event_id"] for s in all_specs]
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
    for s in all_specs:
        eid = s["event_id"]
        recs.append({
            "contract": "forecast.v1",
            "record_type": "EVENT",
            "event_id": eid,
            "universe_id": universe_id,
            "asset_id": s.get("asset_id", f"SYN_{eid}"),
            "event_definition": {
                "asset_id": s.get("asset_id", f"SYN_{eid}"),
                "metric": "total_return_index",
                "rule": rule,
            },
            "currency": s.get("currency", currency),
            "calendar": s.get("calendar", calendar),
            "cutoff": s["cutoff"],
            "horizon": s.get("horizon", horizon),
            "target_at": s["target_at"],
            "source_id": s.get("source_id", source_id),
            "protocol_hash": proto,
        })
    for s in all_specs:
        eid = s["event_id"]
        fc_map = s.get("forecasts", {m: ("FORECAST", 0.7) for m in models})
        for m, (status, p) in fc_map.items():
            recs.append({
                "contract": "forecast.v1",
                "record_type": "FORECAST",
                "forecast_id": f"FC_{eid}_{m}",
                "event_id": eid,
                "model_version": m,
                "input_hash": _sha({"event_id": eid, "model": m}),
                "available_at": s.get("available_at", frozen_at),
                "issued_at": s.get("issued_at", s["cutoff"]),
                "status": status,
                "p": p,
                "reason_code": "OK" if status == "FORECAST" else status,
            })
            if s.get("decision_action"):
                recs.append({
                    "contract": "forecast.v1",
                    "record_type": "DECISION",
                    "decision_id": f"DEC_{eid}_{m}",
                    "forecast_id": f"FC_{eid}_{m}",
                    "policy_version": "POL_V1",
                    "action": s["decision_action"],
                    "reason_code": "TEST_POLICY",
                    "decided_at": s["cutoff"],
                    "cost_model": "COST_ZERO",
                    "benchmark_id": "BMK_CASH",
                })
    for s in all_specs:
        if s.get("skip_outcome"):
            continue
        recs.append({
            "contract": "forecast.v1",
            "record_type": "OUTCOME",
            "event_id": s["event_id"],
            "outcome_version": 1,
            "observed_at": s["observed_at"],
            "source_hash": _sha({"event_id": s["event_id"], "y": s["y"], "v": 1}),
            "resolution": s["resolution"],
            "y": s["y"],
            "reason_code": "SETTLED" if s["resolution"] == "RESOLVED" else s.get("reason_code", "UNRESOLVED"),
        })
    if extra_outcomes:
        recs.extend(extra_outcomes)
    return recs, proto


def _three_sequential_events():
    """Three non-overlapping events in bin 7 (p=0.72, m_7=0.75) with outcomes [1, 0, 1].

    With kappa=10: prior for bin 7 is Beta(7.5, 2.5).
    - E1 (cutoff Dec 01): empty bin -> fallback raw p = 0.72
    - E2 (cutoff Dec 10, E1 observed Dec 08 < Dec 10): Beta(8.5, 2.5) -> 8.5 / 11
    - E3 (cutoff Dec 20, E1 & E2 observed < Dec 20): Beta(8.5, 3.5) -> 8.5 / 12
    """
    return [
        {
            "event_id": "E1",
            "cutoff": "2026-12-01T06:00:00Z",
            "target_at": "2026-12-08T06:00:00Z",
            "observed_at": "2026-12-08T07:00:00Z",
            "resolution": "RESOLVED",
            "y": 1,
            "forecasts": {"MODEL_A": ("FORECAST", 0.72)},
            "decision_action": "REJECT",  # rejected forecasts remain eligible!
        },
        {
            "event_id": "E2",
            "cutoff": "2026-12-10T06:00:00Z",
            "target_at": "2026-12-17T06:00:00Z",
            "observed_at": "2026-12-17T07:00:00Z",
            "resolution": "RESOLVED",
            "y": 0,
            "forecasts": {"MODEL_A": ("FORECAST", 0.72)},
        },
        {
            "event_id": "E3",
            "cutoff": "2026-12-20T06:00:00Z",
            "target_at": "2026-12-27T06:00:00Z",
            "observed_at": "2026-12-27T07:00:00Z",
            "resolution": "RESOLVED",
            "y": 1,
            "forecasts": {"MODEL_A": ("FORECAST", 0.72)},
        },
    ]


class TestBayesBinnedCalibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import bayes_binned_calibration as mod

        cls.mod = mod

    def test_protocol_hash_frozen_and_authority_flags(self):
        self.assertEqual(len(self.mod.PROTOCOL_HASH), 64)
        self.assertEqual(self.mod.PROTOCOL_HASH, stat_mod.sha256_hex(self.mod.PROTOCOL_CORE))
        self.assertIs(self.mod.PROTOCOL_CORE["real_data_authorized"], False)
        self.assertEqual(self.mod.PROTOCOL_CORE["primary_kappa"], 10.0)
        self.assertEqual(self.mod.PROTOCOL_CORE["sensitivity_kappas"], [2.0, 10.0, 50.0])

        recs, proto = _make_stream(specs=_three_sequential_events())
        rep = self.mod.evaluate_binned_calibration(
            recs,
            as_of="2026-12-28T00:00:00Z",
            expected_contract_hash=proto,
        )
        self.assertEqual(rep["protocol_hash"], self.mod.PROTOCOL_HASH)
        self.assertIs(rep["research_only"], True)
        self.assertIs(rep["ranking_permission"], False)
        self.assertIs(rep["promotion_authorized"], False)
        self.assertIs(rep["execution_permission"], False)
        self.assertIs(rep["ledger_write_permission"], False)
        self.assertIs(rep["statistical_inference"], False)
        self.assertIs(rep["transaction_costs_applicable"], False)
        self.assertIs(rep["turnover_applicable"], False)
        self.assertIs(rep["econ_registry_modified"], False)

    def test_hand_calculated_sequential_update_and_empty_bin_fallback(self):
        recs, proto = _make_stream(specs=_three_sequential_events())
        rep = self.mod.evaluate_binned_calibration(
            recs,
            as_of="2026-12-28T00:00:00Z",
            kappa=10.0,
            expected_contract_hash=proto,
            baseline_p_fixed=0.5,
            bootstrap_resamples=200,
        )
        m = rep["cohorts"][0]["models"]["MODEL_A"]
        rows = {r["event_id"]: r for r in m["predictions"]}

        # E1: empty bin -> retains raw p=0.72, marked FALLBACK_RAW_P_EMPTY_BIN
        self.assertEqual(rows["E1"]["bin_index"], 7)
        self.assertEqual(rows["E1"]["prior_bin_trials"], 0)
        self.assertEqual(rows["E1"]["calibration_source"], "FALLBACK_RAW_P_EMPTY_BIN")
        self.assertAlmostEqual(rows["E1"]["calibrated_p"], 0.72, delta=TOL)

        # E2: prior Beta(7.5, 2.5) + E1(1/1) -> Beta(8.5, 2.5) -> 8.5/11
        self.assertEqual(rows["E2"]["prior_bin_trials"], 1)
        self.assertEqual(rows["E2"]["prior_bin_successes"], 1)
        self.assertEqual(rows["E2"]["calibration_source"], "BAYES_BIN_UPDATED")
        self.assertTrue(rows["E2"]["is_sparse_bin"])
        self.assertAlmostEqual(rows["E2"]["calibrated_p"], 8.5 / 11.0, delta=TOL)

        # E3: prior Beta(7.5, 2.5) + (1/2) -> Beta(8.5, 3.5) -> 8.5/12
        self.assertEqual(rows["E3"]["prior_bin_trials"], 2)
        self.assertEqual(rows["E3"]["prior_bin_successes"], 1)
        self.assertEqual(rows["E3"]["calibration_source"], "BAYES_BIN_UPDATED")
        self.assertAlmostEqual(rows["E3"]["calibrated_p"], 8.5 / 12.0, delta=TOL)

        # Strata separated cleanly
        self.assertEqual(m["strata"]["empty_bin_fallback"]["n"], 1)
        self.assertEqual(m["strata"]["updated_bins"]["n"], 2)
        self.assertEqual(m["strata"]["sparse_bins_lt10"]["n"], 2)

        # Verify ΔBrier = Brier(bayes) - Brier(raw)
        expected_raw_brier = ((0.72 - 1) ** 2 + (0.72 - 0) ** 2 + (0.72 - 1) ** 2) / 3.0
        expected_cal_brier = ((0.72 - 1) ** 2 + (8.5 / 11.0 - 0) ** 2 + (8.5 / 12.0 - 1) ** 2) / 3.0
        self.assertAlmostEqual(m["comparison"]["raw_p"]["brier"]["value"], expected_raw_brier, delta=TOL)
        self.assertAlmostEqual(m["comparison"]["bayes_binned"]["brier"]["value"], expected_cal_brier, delta=TOL)
        self.assertAlmostEqual(
            m["comparison"]["delta_brier_vs_raw"],
            expected_cal_brier - expected_raw_brier,
            delta=TOL,
        )

        # Stop rule triggers RETAIN_RAW_P on toy sample (n_blocks=3 < 200)
        self.assertEqual(m["sample_regime"], "SYNTHETIC_TOY_SAMPLE")
        self.assertEqual(m["stop_evaluation"]["decision"], "RETAIN_RAW_P")

    def test_equal_to_cutoff_and_overlapping_horizon_excluded(self):
        # E1 observed EXACTLY at E2 cutoff -> must be excluded from E2 training (EQUAL_TO_CUTOFF).
        # E1_OL target_at >= E3 cutoff -> overlapping horizon excluded from E3 training.
        specs = [
            {
                "event_id": "E1_EQ",
                "cutoff": "2026-12-01T06:00:00Z",
                "target_at": "2026-12-08T06:00:00Z",
                "observed_at": "2026-12-10T06:00:00Z",  # EQUAL to E2 cutoff!
                "resolution": "RESOLVED",
                "y": 1,
                "forecasts": {"MODEL_A": ("FORECAST", 0.75)},
            },
            {
                "event_id": "E2",
                "cutoff": "2026-12-10T06:00:00Z",
                "target_at": "2026-12-17T06:00:00Z",
                "observed_at": "2026-12-17T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 0,
                "forecasts": {"MODEL_A": ("FORECAST", 0.75)},
            },
        ]
        recs, proto = _make_stream(specs=specs)
        rep = self.mod.evaluate_binned_calibration(
            recs, as_of="2026-12-20T00:00:00Z", expected_contract_hash=proto, run_bootstrap=False
        )
        m = rep["cohorts"][0]["models"]["MODEL_A"]
        rows = {r["event_id"]: r for r in m["predictions"]}
        self.assertEqual(rows["E2"]["prior_bin_trials"], 0)
        self.assertEqual(rows["E2"]["calibration_source"], "FALLBACK_RAW_P_EMPTY_BIN")
        self.assertGreaterEqual(m["training_exclusions"]["EQUAL_TO_CUTOFF"], 1)

        # Direct overlap-purge unit test on helper (target_at >= eval_cutoff even if obs_dt mocked earlier)
        history = [{
            "event_id": "OL1",
            "cutoff_dt": stat_mod._parse_iso_utc("2026-12-01T06:00:00Z", "c")[0],
            "target_dt": stat_mod._parse_iso_utc("2026-12-12T06:00:00Z", "t")[0],
            "observed_dt": stat_mod._parse_iso_utc("2026-12-09T06:00:00Z", "o")[0],
            "resolution": "RESOLVED",
            "y": 1,
        }]
        eval_cutoff = stat_mod._parse_iso_utc("2026-12-10T06:00:00Z", "ec")[0]
        eligible, excl = self.mod._select_eligible_prior(history, eval_cutoff_dt=eval_cutoff, exclude_event_id="E2")
        self.assertEqual(eligible, [])
        self.assertEqual(excl["OVERLAPPING_HORIZON"], 1)

    def test_future_label_mutation_and_late_revision_invariance(self):
        base_specs = _three_sequential_events()
        recs_base, proto = _make_stream(specs=base_specs)
        rep_base = self.mod.evaluate_binned_calibration(
            recs_base, as_of="2026-12-28T00:00:00Z", expected_contract_hash=proto, run_bootstrap=False
        )
        base_rows = {r["event_id"]: r for r in rep_base["cohorts"][0]["models"]["MODEL_A"]["predictions"]}

        # Mutate E3's future label (observed Dec 27) from 1 -> 0: E1 & E2 predictions MUST stay identical!
        mut_specs = copy.deepcopy(base_specs)
        mut_specs[2]["y"] = 0
        recs_mut, _ = _make_stream(specs=mut_specs)
        rep_mut = self.mod.evaluate_binned_calibration(
            recs_mut, as_of="2026-12-28T00:00:00Z", expected_contract_hash=proto, run_bootstrap=False
        )
        mut_rows = {r["event_id"]: r for r in rep_mut["cohorts"][0]["models"]["MODEL_A"]["predictions"]}
        for eid in ("E1", "E2"):
            self.assertEqual(base_rows[eid]["calibrated_p"], mut_rows[eid]["calibrated_p"])
            self.assertEqual(base_rows[eid]["prior_bin_trials"], mut_rows[eid]["prior_bin_trials"])
            self.assertEqual(base_rows[eid]["prior_bin_successes"], mut_rows[eid]["prior_bin_successes"])

        # Append late outcome_version=2 for E1 observed Dec 25 (AFTER E2 cutoff Dec 10, BEFORE E3 cutoff Dec 20 is wrong — put Dec 25 > Dec 20!)
        late_rev = {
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
        recs_rev, _ = _make_stream(specs=base_specs, extra_outcomes=[late_rev])
        rep_rev = self.mod.evaluate_binned_calibration(
            recs_rev, as_of="2026-12-28T00:00:00Z", expected_contract_hash=proto, run_bootstrap=False
        )
        rev_rows = {r["event_id"]: r for r in rep_rev["cohorts"][0]["models"]["MODEL_A"]["predictions"]}
        # At E2 cutoff (Dec 10) and E3 cutoff (Dec 20), E1's late v2 (Dec 25) MUST NOT leak!
        for eid in ("E1", "E2", "E3"):
            self.assertEqual(base_rows[eid]["calibrated_p"], rev_rows[eid]["calibrated_p"])
            self.assertEqual(base_rows[eid]["prior_bin_successes"], rev_rows[eid]["prior_bin_successes"])

    def test_multi_model_event_not_double_counted_in_base_rate(self):
        specs = [
            {
                "event_id": "E1",
                "cutoff": "2026-12-01T06:00:00Z",
                "target_at": "2026-12-08T06:00:00Z",
                "observed_at": "2026-12-08T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 1,
                "forecasts": {"MODEL_A": ("FORECAST", 0.7), "MODEL_B": ("FORECAST", 0.6)},
            },
            {
                "event_id": "E2",
                "cutoff": "2026-12-10T06:00:00Z",
                "target_at": "2026-12-17T06:00:00Z",
                "observed_at": "2026-12-17T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 0,
                "forecasts": {"MODEL_A": ("FORECAST", 0.7), "MODEL_B": ("ABSTAIN", None)},
            },
        ]
        recs, proto = _make_stream(specs=specs, models=("MODEL_A", "MODEL_B"))
        rep = self.mod.evaluate_binned_calibration(
            recs, as_of="2026-12-20T00:00:00Z", expected_contract_hash=proto, run_bootstrap=False
        )
        ma = rep["cohorts"][0]["models"]["MODEL_A"]
        e2 = next(r for r in ma["predictions"] if r["event_id"] == "E2")
        # Only 1 unique prior event E1 exists — must NOT be counted twice across MODEL_A & MODEL_B!
        self.assertEqual(e2["historical_base_rate_n"], 1)
        self.assertAlmostEqual(e2["historical_base_rate_p"], 1.0, delta=TOL)

    def test_cohort_isolates_calendar_and_source_id(self):
        specs = [
            {
                "event_id": "E1",
                "cutoff": "2026-12-01T06:00:00Z",
                "target_at": "2026-12-08T06:00:00Z",
                "observed_at": "2026-12-08T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 1,
                "calendar": "TWSE",
                "source_id": "FEED_A",
            },
            {
                "event_id": "E2",
                "cutoff": "2026-12-10T06:00:00Z",
                "target_at": "2026-12-17T06:00:00Z",
                "observed_at": "2026-12-17T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 0,
                "calendar": "NYSE",
                "source_id": "FEED_B",
            },
        ]
        recs, proto = _make_stream(specs=specs)
        rep = self.mod.evaluate_binned_calibration(
            recs, as_of="2026-12-20T00:00:00Z", expected_contract_hash=proto, run_bootstrap=False
        )
        self.assertEqual(len(rep["cohorts"]), 2)
        pairs = {(c["group"]["calendar"], c["group"]["source_id"]) for c in rep["cohorts"]}
        self.assertEqual(pairs, {("TWSE", "FEED_A"), ("NYSE", "FEED_B")})

    def test_boundary_log_loss_logistic_not_estimable_and_bootstrap_determinism(self):
        # Include a certain-wrong prediction p=1.0, y=0 (must stay INFINITE in raw_p!)
        specs = [
            {
                "event_id": "E1",
                "cutoff": "2026-12-01T06:00:00Z",
                "target_at": "2026-12-08T06:00:00Z",
                "observed_at": "2026-12-08T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 0,
                "forecasts": {"MODEL_A": ("FORECAST", 1.0)},
            },
            {
                "event_id": "E2",
                "cutoff": "2026-12-10T06:00:00Z",
                "target_at": "2026-12-17T06:00:00Z",
                "observed_at": "2026-12-17T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 1,
                "forecasts": {"MODEL_A": ("FORECAST", 0.95)},
            },
            {
                "event_id": "E3",
                "cutoff": "2026-12-20T06:00:00Z",
                "target_at": "2026-12-27T06:00:00Z",
                "observed_at": "2026-12-27T07:00:00Z",
                "resolution": "RESOLVED",
                "y": 1,
                "forecasts": {"MODEL_A": ("FORECAST", 0.95)},
            },
        ]
        recs, proto = _make_stream(specs=specs)
        r1 = self.mod.evaluate_binned_calibration(
            recs, as_of="2026-12-28T00:00:00Z", expected_contract_hash=proto,
            baseline_p_fixed=0.5, bootstrap_resamples=300, bootstrap_seed=20261226,
        )
        r2 = self.mod.evaluate_binned_calibration(
            copy.deepcopy(recs), as_of="2026-12-28T00:00:00Z", expected_contract_hash=proto,
            baseline_p_fixed=0.5, bootstrap_resamples=300, bootstrap_seed=20261226,
        )
        self.assertEqual(json.dumps(r1, sort_keys=True), json.dumps(r2, sort_keys=True))
        m = r1["cohorts"][0]["models"]["MODEL_A"]
        self.assertEqual(m["comparison"]["raw_p"]["log_loss"]["status"], "INFINITE")
        self.assertIsNone(m["comparison"]["raw_p"]["log_loss"]["value"])
        self.assertEqual(m["comparison"]["raw_p"]["log_loss"]["infinite_error_count"], 1)
        self.assertEqual(m["comparison"]["logistic_recal"]["status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(m["bootstrap"]["status"], "DESCRIPTIVE_BOOTSTRAP_COMPLETE")
        self.assertEqual(len(m["sensitivity"]), 3)
        self.assertTrue(all("holm_bonferroni_p" in row for row in m["sensitivity"]))

    def test_input_guards_and_mutation_witness_leakage(self):
        recs, proto = _make_stream(specs=_three_sequential_events())
        for bad_kappa in (0, 0.0, -5, math.nan, math.inf, True, False, "10", None):
            with self.assertRaises(ValueError):
                self.mod.evaluate_binned_calibration(recs, as_of="2026-12-28T00:00:00Z", kappa=bad_kappa)

        # Pre-filtered calibration_handoff_rows must be rejected
        with self.assertRaisesRegex(ValueError, "CONTRACT_UNSUPPORTED"):
            self.mod.evaluate_binned_calibration([{"event_id": "E1", "p": 0.7, "y": 1}], as_of="2026-12-28T00:00:00Z")

        # Mutation witness: update-then-predict (leaking current event's own outcome) changes E1 away from fallback raw p!
        def leaky_update_then_predict(*, p_raw, y_cur, alpha, beta):
            return (alpha + y_cur) / (alpha + beta + 1)

        rep = self.mod.evaluate_binned_calibration(recs, as_of="2026-12-28T00:00:00Z", kappa=10.0, run_bootstrap=False)
        e1_actual = rep["cohorts"][0]["models"]["MODEL_A"]["predictions"][0]["calibrated_p"]
        e1_leaky = leaky_update_then_predict(p_raw=0.72, y_cur=1, alpha=7.5, beta=2.5)
        self.assertAlmostEqual(e1_actual, 0.72, delta=TOL)
        self.assertGreater(abs(e1_leaky - e1_actual), 1e-2)

    def test_cli_offline_deterministic(self):
        recs, proto = _make_stream(specs=_three_sequential_events())
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "bayes_v020.jsonl"
            out1 = Path(tmp) / "r1.json"
            out2 = Path(tmp) / "r2.json"
            inp.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")
            cmd = [
                sys.executable,
                str(SCRIPTS / "bayes_binned_calibration.py"),
                "--input", str(inp),
                "--as-of", "2026-12-28T00:00:00Z",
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
            self.assertEqual(payload["protocol_hash"], self.mod.PROTOCOL_HASH)
            self.assertIs(payload["research_only"], True)

    def test_by02_and_by08_sensitivity_sign_flip_stop_and_empty_kappas_rejected(self):
        from datetime import datetime, timedelta, timezone

        # BY-08: empty sensitivity_kappas rejected fail-closed.
        recs, proto = _make_stream(specs=_three_sequential_events())
        with self.assertRaisesRegex(ValueError, "SENSITIVITY_KAPPAS_EMPTY"):
            self.mod.evaluate_binned_calibration(
                recs,
                as_of="2026-12-30T00:00:00Z",
                kappa=2.0,
                sensitivity_kappas=[],
                expected_contract_hash=proto,
                baseline_p_fixed=0.5,
                bootstrap_resamples=50,
            )

        # BY-02: 205 non-overlapping events where kappa=2.0 beats raw_p but kappa=5000.0 flips sign.
        start = datetime(2020, 1, 6, 6, 0, tzinfo=timezone.utc)
        specs = []
        for i in range(205):
            c_dt = start + timedelta(days=7 * i)
            t_dt = c_dt + timedelta(days=5)
            o_dt = t_dt + timedelta(hours=1)
            specs.append({
                "event_id": f"E{i+1:03d}",
                "cutoff": c_dt.isoformat().replace("+00:00", "Z"),
                "target_at": t_dt.isoformat().replace("+00:00", "Z"),
                "observed_at": o_dt.isoformat().replace("+00:00", "Z"),
                "resolution": "RESOLVED",
                "y": 1 if i % 4 == 0 else 0,
                "forecasts": {"MODEL_A": ("FORECAST", 0.72)},
            })
        as_of205 = (start + timedelta(days=7 * 206)).isoformat().replace("+00:00", "Z")
        recs205, proto205 = _make_stream(specs=specs, frozen_at="2019-12-01T00:00:00Z")
        rep = self.mod.evaluate_binned_calibration(
            recs205,
            as_of=as_of205,
            kappa=2.0,
            sensitivity_kappas=[2.0, 50.0, 5000.0],
            expected_contract_hash=proto205,
            baseline_p_fixed=0.5,
            bootstrap_resamples=200,
        )
        m1 = rep["cohorts"][0]["models"]["MODEL_A"]
        self.assertEqual(m1["sample_regime"], "MEETS_MIN_BLOCKS")
        self.assertEqual(m1["stop_evaluation"]["decision"], "RETAIN_RAW_P")
        self.assertIn("SENSITIVITY_SIGN_INCONSISTENT", m1["stop_evaluation"]["reasons"])
        self.assertEqual(m1["bootstrap"]["block_basis"], "OBSERVED_CUTOFF_DATE_INDEX")
        self.assertEqual(m1["bootstrap"]["p_value_basis"], "UNCENTERED_SIGN_TAIL_DESCRIPTIVE")


if __name__ == "__main__":
    unittest.main()
