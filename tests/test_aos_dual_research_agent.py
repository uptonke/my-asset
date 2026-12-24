"""Exercise both research roles with synthetic captures and the real replay worker."""
from dataclasses import replace
import hashlib
import json
import unittest
from unittest.mock import patch

from aos.dual_research_agent import RoleReplay, run_dual_research
from aos.provider_contract import ContractError
from aos.safe_function_calling import Policy, _worker, digest
from aos.single_research_agent import build_planner_request
from test_aos_safe_planning import NAV, PLAN_VERSION, args, fixture
from test_aos_single_research_agent import capture

RISK = "estimate_risk"
METRIC = "RISK_APPROVED_TE"


class DualResearchTests(unittest.TestCase):
    def setUp(self):
        context, _ = fixture()
        manifest = json.loads(context.raw_manifest)
        manifest["registry"][METRIC] = {"id": METRIC, "value": 4, "unit": "%"}
        manifest["provenance"][METRIC] = {
            **manifest["provenance"]["PORT_NAV"],
            "source_version": "ACTIVE_RISK_V43_APPROVED_FULL",
            "statistical_n": 26,
        }
        manifest["available_at"][METRIC] = manifest["available_at"]["PORT_NAV"]
        raw = json.dumps(manifest, separators=(",", ":"))
        self.context = replace(context, raw_manifest=raw,
                               expected_sha256=hashlib.sha256(raw.encode()).hexdigest())
        self.cio = self.role("cio", NAV, "PORT_NAV", "openai")
        self.cro = self.role("cro", RISK, METRIC, "anthropic")
        self.budget = Policy((NAV, RISK), 2, 2, 20000, 2 * self.context.manifest_bytes)

    def role(self, name, tool, metric, provider, *, invalid=False):
        mission = "fixture-pair-" + name
        policy = Policy((tool,), 1, 1, 10000, self.context.manifest_bytes)
        required = ((tool, metric),)
        request = build_planner_request(mission, context=self.context, policy=policy,
                                        required_evidence=required, provider=provider)
        plan = {"version": PLAN_VERSION, "plan_id": mission,
                "completion": "ALL_STEPS_ALL_METRICS_CANDIDATE",
                "steps": [{"id": "evidence", "tool": "unknown" if invalid else tool,
                           "arguments": args(self.context, (metric,)), "depends_on": []}]}
        recorded = capture(request, plan)
        return RoleReplay(policy, required, provider, recorded, digest(recorded))

    def run_pair(self, **kwargs):
        config = dict(context=self.context, budget=self.budget, cio=self.cio, cro=self.cro)
        return run_dual_research("fixture-pair", **{**config, **kwargs})

    def test_two_roles_share_one_snapshot_and_keep_separate_receipts(self):
        report = self.run_pair()
        self.assertEqual(report["status"], "COMPLETE_SYNTHETIC_RESEARCH")
        self.assertEqual(report["manifest_sha256"], self.context.expected_sha256)
        self.assertEqual(report["roles"]["CIO"]["evidence"][0]["row"]["value"], 110)
        self.assertEqual(report["roles"]["CRO"]["evidence"][0]["row"]["value"], 4)
        self.assertEqual(report["roles"]["CRO"]["evidence"][0]["row"]["unit"], "%")
        self.assertEqual(report["actual_provider_calls"], 0)
        self.assertEqual(report["reserved_limits"]["calls"], 2)
        self.assertNotIn("raw_body", json.dumps(report))
        self.assertEqual(report.pop("report_sha256"), digest(report))

    def test_shared_budget_checked_before_any_role(self):
        with patch("aos.dual_research_agent.run_research") as execute:
            with self.assertRaisesRegex(ContractError, "SAFETY_BUDGET"):
                self.run_pair(budget=replace(self.budget, max_calls=1))
            execute.assert_not_called()

    def test_cro_capture_bound_to_cro_and_missing_review_abstains(self):
        report = self.run_pair(cro=replace(self.cro, capture=self.cio.capture,
                                           capture_sha256=self.cio.capture_sha256))
        self.assertEqual(report["status"], "ABSTAIN")
        self.assertEqual(report["roles"]["CIO"]["evidence"], [])
        self.assertEqual(report["roles"]["CRO"]["reason"], "PLANNER_REJECTED")

    def test_both_plans_admitted_before_first_worker(self):
        for role in ("cio", "cro", None):
            with self.subTest(role=role), patch("aos.safe_function_calling._worker",
                                                wraps=_worker) as worker:
                changes = {}
                if role:
                    replay = getattr(self, role)
                    changes[role] = self.role(role, *replay.required_evidence[0],
                                              replay.provider, invalid=True)
                result = self.run_pair(**changes)
                self.assertEqual(worker.call_count, 0 if role else 2)
                self.assertEqual(result["status"], "ABSTAIN" if role else "COMPLETE_SYNTHETIC_RESEARCH")

    def test_role_requires_risk_evidence_and_valid_capture_digest(self):
        with patch("aos.dual_research_agent.run_research") as execute:
            with self.assertRaisesRegex(ContractError, "DUAL_ROLE_SCOPE"):
                self.run_pair(cro=self.cio)
            with self.assertRaisesRegex(ContractError, "AGENT_CAPTURE_DIGEST"):
                self.run_pair(cro=replace(self.cro, capture_sha256="0"*64))
            execute.assert_not_called()

    def test_risk_data_after_decision_is_not_published(self):
        manifest = json.loads(self.context.raw_manifest)
        manifest["available_at"][METRIC] = "2026-12-12T00:00:00Z"
        raw = json.dumps(manifest, separators=(",", ":"))
        self.context = replace(self.context, raw_manifest=raw,
                               expected_sha256=hashlib.sha256(raw.encode()).hexdigest())
        self.cio = self.role("cio", NAV, "PORT_NAV", "openai")
        self.cro = self.role("cro", RISK, METRIC, "anthropic")
        self.budget = replace(self.budget, max_manifest_bytes_total=2*self.context.manifest_bytes)
        report = self.run_pair()
        self.assertEqual(report["status"], "ABSTAIN")
        self.assertEqual(report["roles"]["CIO"]["status"], "COMPLETE_SYNTHETIC_RESEARCH")
        self.assertEqual(report["roles"]["CRO"]["reason"], "EVIDENCE_INCOMPLETE")
        self.assertTrue(all(not role["evidence"] for role in report["roles"].values()))

    def test_shared_evidence_conflict_suppresses_both_outputs(self):
        def report(value):
            return {"status": "COMPLETE_SYNTHETIC_RESEARCH", "reason": None,
                    "report_sha256": "a"*64, "planner_receipts": [],
                    "resources_reserved": None,
                    "evidence": [{"tool": NAV, "row": {"id": "PORT_NAV", "value": value}}]}

        with patch("aos.dual_research_agent.run_research", side_effect=(report(110), report(111))):
            out = self.run_pair()
        self.assertEqual(out["reason"], "SHARED_EVIDENCE_CONFLICT")
        self.assertTrue(all(not role["evidence"] for role in out["roles"].values()))
