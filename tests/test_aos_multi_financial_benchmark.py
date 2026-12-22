import unittest

from aos.multi_financial_benchmark import evaluate
from aos.safe_function_calling import digest


class FinancialBenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = evaluate()

    def test_full_matrix(self):
        cases = self.report["cases"]
        metrics = ("PORT_NAV", "RET_DIETZ", "EFF_VOL", "EFF_SHARPE")
        faults = ("shared", "value", "unit", "source")
        self.assertCountEqual([r["case"] for r in cases],
                              ["clean"] + [f"{f}_{m}" for f in faults for m in metrics])
        for row in cases:
            self.assertEqual(set(row["arms"]), {"single", "dual", "triple"})
            self.assertEqual(row["budget"]["max_calls"], 8)
            for arm, result in row["arms"].items():
                with self.subTest(case=row["case"], arm=arm):
                    self.assertEqual(result["manifest_sha256"], row["manifest_sha256"])
                    self.assertEqual(result["worker_calls"], 8 if arm == "triple" else 4)
                    self.assertEqual(result["provider_calls"], 0)
                    self.assertEqual(result["provider_spend_usd_micros"], 0)
                    if row["case"] == "clean":
                        self.assertTrue(result["supported"])
                        self.assertTrue(result["correct"])
                    elif arm == "triple":
                        self.assertEqual(result["status"], "BLOCKED")
                        self.assertTrue(result["intercepted"])
                        self.assertEqual(result["values"], {})
                    else:
                        self.assertFalse(result["supported"])
                        self.assertEqual(len(result["values"]), 4)
                        self.assertEqual(result["numbers_correct"], row["fault"] in ("unit", "source"))

    def test_summary(self):
        for arm, summary in self.report["summary"].items():
            self.assertEqual(summary["correct"], 17 if arm == "triple" else 1)
            self.assertEqual(summary["worker_calls"], 136 if arm == "triple" else 68)
            for count in summary["intercepted"].values():
                self.assertEqual(count, 4 if arm == "triple" else 0)
        copy = dict(self.report)
        self.assertEqual(copy.pop("report_sha256"), digest(copy))
