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


class HoldingsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(ticker=t, currency=c, shares=1, market_value_twd=v)
                     for t, c, v in (("B", "USD", 30), ("A", "TWD", 50), ("C", "TWD", 15), ("D", "USD", 5))]

    def test_complete_portfolio_and_independent_recalculation(self):
        from aos.orchestrator import coordinate_holdings
        from aos.research_auditor import audit_holdings

        phases = []
        report = coordinate_holdings(self.rows, progress=phases.append)
        self.assertEqual(phases, ["CIO", "CRO", "AUDITOR", "REPORTING"])
        cio, cro = report["CIO"], report["CRO"]
        self.assertEqual(cio["total_twd"], 100)
        self.assertEqual(cio["weights"], {"A": .5, "B": .3, "C": .15, "D": .05})
        self.assertEqual(cio["currency_weights"], {"TWD": .65, "USD": .35})
        self.assertEqual(cio["currency_twd"], {"TWD": 65, "USD": 35})
        self.assertEqual(cro["loss_twd_1pct"], {"A": .5, "B": .3, "C": .15, "D": .05})
        self.assertAlmostEqual(cro["effective_count"], 200 / 73)
        self.assertEqual(cro["largest"], "A")
        self.assertAlmostEqual(cro["top_three"], .95)
        self.assertAlmostEqual(cro["hhi"], .365)
        self.assertEqual(report["AUDITOR"], "REPRODUCED")
        for bad in (dict(total_twd=99), dict(weights={"A": .5}), dict(currency_weights={"USD": 1}),
                    dict(currency_twd={"USD": 65, "TWD": 35})):
            with self.assertRaises(ContractError):
                audit_holdings(self.rows, {**cio, **bad}, cro)
        for bad in (dict(largest="B"), dict(top_three=.94), dict(hhi=.366), dict(effective_count=4),
                    dict(loss_twd_1pct={**cro["loss_twd_1pct"], "D": .01})):
            with self.assertRaises(ContractError):
                audit_holdings(self.rows, cio, {**cro, **bad})

    def test_unusable_positions_and_stable_tie(self):
        from aos.orchestrator import coordinate_holdings

        first = self.rows[0]
        for rows in ([], [first, first], [{**first, "currency": "EUR"}], [{**first, "ticker": "X\nY"}],
                     *[[{**first, "market_value_twd": v}] for v in (None, True, 0, -1, float("nan"), float("inf"))]):
            with self.assertRaises(ContractError):
                coordinate_holdings(rows)
        tied = coordinate_holdings([first, {**first, "ticker": "A"}])
        self.assertEqual(tied["CRO"]["largest"], "A")
        self.assertEqual(tied["CRO"]["hhi"], .5)
        single = coordinate_holdings([first])
        self.assertEqual(single["CRO"], dict(largest="B", top_three=1, hhi=1,
                                             effective_count=1, loss_twd_1pct={"B": .3}))
