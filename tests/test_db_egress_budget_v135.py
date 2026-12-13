"""DB 1.3.5 private budget contract with synthetic numbers only."""
import importlib.util
from pathlib import Path
import unittest
from copy import deepcopy

spec=importlib.util.spec_from_file_location("budget",Path(__file__).resolve().parents[1]/"scripts/db_egress_budget_v135.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def fixture():
    return {"scope":"ORGANIZATION_FREE_PLAN","same_organization_confirmed":True,
            "cycle_start":"2026-11-20T00:00:00Z","cycle_end":"2026-12-20T00:00:00Z",
            "current":{"at":"2026-12-10T00:00:00Z","uncached_bytes":3_000_000_000,"cached_bytes":100_000_000},
            "previous":{"at":"2026-12-08T00:00:00Z","uncached_bytes":2_400_000_000,"cached_bytes":100_000_000},
            "database_bytes":400_000_000,"organization_storage_bytes":10_000_000}


class BudgetTests(unittest.TestCase):
    def test_independent_quotas_and_forecast(self):
        out=m.evaluate(fixture())
        u=out["egress"]["uncached_bytes"]; c=out["egress"]["cached_bytes"]
        self.assertEqual(u["daily_budget_bytes"],200_000_000)
        self.assertEqual(u["observed_daily_bytes"],300_000_000)
        self.assertEqual(u["projected_cycle_bytes"],6_000_000_000)
        self.assertEqual(u["forecast_status"],"ABOVE_LIMIT")
        self.assertEqual(c["projected_cycle_bytes"],100_000_000)
        self.assertEqual(c["forecast_status"],"WITHIN_LIMIT")
        self.assertEqual(out["database"]["status"],"WATCH")

    def test_missing_previous_never_fabricates_rate(self):
        d=fixture();del d["previous"]
        out=m.evaluate(d)["egress"]["uncached_bytes"]
        self.assertIsNone(out["projected_cycle_bytes"])
        self.assertEqual(out["forecast_status"],"INSUFFICIENT_METERED_HISTORY")

    def test_short_window_no_forecast(self):
        d=fixture();d["previous"]["at"]="2026-12-09T23:00:00Z"
        self.assertIsNone(m.evaluate(d)["egress"]["uncached_bytes"]["observed_daily_bytes"])

    def test_counter_reset_and_wrong_cycle_block(self):
        for changes in ({"at":"2026-11-19T00:00:00Z"},{"uncached_bytes":4_000_000_000}):
            d=fixture();d["previous"].update(changes)
            with self.assertRaises(ValueError):m.evaluate(d)

    def test_unconfirmed_scope_blocks(self):
        d=fixture();d["same_organization_confirmed"]=False
        with self.assertRaises(ValueError):m.evaluate(d)

    def test_invalid_counts_and_time(self):
        for n in (True,-1,1.1):
            d=fixture();d["current"]["uncached_bytes"]=n
            with self.assertRaises(ValueError):m.evaluate(d)
        d=fixture();d["current"]["at"]="2026-12-10T00:00:00"
        with self.assertRaises(ValueError):m.evaluate(d)

    def test_limit_and_severity(self):
        for used,status in ((0,"NORMAL"),(350,"WATCH"),(425,"HIGH"),(475,"CRITICAL"),(500,"LIMIT_REACHED")):
            self.assertEqual(m.severity(used,500),status)

    def test_edge_coverage_and_no_billing_extrapolation(self):
        a={"start":"2026-12-01T00:00:00Z","end":"2026-12-02T00:00:00Z","requests":100,"size_observed":20,"observed_bytes":500}
        b={**a,"start":"2026-12-02T00:00:00Z","end":"2026-12-03T00:00:00Z","requests":80}
        out=m.compare_edge(a,b)
        self.assertEqual(out["before"]["coverage_pct"],20)
        self.assertAlmostEqual(out["request_change_pct"],-20)
        self.assertNotIn("billed_bytes",out)
        self.assertNotIn("byte_savings_pct",out)
        self.assertEqual(m.compare_edge(a,a)["comparison"],"NONCOMPARABLE_WINDOWS")

    def test_invalid_coverage(self):
        a={"start":"2026-12-01T00:00:00Z","end":"2026-12-02T00:00:00Z","requests":10,"size_observed":11,"observed_bytes":5}
        with self.assertRaises(ValueError):m.edge_summary(a)


if __name__=="__main__":
    unittest.main()
