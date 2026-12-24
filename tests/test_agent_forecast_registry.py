import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FIXTURE = ROOT / "tests" / "fixtures" / "agent_forecast_registry_v1.jsonl"
sys.path.insert(0, str(SCRIPTS))


def load_fixture_records():
    return [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines() if line.strip()]


class TestAgentForecastRegistry(unittest.TestCase):
    def setUp(self):
        import agent_forecast_registry as mod

        self.mod = mod
        self.records = load_fixture_records()

    def _build_registry(self, records=None):
        reg = self.mod.ForecastRegistry()
        reg.ingest_all(self.records if records is None else records)
        return reg

    def test_fixture_replay_before_freeze_after_cutoff_and_after_settlement(self):
        reg = self._build_registry()

        # Before universe freeze: nothing visible yet
        pre = reg.replay_as_of("2026-12-01T05:00:00Z")
        self.assertEqual(pre["frozen_universe"], [])
        self.assertEqual(pre["events"], [])
        self.assertEqual(pre["status_counts"]["forecast"], {
            "FORECAST": 0, "ABSTAIN": 0, "NO_DATA": 0, "ERROR": 0, "MISSING": 0,
        })
        self.assertEqual(pre["performance_quality"], "NOT_MEASURED")

        # After cutoff, before target_at: forecasts & decisions visible, outcomes still PENDING
        mid = reg.replay_as_of("2026-12-02T00:00:00Z")
        self.assertEqual(len(mid["frozen_universe"]), 1)
        self.assertEqual(len(mid["events"]), 3)
        self.assertEqual(mid["status_counts"]["forecast"], {
            "FORECAST": 2, "ABSTAIN": 1, "NO_DATA": 1, "ERROR": 1, "MISSING": 1,
        })
        self.assertEqual(mid["status_counts"]["decision"], {
            "INCLUDE": 1, "REJECT": 1, "DEFER": 1, "NO_DECISION": 3,
        })
        self.assertEqual(mid["status_counts"]["resolution"], {
            "PENDING": 3, "RESOLVED": 0, "UNRESOLVED": 0,
        })
        self.assertEqual(mid["status_counts"]["scorable_rejected_forecasts"], 1)
        self.assertEqual(mid["status_counts"]["scorable_resolved_forecasts"], 0)

        # After settlement: SYN_A -> y=1 (still scorable despite REJECT!), SYN_B -> y=0, SYN_C -> UNRESOLVED
        post = reg.replay_as_of("2026-12-08T08:00:00Z")
        by_event = {e["event_id"]: e for e in post["events"]}

        syn_a = by_event["EVT_SYN_A_POS"]
        self.assertEqual(syn_a["outcome"]["resolution"], "RESOLVED")
        self.assertEqual(syn_a["outcome"]["y"], 1)
        self.assertEqual(syn_a["outcome"]["outcome_version"], 1)
        fc_a_m1 = syn_a["forecasts"]["SYN_MODEL_A"]
        self.assertEqual(fc_a_m1["status"], "FORECAST")
        self.assertEqual(fc_a_m1["p"], 0.7)
        self.assertEqual(fc_a_m1["decision"]["action"], "REJECT")
        self.assertEqual(fc_a_m1["decision"]["reason_code"], "CONCENTRATION_LIMIT")
        self.assertTrue(fc_a_m1["scorable"])
        fc_a_m2 = syn_a["forecasts"]["SYN_MODEL_B"]
        self.assertEqual(fc_a_m2["status"], "ABSTAIN")
        self.assertIsNone(fc_a_m2["p"])
        self.assertFalse(fc_a_m2["scorable"])

        syn_b = by_event["EVT_SYN_B_FLAT"]
        self.assertEqual(syn_b["outcome"]["resolution"], "RESOLVED")
        self.assertEqual(syn_b["outcome"]["y"], 0)
        self.assertEqual(syn_b["forecasts"]["SYN_MODEL_B"]["status"], "NO_DATA")
        self.assertIsNone(syn_b["forecasts"]["SYN_MODEL_B"]["p"])

        syn_c = by_event["EVT_SYN_C_MISSING_QUOTE"]
        self.assertEqual(syn_c["outcome"]["resolution"], "UNRESOLVED")
        self.assertIsNone(syn_c["outcome"]["y"])
        self.assertEqual(syn_c["forecasts"]["SYN_MODEL_A"]["status"], "ERROR")
        self.assertIsNone(syn_c["forecasts"]["SYN_MODEL_A"]["p"])
        self.assertEqual(syn_c["forecasts"]["SYN_MODEL_B"]["status"], "MISSING")
        self.assertIsNone(syn_c["forecasts"]["SYN_MODEL_B"]["p"])

        self.assertEqual(post["status_counts"]["resolution"], {
            "PENDING": 0, "RESOLVED": 2, "UNRESOLVED": 1,
        })
        self.assertEqual(post["status_counts"]["scorable_rejected_forecasts"], 1)
        self.assertEqual(post["status_counts"]["scorable_resolved_forecasts"], 2)
        self.assertEqual(post["performance_quality"], "NOT_MEASURED")
        self.assertTrue(post["research_only"])
        for perm in (
            "execution_permission",
            "ranking_permission",
            "ledger_write_permission",
            "pit_permission",
            "provider_permission",
            "automatic_retry_permission",
        ):
            self.assertIs(post[perm], False)

        # Deterministic digest across timezone equivalent as_of
        post_tpe = reg.replay_as_of("2026-12-08T16:00:00+08:00")
        self.assertEqual(post["reproducible_digest"], post_tpe["reproducible_digest"])
        self.assertEqual(post, post_tpe)

    def test_settle_total_return_binary(self):
        settle = self.mod.settle_total_return_binary
        res_pos = settle(100.0, 103.0, observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z")
        self.assertEqual((res_pos["resolution"], res_pos["y"]), ("RESOLVED", 1))

        res_flat = settle(100.0, 100.0, observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z")
        self.assertEqual((res_flat["resolution"], res_flat["y"]), ("RESOLVED", 0))

        res_neg = settle(100.0, 97.0, observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z")
        self.assertEqual((res_neg["resolution"], res_neg["y"]), ("RESOLVED", 0))

        res_miss = settle(100.0, None, observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z")
        self.assertEqual((res_miss["resolution"], res_miss["y"]), ("UNRESOLVED", None))

        res_delist = settle(100.0, 0.0, observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z", delisted=True)
        self.assertEqual((res_delist["resolution"], res_delist["y"]), ("UNRESOLVED", None))

        res_early = settle(100.0, 103.0, observed_at="2026-12-08T05:59:59Z", target_at="2026-12-08T06:00:00Z")
        self.assertEqual((res_early["resolution"], res_early["y"]), ("PENDING", None))

        res_nan = settle(100.0, float("nan"), observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z")
        self.assertEqual((res_nan["resolution"], res_nan["y"]), ("UNRESOLVED", None))

        with self.assertRaises(ValueError):
            settle(100.0, 103.0, observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z", currency_match=False)
        with self.assertRaises(ValueError):
            settle(0.0, 103.0, observed_at="2026-12-08T07:00:00Z", target_at="2026-12-08T06:00:00Z")

    def test_future_revision_does_not_perturb_past_replay(self):
        base_reg = self._build_registry()
        rev_records = list(self.records) + [
            {
                "contract": "forecast.v1",
                "record_type": "OUTCOME",
                "event_id": "EVT_SYN_B_FLAT",
                "outcome_version": 2,
                "supersedes": 1,
                "revision_reason": "Vendor adjusted total return index dividend factor",
                "observed_at": "2026-12-09T07:00:00Z",
                "source_hash": "b" * 64,
                "resolution": "RESOLVED",
                "y": 1,
                "reason_code": "PRICE_REVISION",
                "base_index": 100.0,
                "target_index": 100.5,
            },
            {
                "contract": "forecast.v1",
                "record_type": "OUTCOME",
                "event_id": "EVT_SYN_C_MISSING_QUOTE",
                "outcome_version": 2,
                "supersedes": 1,
                "revision_reason": "Delisting confirmed with no terminal cash quote",
                "observed_at": "2026-12-10T07:00:00Z",
                "source_hash": "c" * 64,
                "resolution": "UNRESOLVED",
                "y": None,
                "reason_code": "DELISTED",
                "base_index": 100.0,
                "target_index": None,
            },
        ]
        rev_reg = self._build_registry(rev_records)

        # Past as_of must be bit-for-bit identical!
        self.assertEqual(
            base_reg.replay_as_of("2026-12-08T08:00:00Z"),
            rev_reg.replay_as_of("2026-12-08T08:00:00Z"),
        )
        # Future as_of sees v2 revision
        later = rev_reg.replay_as_of("2026-12-10T08:00:00Z")
        by_event = {e["event_id"]: e for e in later["events"]}
        self.assertEqual(by_event["EVT_SYN_B_FLAT"]["outcome"]["outcome_version"], 2)
        self.assertEqual(by_event["EVT_SYN_B_FLAT"]["outcome"]["y"], 1)
        self.assertEqual(by_event["EVT_SYN_B_FLAT"]["outcome"]["supersedes"], 1)
        self.assertEqual(by_event["EVT_SYN_C_MISSING_QUOTE"]["outcome"]["outcome_version"], 2)
        self.assertEqual(by_event["EVT_SYN_C_MISSING_QUOTE"]["outcome"]["resolution"], "UNRESOLVED")
        self.assertIsNone(by_event["EVT_SYN_C_MISSING_QUOTE"]["outcome"]["y"])

    def test_idempotent_resend_and_timezone_equivalence(self):
        reg = self._build_registry()
        dup_fc = dict(next(r for r in self.records if r.get("forecast_id") == "FC_SYN_A_M1"))
        dup_fc["issued_at"] = "2026-12-01T13:40:00+08:00"  # same instant as 05:40:00Z
        dup_outcome = dict(next(r for r in self.records if r["record_type"] == "OUTCOME"))
        dup_uni = dict(self.records[0])
        dup_uni["frozen_at"] = "2026-12-01T05:30:00Z"

        self.assertEqual(reg.ingest(dup_uni), "DUPLICATE_IGNORED")
        self.assertEqual(reg.ingest(dup_fc), "DUPLICATE_IGNORED")
        self.assertEqual(reg.ingest(dup_outcome), "DUPLICATE_IGNORED")
        self.assertEqual(reg.duplicates_ignored, 3)

        replay = reg.replay_as_of("2026-12-08T08:00:00Z")
        self.assertEqual(len(replay["event_stream"]), len(self.records))
        self.assertEqual(replay["status_counts"]["duplicates_ignored"], 3)

    def test_conflicts_and_tampering_rejected(self):
        reg = self._build_registry()

        # Conflict: changed probability for same forecast
        bad_fc = dict(next(r for r in self.records if r.get("forecast_id") == "FC_SYN_A_M1"))
        bad_fc["p"] = 0.8
        with self.assertRaisesRegex(ValueError, "FORECAST_CONFLICT"):
            reg.ingest(bad_fc)

        # Conflict: different forecast_id for same (event_id, model_version, protocol_hash)
        dup_slot = dict(next(r for r in self.records if r.get("forecast_id") == "FC_SYN_A_M1"))
        dup_slot["forecast_id"] = "FC_SYN_A_M1_ALT"
        with self.assertRaisesRegex(ValueError, "FORECAST_CONFLICT"):
            reg.ingest(dup_slot)

        # Conflict: overwrite outcome v1 without revision
        bad_out = dict(next(r for r in self.records if r["record_type"] == "OUTCOME"))
        bad_out["y"] = 0
        bad_out["target_index"] = 99.0
        with self.assertRaisesRegex(ValueError, "OUTCOME_CONFLICT"):
            reg.ingest(bad_out)

        # Revision without supersedes or reason
        bad_rev = dict(next(r for r in self.records if r["record_type"] == "OUTCOME"))
        bad_rev["outcome_version"] = 2
        bad_rev["observed_at"] = "2026-12-09T07:00:00Z"
        with self.assertRaisesRegex(ValueError, "OUTCOME_REVISION_INVALID"):
            reg.ingest(bad_rev)

        # Revision jumping version 1 -> 3
        bad_jump = dict(bad_rev, supersedes=2, revision_reason="skip version")
        with self.assertRaisesRegex(ValueError, "OUTCOME_REVISION_INVALID"):
            reg.ingest(bad_jump)

        # Revision observed earlier than superseded version
        bad_backtime = dict(bad_rev, supersedes=1, revision_reason="backdated", observed_at="2026-12-08T06:30:00Z")
        with self.assertRaisesRegex(ValueError, "OUTCOME_REVISION_TIME_INVALID"):
            reg.ingest(bad_backtime)

        # Conflict: decision mutation
        bad_dec = dict(next(r for r in self.records if r["record_type"] == "DECISION"))
        bad_dec["action"] = "INCLUDE"
        with self.assertRaisesRegex(ValueError, "DECISION_CONFLICT"):
            reg.ingest(bad_dec)

    def test_temporal_and_universe_guards(self):
        # Forecast before universe freeze
        no_uni = [r for r in self.records if r["record_type"] != "UNIVERSE"]
        with self.assertRaisesRegex(ValueError, "UNIVERSE_NOT_FROZEN"):
            self._build_registry(no_uni)

        # Forecast appended before UNIVERSE record in stream
        reordered = list(self.records)
        uni = reordered.pop(0)
        reordered.append(uni)
        with self.assertRaisesRegex(ValueError, "UNIVERSE_NOT_FROZEN"):
            self._build_registry(reordered)

        # Tampered universe_hash
        bad_uni = [dict(r) for r in self.records]
        bad_uni[0]["universe_hash"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "UNIVERSE_HASH_MISMATCH"):
            self._build_registry(bad_uni)

        # Naive timestamp (no timezone)
        naive_fc = [dict(r) for r in self.records]
        naive_fc[4]["issued_at"] = "2026-12-01T05:40:00"
        with self.assertRaisesRegex(ValueError, "TIMEZONE_REQUIRED"):
            self._build_registry(naive_fc)

        # Future input: available_at > issued_at
        future_in = [dict(r) for r in self.records]
        future_in[4]["available_at"] = "2026-12-01T05:45:00Z"
        with self.assertRaisesRegex(ValueError, "FORECAST_TIME_INVALID"):
            self._build_registry(future_in)

        # Late forecast: issued_at > cutoff
        late_fc = [dict(r) for r in self.records]
        late_fc[4]["issued_at"] = "2026-12-01T06:00:01Z"
        with self.assertRaisesRegex(ValueError, "FORECAST_TIME_INVALID"):
            self._build_registry(late_fc)

        # Decision before forecast or after cutoff
        early_dec = [dict(r) for r in self.records]
        early_dec[9]["decided_at"] = "2026-12-01T05:39:59Z"
        with self.assertRaisesRegex(ValueError, "DECISION_TIME_INVALID"):
            self._build_registry(early_dec)

        late_dec = [dict(r) for r in self.records]
        late_dec[9]["decided_at"] = "2026-12-01T06:00:01Z"
        with self.assertRaisesRegex(ValueError, "DECISION_TIME_INVALID"):
            self._build_registry(late_dec)

        # Premature settlement: observed_at < target_at
        early_out = [dict(r) for r in self.records]
        early_out[12]["observed_at"] = "2026-12-08T05:59:59Z"
        with self.assertRaisesRegex(ValueError, "OUTCOME_TIME_INVALID"):
            self._build_registry(early_out)

    def test_status_probability_and_outcome_value_guards(self):
        base = [dict(r) for r in self.records]

        # FORECAST invalid p values
        for bad_p in (None, -0.01, 1.01, float("nan"), float("inf"), True, False, "0.7"):
            mut = [dict(r) for r in base]
            mut[4]["p"] = bad_p
            with self.assertRaisesRegex(ValueError, "PROBABILITY_INVALID"):
                self._build_registry(mut)

        # ABSTAIN / NO_DATA / ERROR must have p=None (no 0.5 imputation!)
        for idx, status in ((5, "ABSTAIN"), (7, "NO_DATA"), (8, "ERROR")):
            mut = [dict(r) for r in base]
            self.assertEqual(mut[idx]["status"], status)
            mut[idx]["p"] = 0.5
            with self.assertRaisesRegex(ValueError, "PROBABILITY_MUST_BE_NULL"):
                self._build_registry(mut)

        # MISSING cannot be ingested directly
        mut_missing = [dict(r) for r in base]
        mut_missing[5]["status"] = "MISSING"
        with self.assertRaisesRegex(ValueError, "FORECAST_STATUS_INVALID"):
            self._build_registry(mut_missing)

        # RESOLVED requires integer binary y (no bool, float, None, 2)
        for bad_y in (None, True, False, 0.5, 2, -1):
            mut = [dict(r) for r in base]
            mut[12]["y"] = bad_y
            with self.assertRaisesRegex(ValueError, "OUTCOME_Y_INVALID"):
                self._build_registry(mut)

        # UNRESOLVED / PENDING must have y=None
        mut_unres = [dict(r) for r in base]
        mut_unres[14]["y"] = 0
        with self.assertRaisesRegex(ValueError, "OUTCOME_Y_MUST_BE_NULL"):
            self._build_registry(mut_unres)

        # Outcome contradicting base_index / target_index (100 -> 100 claiming y=1)
        mut_flat = [dict(r) for r in base]
        mut_flat[13]["y"] = 1
        with self.assertRaisesRegex(ValueError, "OUTCOME_VALUE_MISMATCH"):
            self._build_registry(mut_flat)

        # RESOLVED outcome with explicit target_index=None contradicts missing quote
        mut_null_target = [dict(r) for r in base]
        mut_null_target[12]["target_index"] = None
        with self.assertRaisesRegex(ValueError, "OUTCOME_VALUE_MISMATCH"):
            self._build_registry(mut_null_target)

    def test_load_jsonl_rejects_duplicate_keys_and_nan(self):
        with tempfile.TemporaryDirectory() as tmp:
            dup_path = Path(tmp) / "dup.jsonl"
            dup_path.write_text('{"contract":"forecast.v1","contract":"forecast.v1"}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "DUPLICATE_JSON_KEY"):
                self.mod.load_jsonl(dup_path)

            nan_path = Path(tmp) / "nan.jsonl"
            nan_path.write_text('{"contract":"forecast.v1","p":NaN}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "NON_STANDARD_JSON_CONSTANT"):
                self.mod.load_jsonl(nan_path)

    def test_cli_offline_replay_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / "replay1.json"
            out2 = Path(tmp) / "replay2.json"
            cmd = [
                sys.executable,
                str(SCRIPTS / "agent_forecast_registry.py"),
                "--input", str(FIXTURE),
                "--as-of", "2026-12-08T08:00:00Z",
            ]
            r1 = subprocess.run(cmd + ["--out", str(out1)], capture_output=True, text=True)
            r2 = subprocess.run(cmd + ["--out", str(out2)], capture_output=True, text=True)
            self.assertEqual(r1.returncode, 0, msg=r1.stderr)
            self.assertEqual(r2.returncode, 0, msg=r2.stderr)
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            payload = json.loads(out1.read_text(encoding="utf-8"))
            self.assertEqual(payload["contract"], "forecast.v1")
            self.assertEqual(payload["performance_quality"], "NOT_MEASURED")
            self.assertEqual(payload["status_counts"]["scorable_resolved_forecasts"], 2)


if __name__ == "__main__":
    unittest.main()
