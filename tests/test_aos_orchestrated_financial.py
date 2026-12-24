from dataclasses import replace
import unittest
from unittest.mock import patch

from aos.dual_research_agent import run_dual_research
from aos.independent_financial import financial_context, financial_panel
from aos.orchestrator import coordinate, task_budget
from aos.provider_contract import ContractError
from aos.safe_function_calling import digest, _worker


EXPECTED = {"PORT_NAV": 110, "RET_DIETZ": 10.04, "EFF_VOL": 10, "EFF_SHARPE": 1}


def submit(overrides=None, **kwargs):
    context = financial_context(overrides)
    return coordinate("financial", context=context, budget=task_budget("financial", context), **kwargs)


class FinancialWorkflowTests(unittest.TestCase):
    def test_automatic_full_audit(self):
        with patch("aos.safe_function_calling._worker", wraps=_worker) as worker:
            result = submit()
        self.assertEqual(result["status"], "COMPLETE")
        self.assertEqual(result["assignments"], {"CIO": ["PORT_NAV", "RET_DIETZ", "EFF_SHARPE"],
                                                 "CRO": ["EFF_VOL"]})
        self.assertEqual(worker.call_count, 8)
        self.assertEqual(result["reserved_limits"]["calls"], 8)
        self.assertEqual(result["actual_provider_calls"], 0)
        self.assertFalse(result["execution_permission"])
        self.assertEqual({m: row["value"] for m, row in result["findings"].items()}, EXPECTED)
        self.assertEqual(result.pop("report_sha256"), digest(result))
        audit = result["audit"]
        self.assertEqual(audit["target_sha256"], result["research_sha256"])
        self.assertEqual(audit["panel_sha256"], financial_panel().expected_sha256)
        self.assertEqual(audit["verified"], EXPECTED)
        self.assertEqual(audit["sample_weeks"], 52)
        self.assertEqual(len(audit["receipt_sha256"]), 4)
        self.assertEqual(audit.pop("audit_sha256"), digest(audit))

    def assert_blocked(self, result):
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["findings"], {})
        self.assertEqual(result["audit"].get("verified", {}), {})
        self.assertFalse(result["audit"].get("receipt_sha256"))

    def test_shared_errors_and_invalid_panel(self):
        for metric in EXPECTED:
            with self.subTest(metric=metric):
                result = submit({metric: 9})
                self.assert_blocked(result)
                self.assertEqual(result["reason"], "INDEPENDENT_" + metric + "_CONFLICT")
        self.assert_blocked(submit(panel=replace(financial_panel(), raw=b"{}")))

    def test_resealed_submission_is_checked_against_fixed_replay(self):
        for role, index in (("CIO", 0), ("CIO", 1), ("CIO", 2), ("CRO", 0)):
            def altered(*args, **kwargs):
                report = run_dual_research(*args, **kwargs)
                report["roles"][role]["evidence"][index]["receipt_sha256"] = "0" * 64
                report.pop("report_sha256")
                report["report_sha256"] = digest(report)
                return report

            with self.subTest(role=role, index=index), patch(
                    "aos.orchestrator.run_dual_research", side_effect=altered):
                self.assert_blocked(submit())

    def test_atomic_preflight_and_full_budget(self):
        context = financial_context()
        budget = task_budget("financial", context)
        with patch("aos.safe_function_calling._worker") as worker:
            for field in ("max_calls", "max_rows", "max_worker_ms", "max_manifest_bytes_total"):
                with self.assertRaisesRegex(ContractError, "SAFETY_BUDGET"):
                    coordinate("financial", context=context,
                               budget=replace(budget, **{field: getattr(budget, field) - 1}))
            result = submit(invalid_plan=True)
            self.assertEqual(result["status"], "ABSTAIN")
            self.assertEqual(result["findings"], {})
            worker.assert_not_called()
