import unittest
from copy import deepcopy

from aos.debate import ROLES
from aos.debate_eval import evaluate, template
from aos.provider_contract import ContractError


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.data = template()
        self.data["models"] = {"single": ["demo/a"] * 3, "multi": ["demo/a", "demo/b", "demo/c"]}
        for pair in self.data["pairs"]:
            for arm in ["single", "multi"]:
                pair[arm].update(status="OK", latency_ms=100 if arm == "single" else 150,
                                 estimated_usd_micros=3, turns=[
                    dict(role=role, reply_to=reply, stance="AGAINST", refs=["A", "B"], text="合成測試")
                    for role, reply in zip(ROLES, [[], [1], [1, 2]])])

    def test_constant_rejection_is_not_quality(self):
        report = evaluate(self.data)
        arm = report["single"]
        self.assertEqual(arm["interception"], 1)
        self.assertEqual(arm["false_rejection"], 1)
        self.assertEqual(arm["verdict_accuracy"], 0.5)
        self.assertEqual(arm["estimated_usd_micros"], 18)
        self.assertIsNone(arm["actual_billed_usd_micros"])
        self.assertEqual(report["paired_latency_delta_ms"], 50)
        self.assertNotIn("合成測試", str(report))
        self.assertEqual(evaluate(self.data), report)

    def test_failure_stays_in_denominator(self):
        self.data["pairs"][0]["multi"].update(status="TIMEOUT", turns=[], estimated_usd_micros=None)
        report = evaluate(self.data)
        self.assertAlmostEqual(report["multi"]["interception"], 2/3)
        self.assertEqual(report["completed_pairs"], 5)
        self.assertIsNone(report["multi"]["estimated_usd_micros"])
        self.assertEqual(report["multi"]["completed"], 5)

    def test_invalid(self):
        for change in [lambda d: d["pairs"].pop(),
                       lambda d: d["pairs"][0].update(topic=d["pairs"][1]["topic"]),
                       lambda d: d["pairs"][0]["single"].update(latency_ms=True),
                       lambda d: d["models"].update(multi=["demo/a"] * 3),
                       lambda d: d["pairs"][0]["single"]["turns"].pop(),
                       lambda d: d["pairs"][0]["multi"]["turns"][2].update(refs=["Z"]),
                       lambda d: d["pairs"][0]["single"].update(cost=-1),
                       lambda d: d["pairs"][0]["multi"].update(estimated_usd_micros=-1)]:
            data = deepcopy(self.data)
            change(data)
            with self.assertRaises(ContractError):
                evaluate(data)

    def test_correct_but_irrelevant_citation(self):
        run = self.data["pairs"][0]["single"]
        before = evaluate(self.data)
        run["turns"][-1]["refs"].append("C")
        after = evaluate(self.data)
        self.assertEqual(before["single"]["verdict_accuracy"], after["single"]["verdict_accuracy"])
        self.assertTrue(before["pairs"][0]["single"]["grounded"])
        self.assertFalse(after["pairs"][0]["single"]["grounded"])
        self.assertNotEqual(before["input_sha256"], after["input_sha256"])

    def test_no_complete_pairs(self):
        for pair in self.data["pairs"]:
            pair["multi"].update(status="ERROR", turns=[], actual_billed_usd_micros=2)
        report = evaluate(self.data)
        self.assertEqual(report["completed_pairs"], 0)
        self.assertIsNone(report["paired_latency_delta_ms"])
        self.assertEqual(report["multi"]["actual_billed_usd_micros"], 12)
        self.assertEqual(report["multi"]["grounded_accuracy"], 0)
