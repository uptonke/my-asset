import json
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from aos import market_context

from aos import tw_history as history


class History(unittest.TestCase):
    def test_official_month_and_cutoff(self):
        doc = dict(stat="OK", date="20261201", title="115年12月 發行量加權股價指數歷史資料",
                   fields=["日期", "開盤指數", "最高指數", "最低指數", "收盤指數"],
                   data=[["115/12/30", "100", "1,200", "90", "1,111.11"],
                         ["115/12/31", "100", "110", "90", "100"]])
        def parse():
            return history.parse("TWSE-20261201", json.dumps(doc), "2026-12-31")
        self.assertEqual(parse(), {"2026-12-30": "1111.11"})
        for row in [doc["data"][0], ["115/11/30","100","110","90","101"],
                    ["115/12/29","100","110","90","111"], ["115/12/29","100","110","90","0"]]:
            doc["data"].append(row)
            with self.assertRaises(ValueError):
                parse()
            doc["data"].pop()
        doc["date"]="20261101"
        with self.assertRaises(ValueError):
            parse()

    def test_fx_and_yields(self):
        row = '<tr><td data-th="標題(日期)"><span>2026/12/30</span></td><td data-th="NTD/USD"><span>33.050</span></td></tr>'
        self.assertEqual(history.parse("CBC-2", row, "2026-12-31"), {"2026-12-30":"33.050"})
        with self.assertRaises(ValueError):
            history.parse("CBC-2", row+row, "2026-12-31")
        csv = "observation_date,DGS2\n2025-01-01,1\n2026-12-28,\n2026-12-29,0\n2026-12-30,4.00"
        self.assertEqual(history.parse("DGS2", csv, "2026-12-31"), {"2026-12-29":"0","2026-12-30":"4.00"})
        for bad in [csv.replace("DGS2","DGS10"), csv+"\n2026-12-30,4",csv+"\n2027-01-01,5",csv.replace(",0",",NaN")]:
            with self.assertRaises(ValueError):
                history.parse("DGS2", bad, "2026-12-31")

    def test_empty_month_and_oil(self):
        empty = json.dumps({"stat": "很抱歉，沒有符合條件的資料!", "total": 0})
        self.assertEqual(history.parse("TWSE-20270101", empty, "2027-01-02"), {})
        oil = "observation_date,DCOILWTICO\n2026-12-28,-10\n2026-12-29,0\n2026-12-30,81.02"
        self.assertEqual(history.parse("DCOILWTICO", oil, "2026-12-31"), {"2026-12-30":"81.02"})

    @patch("aos.market_context.download", return_value=(200, b"fixture", None))
    def test_capture_switch(self, download):
        with TemporaryDirectory() as tmp, patch.dict("os.environ", {"AOS_MACRO_ENABLED":"true"}, clear=True):
            root = Path(tmp)
            market_context.capture(root, "2027-01-01")
            self.assertFalse((root/"CBC-2").exists())
            download.reset_mock()
            with patch.dict("os.environ", {"AOS_TW_HISTORY_ENABLED":"true"}):
                market_context.capture(root, "2027-01-01")
            self.assertTrue((root/"CBC-2").exists())
            self.assertTrue((root/"TWSE-20261001").exists())
            self.assertEqual([call.args[0] for call in download.call_args_list].count(market_context.URLS["DGS10"]), 1)

    def test_sources(self):
        urls=history.urls("2027-01-01")
        self.assertEqual(set(urls),{"TWSE-20261001","TWSE-20261101","TWSE-20261201","CBC-2","CBC-3","CBC-4"})
