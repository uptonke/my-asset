import unittest

from aos.orchestrator import coordinate_holdings
from aos.risk_alerts import parse_rules, risk_reminders


class RiskAlertTests(unittest.TestCase):
    def setUp(self):
        self.report = coordinate_holdings([
            dict(ticker=t, shares=1, currency="TWD", market_value_twd=v)
            for t, v in (("D", 500), ("A", 5000), ("C", 1500), ("B", 3000))
        ])

    def reminders(self, raw):
        return "\n".join(risk_reminders(self.report, parse_rules(raw)))

    def test_all_limits_and_drift(self):
        output = self.reminders("""{"max_single_pct":20,"max_top_three_pct":90,"max_hhi":0.3,
            "max_loss_twd_1pct":25,"bands_pct":{"C":[10,12],"D":[8,12],"X":[5,10]}}""")
        for message in ("A 持倉占比 50%，高於上限 20%", "B 持倉占比 30%，高於上限 20%",
                        "前三大合計 95%，高於上限 90%", "集中度 HHI 0.365，高於上限 0.3",
                        "A 單檔下跌 1% 的減少額 TWD 50，高於上限 TWD 25",
                        "B 單檔下跌 1% 的減少額 TWD 30，高於上限 TWD 25",
                        "C 配置 15%，高於上限 12%", "D 配置 5%，低於下限 8%",
                        "X 未出現在本次持倉"):
            self.assertIn(message, output)
        self.assertIn("8 項超出範圍", output)
        self.assertIn("1 項無法核對", output)
        self.assertNotIn("本次未觸及", output)

    def test_inclusive_boundaries_no_implicit_rules_and_missing_coverage(self):
        output = self.reminders("""{"max_single_pct":50,"max_top_three_pct":95,"max_hhi":0.365,
            "max_loss_twd_1pct":50,"bands_pct":{"A":[50,60],"B":[10,30]}}""")
        self.assertIn("本次未觸及", output)
        self.assertIn("本次未觸及", self.reminders('{"bands_pct":{"C":[0,100]}}'))
        missing = self.reminders('{"bands_pct":{"Z":[0,1]}}')
        self.assertIn("1 項無法核對", missing)
        self.assertNotIn("本次未觸及", missing)
        self.assertIn("未啟用", risk_reminders(self.report, None)[0])

    def test_comparison_precedes_display_rounding_and_requires_audit(self):
        self.assertIn("高於上限 49.9999%", self.reminders('{"max_single_pct":49.9999}'))
        self.assertIn("4 項超出範圍", self.reminders('{"max_loss_twd_1pct":0}'))
        self.report["AUDITOR"] = "BLOCKED"
        with self.assertRaises(ValueError):
            self.reminders('{"max_single_pct":10}')

    def test_equal_leaders_are_all_checked_and_short_portfolios_are_labeled(self):
        self.report = coordinate_holdings([dict(ticker=t, shares=1, currency="TWD", market_value_twd=1)
                                           for t in ("B", "A")])
        output = self.reminders('{"max_top_three_pct":99,"max_single_pct":49}')
        self.assertIn("全部 2 檔合計（前三大規則） 100%", output)
        self.assertLess(output.index("A 持倉占比"), output.index("B 持倉占比"))
        self.assertIn("3 項超出範圍", output)

    def test_invalid_or_ambiguous_rules(self):
        for raw in ('{}', 'null', '[]', '{"extra":1}', '{"max_single_pct":true}', '{"max_single_pct":101}',
                    '{"max_top_three_pct":-1}', '{"max_hhi":1.1}', '{"max_loss_twd_1pct":1e999}',
                    '{"max_hhi":0,"max_hhi":1}', '{"bands_pct":{}}', '{"bands_pct":{"a":[5]}}',
                    '{"bands_pct":{"X":[9,1]}}', '{"bands_pct":{"A":[0,null]}}',
                    '{"bands_pct":{"X\\nY":[10,20]}}', '{"bands_pct":{" X":[10,20]}}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_rules(raw)
