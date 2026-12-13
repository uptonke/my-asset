"""Synthetic budget/benchmark controls; no external calls or private records."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import unittest

from aos.provider_contract import VERSION, ContractError
from aos.provider_governance import BudgetSimulation, fingerprint
from aos.provider_benchmark import build_plan, evaluate

FIXTURE = (Path(__file__).parent / "fixtures/aos_provider_benchmark_v013.json").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)
NEXT = datetime(2026, 12, 14, tzinfo=timezone.utc)
MONTH = datetime(2027, 1, 1, tzinfo=timezone.utc)
MODEL = {"provider": "openai", "id": "fixture-model", "version": None}


def req(rid="call-1"):
    return {"contract": VERSION, "request_id": rid, "model": dict(MODEL),
            "messages": [{"role": "user", "content": "Synthetic task"}],
            "output_schema": None, "tools": [], "max_output_tokens": 64}


def response(r, output=None, cost=None, basis="REPORTED", served=None, latency=5):
    return {"contract": VERSION, "request_id": r["request_id"],
            "requested_model": deepcopy(r["model"]),
            "served_model": deepcopy(served or r["model"]), "status": "OK",
            "output": {"kind": "text", "value": "fixture"} if output is None else
                      {"kind": "structured", "value": output},
            "tool_calls": [], "usage": {"input_tokens": 10, "output_tokens": 2,
                       "reasoning_tokens": None, "cached_input_tokens": None, "total_tokens": 12},
            "cost": {"basis": "UNKNOWN" if cost is None else basis,
                     "usd_micros": cost, "reference": None if cost is None else "fixture-bill"},
            "latency_ms": latency, "error": None}


def budget():
    return BudgetSimulation(allowlist=(("openai", "fixture-model", None),),
                            per_call=40, per_day=60, per_month=100, max_output_tokens=64)


class BudgetTests(unittest.TestCase):
    def test_default_denies_and_exact_identity(self):
        with self.assertRaisesRegex(ContractError, "MODEL_NOT_APPROVED"):
            BudgetSimulation().reserve(req(), NOW, 1)
        b = budget()
        r = req()
        r["model"]["id"] = "other"
        with self.assertRaisesRegex(ContractError, "MODEL_NOT_APPROVED"):
            b.reserve(r, NOW, 1)
        r = req()
        r["max_output_tokens"] = 65
        with self.assertRaisesRegex(ContractError, "OUTPUT_TOKEN_POLICY"):
            b.reserve(r, NOW, 1)

    def test_call_day_duplicate_and_settlement(self):
        b = budget()
        with self.assertRaisesRegex(ContractError, "BUDGET_PER_CALL"):
            b.reserve(req(), NOW, 41)
        b.reserve(req(), NOW, 40)
        with self.assertRaisesRegex(ContractError, "BUDGET_DUPLICATE_REQUEST"):
            b.reserve(req(), NOW, 1)
        with self.assertRaisesRegex(ContractError, "BUDGET_PER_DAY"):
            b.reserve(req("call-2"), NOW, 21)
        s = b.settle(req(), response(req(), cost=20), NOW)
        self.assertEqual(s["day_committed_usd_micros"], 20)
        self.assertFalse(s["live_call_authorized"])
        self.assertEqual(b.reserve(req("call-2"), NOW, 40)["day_committed_usd_micros"], 60)

    def test_month_and_rollover(self):
        b = budget()
        for rid, when, charge in (("a", NOW, 40), ("b", NOW, 20), ("c", NEXT, 40)):
            r = req(rid)
            b.reserve(r, when, charge)
            b.settle(r, response(r, cost=charge), when)
        with self.assertRaisesRegex(ContractError, "BUDGET_PER_MONTH"):
            b.reserve(req("d"), NEXT, 1)
        self.assertEqual(b.reserve(req("d"), MONTH, 40)["month_committed_usd_micros"], 40)

    def test_outstanding_carries_across_month(self):
        b = budget()
        b.reserve(req(), NOW, 40)
        self.assertEqual(b.snapshot(MONTH)["month_committed_usd_micros"], 40)
        with self.assertRaisesRegex(ContractError, "BUDGET_PER_DAY"):
            b.reserve(req("other"), MONTH, 21)

    def test_unknown_estimated_and_later_reported(self):
        for cost, basis in ((None, "UNKNOWN"), (0, "ESTIMATED")):
            b = budget()
            r = req()
            b.reserve(r, NOW, 40)
            s = b.settle(r, response(r, cost=cost, basis=basis), NOW)
            self.assertEqual((s["uncertain"], s["day_committed_usd_micros"]), (1, 40))
            with self.assertRaisesRegex(ContractError, "BUDGET_UNCERTAIN_BLOCKED"):
                b.reserve(req("other"), NEXT, 1)
            self.assertEqual(b.settle(r, response(r, cost=0), NEXT)["outstanding"], 0)
            with self.assertRaisesRegex(ContractError, "BUDGET_ALREADY_SETTLED"):
                b.settle(r, response(r, cost=0), NEXT)

    def test_overrun_and_binding(self):
        b = budget()
        r = req()
        b.reserve(r, NOW, 20)
        changed = deepcopy(r)
        changed["messages"][0]["content"] = "Different"
        with self.assertRaisesRegex(ContractError, "BUDGET_BINDING"):
            b.settle(changed, response(changed, cost=10), NOW)
        s = b.settle(r, response(r, cost=25), NOW)
        self.assertTrue(s["overrun"])
        self.assertEqual(s["day_committed_usd_micros"], 25)
        with self.assertRaisesRegex(ContractError, "BUDGET_OVERRUN_BLOCKED"):
            b.reserve(req("other"), MONTH, 1)

    def test_invalid_policy_time_and_amount(self):
        with self.assertRaises(ContractError):
            BudgetSimulation(per_call=5, per_day=4)
        b = budget()
        with self.assertRaisesRegex(ContractError, "BUDGET_UTC_REQUIRED"):
            b.reserve(req(), NOW.replace(tzinfo=None), 1)
        for bad in (None, True, -1, 0):
            with self.assertRaisesRegex(ContractError, "BUDGET_PER_CALL"):
                b.reserve(req(), NOW, bad)
        b.reserve(req(), NEXT, 1)
        with self.assertRaisesRegex(ContractError, "BUDGET_TIME_REVERSED"):
            b.snapshot(NOW)


def plan(split="held_out_public"):
    candidates = [{"id": "A", "requested_model": dict(MODEL), "served_model": dict(MODEL)},
                  {"id": "B", "requested_model": {**MODEL, "id": "fixture-other"},
                   "served_model": {**MODEL, "id": "fixture-other"}}]
    return build_plan(FIXTURE, candidates, split=split, repeats=2, max_output_tokens=64)


def observation(slot, *, value=None, cost=10, latency=5, basis="REPORTED"):
    r = deepcopy(slot["request"])
    return {"request": r, "response": response(r, deepcopy(slot["expected"] if value is None else value),
            cost=cost, basis=basis, served=slot["served_model"], latency=latency)}


class BenchmarkTests(unittest.TestCase):
    def test_frozen_fixture_plan_and_equal_baseline(self):
        p = plan()
        self.assertEqual(len(p["slots"]), 8)
        a, b = p["slots"][:4], p["slots"][4:]
        for x, y in zip(a, b):
            self.assertEqual({k:v for k,v in x["request"].items() if k not in ("request_id","model")},
                             {k:v for k,v in y["request"].items() if k not in ("request_id","model")})
        self.assertTrue(set(s["task"] for s in p["slots"]).isdisjoint(
            s["task"] for s in plan("development")["slots"]))
        with self.assertRaisesRegex(ContractError, "BENCH_FIXTURE_CHANGED"):
            build_plan(FIXTURE + " ", p["candidates"], split=p["split"], repeats=2, max_output_tokens=64)
        digest = fingerprint(p)
        p["max_output_tokens"] = 65
        with self.assertRaisesRegex(ContractError, "BENCH_PLAN_CHANGED"):
            evaluate(FIXTURE, p, digest, [])

    def test_complete_metrics_and_no_promotion(self):
        p = plan()
        obs = [observation(s, latency=i % 4 + 1) for i,s in enumerate(p["slots"])]
        out = evaluate(FIXTURE, p, fingerprint(p), obs)
        self.assertFalse(out["promotion_authorized"])
        self.assertFalse(out["blind_holdout"])
        a = out["reports"]["A"]
        self.assertEqual((a["correct"],a["accuracy_all_trials"],a["expected_trials"]), (4,1,4))
        self.assertEqual((a["cost_total_usd_micros"],a["cost_per_correct_usd_micros"]), (40,10))
        self.assertEqual((a["p50_latency_ms"],a["p95_latency_ms"]), (2,4))
        self.assertEqual(a["usage"]["input_tokens"], {"known_trials":4,"total":40})
        self.assertIsNone(a["usage"]["reasoning_tokens"]["total"])

    def test_missing_failure_invalid_and_wrong_remain_in_denominator(self):
        p = plan()
        a = p["slots"][:4]
        wrong = observation(a[0], value={"answer": 124})
        invalid = observation(a[1])
        invalid["response"]["served_model"]["id"] = "wrong"
        failed = observation(a[2])
        failed["response"].update(status="ERROR", output=None,
                                   error={"code":"TIMEOUT","billing_uncertain":True})
        out = evaluate(FIXTURE,p,fingerprint(p),[wrong,invalid,failed])
        r = out["reports"]["A"]
        self.assertEqual((r["incorrect"],r["false_success"],r["invalid"],r["invalid_success"],
                          r["error"],r["missing"],r["correct"]), (1,1,1,1,1,1,0))
        self.assertEqual(r["accuracy_all_trials"],0)
        self.assertIsNone(r["cost_total_usd_micros"])
        self.assertIsNone(r["p95_latency_ms"])
        self.assertEqual(out["reports"]["B"]["missing"],4)

    def test_cost_unknown_or_mixed_no_comparison(self):
        p = plan()
        for special in (observation(p["slots"][0],cost=None),
                        observation(p["slots"][0],basis="ESTIMATED")):
            obs = [special] + [observation(s) for s in p["slots"][1:]]
            r = evaluate(FIXTURE,p,fingerprint(p),obs)["reports"]["A"]
            self.assertIsNone(r["cost_total_usd_micros"])
            self.assertEqual(r["correct"],4)

    def test_uncertain_billing_not_known_cost(self):
        p = plan()
        obs = [observation(s) for s in p["slots"]]
        obs[0]["response"].update(status="ERROR", output=None,
                                   error={"code":"TIMEOUT","billing_uncertain":True})
        r = evaluate(FIXTURE,p,fingerprint(p),obs)["reports"]["A"]
        self.assertEqual(r["cost_known_trials"],3)
        self.assertIsNone(r["cost_total_usd_micros"])
        self.assertEqual(r["error"],1)

    def test_duplicate_and_changed_request(self):
        p = plan()
        o = observation(p["slots"][0])
        with self.assertRaisesRegex(ContractError, "BENCH_UNEXPECTED_OR_DUPLICATE"):
            evaluate(FIXTURE,p,fingerprint(p),[o,o])
        o["request"]["messages"][0]["content"] = "Changed"
        self.assertEqual(evaluate(FIXTURE,p,fingerprint(p),[o])["reports"]["A"]["invalid"],1)

    def test_no_bool_integer_coercion(self):
        p = plan("development")
        s = next(x for x in p["slots"] if x["task"] == "dev_flag")
        o = observation(s,value={"answer":0})
        self.assertEqual(evaluate(FIXTURE,p,fingerprint(p),[o])["reports"]["A"]["invalid"],1)


if __name__ == "__main__":
    unittest.main()
