import json
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from aos import market_context as market

DAY = "2026-12-30"


def flows():
    rows = [
        ["自營商(自行買賣)", "9,640,437,012", "3,024,854,067", "6,615,582,945"],
        ["自營商(避險)", "2,325,844,442", "2,536,442,063", "-210,597,621"],
        ["投信", "21,015,463,522", "19,055,358,393", "1,960,105,129"],
        ["外資及陸資(不含外資自營商)", "170,642,924,336", "187,083,904,999", "-16,440,980,663"],
        ["外資自營商", "20", "5", "15"],
        ["合計", "203,624,669,312", "211,700,559,522", "-8,075,890,210"],
    ]
    return dict(stat="OK", date="20261230", fields=["單位名稱", "買進金額", "賣出金額", "買賣差額"], data=rows)


ROW = '<tr><td data-th="標題(日期)"><span>2026/12/30</span></td><td data-th="NTD/USD"><span>33.050</span></td></tr>'


class MarketContext(unittest.TestCase):
    def test_all_amounts(self):
        self.assertEqual(market.institutions(json.dumps(flows()), DAY),
                         ["-16440980663", "1960105129", "6404985324", "-8075890210"])
        for i in range(6):
            for j in range(4):
                data = flows()
                data["data"][i][j] = "0"
                with self.assertRaises(ValueError):
                    market.institutions(json.dumps(data), DAY)
        for changes in [dict(date="20261229"), dict(stat=""), dict(fields=[]), dict(data=flows()["data"]*2)]:
            with self.assertRaises(ValueError):
                market.institutions(json.dumps(flows() | changes), DAY)

    def test_cbc_date_and_precision(self):
        self.assertEqual(market.fx(ROW, DAY), ["33.050"])
        for row in [ROW*2, ROW.replace("/30", "/29"), ROW.replace("33.050", "0.000"), ROW[:-6]]:
            with self.assertRaises(ValueError):
                market.fx(row, DAY)

    def test_independent_capture(self):
        with TemporaryDirectory() as d, patch.object(market.monitor, "_download", side_effect=[
                TimeoutError(), (200, ROW.encode(), None)]):
            market.capture(Path(d), DAY)
            self.assertEqual([p.name for p in Path(d).iterdir()], ["CBC"])
