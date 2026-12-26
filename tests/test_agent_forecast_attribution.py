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
P0_FIXTURE = ROOT / "tests" / "fixtures" / "agent_forecast_registry_v1.jsonl"
P1_FIXTURE = ROOT / "tests" / "fixtures" / "agent_forecast_p1_attribution_v1.json"
sys.path.insert(0, str(SCRIPTS))

import agent_forecast_registry as reg_mod


def build_p0_replay(as_of="2026-12-08T08:00:00Z"):
    reg = reg_mod.ForecastRegistry()
    reg.ingest_all(reg_mod.load_jsonl(P0_FIXTURE))
    return reg.replay_as_of(as_of)


class TestAgentForecastAttribution(unittest.TestCase):
    def setUp(self):
        import agent_forecast_attribution as mod

        self.mod = mod
        self.replay = build_p0_replay()
        self.fixture = json.loads(P1_FIXTURE.read_text(encoding="utf-8"))

    def _run(self, replay=None, fixture=None):
        f = self.fixture if fixture is None else fixture
        return self.mod.evaluate_attribution(
            self.replay if replay is None else replay,
            f["portfolio_spec"],
            f["observations"],
            conditional_payoff_forecasts=f.get("conditional_payoff_forecasts"),
            perf_reference=f.get("perf_reference"),
        )

    def test_four_way_separated_attribution_matches_hand_calculations(self):
        res = self._run()
        self.assertEqual(res["contract"], "forecast.attribution.v1")
        self.assertEqual(res["performance_quality"], "NOT_MEASURED")
        self.assertIs(res["unobserved_treated_as_ground_truth"], False)
        self.assertIs(res["ledger_mutated"], False)
        self.assertIs(res["research_only"], True)
        for perm in (
            "execution_permission",
            "ranking_permission",
            "ledger_write_permission",
            "pit_permission",
            "provider_permission",
            "automatic_retry_permission",
        ):
            self.assertIs(res[perm], False)

        # 1. Forecast error: SYN_A (p=0.7, y=1, REJECT) and SYN_B (p=0.4, y=0, INCLUDE)
        # Brier terms: (0.7 - 1)^2 = 0.09, (0.4 - 0)^2 = 0.16 => mean = 0.125
        # Residuals: -0.3, +0.4 => mean = +0.05
        fe = res["forecast_error"]
        self.assertEqual(fe["n_scored"], 2)
        self.assertAlmostEqual(fe["mean_brier"], 0.125, places=12)
        self.assertAlmostEqual(fe["mean_residual"], 0.05, places=12)
        self.assertEqual(fe["excluded_counts"]["ERROR"], 1)
        self.assertEqual(fe["excluded_counts"]["UNRESOLVED"], 1)
        self.assertEqual(len(fe["calibration_handoff_rows"]), 2)
        by_fc = {r["forecast_id"]: r for r in fe["calibration_handoff_rows"]}
        self.assertEqual(by_fc["FC_SYN_A_M1"]["action"], "REJECT")
        self.assertAlmostEqual(by_fc["FC_SYN_A_M1"]["brier_term"], 0.09, places=12)
        self.assertAlmostEqual(
            by_fc["FC_SYN_A_M1"]["log_loss_term"], -math.log(0.7), places=12
        )
        self.assertAlmostEqual(by_fc["FC_SYN_B_M1"]["brier_term"], 0.16, places=12)
        self.assertAlmostEqual(
            by_fc["FC_SYN_B_M1"]["log_loss_term"], -math.log(0.6), places=12
        )

        # 2. Conditional PnL error (strictly separate from probability error)
        # FC_SYN_A_M1: expected 0.02 vs realized 0.03 => return_error = -0.01, capital_slice = 40000 => -400 TWD
        # FC_SYN_B_M1: expected -0.01 vs realized 0.00 => return_error = -0.01, capital_slice = 40000 => -400 TWD
        ce = res["conditional_pnl_error"]
        self.assertEqual(ce["n_evaluated"], 2)
        self.assertAlmostEqual(ce["mean_return_error"], -0.01, places=12)
        self.assertAlmostEqual(ce["mean_abs_return_error"], 0.01, places=12)
        ce_by_fc = {r["forecast_id"]: r for r in ce["rows"]}
        self.assertAlmostEqual(ce_by_fc["FC_SYN_A_M1"]["pnl_error_ccy"], -400.0, places=9)
        self.assertAlmostEqual(ce_by_fc["FC_SYN_B_M1"]["pnl_error_ccy"], -400.0, places=9)
        self.assertEqual(len(ce["unvalued_or_missing_rows"]), 1)
        self.assertEqual(ce["unvalued_or_missing_rows"][0]["event_id"], "EVT_SYN_C_MISSING_QUOTE")

        # 3. Policy exclusion effect (matched capital=100000, currency=TWD, c=0.001 entry & exit, cash=0)
        pe = res["policy_exclusion_effect"]
        self.assertEqual(pe["valuation_status"], "MATCHED_ARMS_VALUED_WITH_SEPARATE_UNVALUED")
        self.assertAlmostEqual(pe["weight_reconciliation"]["total_weight"], 1.0, places=12)

        # Selected arm: SYN_B (w=0.4, r=0.0) + cash (w=0.6, r=0.0)
        # gross = 0.0
        # leg_end = 0.4 * 0.999 * 1.0 * 0.999 = 0.3992004
        # net = 0.3992004 + 0.6 - 1.0 = -0.0007996
        sel = pe["selected_arm"]
        self.assertEqual(sel["valuation_status"], "COMPLETE_VALUED")
        self.assertAlmostEqual(sel["gross_return"], 0.0, places=12)
        self.assertAlmostEqual(sel["net_return"], -0.0007996, places=12)
        self.assertAlmostEqual(sel["cost_drag"], 0.0007996, places=12)
        self.assertAlmostEqual(sel["end_capital"], 99920.04, places=8)

        # Unselected arm: SYN_A (w=0.4, r=0.03) + cash (w=0.6, r=0.0)
        # gross = 0.4 * 0.03 = 0.012
        # leg_end = 0.4 * 0.999 * 1.03 * 0.999 = 0.411176412
        # net = 0.411176412 + 0.6 - 1.0 = 0.011176412
        unsel = pe["unselected_arm"]
        self.assertEqual(unsel["valuation_status"], "COMPLETE_VALUED")
        self.assertAlmostEqual(unsel["gross_return"], 0.012, places=12)
        self.assertAlmostEqual(unsel["net_return"], 0.011176412, places=12)
        self.assertAlmostEqual(unsel["cost_drag"], 0.012 - 0.011176412, places=12)
        self.assertAlmostEqual(unsel["end_capital"], 101117.6412, places=8)

        # Spread = selected_net - unselected_net
        expected_spread = -0.0007996 - 0.011176412
        self.assertAlmostEqual(pe["exclusion_spread_net_return"], expected_spread, places=12)
        self.assertAlmostEqual(pe["exclusion_spread_gross_return"], -0.012, places=12)

        # Deferred/no-decision arm keeps SYN_C explicitly as PARTIAL_UNVALUED (never zeroed!)
        other = pe["deferred_or_no_decision_arm"]
        self.assertEqual(other["valuation_status"], "PARTIAL_UNVALUABLE")
        self.assertIsNone(other["gross_return"])
        self.assertIsNone(other["net_return"])
        self.assertEqual(len(other["unvalued_rows"]), 1)
        self.assertEqual(other["unvalued_rows"][0]["event_id"], "EVT_SYN_C_MISSING_QUOTE")
        self.assertEqual(len(pe["unvalued_rows"]), 1)

        # 4. Actual PERF reference strictly isolated and read-only
        perf = res["actual_performance_reference"]
        self.assertEqual(perf["status"], "READ_ONLY_PERF_REFERENCE")
        self.assertIs(perf["ledger_mutated"], False)
        self.assertAlmostEqual(perf["net_return"], 0.005, places=12)

    def test_delisted_or_missing_quote_in_selected_arm_blocks_spread(self):
        # Put SYN_C into the selected arm via a modified minimal replay (re-signed digest)
        replay = copy.deepcopy(self.replay)
        ev_c = next(e for e in replay["events"] if e["event_id"] == "EVT_SYN_C_MISSING_QUOTE")
        ev_c["forecasts"]["SYN_MODEL_A"]["decision"] = {
            "decision_id": "DEC_SYN_C_M1",
            "action": "INCLUDE",
            "policy_version": "POLICY_SYN_V1",
            "reason_code": "TEST_INCLUDE_DELISTED",
            "decided_at": "2026-12-01T05:50:00Z",
        }
        body = {k: v for k, v in replay.items() if k != "reproducible_digest"}
        replay["reproducible_digest"] = reg_mod.sha256_hex(body)

        mut = copy.deepcopy(self.fixture)
        mut["observations"][2]["status"] = "DELISTED"
        res = self._run(replay=replay, fixture=mut)

        pe = res["policy_exclusion_effect"]
        self.assertEqual(pe["selected_arm"]["valuation_status"], "PARTIAL_UNVALUABLE")
        self.assertIsNone(pe["selected_arm"]["net_return"])
        self.assertIsNone(pe["exclusion_spread_net_return"])
        self.assertEqual(pe["selected_arm"]["unvalued_rows"][0]["status"], "DELISTED")

    def test_unmatched_and_tampered_inputs_rejected(self):
        # Tampered P0 replay digest
        bad_replay = copy.deepcopy(self.replay)
        bad_replay["reproducible_digest"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "REPLAY_DIGEST_MISMATCH"):
            self._run(replay=bad_replay)

        # Tampered portfolio spec_hash
        mut = copy.deepcopy(self.fixture)
        mut["portfolio_spec"]["initial_capital"] = 200000.0
        with self.assertRaisesRegex(ValueError, "SPEC_HASH_MISMATCH"):
            self._run(fixture=mut)

        def resign_spec(f):
            spec = f["portfolio_spec"]
            spec["spec_hash"] = reg_mod.sha256_hex({k: v for k, v in spec.items() if k != "spec_hash"})

        # Retroactive spec freeze (after cutoff)
        mut = copy.deepcopy(self.fixture)
        mut["portfolio_spec"]["frozen_at"] = "2026-12-01T06:00:01Z"
        resign_spec(mut)
        with self.assertRaisesRegex(ValueError, "SPEC_FROZEN_AFTER_CUTOFF"):
            self._run(fixture=mut)

        # Currency mismatch
        mut = copy.deepcopy(self.fixture)
        mut["portfolio_spec"]["currency"] = "USD"
        resign_spec(mut)
        with self.assertRaisesRegex(ValueError, "CURRENCY_MISMATCH"):
            self._run(fixture=mut)

        # Weights sum > 1
        mut = copy.deepcopy(self.fixture)
        mut["portfolio_spec"]["weights"]["EVT_SYN_A_POS"] = 0.7
        resign_spec(mut)
        with self.assertRaisesRegex(ValueError, "WEIGHTS_EXCEED_ONE"):
            self._run(fixture=mut)

        # Missing quote coerced to 0.0 return must be rejected
        mut = copy.deepcopy(self.fixture)
        mut["observations"][2]["total_return"] = 0.0
        with self.assertRaisesRegex(ValueError, "UNVALUED_RETURN_MUST_BE_NULL"):
            self._run(fixture=mut)

        # Valued return contradicting RESOLVED outcome (SYN_A y=1 cannot have -0.02 return)
        mut = copy.deepcopy(self.fixture)
        mut["observations"][0]["total_return"] = -0.02
        with self.assertRaisesRegex(ValueError, "OBSERVATION_OUTCOME_MISMATCH"):
            self._run(fixture=mut)

        # Observation before target_at
        mut = copy.deepcopy(self.fixture)
        mut["observations"][0]["observed_at"] = "2026-12-08T05:59:59Z"
        with self.assertRaisesRegex(ValueError, "OBSERVATION_TIME_INVALID"):
            self._run(fixture=mut)

        # PERF reference claiming ledger mutation must be rejected
        mut = copy.deepcopy(self.fixture)
        mut["perf_reference"]["mutates_ledger"] = True
        with self.assertRaisesRegex(ValueError, "PERF_REFERENCE_MUTATION_FORBIDDEN"):
            self._run(fixture=mut)

    def test_boundary_probability_skips_log_loss_without_fake_epsilon(self):
        replay = copy.deepcopy(self.replay)
        ev_a = next(e for e in replay["events"] if e["event_id"] == "EVT_SYN_A_POS")
        ev_a["forecasts"]["SYN_MODEL_A"]["p"] = 1.0
        body = {k: v for k, v in replay.items() if k != "reproducible_digest"}
        replay["reproducible_digest"] = reg_mod.sha256_hex(body)
        res = self._run(replay=replay)
        by_fc = {r["forecast_id"]: r for r in res["forecast_error"]["calibration_handoff_rows"]}
        self.assertEqual(by_fc["FC_SYN_A_M1"]["brier_term"], 0.0)
        self.assertIsNone(by_fc["FC_SYN_A_M1"]["log_loss_term"])
        self.assertEqual(by_fc["FC_SYN_A_M1"]["log_loss_status"], "BOUNDARY_P_CLIP_DISABLED")

    def test_cli_offline_deterministic_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / "attr1.json"
            out2 = Path(tmp) / "attr2.json"
            cmd = [
                sys.executable,
                str(SCRIPTS / "agent_forecast_attribution.py"),
                "--registry", str(P0_FIXTURE),
                "--as-of", "2026-12-08T08:00:00Z",
                "--spec", str(P1_FIXTURE),
            ]
            r1 = subprocess.run(cmd + ["--out", str(out1)], capture_output=True, text=True)
            r2 = subprocess.run(cmd + ["--out", str(out2)], capture_output=True, text=True)
            self.assertEqual(r1.returncode, 0, msg=r1.stderr)
            self.assertEqual(r2.returncode, 0, msg=r2.stderr)
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            payload = json.loads(out1.read_text(encoding="utf-8"))
            self.assertEqual(payload["contract"], "forecast.attribution.v1")
            self.assertIs(payload["ledger_mutated"], False)

    def test_non_zero_threshold_rule_skips_hardcoded_gt_zero_check(self):
        # AS-02: For a custom rule (e.g., TOTAL_RETURN_GT_2PCT), y=0 with total_return=+0.01 is valid.
        proto = reg_mod.sha256_hex({"rule": "TOTAL_RETURN_GT_2PCT", "threshold": 0.02})
        uh = reg_mod.compute_universe_hash(
            universe_id="UNIV_CUSTOM_RULE",
            protocol_hash=proto,
            frozen_at="2026-12-01T05:30:00Z",
            event_ids=["EVT_THR"],
            expected_model_versions=["MODEL_X"],
        )
        records = [
            {
                "contract": "forecast.v1",
                "record_type": "UNIVERSE",
                "universe_id": "UNIV_CUSTOM_RULE",
                "protocol_hash": proto,
                "frozen_at": "2026-12-01T05:30:00Z",
                "event_ids": ["EVT_THR"],
                "expected_model_versions": ["MODEL_X"],
                "universe_hash": uh,
            },
            {
                "contract": "forecast.v1",
                "record_type": "EVENT",
                "event_id": "EVT_THR",
                "universe_id": "UNIV_CUSTOM_RULE",
                "asset_id": "SYN_THR",
                "event_definition": {
                    "asset_id": "SYN_THR",
                    "metric": "total_return_index",
                    "rule": "TOTAL_RETURN_GT_2PCT",
                    "threshold": 0.02,
                },
                "currency": "TWD",
                "calendar": "SYN_TRADING",
                "cutoff": "2026-12-01T06:00:00Z",
                "horizon": "5TD",
                "target_at": "2026-12-08T06:00:00Z",
                "source_id": "SYN_FEED",
                "protocol_hash": proto,
            },
            {
                "contract": "forecast.v1",
                "record_type": "FORECAST",
                "forecast_id": "FC_THR",
                "event_id": "EVT_THR",
                "model_version": "MODEL_X",
                "input_hash": reg_mod.sha256_hex({"event": "EVT_THR"}),
                "available_at": "2026-12-01T05:35:00Z",
                "issued_at": "2026-12-01T05:40:00Z",
                "status": "FORECAST",
                "p": 0.4,
                "reason_code": "OK",
            },
            {
                "contract": "forecast.v1",
                "record_type": "DECISION",
                "decision_id": "DEC_THR",
                "forecast_id": "FC_THR",
                "policy_version": "POL_V1",
                "action": "INCLUDE",
                "reason_code": "WITHIN_LIMIT",
                "decided_at": "2026-12-01T05:50:00Z",
                "cost_model": "COST_ZERO",
                "benchmark_id": "BMK_CASH",
            },
            {
                "contract": "forecast.v1",
                "record_type": "OUTCOME",
                "event_id": "EVT_THR",
                "outcome_version": 1,
                "observed_at": "2026-12-08T07:00:00Z",
                "source_hash": reg_mod.sha256_hex({"y": 0, "r": 0.01}),
                "resolution": "RESOLVED",
                "y": 0,
                "reason_code": "SETTLED",
                "base_index": 100.0,
                "target_index": 101.0,
            },
        ]
        reg = reg_mod.ForecastRegistry()
        reg.ingest_all(records)
        replay = reg.replay_as_of("2026-12-08T08:00:00Z")
        spec = {
            "contract": "forecast.attribution.v1",
            "spec_id": "SPEC_CUSTOM_RULE",
            "protocol_hash": proto,
            "model_version": "MODEL_X",
            "frozen_at": "2026-12-01T05:35:00Z",
            "cutoff": "2026-12-01T06:00:00Z",
            "target_at": "2026-12-08T06:00:00Z",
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
                "cash_asset_id": "BMK_CASH",
                "cash_return": 0.0,
            },
            "weights": {"EVT_THR": 1.0},
        }
        spec["spec_hash"] = reg_mod.sha256_hex(spec)
        obs = [{
            "event_id": "EVT_THR",
            "observed_at": "2026-12-08T07:00:00Z",
            "status": "VALUED",
            "total_return": 0.01,
            "currency": "TWD",
            "source_hash": reg_mod.sha256_hex({"y": 0, "r": 0.01}),
        }]
        res = self.mod.evaluate_attribution(replay, spec, obs)
        self.assertEqual(res["forecast_error"]["n_scored"], 1)
        self.assertAlmostEqual(res["forecast_error"]["mean_brier"], 0.16, places=12)
        self.assertAlmostEqual(res["policy_exclusion_effect"]["selected_arm"]["gross_return"], 0.01, places=12)

        # Negative control: TOTAL_RETURN_GT_ZERO must still reject y=0 with total_return=+0.01.
        mut_replay = copy.deepcopy(replay)
        for item in mut_replay["event_stream"]:
            if item.get("record_type") == "EVENT" and item.get("event_id") == "EVT_THR":
                item["event_definition"] = dict(item["event_definition"], rule="TOTAL_RETURN_GT_ZERO")
        mut_replay["reproducible_digest"] = reg_mod.sha256_hex(
            {k: v for k, v in mut_replay.items() if k != "reproducible_digest"}
        )
        with self.assertRaisesRegex(ValueError, "OBSERVATION_OUTCOME_MISMATCH"):
            self.mod.evaluate_attribution(mut_replay, spec, obs)


if __name__ == "__main__":
    unittest.main()
