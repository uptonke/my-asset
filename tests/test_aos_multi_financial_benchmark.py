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


class MatchedEvidenceTests(unittest.TestCase):
    def test_full_comparison_with_same_panel(self):
        from aos.independent_financial import financial_panel

        report = evaluate(matched=True)
        self.assertEqual(report["version"], "AOS_MATCHED_FINANCIAL_BENCHMARK_V1")
        self.assertEqual(len(report["cases"]), 17)
        for case in report["cases"]:
            for arm, result in case["arms"].items():
                with self.subTest(case=case["case"], arm=arm):
                    self.assertEqual(result["panel_sha256"], financial_panel().expected_sha256)
                    self.assertEqual(result["manifest_sha256"], case["manifest_sha256"])
                    self.assertEqual(result["worker_calls"], 8 if arm == "triple" else 4)
                    self.assertEqual(result["provider_calls"], 0)
                    self.assertEqual(result["recomputed"], arm != "triple" or case["fault"] in ("clean", "shared"))
                    observation = dict(result)
                    self.assertEqual(observation.pop("report_sha256"), digest(observation))
                    if case["fault"] == "clean":
                        self.assertTrue(result["supported"])
                    elif arm == "triple" or case["fault"] in ("shared", "value"):
                        self.assertTrue(result["intercepted"])
                        self.assertEqual(result["values"], {})
                    else:
                        self.assertTrue(result["numbers_correct"])
                        self.assertFalse(result["correct"])
                        self.assertEqual(len(result["values"]), 4)
        for arm, totals in report["summary"].items():
            extra = 4 if arm == "triple" else 0
            self.assertEqual(totals["intercepted"], dict(shared=4, value=4, unit=extra, source=extra))
            self.assertEqual(totals["correct"], 9 + 2 * extra)
        self.assertEqual(report.pop("report_sha256"), digest(report))
