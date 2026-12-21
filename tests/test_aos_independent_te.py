from dataclasses import replace
from hashlib import sha256
import json
from math import sqrt
import unittest

from aos.dual_benchmark import CASES, Case, _context, benchmark_pair
from aos.independent_te import WeeklyPanel, fixture_panel, recompute
from aos.multi_benchmark import evaluate
from aos.orchestrator import Criteria, coordinate, task_budget
from aos.provider_contract import ContractError
from aos.research_auditor import audit


def changed(panel, **updates):
    data = json.loads(panel.raw)
    data.update(updates)
    raw = json.dumps(data).encode()
    return WeeklyPanel(raw, sha256(raw).hexdigest())


class IndependentEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context, cls.report = benchmark_pair(CASES[0])
        cls.row = cls.report["roles"]["CRO"]["evidence"][0]["row"]
        cls.panel = fixture_panel()

    def test_percent_scale_sample_variance_and_zero(self):
        self.assertAlmostEqual(recompute(self.panel, self.context, self.row), 4, places=10)
        self.assertEqual(recompute(fixture_panel(flat=True), self.context, self.row), 0)
        rows = json.loads(self.panel.raw)["rows"]
        for i, row in enumerate(rows):
            row[1:] = [0, -1 if i == 0 else 0]
        # One 1 pp deviation, 25 zeros: sample variance = 1/26.
        self.assertAlmostEqual(recompute(changed(self.panel, rows=rows), self.context, self.row),
                               sqrt(2), places=12)

    def test_invalid_evidence_blocks_instead_of_falling_back(self):
        for panel in [replace(self.panel, raw=self.panel.raw + b" "),
                      changed(self.panel, owner_scope="fixture-other"),
                      changed(self.panel, basis="OTHER"),
                      changed(self.panel, available_at="2026-12-12T00:00:00Z"),
                      changed(self.panel, fields=["week_end", "portfolio", "benchmark"]),
                      changed(self.panel, rows=json.loads(self.panel.raw)["rows"][:-1])]:
            result = audit(self.report, context=self.context,
                           expected_sha256=self.report["report_sha256"], panel=panel)
            self.assertEqual(result["status"], "BLOCKED")
            self.assertEqual(result["replay_receipts"], {})

    def test_each_week_is_required_and_validated(self):
        for index in range(26):
            for column, value in [(0, "2026-01-01"), (1, None), (2, True), (2, -100)]:
                rows = json.loads(self.panel.raw)["rows"]
                rows[index][column] = value
                with self.assertRaises(ContractError):
                    recompute(changed(self.panel, rows=rows), self.context, self.row)

    def test_risk_joint_and_screen_disallow_conflicting_output(self):
        context = _context(Case("wrong", 9))
        for task in ("risk", "joint", "screen"):
            result = coordinate(task, context=context, budget=task_budget(task, context),
                                criteria=Criteria(100, 10) if task == "screen" else None,
                                panel=self.panel)
            self.assertEqual(result["status"], "BLOCKED")
            self.assertEqual(result["reason"], "INDEPENDENT_TE_CONFLICT")
            self.assertEqual(result["opinions"], {})
            self.assertEqual(result["findings"], {})

    def test_full_experiment(self):
        result = evaluate(independent_te=True)
        self.assertEqual(len(result["cases"]), 10)
        for arm, summary in result["summary"].items():
            self.assertEqual(summary["baseline_correct"], 6)
            self.assertEqual(summary["report_errors_intercepted"], 3 if arm == "triple" else 0)
            self.assertEqual(summary["shared_errors_intercepted"], int(arm == "triple"))
            self.assertEqual(summary["worker_calls"], 30 if arm == "triple" else 18)
        self.assertEqual(result["all_arms_missed"], [])
