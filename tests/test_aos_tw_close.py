import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aos import tw_close as close

DAY = "2026-12-24"


def samples():
    return [
        {"stat": "ok", "date": "20260101", "fields": ["日期", "名稱", "說明"],
         "data": [["2026-12-25", "行憲紀念日", "依規定放假1日。"]]},
        [{"日期": "1151224", "指數": "發行量加權股價指數", "收盤指數": "23000.21"}],
        [{"Date": "1151224", "Code": "1111", "TradeVolume": "900", "ClosingPrice": "12.30"},
         {"Date": "1151224", "Code": "1112", "TradeVolume": "1000", "ClosingPrice": "8.10"},
         {"Date": "1151224", "Code": "1113", "TradeVolume": "", "ClosingPrice": ""}],
        [{"Date": "1151224", "SecuritiesCompanyCode": "2222", "TradingShares": "42", "Close": "23.10"}],
        [{"Date": "1151224", "Investor": "三大法人合計*", "PurchaseAmount": "100",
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
                    data[1][0]["日期"] = "1151223"
                elif error == "mixed":
                    data[2][0]["Date"] = "1151223"
                elif error == "future":
                    data[3][0]["Date"] = "1151225"
                elif error == "duplicate":
                    data[3] *= 2
                elif error == "identity":
                    data[4][0]["Net"] = "115"
                elif error == "timeout":
                    data[2] = TimeoutError()
                elif error == "invalid":
                    data[2][0]["ClosingPrice"] = "NaN"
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


