from contextlib import redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

import test_aos_close_research as close
import test_aos_terminal_read as terminal
from aos import cloud_task_worker as worker


class CloudTask(TestCase):
    def setUp(self):
        self.case = close.PostClose()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.daily_setup()
        self.job = str(uuid4())
        self.claim = dict(risk_supported=True, kind="DAILY", ticket=str(uuid4()), day=close.TODAY, rules={"max_single_pct": 80})
        self.calls = []
        self.rows = [self.case.s.row]

    def call(self, action, request_id, **args):
        self.assertEqual(request_id, self.job)
        self.calls.append((action, args))
        if action == "claim":
            return self.claim
        self.assertEqual(args["ticket"], self.claim["ticket"])
        if action == "progress":
            return True
        if action == "ledger":
            return self.rows
        if action == "batch":
            return self.case.data.get(args["target"])
        if action == "morning":
            return self.case.morning
        self.assertEqual(action, "finish")
        return True

    def run_job(self):
        return worker.run(self.job, self.case.clock, self.call)

    def test_progress_follows_real_callbacks(self):
        self.claim.update(meeting_supported=True, progress_supported=True)
        self.assertEqual(self.run_job(), "DELIVERED")
        self.assertEqual([args for action, args in self.calls if action == "progress"],
                         [dict(ticket=self.claim["ticket"], outcome=phase)
                          for phase in ("CIO", "CRO", "AUDITOR", "REPORTING")])
        self.assertEqual(self.calls[-1][0], "finish")
        self.assertEqual(len(self.calls[-1][1]["meeting_us"]), 4)

    def test_progress_transport_loss_and_revocation(self):
        self.claim.update(meeting_supported=True, progress_supported=True)

        def interrupted(action, request_id, **args):
            result = self.call(action, request_id, **args)
            if action == "progress":
                raise failure
            return result

        failure = TimeoutError()
        self.assertEqual(worker.run(self.job, self.case.clock, interrupted), "DELIVERED")
        self.assertEqual(sum(action == "progress" for action, _ in self.calls), 1)
        self.calls.clear()
        failure = PermissionError()
        with self.assertRaises(PermissionError):
            worker.run(self.job, self.case.clock, interrupted)
        self.assertEqual(self.calls[-1][0], "progress")

    def test_challenge_rejects_inconsistent_evidence(self):
        from aos.orchestrator import coordinate_holdings, question_holdings
        from aos.provider_contract import ContractError
        rows = [dict(ticker=k, market_value_twd=v, shares=1, currency="TWD") for k, v in (("X", 150), ("Y", 50))]
        result = coordinate_holdings(rows)
        text = question_holdings(rows, result)
        self.assertIn("同步下跌 20% 將減少 TWD 40.00", text)
        self.assertIn("單獨下跌 20% 將減少 TWD 30.00", text)
        result["CRO"]["loss_twd_1pct"]["X"] = 1
        with self.assertRaises(ContractError):
            question_holdings(rows, result)

    def test_cross_check_zero_and_offset(self):
        from decimal import Decimal
        from aos.close_research import Position
        from aos.orchestrator import coordinate_close, question_close
        from aos.provider_contract import ContractError
        for previous, final in ((10, 10), (10, 15), (10, 5)):
            rows = {"X": Position(Decimal(1), Decimal(previous), Decimal(final), ())}
            result = coordinate_close(rows)
            self.assertIn("沒有正負貢獻互抵", question_close(rows, result))
        rows["Y"] = Position(Decimal(1), Decimal(10), Decimal(15), ())
        result = coordinate_close(rows)
        self.assertIn("淨額 TWD +0.00", question_close(rows, result))
        result["CRO"]["loss"] = Decimal(-4)
        result["CIO"]["total"] = Decimal(1)
        with self.assertRaises(ContractError):
            question_close(rows, result)

    def test_chair_requires_reproduced_result(self):
        from aos.orchestrator import chair_summary
        from aos.provider_contract import ContractError
        with self.assertRaisesRegex(ContractError, "CHAIR_UNVERIFIED"):
            chair_summary({"AUDITOR": "MISMATCH"}, "合成", "合成", "合成", None)

    def test_chair_daily_evidence(self):
        self.claim["meeting_supported"] = True
        source = self.case.morning
        for evidence, expected, note in (
            (source, "DELIVERED", "來源查核受限"),
            ({**source, "limited": False}, "DELIVERED", "無法由同期新聞推定因果"),
            ({**source, "headline": None, "count": 0}, "DELIVERED", "晨報為零則"),
            (None, "PARTIAL", "今日晨報未交付"),
            ({"expired": close.PREVIOUS}, "PARTIAL", "晨報過期 " + close.PREVIOUS),
        ):
            with self.subTest(note=note):
                self.case.morning = evidence
                self.assertEqual(self.run_job(), expected)
                summary = self.calls[-1][1]["body"].split("\n\n")[0]
                self.assertIn("主席摘要", summary)
                self.assertIn("共識｜台股淨損益 TWD +33.30", summary)
                self.assertIn("分歧｜未發現計算分歧", summary)
                self.assertIn("負貢獻 TWD -5.70", summary)
                self.assertIn("待確認｜", summary)
                self.assertIn(note, summary)
                self.assertIn("已觸及個人門檻", summary)
                self.assertNotIn(source["headline"], summary)

    def test_chair_risk_and_scope(self):
        self.claim["meeting_supported"] = True
        for rules, note in ((None, "提醒未啟用"), ({"max_single_pct": 100}, "未觸及已設定門檻"),
                            ({"bands_pct": {"MISSING": [0, 100]}}, "提醒無法核對")):
            self.claim["rules"] = rules
            self.assertEqual(self.run_job(), "DELIVERED")
            self.assertIn(note, self.calls[-1][1]["body"].split("\n\n")[0])
        self.claim.update(kind="TW_CLOSE", rules=None)
        self.assertEqual(self.run_job(), "DELIVERED")
        summary = self.calls[-1][1]["body"].split("\n\n")[0]
        self.assertIn("主席摘要", summary)
        self.assertNotIn("提醒", summary)
        self.assertNotIn("晨報", summary)
        self.assertNotIn("主席摘要", str({k: v for k, v in self.calls[-1][1].items() if k != "body"}))

    def test_meeting_trace(self):
        self.claim["meeting_supported"] = True
        for kind, expected in (("DAILY", "DELIVERED"), ("TW_CLOSE", "DELIVERED"), ("DAILY", "PARTIAL")):
            self.claim["kind"] = kind
            if expected == "PARTIAL":
                self.case.morning = None
            with patch("aos.cloud_task_worker.monotonic_ns", side_effect=[9000, 9123, 11000, 18000]):
                self.assertEqual(self.run_job(), expected)
            self.assertEqual(self.calls[-1][1]["meeting_us"], [0, 0, 2, 9])
            body = self.calls[-1][1]["body"]
            self.assertIn("交叉質詢", body)
            self.assertIn("正貢獻 TWD +39.00", body)
            self.assertIn("負貢獻 TWD -5.70", body)
            self.assertIn("淨額 TWD +33.30", body)
            if kind == "DAILY":
                self.assertIn("晨報缺件或過期" if expected == "PARTIAL" else "無法證明因果", body)
            else:
                self.assertNotIn("晨報", body)
        self.case.data.clear()
        self.assertEqual(self.run_job(), "UNAVAILABLE")
        self.assertNotIn("meeting_us", self.calls[-1][1])

    def test_risk_contract(self):
        for rules, expected in (({"max_single_pct": 80}, "ALERT"), ({"max_single_pct": 100}, "NORMAL"),
                                (None, "DISABLED"), ({"bands_pct": {"MISSING": [0, 100]}}, "UNVERIFIED")):
            with self.subTest(expected=expected):
                self.claim["rules"] = rules
                self.assertEqual(self.run_job(), "DELIVERED")
                action, args = self.calls[-1]
                self.assertEqual(action, "finish")
                self.assertEqual(set(args), {"ticket", "body", "outcome", "risk_status"})
                self.assertEqual(args["risk_status"], expected)

    def test_legacy_worker_rpc(self):
        del self.claim["risk_supported"]
        self.assertEqual(self.run_job(), "DELIVERED")
        self.assertNotIn("risk_status", self.calls[-1][1])
        self.claim["risk_supported"] = 1
        with self.assertRaisesRegex(ValueError, "INVALID_CLAIM"):
            self.run_job()

    def test_manual_and_scheduled_financial_parity(self):
        from aos import cloud_daily
        scheduled = []

        def rpc(action, day, **args):
            if action == "claim":
                return dict(ticket=self.claim["ticket"], rules=self.claim["rules"], slot=1, day=day, kind="DAILY")
            if action == "finish":
                scheduled.append(args["body"])
                return args["outcome"]
            return self.call(action, self.job, **args)

        self.assertEqual(cloud_daily.run(self.case.clock, rpc), "DELIVERED")
        self.calls.clear()
        self.assertEqual(self.run_job(), "DELIVERED")
        body = self.calls[-1][1]["body"]
        self.assertEqual(body, scheduled[0])
        self.assertNotIn("主席摘要", body)
        for token in ("+33.30", "429.30", "83.86%", "1 項超出範圍"):
            self.assertIn(token, body)
        self.calls.clear()
        self.claim.update(kind="TW_CLOSE", rules=None)
        self.assertEqual(self.run_job(), "DELIVERED")
        self.assertEqual([k for k, _ in self.calls], ["claim", "batch", "batch", "ledger", "finish"])
        self.assertIn("+33.30", self.calls[-1][1]["body"])
        self.assertNotIn("晨報", self.calls[-1][1]["body"])
        self.assertEqual(self.calls[-1][1]["risk_status"], None)

    def test_holdings_without_market_or_morning(self):
        sample = terminal.TerminalReadTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        sample.clock = datetime.fromisoformat("2026-07-14T13:43:19+08:00")
        self.rows = [sample.row]
        self.claim.update(kind="HOLDINGS", meeting_supported=True, day=sample.clock.date().isoformat())
        with patch("aos.terminal_read.datetime", wraps=datetime) as clock:
            clock.now.return_value = sample.clock
            self.assertEqual(worker.run(self.job, sample.clock, self.call), "DELIVERED")
        self.assertEqual([k for k, _ in self.calls], ["claim", "ledger", "finish"])
        self.assertIn("估值日 2026-07-11 · 行情截止 2026-07-10", self.calls[-1][1]["body"])
        self.assertEqual(len(self.calls[-1][1]["meeting_us"]), 4)
        summary = self.calls[-1][1]["body"].split("\n\n")[0]
        self.assertIn("共識｜持倉市值 TWD 550.00", summary)
        self.assertIn("只有一檔", summary)
        self.assertIn("已觸及個人門檻", summary)
        self.assertIn("550.00", self.calls[-1][1]["body"])
        self.assertIn("同步下跌 20% 將減少 TWD 110.00", self.calls[-1][1]["body"])
        self.assertEqual(self.calls[-1][1]["risk_status"], "ALERT")
        self.assertIn("1 項超出範圍", self.calls[-1][1]["body"])

    def test_missing_corrupt_partial_and_calendar(self):
        self.case.morning = None
        self.assertEqual(self.run_job(), "PARTIAL")
        self.assertEqual(self.calls[-1][1]["risk_status"], "ALERT")
        self.calls.clear()
        self.case.data[close.TODAY]["digest"] = "0" * 64
        self.assertEqual(self.run_job(), "BLOCKED")
        self.assertEqual(self.calls[-1][1]["risk_status"], None)
        self.assertIsNone(self.calls[-1][1]["body"])
        self.case.data.clear()
        self.assertEqual(self.run_job(), "UNAVAILABLE")
        self.assertEqual(self.calls[-1][1]["risk_status"], None)
        closed = self.case.clock - timedelta(days=1)
        self.claim["day"] = closed.date().isoformat()
        self.assertEqual(worker.run(self.job, closed, self.call), "UNAVAILABLE")
        self.assertNotIn("ledger", [k for k, _ in self.calls])

    def test_denied_duplicate_and_lost_confirmation(self):
        with self.assertRaises(ValueError):
            worker.run("not-an-id", self.case.clock, self.call)
        self.assertFalse(self.calls)
        for field, value in (("day", close.PREVIOUS), ("kind", "TRADE"), ("ticket", "bad")):
            with patch.dict(self.claim, {field: value}), self.assertRaises(ValueError):
                self.run_job()
        self.assertEqual([k for k, _ in self.calls], ["claim"] * 3)

        def denied(action, *args, **kwargs):
            if action == "ledger":
                raise PermissionError
            return self.call(action, *args, **kwargs)

        with self.assertRaises(PermissionError):
            worker.run(self.job, self.case.clock, denied)
        self.assertNotIn("finish", [k for k, _ in self.calls])
        with self.assertRaises(ValueError):
            worker.run(self.job, self.case.clock, lambda action, *a, **kw:
                       False if action == "finish" else self.call(action, *a, **kw))
        self.claim = None
        self.calls.clear()
        self.assertEqual(self.run_job(), "SKIPPED")
        self.assertEqual(self.calls, [("claim", {})])

    def test_private_transport_and_sanitized_failure(self):
        output = StringIO()
        with patch("aos.cloud_daily.HTTPSConnection") as conn, patch.dict("os.environ", {
                "AOS_TASK_KEY": "a" * 64, "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_fixture",
                "AOS_REQUEST_ID": self.job}), redirect_stdout(output):
            conn.return_value.getresponse.return_value.status = 403
            self.assertEqual(worker.main(), 1)
            _, path, raw, headers = conn.return_value.request.call_args.args
            self.assertEqual(path, "/rest/v1/rpc/aos_task_worker_v1")
            self.assertEqual(json.loads(raw), {"action": "claim", "request_id": self.job, "outcome": "PROGRESS_V1"})
            self.assertEqual(headers["x-aos-task-key"], "a" * 64)
        self.assertNotIn(self.job, output.getvalue())
        self.assertNotIn("a" * 64, output.getvalue())
