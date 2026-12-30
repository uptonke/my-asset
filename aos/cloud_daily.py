from datetime import datetime
from http.client import HTTPSConnection
import json
import os
import re

from .close_research import report
from .provider_contract import ContractError
from .risk_alerts import parse_rules
from .terminal_read import HOST
from .tw_close import TAIPEI


def rpc(action, day, **args):
    return post_worker("/rest/v1/rpc/aos_daily_worker_v1", "x-aos-daily-key", os.environ["AOS_DAILY_KEY"],
                       dict(action=action, day=day, **args))


def post_worker(path, header, key, payload):
    publishable = os.environ["SUPABASE_PUBLISHABLE_KEY"]
    if not re.fullmatch("[0-9a-f]{64}", key) or not re.fullmatch(r"sb_publishable_[\w-]+", publishable):
        raise PermissionError
    conn = HTTPSConnection(HOST, timeout=30)
    try:
        conn.request("POST", path, json.dumps(payload).encode(),
                     {"Content-Type": "application/json", "apikey": publishable, header: key})
        response = conn.getresponse()
        if response.status in (401, 403):
            raise PermissionError
        if response.status != 200:
            raise ValueError("RPC_FAILED")
        limit = {"batch": 26 * 1024 * 1024, "ledger": 16 * 1024 * 1024}.get(payload["action"], 65536)
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("RPC_SIZE")
        return json.loads(raw)
    finally:
        conn.close()


def daily_report(now, request, rules, *, on_risk=None, progress=None, questions=False):
    partial = False

    def morning():
        nonlocal partial
        item = request("morning")
        partial = item is None or "expired" in item
        return item

    if rules is not None:
        rules = parse_rules(json.dumps(rules))
    body, _ = report(now, lambda target: request("batch", target=target),
                     lambda: request("ledger"), progress, get_morning=morning, rules=rules, on_risk=on_risk, questions=questions)
    if questions:
        body += "CIO 問研究稽核｜晨報能解釋今天的損益嗎？\n"
        body += ("研究稽核｜晨報缺件或過期，無法比對。\n" if partial else
                 "研究稽核｜只有新聞摘要與同期損益，無法證明因果。\n")
    return body, "PARTIAL" if partial else "DELIVERED"


def run(now, call):
    from performance_calendar import required_session

    if required_session("XTAI", now.date()).date() != now.date():
        return "CLOSED"
    day = now.date().isoformat()
    claim = call("claim", day)
    if "ticket" not in claim:
        return claim["status"]

    def request(action, **args):
        return call(action, day, ticket=claim["ticket"], **args)

    body = None
    try:
        body, status = daily_report(now, request, claim["rules"])
    except PermissionError:
        raise
    except Exception as error:
        transient = isinstance(error, TimeoutError) or (isinstance(error, ContractError) and str(error) == "MISSING_BATCH")
        status = ("RETRY" if claim["slot"] == 1 else "UNAVAILABLE") if transient else "BLOCKED"
    if request("finish", outcome=status, body=body) != status:
        raise ValueError("UNCONFIRMED")
    return status


def main():
    try:
        status = run(datetime.now(TAIPEI), rpc)
    except Exception:
        status = "UNCONFIRMED"
    if status in ("CLOSED", "DELIVERED"):
        print("Daily check completed.")
        return 0
    if status == "RETRY":
        print("::warning::日報資料未齊或逾時，等待 18:35 補試。")
        return 0
    if status == "PARTIAL":
        print("::error::日報已交付，今日晨報缺件或過期。")
    else:
        print("::error::個人日報未確認交付，請核對雲端授權、來源與執行紀錄。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
