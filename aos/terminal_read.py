import argparse
from datetime import datetime, timedelta, timezone
from getpass import getpass
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4
from zipfile import BadZipFile
from zlib import error as CompressionError
from zoneinfo import ZoneInfo

from aos.daily_monitor import DailyMonitor
from aos.provider_contract import ContractError
from aos.owner_grants import AGENTS, OwnerSession, now, private, serve
from aos.orchestrator import chair_summary, coordinate_holdings, question_holdings
from aos.risk_alerts import load_rules, risk_reminders

HOST = "yrccanqxzrcoknzabifz.supabase.co"
SOURCE = "/rest/v1/portfolio_db?id=eq.1&select=id,history_data,ledger_data"
SUPPORTED = ("positions", "cash", "nav", "transactions")


def project(rows, field, *, weekly=False):
    from build_performance_attribution import parse_inputs
    from performance_pit_nav import validate_snapshot

    if not isinstance(rows, list) or len(rows) != 1:
        raise ValueError("SOURCE_UNAVAILABLE")
    row = rows[0]
    if type(row["id"]) is not int or row["id"] != 1 or not isinstance(row["ledger_data"], list):
        raise ValueError("SOURCE_MISMATCH")
    nav, tx, _ = parse_inputs(row)
    latest = max(nav)
    record = next(h for h in row["history_data"] if h["date"] == latest.date().isoformat())
    if record["valuation"]["version"] != "v2" or any(t["date"] >= latest for t in tx):
        raise ValueError("SNAPSHOT_MISMATCH")
    verified = validate_snapshot(record, tx)
    current = datetime.now(timezone.utc)
    today = current.astimezone(ZoneInfo("Asia/Taipei")).date()
    last_completed_saturday = today - timedelta(days=(today.weekday() + 1) % 7 + 1)
    captured = datetime.fromisoformat(verified["captured_at"].replace("Z", "+00:00"))
    if captured > current or latest.date() < last_completed_saturday:
        raise ValueError("SNAPSHOT_EXPIRED")
    if field == "positions":
        value = [dict(ticker=t, shares=float(h["shares"]), currency=h["currency"],
                      market_value_twd=h["market_value_twd"]) for t, h in verified["holdings"].items()]
    elif field == "cash":
        value = verified["cash_twd"]
    elif field == "nav":
        value = verified["nav"]
    elif field == "transactions":
        value = [dict(date=t["date"].date().isoformat(), kind=t["type"], ticker=t["ticker"],
                      quantity=t["qty"], flow_twd=t["flow"]) for t in tx]
    else:
        raise PermissionError("READ_DENIED")
    snapshot = dict(source="portfolio_db/1", date=verified["date"], cutoff_date=verified["cutoff_date"],
                    captured_at=verified["captured_at"], field=field, value=value)
    if weekly and field == "positions" and row.get("weekly_compare") is True:
        from .weekly_compare import weekly_report
        snapshot["weekly"] = weekly_report(row["history_data"], tx, record, verified)
    return snapshot


def _money(value):
    return "<0.01" if 0 < value < .01 else f"{value:,.2f}"


def _weight(value):
    if .9999 < value < 1:
        return ">99.99%"
    return "<0.01%" if 0 < value < .0001 else f"{value:.2%}"


def holdings_report(snapshot, rules=None, *, progress=None, on_risk=None, questions=False):
    result = coordinate_holdings(snapshot["value"], progress=progress)
    cio, cro = result["CIO"], result["CRO"]
    weights = cio["weights"]
    losses = cro["loss_twd_1pct"]
    rows = sorted(snapshot["value"], key=lambda r: (-r["market_value_twd"], r["ticker"]))
    lead = cro["largest"]
    leaders = [r["ticker"] for r in rows if r["market_value_twd"] == rows[0]["market_value_twd"]]
    stamp = datetime.fromisoformat(snapshot["captured_at"].replace("Z", "+00:00"))
    captured = stamp.astimezone(ZoneInfo("Asia/Taipei"))
    risk = []
    lines = [
        "個人持倉研究報告",
        f"估值日 {snapshot['date']} · 行情截止 {snapshot['cutoff_date']} · 擷取 {captured:%Y-%m-%d %H:%M}（臺北）",
        f"資料來源 Portfolio Terminal（{snapshot['source']}）",
        "",
        *risk_reminders(result, rules, on_risk=risk.append if questions else on_risk),
        "",
        f"CIO｜{len(rows)} 檔持倉合計 TWD {_money(cio['total_twd'])}，不含現金。",
    ]
    if len(rows) == 1:
        lines.append(f"全部持倉集中在 {lead}。")
    elif len(leaders) > 1:
        lines.append(f"{'、'.join(leaders)} 並列最大持倉，各占 {_weight(weights[lead])}。")
    else:
        lines.append(f"最大持倉為 {lead}，占持倉市值 {_weight(weights[lead])}。")
    if len(rows) > 3:
        top = "、".join(r["ticker"] for r in rows[:3])
        lines.append(f"前三大持倉 {top} 合計占 {_weight(cro['top_three'])}。")
    for currency, amount in sorted(cio["currency_twd"].items(), key=lambda item: (-item[1], item[0])):
        lines.append(f"  {currency} 計價  {_weight(cio['currency_weights'][currency])}  TWD {_money(amount)}")
    lines.extend([
        "計價幣別只反映報價單位，無法由此判定實際匯率曝險。",
        "",
        "CRO｜集中度與單檔跌幅情境",
        f"持倉集中度 HHI 為 {cro['hhi']:.4f}，相當於 {cro['effective_count']:.2f} 檔等權持倉。",
        f"假設只有 {lead} 下跌 1%，匯率及其他價格不變，持倉市值將減少 TWD {_money(losses[lead])}。",
        "各列情境獨立計算，未估計發生機率或標的間的連動。",
        "",
        "標的  計價幣別  市值（TWD）  持倉占比  單檔下跌 1% 的減少額（TWD）",
    ])
    for row in rows:
        ticker = row["ticker"]
        lines.append(f"  {ticker}  {row['currency']}  {_money(row['market_value_twd'])}  "
                     f"{_weight(weights[ticker])}  {_money(losses[ticker])}")
    lines.extend([
        "",
        "研究稽核｜同一快照的市值、權重、集中度與各檔情境均重算一致，未另行查價。",
        "本報告僅分析這次持倉，未評估歷史績效或提供交易指示。",
    ])
    if questions:
        lines.extend(["", question_holdings(rows, result)])
        status, = risk
        largest = "、".join(leaders) + (" 並列，各占 " if len(leaders) > 1 else " 占 ")
        consensus = f"持倉市值 TWD {_money(cio['total_twd'])}（不含現金），最大部位 {largest}{_weight(weights[lead])}。"
        distinction = ("只有一檔，單檔與全體下跌的範圍相同。" if len(rows) == 1 else
                       "單檔下跌只涵蓋一個部位，全體同步下跌還包含其他持倉。")
        lines[3:4] = chair_summary(result, consensus, distinction,
                                   "若要評估指數衝擊，仍需各部位與指數的連動資料。", status)
        if on_risk:
            on_risk(status)
    return "\n".join(lines) + "\n"


class TerminalSession(OwnerSession):
    terminal = True

    def __init__(self, root, owner, key, token, *, tw_close=False, auto_daily=False):
        self.tw_close = tw_close or auto_daily
        self.uid = str(UUID(owner))
        if not re.fullmatch(r"sb_publishable_[\w-]+", key) or not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token):
            raise ValueError("INVALID_CREDENTIAL_FORMAT")
        self.headers = {"apikey": key, "Authorization": "Bearer " + token}
        super().__init__(root, "pt-1-" + sha256(self.uid.encode()).hexdigest()[:24])

        self.status = dict(version="AOS_DEPT_STATUS_V1", dept="research", stream=str(uuid4()), seq=0, run_id=None)
        self.dispatched = set()
        self.tasks = []
        self.run_day = None
        self._publish("STANDBY")
        self.monitor = DailyMonitor(self) if auto_daily else None

    def suspend(self, target):
        super().suspend(target)
        self._clear_tasks()
        if self.status["phase"] in ("COMPLETE", "BLOCKED"):
            self._publish("STANDBY")

    def _clear_tasks(self):
        self.tasks.clear()
        (self.channel / "tasks.json").unlink(missing_ok=True)

    def _track_task(self, phase, day, stamp, kind, request_id):
        if phase == "PREPARING" and kind:
            self.tasks.append(dict(request_id=request_id, run_id=self.status["run_id"], kind=kind,
                                   started_at=stamp, finished_at=None, state="RUNNING"))
            self.tasks = self.tasks[-20:]
        elif phase in ("COMPLETE", "BLOCKED") and self.tasks and self.tasks[-1]["run_id"] == self.status["run_id"]:
            self.tasks[-1].update(finished_at=stamp, state=phase)
        else:
            return
        self._snapshot("tasks.json", dict(version="AOS_TASK_HISTORY_V1", stream=self.status["stream"],
                                          day=day, tasks=self.tasks))

    def _publish(self, phase=None, *, risk=None, report_day=None, kind=None, request_id=None):
        private(self.channel)
        stamp = now()
        day = datetime.fromtimestamp(stamp / 1000, ZoneInfo("Asia/Taipei")).date().isoformat()
        if self.tasks and (day != self.run_day or phase == "STANDBY"):
            self._clear_tasks()
        if phase == "PREPARING":
            self.run_day = day
            self.status["run_id"] = str(uuid4())
        elif phase == "STANDBY":
            self.status["run_id"] = None
        if phase:
            self.status.update(phase=phase, changed_at=stamp)
        self.status.update(seq=self.status["seq"] + 1, updated_at=stamp)
        self._track_task(phase, day, stamp, kind, request_id)
        if phase == "COMPLETE" and risk in ("DISABLED", "NORMAL", "ALERT", "UNVERIFIED") and (
                day == self.run_day and (report_day is None or day == report_day)):
            self._snapshot("risk.json", dict(version="AOS_RISK_STATUS_V1", stream=self.status["stream"],
                                             run_id=self.status["run_id"], changed_at=stamp, day=day, status=risk))
        elif phase in ("PREPARING", "STANDBY", "BLOCKED") or (self.run_day and day != self.run_day):
            (self.channel / "risk.json").unlink(missing_ok=True)
        if phase:
            status = {"COMPLETE": "AWAITING_REVIEW", "BLOCKED": "BLOCKED"}.get(phase, "EMPTY")
            self._snapshot("inbox.json", dict(version="AOS_OWNER_INBOX_V1", stream=self.status["stream"],
                                             run_id=self.status["run_id"], changed_at=stamp, status=status))
        self._snapshot("dept.json", self.status)

    def _snapshot(self, name, data):
        with NamedTemporaryFile("w", dir=self.channel, delete=False) as pending:
            json.dump(data, pending, separators=(",", ":"))
        Path(pending.name).replace(self.channel / name)

    def process(self):
        super().process()
        if self.monitor:
            self.monitor.tick(datetime.now(ZoneInfo("Asia/Taipei")))
        if now() - self.status["updated_at"] >= 3000:
            with self.transaction() as db:
                self.owner(db)
                self._publish()

    def _get(self, path, limit):
        conn = HTTPSConnection(HOST, timeout=15)
        try:
            conn.request("GET", path, headers=self.headers)
            response = conn.getresponse()
            if response.status in (401, 403):
                raise PermissionError("OWNER_REQUIRED")
            if response.status != 200:
                raise ValueError("SOURCE_UNAVAILABLE")
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("SOURCE_TOO_LARGE")
            return json.loads(raw)
        finally:
            conn.close()

    def read(self, target, scope):
        field = scope.get("field")
        if field not in SUPPORTED:
            raise PermissionError("READ_DENIED")

        return self.authorized(target, scope, "read", lambda: self._fetch(field))

    def _authenticate(self):
        user = self._get("/auth/v1/user", 65536)
        if user.get("id") != self.uid or user.get("role") != "authenticated" or user.get("is_anonymous") is not False:
            raise PermissionError("OWNER_REQUIRED")

    def _fetch(self, field):
        try:
            self._authenticate()
            return project(self._get(SOURCE, 16 * 1024 * 1024), field)
        except PermissionError:
            raise
        except (HTTPException, OSError, ImportError, LookupError, AttributeError, TypeError, ValueError,
                StopIteration, ArithmeticError, RecursionError):
            raise ValueError("SOURCE_UNVERIFIED") from None

    @staticmethod
    def terminal_write(text):
        try:
            with open("/dev/tty", "w", encoding="utf-8") as terminal:
                terminal.write(text)
        except OSError:
            raise ValueError("PRIVATE_TERMINAL_REQUIRED") from None

    def _close_report(self, daily, guard, scheduled, on_risk):
        from aos.close_research import report

        def read(path, limit):
            guard()
            return self._get(path, limit)

        def morning():
            row = read("/rest/v1/rpc/morning_status_v1", 4096)
            if scheduled:
                self.monitor.partial = row is None or (type(row) is dict and "expired" in row)
            return row

        try:
            options = {}
            if daily:
                options["rules"] = load_rules(self.db.parent / f"{self.portfolio}.tw-close.alerts.json")
                options["get_morning"] = morning
                options["on_risk"] = on_risk
            guard()
            self._authenticate()
            return report(scheduled or datetime.now(ZoneInfo("Asia/Taipei")),
                          lambda day: read("/rest/v1/rpc/aos_tw_close_v1?target=" + day, 26 * 1024 * 1024),
                          lambda: read(SOURCE, 16 * 1024 * 1024), self._publish, **options)
        except TimeoutError:
            raise ContractError("DAILY_TIMEOUT") from None
        except ContractError:
            raise
        except PermissionError:
            raise
        except (HTTPException, OSError, ImportError, LookupError, AttributeError, TypeError, ValueError,
                StopIteration, ArithmeticError, RecursionError, BadZipFile, CompressionError, EOFError, RuntimeError):
            raise ValueError("CLOSE_UNVERIFIED") from None

    def _analyze(self, targets, transactions, daily, *, scheduled=None, request_id=None):
        scopes = {"positions": targets}
        if self.tw_close:
            scopes["transactions"] = transactions
        requests = []
        for field, team in scopes.items():
            if type(team) is not dict or set(team) != set(AGENTS) or not all(
                    isinstance(v, str) for v in team.values()):
                raise PermissionError("TEAM_REQUIRED")
            for role in AGENTS:
                requests.append((team[role], dict(portfolio=self.portfolio, agent=role,
                                                  purpose="monitor" if scheduled else "research", field=field)))

        def guard():
            if scheduled:
                if datetime.now(ZoneInfo("Asia/Taipei")).date() != scheduled.date():
                    raise ValueError("DAY_CHANGED")
                if (self.channel / "request.json").exists():
                    raise ContractError("OWNER_COMMAND_PENDING")
            self.verify_group(requests, "read")

        def display(text):
            guard()
            self.terminal_write(text)

        risk = None

        def record_risk(status):
            nonlocal risk
            risk = status

        def run():
            if self.tw_close:
                text, sessions = self._close_report(daily, guard, scheduled, record_risk)
                display(text)
                return sessions
            path = self.db.parent / f"{self.portfolio}.alerts.json"
            try:
                rules = load_rules(path)
            except (OSError, ValueError):
                display("風險提醒設定無效，請檢查設定檔內容與權限。本次未讀取持倉。\n")
                raise ValueError("INVALID_ALERT_RULES") from None
            display(holdings_report(self._fetch("positions"), rules, progress=self._publish, on_risk=record_risk))

        def tracked():
            if scheduled is None:
                if not isinstance(request_id, str) or str(UUID(request_id, version=4)) != request_id or request_id in self.dispatched:
                    raise ValueError("INVALID_OR_REUSED_REQUEST")
                self.dispatched.add(request_id)
            kind = "DAILY" if daily else "TW_CLOSE" if self.tw_close else "HOLDINGS"
            self._publish("PREPARING", kind=kind, request_id=request_id)
            try:
                sessions = run()
                guard()
            except (ValueError, OSError, sqlite3.Error):
                self._publish("BLOCKED")
                raise
            self._publish("COMPLETE", risk=risk, report_day=sessions[-1] if sessions else None)
            return sessions

        return self.authorized_group(requests, "schedule" if scheduled else "read", tracked)

    def reply(self, command):
        reply = self._terminal_reply(command)
        if self.tw_close:
            reply["twClose"] = True
            reply["dailyAvailable"] = True
            if self.monitor:
                reply["autoDaily"] = True
        return reply

    def _terminal_reply(self, command):
        if command["action"] == "grant" and command["field"] not in SUPPORTED:
            raise PermissionError("UNSUPPORTED_FIELD")
        if command["action"] == "analyze":
            request = command.copy()
            targets = request.pop("targets")
            transactions = request.pop("transactions") if self.tw_close else None
            daily = request.pop("daily", False) if self.tw_close else False
            if type(daily) is not bool:
                raise ValueError("INVALID_COMMAND")
            grants = self.apply(dict(request, action="list"))
            try:
                sessions = self._analyze(targets, transactions, daily, request_id=request["id"])
            except ContractError as error:
                if self.tw_close and str(error) in ("NOT_SESSION", "MISSING_BATCH"):
                    return dict(ok=False, closeIssue=str(error))
                raise
            result = dict(ok=True, grants=grants, terminal=list(SUPPORTED), analyzed=targets)
            if daily:
                result["daily"] = True
            if self.tw_close:
                result["sessions"] = sessions
            return result
        if command["action"] != "verify":
            reply = super().reply(command)
            return dict(reply, terminal=list(SUPPORTED))
        keys = {"portfolio", "field", "purpose", "agent"}
        if set(command) != keys | {"action", "id", "target", "expires"} or not isinstance(command["target"], str):
            raise ValueError("INVALID_COMMAND")
        request = {k: command[k] for k in ("portfolio", "id", "expires")}
        grants = self.apply(dict(request, action="list"))
        self.read(command["target"], {k: command[k] for k in keys})
        return dict(ok=True, grants=grants, terminal=list(SUPPORTED), verified=command["target"])


def _require_scripts(tw_close=False):
    from importlib import import_module

    modules = ["build_performance_attribution", "performance_pit_nav"]
    if tw_close:
        modules.append("performance_calendar")
    for name in modules:
        import_module(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--tw-close", action="store_true")
    parser.add_argument("--auto-daily", action="store_true")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("INTERACTIVE_TERMINAL_REQUIRED")
    try:
        _require_scripts(args.tw_close or args.auto_daily)
    except ImportError:
        raise SystemExit("MISSING_SCRIPTS_PATH_OR_DEPENDENCIES") from None
    try:
        service = TerminalSession(args.directory, os.environ["AGENT_OWNER_UID"],
                                  os.environ["SUPABASE_PUBLISHABLE_KEY"], getpass("Owner access token: "),
                                  tw_close=args.tw_close, auto_daily=args.auto_daily)
    except PermissionError:
        raise SystemExit("CHECK_PRIVATE_DIRECTORY_AND_MONITOR_GRANTS") from None
    except (KeyError, ValueError):
        raise SystemExit("CHECK_OWNER_CONFIGURATION") from None
    try:
        serve(service)
    finally:
        service._clear_tasks()
        (service.channel / "risk.json").unlink(missing_ok=True)
