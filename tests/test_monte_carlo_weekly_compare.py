import sys
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import monte_carlo_prospective as pro


class WeeklyForecastComparison(TestCase):
    @classmethod
    def setUpClass(cls):
        days = [str(date.fromisoformat(pro.START) + timedelta(weeks=i)) for i in range(-51, 2)]
        returns = np.random.default_rng(71).normal(0, .02, (53, 2))
        cls.pair = []
        for i in range(2):
            dates = days[i:i+52]
            origin = dates[-1]
            weights = np.array([.5, .4 - i*.05])
            record = dict(origin=origin, observed_at=pro.decision(origin).isoformat(), protocol=pro.PROTOCOL,
                          research_only=True, execution_permission=False, forecast_status="BLOCKED",
                          weights=dict(zip(("A","B"), weights.tolist())), forecasts={}, returns={},
                          paths=20000, seed=42, training_weeks=52, panel_sha256=str(i)*64)
            pro.fill_forecasts(record, dates, returns[i:i+52], weights)
            cls.pair.append(record)
        cls.end = days[-1]

    def test_complete_grid_and_units(self):
        result = pro.weekly_comparison(self.pair, self.end)
        self.assertEqual(result["status"], "COMPARABLE")
        self.assertEqual(len(result["rows"]), 18)
        self.assertTrue(result["weights_changed"])
        self.assertNotIn("weights", result)
        indexed = {(row["horizon"], row["model"], row["level"]): row for row in result["rows"]}
        for h in (1, 13):
            for model in ("NORMAL_SHRINK", "STUDENT_T_SHRINK", "HISTORICAL_SIMULATION"):
                for level in (.95, .975, .99):
                    row = indexed[h, model, level]
                    for metric in ("var", "es"):
                        a, b = [r["forecasts"][str(h)][model][str(level)][metric] for r in self.pair]
                        self.assertAlmostEqual(row[metric]["previous_pct"], 100*a, places=10)
                        self.assertAlmostEqual(row[metric]["current_pct"], 100*b, places=10)
                        self.assertAlmostEqual(row[metric]["delta_pp"], 100*b-100*a, places=10)

    def test_loss_direction_and_zero(self):
        pair = deepcopy(self.pair)
        for record, var, es in zip(pair, (.02, .025), (.04, .04)):
            record["forecasts"]["13"]["NORMAL_SHRINK"]["0.95"].update(var=var, es=es)
        rows = pro.weekly_comparison(pair, self.end)["rows"]
        cell = next(r for r in rows if (r["horizon"], r["model"], r["level"]) == (13, "NORMAL_SHRINK", .95))
        self.assertAlmostEqual(cell["var"]["delta_pp"], .5, places=12)
        self.assertEqual(cell["es"]["delta_pp"], 0)

    def test_no_substitution(self):
        for records, expected in [([], "CURRENT_MISSING"), (self.pair[:1], "CURRENT_MISSING"),
                                  (self.pair[1:], "PREVIOUS_MISSING")]:
            self.assertEqual(pro.weekly_comparison(records, self.end)["status"], expected)
        pair = deepcopy(self.pair)
        pair[0]["origin"] = "2026-12-05"
        self.assertEqual(pro.weekly_comparison(pair, self.end)["status"], "PREVIOUS_MISSING")

    def test_reject_partial_grid_or_changed_basis(self):
        for field, value in (("seed", 8), ("training_weeks", 51), ("paths", 10000),
                             ("forecast_status", "BLOCKED"), ("panel_sha256", ""), ("panel_sha256", "1"*64), ("weights", {"A": 1.1}),
                             ("execution_permission", True), ("protocol", "OTHER")):
            pair = deepcopy(self.pair)
            pair[0][field] = value
            self.assertNotIn("rows", pro.weekly_comparison(pair, self.end))
        pair = deepcopy(self.pair)
        del pair[1]["method"]
        self.assertEqual(pro.weekly_comparison(pair, self.end)["status"], "METHOD_MISSING")
        pair = deepcopy(self.pair)
        pair[0]["method"]["version"] = "different"
        self.assertEqual(pro.weekly_comparison(pair, self.end)["status"], "METHOD_CHANGED")
        for field, value in (("es", -9), ("es", float("nan")), ("var", True), ("forecast_tail_mass", 1)):
            pair = deepcopy(self.pair)
            pair[1]["forecasts"]["13"][pro.MODELS[0]]["0.95"][field] = value
            self.assertNotIn("rows", pro.weekly_comparison(pair, self.end))
        pair = deepcopy(self.pair)
        del pair[0]["forecasts"]["1"][pro.MODELS[-1]]["0.99"]
        self.assertNotIn("rows", pro.weekly_comparison(pair, self.end))

    def test_verified_readback_and_tampering(self):
        rows = []
        for r in self.pair:
            raw = pro.encode(r)
            rows.append(dict(origin=r["origin"], observed_at=r["observed_at"], recorded_at=r["observed_at"],
                             payload_sha256=pro.digest(raw), payload=raw))
        client = Mock()
        query = client.table.return_value.select.return_value.order.return_value
        query.gt.return_value = query
        for valid in (True, False):
            if not valid:
                rows[0]["payload"] += " "
            query.limit.return_value.execute.side_effect = [Mock(data=rows), Mock(data=[])]
            result = pro.capture_status({"nav_as_of": self.end}, {}, client, enabled=True)
            if valid:
                self.assertEqual(result["weekly_comparison"]["status"], "COMPARABLE")
            else:
                self.assertEqual(result["status"], "ARCHIVE_FAILED")
                self.assertNotIn("weekly_comparison", result)
        client.table.return_value.insert.assert_not_called()
