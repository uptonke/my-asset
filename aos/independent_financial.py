"""Pinned TWD custody and flow evidence for the offline financial auditor."""
from dataclasses import dataclass, replace
from datetime import date, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean, stdev

from .dual_benchmark import CASES, NAV, _context
from .provider_contract import ContractError, parse_json
from .safe_function_calling import exact, instant, require

PANEL_PIN = "609459604a6b968fde25cd8e12f23de525088d00964b075cf6c01287ff80cbbb"
REQUIRED = (NAV, ("analyze_performance", "RET_DIETZ"), ("estimate_risk", "EFF_VOL"),
            ("analyze_performance", "EFF_SHARPE"))
WEEKS = 52


@dataclass(frozen=True)
class FinancialPanel:
    raw: bytes
    expected_sha256: str


def financial_panel():
    path = Path(__file__).resolve().parents[1] / "fixtures/aos_financial/weekly.json"
    try:
        return FinancialPanel(path.read_bytes(), PANEL_PIN)
    except OSError:
        raise ContractError("FINANCIAL_PANEL_UNAVAILABLE") from None


def financial_context(overrides=None):
    """Synthetic primary claims, independently specified from the weekly file."""
    context = _context(CASES[0])
    data = json.loads(context.raw_manifest)
    for metric, value, unit in (("RET_DIETZ", 10.04, "%"), ("EFF_VOL", 10, "%"), ("EFF_SHARPE", 1, "")):
        data["registry"][metric] = dict(id=metric, value=value, unit=unit)
        data["provenance"][metric] = dict(
            as_of=context.anchor_date, generated_at="2026-12-06T00:00:00Z",
            source_version="CRO_SERVER_V183_RECOMPUTED", source_sha256="c" * 64,
            sample_start="2025-12-06", sample_end=context.anchor_date, sample_weeks=WEEKS,
            statistical_n=WEEKS)
        data["available_at"][metric] = "2026-12-06T01:00:00Z"
    for metric, value in (overrides or {}).items():
        data["registry"][metric]["value"] = value
    raw = json.dumps(data, separators=(",", ":"))
    return replace(context, raw_manifest=raw, expected_sha256=sha256(raw.encode()).hexdigest())


def _number(value):
    return type(value) in (int, float) and abs(value) <= 2**53 - 1


def _unique(rows, fields):
    require(type(rows) is list, "FINANCIAL_ROWS")
    seen = set()
    for row in rows:
        require(exact(row, fields) and type(row["id"]) is str and row["id"].strip()
                and row["id"] not in seen, "FINANCIAL_ID")
        seen.add(row["id"])


def _nav(data):
    holdings = data["positions"]
    _unique(holdings, "id quantity price")
    require(_number(data["cash"]) and data["cash"] >= 0, "FINANCIAL_CASH")
    amounts = [data["cash"]]
    for item in holdings:
        require(item["id"] != "__TWD_CASH__" and all(
            _number(item[k]) and item[k] > 0 for k in ("quantity", "price")), "FINANCIAL_POSITION")
        amounts.append(item["quantity"] * item["price"])
    nav = math.fsum(amounts)
    require(_number(nav) and nav > 0, "FINANCIAL_NAV")
    return nav


def _weekly_returns(data, anchor, nav):
    history = data["history"]
    first = anchor - timedelta(weeks=WEEKS)
    require(type(history) is list and len(history) == WEEKS + 1, "FINANCIAL_SAMPLE")
    for i, row in enumerate(history):
        require(type(row) is list and len(row) == 2 and row[0] == (first + timedelta(weeks=i)).isoformat()
                and _number(row[1]) and row[1] > 0, "FINANCIAL_WEEK")
    require(abs(history[-1][1] - nav) <= 0.01, "FINANCIAL_NAV_RECONCILIATION")
    flows = data["flows"]
    _unique(flows, "id date type amount")
    weekly = [[] for _ in range(WEEKS)]
    for flow in flows:
        try:
            day = date.fromisoformat(flow["date"])
        except (TypeError, ValueError):
            raise ContractError("FINANCIAL_FLOW_DATE") from None
        require(first < day <= anchor and day.isoformat() == flow["date"], "FINANCIAL_FLOW_DATE")
        amount = flow["amount"]
        require(_number(amount) and ((flow["type"] == "deposit" and amount >= 0)
                or (flow["type"] == "withdraw" and amount <= 0)), "FINANCIAL_FLOW_SIGN")
        # Intervals are (start, end]. A Saturday flow has zero remaining days.
        index, offset = divmod((day - first).days - 1, 7)
        weekly[index].append((amount, (6 - offset) / 7))
    returns = []
    for i, items in enumerate(weekly):
        opening, closing = history[i][1], history[i + 1][1]
        capital = opening + math.fsum(amount * weight for amount, weight in items)
        require(capital > 0, "FINANCIAL_CAPITAL")
        rate = (closing - opening - math.fsum(amount for amount, _ in items)) / capital
        require(math.isfinite(rate) and rate > -1, "FINANCIAL_RETURN")
        returns.append(rate)
    return returns


def recompute_financial(panel, context):
    require(type(panel) is FinancialPanel and type(panel.raw) is bytes
            and sha256(panel.raw).hexdigest() == panel.expected_sha256
            and panel.expected_sha256 != context.expected_sha256, "FINANCIAL_PANEL_DIGEST")
    try:
        data = parse_json(panel.raw.decode("utf-8"))
        anchor = date.fromisoformat(context.anchor_date)
    except (UnicodeError, ValueError):
        raise ContractError("FINANCIAL_PANEL_FORMAT") from None
    require(exact(data, "version mode owner_scope currency source_id available_at rf_pct positions cash history flows")
            and data["version"] == "AOS_TWD_WEEKLY_V1" and data["mode"] == "SYNTHETIC_ONLY"
            and data["source_id"] == "fixture-custody-weekly" and data["currency"] == "TWD"
            and data["owner_scope"] == context.expected_owner_scope and anchor.weekday() == 5,
            "FINANCIAL_PANEL_SCOPE")
    available = instant(data["available_at"])
    require(anchor <= available.date() and available <= instant(context.decision_at), "FINANCIAL_PANEL_TIME")
    # The synthetic primary report fixes a zero annual risk-free rate.
    require(_number(data["rf_pct"]) and data["rf_pct"] == 0, "FINANCIAL_RF_MISMATCH")
    nav = _nav(data)
    rates = _weekly_returns(data, anchor, nav)
    sd = stdev(rates)
    try:
        annual = math.expm1(math.fsum(math.log1p(r) for r in rates) * 365.25 / (7 * WEEKS))
    except OverflowError:
        raise ContractError("FINANCIAL_RETURN") from None
    require(math.isfinite(annual * 100), "FINANCIAL_RETURN")
    return {"PORT_NAV": nav, "RET_DIETZ": round(annual * 100, 2),
            "EFF_VOL": sd * math.sqrt(52) * 100,
            "EFF_SHARPE": fmean(rates) / sd * math.sqrt(52) if sd else None}
