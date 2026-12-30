"""Task routing and audited decisions for synthetic AOS research."""
import argparse
from dataclasses import asdict, dataclass
import json
import math

from .dual_benchmark import CASES, NAV, RISK, _context, benchmark_role
from .dual_research_agent import cio_close, cio_holdings, cro_close, cro_holdings, run_dual_research
from .independent_financial import financial_context
from .independent_te import check_tracking_error, fixture_panel
from .provider_contract import ContractError
from .research_auditor import (COMPLETE, FINANCIAL_ASSIGNMENTS, FINANCIAL_MISSION, audit,
                               audit_close, audit_financial, audit_holdings, _check_role, financial_policy, financial_role)
from .safe_function_calling import (CALL_TIMEOUT_MS, Policy, ReplayContext,
                                    check_resources, digest, require)
from .single_research_agent import run_research

TASKS = {"nav": ("CIO",), "risk": ("CRO",), "joint": ("CIO", "CRO"),
         "screen": ("CIO", "CRO"), "financial": ("CIO", "CRO")}
METRICS = {"CIO": NAV, "CRO": RISK}


@dataclass(frozen=True)
class Criteria:
    """Caller-defined synthetic research criteria, in TWD and percentage points."""
    min_nav_twd: float
    max_tracking_error_pct: float


def task_budget(task, context):
    require(type(task) is str and task in TASKS and type(context) is ReplayContext, "TASK_SCOPE")
    if task == "financial":
        return financial_policy(context, rounds=2)
    tools = tuple(METRICS[name][0] for name in TASKS[task])
    calls = 2 * len(tools)  # one primary query and one audit replay per role
    return Policy(tools, calls, calls, calls * CALL_TIMEOUT_MS, calls * context.manifest_bytes)


def _reserve(task, context, budget, criteria):
    needed = task_budget(task, context)
    require(type(budget) is Policy and set(needed.approved_names) <= set(budget.approved_names),
            "TASK_TOOL_SCOPE")
    if task == "screen":
        require(type(criteria) is Criteria and all(
            type(value) in (int, float) and 0 <= value <= 2**53 - 1 and math.isfinite(value)
            for value in (criteria.min_nav_twd, criteria.max_tracking_error_pct)), "TASK_CRITERIA")
    else:
        require(criteria is None, "TASK_CRITERIA")
    reserved = dict(calls=needed.max_calls, rows=needed.max_rows,
                    worker_ms_reserved=needed.max_worker_ms,
                    manifest_bytes_reserved=needed.max_manifest_bytes_total, provider_usd_micros=0)
    check_resources(reserved, budget)
    return reserved


def _single(name, context, replay, panel):
    report = run_research(f"fixture-benchmark-{name.lower()}", context=context,
                          policy=replay.policy, required_evidence=replay.required_evidence,
                          provider=replay.provider, captures=(replay.capture,),
                          expected_capture_sha256=(replay.capture_sha256,))
    if report["status"] != COMPLETE:
        return report, {"status": "ABSTENTION_RECORDED", "replay_receipts": {}}
    try:
        receipt = _check_role(name, report, context)
        review = {"status": "REPRODUCED", "replay_receipts": {name: receipt}}
        if panel is not None:
            review["independent_te"] = check_tracking_error(panel, context, report["evidence"][0]["row"])
    except ContractError as error:
        return report, {"status": "BLOCKED", "reason": str(error), "replay_receipts": {}}
    return report, review


def _screen(rows, criteria):
    opinions = {
        "CIO": {"criterion": "NAV_AT_LEAST_TWD", "met": rows["CIO"]["value"] >= criteria.min_nav_twd},
        "CRO": {"criterion": "TE_AT_MOST_PCT", "met": rows["CRO"]["value"] <= criteria.max_tracking_error_pct},
    }
    if opinions["CIO"]["met"] != opinions["CRO"]["met"]:
        return "NEEDS_REVIEW", "OPINION_CONFLICT", opinions
    if not opinions["CIO"]["met"]:
        return "CRITERIA_UNMET", "BOTH_CRITERIA_UNMET", opinions
    return "COMPLETE", None, opinions


def coordinate(task, *, context, budget, criteria=None, invalid_plan=False, panel=None):
    """Reserve the entire workflow up front and release only fully replayed findings."""
    reserved = _reserve(task, context, budget, criteria)
    names = TASKS[task]
    require(type(invalid_plan) is bool and (not invalid_plan or "CRO" in names), "TASK_PLAN")
    require(panel is None or "CRO" in names, "TE_TASK_SCOPE")
    if len(names) == 2:
        if task == "financial":
            report = run_dual_research(FINANCIAL_MISSION, context=context, budget=budget,
                                       cio=financial_role("CIO", context),
                                       cro=financial_role("CRO", context, invalid_plan))
            review = audit_financial(context, panel, submission=report)
        else:
            report = run_dual_research("fixture-benchmark", context=context, budget=budget,
                                       cio=benchmark_role("CIO", context),
                                       cro=benchmark_role("CRO", context, invalid_plan))
            review = audit(report, context=context, expected_sha256=report["report_sha256"], panel=panel)
        roles = report["roles"]
    else:
        name = names[0]
        report, review = _single(name, context, benchmark_role(name, context, invalid_plan), panel)
        roles = {name: report}

    assignments = {name: METRICS[name][1] for name in names}
    if task == "financial":
        assignments = {name: [metric for _, metric in FINANCIAL_ASSIGNMENTS[name]] for name in names}
    result = dict(version="AOS_ORCHESTRATOR_V1", mode="SYNTHETIC_ONLY", task=task,
                  manifest_sha256=context.expected_sha256, anchor_date=context.anchor_date,
                  decision_at=context.decision_at, criteria=asdict(criteria) if criteria else None,
                  assignments=assignments,
                  role_status={name: {"status": role["status"], "reason": role["reason"]}
                               for name, role in roles.items()},
                  reserved_limits=reserved, research_sha256=report["report_sha256"],
                  audit=review, findings={}, opinions={}, research_only=True, source_verified=False,
                  actual_provider_calls=0, actual_provider_spend_usd_micros=0,
                  execution_permission=False, ledger_write_permission=False,
                  formal_inference_permission=False, model_promotion_enabled=False)
    if report["reason"] == "SHARED_EVIDENCE_CONFLICT":
        result.update(status="BLOCKED", reason="SHARED_EVIDENCE_CONFLICT")
    elif review["status"] == "BLOCKED":
        result.update(status="BLOCKED", reason=review["reason"])
    elif report["status"] != COMPLETE:
        result.update(status="ABSTAIN", reason=report["reason"])
    elif task == "financial":
        items = [item for name in names for item in roles[name]["evidence"]]
        rows = {item["row"]["id"]: item["row"] for item in items}
        if (review["status"] == "MATCHED" and review.get("target_sha256") == report["report_sha256"]
                and review.get("receipt_sha256") == [item["receipt_sha256"] for item in items]
                and review.get("verified") == {key: row["value"] for key, row in rows.items()}):
            result.update(status="COMPLETE", reason=None, findings=rows)
        else:
            result.update(status="BLOCKED", reason="AUDIT_INCOMPLETE", audit={"status": "BLOCKED"})
    elif (review["status"] != "REPRODUCED"
          or review.get("replay_receipts") != {
              name: roles[name]["evidence"][0]["receipt_sha256"] for name in names
          }):
        result.update(status="BLOCKED", reason="AUDIT_INCOMPLETE")
    else:
        rows = {name: role["evidence"][0]["row"] for name, role in roles.items()}
        result.update(status="COMPLETE", reason=None)
        if criteria:
            result["status"], result["reason"], result["opinions"] = _screen(rows, criteria)
        if result["status"] == "COMPLETE":
            result["findings"] = rows
    result["report_sha256"] = digest(result)
    return result


def coordinate_holdings(rows, *, progress=None):
    require(type(rows) is list and rows, "NO_POSITIONS")
    seen = set()
    for row in rows:
        require(type(row) is dict and set(row) == {"ticker", "currency", "shares", "market_value_twd"},
                "POSITION_SCHEMA")
        ticker = row["ticker"]
        require(type(ticker) is str and ticker.strip() and ticker.isprintable() and ticker not in seen
                and row["currency"] in ("TWD", "USD"), "POSITION_IDENTITY")
        seen.add(ticker)
        for value in (row["market_value_twd"], row["shares"]):
            require(type(value) in (float, int) and 0 < value < math.inf, "POSITION_VALUE")
    return _coordinate_team(rows, cio_holdings, cro_holdings, audit_holdings, progress)


def chair_summary(result, consensus, distinction, pending, risk):
    require(result["AUDITOR"] == "REPRODUCED", "CHAIR_UNVERIFIED")
    lines = ["主席摘要（規則彙整）", "共識｜" + consensus, "分歧｜未發現計算分歧。" + distinction]
    if risk is not None:
        lines.append("風險提醒｜" + {
            "ALERT": "已觸及個人門檻，請核對提醒明細。",
            "NORMAL": "未觸及已設定門檻。",
            "DISABLED": "提醒未啟用，未評估個人門檻。",
            "UNVERIFIED": "提醒無法核對，請確認持倉與規則。",
        }[risk])
    return [*lines, "待確認｜" + pending, ""]


def question_holdings(rows, result):
    from decimal import Decimal

    cio, cro = result["CIO"], result["CRO"]
    lead = cro["largest"]
    by_name = {r["ticker"]: Decimal(str(r["market_value_twd"])) for r in rows}
    total = sum(by_name.values())
    single = by_name[lead] / 5
    joint = total / 5
    require(result["AUDITOR"] == "REPRODUCED" and by_name[lead] == max(by_name.values())
            and set(cro["loss_twd_1pct"]) == set(by_name)
            and abs(Decimal(str(cio["total_twd"])) / 5 - joint) < Decimal("0.005")
            and all(abs(Decimal(str(cro["loss_twd_1pct"][k])) * 20 - v / 5) < Decimal("0.005")
                    for k, v in by_name.items()), "STRESS_UNVERIFIED")
    return "\n".join([
        "交叉質詢｜固定匯率與數量，不含現金",
        f"CIO 問 CRO｜若只看 {lead}，能涵蓋全部持倉同步下跌的損失嗎？",
        f"CRO｜{lead} 單獨下跌 20% 將減少 TWD {single:,.2f}。全部持倉同步下跌 20% 將減少 TWD {joint:,.2f}。",
        "CRO 問 CIO｜兩者差額來自哪裡？",
        f"CIO｜其餘持倉合計貢獻 TWD {joint - single:,.2f} 的情境損失。",
        "研究稽核｜以逐檔市值核對總額及單檔敏感度。此假設涵蓋全部持倉，不能推論美股指數下跌的影響。",
    ])


def question_close(rows, result):
    cio, cro = result["CIO"], result["CRO"]
    gains = sum(max(0, amount) for amount in cio["pnl"].values())
    require(result["AUDITOR"] == "REPRODUCED" and gains + cro["loss"] == cio["total"]
            and audit_close(rows, cio, cro) == "REPRODUCED", "CONTRIBUTION_UNVERIFIED")
    return "\n".join([
        "交叉質詢｜兩個交易日的台股損益",
        "CRO 問 CIO｜淨額是否掩蓋個別虧損？",
        ("CIO｜有正負貢獻互相抵銷。" if gains and cro["loss"] else
         "CIO｜本期沒有正負貢獻互抵。"),
        f"CIO｜正貢獻 TWD {gains:+.2f}，負貢獻 TWD {cro['loss']:+.2f}，淨額 TWD {cio['total']:+.2f}。",
        "CIO 問 CRO｜能把收盤壓力情境加進當日損益嗎？",
        f"CRO｜不能。TWD {cro['shock']:.2f} 是收盤後再跌 1% 的假設損失。",
        "研究稽核｜從期初部位、成交現金流與收盤價重算，正負貢獻相抵後與淨額一致。",
    ])


def coordinate_close(rows, *, progress=None):
    require(rows, "NO_TW_POSITIONS")
    return _coordinate_team(rows, cio_close, cro_close, audit_close, progress)


def _coordinate_team(rows, research, risk, audit_team, progress):
    if progress is not None:
        progress("CIO")
    cio = research(rows)
    if progress is not None:
        progress("CRO")
    cro = risk(rows)
    if progress is not None:
        progress("AUDITOR")
    audit_result = audit_team(rows, cio, cro)
    require(audit_result == "REPRODUCED", "HOLDINGS_UNVERIFIED")
    if progress is not None:
        progress("REPORTING")
    return {"CIO": cio, "CRO": cro, "AUDITOR": audit_result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--case", choices=[case.name for case in CASES], default="complete")
    parser.add_argument("--min-nav-twd", type=float)
    parser.add_argument("--max-tracking-error-pct", type=float)
    parser.add_argument("--independent-te", action="store_true")
    args = parser.parse_args()
    case = next(case for case in CASES if case.name == args.case)
    if args.task == "financial" and (args.case != "complete" or args.independent_te):
        parser.error("financial uses its own 52-week case and mandatory independent panel")
    context = financial_context() if args.task == "financial" else _context(case)
    criteria = None
    if args.min_nav_twd is not None or args.max_tracking_error_pct is not None:
        criteria = Criteria(args.min_nav_twd, args.max_tracking_error_pct)
    try:
        result = coordinate(args.task, context=context, budget=task_budget(args.task, context),
                            criteria=criteria, invalid_plan=case.invalid_plan,
                            panel=fixture_panel(flat=case.name == "zero_risk") if args.independent_te else None)
    except ContractError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
