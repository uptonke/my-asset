"""AGENT 1.8.6.9–10. Read-only policy and risk candidates, not trading permission.
Only approved complete target, exact NAV anchor and authenticated MC detail are used.
No fallback to live weights, default policy or historical PIT claims.
"""
import math
import hashlib
import json
import os
import subprocess
from datetime import datetime,timezone,timedelta
from pathlib import Path
from cro_risk_receipts_v183 import digest

class Blocked(ValueError):pass

def require(ok,code):
    if not ok:raise Blocked(code)

def number(x):
    return type(x) in (float,int) and math.isfinite(x)

def stamp(x):
    try:
        t=datetime.fromisoformat(x.replace("Z","+00:00"))
        require(t.tzinfo is not None,"SOURCE_TIMESTAMP_INVALID")
        return t.astimezone(timezone.utc)
    except (ValueError,TypeError,AttributeError):
        raise Blocked("SOURCE_TIMESTAMP_INVALID") from None

def anchor_values(anchor):
    require(anchor.get("status")=="RECORDED_AUTOMATED_RECONCILED","ANCHOR_UNVERIFIED")
    h=anchor["holdings"];nav=anchor["nav"];cash=anchor["cash"]
    require(number(nav) and nav>0 and number(cash) and cash>=0 and isinstance(h,list),"ANCHOR_VALUE_INVALID")
    require(all(isinstance(a.get("id"),str) and a["id"] and a["id"]!="__TWD_CASH__" and number(a.get("value")) and a["value"]>0 for a in h),"ANCHOR_VALUE_INVALID")
    values={a["id"]:a["value"] for a in h}
    require(len(values)==len(h) and abs(math.fsum(values.values())+cash-nav)<=.01,"ANCHOR_VALUE_INVALID")
    return values,nav,cash

def rebalance_input(row,anchor,now):
    values,nav,cash=anchor_values(anchor)
    settings=row.get("settings") or {}
    approval=settings.get("cro_rebalance_policy_v1869")
    require(isinstance(approval,dict) and approval.get("version")=="CRO_REBALANCE_RESEARCH_V1" and approval.get("approval_status")=="APPROVED_RESEARCH_ONLY","REBALANCE_APPROVAL_MISSING")
    meta=(row.get("stock_meta") or {}).get("__portfolio_rebalance__") or {}
    require(meta.get("target_vector_complete") is True and meta.get("target_sync_status")=="COMPLETE_DELEGATED_TARGET_SYNCED","REBALANCE_TARGET_INCOMPLETE")
    target=meta.get("target_weights_pct")
    target_cash=meta.get("cash_target_weight_pct")
    require(isinstance(target,dict) and bool(target) and all(isinstance(t,str) and t and number(w) and 0<=w<=100 for t,w in target.items()) and number(target_cash) and 0<=target_cash<=100 and abs(math.fsum(target.values())+target_cash-100)<=1e-7,"REBALANCE_TARGET_INCOMPLETE")
    target_source={k:meta.get(k) for k in ("target_weights_pct","cash_target_weight_pct","target_weight_source","target_source_generated_at","target_source_mode")}
    require(meta.get("target_weight_source")=="dual_blend_cloud_target_and_v105_native_target" and approval.get("target_sha256")==digest(target_source),"REBALANCE_TARGET_HASH_MISMATCH")
    approved=stamp(approval.get("approved_at"));expires=stamp(approval.get("expires_at"));captured=stamp(anchor.get("captured_at"))
    require(stamp(meta.get("target_source_generated_at"))<=approved<=captured<=now<=expires,"REBALANCE_APPROVAL_TIME_INVALID")
    band=approval.get("band_pp");cost=approval.get("cost_bps");turn=approval.get("max_one_way_turnover_pct")
    floor=approval.get("buffer_floor_pct");add_disabled=approval.get("add_disabled")
    require(all(number(v) for v in (band,cost,turn,floor)) and .5<=band<=10 and 0<=cost<=1000 and 0<=turn<=100 and 0<=floor<=80 and type(add_disabled) is bool,"REBALANCE_CONSTRAINTS_INVALID")
    # The saved UI liquidity setting is percent; do not assume a default.
    require(number(settings.get("liquidityBufferRatio")) and settings["liquidityBufferRatio"]==floor and approval.get("buffer_tickers")==["BOXX","SHY"],"REBALANCE_BUFFER_POLICY_MISMATCH")
    try:configured_cost=int(os.environ["AGENT_SHADOW_COST_BPS"])
    except (KeyError,ValueError):raise Blocked("REBALANCE_COST_POLICY_MISMATCH") from None
    require(cost==configured_cost,"REBALANCE_COST_POLICY_MISMATCH")
    # Explicit research policy on total NAV, including cash; never invent targets for current holdings.
    require(set(values)<=set(target) and set(target)<=set(values)|{"BOXX","SHY"} and len(target)<=39,"REBALANCE_UNIVERSE_MISMATCH")
    rows=[{"ticker":t,"currentWeightPct":values.get(t,0)/nav*100,"targetWeightPct":target[t]} for t in sorted(target)]
    current_buffer=sum(values.get(t,0) for t in ("BOXX","SHY"))/nav*100
    return {"rows":rows,"bandPp":band,"addDisabled":add_disabled,"targetCashPct":target_cash,"bufferFloorPct":floor,"currentBufferPct":current_buffer,"costBps":cost,"turnoverCapPct":turn,"bufferTickers":["BOXX","SHY"],"policy_sha256":digest(approval),"target_sha256":digest(target_source),"anchor_sha256":digest(anchor)}

def rebalance_candidate(row,anchor,now):
    inp=rebalance_input(row,anchor,now)
    cmd=["node",str(Path(__file__).with_name("cro_policy_candidate_v1869.mjs"))]
    p=subprocess.run(cmd,input=json.dumps(inp,allow_nan=False),capture_output=True,text=True,timeout=20,check=True)
    result=json.loads(p.stdout)
    require(result.get("execution_permission") is False and result.get("research_only") is True,"REBALANCE_CALCULATION_FAILED")
    return result

def mc_inputs(parent,detail,anchor,nav_date,now):
    from monte_carlo_acceptance import panel_inputs,CASH
    from monte_carlo_research import SHORT_MIN_WEEKS
    values,nav,cash=anchor_values(anchor)
    require(parent.get("nav_as_of")==nav_date,"MC_NAV_DATE_MISMATCH")
    captured=stamp(anchor.get("captured_at"))
    from performance_ops_v108 import base_stamp
    require(captured<=stamp(base_stamp(parent))<=now and stamp(detail["panel"].get("observed_at"))<=now,"MC_SOURCE_TIME_INVALID")
    dates,r,w,holdings,assets,ex=panel_inputs(parent,detail,minimum=SHORT_MIN_WEEKS)
    require(ex.get("basis")=="VALID_AUTOMATED_CAPTURE" and abs(ex["model_nav_twd"]-nav)<=.01,"MC_ANCHOR_VALUE_MISMATCH")
    require(set(values)=={h["ticker"] for h in holdings},"MC_ANCHOR_UNIVERSE_MISMATCH")
    marks={a["id"]:a for a in anchor["holdings"]}
    require(all(abs(h["market_value_twd"]-values[h["ticker"]])<=.01 and abs(h["weight"]-values[h["ticker"]]/nav)<=1e-10 and h["currency"]==marks[h["ticker"]]["currency"] and h.get("instrument_id")==marks[h["ticker"]]["provider_symbol"] and a.get("provider_symbol")==marks[h["ticker"]]["provider_symbol"] for h,a in zip(holdings,assets)),"MC_ANCHOR_VALUE_MISMATCH")
    ch=[h for h in ex["holdings"] if h["ticker"]==CASH]
    require(len(ch)==1 and abs(ch[0]["market_value_twd"]-cash)<=.01,"MC_ANCHOR_VALUE_MISMATCH")
    return dates,r,w,holdings,assets,ex

def mc_candidate(parent,detail,anchor,nav_date,now):
    import numpy as np
    import monte_carlo_research as mc
    from monte_carlo_acceptance import legacy_policy
    from cro_legacy_jump_v18610 import simulate_jump_diffusion_tail
    dates,r,w,holdings,assets,ex=mc_inputs(parent,detail,anchor,nav_date,now)
    # Reuse existing research models, with the same existing log-jump scenario conversion.
    spec=[legacy_policy(h["ticker"],h["bucket"]) for h in holdings]
    log_spec=[[a,math.log1p(b),c/(1+b)] for a,b,c in spec]
    minimum=mc.MIN_WEEKS if len(dates)>=mc.MIN_WEEKS else mc.SHORT_MIN_WEEKS
    result=mc.simulate(dates,r,w,nav_date,models=("NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS"),minimum=minimum,horizon=13,n_sims=20000,seed=42,jump_specs=log_spec)
    require(result.get("status")=="RESEARCH_ONLY" and result.get("execution_permission") is False,"MC_MODEL_UNAVAILABLE")
    require(all(number(m["tail"]["0.95"]["var_loss"]) and number(m["tail"]["0.95"]["es_loss"]) and m["tail"]["0.95"]["es_loss"]>=m["tail"]["0.95"]["var_loss"]-1e-12 for m in result["models"].values()),"MC_MODEL_UNAVAILABLE")
    output={"research_only":True,"execution_permission":False,"nav_date":nav_date,"sample_weeks":len(dates),"panel_sha256":digest(detail["panel"]),"anchor_sha256":digest(anchor),"mc_input_sha256":result["input_sha256"],"mc":result}
    try:
        output["legacy_jump"]=legacy_jump_candidate(r,w,holdings)
        output["legacy_basis"]="TWD_CURRENT_WEIGHT_RISKY_SLEEVE_PROXY_NOT_BROWSER_CACHE_PARITY"
    except Exception:
        output["legacy_error"]="CRO_JUMP_MODEL_UNAVAILABLE"
    return output

def legacy_jump_candidate(r,w,holdings,*,audit_sink=None):
    import numpy as np
    from cro_legacy_jump_v18610 import simulate_jump_diffusion_tail
    # Same legacy backend implementation, deliberately DIFFERENT return input from legacy browser cache:
    # TWD current-weight risky sleeve only, excluding cash, no fitted jump claims.
    weights=np.asarray(w,dtype=float);s=r@(weights/weights.sum())
    require(np.isfinite(s).all() and float(s.std(ddof=1))>0,"CRO_JUMP_SAMPLE_INVALID")
    tickers=[h["ticker"] for h in holdings]
    meta={h["ticker"]:{"category":"加密貨幣" if h["bucket"]=="crypto" else h.get("category","")} for h in holdings}
    jump=simulate_jump_diffusion_tail(s,tickers,dict(zip(tickers,w)),meta,horizon_weeks=13,n_sims=20000,seed=42,audit_sink=audit_sink)
    require(all(number(jump.get(k)) for k in ("jd_var95","jd_es95","jd_crash_prob")) and jump["jd_es95"]<=jump["jd_var95"] and 0<=jump["jd_crash_prob"]<=100,"CRO_JUMP_MODEL_UNAVAILABLE")
    return jump

def private_mc_detail(row, *, source_recheck=None):
    # Use the exact parent already read by Shadow, with hash-verified chunks and recheck.
    if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    from build_performance_attribution import read_prior_econometrics
    require(str(q.PORTFOLIO_ROW_ID)=="1" and q.SUPABASE_TABLE=="portfolio_db","MC_SOURCE_SCOPE_INVALID")
    parent=row.get("performance_attribution")
    require(isinstance(parent,dict),"MC_PRIVATE_DETAIL_UNAVAILABLE")
    fingerprint=hashlib.sha256(json.dumps({k:row.get(k) for k in ("ledger_data","history_data","attribution_benchmark_policy")},sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    require((parent.get("production_diagnostics") or {}).get("source_fingerprint")==fingerprint,"MC_PARENT_SOURCE_HASH_MISMATCH")
    client=q.connect_supabase()
    detail=read_prior_econometrics(client,row,1)
    require(isinstance(detail,dict),"MC_PRIVATE_DETAIL_UNAVAILABLE")
    if source_recheck is None:
        current=q.fetch_portfolio_row(client)
        require(all(current.get(k)==row.get(k) for k in ("ledger_data","history_data","attribution_benchmark_policy","performance_attribution")),"MC_SOURCE_CHANGED")
    else:
        require(source_recheck(client,row) is True,"MC_SOURCE_CHANGED")
    return row["performance_attribution"],detail

def diagnose(row,anchor,nav_date,now,*,run_mc=False):
    out={}
    try:
        rb=rebalance_candidate(row,anchor,now)
        out["REBALANCE"]={"status":rb["status"],"reason":rb["reason"],"input_sha256":digest({k:rb[k] for k in ("policy_sha256","target_sha256","anchor_sha256")}),"result_sha256":digest(rb)}
    except Blocked as e:out["REBALANCE"]={"status":"BLOCKED","reason":str(e)}
    except Exception:out["REBALANCE"]={"status":"BLOCKED","reason":"REBALANCE_CALCULATION_FAILED"}
    if not run_mc:
        for k in ("MONTE_CARLO","JUMP_STRESS"):out[k]={"status":"NOT_RUN","reason":"MC_CANDIDATE_NOT_REQUESTED"}
        return out
    try:
        parent,detail=private_mc_detail(row)
        result=mc_candidate(parent,detail,anchor,nav_date,now)
        out["MONTE_CARLO"]={"status":"CANDIDATE_PASS","reason":"MC_CURRENT_VINTAGE_PROXY","sample_weeks":result["sample_weeks"],"input_sha256":result["mc_input_sha256"],"result_sha256":digest(result["mc"])}
        out["JUMP_STRESS"]={"status":"CANDIDATE_PASS","reason":"CRO_JUMP_INPUT_PARITY_PENDING","sample_weeks":result["sample_weeks"],"input_sha256":digest({"mc_input":result["mc_input_sha256"],"anchor":result["anchor_sha256"],"basis":result["legacy_basis"]}),"result_sha256":digest(result["legacy_jump"])} if "legacy_jump" in result else {"status":"BLOCKED","reason":"CRO_JUMP_MODEL_UNAVAILABLE"}
    except Exception as e:
        reason=str(e) if isinstance(e,Blocked) else "MC_SOURCE_OR_MODEL_UNAVAILABLE"
        # Normalize known existing panel eligibility exceptions without leaking raw payloads.
        try:
            from monte_carlo_acceptance import Blocked as MCBlocked,public_code
            if isinstance(e,MCBlocked):reason=public_code(str(e))
        except Exception:pass
        for k in ("MONTE_CARLO","JUMP_STRESS"):out[k]={"status":"BLOCKED","reason":reason}
    return out
