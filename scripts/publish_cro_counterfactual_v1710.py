"""Optional single-owner private counterfactual publisher. No portfolio writes or public artifacts."""
import json
import os
import subprocess
from datetime import datetime, timedelta, time, timezone
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")
ROOT = Path(__file__).resolve().parents[1]
TABLE = "cro_counterfactual_result_v1710"

def window(stamp, horizon):
    t = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Timezone required")
    local = t.astimezone(TAIPEI).date()
    anchor = local + timedelta(days=(5-local.weekday())%7 or 7)
    end = anchor + timedelta(weeks=horizon)
    return anchor, end

def utc_boundary(d):
    return datetime.combine(d, time.min, TAIPEI).astimezone(timezone.utc).isoformat()

def read_anchor(row, anchor):
    from build_performance_attribution import parse_inputs
    from performance_pit_nav import validate_snapshot
    matches = [x for x in row.get("history_data", []) if x.get("date") == str(anchor)]
    if len(matches) != 1:
        return {"status":"UNAVAILABLE","reason":"ANCHOR_NAV_MISSING_OR_DUPLICATE"}
    valuation=matches[0].get("valuation")
    if not isinstance(valuation,dict) or valuation.get("version") not in ("v1","v2"):
        return {"status":"UNAVAILABLE","reason":"ANCHOR_CAPTURE_MISSING_OR_UNSUPPORTED"}
    try:
        _, tx, _ = parse_inputs(row)
        v = validate_snapshot(matches[0], tx)
        if v["capture_mode"] != "automated_completed_daily_marks" or not v["quote_dates_verified"]:
            return {"status":"UNAVAILABLE","reason":"ANCHOR_NOT_AUTOMATED"}
        if v["cash_twd"] < 0:
            return {"status":"UNAVAILABLE","reason":"ANCHOR_NEGATIVE_CASH"}
        return {"status":"RECORDED_AUTOMATED_RECONCILED","nav":v["nav"],"cash":v["cash_twd"],
                "captured_at":v["captured_at"],"holdings":[
            {"id":t,"currency":h["currency"],"value":h["market_value_twd"],"native_price":h["native_price"],
             "fx_rate":h["fx_to_twd"],"provider_symbol":h["instrument_id"],"price_date":h["quote_as_of"],
             "fx_date":v["fx_quote_date"] if h["currency"]=="USD" else None}
            for t,h in v["holdings"].items()]}
    except Exception:
        return {"status":"UNAVAILABLE","reason":"ANCHOR_LEDGER_OR_MARK_RECONCILIATION_FAILED"}

def cost_diagnostics(row, anchor, end, linked_count):
    # Ledger expense entries are not an immutable fill-level fee allocation.
    candidates = [x for x in row.get("ledger_data", []) if str(anchor)<=str(x.get("date",""))<=str(end)
                  and str(x.get("type","")).lower()=="expense"
                  and isinstance(x.get("cashflow_detail"),dict)
                  and x["cashflow_detail"].get("kind") in ("fee","tax")]
    return {"status":"BROKER_COST_EVIDENCE_UNAVAILABLE","standalone_fee_tax_rows":len(candidates),
            "human_ledger_links_read":linked_count,"actual_cost_certified":False,
            "reason":"NO_IMMUTABLE_FILL_ID_OR_COMPLETE_FEE_FX_SLIPPAGE_EVIDENCE"}

def records_for(client, anchor, end, cache):
    # metadata only; fetch at most one selected payload per disjoint weekly window.
    meta=client.table("econometrics_market_vintages").select("vintage_week,recorded_at,observed_at,payload_sha256").gte(
        "recorded_at",utc_boundary(anchor+timedelta(days=8))).lt(
        "recorded_at",utc_boundary(end+timedelta(days=8))).order("recorded_at").limit(30).execute().data
    if not isinstance(meta,list) or len(meta)>=30:
        raise RuntimeError("VINTAGE_METADATA_UNAVAILABLE_OR_TRUNCATED")
    records=[]
    for m in meta:
        key=m["vintage_week"]
        if key not in cache:
            full=client.table("econometrics_market_vintages").select("vintage_week,recorded_at,observed_at,payload_sha256,payload").eq("vintage_week",key).single().execute().data
            if not isinstance(full,dict) or any(full.get(k)!=v for k,v in m.items()):
                raise RuntimeError("VINTAGE_READBACK_MISMATCH")
            cache[key]=full
        records.append(cache[key])
    return records

def evaluate(payload):
    p=subprocess.run(["node",str(ROOT/"scripts/cro_counterfactual_worker_v1710.mjs")],
        input=json.dumps(payload,allow_nan=False),capture_output=True,text=True,timeout=90,check=True)
    return json.loads(p.stdout)

def main():
    owner=os.getenv("CRO_COUNTERFACTUAL_OWNER_UID","")
    if not owner:
        print("COUNTERFACTUAL_DISABLED_OWNER_NOT_CONFIGURED")
        return
    owner=str(UUID(owner))
    if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    client=q.connect_supabase()
    if int(q.PORTFOLIO_ROW_ID)!=1 or q.SUPABASE_TABLE!="portfolio_db":
        raise RuntimeError("OWNER_PORTFOLIO_SCOPE_MISMATCH")
    # The existing portfolio is a single private row; never enumerate other users.
    registry=client.table("cro_counterfactual_registry_v172").select(
        "user_id,review_client_generated_at,decision_recorded_at,registered_at,spec").eq(
        "user_id",owner).order("registered_at",desc=True).limit(50).execute().data
    if not isinstance(registry,list) or any(r.get("user_id")!=owner for r in registry):
        raise RuntimeError("REGISTRY_SCOPE_MISMATCH")
    now=datetime.now(timezone.utc).astimezone(TAIPEI).date()
    existing=client.table(TABLE).select("review_client_generated_at,decision_recorded_at,horizon_weeks").eq(
        "user_id",owner).order("published_at",desc=True).limit(1000).execute().data
    if not isinstance(existing,list) or len(existing)>=1000:
        raise RuntimeError("RESULT_INDEX_UNAVAILABLE_OR_TRUNCATED")
    keys={(r["review_client_generated_at"],r["decision_recorded_at"],r["horizon_weeks"]) for r in existing}
    row=None;cache={};published=0;skipped=0
    for r in registry:
        for h in (4,13):
            key=(r["review_client_generated_at"],r["decision_recorded_at"],h)
            anchor,end=window(r["registered_at"],h)
            if key in keys or now<end+timedelta(days=8):
                skipped+=1;continue
            if row is None:row=q.fetch_portfolio_row(client, ledger_history_only=True)
            links=client.table("cro_ledger_link_v164").select("linked_at").eq("user_id",owner).eq(
                "review_client_generated_at",r["review_client_generated_at"]).eq(
                "decision_recorded_at",r["decision_recorded_at"]).limit(100).execute().data
            if not isinstance(links,list):raise RuntimeError("LINK_READ_UNAVAILABLE")
            result=evaluate({"registry":r,"horizonWeeks":h,"asOf":str(now),"records":records_for(client,anchor,end,cache),
                             "anchor":read_anchor(row,anchor),"costEvidence":cost_diagnostics(row,anchor,end,len(links))})
            if result.get("status") not in ("ARCHIVED_PROXY_RESEARCH_ONLY","UNAVAILABLE"):
                raise RuntimeError("NONTERMINAL_RESULT")
            record={"user_id":owner,"review_client_generated_at":key[0],"decision_recorded_at":key[1],
                    "horizon_weeks":h,"result":result}
            # First terminal publication immutable. No overwrites or auto retries on ambiguous writes.
            saved=client.table(TABLE).insert(record).execute().data
            if not isinstance(saved,list) or len(saved)!=1 or any(saved[0].get(k)!=v for k,v in record.items()):
                raise RuntimeError("RESULT_READBACK_UNCONFIRMED")
            published+=1
    print(f"COUNTERFACTUAL_RESEARCH_ONLY published={published} skipped={skipped}")

if __name__=="__main__":
    try:main()
    except Exception:
        # Never print raw portfolio, archive payload, account IDs, or DB exceptions.
        print("COUNTERFACTUAL_PRIVATE_WORKER_FAILED")
        raise SystemExit(1)
