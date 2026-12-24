from copy import deepcopy
import unittest
from unittest.mock import patch

from aos.dual_benchmark import CASES, benchmark_pair
from aos.research_auditor import audit
from aos.safe_function_calling import digest, _worker


def reseal(report):
    report.pop("report_sha256")
    report["report_sha256"] = digest(report)
    return report["report_sha256"]


class ResearchAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context, cls.report = benchmark_pair(CASES[0])

    def test_all_six_cases_and_separate_worker_budget(self):
        for case in CASES:
            context, report = benchmark_pair(case)
            with self.subTest(case=case.name), patch("aos.safe_function_calling._worker",
                                                     wraps=_worker) as worker:
                result = audit(report, context=context, expected_sha256=report["report_sha256"])
                expected = "REPRODUCED" if case.expected_answer else "ABSTENTION_RECORDED"
                self.assertEqual(result["status"], expected)
                self.assertEqual(worker.call_count, 2 if case.expected_answer else 0)
                self.assertEqual(result["actual_provider_calls"], 0)
                self.assertFalse(result["execution_permission"])
                self.assertFalse(result["source_verified"])
                self.assertEqual(result.pop("audit_sha256"), digest(result))

    def test_resealed_changes_are_detected_by_replay(self):
        for field, value in [("value", 111), ("unit", "%"), ("source", {})]:
            report = deepcopy(self.report)
            report["roles"]["CIO"]["evidence"][0]["row"][field] = value
            result = audit(report, context=self.context, expected_sha256=reseal(report))
            self.assertEqual(result["status"], "BLOCKED")
            self.assertIn("CIO", result["reason"])
            self.assertNotIn("evidence", result)

    def test_receipt_and_role_binding(self):
        report = deepcopy(self.report)
        report["roles"]["CRO"]["evidence"][0]["receipt_sha256"] = "0" * 64
        result = audit(report, context=self.context, expected_sha256=reseal(report))
        self.assertEqual(result["reason"], "CRO_RECEIPT_MISMATCH")

    def test_preflight_rejects_wrong_pin_scope_authority_and_partial_disclosure(self):
        with patch("aos.safe_function_calling._worker") as worker:
            result = audit(self.report, context=self.context, expected_sha256="0" * 64)
            self.assertEqual(result["reason"], "REPORT_DIGEST_MISMATCH")
            for field, value in [("manifest_sha256", "f" * 64), ("execution_permission", True),
                                 ("decision_at", "2027-01-01T00:00:00Z"), ("roles", {})]:
                report = {**self.report, field: value}
                result = audit(report, context=self.context, expected_sha256=reseal(report))
                self.assertEqual(result["status"], "BLOCKED")
            report = dict(self.report, status="ABSTAIN", reason="ROLE_INCOMPLETE")
            result = audit(report, context=self.context, expected_sha256=reseal(report))
            self.assertEqual(result["reason"], "PARTIAL_DISCLOSURE")
            worker.assert_not_called()

    def test_failed_second_replay_withholds_both_receipts(self):
        report = deepcopy(self.report)
        report["roles"]["CRO"]["evidence"][0]["row"]["value"] = 0
        result = audit(report, context=self.context, expected_sha256=reseal(report))
        self.assertEqual(result["reason"], "CRO_ROW_MISMATCH")
        self.assertEqual(result["replay_receipts"], {})
        self.assertEqual(result["roles_attempted"], ["CIO", "CRO"])
