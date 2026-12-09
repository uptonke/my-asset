"""Ledger observation research. No broker confirmation, trade orders or inferred motive."""
import hashlib
import json
import math
from collections import Counter
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from uuid import UUID
import os

TABLE = "cro_trade_observation_v185"
TAIPEI = ZoneInfo("Asia/Taipei")

def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def finite(x):
    return type(x) in (int, float) and math.isfinite(x)

def day(x):
    if not isinstance(x, str) or date.fromisoformat(x).isoformat() != x:
        raise ValueError("INVALID_LEDGER_DATE")
    return date.fromisoformat(x)

def trade(x):
    kind = str(x.get("type", "")).strip().lower()
    if kind not in ("buy", "sell"):
        return None
    ticker = str(x.get("ticker") or "").strip().upper()
    q, p, f = (x.get(k) for k in ("shares", "price", "totalCashFlow"))
    if not ticker or not all(finite(v) for v in (q, p, f)) or q <= 0 or p <= 0 or (kind == "buy" and f >= 0) or (kind == "sell" and f <= 0):
        raise ValueError("INVALID_TRADE")
    return {"date": x["date"], "ticker": ticker, "type": kind, "shares": q, "price": p, "totalCashFlow": f}

def observe(ledger, previous, now):
    if not isinstance(ledger, list) or now.tzinfo is None:
        raise ValueError("INVALID_SOURCE")
    today = now.astimezone(TAIPEI).date()
    items = {}
    counts = Counter()
    for x in ledger:
        if not isinstance(x, dict) or day(x.get("date")) > today:
            raise ValueError("INVALID_OR_FUTURE_LEDGER")
        trade(x)
        key = digest(x)
        counts[key] += 1
        items[key] = x
    current = dict(counts)
    if previous is None:
        return {"revision": 1, "status": "BASELINE_ONLY", "counts": current, "seen": sorted(current), "candidates": [], "source_hash": digest(current)}
    old = Counter(previous["counts"])
    seen = set(previous["seen"])
    if not set(old) <= seen:
        raise ValueError("INVALID_PREVIOUS_STATE")
    if old == counts:
        return None
    removed = old - counts
    added = counts - old
    candidates = []
    status = "CORRECTION_REVIEW_REQUIRED" if removed else "OBSERVED"
    previous_day = datetime.fromisoformat(previous["observed_at"].replace("Z","+00:00")).astimezone(TAIPEI).date()
    for key in sorted(added):
        t = trade(items[key])
        if t is None:
            continue
        ambiguous = bool(removed or key in seen or counts[key] != 1)
        if ambiguous:
            status = "CORRECTION_REVIEW_REQUIRED"
        candidates.append({"candidate_id": key, "trade": t, "status": "AMBIGUOUS_NOT_ELIGIBLE" if ambiguous else ("LATE_RECORDED_NOT_PROSPECTIVE" if day(t["date"]) <= previous_day else "NEW_LEDGER_OBSERVATION"), "human_motive": "UNKNOWN", "broker_confirmed": False, "research_only": True, "execution_permission": False})
    return {"revision": previous["revision"]+1, "status": status, "counts": current, "seen": sorted(seen | set(current)), "candidates": candidates, "source_hash": digest(current)}

def weight_proxy(anchor, t):
    unavailable = {"status": "UNAVAILABLE", "beta": None, "volatility": None, "var95": None, "es95": None, "fx_lookthrough": None}
    if anchor.get("status") != "RECORDED_AUTOMATED_RECONCILED":
        return {**unavailable, "reason": "ANCHOR_UNVERIFIED"}
    holdings = anchor["holdings"]
    values = {h["id"]: h["value"] for h in holdings}
    currencies = {h["id"]: h["currency"] for h in holdings}
    h = next((h for h in holdings if h["id"] == t["ticker"]), None)
    if h is None:
        return {**unavailable, "reason": "NO_PRIOR_CERTIFIED_TICKER_MARK"}
    cash, nav = anchor["cash"], anchor["nav"]
    if len(values) != len(holdings) or not all(finite(x) and x >= 0 for x in [cash, *values.values()]) or not finite(nav) or nav <= 0 or abs(sum(values.values())+cash-nav) > .01:
        return {**unavailable, "reason": "ANCHOR_IDENTITY"}
    p, fx = h["native_price"], h["fx_rate"]
    if not all(finite(x) and x > 0 for x in (p, fx)):
        return {**unavailable, "reason": "INVALID_MARK"}
    sign = 1 if t["type"] == "buy" else -1
    after = dict(values)
    after[t["ticker"]] += sign*t["shares"]*p*fx
    after_cash = cash+t["totalCashFlow"]
    after_nav = sum(after.values())+after_cash
    if min(after.values()) < 0 or after_cash < 0 or after_nav <= 0 or not finite(after_nav):
        return {**unavailable, "reason": "NEGATIVE_OR_INVALID_SCENARIO"}
    def metrics(v, c, n):
        return {"weights_pct": {k: x/n*100 for k,x in sorted(v.items())}, "cash_pct": c/n*100, "max_asset_pct": max(v.values())/n*100, "hhi_including_cash": sum((x/n)**2 for x in [c,*v.values()]), "usd_capital_sleeve_pct": sum(x for k,x in v.items() if currencies[k]=="USD")/n*100}
    before, post = metrics(values,cash,nav), metrics(after,after_cash,after_nav)
    return {**unavailable, "status":"PRIOR_MARK_WEIGHT_SCENARIO_ONLY", "pre":before, "post":post, "delta":{k:post[k]-before[k] for k in before if k!="weights_pct"}, "delta_weight_pp":{k:post["weights_pct"][k]-before["weights_pct"][k] for k in values}, "nav_change_at_prior_mark_twd":after_nav-nav, "reason":"NOT_ACTUAL_TRADE_TIME_RISK_OR_CERTIFIED_COST"}

def attach_proxy(row, candidate):
    t = candidate["trade"]
    if candidate["status"] != "NEW_LEDGER_OBSERVATION":
        return {"status":"UNAVAILABLE","reason":"NOT_ELIGIBLE_NEW_OBSERVATION"}
    from publish_cro_counterfactual_v1710 import read_anchor
    dates = sorted({day(h["date"]) for h in row.get("history_data",[]) if day(h["date"]) < day(t["date"])},reverse=True)
    if not dates:
        return {"status":"UNAVAILABLE","reason":"NO_PRIOR_ANCHOR"}
    a = dates[0]
    # No ordering is known within a day; require exactly this ledger row between anchor and trade day.
    interval = [x for x in row["ledger_data"] if a < day(x["date"]) <= day(t["date"])]
    if len(interval)!=1 or digest(interval[0])!=candidate["candidate_id"] or (day(t["date"])-a).days>7:
        return {"status":"UNAVAILABLE","reason":"INTERVENING_ROWS_OR_STALE_ANCHOR"}
    anchor = read_anchor(row,a)
    if anchor.get("status")!="RECORDED_AUTOMATED_RECONCILED":
        return {"status":"UNAVAILABLE","reason":"ANCHOR_UNVERIFIED"}
    captured = datetime.fromisoformat(anchor["captured_at"].replace("Z","+00:00"))
    if captured.tzinfo is None or captured.astimezone(TAIPEI).date() >= day(t["date"]):
        return {"status":"UNAVAILABLE","reason":"ANCHOR_NOT_KNOWN_BEFORE_TRADE_DAY"}
    return {**weight_proxy(anchor,t),"anchor_date":str(a),"anchor_capture_at":anchor["captured_at"],"anchor_sha256":digest(anchor)}

def main():
    if os.environ.get("CRO_TRADE_DETECTION_ENABLED") != "true":
        print("TRADE_DETECTION_DISABLED")
        return
    owner = str(UUID(os.environ["CRO_COUNTERFACTUAL_OWNER_UID"]))
    os.environ["SUPABASE_SECRET_KEY"] = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    if q.SUPABASE_TABLE != "portfolio_db" or int(q.PORTFOLIO_ROW_ID)!=1:
        raise RuntimeError("PORTFOLIO_SCOPE")
    client=q.connect_supabase()
    from agent_shadow_v18 import read_portfolio, single_write
    row=read_portfolio(client)
    if row.get("user_id") is not None and str(row["user_id"]) != owner:
        raise RuntimeError("OWNER_MISMATCH")
    previous=client.table(TABLE).select("*").eq("owner_id",owner).order("revision",desc=True).limit(1).execute().data
    if not isinstance(previous,list) or len(previous)>1:
        raise RuntimeError("OBSERVATION_READ_FAILED")
    observed=observe(row.get("ledger_data"),previous[0] if previous else None,datetime.now(timezone.utc))
    if observed is None:
        print("TRADE_DETECTION_UNCHANGED")
        return
    for c in observed["candidates"]:
        c["risk"]=attach_proxy(row,c)
        from cro_trade_risk_v1853 import attach_archived_risk
        c["risk"]["archived_risk"]=attach_archived_risk(client,row,c,c["risk"])
    # Refuse if source changed while evidence was calculated.
    fresh=read_portfolio(client)
    if digest(fresh.get("ledger_data"))!=digest(row.get("ledger_data")) or digest(fresh.get("history_data"))!=digest(row.get("history_data")):
        raise RuntimeError("SOURCE_CHANGED")
    single_write(client,TABLE,{"owner_id":owner,**observed})
    print("TRADE_OBSERVATION_RECORDED")

if __name__=="__main__":
    try:
        main()
    except Exception:
        print("TRADE_DETECTION_BLOCKED_OR_UNCONFIRMED")
        raise SystemExit(1)
