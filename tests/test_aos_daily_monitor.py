import json
from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import mock_open, patch

import test_aos_close_research as close
from aos.terminal_read import TerminalSession


class ScheduledDaily(TestCase):
    def setUp(self):
        self.case = close.PostClose()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.daily_setup()
        self.s = self.case.s
        self.s.response.read.side_effect = self.case.respond

    def grants(self):
        for role in self.case.targets:
            for field in ("positions", "transactions"):
                result = self.s.command("grant", **{**self.s.scope, "agent": role, "field": field, "purpose": "monitor"})
        self.ids = [g["id"] for g in result["grants"] if g["purpose"] == "monitor"]

    def start(self):
        self.s.service = TerminalSession(self.s.root, *self.s.credentials, auto_daily=True)

    def tick(self, hour=17, minute=5, offset=0):
        stamp = self.case.clock.replace(hour=hour, minute=minute) + timedelta(days=offset)
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, \
                patch("aos.terminal_read.open", mock_open()) as tty:
            clock.now.return_value = stamp
            self.s.service.process()
            return "".join(c.args[0] for c in tty().write.call_args_list)

    def notice(self):
        row = json.loads((self.s.service.channel / "daily.json").read_text())
        self.assertEqual(set(row), {"version", "stream", "day", "status"})
        self.assertEqual(row["stream"], self.s.service.status["stream"])
        return row["status"]

    def test_disabled_and_research_only(self):
        self.assertFalse(self.tick())
        with self.assertRaises(PermissionError):
            self.start()
        self.assertEqual(self.s.paths, [])

    def test_once_across_restart_and_delayed_start(self):
        self.grants()
        self.start()
        self.assertFalse(self.tick(17, 4))
        self.assertEqual(self.s.paths, [])
        text = self.tick(17, 19)
        self.assertIn("+33.30", text)
        self.assertEqual(self.notice(), "DELIVERED")
        task = json.loads((self.s.service.channel / "tasks.json").read_bytes())["tasks"][-1]
        self.assertIsNone(task["request_id"])
        self.assertEqual((task["kind"], task["state"]), ("DAILY", "COMPLETE"))
        self.assertFalse(self.tick(18, 35))
        self.start()
        self.assertFalse(self.tick(19))
        self.assertEqual(self.notice(), "DELIVERED")
        self.assertEqual(len(self.s.paths), 5)

    def test_missing_and_recovery(self):
        self.grants()
        self.start()
        data = self.case.data.pop(close.TODAY)
        self.case.data[close.TODAY] = None
        self.assertIn("18:35", self.tick())
        self.assertEqual(self.notice(), "RETRY")
        self.assertFalse(self.tick(18, 34))
        self.case.data[close.TODAY] = data
        self.assertIn("個人研究日報", self.tick(18, 35))
        self.assertEqual(self.notice(), "DELIVERED")
        self.assertEqual(len(self.s.paths), 7)

    def test_timeout_is_bounded(self):
        self.grants()
        self.start()
        self.s.response.read.side_effect = TimeoutError("private")
        self.assertIn("18:35", self.tick())
        self.assertNotIn("private", self.tick(19))
        self.assertEqual(self.notice(), "UNAVAILABLE")
        self.assertFalse(self.tick(20))
        self.assertEqual(self.s.response.read.call_count, 2)

    def test_weekend_and_late_first_attempt(self):
        self.grants()
        self.start()
        self.tick(offset=-1)
        self.assertEqual(self.notice(), "CLOSED")
        self.assertEqual(self.s.paths, [])
        self.case.morning = None
        self.assertIn("今日晨報未交付", self.tick(19))
        self.assertEqual(self.notice(), "PARTIAL")
        self.assertFalse(self.tick(20))

    def test_regrant_cannot_replace_scheduled_scope(self):
        self.grants()
        self.start()
        self.s.service.suspend(self.ids[0])
        self.assertIn("授權", self.tick())
        self.assertEqual(self.notice(), "DENIED")
        self.assertEqual(self.s.paths, [])

    def test_invalid_archive_no_retry(self):
        self.grants()
        self.start()
        self.case.data[close.TODAY]["digest"] = "0" * 64
        self.assertNotIn("個人研究日報", self.tick())
        self.assertEqual(self.notice(), "BLOCKED")
        self.assertFalse(self.tick(19))
        self.assertEqual(len(self.s.paths), 2)

    def test_interruption_requires_manual_review(self):
        self.grants()
        self.start()
        self.s.response.read.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.tick()
        self.start()
        self.assertIn("人工核對", self.tick(19))
        self.assertEqual(self.notice(), "INTERRUPTED")
        self.assertEqual(self.s.response.read.call_count, 1)

    def test_expired_login(self):
        self.grants()
        self.start()
        self.s.response.status = 401
        self.assertIn("登入", self.tick())
        self.assertEqual(self.notice(), "DENIED")
        self.assertEqual(self.s.response.read.call_count, 0)

    def test_mid_run_suspension_blocks_private_read(self):
        self.grants()
        self.start()

        def revoke(limit):
            data = self.case.respond(limit)
            if "morning_status" in self.s.paths[-1]:
                self.s.service.suspend(self.ids[0])
            return data

        self.s.response.read.side_effect = revoke
        text = self.tick()
        self.assertNotIn("合成利率消息", text)
        self.assertNotIn("+33.30", text)
        self.assertEqual(self.notice(), "DENIED")
        self.assertFalse(any("portfolio_db" in path for path in self.s.paths))

    def test_pending_command_before_display_suppresses_report(self):
        self.grants()
        self.start()

        def pending(limit):
            data = self.case.respond(limit)
            if "portfolio_db" in self.s.paths[-1]:
                (self.s.service.channel / "request.json").write_text("{}")
            return data

        self.s.response.read.side_effect = pending
        self.assertNotIn("個人研究日報", self.tick())
        self.assertEqual(self.notice(), "BUSY")

    def test_revoked_and_reissued_id_needs_new_opt_in(self):
        self.grants()
        self.start()
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock:
            clock.now.return_value = self.case.clock.replace(hour=12)
            old = self.ids[0]
            self.s.command("revoke", target=old)
            self.grants()
            self.assertNotIn(old, self.ids)
        self.assertIn("授權", self.tick())
        self.assertEqual(self.s.paths, [])

    def test_monitor_only_cannot_run_manual_research(self):
        self.s.command("revoke_all")
        self.grants()
        self.start()
        self.case.clock = self.case.clock.replace(hour=12)
        result, text = self.case.run_report(daily=True)
        self.assertFalse(result["ok"])
        self.assertFalse(text)
        self.assertEqual(self.s.paths, [])
        self.assertIn("+33.30", self.tick())
        self.assertEqual(self.notice(), "DELIVERED")
        self.assertEqual(len(self.s.paths), 5)
