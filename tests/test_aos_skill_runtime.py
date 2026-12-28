"""Offline tests and negative controls for opt-in Skill-first runtime wrapper."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from aos import public_monitor as monitor
from aos.dual_benchmark import CASES, _context
from aos.independent_financial import financial_context, financial_panel
from aos.independent_te import fixture_panel
from aos.orchestrator import Criteria, coordinate, task_budget
from aos.provider_contract import ContractError
from aos.public_monitor_reader import inspect_run
from aos.research_skill_registry import catalog_digest, resolve_skill
from aos.safe_function_calling import digest
from aos.skill_runtime import (
    BUNDLE_VERSION,
    run_public_monitor_skill,
    run_skill_task,
    verify_skill_bundle,
)


class SkillRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.cat_pin = catalog_digest()

    def test_all_orchestrator_tasks_parity_and_verified_sidecar(self):
        complete_case = CASES[0]
        ctx = _context(complete_case)
        for task, panel in (
            ("nav", None),
            ("risk", fixture_panel()),
            ("joint", fixture_panel()),
        ):
            with self.subTest(task=task):
                budget = task_budget(task, ctx)
                baseline = coordinate(task, context=ctx, budget=budget, panel=panel)
                bundle = run_skill_task(
                    task,
                    context=ctx,
                    budget=budget,
                    expected_catalog_sha256=self.cat_pin,
                    panel=panel,
                )
                self.assertEqual(bundle["version"], BUNDLE_VERSION)
                self.assertEqual(bundle["report"], baseline)
                self.assertEqual(bundle["report"]["report_sha256"], baseline["report_sha256"])
                self.assertIs(bundle["research_only"], True)
                self.assertIs(bundle["execution_permission"], False)
                self.assertIs(bundle["ledger_write_permission"], False)
                self.assertIs(bundle["live_call_authorized"], False)
                self.assertGreater(len(bundle["skill_receipts"]), 0)
                verified = verify_skill_bundle(
                    bundle,
                    expected_bundle_sha256=bundle["bundle_sha256"],
                    expected_catalog_sha256=self.cat_pin,
                )
                self.assertEqual(verified["status"], "VERIFIED")
                for rec in bundle["skill_receipts"]:
                    self.assertEqual(rec["cost_basis"], "UNKNOWN")
                    self.assertIsNone(rec["cost_usd_micros"])

        # Screen task: conflict yields NEEDS_REVIEW with exact baseline parity.
        budget = task_budget("screen", ctx)
        criteria = Criteria(min_nav_twd=110, max_tracking_error_pct=3)
        baseline_screen = coordinate("screen", context=ctx, budget=budget, criteria=criteria)
        bundle_screen = run_skill_task(
            "screen",
            context=ctx,
            budget=budget,
            expected_catalog_sha256=self.cat_pin,
            criteria=criteria,
        )
        self.assertEqual(bundle_screen["report"], baseline_screen)
        self.assertEqual(bundle_screen["report"]["status"], "NEEDS_REVIEW")
        verify_skill_bundle(bundle_screen, expected_bundle_sha256=bundle_screen["bundle_sha256"])

        # Financial 52w task: exact parity + AUDITOR financial_recompute_52w receipt.
        fin_ctx = financial_context()
        fin_budget = task_budget("financial", fin_ctx)
        fin_panel = financial_panel()
        fin_base = coordinate("financial", context=fin_ctx, budget=fin_budget, panel=fin_panel)
        fin_bundle = run_skill_task(
            "financial",
            context=fin_ctx,
            budget=fin_budget,
            expected_catalog_sha256=self.cat_pin,
            panel=fin_panel,
        )
        self.assertEqual(fin_bundle["report"], fin_base)
        auditor_recs = [r for r in fin_bundle["skill_receipts"] if r["role_id"] == "AUDITOR"]
        self.assertEqual(len(auditor_recs), 1)
        self.assertEqual(auditor_recs[0]["skill_id"], "financial_recompute_52w")
        verify_skill_bundle(fin_bundle, expected_bundle_sha256=fin_bundle["bundle_sha256"])

    def test_invalid_plan_abstains_with_receipt_recorded(self):
        invalid_case = next(c for c in CASES if c.invalid_plan)
        ctx = _context(invalid_case)
        budget = task_budget("joint", ctx)
        bundle = run_skill_task(
            "joint",
            context=ctx,
            budget=budget,
            expected_catalog_sha256=self.cat_pin,
            invalid_plan=True,
        )
        self.assertEqual(bundle["report"]["status"], "ABSTAIN")
        self.assertTrue(all(r["status"] == "ABSTAIN" for r in bundle["skill_receipts"]))
        verify_skill_bundle(bundle, expected_bundle_sha256=bundle["bundle_sha256"])

    def test_negative_controls_and_tamper_detection(self):
        ctx = _context(CASES[0])
        budget = task_budget("joint", ctx)

        # Missing or wrong catalog pin fails closed before running any worker.
        for bad_pin in (None, "", "0" * 64):
            with self.subTest(bad_pin=bad_pin):
                with self.assertRaisesRegex(ContractError, "CATALOG_DIGEST_MISMATCH"):
                    run_skill_task(
                        "joint",
                        context=ctx,
                        budget=budget,
                        expected_catalog_sha256=bad_pin,
                    )

        # Wrong per-role skill pin fails closed.
        cio_pin = resolve_skill("portfolio_snapshot_check", role="CIO")["skill"]["digest"]
        with self.assertRaisesRegex(ContractError, "SKILL_DIGEST_MISMATCH"):
            run_skill_task(
                "joint",
                context=ctx,
                budget=budget,
                expected_catalog_sha256=self.cat_pin,
                skill_pins={"CIO": "f" * 64},
            )
        # Valid explicit skill pin succeeds.
        ok = run_skill_task(
            "joint",
            context=ctx,
            budget=budget,
            expected_catalog_sha256=self.cat_pin,
            skill_pins={"CIO": cio_pin},
        )
        self.assertEqual(ok["report"]["status"], "COMPLETE")

        # Unknown task rejected.
        with self.assertRaisesRegex(ContractError, "TASK_SCOPE"):
            run_skill_task(
                "unknown_task",
                context=ctx,
                budget=budget,
                expected_catalog_sha256=self.cat_pin,
            )

        # Tampered report inside bundle detected by verify_skill_bundle.
        bad_report = deepcopy(ok)
        bad_report["report"]["status"] = "BLOCKED"
        with self.assertRaisesRegex(ContractError, "BUNDLE_DIGEST_MISMATCH"):
            verify_skill_bundle(bad_report, expected_bundle_sha256=ok["bundle_sha256"])

        # Re-hashed bundle with tampered receipt or mismatched report digest still rejected.
        bad_receipt = deepcopy(ok)
        bad_receipt.pop("bundle_sha256")
        bad_receipt["skill_receipts"][0]["status"] = "DENIED"
        bad_receipt["bundle_sha256"] = digest(bad_receipt)
        with self.assertRaisesRegex(ContractError, "RECEIPT_DIGEST_MISMATCH"):
            verify_skill_bundle(bad_receipt, expected_bundle_sha256=bad_receipt["bundle_sha256"])

        mismatch_cat = deepcopy(ok)
        with self.assertRaisesRegex(ContractError, "CATALOG_DIGEST_MISMATCH"):
            verify_skill_bundle(
                mismatch_cat,
                expected_bundle_sha256=ok["bundle_sha256"],
                expected_catalog_sha256="a" * 64,
            )

        # Re-hashed bundle with tampered report contents (invalid report_sha256) rejected.
        tampered_report = deepcopy(ok)
        tampered_report.pop("bundle_sha256")
        tampered_report["report"]["findings"] = {}
        tampered_report["bundle_sha256"] = digest(tampered_report)
        with self.assertRaisesRegex(ContractError, "BUNDLE_REPORT_DIGEST_MISMATCH"):
            verify_skill_bundle(tampered_report)

        # Re-hashed bundle with missing or duplicate role receipt rejected.
        missing_role = deepcopy(ok)
        missing_role.pop("bundle_sha256")
        missing_role["skill_receipts"] = missing_role["skill_receipts"][:1]
        missing_role["bundle_sha256"] = digest(missing_role)
        with self.assertRaisesRegex(ContractError, "BUNDLE_RECEIPTS"):
            verify_skill_bundle(missing_role)

        dup_role = deepcopy(ok)
        dup_role.pop("bundle_sha256")
        dup_role["skill_receipts"] = [dup_role["skill_receipts"][0]] * len(dup_role["skill_receipts"])
        dup_role["bundle_sha256"] = digest(dup_role)
        with self.assertRaisesRegex(ContractError, "BUNDLE_RECEIPTS"):
            verify_skill_bundle(dup_role)

    def test_public_monitor_skill_wrapper_preserves_event_log_and_sidecar(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            for sample_name, expected_reason in (("published", None), ("closed", "MARKET_CLOSED")):
                with self.subTest(sample=sample_name):
                    source, day, body = monitor.sample(sample_name)
                    out = run_public_monitor_skill(
                        root,
                        source,
                        day,
                        expected_catalog_sha256=self.cat_pin,
                        body=body,
                    )
                    self.assertEqual(
                        inspect_run(out["run_dir"], out["events_sha256"]),
                        {"status": "COMPLETED", "reason_code": expected_reason},
                    )
                    rec = out["skill_receipt"]
                    self.assertEqual(rec["role_id"], "PUBLIC_MONITOR")
                    self.assertEqual(rec["skill_id"], "twse_public_monitor_brief")
                    self.assertEqual(rec["status"], "COMPLETE")
                    self.assertEqual(rec["cost_basis"], "UNKNOWN")
                    self.assertIsNone(rec["cost_usd_micros"])
                    self.assertIs(rec["execution_permission"], False)

            # Wrong catalog pin fails closed before writing any run directory.
            source, day, body = monitor.sample("published")
            before = set(root.iterdir())
            with self.assertRaisesRegex(ContractError, "CATALOG_DIGEST_MISMATCH"):
                run_public_monitor_skill(
                    root,
                    source,
                    day,
                    expected_catalog_sha256="0" * 64,
                    body=body,
                )
            self.assertEqual(set(root.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
