from datetime import datetime
import json
import os
from time import monotonic_ns
from uuid import UUID

from .cloud_daily import daily_report, post_worker
from .close_research import report
from .provider_contract import ContractError
from .risk_alerts import parse_rules
from .terminal_read import holdings_report, project
from .tw_close import TAIPEI


def rpc(action, request_id, **args):
    if action == "claim":
        args["outcome"] = "PROGRESS_V1"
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
    supports_meeting = supports_risk and claim.get("meeting_supported") is True
    if supports_meeting:
        fields.add("meeting_supported")
    publish = supports_meeting and claim.get("progress_supported") is True and claim.get("kind") in ("HOLDINGS", "DAILY")
    if publish:
        fields.add("progress_supported")
    if (type(claim) is not dict or set(claim) != fields
            or claim["kind"] not in ("HOLDINGS", "TW_CLOSE", "DAILY")
            or claim["day"] != now.astimezone(TAIPEI).date().isoformat()
            or not isinstance(claim["ticket"], str) or str(UUID(claim["ticket"], version=4)) != claim["ticket"]):
        raise ValueError("INVALID_CLAIM")

    def request(action, **args):
        return call(action, request_id, ticket=claim["ticket"], **args)

    stages = []
    transport_ns = 0

    def record(stage):
        nonlocal publish, transport_ns
        start = monotonic_ns()
        stages.append((stage, start - transport_ns))
        if publish:
            try:
                publish = request("progress", outcome=stage) is True
            except PermissionError:
                raise
            except (OSError, ValueError):
                publish = False
            transport_ns += monotonic_ns() - start

    progress = record if supports_meeting else None
    risk = []
    body = None
    status = "DELIVERED"
    try:
        if claim["kind"] == "DAILY":
            body, status = daily_report(now, request, claim["rules"], progress=progress, on_risk=risk.append,
                                        questions=supports_meeting)
        elif claim["kind"] == "TW_CLOSE":
            body, _ = report(now, lambda target: request("batch", target=target), lambda: request("ledger"),
                             progress, questions=supports_meeting)
        else:
            rules = None if claim["rules"] is None else parse_rules(json.dumps(claim["rules"]))
            snapshot = project(request("ledger"), "positions", weekly=True)
            body = holdings_report(snapshot, rules, progress=progress, on_risk=risk.append,
                                   questions=supports_meeting)
            if "weekly" in snapshot:
                body += "\n" + snapshot["weekly"] + "\n"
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
    if supports_meeting and status in ("DELIVERED", "PARTIAL"):
        if [stage for stage, _ in stages] != ["CIO", "CRO", "AUDITOR", "REPORTING"]:
            raise ValueError("INVALID_MEETING")
        finish["meeting_us"] = [(stamp - stages[0][1]) // 1000 for _, stamp in stages]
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
