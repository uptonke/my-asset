from dataclasses import replace
from hashlib import sha256
import json
import unittest

from aos.independent_financial import financial_context, financial_panel, recompute_financial
from aos.provider_contract import ContractError
from aos.research_auditor import audit_financial
from aos.safe_function_calling import digest


def panel_with(**changes):
    panel = financial_panel()
    data = json.loads(panel.raw)
    data.update(changes)
    raw = json.dumps(data).encode()
    return replace(panel, raw=raw, expected_sha256=sha256(raw).hexdigest())


class FinancialAuditTests(unittest.TestCase):
    def setUp(self):
        self.context = financial_context()
        self.panel = financial_panel()
        self.data = json.loads(self.panel.raw)

    def test_exact_example_with_deposit_and_boundary_withdrawal(self):
        # Week 1: (113 - 96 - 7) / (96 + 7 * 4/7) = 10%.
        # Week 2: (110 - 113 + 3) / 113 = 0. Remaining 50 weeks flat.
        result = audit_financial(self.context, self.panel)
        self.assertEqual(result["status"], "MATCHED")
        self.assertEqual(result["verified"], {"PORT_NAV": 110, "RET_DIETZ": 10.04,
                                             "EFF_VOL": 10, "EFF_SHARPE": 1})
        self.assertFalse(result["execution_permission"])
        self.assertEqual(result.pop("audit_sha256"), digest(result))

    def test_each_wrong_primary_claim_suppresses_all_values(self):
        for metric in ("PORT_NAV", "RET_DIETZ", "EFF_VOL", "EFF_SHARPE"):
            with self.subTest(metric=metric):
                result = audit_financial(financial_context({metric: 9}), self.panel)
                self.assertEqual(result["reason"], "INDEPENDENT_" + metric + "_CONFLICT")
                self.assertEqual(result["verified"], {})

    def test_all_dates_and_amounts_are_checked(self):
        for index in range(53):
            for column, value in [(0, "2024-01-01"), (1, None), (1, False), (1, 0)]:
                history = [row.copy() for row in self.data["history"]]
                history[index][column] = value
                with self.subTest(index=index, column=column), self.assertRaises(ContractError):
                    recompute_financial(panel_with(history=history), self.context)

    def test_reject_missing_late_or_mismatched_evidence(self):
        positions, flows = self.data["positions"], self.data["flows"]
        for panel in [replace(self.panel, raw=self.panel.raw + b" "),
                      panel_with(currency="USD"), panel_with(owner_scope="fixture-foreign"),
                      panel_with(available_at="2026-12-12T00:00:00Z"),
                      panel_with(history=self.data["history"][1:]), panel_with(cash=None),
                      panel_with(positions=positions * 2), panel_with(cash=11),
                      panel_with(flows=flows * 2), panel_with(flows=[dict(flows[0], amount=-7)]),
                      panel_with(flows=[dict(flows[1], date="2025-12-06")]),
                      panel_with(flows=[dict(flows[1], date="2026-12-06")]),
                      panel_with(flows=[dict(flows[1], date="2025-12-07", amount=-112)])]:
            with self.assertRaises(ContractError):
                recompute_financial(panel, self.context)

    def test_zero_volatility_has_no_sharpe(self):
        history = [[day, 110] for day, _ in self.data["history"]]
        panel = panel_with(history=history, flows=[])
        values = recompute_financial(panel, self.context)
        self.assertEqual(values["RET_DIETZ"], 0)
        self.assertEqual(values["EFF_VOL"], 0)
        self.assertIsNone(values["EFF_SHARPE"])
        result = audit_financial(financial_context({"RET_DIETZ": 0, "EFF_VOL": 0, "EFF_SHARPE": 0}), panel)
        self.assertEqual(result["reason"], "SHARPE_UNDEFINED")
        self.assertEqual(result["verified"], {})

    def test_source_reuse_and_sample_mismatch_are_blocked(self):
        for field, value, reason in [("statistical_n", 51, "FINANCIAL_SAMPLE_MISMATCH"),
                                     ("source_sha256", self.panel.expected_sha256, "FINANCIAL_SOURCE_REUSED")]:
            manifest = json.loads(self.context.raw_manifest)
            for metric in ("RET_DIETZ", "EFF_VOL", "EFF_SHARPE"):
                manifest["provenance"][metric][field] = value
            raw = json.dumps(manifest, separators=(",", ":"))
            context = replace(self.context, raw_manifest=raw, expected_sha256=sha256(raw.encode()).hexdigest())
            result = audit_financial(context, self.panel)
            self.assertEqual(result["reason"], reason)
            self.assertEqual(result["verified"], {})

    def test_loss_and_negative_sharpe(self):
        # 100 to 90 in the first week, followed by 51 flat returns.
        history = [[day, 90 if i else 100] for i, (day, _) in enumerate(self.data["history"])]
        panel = panel_with(history=history, flows=[], positions=[], cash=90)
        values = recompute_financial(panel, self.context)
        self.assertEqual(values["RET_DIETZ"], -10.03)
        self.assertAlmostEqual(values["EFF_VOL"], 10)
        self.assertAlmostEqual(values["EFF_SHARPE"], -1)
