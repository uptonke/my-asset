"""Lightweight projection-contract tests, no database or market imports."""
import ast
from pathlib import Path
from typing import Dict, Any
import unittest
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]


def source(path):
    return (ROOT / path).read_text(encoding="utf-8")


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(source("scripts/update_stock_meta.py"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == "fetch_portfolio_row")
        def fail(message):
            raise RuntimeError(message)
        ns = dict(Dict=Dict, Any=Any, SUPABASE_TABLE="portfolio_db",
                  PORTFOLIO_ROW_ID="1", fail=fail)
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "<projection>", "exec"), ns)
        self.fetch = ns["fetch_portfolio_row"]
        self.client = MagicMock()
        self.table = self.client.table.return_value
        self.response = self.table.select.return_value.eq.return_value.single.return_value.execute.return_value

    def test_default_preserves_full_row(self):
        self.response.data = {"ledger_data": [], "performance_attribution": {"example": 1}}
        self.assertEqual(self.fetch(self.client), self.response.data)
        self.table.select.assert_called_once_with("*")

    def test_ledger_history_projection(self):
        self.response.data = {"ledger_data": [], "history_data": []}
        self.assertEqual(self.fetch(self.client, ledger_history_only=True), self.response.data)
        self.table.select.assert_called_once_with("ledger_data,history_data")

    def test_missing_projected_field_fails(self):
        self.response.data = {"ledger_data": []}
        with self.assertRaises(RuntimeError):
            self.fetch(self.client, ledger_history_only=True)

    def test_reviewed_callers(self):
        for path in ("scripts/capture_private_nav.py", "scripts/publish_cro_counterfactual_v1710.py"):
            self.assertIn("q.fetch_portfolio_row(client, ledger_history_only=True)", source(path))

    def test_daily_pipeline_projection(self):
        text = source("main.py")
        self.assertIn('select("ledger_data").limit(1).execute()', text)
        self.assertIn('select("ledger_data,stock_meta,settings,history_data,chaos_meta").limit(1).execute()', text)
        ast.parse(text)


if __name__ == "__main__":
    unittest.main()
