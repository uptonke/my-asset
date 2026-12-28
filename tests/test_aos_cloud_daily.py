from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

import test_aos_close_research as close
from aos import cloud_daily


class CloudDaily(TestCase):
    def setUp(self):
        self.case = close.PostClose()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.daily_setup()
        self.calls = []
        self.claim = dict(status="RUNNING", slot=1, ticket="fixture", rules={"max_single_pct": 80})

    def rpc(self, action, day, **args):
        self.assertEqual(day, close.TODAY)
        self.calls.append((action, args))
        if action == "claim":
            return self.claim
        self.assertEqual(args["ticket"], "fixture")
        if action == "batch":
            return self.case.data.get(args["target"])
        if action == "morning":
            return self.case.morning
        if action == "ledger":
            return [self.case.s.row]
        self.assertEqual(action, "finish")
        return args["outcome"]

    def test_audited_report_private_and_duplicate_suppressed(self):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(cloud_daily.run(self.case.clock, self.rpc), "DELIVERED")
        self.assertEqual(output.getvalue(), "")
        for item in ("+33.30", "429.30", "83.86%", "合成利率消息", "1 項超出範圍", "逐檔重算"):
            self.assertIn(item, self.calls[-1][1]["body"])
        self.calls.clear()
        self.claim = dict(status="DELIVERED")
        self.assertEqual(cloud_daily.run(self.case.clock, self.rpc), "DELIVERED")
        self.assertEqual(self.calls, [("claim", {})])

    def test_calendar_and_missing_market_do_not_read_ledger(self):
        self.assertEqual(cloud_daily.run(self.case.clock - timedelta(days=1), self.rpc), "CLOSED")
        self.assertFalse(self.calls)
        del self.case.data[close.PREVIOUS]
        for slot, expected in [(1, "RETRY"), (2, "UNAVAILABLE")]:
            self.claim["slot"] = slot
            self.assertEqual(cloud_daily.run(self.case.clock, self.rpc), expected)
            self.assertIsNone(self.calls[-1][1]["body"])
        self.assertNotIn("ledger", [action for action, _ in self.calls])

    def test_partial_and_corruption(self):
        self.case.morning = None
        self.assertEqual(cloud_daily.run(self.case.clock, self.rpc), "PARTIAL")
        self.assertIn("今日晨報未交付", self.calls[-1][1]["body"])
        self.case.data[close.TODAY]["digest"] = "0" * 64
        self.assertEqual(cloud_daily.run(self.case.clock, self.rpc), "BLOCKED")
        self.assertIsNone(self.calls[-1][1]["body"])

    def test_transport_and_revoke(self):
        def fail(action, day, **args):
            if action == "ledger":
                raise TimeoutError
            return self.rpc(action, day, **args)
        self.assertEqual(cloud_daily.run(self.case.clock, fail), "RETRY")
        with patch("aos.cloud_daily.HTTPSConnection") as conn, patch.dict("os.environ", {
                "AOS_DAILY_KEY": "a" * 64, "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_fixture"}):
            conn.return_value.getresponse.return_value.status = 403
            with self.assertRaises(PermissionError):
                cloud_daily.rpc("claim", close.TODAY)
            self.assertEqual(conn.call_count, 1)
