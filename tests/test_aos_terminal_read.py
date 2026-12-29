import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import mock_open, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from aos.owner_grants import OwnerSession, now
from aos.terminal_read import TerminalSession, holdings_report
import test_automated_nav_v24 as capture


class TerminalReadTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.uid = str(uuid4())
        self.user = dict(id=self.uid, role="authenticated", is_anonymous=False)
        self.credentials = (self.uid, "sb_publishable_fixture", "a.b.c")
        self.service = TerminalSession(self.root, *self.credentials)
        self.scope = dict(portfolio=self.service.portfolio, agent="CIO", field="positions", purpose="research")
        fixture = capture.AutomatedNavTests()
        fixture.setUp()
        self.record = fixture.snapshot()
        self.row = dict(fixture.row, id=1)
        self.row["history_data"].append(self.record)
        self.clock = fixture.now + timedelta(minutes=5)
        self.http = patch("aos.terminal_read.HTTPSConnection").start().return_value
        self.addCleanup(patch.stopall)
        self.response = self.http.getresponse.return_value
        self.response.status = 200
        self.response.read.side_effect = self.respond
        self.paths = []

    def respond(self, limit):
        method, path = self.http.request.call_args.args
        self.assertEqual(method, "GET")
        self.paths.append(path)
        data = self.user if path == "/auth/v1/user" else [self.row]
        return json.dumps(data).encode()

    def command(self, action, **args):
        request = dict(action=action, id=args.pop("id", str(uuid4())), expires=now()+5000, nonce=self.service.nonce,
                       portfolio=self.service.portfolio)
        request.update(args)
        (self.service.channel / "request.json").write_text(json.dumps(request))
        self.service.process()
        return json.loads((self.service.channel / "reply.json").read_text())

    def grant(self):
        grants = self.command("grant", **self.scope)["grants"]
        return next(g["id"] for g in grants if g["field"] == self.scope["field"])

    def read(self, target):
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock:
            clock.now.return_value = self.clock
            return self.service.read(target, self.scope)

    def test_projection_and_exact_requests(self):
        for field, expected in (
            ("positions", [dict(ticker="X", shares=5, currency="TWD", market_value_twd=550)]),
            ("cash", 500), ("nav", 1050),
            ("transactions", [dict(date="2026-07-03", kind="deposit", ticker="", quantity=0, flow_twd=1000),
                              dict(date="2026-07-03", kind="buy", ticker="X", quantity=5, flow_twd=-500)]),
        ):
            self.scope["field"] = field
            result = self.read(self.grant())
            self.assertEqual(result["value"], expected)
            self.assertEqual(result["date"], "2026-07-11")
            self.assertEqual(result["cutoff_date"], "2026-07-10")
            self.assertEqual(self.paths[-2:], ["/auth/v1/user", "/rest/v1/portfolio_db?id=eq.1&select=id,history_data,ledger_data"])

    def test_denied_before_transport_and_after_revoke(self):
        target = self.grant()
        for key, value in (("agent", "CRO"), ("purpose", "monitor"), ("portfolio", "demo"), ("field", "nav")):
            with self.assertRaises(PermissionError):
                self.service.read(target, {**self.scope, key: value})
        self.command("revoke_all")
        with self.assertRaises(PermissionError):
            self.read(target)
        self.scope["field"] = "risk"
        with self.assertRaises(PermissionError):
            self.read(target)
        self.assertFalse(self.command("grant", **self.scope)["ok"])
        self.http.request.assert_not_called()

    def test_owner_alias_and_session_isolation(self):
        target = self.grant()
        with self.assertRaises(ValueError):
            OwnerSession(self.root, self.service.portfolio)
        other = TerminalSession(self.root, str(uuid4()), *self.credentials[1:])
        with self.assertRaises(PermissionError):
            other.read(target, self.scope)
        TerminalSession(self.root, *self.credentials)
        with self.assertRaises(PermissionError):
            self.read(target)
        self.http.request.assert_not_called()

    def test_identity_failure_blocks_portfolio(self):
        target = self.grant()
        for user in (dict(self.user, id=str(uuid4())), dict(self.user, role="service_role"),
                     dict(self.user, is_anonymous=True)):
            self.user = user
            with self.assertRaises(PermissionError):
                self.read(target)
        self.assertEqual(self.paths, ["/auth/v1/user"] * 3)

    def test_weekly_snapshot_follows_completed_taipei_saturday(self):
        target = self.grant()
        for stamp in ("2026-07-13T11:15:00+08:00", "2026-07-14T13:43:19+08:00",
                      "2026-07-17T23:59:59+08:00", "2026-07-18T15:59:59+00:00"):
            with self.subTest(stamp=stamp):
                self.clock = datetime.fromisoformat(stamp)
                result = self.read(target)
                self.assertEqual(result["date"], "2026-07-11")
                self.assertEqual(result["cutoff_date"], "2026-07-10")
                self.assertEqual(result["value"][0]["market_value_twd"], 550)
        self.clock = datetime.fromisoformat("2026-07-18T16:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "SOURCE_UNVERIFIED"):
            self.read(target)

    def test_weekly_snapshot_cannot_cover_later_trade(self):
        target = self.grant()
        self.clock = datetime.fromisoformat("2026-07-14T13:43:19+08:00")
        self.row["ledger_data"].append(dict(date="2026-07-13", type="Sell", ticker="X", shares=1,
                                            category="台股", totalCashFlow=110))
        with self.assertRaisesRegex(ValueError, "SOURCE_UNVERIFIED"):
            self.read(target)

    def test_unverified_data_and_http_failure(self):
        target = self.grant()
        for hours in (-1, 192):
            self.clock = datetime.fromisoformat(self.record["valuation"]["captured_at"]) + timedelta(hours=hours)
            with self.assertRaises(ValueError):
                self.read(target)
        self.clock = datetime.fromisoformat(self.record["valuation"]["captured_at"])
        for obj, key, bad in ((self.row, "id", 2), (self.record, "assets", 999),
                              (self.record["valuation"], "ledger_fingerprint", "wrong"),
                              (self.record["valuation"], "cash_twd", None)):
            original = obj[key]
            obj[key] = bad
            with self.assertRaises(ValueError):
                self.read(target)
            obj[key] = original
        self.row["ledger_data"].append(dict(date="2026-07-11", type="Deposit", totalCashFlow=10))
        with self.assertRaises(ValueError):
            self.read(target)
        self.row["ledger_data"].pop()
        self.response.status = 302
        with self.assertRaises(ValueError):
            self.read(target)

    def test_mailbox_contains_only_confirmation(self):
        target = self.grant()
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock:
            clock.now.return_value = self.clock
            reply = self.command("verify", target=target, **self.scope)
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["verified"], target)
        self.assertEqual(set(reply), {"id", "ok", "checked", "nonce", "grants", "verified", "terminal"})
        def timeout(limit):
            (self.service.channel / "request.json").write_text("{}")
            raise TimeoutError("private")

        self.response.read.side_effect = timeout
        failed = self.command("verify", target=target, **self.scope)
        self.assertFalse(failed["ok"])
        self.assertTrue((self.service.channel / "request.json").exists())
        self.assertNotIn("private", json.dumps(failed))

    def team(self):
        grants = []
        for agent in ("CIO", "CRO", "AUDITOR"):
            grants = self.command("grant", **{**self.scope, "agent": agent})["grants"]
        return {g["agent"]: g["id"] for g in grants}

    def test_dispatch_history_and_replay_denial(self):
        path = self.service.channel / "tasks.json"
        request = str(uuid4())
        self.assertFalse(self.command("analyze", targets={}, id=request)["ok"])
        self.assertFalse(path.exists())
        targets = self.team()
        for extra in ({"id": "-" * 36}, {"prompt": "PRIVATE"}, {"decision": "APPROVE"}):
            self.assertFalse(self.command("analyze", targets=targets, **extra)["ok"])
        self.assertEqual(self.paths, [])
        running = []

        def observe(limit):
            running.append(json.loads(path.read_bytes())["tasks"][-1])
            return self.respond(limit)

        self.response.read.side_effect = observe
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, patch("aos.terminal_read.open", mock_open()):
            clock.now.return_value = self.clock
            self.assertTrue(self.command("analyze", targets=targets, id=request)["ok"])
            self.assertFalse(self.command("analyze", targets=targets, id=request)["ok"])
        self.assertEqual(len(self.paths), 2)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        first = json.loads(path.read_bytes())
        dept = self.service.status
        day = datetime.fromtimestamp(dept["changed_at"] / 1000, ZoneInfo("Asia/Taipei")).date().isoformat()
        self.assertEqual(first, dict(version="AOS_TASK_HISTORY_V1", stream=dept["stream"], day=day,
                         tasks=[dict(request_id=request, run_id=dept["run_id"], kind="HOLDINGS",
                                     started_at=running[0]["started_at"], finished_at=dept["changed_at"], state="COMPLETE")]))
        self.assertEqual(running[0], dict(first["tasks"][0], state="RUNNING", finished_at=None))
        self.response.status = 403
        self.assertFalse(self.command("analyze", targets=targets)["ok"])
        tasks = json.loads(path.read_bytes())["tasks"]
        self.assertEqual(tasks[0], first["tasks"][0])
        self.assertEqual(tasks[-1]["state"], "BLOCKED")
        self.assertNotEqual(tasks[0]["run_id"], tasks[-1]["run_id"])
        self.command("revoke", target=targets["CRO"])
        self.assertFalse(path.exists())

    def test_task_window_and_midnight(self):
        targets = self.team()
        self.response.status = 403
        path = self.service.channel / "tasks.json"
        first = str(uuid4())
        self.command("analyze", targets=targets, id=first)
        for _ in range(20):
            self.command("analyze", targets=targets)
        tasks = json.loads(path.read_bytes())["tasks"]
        self.assertEqual(len(tasks), 20)
        self.assertNotIn(first, path.read_text())
        self.command("analyze", targets=targets, id=first)
        self.assertEqual(self.http.request.call_count, 21)
        with patch("aos.terminal_read.now", return_value=self.service.status["changed_at"] + 86400000):
            self.service._publish()
        self.assertFalse(path.exists())

    def test_local_dept_status(self):
        path = self.service.channel / "dept.json"
        inbox = self.service.channel / "inbox.json"
        initial = json.loads(path.read_text())
        self.assertEqual(json.loads(inbox.read_text())["status"], "EMPTY")
        self.assertEqual(initial["phase"], "STANDBY")
        self.assertIsNone(initial["run_id"])
        targets = self.team()
        self.assertFalse(self.command("analyze", targets={**targets, "CIO": targets["CRO"]})["ok"])
        self.assertEqual(json.loads(path.read_text())["phase"], "STANDBY")
        self.http.request.assert_not_called()
        self.response.status = 403
        self.assertFalse(self.command("analyze", targets=targets)["ok"])
        blocked = json.loads(path.read_text())
        self.assertEqual(blocked["phase"], "BLOCKED")
        risk = self.service.channel / "risk.json"
        self.assertFalse(risk.exists())
        self.assertEqual(json.loads(inbox.read_text())["status"], "BLOCKED")
        self.response.status = 200
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, patch("aos.terminal_read.open", mock_open()):
            clock.now.return_value = self.clock
            self.assertTrue(self.command("analyze", targets=targets)["ok"])
        done = json.loads(path.read_text())
        self.assertEqual(set(done), {"version", "dept", "stream", "seq", "updated_at", "run_id", "phase", "changed_at"})
        self.assertEqual(done["phase"], "COMPLETE")
        self.assertEqual(json.loads(risk.read_bytes())["status"], "DISABLED")
        self.assertEqual(risk.stat().st_mode & 0o077, 0)
        self.assertNotEqual(done["run_id"], blocked["run_id"])
        self.assertEqual(json.loads(inbox.read_text()), dict(version="AOS_OWNER_INBOX_V1",
                         stream=done["stream"], run_id=done["run_id"], changed_at=done["changed_at"],
                         status="AWAITING_REVIEW"))
        self.assertEqual(inbox.stat().st_mode & 0o077, 0)
        self.assertGreaterEqual(done["seq"], blocked["seq"] + 6)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.command("revoke", target=targets["CIO"])
        self.assertIsNone(json.loads(path.read_text())["run_id"])
        self.assertEqual(json.loads(inbox.read_text())["status"], "EMPTY")
        self.assertIsNone(json.loads(inbox.read_text())["run_id"])
        self.assertFalse(risk.exists())

    def test_team_uses_one_snapshot_and_private_terminal_only(self):
        targets = self.team()
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, \
                patch("aos.terminal_read.open", mock_open()) as tty:
            clock.now.return_value = self.clock
            reply = self.command("analyze", targets=targets)
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["analyzed"], targets)
        self.assertEqual(set(reply), {"id", "ok", "checked", "nonce", "grants", "analyzed", "terminal"})
        self.assertEqual(self.paths, ["/auth/v1/user", "/rest/v1/portfolio_db?id=eq.1&select=id,history_data,ledger_data"])
        tty.assert_called_once_with("/dev/tty", "w", encoding="utf-8")
        output = tty().write.call_args.args[0]
        for label in ("CIO", "CRO", "研究稽核", "550.00", "100.00%", "2026-07-10"):
            self.assertIn(label, output)
        self.assertIn("個人持倉研究報告", output)
        self.assertIn("全部持倉集中在 X", output)
        self.assertIn("市值將減少 TWD 5.50", output)
        self.assertNotIn("前三大", output)
        self.assertNotIn("1050", output)
        self.assertNotIn("market_value_twd", json.dumps(reply))

    def test_risk_projection_binding_and_clear(self):
        targets = self.team()
        path = self.root / (self.service.portfolio + ".alerts.json")
        path.touch(mode=0o600)
        risk = self.service.channel / "risk.json"
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, patch("aos.terminal_read.open", mock_open()):
            clock.now.return_value = self.clock
            for rules, status in [({"max_single_pct": 100}, "NORMAL"), ({"bands_pct": {"PRIVATE": [1, 2]}}, "UNVERIFIED"),
                                  ({"max_single_pct": 60, "bands_pct": {"PRIVATE": [1, 2]}}, "ALERT")]:
                path.write_text(json.dumps(rules))
                self.assertTrue(self.command("analyze", targets=targets)["ok"])
                dept = json.loads((self.service.channel / "dept.json").read_bytes())
                day = datetime.fromtimestamp(dept["changed_at"] / 1000, ZoneInfo("Asia/Taipei")).date().isoformat()
                self.assertEqual(json.loads(risk.read_bytes()), dict(version="AOS_RISK_STATUS_V1", stream=dept["stream"],
                                 run_id=dept["run_id"], changed_at=dept["changed_at"], day=day, status=status))
            with patch("aos.terminal_read.now", return_value=dept["changed_at"] + 86400000):
                self.service._publish()
            self.assertFalse(risk.exists())
            self.assertTrue(self.command("analyze", targets=targets)["ok"])
            path.write_text("{}")
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
            self.assertFalse(risk.exists())

    def test_risk_rules_reload_in_owner_directory_and_remain_private(self):
        targets = self.team()
        path = self.root / (self.service.portfolio + ".alerts.json")
        path.touch(mode=0o600)
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, \
                patch("aos.terminal_read.open", mock_open()) as tty:
            clock.now.return_value = self.clock
            path.write_text('{"max_single_pct":60,"bands_pct":{"PRIVATE":[20,30]}}')
            reply = self.command("analyze", targets=targets)
            self.assertTrue(reply["ok"])
            self.assertEqual(set(reply), {"id", "ok", "checked", "nonce", "grants", "analyzed", "terminal"})
            self.assertNotIn("PRIVATE", json.dumps(reply))
            output = tty().write.call_args.args[0]
            self.assertIn("X 持倉占比 100%，高於上限 60%", output)
            self.assertIn("PRIVATE 未出現在本次持倉", output)
            self.assertLess(output.index("風險提醒"), output.index("CIO｜"))
            path.write_text('{"max_single_pct":100}')
            self.assertIn("本次未觸及", self._analysis_text(targets, tty))
            path.unlink()
            self.assertIn("未啟用", self._analysis_text(targets, tty))
        self.assertEqual(len(self.paths), 6)

    def _analysis_text(self, targets, tty):
        self.assertTrue(self.command("analyze", targets=targets)["ok"])
        return tty().write.call_args.args[0]

    def test_invalid_rules_block_before_network_and_cannot_be_sent_by_hq(self):
        targets = self.team()
        self.assertFalse(self.command("analyze", targets=targets, rules={"max_single_pct":100})["ok"])
        path = self.root / (self.service.portfolio + ".alerts.json")
        path.touch(mode=0o600)
        path.write_text('{"PRIVATE":-1}')
        with patch("aos.terminal_read.open", mock_open()) as tty:
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
            output = tty().write.call_args.args[0]
            self.assertIn("提醒設定無效", output)
            self.assertNotIn("PRIVATE", output)
            path.write_text('{"max_single_pct":60}')
            path.chmod(0o644)
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
            path.unlink()
            path.symlink_to(self.root / "missing")
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
        self.http.request.assert_not_called()

    def test_each_team_grant_mandatory_before_any_fetch(self):
        targets = self.team()
        self.assertFalse(self.command("analyze", targets={**targets, "CRO": targets["CIO"]})["ok"])
        for role in targets:
            self.assertFalse(self.command("analyze", targets={k: v for k, v in targets.items() if k != role})["ok"])
            self.command("revoke", target=targets[role])
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
            renewed = self.team()
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
            targets = renewed
        for change in (dict(purpose="monitor"), dict(field="nav")):
            scope = {**self.scope, **change}
            grants = self.command("grant", **scope)["grants"]
            wrong = next(g["id"] for g in grants if all(g[k] == v for k, v in scope.items()))
            self.assertFalse(self.command("analyze", targets={**targets, "CIO": wrong})["ok"])
        self.http.request.assert_not_called()

    def test_unverified_team_read_never_opens_output(self):
        targets = self.team()
        self.user["id"] = str(uuid4())
        with patch("aos.terminal_read.open") as tty:
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
        tty.assert_not_called()
        self.assertEqual(self.paths, ["/auth/v1/user"])

    def test_mid_fetch_revocation_blocks_display(self):
        targets = self.team()
        original_respond = self.respond

        def revoke_during_fetch(limit):
            data = original_respond(limit)
            if self.paths[-1].startswith("/rest/v1/portfolio_db"):
                self.service.suspend(targets["CIO"])
            return data

        self.response.read.side_effect = revoke_during_fetch
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, \
                patch("aos.terminal_read.open") as tty:
            clock.now.return_value = self.clock
            self.assertFalse(self.command("analyze", targets=targets)["ok"])
        tty.assert_not_called()
        self.assertEqual(json.loads((self.service.channel / "dept.json").read_text())["phase"], "BLOCKED")



class PersonalReportTests(TestCase):
    def report(self, positions):
        rows = [dict(ticker=t, currency=c, shares=1, market_value_twd=v) for t, c, v in positions]
        return holdings_report(dict(source="portfolio_db/1", date="2026-07-11", cutoff_date="2026-07-10",
                                    captured_at="2026-07-11T02:15:00Z", field="positions", value=rows))

    def test_weighted_summary_and_all_positions_are_order_independent(self):
        positions = [("D", "USD", 500), ("B", "USD", 3000), ("A", "TWD", 5000), ("C", "TWD", 1500)]
        report = self.report(positions)
        self.assertEqual(report, self.report(reversed(positions)))
        for item in ("portfolio_db/1", "2026-07-11 10:15", "2026-07-10", "TWD 10,000.00",
                     "A、B、C 合計占 95.00%", "相當於 2.74 檔等權持倉", "市值將減少 TWD 50.00",
                     "USD 計價  35.00%  TWD 3,500.00", "TWD 計價  65.00%  TWD 6,500.00",
                     "單檔下跌 1%", "匯率", "同一快照"):
            self.assertIn(item, report)
        for ticker, currency, amount, weight, loss in (
            ("A", "TWD", "5,000.00", "50.00%", "50.00"), ("B", "USD", "3,000.00", "30.00%", "30.00"),
            ("C", "TWD", "1,500.00", "15.00%", "15.00"), ("D", "USD", "500.00", "5.00%", "5.00"),
        ):
            self.assertIn(f"{ticker}  {currency}  {amount}  {weight}  {loss}", report)

    def test_tied_leaders_and_small_amounts(self):
        report = self.report([("B", "TWD", 100), ("A", "TWD", 100), ("C", "USD", .1)])
        self.assertIn("A、B 並列最大持倉", report)
        self.assertIn("C  USD  0.10  0.05%  <0.01", report)
        tiny = self.report([("X", "USD", .01), ("Y", "TWD", 200)])
        self.assertIn("X  USD  0.01  <0.01%  <0.01", tiny)
        self.assertIn("Y  TWD  200.00  >99.99%  2.00", tiny)
        self.assertNotIn("前三大", report)
