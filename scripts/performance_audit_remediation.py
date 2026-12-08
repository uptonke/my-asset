"""Evidence and retest criteria for the private AUDT v4.7 report."""

from performance_quality_gate import LIMITS, interval_quality

VERSION = "v4.7"
AUTOMATED_MODE = "automated_completed_daily_marks"


def _summary_rows(rows, fields):
    return [{key: row.get(key) for key in fields} for row in rows]


def _pnl_evidence(window, audited, localization):
    start, end = audited.get("start"), audited.get("end")
    periods = [
        row for row in localization.get("periods", [])
        if start and end and start <= row["start"] and row["end"] <= end
        and row["status"] != "RECONSTRUCTED"
    ]
    periods.sort(key=lambda row: abs(row.get("residual_twd") or 0), reverse=True)
    return {
        **audited,
        "direct_vs_adjacent": localization.get("windows", {}).get(window),
        "affected_interval_count": len(periods),
        "affected_interval_statuses": sorted({row["status"] for row in periods}),
        "largest_affected_intervals": _summary_rows(
            periods[:5], ("start", "end", "status", "residual_twd", "endpoint_bridge_error_twd", "missing")
        ),
    }


def _benchmark_evidence(nav, audited, report, limits):
    dates = sorted(nav)
    effective = audited.get("effective_date")
    eligible = {(row["start"], row["end"]) for row in report.get("periods", [])}
    skipped = {(row["start"], row["end"]): row for row in report.get("skipped", [])}
    gaps = []
    for a, b in zip(dates, dates[1:]):
        start, end = str(a.date()), str(b.date())
        if (effective and start < effective) or (start, end) in eligible:
            continue
        item = skipped.get((start, end), {})
        gaps.append({"start": start, "end": end, "reason": item.get("reason"),
                     "issues": (item.get("diagnostics") or {}).get("issues", [])})
    screened = [interval_quality(row, nav, limits) for row in report.get("periods", [])]
    return {
        **audited,
        "source_reason": report.get("reason"),
        "in_scope_gaps": gaps,
        "quality_review": [row for row in screened if row["status"] != "RESEARCH_SCREEN_PASS"],
    }


def build_remediation(nav, audit, reconciliation, pit, price, adjusted, alignment, gate):
    """Resolve checks from observed evidence. Missing scope never implies a pass."""
    cases = []
    verified = []
    latest = str(max(nav).date())

    def record(scope, priority, route, action, retest, evidence, *, start=None, end=None):
        cases.append(dict(scope=scope, priority=priority, route=route, action=action,
                          retest=retest, evidence=evidence, start=start, end=end))

    def verify(scope, retest, evidence, *, start=None, end=None):
        verified.append(dict(scope=scope, retest=retest, evidence=evidence, start=start, end=end))

    if audit.get("status") == "UNAVAILABLE":
        record("AUDIT", "P0", "CODE", "修復稽核生成失敗。", "完整生成私人稽核報告。", {"status": "UNAVAILABLE"})
    else:
        ledger = audit["ledger"]
        if ledger["unknown_types"] or ledger["quarantined_tickers"]:
            record("LEDGER", "P0", "SOURCE", "對照原始流水帳與券商憑證，核對交易類型、庫存與企業行動。",
                   "原交易類型可辨識，且相關標的通過庫存核對。", ledger)

    continuity = reconciliation.get("capture_continuity", {})
    snapshots = pit.get("snapshots", [])
    defects = [row for row in snapshots if row["status"] == "INVALID" or row.get("fallback_count")]
    # Capture continuity reports expected Saturdays only after the first valid
    # automated capture. Earlier legacy observations are kept as recorded.
    defect_dates = {row["date"] for row in defects}
    defects.extend(
        row for row in continuity.get("expected_saturdays", [])
        if row["status"] != "VALID_AUTOMATED" and row["date"] not in defect_dates
    )
    for row in defects:
        record("CAPTURE", "P0", "SOURCE", "按日期查擷取紀錄與原始 NAV，核對流水帳指紋、報價及現金。",
               "同日期原始快照通過擷取驗證，且沒有成本替代報價。", row, end=row["date"])

    pairs = pit.get("adjacent_pairs", [])
    current_pair = next((row for row in pairs if row.get("end") == latest), None)
    pair_fields = ("start", "end", "status", "identity_error_twd", "cash_bridge_twd", "rounding_bridge_twd")
    for row in pairs:
        if row["status"] == "OK":
            continue
        arithmetic = row["status"] == "FAILED"
        record("CAPTURE_PAIR", "P0", "CODE" if arithmetic else "SOURCE",
               "重算相鄰快照損益恆等式。" if arithmetic else "逐項核對兩端現金及捨入差額。",
               "同一對快照的損益恆等式、現金橋接及捨入橋接均通過。",
               _summary_rows([row], pair_fields)[0], start=row["start"], end=row["end"])
    # v4.1.4 already defines the <=7 day continuity requirement.
    latest_segment = continuity.get("latest_segment") or {}
    if current_pair and current_pair["status"] == "OK" and latest_segment.get("end") == latest and latest_segment.get("pairs"):
        verify("CAPTURE_PAIR", "最新 NAV 有相鄰有效自動快照，且橋接核對通過。",
               _summary_rows([current_pair], pair_fields)[0], start=current_pair["start"], end=latest)
    elif current_pair is None or current_pair["status"] == "OK":
        if continuity.get("status") in (None, "UNAVAILABLE"):
            record("CAPTURE_PAIR", "P0", "CODE", "檢查快照連續性診斷是否成功生成。",
                   "以最新 NAV 重新產出完整配對診斷。", {"status": continuity.get("status")}, end=latest)
        else:
            record("CAPTURE_PAIR", "P1", "SAMPLE", "等待連續自動快照，並確認兩次擷取相隔不超過七天。",
                   "最新 NAV 與前一期的有效自動快照配對及橋接通過。",
                   {"latest_valid": continuity.get("latest_valid"), "latest_segment": latest_segment}, end=latest)

    localization = reconciliation.get("residual_localization") or {}
    for window, audited in audit.get("windows", {}).items():
        start, end = audited.get("start"), audited.get("end")
        evidence = {"window": window, **_pnl_evidence(window, audited, localization)}
        retest = "同起訖日重跑損益、Dietz 及分期橋接，區間來源完整且各期未解釋差額在既有門檻內。"
        reasons = set(audited.get("reasons", []))
        bridge = evidence["direct_vs_adjacent"] or {}
        interval_statuses = set(evidence["affected_interval_statuses"])
        code_reasons = {"AUDIT_WINDOW_UNAVAILABLE", "PNL_CHECK_UNAVAILABLE"}
        code_issue = (audited["status"] in ("FAIL", "UNAVAILABLE") or bool(reasons & code_reasons)
                      or bool(interval_statuses & {"IDENTITY_FAIL", "UNAVAILABLE"})
                      or bridge.get("status") == "NONADDITIVE_RECONSTRUCTION"
                      or localization.get("status") in (None, "UNAVAILABLE"))
        source_issue = (bool(reasons - code_reasons) or bool(interval_statuses & {"PARTIAL", "REVIEW_REQUIRED"})
                        or (bridge.get("status") == "INCOMPLETE" and not code_issue))
        if code_issue:
            record("PNL", "P0", "CODE", "逐項重算失敗或缺失的檢查，並核對直接重建與分期橋接。",
                   retest, evidence, start=start, end=end)
        if source_issue:
            record("PNL", "P0", "SOURCE", "從差額最大的相鄰期間追查 NAV、成交流水、分割、基金淨值及 FX。",
                   retest, evidence, start=start, end=end)
        if not code_issue and not source_issue and audited["status"] == "ARITHMETIC_PASS" and bridge.get("status") == "RECONCILED":
            verify("PNL", retest, evidence, start=start, end=end)

    limits = gate.get("limits") or LIMITS
    for scope, report in (("PRICE_BENCHMARK", price), ("ADJUSTED_BENCHMARK", adjusted)):
        audited = audit.get("modules", {}).get(scope.lower())
        if not audited:
            continue
        evidence = _benchmark_evidence(nav, audited, report, limits)
        if scope == "ADJUSTED_BENCHMARK":
            evidence["source_audit"] = alignment.get("source_audit", [])
            evidence["closure_audit"] = alignment.get("closure_audit", [])
        reasons = set(audited.get("reasons", []))
        if audited["status"] in ("FAIL", "UNAVAILABLE"):
            record(scope, "P0", "CODE", "核對區間唯一性、政策適用日期與主動報酬恆等式。",
                   "相同基準與適用期內，重跑後無恆等式失敗、越界或重複區間。", evidence)
        if reasons & {"NO_BENCHMARK_INTERVALS", "IN_SCOPE_COVERAGE_GAPS", "QUALITY_REVIEW_INTERVALS"}:
            record(scope, "P0", "SOURCE", "依缺失日期追查該基準的報價、匯率或 NAV 橋接初篩問題。",
                   "相同口徑補齊適用區間，每個區間通過原品質檢查。", evidence)
        if "BENCHMARK_NOT_APPROVED" in reasons:
            record(scope, "P0", "POLICY",
                   "價格基準保留作研究參照，正式政策核對使用另列的調整價基準。" if scope == "PRICE_BENCHMARK"
                   else "如需正式基準，經既有政策流程核對權重、代理標的與生效日。",
                   "另查調整價政策基準是否有有效政策及已生效樣本。", evidence)
        if "WAITING_POLICY_EFFECTIVE_HISTORY" in reasons:
            record(scope, "P0", "SAMPLE", "等待生效日後的相鄰 NAV。",
                   "基準生效範圍內至少有一個可核對的區間。", evidence)
        if audited["status"] == "ARITHMETIC_PASS" and audited["eligible_intervals"] > 0:
            verify(scope, "同一基準適用區間覆蓋完整，且恆等式與品質初篩通過。", evidence)

    for scope, waiting, upstream_action, upstream_retest in (
        ("FACTOR", "INSUFFICIENT_SAMPLE", "補齊因子與 FX 的適用日期，核對回歸矩陣秩。", "因子覆蓋、更新時效與連結恆等式通過。"),
        ("RISK", "RISK_52_WEEK_SAMPLE_UNAVAILABLE", "核對持倉估值、有效快照與 ETF 穿透來源。", "有效曝險可核對且底層權重可解釋。"),
    ):
        row = audit.get("modules", {}).get(scope.lower())
        if not row:
            continue
        status, reasons = row["status"], set(row.get("reasons", []))
        if status == "ARITHMETIC_PASS":
            verify(scope, upstream_retest, row)
            continue
        priority = "P0" if status == "FAIL" else "P1"
        code_reasons = {scope + "_CHECK_UNAVAILABLE", "AUDIT_MODULE_UNAVAILABLE"}
        if status in ("FAIL", "UNAVAILABLE") or reasons & code_reasons:
            record(scope, priority, "CODE", "重跑不可用或失敗的稽核檢查。", upstream_retest, row)
        sample = row.get("source_status") == waiting or waiting in reasons
        if sample:
            record(scope, "P1", "SAMPLE", "累積合格觀測至既有 52 期門檻。",
                   "有至少 52 筆合格因子期間或 52 週風險觀測（依模組）。", row)
        source_reasons = reasons - code_reasons - {waiting}
        if scope == "FACTOR" and sample:
            source_reasons.discard("FACTOR_UNAVAILABLE_OR_INSUFFICIENT")
        if source_reasons:
            record(scope, priority, "SOURCE", upstream_action, upstream_retest, row)

    record("INDEPENDENT_PROVENANCE", "P0", "SOURCE",
           "取得券商對帳、獨立現金餘額與具精確時間戳的報價證據。",
           "逐筆複驗與原始憑證一致後，由獨立對帳程序另行確認。",
           {"cash": False, "exact_quote_timestamps": False, "broker_statement": False})

    cases.sort(key=lambda row: row["priority"])
    return {"version": VERSION, "status": "REVIEW_REQUIRED", "nav_as_of": latest,
            "execution_permission": False, "formal_attribution_permission": False,
            "open_by_priority": {key: sum(row["priority"] == key for row in cases) for key in ("P0", "P1")},
            "cases": cases, "verified_checks": verified}
