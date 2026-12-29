from datetime import date, timedelta
from itertools import product
import math
import re


def largest_drift(before, after):
    changes = [(ticker, after.get(ticker, 0) - before.get(ticker, 0)) for ticker in before.keys() | after.keys()]
    return min(changes, key=lambda item: (-abs(item[1]), item[0]))


def policy_check(policy, day):
    from performance_policy_monitoring import GROUPS

    active = policy.get("active_policy") or {}
    if (policy.get("version") != "v4.4" or policy.get("as_of") != day
            or policy.get("execution_permission") is not False or policy.get("formal_compliance_permission") is not False
            or policy.get("exposure_status") != "CAPTURED_RESEARCH_ONLY"
            or active.get("approved") is not True or not active.get("version_id")
            or not active.get("effective_date") or active["effective_date"] > day or len(policy["rows"]) != len(GROUPS)
            or {r["bucket"] for r in policy["rows"]} != set(GROUPS)
            or len(policy["limit_checks"]) != len(active["limits"])
            or {r["metric"] for r in policy["limit_checks"]} != set(active["limits"])):
        return None
    issues = []
    for row in policy["rows"]:
        state = row["band_status"]
        if state in ("BELOW_MIN", "ABOVE_MAX"):
            issues.append(row["bucket"] + (" 低於下限" if state == "BELOW_MIN" else " 高於上限"))
        elif state != "WITHIN_BAND":
            return None
    for check in policy["limit_checks"]:
        if check["status"] == "ABOVE_LIMIT":
            issues.append(check["metric"] + " 超限")
        elif check["status"] != "WITHIN_LIMIT":
            return None
    expected = "DEVIATION_REVIEW" if issues else "WITHIN_APPROVED_BANDS_RESEARCH_ONLY"
    if policy["status"] != expected or policy["observed_breach"] is not bool(issues):
        return None
    return f"配置政策 {active['version_id']}｜" + "、".join(dict.fromkeys(issues)) if issues else ""


def tail_check(archive, day):
    from monte_carlo_prospective import HORIZONS, MODELS, PROTOCOL, mc

    pair = archive.get("weekly_comparison") or {}
    previous = str(date.fromisoformat(day) - timedelta(days=7))
    if (archive.get("protocol") != PROTOCOL or archive.get("research_only") is not True
            or archive.get("execution_permission") is not False or archive.get("last_origin") != day
            or archive.get("status") not in ("ARCHIVED", "WEEK_ALREADY_ARCHIVED", "WAITING_FOR_FRESH_WEEK")
            or pair.get("status") != "COMPARABLE" or pair.get("current") != day
            or pair.get("previous") != previous or pair.get("version") != mc.VERSION
            or type(pair.get("weights_changed")) is not bool):
        return None
    hashes = pair["panel_sha256"]
    if len(hashes) != 2 or hashes[0] == hashes[1] or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes):
        return None
    remaining = set(product(HORIZONS, MODELS, mc.LEVELS))
    increases = []
    for row in pair["rows"]:
        key = row["horizon"], row["model"], row["level"]
        if type(key[0]) is not int or key not in remaining:
            return None
        remaining.remove(key)
        for metric in ("var", "es"):
            data = row[metric]
            a, b, delta = data["previous_pct"], data["current_pct"], data["delta_pp"]
            if (not all(type(v) in (int, float) and math.isfinite(v) for v in (a, b, delta))
                    or max(a, b) > 100 or not math.isclose(b-a, delta, abs_tol=1e-10)):
                return None
        if any(row["var"][k] > row["es"][k] + 1e-10 for k in ("previous_pct", "current_pct")):
            return None
        es = row["es"]
        if round(es["delta_pp"], 2) > 0:
            increases.append((es["delta_pp"], key, es["previous_pct"], es["current_pct"]))
    if remaining:
        return None
    if not increases:
        return ""
    delta, (weeks, model, level), a, b = max(increases)
    note = "兩期權重不同，無法單獨歸因市場。" if pair["weights_changed"] else ""
    return (f"52 週滾動預測｜{previous} → {day}，{len(increases)} 組 ES 上升。最大增幅為 "
            f"{model} {weeks} 週 {level*100:g}% 信心水準，{a:.2f}% → {b:.2f}%（+{delta:.2f} 個百分點）。{note}")


def assess(report, changes, gaps):
    missing = list(gaps)
    alerts = []
    for check, field, role, label in (
        (policy_check, "portfolio_policy_monitoring", "CIO", "有效配置政策及曝險"),
        (tail_check, "monte_carlo_prospective", "CRO", "相鄰週 52 週滾動預測或模型口徑"),
    ):
        try:
            evidence = check(report.get(field) or {}, report["nav_as_of"])
        except (TypeError, KeyError, ValueError, AttributeError, ArithmeticError):
            evidence = None
        if evidence is None:
            if (field == "portfolio_policy_monitoring" and isinstance(report.get(field), dict)
                    and report[field].get("status") == "NO_APPROVED_ALLOCATION_POLICY"):
                label = "資產配置（尚無核准政策）"
            missing.append(label)
        elif evidence:
            alerts.append(f"{role}｜{evidence}")
    if changes is None:
        missing.append("跨週比較")
    else:
        _, hhi, (ticker, drift) = changes
        if round(hhi, 6) > 0:
            alerts.append(f"CRO｜集中度 HHI 上升 {hhi:.6f}。")
        if round(drift*100, 2):
            alerts.append(f"CIO｜最大權重漂移為 {ticker}（{drift*100:+.2f} 個百分點，不含現金）。")
    status = "ALERT" if alerts else "NORMAL"
    if missing:
        status = "ALERT_UNVERIFIED" if alerts else "UNVERIFIED"
        alerts.insert(0, "研究稽核｜未能核對 " + "、".join(dict.fromkeys(missing)) + "。")
    return dict(status=status, evidence="\n".join(alerts) or "本週未見配置超限、權重漂移、集中度或滾動 ES 上升。")
