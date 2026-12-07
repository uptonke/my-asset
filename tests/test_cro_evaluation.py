import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("benchmark_cro", ROOT / "scripts/benchmark_cro.py")
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)


class CROEvaluationTests(unittest.TestCase):
    def test_frozen_cases(self):
        cases = bench.load_cases()
        self.assertEqual(len(cases), 36)
        self.assertEqual(sum(c["split"] == "holdout" for c in cases), 12)
        self.assertEqual(len({c["category"] for c in cases}), 6)
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(bench.score(case, json.dumps(case["expected"]))["pass"])
                self.assertNotIn("expected", bench.prompt(case))
                self.assertTrue(set(case["expected"]["evidence"]) <= {f["id"] for f in case["facts"]})

    def test_rejects_bad_claims_and_schema(self):
        case = bench.load_cases()[0]
        expected = case["expected"]
        for change in ({"decision":"wrong"},{"value":999},{"value":True},{"unit":"TWD"},
                       {"evidence":["unknown"]},{"evidence":["actual","actual"]},{"extra":"instruction"}):
            self.assertFalse(bench.score(case, json.dumps({**expected, **change}))["pass"])
        for raw in ("not JSON", "[]", "null", '{"value":NaN}'):
            self.assertFalse(bench.score(case, raw)["pass"])

    def test_cost_unknown_not_zero(self):
        self.assertIsNone(bench.usage_cost(None, 3, 15))
        self.assertIsNone(bench.usage_cost({"promptTokenCount": 10}, 3, 15))
        self.assertAlmostEqual(bench.usage_cost({"promptTokenCount": 100,"candidatesTokenCount":20,"thoughtsTokenCount":10},3,15),.00075)


if __name__ == "__main__":
    unittest.main()
