import json
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, mock_open

from aos import orchestrator, tw_close
from aos.close_delivery import bundle
from aos.close_research import Position
from aos.research_auditor import audit_close
from test_aos_tw_close import samples
import test_aos_terminal_read as terminal
import test_automated_nav_v24 as nav

TODAY = "2026-07-13"
PREVIOUS = "2026-07-09"


def market(day, value="120.00"):
    data = samples(day)
    data[2]["tables"][0]["data"][0][8] = "--" if value == "" else value
    with TemporaryDirectory() as folder, patch.object(tw_close, "sleep"), patch.object(
            tw_close, "download", side_effect=[(200, json.dumps(d).encode()) for d in data]):
        root = Path(folder) / "batch"
        pin = tw_close.capture(root, day)
        archive = bundle(root, day, pin)[2]
        return dict(day=day, pin=pin, digest=sha256(archive).hexdigest(), archive=archive.hex())


class PostClose(TestCase):
    def setUp(self):
        self.fixture = terminal.TerminalReadTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.s = self.fixture
        fixture = nav.AutomatedNavTests()
        fixture.setUp()
        fixture.row["ledger_data"][1]["ticker"] = "1111"
        asset = fixture.market["assets"].pop("X")
        asset["instrument_id"] = "1111.TW"
        fixture.market["assets"]["1111"] = asset
        self.s.row = dict(fixture.row, id=1)
        self.s.row["history_data"].append(fixture.snapshot())
        self.s.row["ledger_data"].extend([
            dict(date=TODAY, type="Sell", ticker="1111", shares=2, category="台股", totalCashFlow=229),
            dict(date=TODAY, type="Buy", ticker="2222", shares=3, category="台股", totalCashFlow=-75),
            dict(date=TODAY, type="Deposit", totalCashFlow=500)])
        self.s.service = terminal.TerminalSession(self.s.root, *self.s.credentials, tw_close=True)
        self.data = {TODAY: market(TODAY), PREVIOUS: market(PREVIOUS, "110")}
        self.targets = self.s.team()
        self.transactions = {}
        self.clock = datetime.fromisoformat("2026-07-13T18:20:00+08:00")

    def authorize(self):
        for agent in self.targets:
            grants = self.s.command("grant", **{**self.s.scope, "field": "transactions", "agent": agent})["grants"]
        self.transactions = {g["agent"]: g["id"] for g in grants if g["field"] == "transactions"}

    def respond(self, limit):
        path = self.s.http.request.call_args.args[1]
        if path == "/rest/v1/rpc/morning_status_v1":
            self.s.paths.append(path)
            return json.dumps(self.morning).encode()
        if path.startswith("/rest/v1/rpc/aos_tw_close_v1?target="):
            self.s.paths.append(path)
            return json.dumps(self.data[path.split("=")[-1]]).encode()
        return self.s.respond(limit)

    def run_report(self, **options):
        self.s.response.read.side_effect = self.respond
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock, \
                patch("aos.terminal_read.open", mock_open()) as tty:
            clock.now.return_value = self.clock
            result = self.s.command("analyze", targets=self.targets, transactions=self.transactions, **options)
        output = tty().write.call_args.args[0] if tty().write.called else ""
        return result, output

    def test_close_mode_and_stale_transaction_targets(self):
        self.assertTrue(self.s.command("list")["twClose"])
        self.authorize()
        stale = self.transactions.copy()
        self.s.command("revoke", target=stale["CIO"])
        self.authorize()
        self.assertFalse(self.s.command("analyze", targets=self.targets, transactions=stale)["ok"])
        self.assertFalse(self.s.command("analyze", targets=self.targets)["ok"])
        self.assertEqual(self.s.paths, [])

    def test_attribution(self):
        self.authorize()
        reply, report = self.run_report()
        self.assertTrue(reply["ok"])
        for value in ("1111", "2222", "+39.00", "-5.70", "+33.30", "429.30", "CIO", "CRO", "研究稽核", PREVIOUS):
            self.assertIn(value, report)
        self.assertNotIn("33.30", json.dumps(reply))
        self.assertEqual(reply["sessions"], [PREVIOUS, TODAY])
        self.assertTrue(reply["twClose"])
        self.assertEqual(set(reply), {"id", "nonce", "checked", "grants", "terminal", "analyzed",
                                      "ok", "twClose", "sessions", "dailyAvailable"})
        self.assertEqual(len(self.s.paths), 4)

    def test_missing_authorization(self):
        result, _ = self.run_report()
        self.assertFalse(result["ok"])
        self.assertEqual(self.s.paths, [])

    def test_invalid_inputs(self):
        self.authorize()
        for fault in ("replacement", "wrong_day", "no_price", "oversell", "ledger_changed"):
            with self.subTest(fault=fault):
                from copy import deepcopy
                original = deepcopy(self.s.row)
                if fault == "replacement":
                    self.data[TODAY]["digest"] = "0" * 64
                elif fault == "wrong_day":
                    self.data[TODAY] = self.data[PREVIOUS]
                elif fault == "no_price":
                    self.data[TODAY] = market(TODAY, "")
                elif fault == "oversell":
                    self.s.row["ledger_data"][2]["shares"] = 6
                else:
                    self.s.row["ledger_data"][1]["totalCashFlow"] = -499
                reply, text = self.run_report()
                self.assertFalse(reply["ok"])
                self.assertNotIn("closeIssue", reply)
                self.assertFalse(text)
                self.s.row = original
                self.data[TODAY] = market(TODAY)

    def test_revoked_transactions_block_network(self):
        self.authorize()
        grants = self.s.command("list")["grants"]
        for g in grants:
            if g["field"] == "transactions":
                self.s.command("revoke", target=g["id"])
                self.assertFalse(self.run_report()[0]["ok"])
                self.assertEqual(self.s.paths, [])
                self.authorize()

    def test_session_missing_and_invalid_archive_before_ledger(self):
        self.authorize()
        self.clock -= timedelta(days=1)
        self.assertEqual(self.run_report()[0]["closeIssue"], "NOT_SESSION")
        self.clock += timedelta(days=1)
        self.data[PREVIOUS] = None
        self.assertEqual(self.run_report()[0]["closeIssue"], "MISSING_BATCH")
        self.data[PREVIOUS] = market(PREVIOUS)
        self.data[TODAY].update(archive="00", digest=sha256(b"\x00").hexdigest())
        self.assertFalse(self.run_report()[0]["ok"])
        self.assertFalse(any("portfolio_db" in path for path in self.s.paths))

    def test_closed_and_round_trip(self):
        self.authorize()
        ledger = self.s.row["ledger_data"]
        ledger[2].update(shares=5, totalCashFlow=565)
        ledger.append(dict(date=TODAY, type="Sell", ticker="2222", shares=3, category="台股", totalCashFlow=71))
        self.data[TODAY] = market(TODAY, "")
        reply, out = self.run_report()
        self.assertTrue(reply["ok"])
        for text in ("+15.00", "-4.00", "+11.00", "市值 0.00"):
            self.assertIn(text, out)

    def test_independent_recalculation(self):
        rows = {"1111": Position(Decimal("0.5"), Decimal("20"), Decimal("18"), ()),
                "2222": Position(Decimal(0), None, Decimal("10"), ((Decimal("1.25"), Decimal("-12")),))}
        progress = []
        result = orchestrator.coordinate_close(rows, progress=progress.append)
        self.assertEqual(progress, ["CIO", "CRO", "AUDITOR", "REPORTING"])
        cio, cro = result["CIO"], result["CRO"]
        self.assertEqual(cio["total"], Decimal("-0.5"))
        self.assertEqual(cro["shock"], Decimal("0.215"))
        for key in cro:
            self.assertEqual(audit_close(rows, cio, {**cro, key: cro[key] + 1}), "MISMATCH")
        cio["pnl"]["1111"] += 1
        cio["pnl"]["2222"] -= 1
        self.assertEqual(audit_close(rows, cio, cro), "MISMATCH")

    def test_invalid_ledger_and_anchor(self):
        self.authorize()
        ledger = self.s.row["ledger_data"]
        for change in (dict(date="2026-07-12"), dict(date="2026-07-14"), dict(category="基金"),
                       dict(ticker="1111.TW"), dict(ticker="2222.TW")):
            with self.subTest(change=change):
                original = ledger[2]
                ledger[2] = {**original, **change}
                self.assertFalse(self.run_report()[0]["ok"])
                ledger[2] = original
        self.clock += timedelta(days=7)
        day = self.clock.date().isoformat()
        self.data[day] = market(day)
        self.data["2026-07-17"] = market("2026-07-17")
        self.assertFalse(self.run_report()[0]["ok"])
        self.assertTrue(self.s.paths[-1].startswith("/rest/v1/portfolio_db"))

    def test_same_day_historical_sell_before_buy_and_cross_day_short_rejected(self):
        self.authorize()
        next_day = "2026-07-14"
        self.clock = datetime.fromisoformat("2026-07-14T18:20:00+08:00")
        self.data[next_day] = market(next_day, "125.00")
        ledger = self.s.row["ledger_data"]
        # Same-day historical sell listed before buy on TODAY (now previous session 2026-07-13, net +1) must succeed.
        ledger.insert(2, dict(date=TODAY, type="Sell", ticker="2222", shares=2, category="台股", totalCashFlow=50))
        reply, out = self.run_report()
        self.assertTrue(reply["ok"])
        self.assertIn("+15.00", out)
        # Cross-day short (sell on 2026-07-13 before buy on 2026-07-14) remains blocked.
        buy_idx = next(i for i, row in enumerate(ledger) if row.get("ticker") == "2222" and row["type"] == "Buy")
        ledger[buy_idx] = {**ledger[buy_idx], "date": next_day}
        self.assertFalse(self.run_report()[0]["ok"])

    def test_spoofed_zip_header_decompression_limit(self):
        from io import BytesIO
        from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED
        from aos.close_research import quotes
        from aos.provider_contract import ContractError

        buf = BytesIO()
        with ZipFile(buf, "w", compression=ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", b"a" * (tw_close.LIMIT + 100))
            for i in range(1 + 3 * len(tw_close.URLS)):
                name = "brief.md" if i == 0 else f"00000000-0000-4000-8000-{i:012d}/events.jsonl"
                zf.writestr(name, b"x")
        real_size = (tw_close.LIMIT + 100).to_bytes(4, "little")
        raw = buf.getvalue().replace(real_size, (10).to_bytes(4, "little"))
        payload = dict(day=TODAY, pin="0" * 64, digest=sha256(raw).hexdigest(), archive=raw.hex())
        with self.assertRaises((ContractError, BadZipFile)):
            quotes(payload, TODAY)
        # Verify the explicit stream read cap raises ARCHIVE_ENTRY even if ZipExtFile yields > LIMIT bytes.
        with patch.object(ZipFile, "open", return_value=BytesIO(b"a" * (tw_close.LIMIT + 1))):
            with self.assertRaisesRegex(ContractError, "ARCHIVE_ENTRY"):
                quotes(self.data[TODAY], TODAY)



    def daily_setup(self):
        self.authorize()
        self.morning = dict(version="AOS_MACRO_BRIEF_V1", date=TODAY,
                            at=int(self.clock.replace(hour=8, minute=30).timestamp() * 1000),
                            count=4, limited=True, headline="合成利率消息")
        return self.s.service.db.parent / f"{self.s.service.portfolio}.tw-close.alerts.json"

    def test_daily_report_and_alerts(self):
        path = self.daily_setup()
        path.write_text('{"max_single_pct":80,"max_loss_twd_1pct":3,"bands_pct":{"2222":[20,40]}}')
        path.chmod(0o600)
        with patch("aos.terminal_read.now", return_value=int(self.clock.timestamp() * 1000)):
            reply, report = self.run_report(daily=True)
        self.assertTrue(reply["ok"])
        self.assertTrue(reply["daily"])
        for item in ("個人研究日報", "合成利率消息", "08:30", "4 則", "來源查核受限", "23000.21",
                     "上櫃三大法人", "1111", "83.86%", "2222", "16.14%", "3 項超出範圍",
                     "+33.30", "429.30", "研究稽核", "最大正貢獻 1111", "最大負貢獻 2222"):
            self.assertIn(item, report)
        self.assertEqual(len(self.s.paths), 5)
        risk = self.s.service.channel / "risk.json"
        self.assertEqual(json.loads(risk.read_bytes())["status"], "ALERT")
        self.assertEqual(json.loads(risk.read_bytes())["day"], TODAY)
        for name in ("dept.json", "inbox.json", "reply.json", "risk.json"):
            raw = json.loads((self.s.service.channel / name).read_text())
            for item in ("合成利率消息", "33.30", "alerts.json"):
                self.assertNotIn(item, str(raw))

        self.assertTrue(self.run_report()[0]["ok"])
        self.assertFalse(risk.exists())

    def test_daily_missing_expired_and_zero(self):
        self.daily_setup()
        for data, label in [(None, "今日晨報未交付"), (dict(expired=PREVIOUS), "已過期 " + PREVIOUS),
                            ({**self.morning, "count": 0, "headline": None}, "0 則")]:
            self.morning = data
            reply, report = self.run_report(daily=True)
            self.assertTrue(reply["ok"])
            self.assertIn(label, report)
            self.assertIn("未啟用", report)
            self.assertNotIn("合成利率消息", report)

    def test_daily_rejects_unsafe_or_inconsistent_input(self):
        path = self.daily_setup()
        original = self.morning
        for change in (dict(date=PREVIOUS), dict(count=True), dict(headline="消息\n假報告"),
                       dict(at=original["at"] + 86400000), dict(body="禁止轉送")):
            self.morning = {**original, **change}
            reply, report = self.run_report(daily=True)
            self.assertFalse(reply["ok"])
            self.assertFalse(report)
        self.assertFalse(any("portfolio_db" in path for path in self.s.paths))
        self.s.paths.clear()
        path.write_text('{"max_single_pct":60}')
        path.chmod(0o644)
        self.assertFalse(self.run_report(daily=True)[0]["ok"])
        self.assertEqual(self.s.paths, [])

    def test_daily_empty_end_and_revocation(self):
        self.daily_setup()
        ledger = self.s.row["ledger_data"]
        ledger[2].update(shares=5, totalCashFlow=565)
        ledger.pop(3)
        reply, report = self.run_report(daily=True)
        self.assertTrue(reply["ok"])
        self.assertIn("收盤無台股持倉", report)
        self.assertIn("+15.00", report)
        self.assertNotIn("最大負貢獻", report)
        self.s.paths.clear()
        self.s.command("revoke", target=self.transactions["CRO"])
        self.assertFalse(self.run_report(daily=True)[0]["ok"])
        self.assertEqual(self.s.paths, [])

    def test_daily_rejects_rule_injection_and_unverified_close(self):
        self.daily_setup()
        for options in [{"daily": 1}, {"daily": True, "rules": {"max_single_pct": 5}}]:
            self.assertFalse(self.run_report(**options)[0]["ok"])
        self.assertEqual(self.s.paths, [])
        self.data[TODAY]["digest"] = "0" * 64
        reply, output = self.run_report(daily=True)
        self.assertFalse(reply["ok"])
        self.assertFalse(output)
        self.assertEqual(len(self.s.paths), 2)

    def test_daily_does_not_apply_full_portfolio_rules(self):
        path = self.daily_setup()
        full = path.parent / f"{self.s.service.portfolio}.alerts.json"
        full.write_text('{"max_single_pct":1}')
        full.chmod(0o600)
        reply, report = self.run_report(daily=True)
        self.assertTrue(reply["ok"])
        self.assertIn("未啟用", report)
        self.assertNotIn("超出範圍", report)
