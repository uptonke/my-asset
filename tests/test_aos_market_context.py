import json
from io import StringIO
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


class MacroContext(unittest.TestCase):
    def test_fred(self):
        csv = "observation_date,DGS2\n2026-12-24,0.00\n2026-12-25,\n"
        self.assertEqual(market.macro.fred("DGS2", csv, DAY), ["2026-12-24", "0.00"])
        for bad in (csv.replace("DGS2", "DGS10"), csv.replace("0.00", "NaN"),
                    csv.replace("12-24", "12-01"), csv + "2026-12-25,3.01\n",
                    csv + "2026-12-30,4.00\n", csv + "2026-12-26,1,2\n"):
            with self.assertRaises(ValueError):
                market.macro.fred("DGS2", bad, DAY)

    def test_month(self):
        row = '<div class="divStatsIndexRow"><span>115年11月</span> 出口值 12/9/2026發布 1,001.2億美元 -2.3％ </div>'
        self.assertEqual(market.macro.monthly("EXPORT", row, DAY), ["2026-11-01","2026-12-09","1001.2","-2.3"])
        for bad in (row*2, row.replace("美元","日圓"), row.replace("12/9","12/31"),
                    row.replace("11月","12月"), row.replace("11月","3月"), row.replace("-2.3％","")):
            with self.assertRaises(ValueError):
                market.macro.monthly("EXPORT", bad, DAY)

    def test_chip(self):
        table = dict(title="115年12月30日 價格指數(臺灣證券交易所)", fields=["指數","收盤指數"],
                     data=[["半導體類報酬指數","888.12"],["半導體類指數","1,200.12"]])
        doc = json.dumps(dict(stat="OK",date="20261230",tables=[table]))
        self.assertEqual(market.macro.chip(doc, DAY), ["2026-12-30","1200.12"])
        with self.assertRaises(ValueError):
            market.macro.chip(doc, "2026-12-29")

    def test_moea_independent_releases(self):
        rows = ''.join('<div class="divStatsIndexRow divAltRow">' + s + '</div>' for s in [
            '115年11月 消費者物價指數 12/8/2026發布 120.12 -0.22%',
            '115年11月 失業率 12/22/2026發布 3.10% 0.02個百分點',
            '115年10月 工業生產指數 11/23/2026發布 110.01 0.00%'])
        for key, values in [('CPI', ['2026-11-01','2026-12-08','120.12','-0.22']),
                            ('UNEMP', ['2026-11-01','2026-12-22','3.10']),
                            ('IP', ['2026-10-01','2026-11-23','110.01','0.00'])]:
            self.assertEqual(market.macro.monthly(key, rows, DAY), values)
        with self.assertRaises(ValueError):
            market.macro.monthly("CPI", rows.replace("-0.22", "-101.00"), DAY)

    @patch.dict(market.os.environ, AOS_MACRO_ENABLED="true", AOS_LIQUIDITY_ENABLED="false")
    def test_capture_once(self):
        with TemporaryDirectory() as d, patch.object(market.monitor, "_download", return_value=(200, b"x", None)) as call:
            market.capture(Path(d), DAY)
            self.assertEqual(call.call_count, 8)
            self.assertEqual({f.name for f in Path(d).iterdir()}, {"CBC","BFI82U","MOEA","CHIP",*market.macro.FRED})


class DeliveryReceipts(unittest.TestCase):
    def setUp(self):
        output = patch("sys.stdout", new_callable=StringIO)
        self.output = output.start()
        self.addCleanup(output.stop)
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.summary = self.root / "summary"
        env = patch.dict(market.os.environ, GITHUB_STEP_SUMMARY=str(self.summary),
                         AOS_LIQUIDITY_ENABLED="false", AOS_MACRO_ENABLED="false")
        env.start()
        self.addCleanup(env.stop)

    def test_disabled_and_conflict(self):
        market.skipped(DAY, "primary")
        self.assertIn("未啟用", self.summary.read_text())
        for name in ["AOS_MACRO_ENABLED", "AOS_LIQUIDITY_ENABLED"]:
            with patch.dict(market.os.environ, {name: "true"}):
                with self.assertRaisesRegex(RuntimeError, "CONTEXT_SWITCH"):
                    market.skipped(DAY, "retry")
        self.assertIn("AOS_MARKET_CONTEXT_ENABLED", self.summary.read_text())
        self.assertIn("::error", self.output.getvalue())

    @patch.dict(market.os.environ, AOS_LIQUIDITY_ENABLED="true", AOS_MACRO_ENABLED="true")
    def test_all_sources_and_closure(self):
        statuses = dict.fromkeys(market.sources(), "PRESENT")
        statuses.update(OMO="CLOSED", CBC="STORED")
        market.receipt(DAY, "retry", statuses)
        report = self.summary.read_text()
        self.assertIn("12/13", report)
        self.assertIn("休市", report)
        for key in statuses:
            self.assertIn(key, report)

    @patch("aos.market_context.writer")
    def test_missing_then_retry(self, writer):
        (self.root / "CBC").write_text("PRIVATE_SENTINEL")
        result = writer.return_value.__enter__.return_value.execute.return_value
        result.fetchone.side_effect = [("PRESENT",), ("MISSING",)] * 2
        market.store(self.root, DAY, "primary")
        self.assertIn("18:00", self.summary.read_text())
        self.assertIn("::warning", self.output.getvalue())
        with self.assertRaisesRegex(RuntimeError, "MISSING_CONTEXT CBC"):
            market.store(self.root, DAY, "retry")
        report = self.summary.read_text()
        self.assertIn("補試後仍缺件", report)
        self.assertIn("驗證失敗", report)
        self.assertNotIn("PRIVATE_SENTINEL", report)

    @patch("aos.market_context.writer")
    def test_failed_commit_never_claims_delivery(self, writer):
        writer.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = ("STORED",)
        writer.return_value.__exit__.side_effect = RuntimeError("DATABASE_UNCONFIRMED")
        with self.assertRaisesRegex(RuntimeError, "DATABASE_UNCONFIRMED"):
            market.store(self.root, DAY, "primary")
        self.assertFalse(self.summary.exists())
