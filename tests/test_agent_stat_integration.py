"""Cross-module offline integration and contract hardening tests: AGENT x STAT.

Feeds the exact same raw forecast.v1 JSONL streams into BOTH:
- AGENT: scripts/agent_forecast_registry.py -> scripts/agent_forecast_attribution.py
- STAT:  scripts/stat_probability_calibration.py (authoritative formal scorer)

Verifies ADR 0018 invariants across all required cases without live data,
network access, ranking, promotion, or ledger writes.
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
P0_FIXTURE = ROOT / "tests" / "fixtures" / "agent_forecast_registry_v1.jsonl"
sys.path.insert(0, str(SCRIPTS))

import agent_forecast_attribution as attr_mod
import agent_forecast_registry as reg_mod
import stat_probability_calibration as stat_mod

TOL = 1e-12
FIXED_BASELINE = {"method": "FIXED_CONSTANT", "p_ref": 0.5}


def _sha(obj) -> str:
    return reg_mod.sha256_hex(obj)


def _build_synthetic_stream() -> tuple[list[dict], dict, list[dict], str]:
    """Build a single raw forecast.v1 stream covering all 8 integration cases.

    Events (all TWD, 5TD, TOTAL_RETURN_GT_ZERO, MODEL_X):
    1. EVT_POS_70:    p=0.7, y=1 (100 -> 103), INCLUDE  -> Brier = 0.09
    2. EVT_NEG_70:    p=0.7, y=0 (100 -> 100), REJECT   -> Brier = 0.49 (still scored!)
    3. EVT_ABSTAIN:   ABSTAIN (p=None), y=1 (100 -> 102) -> never imputed to 0.5
    4. EVT_PENDING:   p=0.6, PENDING (no outcome record) -> excluded from resolved scoring
    5. EVT_CERTAIN_W: p=1.0, y=0 (100 -> 95), INCLUDE   -> Brier = 1.0, STAT log_loss=INFINITE
    """
    protocol_hash = _sha({"protocol": "agent_stat_integration_v1", "rule": "TOTAL_RETURN_GT_ZERO", "horizon": "5TD"})
    event_ids = ["EVT_POS_70", "EVT_NEG_70", "EVT_ABSTAIN", "EVT_PENDING", "EVT_CERTAIN_W"]
    models = ["MODEL_X"]
    frozen_at = "2026-12-01T05:30:00Z"
    cutoff = "2026-12-01T06:00:00Z"
    target_at = "2026-12-08T06:00:00Z"
    uni_id = "UNIV_INT_001"
    uni_hash = reg_mod.compute_universe_hash(
        universe_id=uni_id,
        protocol_hash=protocol_hash,
        frozen_at=frozen_at,
        event_ids=event_ids,
        expected_model_versions=models,
    )

    records: list[dict] = [{
        "contract": "forecast.v1",
        "record_type": "UNIVERSE",
        "universe_id": uni_id,
        "protocol_hash": protocol_hash,
        "frozen_at": frozen_at,
        "event_ids": event_ids,
        "expected_model_versions": models,
        "universe_hash": uni_hash,
    }]

    for eid in event_ids:
        records.append({
            "contract": "forecast.v1",
            "record_type": "EVENT",
            "event_id": eid,
            "universe_id": uni_id,
            "asset_id": f"SYN_{eid}",
            "event_definition": {
                "asset_id": f"SYN_{eid}",
                "metric": "total_return_index",
                "rule": "TOTAL_RETURN_GT_ZERO",
            },
            "currency": "TWD",
            "calendar": "SYN_TRADING",
            "cutoff": cutoff,
            "horizon": "5TD",
            "target_at": target_at,
            "source_id": "SYN_INT_FEED",
            "protocol_hash": protocol_hash,
        })

    fc_specs = [
        ("FC_POS_70", "EVT_POS_70", "FORECAST", 0.7, "SIG_POS", "INCLUDE", "WITHIN_LIMIT"),
        ("FC_NEG_70", "EVT_NEG_70", "FORECAST", 0.7, "SIG_POS", "REJECT", "CONCENTRATION_LIMIT"),
        ("FC_ABSTAIN", "EVT_ABSTAIN", "ABSTAIN", None, "LOW_CONF", "DEFER", "ABSTAIN_DEFERRED"),
        ("FC_PENDING", "EVT_PENDING", "FORECAST", 0.6, "SIG_POS", "INCLUDE", "WITHIN_LIMIT"),
        ("FC_CERTAIN_W", "EVT_CERTAIN_W", "FORECAST", 1.0, "CERTAIN", "INCLUDE", "WITHIN_LIMIT"),
    ]
    for fid, eid, status, p, f_reason, action, d_reason in fc_specs:
        records.append({
            "contract": "forecast.v1",
            "record_type": "FORECAST",
            "forecast_id": fid,
            "event_id": eid,
            "model_version": "MODEL_X",
            "input_hash": _sha({"event_id": eid, "fixture": "integration"}),
            "available_at": "2026-12-01T05:35:00Z",
            "issued_at": "2026-12-01T05:40:00Z",
            "status": status,
            "p": p,
            "reason_code": f_reason,
        })
        records.append({
            "contract": "forecast.v1",
            "record_type": "DECISION",
            "decision_id": f"DEC_{fid}",
            "forecast_id": fid,
            "policy_version": "POL_INT_V1",
            "action": action,
            "reason_code": d_reason,
            "decided_at": "2026-12-01T05:50:00Z",
            "cost_model": "COST_ZERO_SYN",
            "benchmark_id": "BMK_SYN_CASH",
        })

    outcomes = [
        ("EVT_POS_70", "RESOLVED", 1, 100.0, 103.0),
        ("EVT_NEG_70", "RESOLVED", 0, 100.0, 100.0),
        ("EVT_ABSTAIN", "RESOLVED", 1, 100.0, 102.0),
        ("EVT_CERTAIN_W", "RESOLVED", 0, 100.0, 95.0),
    ]
    for eid, resolution, y, base_idx, tgt_idx in outcomes:
        records.append({
            "contract": "forecast.v1",
            "record_type": "OUTCOME",
            "event_id": eid,
            "outcome_version": 1,
            "observed_at": "2026-12-08T07:00:00Z",
            "source_hash": _sha({"event_id": eid, "target_index": tgt_idx}),
            "resolution": resolution,
            "y": y,
            "reason_code": "SETTLED",
            "base_index": base_idx,
            "target_index": tgt_idx,
        })

    spec_core = {
        "contract": "forecast.attribution.v1",
        "spec_id": "ATTR_INT_V1",
        "protocol_hash": protocol_hash,
        "model_version": "MODEL_X",
        "frozen_at": "2026-12-01T05:35:00Z",
        "cutoff": cutoff,
        "target_at": target_at,
        "initial_capital": 100000.0,
        "currency": "TWD",
        "rebalance_rule": "BUY_AND_HOLD_SINGLE_HORIZON",
        "cost_model": {
            "type": "SYMMETRIC_ONE_WAY_BPS",
            "one_way_cost_bps": 0.0,
            "charge_entry": False,
            "charge_exit": False,
            "cash_cost_bps": 0.0,
        },
        "cash_substitution_rule": {
            "mode": "RETAIN_CASH",
            "cash_asset_id": "BMK_SYN_CASH",
            "cash_return": 0.0,
        },
        "weights": {eid: 0.2 for eid in event_ids},
    }
    spec_core["spec_hash"] = _sha(spec_core)

    observations = [
        {
            "event_id": "EVT_POS_70",
            "observed_at": "2026-12-08T07:00:00Z",
            "status": "VALUED",
            "total_return": 0.03,
            "currency": "TWD",
            "source_hash": _sha({"event_id": "EVT_POS_70", "r": 0.03}),
        },
        {
            "event_id": "EVT_NEG_70",
            "observed_at": "2026-12-08T07:00:00Z",
            "status": "VALUED",
            "total_return": 0.0,
            "currency": "TWD",
            "source_hash": _sha({"event_id": "EVT_NEG_70", "r": 0.0}),
        },
        {
            "event_id": "EVT_ABSTAIN",
            "observed_at": "2026-12-08T07:00:00Z",
            "status": "VALUED",
            "total_return": 0.02,
            "currency": "TWD",
            "source_hash": _sha({"event_id": "EVT_ABSTAIN", "r": 0.02}),
        },
        {
            "event_id": "EVT_PENDING",
            "observed_at": "2026-12-08T07:00:00Z",
            "status": "UNVALUABLE",
            "total_return": None,
            "currency": "TWD",
            "source_hash": _sha({"event_id": "EVT_PENDING", "r": None}),
        },
        {
            "event_id": "EVT_CERTAIN_W",
            "observed_at": "2026-12-08T07:00:00Z",
            "status": "VALUED",
            "total_return": -0.05,
            "currency": "TWD",
            "source_hash": _sha({"event_id": "EVT_CERTAIN_W", "r": -0.05}),
        },
    ]

    return records, spec_core, observations, protocol_hash


def _run_both(records, spec, observations, protocol_hash, as_of="2026-12-08T08:00:00Z", *, hide_post_as_of=False):
    reg = reg_mod.ForecastRegistry()
    reg.ingest_all(records)
    replay = reg.replay_as_of(as_of)
    attr = attr_mod.evaluate_attribution(replay, spec, observations)
    cal = stat_mod.evaluate_forecast_v1_calibration(
        records,
        as_of=as_of,
        baseline_spec=FIXED_BASELINE,
        expected_contract_hash=protocol_hash,
        hide_post_as_of_outcomes=hide_post_as_of,
    )
    return replay, attr, cal


class TestAgentStatIntegration(unittest.TestCase):
    def test_all_core_cases_align_and_scoring_authority_enforced(self):
        records, spec, observations, proto = _build_synthetic_stream()
        _, attr, cal = _run_both(records, spec, observations, proto)

        # Contract metadata explicitly designates STAT calibration.v1 as formal scorer
        fe = attr["forecast_error"]
        self.assertEqual(fe["scoring_authority"], "STAT_CALIBRATION_V1")
        self.assertEqual(fe["stat_input_requirement"], "FULL_FORECAST_V1_JSONL")

        # Research-only invariants preserved on BOTH sides
        for payload in (attr, cal):
            self.assertIs(payload["research_only"], True)
            self.assertIs(payload["ranking_permission"], False)
            self.assertIs(payload["execution_permission"], False)
            self.assertIs(payload["ledger_write_permission"], False)
            self.assertIs(payload["pit_permission"], False)
        self.assertEqual(attr["performance_quality"], "NOT_MEASURED")

        # Per-row AGENT verification
        rows_by_event = {r["event_id"]: r for r in fe["calibration_handoff_rows"]}
        # Case 1: 70% success -> Brier = 0.09
        self.assertAlmostEqual(rows_by_event["EVT_POS_70"]["brier_term"], 0.09, places=12)
        # Case 2 & 3: 70% failure with REJECT -> Brier = 0.49, STILL SCORED
        self.assertEqual(rows_by_event["EVT_NEG_70"]["action"], "REJECT")
        self.assertAlmostEqual(rows_by_event["EVT_NEG_70"]["brier_term"], 0.49, places=12)
        # Case 4: ABSTAIN excluded (never imputed to 0.5)
        self.assertNotIn("EVT_ABSTAIN", rows_by_event)
        self.assertEqual(fe["excluded_counts"]["ABSTAIN"], 1)
        # Case 5: PENDING excluded from resolved scoring
        self.assertNotIn("EVT_PENDING", rows_by_event)
        self.assertEqual(fe["excluded_counts"]["PENDING"], 1)
        # Case 6: 100% wrong -> AGENT Brier = 1.0, log_loss deferred (no fake epsilon)
        self.assertAlmostEqual(rows_by_event["EVT_CERTAIN_W"]["brier_term"], 1.0, places=12)
        self.assertIsNone(rows_by_event["EVT_CERTAIN_W"]["log_loss_term"])
        self.assertEqual(rows_by_event["EVT_CERTAIN_W"]["log_loss_status"], "BOUNDARY_P_CLIP_DISABLED")

        # Expected mean Brier across the 3 scored rows: (0.09 + 0.49 + 1.0) / 3
        expected_mean_brier = (0.09 + 0.49 + 1.0) / 3.0
        self.assertEqual(fe["n_scored"], 3)
        self.assertAlmostEqual(fe["mean_brier"], expected_mean_brier, places=12)

        # Cross-verify exact parity in STAT calibration.v1
        self.assertEqual(len(cal["cohorts"]), 1)
        model_cal = cal["cohorts"][0]["models"]["MODEL_X"]
        den = model_cal["denominators"]
        self.assertEqual(den["expected_count"], 5)
        self.assertEqual(den["valid_forecast_count"], 4)  # excludes ABSTAIN
        self.assertEqual(den["resolved_scorable_count"], 3)  # excludes ABSTAIN & PENDING
        self.assertEqual(den["rejected_scorable_count"], 1)  # EVT_NEG_70 retained
        self.assertEqual(den["abstain_count"], 1)
        self.assertEqual(den["pending_count"], 1)

        metrics = model_cal["metrics"]
        self.assertAlmostEqual(metrics["brier"]["value"], expected_mean_brier, places=12)
        self.assertAlmostEqual(metrics["brier"]["value"], fe["mean_brier"], places=12)
        # STAT authoritative Log Loss for 100% wrong -> INFINITE (JSON null, NO clipping)
        self.assertIsNone(metrics["log_loss"]["value"])
        self.assertEqual(metrics["log_loss"]["status"], "INFINITE")
        self.assertEqual(metrics["log_loss"]["infinite_error_count"], 1)

    def test_duplicate_forecast_not_double_counted_and_conflict_rejected(self):
        records, spec, observations, proto = _build_synthetic_stream()
        # Exact idempotent resend with equivalent UTC offset (+08:00 == Z)
        dup_fc = copy.deepcopy(next(r for r in records if r.get("forecast_id") == "FC_POS_70"))
        dup_fc["issued_at"] = "2026-12-01T13:40:00+08:00"
        records_with_dup = list(records) + [dup_fc]

        _, attr_base, cal_base = _run_both(records, spec, observations, proto)
        replay_dup, attr_dup, cal_dup = _run_both(records_with_dup, spec, observations, proto)

        self.assertEqual(replay_dup["status_counts"]["duplicates_ignored"], 1)
        self.assertEqual(cal_dup["duplicates_ignored"], 1)
        self.assertEqual(attr_dup["forecast_error"]["n_scored"], 3)
        self.assertEqual(cal_dup["cohorts"][0]["models"]["MODEL_X"]["denominators"]["resolved_scorable_count"], 3)
        self.assertAlmostEqual(attr_dup["forecast_error"]["mean_brier"], attr_base["forecast_error"]["mean_brier"], places=12)
        self.assertAlmostEqual(
            cal_dup["cohorts"][0]["models"]["MODEL_X"]["metrics"]["brier"]["value"],
            cal_base["cohorts"][0]["models"]["MODEL_X"]["metrics"]["brier"]["value"],
            places=12,
        )

        # Conflicting duplicate must fail closed on BOTH sides
        conflict_fc = copy.deepcopy(dup_fc)
        conflict_fc["p"] = 0.2
        records_conflict = list(records) + [conflict_fc]
        with self.assertRaisesRegex(ValueError, "FORECAST_CONFLICT"):
            reg = reg_mod.ForecastRegistry()
            reg.ingest_all(records_conflict)
        with self.assertRaisesRegex(ValueError, "FORECAST_CONFLICT"):
            stat_mod.evaluate_forecast_v1_calibration(
                records_conflict, as_of="2026-12-08T08:00:00Z", baseline_spec=FIXED_BASELINE
            )

    def test_future_data_contamination_rejected_by_both_modules(self):
        records, _, _, proto = _build_synthetic_stream()
        idx_fc = next(i for i, r in enumerate(records) if r.get("forecast_id") == "FC_POS_70")
        idx_out = next(i for i, r in enumerate(records) if r.get("record_type") == "OUTCOME" and r["event_id"] == "EVT_POS_70")

        cases = [
            ("available_after_issued", idx_fc, "available_at", "2026-12-01T05:45:00Z"),
            ("late_after_cutoff", idx_fc, "issued_at", "2026-12-01T06:00:01Z"),
            ("premature_outcome", idx_out, "observed_at", "2026-12-08T05:59:59Z"),
        ]
        for label, idx, field, bad_val in cases:
            with self.subTest(case=label):
                mut = copy.deepcopy(records)
                mut[idx][field] = bad_val
                with self.assertRaises(ValueError):
                    reg = reg_mod.ForecastRegistry()
                    reg.ingest_all(mut)
                with self.assertRaises(ValueError):
                    stat_mod.evaluate_forecast_v1_calibration(
                        mut,
                        as_of="2026-12-08T08:00:00Z",
                        baseline_spec=FIXED_BASELINE,
                        expected_contract_hash=proto,
                    )

        # Post-as_of outcome strictly rejected in STAT default mode; treated as PENDING when hidden
        post_as_of = "2026-12-02T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "FUTURE_DATA:outcome"):
            stat_mod.evaluate_forecast_v1_calibration(
                records,
                as_of=post_as_of,
                baseline_spec=FIXED_BASELINE,
                expected_contract_hash=proto,
            )
        reg = reg_mod.ForecastRegistry()
        reg.ingest_all(records)
        mid_replay = reg.replay_as_of(post_as_of)
        mid_cal = stat_mod.evaluate_forecast_v1_calibration(
            records,
            as_of=post_as_of,
            baseline_spec=FIXED_BASELINE,
            expected_contract_hash=proto,
            hide_post_as_of_outcomes=True,
        )
        self.assertEqual(mid_replay["status_counts"]["resolution"]["RESOLVED"], 0)
        self.assertEqual(mid_cal["cohorts"][0]["models"]["MODEL_X"]["denominators"]["resolved_scorable_count"], 0)

    def test_handoff_summary_rows_not_accepted_as_raw_stat_input(self):
        records, spec, observations, proto = _build_synthetic_stream()
        _, attr, _ = _run_both(records, spec, observations, proto)
        handoff_rows = attr["forecast_error"]["calibration_handoff_rows"]
        self.assertGreater(len(handoff_rows), 0)
        with self.assertRaisesRegex(ValueError, "CONTRACT_UNSUPPORTED"):
            stat_mod.evaluate_forecast_v1_calibration(
                handoff_rows,
                as_of="2026-12-08T08:00:00Z",
                baseline_spec=FIXED_BASELINE,
                expected_contract_hash=proto,
            )

    def test_p0_fixture_parity_between_agent_and_stat(self):
        records = reg_mod.load_jsonl(P0_FIXTURE)
        p1_bundle = json.loads((ROOT / "tests" / "fixtures" / "agent_forecast_p1_attribution_v1.json").read_text(encoding="utf-8"))
        proto = records[0]["protocol_hash"]
        _, attr, cal = _run_both(records, p1_bundle["portfolio_spec"], p1_bundle["observations"], proto)

        model_a = cal["cohorts"][0]["models"]["SYN_MODEL_A"]
        model_b = cal["cohorts"][0]["models"]["SYN_MODEL_B"]
        self.assertEqual(model_a["denominators"]["resolved_scorable_count"], attr["forecast_error"]["n_scored"])
        self.assertAlmostEqual(model_a["metrics"]["brier"]["value"], attr["forecast_error"]["mean_brier"], places=12)
        self.assertEqual(model_a["denominators"]["rejected_scorable_count"], 1)
        self.assertEqual(model_b["denominators"]["resolved_scorable_count"], 0)
        self.assertEqual(model_b["denominators"]["abstain_count"], 1)
        self.assertEqual(model_b["denominators"]["no_data_count"], 1)
        self.assertEqual(model_b["denominators"]["missing_count"], 1)
        self.assertEqual(cal["cohorts"][0]["matched_comparison"]["status"], "INSUFFICIENT_EVIDENCE")


if __name__ == "__main__":
    unittest.main()
