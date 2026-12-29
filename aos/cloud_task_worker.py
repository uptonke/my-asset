from datetime import datetime
import json
import os
from uuid import UUID

from .cloud_daily import daily_report, post_worker
from .close_research import report
from .provider_contract import ContractError
from .risk_alerts import parse_rules
from .terminal_read import holdings_report, project
from .tw_close import TAIPEI


def rpc(action, request_id, **args):
    return post_worker("/rest/v1/rpc/aos_task_worker_v1", "x-aos-task-key", os.environ["AOS_TASK_KEY"],
                       dict(action=action, request_id=request_id, **args))


def run(request_id, now, call):
    if not isinstance(request_id, str) or str(UUID(request_id, version=4)) != request_id:
        raise ValueError("INVALID_REQUEST")
    claim = call("claim", request_id)
    if claim is None:
        return "SKIPPED"
    fields = {"kind", "day", "ticket", "rules"}
    supports_risk = type(claim) is dict and claim.get("risk_supported") is True
    if supports_risk:
        fields.add("risk_supported")
    if (type(claim) is not dict or set(claim) != fields
            or claim["kind"] not in ("HOLDINGS", "TW_CLOSE", "DAILY")
            or claim["day"] != now.astimezone(TAIPEI).date().isoformat()
            or not isinstance(claim["ticket"], str) or str(UUID(claim["ticket"], version=4)) != claim["ticket"]):
        raise ValueError("INVALID_CLAIM")

    def request(action, **args):
        return call(action, request_id, ticket=claim["ticket"], **args)

    risk = []
    body = None
    status = "DELIVERED"
    try:
        if claim["kind"] == "DAILY":
            body, status = daily_report(now, request, claim["rules"], on_risk=risk.append)
        elif claim["kind"] == "TW_CLOSE":
            body, _ = report(now, lambda target: request("batch", target=target), lambda: request("ledger"), None)
        else:
            rules = None if claim["rules"] is None else parse_rules(json.dumps(claim["rules"]))
            body = holdings_report(project(request("ledger"), "positions"), rules, on_risk=risk.append)
    except PermissionError:
        raise
    except Exception as error:
        missing = isinstance(error, ContractError) and str(error) in ("NOT_SESSION", "MISSING_BATCH")
        status = "UNAVAILABLE" if missing or isinstance(error, TimeoutError) else "BLOCKED"
    finish = dict(outcome=status, body=body)
    if supports_risk:
        finish["risk_status"] = None
        if claim["kind"] in ("HOLDINGS", "DAILY") and status in ("DELIVERED", "PARTIAL"):
            verified = len(risk) == 1 and risk[0] in ("ALERT", "NORMAL", "DISABLED", "UNVERIFIED")
            finish["risk_status"] = risk[0] if verified else "UNVERIFIED"
    if request("finish", **finish) is not True:
        raise ValueError("UNCONFIRMED")
    return status


def main():
    try:
        status = run(os.environ["AOS_REQUEST_ID"], datetime.now(TAIPEI), rpc)
    except Exception:
        status = "UNCONFIRMED"
    if status == "DELIVERED":
        print("Private research delivered.")
        return 0
    if status == "SKIPPED":
        print("No claimable request.")
        return 0
    if status == "PARTIAL":
        print("::warning::Private research partially delivered.")
        return 0
    print("::error::Private research delivery not confirmed.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
