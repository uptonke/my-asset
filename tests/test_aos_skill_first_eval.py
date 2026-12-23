"""Tests for PR-D Phase C matched evaluation and Phase D isolation/failure suite."""
import unittest

from aos.dual_research_agent import ROLE_TOOLS
from aos.orchestrator import TASKS
from aos.skill_first_eval import evaluate_all, evaluate_phase_c, evaluate_phase_d


class SkillFirstEvalTests(unittest.TestCase):
    def test_phase_c_matched_parity_and_unknown_live_cost(self):
        phase_c = evaluate_phase_c()
        self.assertEqual(phase_c["baseline_compatibility"], "COMPATIBLE")
        self.assertIs(phase_c["all_parity"], True)
        self.assertIs(phase_c["all_correct"], True)
        self.assertEqual(phase_c["actual_provider_calls"], 0)
        self.assertIsNone(phase_c["actual_provider_cost_usd_micros"])
        self.assertEqual(phase_c["cost_basis"], "UNKNOWN")
        self.assertIs(phase_c["token_savings_claimed"], False)
        self.assertIs(phase_c["cost_savings_claimed"], False)

        # Ensure baseline ROLE_TOOLS and TASKS remain untouched.
        self.assertEqual(
            set(ROLE_TOOLS["CIO"]),
            {"get_portfolio_snapshot", "analyze_performance", "compare_allocations"},
        )
        self.assertEqual(
            set(ROLE_TOOLS["CRO"]),
            {"get_portfolio_snapshot", "estimate_risk", "check_policy"},
        )
        self.assertEqual(
            set(TASKS),
            {"nav", "risk", "joint", "screen", "financial"},
        )

        # Skill-first arm must attach verified AOS_SKILL_RECEIPT_V1 digests.
        for case in phase_c["cases"]:
            with self.subTest(case=case["case"]):
                self.assertIs(case["parity"], True)
                self.assertEqual(case["arms"]["baseline"]["skill_receipt_count"], 0)
                self.assertGreater(case["arms"]["skill_first"]["skill_receipt_count"], 0)
                self.assertIsNone(case["arms"]["skill_first"]["actual_provider_cost_usd_micros"])

    def test_phase_d_isolation_and_failure_matrix(self):
        phase_d = evaluate_phase_d()
        self.assertIs(phase_d["all_passed"], True, phase_d["checks"])
        expected_checks = {
            "cross_role_denial",
            "digest_mismatch",
            "prompt_tool_injection",
            "missing_evidence",
            "unsupported_skills",
            "retry_cap",
            "concurrent_claim_guard",
            "revocation_pin_drift",
            "unavailable_model",
            "independent_review_no_self_approval",
        }
        self.assertEqual(set(phase_d["checks"]), expected_checks)
        for name, detail in phase_d["checks"].items():
            with self.subTest(check=name):
                self.assertIs(detail["passed"], True, detail)

    def test_combined_report_non_execution_flags(self):
        report = evaluate_all()
        self.assertIs(report["all_passed"], True)
        self.assertIs(report["research_only"], True)
        self.assertIs(report["execution_permission"], False)
        self.assertIs(report["ledger_write_permission"], False)
        self.assertEqual(len(report["report_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
