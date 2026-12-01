import unittest
import pandas as pd
from scripts.jensen_alpha import (
    build_cash_flow_adjusted_period_returns,
    _benchmark_return_usd,
    _remove_fx_from_twd_return,
    _twd_opportunity_cost_return,
)


class PerformanceSemanticsTests(unittest.TestCase):
    def test_modified_dietz_external_flows(self):
        history = [{"date": "2026-01-01", "assets": 1000},
                   {"date": "2026-01-05", "assets": 1185}]
        ledger = [{"date": "2026-01-03", "type": "Deposit", "totalCashFlow": 100},
                  {"date": "2026-01-05", "type": "Withdraw", "totalCashFlow": -20},
                  {"date": "2026-01-01", "type": "Deposit", "totalCashFlow": 500},
                  {"date": "2026-01-03", "type": "Buy", "totalCashFlow": -50},
                  {"date": "2026-01-06", "type": "Deposit", "totalCashFlow": 500}]
        row = build_cash_flow_adjusted_period_returns(history, ledger).iloc[0]
        self.assertEqual(row["return_method"], "modified_dietz")
        self.assertEqual(row["external_flow"], 80)
        self.assertEqual(row["weighted_external_flow"], 50)
        self.assertEqual(row["dietz_denominator"], 1050)
        self.assertEqual(row["external_flow_count"], 2)
        self.assertAlmostEqual(row["portfolio_return_twd"], 0.1)

    def test_fx_common_numeraire_and_opportunity_cost(self):
        start, end = pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-05")
        index = pd.DatetimeIndex([start, end])
        prices = pd.Series([100.0, 110.0], index=index)
        fx = pd.Series([30.0, 33.0], index=index)
        rf = pd.Series([0.0, 0.0], index=index)
        self.assertAlmostEqual(_remove_fx_from_twd_return(0.1, 0.1), 0.0)
        self.assertAlmostEqual(_benchmark_return_usd(prices, fx, start, end, "TWD"), 0.0)
        self.assertAlmostEqual(_benchmark_return_usd(prices, fx, start, end, "USD"), 0.1)
        self.assertAlmostEqual(_twd_opportunity_cost_return(rf, fx, start, end), 0.1)


    def test_return_source_changes_same_count_and_date(self):
        from scripts.jensen_alpha import return_source_inputs
        history=[{"date":"2026-04-11","assets":1000},{"date":"2026-11-28","assets":1100}]
        ledger=[{"date":"2026-05-01","type":"Deposit","totalCashFlow":100}]
        source=return_source_inputs(history,ledger)
        self.assertEqual(source["ledger"],[["2026-05-01","deposit",100.]])
        changed=[dict(history[0],assets=900),history[1]]
        self.assertNotEqual(return_source_inputs(changed,ledger),source)
        self.assertNotEqual(return_source_inputs(history,[dict(ledger[0],totalCashFlow=200)]),source)
        self.assertNotEqual(return_source_inputs(history[1:],ledger),source)

    def test_rolling_12m_requires_full_contiguous_window(self):
        from scripts.jensen_alpha import _build_rolling_12m_excess
        dates=pd.date_range("2025-01-04",periods=55,freq="7D")
        history=[{"date":str(d.date()),"assets":1000+i} for i,d in enumerate(dates)]
        periods=build_cash_flow_adjusted_period_returns(history,[])
        marks=pd.Series(100.,index=dates)
        rf=pd.Series(0.,index=dates)
        self.assertEqual(_build_rolling_12m_excess(periods.iloc[:49],rf,marks),[])
        out=_build_rolling_12m_excess(periods,rf,marks)
        self.assertTrue(out)
        self.assertTrue(all(365<=x["window_days"]<=373 for x in out))
        self.assertEqual(out[-1]["date"],str(dates[-1].date()))
        self.assertEqual(_build_rolling_12m_excess(periods.drop(index=20),rf,marks),[])


if __name__ == "__main__":
    unittest.main()
