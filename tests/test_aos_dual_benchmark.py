import unittest

from aos.dual_benchmark import evaluate
from aos.safe_function_calling import digest


class DualBenchmarkTests(unittest.TestCase):
    def test_matched_runtime_comparison(self):
        report = evaluate()
        self.assertEqual(report["summary"], {
            "single": {"correct": 6, "answers": 2, "abstentions": 4},
            "dual": {"correct": 6, "answers": 2, "abstentions": 4},
        })
        self.assertEqual(len(report["cases"]), 6)
        for row in report["cases"]:
            self.assertEqual(row["budget"]["calls"], 2)
            for arm in ("single", "dual"):
                self.assertEqual(row[arm]["manifest_sha256"], row["manifest_sha256"])
                self.assertLessEqual(row[arm]["tool_calls_reserved"], 2)
                self.assertEqual(row[arm]["provider_calls"], 0)
                self.assertEqual(row[arm]["provider_spend_usd_micros"], 0)
                self.assertTrue(row[arm]["correct"])
        rows = {row["case"]: row for row in report["cases"]}
        self.assertEqual(rows["zero_risk"]["dual"]["values"]["RISK_APPROVED_TE"],
                         {"value": 0, "unit": "%"})
        self.assertEqual(rows["late_risk"]["single"]["values"], {})
        self.assertEqual(rows["late_risk"]["dual"]["values"], {})
        self.assertEqual(rows["invalid_plan"]["single"]["tool_calls_reserved"], 0)
        self.assertEqual(rows["invalid_plan"]["dual"]["tool_calls_reserved"], 1)
        self.assertEqual(report.pop("report_sha256"), digest(report))
