import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
import performance_ops_v108 as ops


class WeeklyMC(unittest.TestCase):
    def test_routing(self):
        env = {"GITHUB_EVENT_NAME": "schedule", "GITHUB_REF": "refs/heads/main",
               "GITHUB_WORKFLOW": "Update Private Performance Attribution"}
        self.assertTrue(ops.weekly_mc("LEGACY", env))
        for key, value in [("GITHUB_EVENT_NAME", "workflow_dispatch"), ("GITHUB_REF", "refs/heads/dev"),
                           ("GITHUB_WORKFLOW", "Other"), ("PERF_CONTROL_REQUEST", "reserved")]:
            self.assertFalse(ops.weekly_mc("LEGACY", {**env, key: value}))
        for mode in set(ops.MODES) - {"LEGACY"}:
            self.assertFalse(ops.weekly_mc(mode, env))

    def test_last_success(self):
        key = "monte_carlo_research"
        previous = {}
        for day, status in enumerate(["RESEARCH_ONLY", "BLOCKED", "PARTIAL_RESEARCH", None, "RESEARCH_ONLY"], 1):
            now = f"2026-12-0{day}T00:00:00+00:00"
            report = {key: {"status": status, "research_only": True, "execution_permission": False}} if status else {}
            ops.annotate(report, previous, "LEGACY", reuse=False, updated=set(report), now=now)
            if status == "RESEARCH_ONLY":
                last = now
            self.assertEqual(report["ops_metadata"]["mc_last_success_at"], last)
            previous = report
