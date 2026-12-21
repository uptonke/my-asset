"""Independent annual tracking error from pinned synthetic weekly return pairs."""
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from math import isclose, sqrt
from pathlib import Path
from statistics import stdev

from .provider_contract import ContractError, parse_json
from .safe_function_calling import exact, instant, require

PINS = {
    "standard": "00fdbca6215143b2bda618a3191f5745ec3bcdeecccaec83ac7f25f2f48ee713",
    "flat": "55bd7041da61cf7903ebe439717be8f7296ec9966da52581995953ea2e7c8c96",
}


@dataclass(frozen=True)
class WeeklyPanel:
    raw: bytes
    expected_sha256: str


def fixture_panel(*, flat=False):
    name = "flat" if flat else "standard"
    path = Path(__file__).resolve().parents[1] / "fixtures/aos_independent_te" / (name + ".json")
    try:
        return WeeklyPanel(path.read_bytes(), PINS[name])
    except OSError:
        raise ContractError("TE_PANEL_UNAVAILABLE") from None


def recompute(panel, context, risk):
    """Match the v4.3 approved full weekly sample, requiring consecutive Saturdays."""
    require(type(panel) is WeeklyPanel and type(panel.raw) is bytes
            and sha256(panel.raw).hexdigest() == panel.expected_sha256, "TE_PANEL_DIGEST")
    try:
        data = parse_json(panel.raw.decode("utf-8"))
    except UnicodeError:
        raise ContractError("TE_PANEL_ENCODING") from None
    require(exact(data, "version mode owner_scope source_id basis available_at fields rows")
            and data["version"] == "AOS_WEEKLY_RETURNS_V1" and data["mode"] == "SYNTHETIC_ONLY"
            and data["owner_scope"] == context.expected_owner_scope
            and data["source_id"] == "fixture-weekly-pairs"
            and data["fields"] == ["week_end", "portfolio_return_pct", "benchmark_return_pct"],
            "TE_PANEL_SCOPE")
    source = risk["source"]
    require(risk["id"] == "RISK_APPROVED_TE" and risk["unit"] == "%"
            and risk["basis"] == data["basis"] == "APPROVED_ACTIVE_RISK_FULL"
            and source["source_version"] == "ACTIVE_RISK_V43_APPROVED_FULL"
            and source["as_of"] == context.anchor_date
            and panel.expected_sha256 not in (context.expected_sha256, source["source_sha256"]),
            "TE_PANEL_BINDING")
    anchor = date.fromisoformat(context.anchor_date)
    available = instant(data["available_at"])
    require(anchor.weekday() == 5 and anchor <= available.date()
            and available <= instant(context.decision_at), "TE_PANEL_AVAILABILITY")
    rows = data["rows"]
    require(type(rows) is list and type(source["statistical_n"]) is int
            and len(rows) == source["statistical_n"] >= 26, "TE_PANEL_SAMPLE")
    first = anchor - timedelta(weeks=len(rows) - 1)
    require(source["sample_start"] in (None, (first - timedelta(weeks=1)).isoformat())
            and source["sample_end"] in (None, context.anchor_date), "TE_PANEL_SAMPLE")
    active = []
    for i, row in enumerate(rows):
        require(type(row) is list and len(row) == 3
                and row[0] == (first + timedelta(weeks=i)).isoformat()
                and all(type(v) in (int, float) and v > -100 for v in row[1:]), "TE_PANEL_WEEK")
        active.append(row[1] - row[2])
    return stdev(active) * sqrt(52)


def check_tracking_error(panel, context, risk):
    observed = recompute(panel, context, risk)
    require(isclose(observed, risk["value"], rel_tol=0, abs_tol=1e-9), "INDEPENDENT_TE_CONFLICT")
    return {"method": "WEEKLY_ACTIVE_SD_DDOF1_X_SQRT52", "panel_sha256": panel.expected_sha256,
            "sample_count": risk["source"]["statistical_n"], "status": "MATCHED"}
