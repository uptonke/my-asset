from datetime import time
import sqlite3

from .owner_grants import AGENTS
from .provider_contract import ContractError

NOTICES = {
    "RETRY": "行情缺件或連線逾時，臺北時間 18:35 補試一次。",
    "UNAVAILABLE": "行情仍缺件或連線逾時，請檢查盤後交付與網路。",
    "DENIED": "請核對定期監控授權與登入，重新啟動後今日需手動出報。",
    "BUSY": "收到持有人操作，已停止自動分析。請核對授權後手動執行。",
    "BLOCKED": "驗證未通過，請檢查資料來源、帳本及提醒設定。",
    "INTERRUPTED": "上次執行中斷，輸出未確認，請人工核對。",
    "PARTIAL": "已產出日報，今日晨報缺件或過期。",
}


class DailyMonitor:
    def __init__(self, service):
        self.service = service
        self.last = None
        self.partial = False
        with service.transaction() as db:
            service.owner(db)
            rows = db.execute("""SELECT agent, field, id FROM grants WHERE portfolio=?
                AND purpose='monitor' AND status='active' AND field IN ('positions','transactions')""",
                              (service.portfolio,)).fetchall()
            self.teams = {field: {r["agent"]: r["id"] for r in rows if r["field"] == field}
                          for field in ("positions", "transactions")}
            if any(set(team) != set(AGENTS) for team in self.teams.values()):
                raise PermissionError("MONITOR_GRANTS_REQUIRED")
            db.execute("""CREATE TABLE IF NOT EXISTS daily_runs (
                portfolio TEXT, day TEXT, slot INTEGER, status TEXT,
                PRIMARY KEY (portfolio, day, slot))""")

    def publish(self, day, status):
        self.service._snapshot("daily.json", dict(version="AOS_DAILY_MONITOR_V1",
                               stream=self.service.status["stream"], day=day, status=status))

    def tick(self, stamp):
        day = stamp.date().isoformat()
        slot = 2 if stamp.time() >= time(18, 35) else int(stamp.time() >= time(17, 5))
        if self.last == (day, slot):
            return
        self.last = day, slot
        service = self.service
        with service.transaction() as db:
            service.owner(db)
            prior = db.execute("""SELECT slot, status FROM daily_runs WHERE portfolio=? AND day=?
                ORDER BY slot DESC LIMIT 1""", (service.portfolio, day)).fetchone()
            if prior and prior["status"] == "RUNNING":
                db.execute("UPDATE daily_runs SET status='INTERRUPTED' WHERE portfolio=? AND day=? AND slot=?",
                           (service.portfolio, day, prior["slot"]))
                status = "INTERRUPTED"
            elif prior and (prior["status"] != "RETRY" or prior["slot"] >= slot):
                self.publish(day, prior["status"])
                return
            elif not slot:
                self.publish(day, "WAITING")
                return
            else:
                db.execute("INSERT INTO daily_runs VALUES (?,?,?,'RUNNING')", (service.portfolio, day, slot))
                status = "RUNNING"
        if status == "RUNNING":
            self.publish(day, status)
            status = self.run(stamp, slot)
            with service.transaction() as db:
                service.owner(db)
                db.execute("UPDATE daily_runs SET status=? WHERE portfolio=? AND day=? AND slot=?",
                           (status, service.portfolio, day, slot))
        self.publish(day, status)
        if status in NOTICES:
            service.terminal_write(f"\a日報通知｜{day} {NOTICES[status]}\n")

    def run(self, stamp, slot):
        from performance_calendar import required_session

        self.partial = False
        try:
            if required_session("XTAI", stamp.date()).date() != stamp.date():
                return "CLOSED"
            self.service._analyze(self.teams["positions"], self.teams["transactions"], True, scheduled=stamp)
            return "PARTIAL" if self.partial else "DELIVERED"
        except PermissionError:
            return "DENIED"
        except ContractError as error:
            if str(error) == "OWNER_COMMAND_PENDING":
                return "BUSY"
            if str(error) in ("MISSING_BATCH", "DAILY_TIMEOUT"):
                return "RETRY" if slot == 1 else "UNAVAILABLE"
            return "BLOCKED"
        except (ValueError, OSError, sqlite3.Error):
            return "BLOCKED"
