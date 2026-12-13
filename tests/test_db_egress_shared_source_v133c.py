"""Offline combined acceptance: one source, isolation, and fail-closed final check."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "shared_source", ROOT / "scripts/db_shared_private_source_v133c.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class SharedPrivateSourceTests(unittest.TestCase):
    def setUp(self):
        self.client = object()
        self.parent = {"report_id": "synthetic", "nested": {"x": 1}}
        self.detail = {"panel": {"rows": [1, 2]}}
        self.row = {"ledger_data": [], "history_data": [],
                    "attribution_benchmark_policy": None,
                    "performance_attribution": self.parent}
        self.read = Mock(return_value=(self.parent, self.detail))
        self.validate = Mock(return_value=self.parent)
        self.mc = Mock(return_value={"status": "RESEARCH_ONLY"})
        self.cro = Mock(return_value=0)
        self.current = Mock(return_value=deepcopy(self.row))

    def run_gate(self, mode="strict", source_recheck=None):
        return mod.run_shared(self.client, self.row, read_detail=self.read,
                              validate_parent=self.validate, mc_build=self.mc,
                              cro_audit=self.cro, read_current=self.current, mode=mode, source_recheck=source_recheck)

    def test_one_read_two_audits(self):
        self.assertEqual(self.run_gate(), 0)
        self.read.assert_called_once_with(self.row)
        self.validate.assert_called_once_with(self.row)
        self.mc.assert_called_once_with(self.parent, self.detail,
                                        n_sims=20000, backtesting=False)
        self.cro.assert_called_once_with(self.client, self.parent, self.detail)
        self.current.assert_called_once_with(self.client)

    def test_consumers_are_isolated(self):
        def mutate(parent, detail, **kwargs):
            parent["nested"]["x"] = 9
            detail["panel"]["rows"].clear()
            return {"status": "RESEARCH_ONLY"}
        self.mc.side_effect = mutate
        self.assertEqual(self.run_gate(), 0)
        self.assertEqual(self.parent["nested"]["x"], 1)
        self.assertEqual(self.detail["panel"]["rows"], [1, 2])
        self.cro.assert_called_once_with(self.client, self.parent, self.detail)

    def test_each_audit_required(self):
        self.mc.return_value = {"status": "BLOCKED"}
        self.assertEqual(self.run_gate(), 1)
        self.cro.assert_called_once()
        self.mc.return_value = {"status": "RESEARCH_ONLY"}
        self.cro.return_value = 1
        self.assertEqual(self.run_gate(), 1)

    def short_result(self):
        return {
            "status": "PARTIAL_RESEARCH", "reason": "SHORT_HISTORY_RESEARCH_ONLY",
            "research_only": True, "execution_permission": False, "trade_signal_enabled": False,
            "parameters": {"short_minimum_weeks": 52, "full_minimum_weeks": 104},
            "sample_eligibility": {"full_gate_eligible": False},
            "simulation": {"status": "RESEARCH_ONLY", "execution_permission": False, "sample_weeks": 70},
            "clipping_audit": {"unclipped_tail": {}},
            "source": {"weeks": 70},
        }

    def test_short_history_only_passes_explicit_source_mode(self):
        self.mc.return_value = self.short_result()
        self.assertEqual(self.run_gate(), 1)
        self.assertEqual(self.run_gate("source"), 0)

    def test_source_mode_never_accepts_model_failure(self):
        for changed in ({"reason": "SHORT_HISTORY_MODELS_INCOMPLETE"},
                        {"clipping_audit": {"unclipped_tail": None}},
                        {"execution_permission": True},
                        {"simulation": {"status": "BLOCKED"}},
                        {"source": {"weeks": 51}},
                        {"reason": "private text must not be emitted"}):
            with self.subTest(changed=changed):
                self.mc.return_value = {**self.short_result(), **changed}
                self.assertEqual(self.run_gate("source"), 1)

    def test_source_mode_requires_cro(self):
        self.mc.return_value = self.short_result()
        self.cro.return_value = 1
        self.assertEqual(self.run_gate("source"), 1)

    def test_source_change_or_missing_field_blocks(self):
        for changed in ({**self.row, "ledger_data": [1]},
                        {k:v for k,v in self.row.items() if k!="attribution_benchmark_policy"}):
            with self.subTest(changed=changed):
                self.current.return_value = changed
                with self.assertRaisesRegex(ValueError, "SHARED_SOURCE_CHANGED"):
                    self.run_gate()

    def test_invalid_source_never_runs_audit(self):
        self.validate.side_effect = ValueError("STALE")
        with self.assertRaises(ValueError):
            self.run_gate()
        self.read.assert_not_called()
        self.mc.assert_not_called()
        self.cro.assert_not_called()

    def test_light_recheck_does_not_fetch_full_row(self):
        check=Mock(return_value=True)
        self.assertEqual(self.run_gate(source_recheck=check),0)
        check.assert_called_once_with(self.client,self.row)
        self.current.assert_not_called()

    def test_light_mismatch_never_falls_back(self):
        check=Mock(return_value=False)
        with self.assertRaisesRegex(ValueError,"SHARED_SOURCE_CHANGED"):
            self.run_gate(source_recheck=check)
        self.current.assert_not_called()

    def test_mismatched_parent_blocks(self):
        self.read.return_value = ({"report_id": "different"}, self.detail)
        with self.assertRaisesRegex(ValueError, "SHARED_SOURCE_MISMATCH"):
            self.run_gate()
        self.mc.assert_not_called()
        self.cro.assert_not_called()


if __name__ == "__main__":
    unittest.main()
