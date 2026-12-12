"""Read-only 52-week CRO actual NAV anchor audit; never promotes reconstructed data."""
from datetime import date, timedelta

VERSION = "CRO_NAV_SAMPLE_AUDIT_V193"
WINDOW = 52
OK = "RECORDED_AUTOMATED_RECONCILED"
REASONS = {OK, "NAV_MISSING", "NAV_DUPLICATE",
           "ANCHOR_CAPTURE_MISSING_OR_UNSUPPORTED", "ANCHOR_NOT_AUTOMATED",
           "ANCHOR_NEGATIVE_CASH", "ANCHOR_LEDGER_OR_MARK_RECONCILIATION_FAILED",
           "ANCHOR_UNVERIFIED"}

def canonical(audit, nav_date, verified_weeks):
    """Recompute every summary from bounded anchor codes; reject invalid receipts."""
    if not isinstance(audit, dict) or audit.get("version") != VERSION or audit.get("nav_date") != nav_date:
        return None
    try:
        end = date.fromisoformat(nav_date)
    except (TypeError, ValueError):
        return None
    if end.weekday() != 5 or end.isoformat() != nav_date:
        return None
    if type(verified_weeks) is not int or not 1 <= verified_weeks <= WINDOW:
        return None
    rows = audit.get("anchors")
    if not isinstance(rows, list) or len(rows) != WINDOW + 1:
        return None
    for i, item in enumerate(rows):
        if (not isinstance(item, list) or len(item) != 2 or
            item[0] != str(end - timedelta(weeks=i)) or
            not isinstance(item[1], str) or item[1] not in REASONS):
            return None
    codes = [r[1] for r in rows]
    first = next((i for i, code in enumerate(codes) if code != OK), len(codes))
    if first != verified_weeks + 1:
        return None
    if type(audit.get("risk_weeks")) is not int or audit["risk_weeks"] != verified_weeks:
        return None
    for field in ("psr_weeks", "alpha_weeks"):
        n = audit.get(field)
        if n is not None and (type(n) is not int or n != verified_weeks):
            return None
    counts = {"certified_anchors": codes.count(OK), "missing_anchors": codes.count("NAV_MISSING"),
              "duplicate_anchors": codes.count("NAV_DUPLICATE"),
              "recorded_uncertified_anchors": sum(c not in {OK, "NAV_MISSING", "NAV_DUPLICATE"} for c in codes),
              "unused_certified_endpoint_pairs": sum(codes[i] == codes[i-1] == OK
                 for i in range(verified_weeks+1, len(codes)))}
    return {"version": VERSION, "nav_date": nav_date, "anchors": rows,
            "verified_weeks": verified_weeks, "risk_weeks": verified_weeks,
            "psr_weeks": audit.get("psr_weeks"), "alpha_weeks": audit.get("alpha_weeks"),
            "first_break": rows[first] if first < len(rows) else None,
            "remaining_26": max(0, 26-verified_weeks), "remaining_52": max(0, 52-verified_weeks),
            **counts}

def build_audit(row, latest, dates, worker, read_anchor, known):
    """Inspect older anchors without admitting them into the actual worker panel."""
    n = len(dates)-1
    expected = [str(latest - timedelta(weeks=i)) for i in range(n, -1, -1)]
    weekly = worker.get("weekly") or {}
    provenance = worker.get("provenance") or {}
    if ([str(d) for d in dates] != expected or weekly.get("eligible") != n or
        weekly.get("expected") != n or weekly.get("end_dates") != expected[1:] or
        provenance.get("first_nav") != expected[0] or provenance.get("last_nav") != expected[-1]):
        raise ValueError("NAV_PANEL_WORKER_MISMATCH")
    counts = {}
    for item in row.get("history_data", []):
        if isinstance(item, dict) and isinstance(item.get("date"), str):
            key = item["date"]
            counts[key] = counts.get(key, 0)+1
    anchors = []
    for i in range(WINDOW+1):
        day = latest-timedelta(weeks=i)
        count = counts.get(str(day), 0)
        if count == 0:
            code = "NAV_MISSING"
        elif count > 1:
            code = "NAV_DUPLICATE"
        else:
            result = known[day] if day in known else read_anchor(row, day)
            code = OK if result.get("status") == OK else result.get("reason", "ANCHOR_UNVERIFIED")
            if code not in REASONS or (code == OK and result.get("status") != OK):
                code = "ANCHOR_UNVERIFIED"
        anchors.append([str(day), code])
    alpha = (worker.get("coverage") or {}).get("COMMON_WEEKLY_ALPHA")
    if alpha == "ELIGIBLE" and provenance.get("alpha_cache") != "ELIGIBLE":
        raise ValueError("NAV_ALPHA_WORKER_MISMATCH")
    raw = {"version": VERSION, "nav_date": str(latest), "anchors": anchors,
           "risk_weeks": n, "psr_weeks": weekly.get("psr_n"),
           "alpha_weeks": n if alpha == "ELIGIBLE" else None}
    audit = canonical(raw, str(latest), n)
    if audit is None:
        raise ValueError("NAV_ANCHOR_AUDIT_MISMATCH")
    return audit

def matches_governance(audit, selection):
    """Only compare actual shared-panel metrics; independent proxy samples are not pooled."""
    governance = selection.get("statistical_governance")
    if not isinstance(governance, dict):
        return False
    n = audit["verified_weeks"]
    expected = {k:n for k in ("RET_DIETZ","RET_MWR","EFF_SHARPE","EFF_SORTINO","EFF_VOL")}
    expected["EFF_PSR"] = audit["psr_weeks"]
    expected["SPY_ADJ_ALPHA"] = expected["TW50_ADJ_ALPHA"] = audit["alpha_weeks"]
    return all(r["id"] not in expected or (expected[r["id"]] is not None and
               r["sample_count"] == expected[r["id"]]) for r in governance["rows"])
