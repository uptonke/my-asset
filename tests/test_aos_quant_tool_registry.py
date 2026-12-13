"""Synthetic registry proposal checks; no model/engine/DB calls."""
import copy
from datetime import datetime, timezone
import unittest

from aos.provider_contract import ContractError
from aos.quant_tool_registry import catalog, offline_definitions, validate_proposal, TOOL_VERSION

NOW = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
NAME = "get_portfolio_snapshot"


def args():
    return {"tool_version": TOOL_VERSION, "anchor_date": "2026-12-12",
            "decision_at": "2026-12-13T10:00:00Z", "source_manifest_sha256": "a"*64,
            "metric_ids": ["PORT_NAV", "PORT_CASH"]}


class QuantRegistryTests(unittest.TestCase):
    def check(self, a=None, name=NAME, approved=(NAME,), now=NOW):
        return validate_proposal(name, args() if a is None else a, approved_names=approved, now=now)

    def test_catalog_and_default_deny(self):
        c = catalog()
        self.assertEqual(len(c["tools"]), 12)
        self.assertEqual(sum(t["state"] == "UNBOUND" for t in c["tools"]), 2)
        self.assertFalse(c["execution_permission"])
        self.assertFalse(c["live_call_authorized"])
        self.assertEqual(offline_definitions(), [])
        with self.assertRaisesRegex(ContractError, "TOOL_NOT_APPROVED"):
            self.check(approved=())

    def test_valid_proposal_is_not_authority(self):
        a = args()
        result = self.check(a)
        self.assertEqual(result["status"], "PROPOSAL_VALIDATED_OFFLINE")
        self.assertEqual(result["access"], "READ_ONLY_PROPOSED")
        for key in ("source_verified", "live_call_authorized", "execution_permission",
                    "ledger_write_permission", "model_promotion_enabled"):
            self.assertIs(result[key], False)
        result["arguments"]["metric_ids"].append("PORT_NAV")
        self.assertEqual(a, args())

    def test_unregistered_and_unbound(self):
        for n in ("execute_sql", "write_ledger", "trade", "os.system", "../scripts"):
            with self.assertRaisesRegex(ContractError, "TOOL_NOT_REGISTERED"):
                offline_definitions([n])
        for n in ("simulate_scenarios", "check_statistical_eligibility"):
            with self.assertRaisesRegex(ContractError, "TOOL_UNBOUND"):
                offline_definitions([n])

    def test_no_dynamic_or_duplicate_approval(self):
        for approved in ("*", [NAME, NAME], [True], [NAME, "execute_sql"]):
            with self.assertRaises(ContractError):
                offline_definitions(approved)
        self.assertEqual(len(offline_definitions([NAME])), 1)

    def test_scope_and_metric_validation(self):
        for ids in ([], ["PORT_NAV","PORT_NAV"], ["RET_MWR"], ["UNKNOWN"], [True]):
            with self.assertRaises(ContractError):
                self.check({**args(), "metric_ids": ids})

    def test_dates_and_future(self):
        for change in ({"anchor_date":"2026-02-30"}, {"anchor_date":"2026-12-14"},
                       {"decision_at":"2026-12-13T13:00:00Z"},
                       {"decision_at":"2026-12-13T10:00:00+08:00"},
                       {"decision_at":"2026-12-13"}):
            with self.assertRaises(ContractError):
                self.check({**args(), **change})
        with self.assertRaisesRegex(ContractError, "TOOL_UTC_REQUIRED"):
            self.check(now=NOW.replace(tzinfo=None))

    def test_schema_and_version_fail_closed(self):
        for change in ({"tool_version":"other"}, {"source_manifest_sha256":"not-a-digest"},
                       {"source_manifest_sha256":"A"*64}, {"sql":"select *"},
                       {"execution_permission":True}, {"owner_id":"other"}):
            with self.assertRaises(ContractError):
                self.check({**args(), **change})
        a = args()
        del a["anchor_date"]
        with self.assertRaises(ContractError):
            self.check(a)

    def test_detached_metadata(self):
        c = catalog()
        c["tools"][0]["metrics"].clear()
        self.assertTrue(catalog()["tools"][0]["metrics"])
        d = offline_definitions([NAME])
        d[0]["input_schema"]["properties"]["metric_ids"]["items"]["enum"].clear()
        self.assertTrue(offline_definitions([NAME])[0]["input_schema"]["properties"]["metric_ids"]["items"]["enum"])

    def test_distinct_unit_and_source_contract(self):
        c = catalog()
        t = next(x for x in c["tools"] if x["name"] == "attribute_returns")
        m = {x["id"]:x for x in t["metrics"]}
        self.assertEqual(m["ATTR_NAV_CHANGE"]["unit"], "TWD")
        self.assertEqual(m["ATTR_BF_ALLOC"]["unit"], "pp")
        self.assertNotEqual(m["ATTR_NAV_CHANGE"]["basis"], m["ATTR_BF_ALLOC"]["basis"])
        t = next(x for x in c["tools"] if x["name"] == "compare_allocations")
        m = {x["id"]:x for x in t["metrics"]}
        self.assertEqual(m["OPT_BOUND_SAMPLE_WEEKS"]["quality"], "SOURCE_MATCH_ONLY")
        self.assertEqual(m["OPT_CURRENT_T_ES95"]["quality"], "REPLAYED_PROXY")


if __name__ == "__main__":
    unittest.main()
