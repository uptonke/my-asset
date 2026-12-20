from dataclasses import replace
import unittest
from unittest.mock import patch

from aos.dual_benchmark import CASES, NAV, RISK, _context
from aos.orchestrator import Criteria, coordinate, task_budget
from aos.provider_contract import ContractError
from aos.safe_function_calling import _worker, digest


class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.context = _context(CASES[0])
        self.budget = task_budget("joint", self.context)

    def test_route_and_replay_only_requested_metrics(self):
        for task, role, metric in (("nav", "CIO", NAV), ("risk", "CRO", RISK)):
            with self.subTest(task=task), patch("aos.safe_function_calling._worker",
                                                wraps=_worker) as worker:
                result = coordinate(task, context=self.context, budget=task_budget(task, self.context))
                self.assertEqual(result["status"], "COMPLETE")
                self.assertEqual(list(result["findings"]), [role])
                self.assertEqual([call.args[0] for call in worker.call_args_list], [metric[0]] * 2)
                self.assertEqual(result["audit"]["status"], "REPRODUCED")

    def test_all_benchmark_cases_including_zero_and_rejected_plan(self):
        for case in CASES:
            context = _context(case)
            with self.subTest(case=case.name), patch("aos.safe_function_calling._worker",
                                                     wraps=_worker) as worker:
                result = coordinate("joint", context=context, budget=task_budget("joint", context),
                                    invalid_plan=case.invalid_plan)
                self.assertEqual(result["actual_provider_calls"], 0)
                self.assertFalse(result["execution_permission"])
                if case.expected_answer:
                    self.assertEqual(result["status"], "COMPLETE")
                    self.assertEqual(result["findings"]["CRO"]["value"], case.tracking_error)
                    self.assertEqual(worker.call_count, 4)
                else:
                    self.assertEqual(result["status"], "ABSTAIN")
                    self.assertEqual(result["findings"], {})
                    self.assertEqual(worker.call_count, 0 if case.invalid_plan else 2)
                self.assertEqual(result.pop("report_sha256"), digest(result))

    def test_screen_equality_disagreement_and_both_unmet(self):
        for nav, risk, status in [(110, 4, "COMPLETE"), (109, 3, "NEEDS_REVIEW"),
                                  (111, 4, "NEEDS_REVIEW"), (111, 3, "CRITERIA_UNMET")]:
            with self.subTest(nav=nav, risk=risk):
                report = coordinate("screen", context=self.context, budget=self.budget,
                                    criteria=Criteria(nav, risk))
                self.assertEqual(report["status"], status)
                self.assertEqual(report["opinions"]["CIO"]["met"], 110 >= nav)
                self.assertEqual(report["opinions"]["CRO"]["met"], 4 <= risk)
                if status == "NEEDS_REVIEW":
                    self.assertEqual(report["reason"], "OPINION_CONFLICT")
                    self.assertEqual(report["findings"], {})

    def test_all_budget_dimensions_and_invalid_inputs_block_before_dispatch(self):
        with patch("aos.safe_function_calling._worker") as worker:
            for field in ("max_calls", "max_rows", "max_worker_ms", "max_manifest_bytes_total"):
                budget = replace(self.budget, **{field: getattr(self.budget, field) - 1})
                with self.assertRaisesRegex(ContractError, "SAFETY_BUDGET"):
                    coordinate("joint", context=self.context, budget=budget)
            for task, criteria in [("screen", None), ("unknown", None), ("risk", Criteria(0, 0)),
                                   ("screen", Criteria(True, 4)), ("screen", Criteria(110, -1))]:
                with self.assertRaises(ContractError):
                    coordinate(task, context=self.context, budget=self.budget, criteria=criteria)
            with self.assertRaisesRegex(ContractError, "SCOPE"):
                coordinate("joint", context=self.context,
                           budget=replace(self.budget, approved_names=(NAV[0],)))
            worker.assert_not_called()

    def test_audit_disagreement_overrides_positive_opinions(self):
        from aos.dual_research_agent import run_dual_research

        def altered(*args, **kwargs):
            report = run_dual_research(*args, **kwargs)
            report["roles"]["CRO"]["evidence"][0]["row"]["value"] = 0
            report.pop("report_sha256")
            report["report_sha256"] = digest(report)
            return report

        with patch("aos.orchestrator.run_dual_research", side_effect=altered):
            report = coordinate("screen", context=self.context, budget=self.budget,
                                criteria=Criteria(100, 5))
        self.assertEqual(report["reason"], "CRO_ROW_MISMATCH")
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["opinions"], {})
        self.assertEqual(report["findings"], {})

    def test_missing_audit_receipt_blocks_output(self):
        with patch("aos.orchestrator.audit", return_value={"status": "REPRODUCED",
                                                           "replay_receipts": {}}):
            result = coordinate("joint", context=self.context, budget=self.budget)
        self.assertEqual(result["reason"], "AUDIT_INCOMPLETE")
        self.assertEqual(result["findings"], {})
