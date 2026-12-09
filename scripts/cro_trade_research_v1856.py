"""Opt-in trade research: separate from Ledger and human decisions. No trade permission."""
import json
import math
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID
from collections import Counter
from cro_trade_detection_v185 import digest, TAIPEI, day, TABLE
from agent_shadow_v18 import read_portfolio, single_write, dietz_week, MODELS
from publish_cro_counterfactual_v1710 import read_anchor, window, utc_boundary

REG="cro_trade_research_v1856"
OUT="cro_trade_outcome_v1856"
HORIZONS=(1,4,13,26,52)
ROOT=Path(__file__).resolve().parents[1]
MAX_ROWS=1000
MAX_NEW=20
MAX_AI=1
MAX_OUTCOMES=4

def eligible(observations,ledger):
    if not isinstance(observations,list) or len(observations)>=MAX_ROWS: raise ValueError("OBSERVATION_INDEX_LIMIT")
    if not isinstance(ledger,list): raise ValueError("LEDGER_UNAVAILABLE")
    counts=Counter(digest(x) for x in ledger)
    if not observations: return {}
    if observations[0]["counts"]!=dict(counts): raise ValueError("SCAN_NOT_CURRENT")
    if [o["revision"] for o in observations]!=list(range(observations[0]["revision"],0,-1)): raise ValueError("OBSERVATION_HISTORY_GAP")
    result={}
    for i,o in enumerate(observations):
        for c in o["candidates"]:
            k=c["candidate_id"]
            if c["status"]!="NEW_LEDGER_OBSERVATION" or counts[k]!=1 or o["counts"].get(k)!=1: continue
            if any(r["counts"].get(k)!=1 for r in observations[:i]):continue
            result[(o["revision"],k)]=(o,c)
    return result

def evidence(candidate):
    r=candidate.get("risk") or {};a=r.get("archived_risk") or {};mc=a.get("mc") or {}
    # Fixed labels; no ticker, note, transaction ID, motive, prompt, or portfolio balance sent.
    fields=[
      (r,"cash_pct","TRADE_CASH_DELTA","REBALANCE","Prior-mark cash weight change","pp"),
      (r,"max_asset_pct","TRADE_MAX_WEIGHT_DELTA","XRAY","Prior-mark maximum asset weight change","pp"),
      (r,"hhi_including_cash","TRADE_HHI_DELTA","XRAY","Prior-mark concentration change",""),
      (r,"usd_capital_sleeve_pct","TRADE_USD_SLEEVE_DELTA","XRAY","Direct USD capital weight change, not net FX","pp"),
      (a,"annual_vol_pct","TRADE_VOL_DELTA","EFFICIENCY","Archived fixed-weight annual volatility change","pp"),
      (a,"beta_spy_twd","TRADE_BETA_DELTA","EFFICIENCY","Archived fixed-weight SPY TWD beta change",""),
      (a,"historical_weekly_var95_loss_pct","TRADE_HIST_VAR_DELTA","TAIL","Archived one-week VaR95 loss change","pp"),
      (a,"historical_weekly_es95_loss_pct","TRADE_HIST_ES_DELTA","TAIL","Archived one-week ES95 loss change","pp"),
      (mc,"es95_loss_pct","TRADE_MC_ES_DELTA","TAIL","Paired 13-week model ES95 loss change","pp"),
      (mc,"var95_loss_pct","TRADE_MC_VAR_DELTA","TAIL","Paired 13-week model VaR95 loss change","pp")]
    rows=[]
    for obj,key,id_,group,label,unit in fields:
        v=(obj.get("delta") or {}).get(key)
        if type(v) in (int,float) and math.isfinite(v):
            rows.append([id_,group,label,round(v,6),unit])
    return rows

def bps(weights):
    if not weights or not all(type(v) in (float,int) and math.isfinite(v) and v>=0 for v in weights.values()) or not math.isclose(sum(weights.values()),100,abs_tol=1e-7):
        raise ValueError("INVALID_WEIGHTS")
    raw={k:v*100 for k,v in weights.items()}
    out={k:math.floor(v) for k,v in raw.items()}
    n=10000-sum(out.values())
    if n<0 or n>len(out):raise ValueError("ROUNDING")
    for k in sorted(out,key=lambda k:(-(raw[k]-out[k]),k))[:n]:out[k]+=1
    return out

def frozen_spec(row,c):
    r=c.get("risk") or {}
    if r.get("status")!="PRIOR_MARK_WEIGHT_SCENARIO_ONLY":return None
    a=read_anchor(row,day(r["anchor_date"]))
    if digest(a)!=r["anchor_sha256"]:return None
    pre=bps({**r["pre"]["weights_pct"],"CASH_TWD":r["pre"]["cash_pct"]})
    post=bps({**r["post"]["weights_pct"],"CASH_TWD":r["post"]["cash_pct"]})
    if set(pre)!=set(post):return None
    currencies={h["id"]:h["currency"] for h in a["holdings"]};currencies["CASH_TWD"]="TWD"
    if set(pre)!=set(currencies):return None
    assets=[{"id":k,"currency":currencies[k],"baseline_bps":pre[k],"alternative_bps":post[k]} for k in sorted(pre) if pre[k] or post[k] or k=="CASH_TWD"]
    if len(assets)>40:return None
    # Gross hypothetical contrast only; no claim of actual or approved zero costs.
    return {"assets":assets,"cost_bps":0,"cash_annual_bps":0,"anchor_policy":"RECORDED_ANCHOR_REBASE_V2","rationale":"Frozen prior-mark weights, both hypothetical at future start; gross before costs."}

def key(r):
    return r["revision"],r["candidate_id"]

def index(client,table,owner):
    rows=client.table(table).select("*").eq("owner_id",owner).order("revision",desc=True).limit(MAX_ROWS).execute().data
    if not isinstance(rows,list) or len(rows)>=MAX_ROWS or any(r.get("owner_id")!=owner for r in rows):raise ValueError("REGISTRY_INDEX_LIMIT")
    return rows

def update_run(client,owner,run,expected,fields):
    rows=client.table(REG).update(fields).eq("owner_id",owner).eq("run_id",run).eq("ai_status",expected).execute().data
    if not isinstance(rows,list) or len(rows)!=1 or any(rows[0].get(k)!=v for k,v in fields.items()):raise ValueError("AI_WRITE_UNCONFIRMED")

def interpret(client,owner,r,model):
    import requests
    run=r["run_id"]
    if not r["evidence_rows"]:return
    update_run(client,owner,run,"NOT_REQUESTED",{"model":model,"ai_status":"READY"})
    secret=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    try:
        answer=requests.post(os.environ["SUPABASE_URL"].rstrip("/")+"/functions/v1/agent-gemini-v1805",headers={"Authorization":"Bearer "+secret,"apikey":secret},json={"action":"trade_generate","owner_id":owner,"run_id":run,"model":model},timeout=240)
        if not answer.ok:raise ValueError("PROXY_HTTP")
        data=answer.json()
        aid=str(UUID(data["audit_request_id"]))
        selection=json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
        groups={a[0]:a[1] for a in r["evidence_rows"]}
        ids=selection["focus_ids"]
        if set(selection)!={"contract","focus_ids"} or selection["contract"]!="CRO_EVIDENCE_SELECTION_V120" or not isinstance(ids,list) or len(ids)!=min(3,len(set(groups.values()))) or any(i not in groups for i in ids) or len({groups[i] for i in ids})!=len(ids):raise ValueError("AI_CONTRACT")
        bound=client.table(REG).select("ai_status,audit_request_id").eq("owner_id",owner).eq("run_id",run).single().execute().data
        audit=client.table("agent_inference_audit_v1812").select("result,prompt_version,candidate_ids").eq("owner_id",owner).eq("request_id",aid).single().execute().data
        if bound!={"ai_status":"CALLING","audit_request_id":aid} or audit.get("result")!="PASS" or audit.get("prompt_version")!="TRADE_EVIDENCE_PROMPT_V1854" or audit.get("candidate_ids")!=[a[:2] for a in r["evidence_rows"]]:raise ValueError("AUDIT_BINDING")
        update_run(client,owner,run,"CALLING",{"ai_status":"PASS","focus_ids":ids,"ai_reason":"VALID_EVIDENCE_SELECTION"})
    except Exception:
        # Do not retry a possibly charged call. READY/CALLING are non-retriable.
        rows=client.table(REG).select("ai_status").eq("owner_id",owner).eq("run_id",run).single().execute().data
        if rows.get("ai_status") in ("READY","CALLING"):
            update_run(client,owner,run,rows["ai_status"],{"ai_status":"UNCONFIRMED","ai_reason":"PROXY_OR_AUDIT_UNCONFIRMED_NO_RETRY"})
        raise RuntimeError("TRADE_AI_UNCONFIRMED_NO_RETRY")

def observed_path(row,registered_at,a,e):
    from build_performance_attribution import parse_inputs
    try:
        _,tx,_=parse_inputs(row)
        dates=[a+timedelta(weeks=i) for i in range((e-a).days//7+1)]
        anchors=[read_anchor(row,d) for d in dates]
        reg=datetime.fromisoformat(registered_at.replace("Z","+00:00"))
        if any(x.get("status")!="RECORDED_AUTOMATED_RECONCILED" for x in anchors):raise ValueError("UNVERIFIED_NAV")
        for d,x in zip(dates,anchors):
            t=datetime.fromisoformat(x["captured_at"].replace("Z","+00:00"))
            if t.tzinfo is None or t<=reg or t.astimezone(TAIPEI).date()!=d:raise ValueError("NAV_CAPTURE_TIME")
        wealth=peak=1.;dd=0.
        for i in range(1,len(dates)):
            flows=[((x["date"].date()-dates[i-1]).days,x["flow"]) for x in tx if x["type"] in ("deposit","withdraw") and dates[i-1]<x["date"].date()<=dates[i]]
            value=dietz_week(anchors[i-1]["nav"],anchors[i]["nav"],flows)
            if value is None:raise ValueError("DIETZ")
            wealth*=1+value;peak=max(peak,wealth);dd=min(dd,wealth/peak-1)
        if not math.isfinite(wealth):raise ValueError("WEALTH")
        return {"status":"OBSERVED_PORTFOLIO_RESEARCH_ONLY","linked_dietz_return_pct":100*(wealth-1),"weekly_drawdown_pct":100*dd,"anchor_receipts":[{"date":str(d),"captured_at":x["captured_at"],"sha256":digest(x)} for d,x in zip(dates,anchors)],"not_trade_pnl":True}
    except (ValueError,KeyError,TypeError,ArithmeticError):
        return {"status":"UNAVAILABLE","reason":"NAV_OR_FLOW_EVIDENCE_UNAVAILABLE"}

def archived_week(client,spec,a,e):
    # Choose first archive in the fixed seven-day post-week publication window.
    records=client.table("econometrics_market_vintages").select("vintage_week,recorded_at,observed_at,payload_sha256,payload").gte("recorded_at",utc_boundary(e+timedelta(days=1))).lt("recorded_at",utc_boundary(e+timedelta(days=8))).order("recorded_at").order("vintage_week").limit(1).execute().data
    if not isinstance(records,list) or len(records)!=1:return {"status":"UNAVAILABLE","reason":"MISSING_FIRST_WEEK_VINTAGE"}
    p=subprocess.run(["node",str(ROOT/"scripts/cro_trade_outcome_worker_v1856.mjs")],input=json.dumps({"spec":spec,"records":records,"anchor_date":str(a),"end_date":str(e)},allow_nan=False),capture_output=True,text=True,timeout=30,check=True)
    return json.loads(p.stdout)

def gross_path(spec,a,e,get_week):
    if spec is None:return {"status":"UNAVAILABLE","reason":"NO_FROZEN_WEIGHT_SPEC"}
    assets=spec["assets"];b={x["id"]:x["baseline_bps"]/10000 for x in assets};p={x["id"]:x["alternative_bps"]/10000 for x in assets};receipts=[];identities={}
    d=a
    while d<e:
        end=d+timedelta(weeks=1)
        panel=get_week(spec,d,end)
        if panel.get("status")!="ARCHIVED_PROXY_RESEARCH_ONLY":return {"status":"UNAVAILABLE","reason":panel.get("reason","ARCHIVE_WEEK_UNAVAILABLE"),"missing_week":str(end)}
        marks={x["id"]:x["provider_symbol"] for x in panel["anchorMarks"]}
        if set(marks)!=set(b)-{"CASH_TWD"} or any(k in identities and identities[k]!=v for k,v in marks.items()):return {"status":"UNAVAILABLE","reason":"ASSET_IDENTITY_CHANGED"}
        identities.update(marks)
        rows=panel["rows"]
        if len(rows)!=len(b) or {x["id"] for x in rows}!=set(b):return {"status":"UNAVAILABLE","reason":"PANEL_UNIVERSE_MISMATCH"}
        for x in rows:
            k=x["id"];g=(1+x["local_total_return"])*(1+x["fx_return"])
            if not math.isfinite(g) or g<=0:return {"status":"UNAVAILABLE","reason":"INVALID_RETURN"}
            b[k]*=g;p[k]*=g
        receipts+=panel["receipts"];d=end
    bw,pw=sum(b.values()),sum(p.values())
    if not all(math.isfinite(x) and x>0 for x in (bw,pw)):return {"status":"UNAVAILABLE","reason":"INVALID_WEALTH"}
    return {"status":"GROSS_FROZEN_WEIGHTS_RESEARCH_ONLY","no_trade_proxy_return_pct":100*(bw-1),"trade_weight_proxy_return_pct":100*(pw-1),"incremental_gross_pp":100*(pw-bw),"net_incremental_pp":None,"actual_cost_certified":False,"cash_return_assumption":"ZERO","receipts":receipts}

def main():
    if os.environ.get("CRO_TRADE_RESEARCH_ENABLED")!="true":print("TRADE_RESEARCH_DISABLED");return
    owner=str(UUID(os.environ["CRO_COUNTERFACTUAL_OWNER_UID"]))
    os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    if q.SUPABASE_TABLE!="portfolio_db" or int(q.PORTFOLIO_ROW_ID)!=1:raise ValueError("PORTFOLIO_SCOPE")
    client=q.connect_supabase();row=read_portfolio(client)
    if row.get("user_id") is not None and str(row["user_id"])!=owner:raise ValueError("OWNER_MISMATCH")
    observations=index(client,TABLE,owner);valid=eligible(observations,row["ledger_data"])
    runs=index(client,REG,owner);known={key(r) for r in runs}
    def verify_source():
        fresh=read_portfolio(client)
        if digest(fresh["ledger_data"])!=digest(row["ledger_data"]) or digest(fresh["history_data"])!=digest(row["history_data"]):raise ValueError("SOURCE_CHANGED")
        latest=client.table(TABLE).select("revision,source_hash").eq("owner_id",owner).order("revision",desc=True).limit(1).execute().data
        expected=[{k:observations[0][k] for k in ("revision","source_hash")}] if observations else []
        if latest!=expected:raise ValueError("OBSERVATION_CHANGED")
    for k in sorted(set(valid)-known)[:MAX_NEW]:
        o,c=valid[k]
        try:spec=frozen_spec(row,c)
        except (KeyError,TypeError,ValueError,ArithmeticError):spec=None
        verify_source()
        saved=single_write(client,REG,{"owner_id":owner,"revision":k[0],"candidate_id":k[1],"candidate_sha256":digest(c),"evidence_rows":evidence(c),"scenario":spec})
        runs.append(saved)
    now=datetime.now(timezone.utc).astimezone(TAIPEI).date()
    old=index(client,OUT,owner);done={(r["revision"],r["candidate_id"],r["horizon_weeks"]) for r in old}
    published=0
    for r in sorted(runs,key=lambda x:key(x)):
        k=key(r)
        if k not in valid or digest(valid[k][1])!=r["candidate_sha256"]:continue
        for h in HORIZONS:
            a,e=window(r["registered_at"],h)
            if now<e+timedelta(days=8) or (*k,h) in done or published>=MAX_OUTCOMES:continue
            actual=observed_path(row,r["registered_at"],a,e)
            proxy=gross_path(r["scenario"],a,e,lambda s,x,y:archived_week(client,s,x,y))
            result={"version":"1.8.5.6","research_only":True,"execution_permission":False,"causal_attribution":False,"anchor_date":str(a),"end_date":str(e),"horizon_weeks":h,"actual_portfolio":actual,"gross_counterfactual_proxy":proxy,"status":"RESEARCH_ONLY" if actual["status"]!="UNAVAILABLE" or proxy["status"]!="UNAVAILABLE" else "UNAVAILABLE"}
            verify_source()
            single_write(client,OUT,{"owner_id":owner,"revision":k[0],"candidate_id":k[1],"horizon_weeks":h,"result":result});published+=1
    if os.environ.get("CRO_TRADE_GEMINI_ENABLED")=="true":
        model=os.environ.get("CRO_TRADE_GEMINI_MODEL")
        if model not in MODELS:raise ValueError("MODEL_NOT_APPROVED")
        candidates=[r for r in runs if r["ai_status"]=="NOT_REQUESTED" and r["evidence_rows"] and key(r) in valid and digest(valid[key(r)][1])==r["candidate_sha256"]]
        for r in sorted(candidates,key=lambda r:key(r))[:MAX_AI]:
            verify_source();interpret(client,owner,r,model)
    print("TRADE_RESEARCH_SCAN_OK")

if __name__=="__main__":
    try:main()
    except Exception:
        print("TRADE_RESEARCH_BLOCKED_OR_UNCONFIRMED")
        raise SystemExit(1)
