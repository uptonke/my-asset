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

    def test_liquidity(self):
        html = """發行金額合計 20.00 註：利率為申購發行利率。
        二、115年12月本行定期存單到期與發行情形 單位(億元) 12月30日 12月1日至30日
        到期金額(1) 21.10 1,200.00 發行金額(2) 20.00 1,200.00 增減比較(2)-(1) -1.10 0.00
        三、截至115年12月30日止，本行定期存單未到期餘額為62,000.00億元，"""
        self.assertEqual(market.omo(html, DAY), ['20.00','21.10','-1.10','1200.00','1200.00','0.00','62000.00'])
        for field in ['合計 20', '12月30日', '億元', '-1.10', '1,200', '0.00 三', '62,000']:
            with self.assertRaises(ValueError):
                market.omo(' '.join(html.split()).replace(field, 'x', 1), DAY)

    def test_volume(self):
        html = '''"datePublished":"2026-12-30T16:04:00+08:00"
        <meta name="description" content="台北外匯市場新台幣兌美元今天收盤收33.05元，貶2.5分，成交金額10.59億美元。" />'''
        self.assertEqual(market.volume(html, DAY), ['10.59'])
        for field in ['12-30', '收盤', '億美元', '台北外匯市場', '10.59']:
            with self.assertRaises(ValueError):
                market.volume(html.replace(field, 'x'), DAY)

    @patch.dict(market.os.environ, AOS_LIQUIDITY_ENABLED="true")
    def test_scoped_links(self):
        cbc = '<a href="/tw/cp-1163-123-ab-1.html" title="115年12月30日中央銀行公開市場操作資訊">'
        cna = '"name":"新台幣升1分　收32元","url":"https://www.cna.com.tw/news/afe/202612300123.aspx"'
        self.assertEqual(set(market.sources()), {"BFI82U", "CBC", "OMO", "CNA_FX"})
        for kind, listing, suffix in [('OMO', cbc, '123-ab-1.html'), ('CNA_FX', cna, '0123.aspx')]:
            with patch.object(market.monitor, "_download", return_value=(200, listing.encode(), None)):
                self.assertTrue(market.liquidity_url(kind, DAY).endswith(suffix))
                with self.assertRaises(ValueError):
                    market.liquidity_url(kind, '2026-12-29')
            with patch.object(market.monitor, "_download", return_value=(200, listing.encode()*2, None)):
                with self.assertRaises(ValueError):
                    market.liquidity_url(kind, DAY)
