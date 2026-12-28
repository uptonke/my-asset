from datetime import date
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aos import tw_close as close

DAY = "2026-12-24"


def samples(day=DAY):
    target = date.fromisoformat(day)
    roc = f"{target.year - 1911:03d}{target.month:02d}{target.day:02d}"
    roc_title = f"{target.year - 1911}年{target.month:02d}月{target.day:02d}日"
    ymd = day.replace("-", "")
    return [
        {"stat": "ok", "date": "20260101", "fields": ["日期", "名稱", "說明"],
         "data": [["2026-12-25", "行憲紀念日", "依規定放假1日。"]]},
        {"stat": "OK", "date": ymd, "tables": [
            {"title": f"{roc_title} 價格指數(臺灣證券交易所)",
             "fields": ["指數", "收盤指數", "漲跌(+/-)", "漲跌點數", "漲跌百分比(%)", "特殊處理註記"],
             "data": [["發行量加權股價指數", "23,000.21", "+", "100.00", "0.44", ""]]}]},
        {"stat": "OK", "date": ymd, "tables": [
            {"title": f"{roc_title} 每日收盤行情(全部(不含權證、牛熊證、可展延牛熊證))",
             "fields": ["證券代號", "證券名稱", "成交股數", "成交筆數", "成交金額", "開盤價", "最高價", "最低價", "收盤價"],
             "data": [
                 ["1111", "合成一", "900", "5", "11,070", "12.00", "12.50", "11.90", "12.30"],
                 ["1112", "合成二", "1,000", "4", "8,100", "8.00", "8.20", "8.00", "8.10"],
                 ["1113", "合成三", "0", "0", "0", "--", "--", "--", "--"],
             ]}]},
        [{"Date": roc, "SecuritiesCompanyCode": "2222", "TradingShares": "42", "Close": "23.10"}],
        [{"Date": roc, "Investor": "三大法人合計*", "PurchaseAmount": "100",
          "SaleAmount": "215", "Net": "-115"}],
    ]


class CloseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "batch"

    def capture(self, data, day=DAY):
        responses = [(200, json.dumps(x).encode()) if not isinstance(x, BaseException) else x for x in data]
        with patch.object(close, "download", side_effect=responses) as get, patch.object(close, "sleep"):
            result = close.capture(self.root, day)
            self.assertEqual(get.call_count, len(data))
        return result

    def test_full_replay(self):
        pin = self.capture(samples())
        self.assertEqual(close.verify(self.root, pin), "PUBLISHED")
        report = (self.root / "brief.md").read_text()
        for expected in ["23000.21 點", "1112", "1,000 股", "8.10 元", "2222", "-115 元", "缺收盤價 1"]:
            self.assertIn(expected, report)
        item = next(self.root.glob("*/response.json"))
        item.write_bytes(b"[]")
        with self.assertRaises(ValueError):
            close.verify(self.root, pin)

    def test_closed(self):
        pin = self.capture(samples()[:1], "2026-12-25")
        self.assertEqual(close.verify(self.root, pin), "NO_PUBLICATION")

    def test_bad_batches(self):
        cases = {"old": 2, "mixed": 3, "future": 4, "duplicate": 4, "identity": 5,
                 "timeout": 3, "invalid": 3, "empty": 4}
        for error, requests in cases.items():
            with self.subTest(error=error):
                self.root = self.root.parent / error
                data = samples()
                if error == "old":
                    data[1]["date"] = "20261223"
                    data[1]["tables"][0]["title"] = "115年12月23日 價格指數(臺灣證券交易所)"
                elif error == "mixed":
                    data[2]["date"] = "20261223"
                    data[2]["tables"][0]["title"] = "115年12月23日 每日收盤行情(全部(不含權證、牛熊證、可展延牛熊證))"
                elif error == "future":
                    data[3][0]["Date"] = "1151225"
                elif error == "duplicate":
                    data[3] *= 2
                elif error == "identity":
                    data[4][0]["Net"] = "115"
                elif error == "timeout":
                    data[2] = TimeoutError()
                elif error == "invalid":
                    data[2]["tables"][0]["data"][0][8] = "NaN"
                else:
                    data[3] = []
                pin = self.capture(data[:requests])
                self.assertEqual(close.verify(self.root, pin), "UNAVAILABLE")
                self.assertFalse((self.root / "brief.md").exists())

    def test_truncated(self):
        pin = self.capture(samples())
        path = next(self.root.glob("*/events.jsonl"))
        path.write_bytes(path.read_bytes()[:-10])
        with self.assertRaises(ValueError):
            close.verify(self.root, pin)

    def test_throttle(self):
        with patch.object(close.monitor, "_download") as get, patch.object(close, "sleep") as pause:
            get.side_effect = [(429, b"", "20"), (503, b"", None), (200, b"[]", None)]
            self.assertEqual(close.download(close.INDEX, DAY), (200, b"[]"))
            self.assertEqual([call.args[0] for call in pause.call_args_list], [20, 10])
            get.side_effect = [(403, b"", None), (429, b"", "300")]
            self.assertEqual(close.download(close.INDEX, DAY)[0], 403)
            self.assertEqual(close.download(close.INDEX, DAY)[0], 429)

    def test_no_future_fetch(self):
        with patch.object(close, "download") as get, self.assertRaises(ValueError):
            close.capture(self.root, "2099-01-01")
        get.assert_not_called()

    def test_changed_report(self):
        pin = self.capture(samples())
        (self.root / "brief.md").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            close.verify(self.root, pin)

    def test_unpublished_is_not_closed(self):
        pin = self.capture(samples()[:2], "2026-12-28")
        self.assertEqual(close.verify(self.root, pin), "UNAVAILABLE")
        events = [json.loads(line) for path in self.root.glob("*/events.jsonl")
                  for line in path.read_bytes().splitlines()]
        failed, = [e for e in events if e["event_type"] == "RUN_FAILED"]
        self.assertEqual(failed["reason_code"], "EXPECTED_PUBLICATION_MISSING")

    def test_transport_retry_bound(self):
        with patch.object(close.monitor, "_download", side_effect=close.URLError("offline")) as get, \
                patch.object(close, "sleep") as pause:
            with self.assertRaises(close.URLError):
                close.download(close.OTC, DAY)
            self.assertEqual(get.call_count, 3)
            self.assertEqual(pause.call_count, 2)

    def test_calendar_adjacent_year_and_conflicting_note(self):
        # Adjacent-year carry-over entry in TWSE schedule should not break weekdays in target year.
        cal = {"stat": "ok", "date": "20260101", "fields": ["日期", "名稱", "說明"],
               "data": [["2026-12-25", "行憲紀念日", "依規定放假1日。"],
                        ["2027-01-01", "中華民國開國紀念日", "依規定放假1日。"]]}
        status, reason, _ = close.classify(close.CALENDAR, DAY, json.dumps(cal).encode())
        self.assertEqual((status, reason), ("PUBLISHED", None))
        # Row mentioning 最後交易日 in name but explicit closure in note must stay CALENDAR_UNVERIFIED.
        conflict = {"stat": "ok", "date": "20260101", "fields": ["日期", "名稱", "說明"],
                    "data": [[DAY, "最後交易日", "依規定放假1日。"]]}
        status, reason, _ = close.classify(close.CALENDAR, DAY, json.dumps(conflict).encode())
        self.assertEqual((status, reason), ("UNAVAILABLE", "CALENDAR_UNVERIFIED"))

    def test_relative_directory_capture_and_verify(self):
        import os

        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root.parent)
        rel = Path("relative-batch")
        responses = [(200, json.dumps(x).encode()) for x in samples()]
        with patch.object(close, "download", side_effect=responses), patch.object(close, "sleep"):
            pin = close.capture(rel, DAY)
        self.assertEqual(close.verify(rel, pin), "PUBLISHED")

    def test_rwd_urls_and_edge_cases(self):
        self.assertEqual(
            close.source_url(close.INDEX, "2026-12-28"),
            "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261228&type=IND&response=json",
        )
        self.assertEqual(
            close.source_url(close.LISTED, "2026-12-28"),
            "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date=20261228&type=ALLBUT0999&response=json",
        )
        # Comma-grouped stock closing price >= 1,000 TWD parses cleanly and malformed commas fail closed.
        listed = samples(DAY)[2]
        listed["tables"][0]["data"][1][8] = "1,085.00"
        status, reason, finding = close.classify(close.LISTED, DAY, json.dumps(listed).encode())
        self.assertEqual((status, reason), ("PUBLISHED", None))
        self.assertIn("1085.00 元", finding)
        rows = close.extract_rows(close.LISTED, listed)
        self.assertEqual(rows[1]["ClosingPrice"], "1085.00")
        self.assertEqual(rows[2]["ClosingPrice"], "")

        bad_comma = samples(DAY)[2]
        bad_comma["tables"][0]["data"][0][8] = "1,2.30"
        self.assertEqual(
            close.classify(close.LISTED, DAY, json.dumps(bad_comma).encode())[:2],
            ("UNAVAILABLE", "SOURCE_FORMAT_INVALID"),
        )

        # Empty table or no-data stat on RWD returns EXPECTED_PUBLICATION_MISSING.
        empty_ind = {"stat": "OK", "date": "20261224", "tables": [
            {"title": "115年12月24日 價格指數(臺灣證券交易所)", "fields": ["指數", "收盤指數"], "data": []}
        ]}
        self.assertEqual(
            close.classify(close.INDEX, DAY, json.dumps(empty_ind).encode())[:2],
            ("UNAVAILABLE", "EXPECTED_PUBLICATION_MISSING"),
        )
        no_data = {"stat": "很抱歉，沒有符合條件的資料!", "tables": []}
        self.assertEqual(
            close.classify(close.LISTED, DAY, json.dumps(no_data).encode())[:2],
            ("UNAVAILABLE", "EXPECTED_PUBLICATION_MISSING"),
        )

        # Title ROC date mismatching doc["date"] fails closed as SOURCE_FORMAT_INVALID.
        mismatch = samples(DAY)[1]
        mismatch["tables"][0]["title"] = "115年12月23日 價格指數(臺灣證券交易所)"
        self.assertEqual(
            close.classify(close.INDEX, DAY, json.dumps(mismatch).encode())[:2],
            ("UNAVAILABLE", "SOURCE_FORMAT_INVALID"),
        )


