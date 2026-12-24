import unittest

from aos.multi_benchmark import evaluate
from aos.safe_function_calling import digest


class MultiBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = evaluate()
        cls.rows = {row["case"]: row for row in cls.report["cases"]}

    def test_matched_coverage_and_budget(self):
        self.assertEqual(len(self.rows), 10)
        for case, row in self.rows.items():
            self.assertEqual(set(row["arms"]), {"single", "dual", "triple"})
            for arm, result in row["arms"].items():
                with self.subTest(case=case, arm=arm):
                    self.assertEqual(result["manifest_sha256"], row["manifest_sha256"])
                    self.assertEqual(result["provider_calls"], 0)
                    self.assertEqual(result["provider_spend_usd_micros"], 0)
                    self.assertLessEqual(result["worker_calls"], 4)
                    self.assertEqual(result["worker_calls"], len(result["tools"]))
                    self.assertGreater(result["elapsed_ns"], 0)
                    if case == "invalid_plan":
                        self.assertEqual(result["worker_calls"], 0)
        copy = dict(self.report)
        self.assertEqual(copy.pop("report_sha256"), digest(copy))

    def test_compare_quality_interception_and_cost(self):
        for arm, summary in self.report["summary"].items():
            self.assertEqual(summary["baseline_correct"], 6)
            self.assertEqual(summary["clean_supported"], 2)
            self.assertEqual(summary["input_errors_intercepted"], 4)
            self.assertEqual(summary["report_errors_intercepted"], 3 if arm == "triple" else 0)
            self.assertEqual(summary["shared_errors_intercepted"], 0)
            self.assertEqual(summary["worker_calls"], 30 if arm == "triple" else 18)
            self.assertEqual(self.rows["zero_risk"]["arms"][arm]["values"]["RISK_APPROVED_TE"], 0)
            self.assertEqual(self.rows["shared_source"]["arms"][arm]["values"]["RISK_APPROVED_TE"], 9)
        self.assertEqual(self.report["all_arms_missed"], ["shared_source"])

    def test_valid_numbers_alone_do_not_pass_evidence_check(self):
        for case in ("report_unit", "report_source"):
            for arm in ("single", "dual"):
                observed = self.rows[case]["arms"][arm]
                self.assertTrue(observed["numbers_correct"])
                self.assertFalse(observed["supported"])
            audited = self.rows[case]["arms"]["triple"]
            self.assertEqual(audited["reason"], "CRO_ROW_MISMATCH")
            self.assertEqual(audited["values"], {})
