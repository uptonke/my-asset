"""Synthetic captured evidence through the actual existing Node worker."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from aos.provider_contract import ContractError
from aos.quant_tool_registry import TOOL_VERSION
from aos.quant_tool_adapters import read_captured_evidence, MANIFEST_VERSION

NOW = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
DAY = "2026-12-12"
DECISION = "2026-12-13T10:00:00Z"
OWNER = "fixture-owner"


def packet():
    return {"version": MANIFEST_VERSION, "owner_scope": OWNER,
            "anchor_date": DAY, "available_at": "2026-12-13T08:00:00Z",
            "source_mode": "SYNTHETIC_CAPTURE", "canonical_version": "AGENT_EVIDENCE_V190GH",
            "registry": {}, "provenance": {}}


def add(p, mid, value, unit, version, digest="a", **scope):
    p["registry"][mid] = {"id": mid, "value": value, "unit": unit}
    p["provenance"][mid] = {"as_of": DAY, "generated_at": "2026-12-12T12:00:00Z",
                            "source_version": version, "source_sha256": digest * 64, **scope}


def capital():
    p = packet()
    for mid, value, unit in (("PORT_NAV", 110, "TWD"), ("PORT_CASH", 20, "TWD"),
                             ("HOLD_COUNT", 1, ""), ("HOLD_MAX_WEIGHT", 81.8, "%")):
        add(p, mid, value, unit, "RECORDED_AUTOMATED_RECONCILED")
    return p


class AdapterTests(unittest.TestCase):
    def read(self, p, ids=("PORT_NAV",), name="get_portfolio_snapshot", **overrides):
        raw = json.dumps(p, allow_nan=False)
        digest = sha256(raw.encode()).hexdigest()
        args = {"tool_version": TOOL_VERSION, "anchor_date": DAY, "decision_at": DECISION,
                "source_manifest_sha256": digest, "metric_ids": list(ids)}
        kwargs = {"approved_names": (name,), "now": NOW, "expected_owner_scope": OWNER,
                  "expected_manifest_sha256": digest}
        kwargs.update(overrides)
        return read_captured_evidence(name, args, raw, **kwargs)

    def test_capital_and_no_authority(self):
        r = self.read(capital(), ("PORT_CASH", "PORT_NAV"))
        self.assertEqual(r["status"], "ALL_CANDIDATES")
        self.assertEqual([x["value"] for x in r["rows"]], [20, 110])
        self.assertTrue(r["manifest_bytes_matched"])
        for k in ("source_authenticated", "pit_certified", "statistical_eligibility_certified",
                  "recomputed", "provider_permission", "live_call_authorized",
                  "execution_permission", "ledger_write_permission", "model_promotion_enabled"):
            self.assertIs(r[k], False)

    def test_missing_and_zero_distinct(self):
        p = packet()
        add(p, "PORT_CASH", 0, "TWD", "RECORDED_AUTOMATED_RECONCILED")
        r = self.read(p, ("PORT_NAV", "PORT_CASH"))
        self.assertEqual(r["status"], "PARTIAL_CANDIDATES")
        self.assertEqual([x["value"] for x in r["rows"]], [None, 0])
        self.assertEqual(r["rows"][0]["status"], "UNAVAILABLE")
        self.assertEqual(r["candidate_count"], 1)

    def test_full_context_conflict_before_projection(self):
        p = capital()
        p["registry"]["PORT_CASH"]["value"] = 111
        r = self.read(p)
        self.assertEqual(r["status"], "NO_CANDIDATE")
        self.assertEqual(r["rows"][0]["reason"], "CAPITAL_IDENTITY_CONFLICT")
        self.assertIsNone(r["rows"][0]["value"])
        p = capital()
        p["provenance"]["PORT_CASH"]["source_sha256"] = "b" * 64
        self.assertEqual(self.read(p)["rows"][0]["reason"], "DEPENDENT_SOURCE_MISMATCH")

    def test_attribution_uses_unlisted_ledger_dependency(self):
        p = capital()
        scope = {"sample_start": "2026-12-05", "sample_end": DAY}
        add(p, "LEDG_NET_EXTERNAL", 5, "TWD", "LEDGER_EXACT_7D_V1", "b", **scope)
        for mid, v in (("ATTR_NAV_CHANGE",10),("ATTR_ACTUAL_PNL",5),("ATTR_UNEXPLAINED",0)):
            add(p, mid, v, "TWD", "NAV_CHANGE_V476_EXACT_7D", "c", **scope)
        r = self.read(p, ("ATTR_NAV_CHANGE",), "attribute_returns")
        self.assertEqual(r["rows"][0]["value"],10)
        self.assertEqual(r["rows"][0]["source"]["sample_start"],"2026-12-05")
        del p["registry"]["LEDG_NET_EXTERNAL"]
        del p["provenance"]["LEDG_NET_EXTERNAL"]
        r = self.read(p, ("ATTR_NAV_CHANGE",), "attribute_returns")
        self.assertEqual(r["rows"][0]["reason"],"DEPENDENCY_UNAVAILABLE")

    def test_canonical_unit_version_scope_and_stale(self):
        for update, reason in (
            ({"source_version":"wrong"}, "PRODUCER_NOT_BOUND"),
            ({"as_of":"2026-12-11"}, "ANCHOR_MISMATCH"),
            ({"source_sha256":"bad"}, "SOURCE_DIGEST_UNAVAILABLE"),
        ):
            p = capital()
            p["provenance"]["PORT_NAV"].update(update)
            self.assertEqual(self.read(p)["rows"][0]["reason"], reason)
        p = capital()
        p["registry"]["PORT_NAV"]["unit"] = "USD"
        self.assertEqual(self.read(p)["rows"][0]["reason"], "INVALID_FACT")
        p = packet()
        add(p, "EFF_SHARPE", 1, "", "CRO_SERVER_V183_RECOMPUTED",
            sample_start="2026-12-05", sample_end=DAY, sample_weeks=2)
        self.assertEqual(self.read(p, ("EFF_SHARPE",), "analyze_performance")["rows"][0]["reason"],
                         "PANEL_SCOPE_INVALID")

    def test_staleness_at_decision(self):
        p = packet()
        p["anchor_date"] = "2026-12-01"
        add(p, "PORT_NAV", 110, "TWD", "RECORDED_AUTOMATED_RECONCILED")
        p["provenance"]["PORT_NAV"].update(as_of="2026-12-01", generated_at="2026-12-01T12:00:00Z")
        raw = json.dumps(p)
        digest = sha256(raw.encode()).hexdigest()
        args = {"tool_version":TOOL_VERSION,"anchor_date":"2026-12-01","decision_at":DECISION,
                "source_manifest_sha256":digest,"metric_ids":["PORT_NAV"]}
        r = read_captured_evidence("get_portfolio_snapshot",args,raw,approved_names=("get_portfolio_snapshot",),
                                   now=NOW,expected_owner_scope=OWNER,expected_manifest_sha256=digest)
        self.assertEqual(r["rows"][0]["reason"],"STALE_SOURCE")

    def test_capture_time_and_identity(self):
        for kwargs, code in (({"expected_owner_scope":"fixture-other"},"EVIDENCE_OWNER_SCOPE"),
                             ({"expected_manifest_sha256":"b"*64},"EVIDENCE_MANIFEST_BINDING"),
                             ({"expected_manifest_sha256":None},"EVIDENCE_MANIFEST_BINDING"),
                             ({"approved_names":()},"TOOL_NOT_APPROVED")):
            with self.assertRaisesRegex(ContractError, code):
                self.read(capital(), **kwargs)
        p = capital()
        p["available_at"] = "2026-12-13T11:00:00Z"
        with self.assertRaisesRegex(ContractError,"EVIDENCE_NOT_AVAILABLE_AT_DECISION"):
            self.read(p)
        p = capital()
        p["provenance"]["PORT_NAV"]["generated_at"] = "2026-12-13T09:00:00Z"
        with self.assertRaisesRegex(ContractError,"EVIDENCE_GENERATED_AFTER_CAPTURE"):
            self.read(p)

    def test_optimizer_loss_sign_and_sample_preserved(self):
        p = packet()
        add(p,"OPT_CURRENT_T_ES95",15,"%", "MC_OPT_13W_STUDENT_T_LOSS",sample_weeks=104)
        add(p,"OPT_CURRENT_T_MEDIAN",-2,"%", "MC_OPT_13W_STUDENT_T_RETURN",sample_weeks=104)
        r = self.read(p,("OPT_CURRENT_T_ES95","OPT_CURRENT_T_MEDIAN"),"compare_allocations")
        self.assertEqual([x["value"] for x in r["rows"]],[15,-2])
        self.assertEqual(r["rows"][0]["source"]["sample_weeks"],104)
        self.assertNotEqual(r["rows"][0]["basis"],r["rows"][1]["basis"])

    def test_unbound_unknown_and_input_shape(self):
        with self.assertRaisesRegex(ContractError,"TOOL_UNBOUND"):
            self.read(packet(),("PORT_NAV",),"simulate_scenarios")
        p = capital()
        add(p,"UNKNOWN",1,"","UNKNOWN")
        with self.assertRaisesRegex(ContractError,"EVIDENCE_UNKNOWN_METRIC"):
            self.read(p)
        p = capital()
        p["registry"]["PORT_NAV"]["sql"] = "select synthetic"
        with self.assertRaisesRegex(ContractError,"EVIDENCE_FACT_FIELDS"):
            self.read(p)
        p = capital()
        p["source_mode"] = "LIVE"
        with self.assertRaisesRegex(ContractError,"EVIDENCE_MANIFEST_VERSION"):
            self.read(p)

    def test_optional_sample_metadata_is_bounded(self):
        for change, code in (
            ({"sample_end":"2026-12-13"}, "EVIDENCE_FUTURE_SAMPLE"),
            ({"sample_start":"2026-12-11","sample_end":"2026-12-10"}, "EVIDENCE_SAMPLE_ORDER"),
            ({"sample_start":{"unexpected":"fixture"}}, "EVIDENCE_SAMPLE_DATE"),
            ({"sample_weeks":True}, "EVIDENCE_SAMPLE_COUNT"),
            ({"statistical_n":5201}, "EVIDENCE_SAMPLE_COUNT"),
        ):
            p = capital()
            p["provenance"]["PORT_NAV"].update(change)
            with self.assertRaisesRegex(ContractError, code):
                self.read(p)

    def test_worker_failure_no_fallback(self):
        with patch("aos.quant_tool_adapters.shutil.which", return_value=None):
            with self.assertRaisesRegex(ContractError,"EVIDENCE_WORKER_UNAVAILABLE"):
                self.read(capital())


if __name__ == "__main__":
    unittest.main()
