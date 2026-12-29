import math
import os
import stat

from .provider_contract import MAX_JSON_BYTES, parse_json
from .safe_function_calling import require

LIMITS = {"max_single_pct": 100, "max_top_three_pct": 100, "max_hhi": 1, "max_loss_twd_1pct": math.inf}


def parse_rules(raw):
    rules = parse_json(raw)
    require(type(rules) is dict and rules and set(rules) <= set(LIMITS) | {"bands_pct"}, "ALERT_FIELDS")
    for key, upper in LIMITS.items():
        if key in rules:
            value = rules[key]
            require(type(value) in (int, float) and 0 <= value <= upper, "ALERT_LIMIT")
    if "bands_pct" in rules:
        bands = rules["bands_pct"]
        require(type(bands) is dict and bands, "ALERT_BANDS")
        for ticker, band in bands.items():
            require(ticker and ticker.isprintable() and ticker == ticker.strip(), "ALERT_TICKER")
            require(type(band) is list and len(band) == 2 and all(type(x) in (int, float) for x in band)
                    and 0 <= band[0] <= band[1] <= 100, "ALERT_BAND")
    return rules


def load_rules(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                "ALERT_OWNER_ONLY")
        return parse_rules(stream.read(MAX_JSON_BYTES + 1).decode("utf-8"))


def risk_reminders(report, rules, *, on_risk=None):
    require(report.get("AUDITOR") == "REPRODUCED", "ALERT_AUDIT_REQUIRED")
    if rules is None:
        if on_risk:
            on_risk("DISABLED")
        return ["風險提醒｜未啟用。可在授權根目錄建立 <投資組合代號>.alerts.json 設定個人門檻。"]
    weights = report["CIO"]["weights"]
    risk = report["CRO"]
    alerts = []
    missing = []

    def check(label, value, limit, unit="%", *, lower=False):
        outside = value < limit if lower else value > limit
        if not outside or math.isclose(value, limit, rel_tol=1e-12):
            return
        direction = "低於下限" if lower else "高於上限"
        prefix, suffix = ("TWD ", "") if unit == "TWD" else ("", unit)
        precision = 14 if f"{value:.6g}" == f"{limit:.6g}" else 6
        alerts.append(f"{label} {prefix}{value:.{precision}g}{suffix}，{direction} {prefix}{limit:.{precision}g}{suffix}")

    if "max_top_three_pct" in rules:
        label = "前三大合計" if len(weights) >= 3 else f"全部 {len(weights)} 檔合計（前三大規則）"
        check(label, risk["top_three"] * 100, rules["max_top_three_pct"])
    if "max_hhi" in rules:
        check("集中度 HHI", risk["hhi"], rules["max_hhi"], "")
    bands = rules.get("bands_pct", {})
    for ticker in sorted(weights, key=lambda t: (-weights[t], t)):
        pct = weights[ticker] * 100
        if "max_single_pct" in rules:
            check(f"{ticker} 持倉占比", pct, rules["max_single_pct"])
        if ticker in bands:
            low, high = bands[ticker]
            check(f"{ticker} 配置", pct, low, lower=True)
            check(f"{ticker} 配置", pct, high)
        if "max_loss_twd_1pct" in rules:
            check(f"{ticker} 單檔下跌 1% 的減少額", risk["loss_twd_1pct"][ticker],
                  rules["max_loss_twd_1pct"], "TWD")
    for ticker in sorted(bands.keys() - weights.keys()):
        missing.append(f"{ticker} 未出現在本次持倉，無法核對配置區間。")
    if on_risk:
        on_risk("ALERT" if alerts else "UNVERIFIED" if missing else "NORMAL")
    if not alerts and not missing:
        return ["風險提醒｜本次未觸及已設定的個人門檻。"]
    return [f"風險提醒｜{len(alerts)} 項超出範圍，{len(missing)} 項無法核對（持倉市值不含現金）",
            *alerts, *missing]
