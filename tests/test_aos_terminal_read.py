import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from aos.owner_grants import OwnerSession, now
from aos.terminal_read import TerminalSession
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
        request = dict(action=action, id=str(uuid4()), expires=now()+5000, nonce=self.service.nonce,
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

    def test_unverified_data_and_http_failure(self):
        target = self.grant()
        for hours in (-1, 49):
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
