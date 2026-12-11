"""Explicit owner policy versions and comparison to the published ECON MC result.
No policy writes, no provider calls, no historical PIT or independent browser calculation claim.
"""
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path
from cro_policy_mc_binding_v1869 import Blocked, require, digest, stamp, mc_inputs, mc_candidate, private_mc_detail, rebalance_candidate

TABLE="agent_rebalance_policy_v1869"
MODELS=("NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS")
TARGET_KEYS=("target_weights_pct","cash_target_weight_pct","target_weight_source","target_source_generated_at","target_source_mode")

def apply_policy_version(row,record):
    """Never fall back to mutable settings when no current version exists."""
    settings={**(row.get("settings") or {})}
    settings.pop("cro_rebalance_policy_v1869",None)
    if not record or record.get("action")!="APPROVE":
        raise Blocked("REBALANCE_APPROVAL_MISSING")
    p=record.get("policy")
    require(isinstance(p,dict),"REBALANCE_APPROVAL_MISSING")
    meta=(row.get("stock_meta") or {}).get("__portfolio_rebalance__") or {}
    target={k:meta.get(k) for k in TARGET_KEYS}
    require(isinstance(p.get("target"),dict) and digest(p["target"])==digest(target),"REBALANCE_TARGET_HASH_MISMATCH")
    # Database timestamp, never browser-supplied approval timestamp.
    settings["cro_rebalance_policy_v1869"]={**{k:p.get(k) for k in ("expires_at","band_pp","cost_bps","max_one_way_turnover_pct","buffer_floor_pct","buffer_tickers","add_disabled")},"version":"CRO_REBALANCE_RESEARCH_V1","approval_status":"APPROVED_RESEARCH_ONLY","target_sha256":digest(target),"approved_at":record["created_at"],"policy_revision":str(record["id"])}
    return {**row,"settings":settings}

def read_policy(row):
    from uuid import UUID
    import update_stock_meta as q
    owner=str(UUID(os.environ["CRO_COUNTERFACTUAL_OWNER_UID"]))
    if row.get("user_id") is not None:require(str(row["user_id"])==owner,"OWNER_MISMATCH")
    require(str(q.PORTFOLIO_ROW_ID)=="1" and q.SUPABASE_TABLE=="portfolio_db","MC_SOURCE_SCOPE_INVALID")
    try:
        rows=q.connect_supabase().table(TABLE).select("id,owner_id,created_at,action,policy").eq("owner_id",owner).order("id",desc=True).limit(1).execute().data
    except Exception:
        raise Blocked("POLICY_VERSION_READ_UNAVAILABLE") from None
    require(isinstance(rows,list) and len(rows)<=1,"POLICY_VERSION_READ_UNAVAILABLE")
    if rows:require(rows[0].get("owner_id")==owner,"OWNER_MISMATCH")
    return apply_policy_version(row,rows[0] if rows else None)

def close_tree(a,b):
    # Comparison of the complete per-model outputs, not rounded UI values.
    if type(a) is bool or type(b) is bool:return type(a) is type(b) and a==b
    if type(a) in (int,float) and type(b) in (int,float):
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-10)
    if isinstance(a,dict) and isinstance(b,dict):return a.keys()==b.keys() and all(close_tree(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(close_tree(x,y) for x,y in zip(a,b))
    return type(a) is type(b) and a==b

def jump_reference_key(panel_hash,assets,weights):
    return digest({"panel_sha256":panel_hash,"assets":assets,"weights":weights,
        "basis":"TWD_CURRENT_WEIGHT_RISKY_SLEEVE_PROXY_NOT_BROWSER_CACHE_PARITY",
        "horizon":13,"seed":42,"simulation_count":20000})

def reference_audit_sink(audits):
    def sink(name,witness,terminal,drawdown,expected):
        # Full arrays stay in the worker; only eight path witnesses reach the private report.
        payload={"witness":witness,"terminal":terminal.tolist(),"drawdown":drawdown.tolist(),"expected":expected}
        try:
            p=subprocess.run(["node",str(Path(__file__).with_name("cro_path_audit_v18612.mjs"))],
                input=json.dumps(payload,allow_nan=False),capture_output=True,text=True,timeout=20)
            matched=p.returncode==0 and p.stdout=="PASS"
        except (OSError,subprocess.SubprocessError):matched=False
        audits[name]={"witness":witness,"full_reducer_match":matched}
    return sink

def legacy_audit_sink(out):
    def sink(shocks,terminal,expected):
        # Full shocks/terminal arrays are transient worker memory only.
        matched=False
        try:
            payload={"shocks":shocks,"terminal":terminal,"expected":expected}
            p=subprocess.run(["node",str(Path(__file__).with_name("cro_jump_audit_v18613.mjs"))],
                input=json.dumps(payload,allow_nan=False),capture_output=True,text=True,timeout=30)
            matched=p.returncode==0 and p.stdout=="PASS"
        except (OSError,ValueError,subprocess.SubprocessError):pass
        out.update(version="LEGACY_JUMP_SAME_SHOCK_V1",simulation_count=20000,full_path_match=matched,
            witness={"drift":shocks["drift"],"sigma":shocks["sigma"],
                     "steps":[{"z":x["z"][:8],"jump":x["jump"][:8]} for x in shocks["steps"]]},
            terminal=terminal[:8])
    return sink

def build_reference(parent,detail):
    """Publish the narrow same-input reference, without full retrospective MC."""
    from monte_carlo_history import select_history
    from monte_carlo_acceptance import panel_inputs,legacy_policy
    import monte_carlo_research as mc
    selected,_=select_history(parent,detail,panel_inputs)
    require(selected is not None,"INSUFFICIENT_COMMON_HISTORY")
    panel,(dates,r,w,holdings,assets,ex)=selected
    require(ex.get("basis")=="VALID_AUTOMATED_CAPTURE","MC_ANCHOR_VALUE_MISMATCH")
    specs=[legacy_policy(h["ticker"],h["bucket"]) for h in holdings]
    log_specs=[[a,math.log1p(b),c/(1+b)] for a,b,c in specs]
    audits={}
    sim=mc.simulate(dates,r,w,dates[-1],models=MODELS,minimum=mc.MIN_WEEKS if len(dates)>=mc.MIN_WEEKS else mc.SHORT_MIN_WEEKS,horizon=13,n_sims=20000,seed=42,jump_specs=log_specs,audit_sink=reference_audit_sink(audits))
    sim["ordered_assets"]=[a["asset_id"] for a in assets]
    sim["ordered_weights"]=w
    panel_hash=hashlib.sha256(json.dumps(panel,sort_keys=True,allow_nan=False).encode()).hexdigest()
    ref={"version":"AGENT_MC_REFERENCE_V18610","status":sim["status"],"research_only":True,"execution_permission":False,"source":{"panel_sha256":panel_hash},"simulation":sim,
        "browser_audit":{"version":"SAME_SHOCK_PATH_WITNESS_V1","input_sha256":sim["input_sha256"],"simulation_count":20000,"models":audits}}
    try:
        from cro_policy_mc_binding_v1869 import legacy_jump_candidate
        jump_audit={}
        legacy=legacy_jump_candidate(r,w,holdings,audit_sink=legacy_audit_sink(jump_audit))
        key=jump_reference_key(panel_hash,sim["ordered_assets"],w)
        ref["legacy_jump_reference"]={"input_sha256":key,"result":legacy,
            "audit":{**jump_audit,"input_sha256":key} if jump_audit else {"status":"BLOCKED"}}
    except Exception:
        ref["legacy_jump_reference"]={"status":"BLOCKED"}
    return ref

def compare_published(parent,panel,candidate,assets,weights):
    report=parent.get("agent_mc_reference_v18610") or parent.get("monte_carlo_research") or {}
    stored=report.get("simulation") or {}
    sim=candidate["mc"]
    require(report.get("research_only") is True and report.get("execution_permission") is False and stored.get("execution_permission") is False,"MC_PUBLISHED_REPORT_UNAVAILABLE")
    panel_hash=hashlib.sha256(json.dumps(panel,sort_keys=True,allow_nan=False).encode()).hexdigest()
    require((report.get("source") or {}).get("panel_sha256")==panel_hash,"MC_PUBLISHED_PANEL_MISMATCH")
    keys=("version","input_sha256","as_of","sample_weeks","minimum_weeks","asset_count","cash_weight","horizon_weeks","simulation_count","seed","numpy_version","scipy_version","shrinkage","student_df","basis","drift")
    require(all(k in sim and k in stored and close_tree(stored[k],sim[k]) for k in keys),"MC_PUBLISHED_INPUT_MISMATCH")
    require(stored.get("ordered_assets")==assets and close_tree(stored.get("ordered_weights"),weights),"MC_PUBLISHED_INPUT_MISMATCH")
    passed={}
    for name in MODELS:
        a=(stored.get("models") or {}).get(name);b=(sim.get("models") or {}).get(name)
        passed[name]=bool(isinstance(a,dict) and isinstance(b,dict) and a.get("status")==b.get("status")=="RESEARCH_ONLY" and close_tree(a,b))
    return passed

def governed_check(row,anchor,nav_date,now,*,preview_sources=None):
    """Refresh only on the existing eligible live run or explicit dry run.
    No candidate is promoted to ranking; a cross-report match is not browser replay.
    """
    out={}
    try:
        approved=read_policy(row)
        plan=rebalance_candidate(approved,anchor,now)
        out["REBALANCE"]={"status":plan["status"],"reason":plan["reason"],"input_sha256":digest({k:plan[k] for k in ("policy_sha256","target_sha256","anchor_sha256")}),"result_sha256":digest(plan)}
    except Blocked as e:out["REBALANCE"]={"status":"BLOCKED","reason":str(e)}
    except Exception:out["REBALANCE"]={"status":"BLOCKED","reason":"REBALANCE_CALCULATION_FAILED"}
    try:
        parent,detail=private_mc_detail(row)
        if preview_sources is not None:preview_sources['detail']=detail
        try:
            from mc_optimizer_governance import shadow_evidence
            out["MC_ALLOC_SHADOW"]=shadow_evidence(parent,detail,nav_date)
        except Exception:
            out["MC_ALLOC_SHADOW"]={"status":"BLOCKED","reason":"OPTIMIZER_SOURCE_UNAVAILABLE_OR_STALE"}
        from monte_carlo_history import select_history
        from monte_carlo_acceptance import panel_inputs
        selected,_=select_history(parent,detail,panel_inputs)
        require(selected is not None,"INSUFFICIENT_COMMON_HISTORY")
        panel,_=selected
        selected_detail={**detail,"panel":panel}
        checked_inputs=mc_inputs(parent,selected_detail,anchor,nav_date,now)
        _,_,w,_,assets,_=checked_inputs
        try:
            from mc_optimizer_cro_candidates_v211 import verify as verify_penalty
            out["MC_ALLOC_PENALTY_SHADOW"]=verify_penalty(parent,detail,nav_date,selected=(panel,checked_inputs))
        except Exception:out["MC_ALLOC_PENALTY_SHADOW"]={"status":"BLOCKED","reason":"OPTIMIZER_PENALTY_SOURCE_OR_REPLAY_UNAVAILABLE"}
        result=mc_candidate(parent,selected_detail,anchor,nav_date,now)
        out["MONTE_CARLO"]={"status":"CANDIDATE_PASS","reason":"MC_CURRENT_VINTAGE_PROXY","sample_weeks":result["sample_weeks"],"input_sha256":result["mc_input_sha256"],"result_sha256":digest(result["mc"])}
        if "legacy_jump" in result:
            out["JUMP_STRESS"]={"status":"CANDIDATE_PASS","reason":"CRO_JUMP_INPUT_PARITY_PENDING","sample_weeks":result["sample_weeks"],"input_sha256":digest({"mc_input":result["mc_input_sha256"],"anchor":result["anchor_sha256"],"basis":result["legacy_basis"]}),"result_sha256":digest(result["legacy_jump"])}
        else:out["JUMP_STRESS"]={"status":"BLOCKED","reason":"CRO_JUMP_MODEL_UNAVAILABLE"}
        try:
            checks=compare_published(parent,panel,result,[a["asset_id"] for a in assets],w)
            out["MC_PARITY"]={"status":"CANDIDATE_PASS" if all(checks.values()) else "BLOCKED","reason":"MC_PUBLISHED_REPLAY_MATCH" if all(checks.values()) else "MC_PUBLISHED_NUMERIC_MISMATCH","sample_weeks":result["sample_weeks"]}
        except Blocked as e:out["MC_PARITY"]={"status":"BLOCKED","reason":str(e)}
        ref=parent.get("agent_mc_reference_v18610") or {}
        audit=ref.get("browser_audit") or {}
        reducer_ok=out["MC_PARITY"]["status"]=="CANDIDATE_PASS" and audit.get("version")=="SAME_SHOCK_PATH_WITNESS_V1" and audit.get("input_sha256")==result["mc_input_sha256"] and audit.get("simulation_count")==20000 and all((audit.get("models") or {}).get(k,{}).get("full_reducer_match") is True for k in MODELS)
        out["MC_REDUCER"]={"status":"CANDIDATE_PASS" if reducer_ok else "BLOCKED","reason":"MC_FULL_JS_REDUCER_MATCH" if reducer_ok else "MC_FULL_JS_REDUCER_UNAVAILABLE","sample_weeks":result["sample_weeks"]}
        legacy=ref.get("legacy_jump_reference") or {}
        key=jump_reference_key(hashlib.sha256(json.dumps(panel,sort_keys=True,allow_nan=False).encode()).hexdigest(),[a["asset_id"] for a in assets],w)
        jump_ok=out["MC_PARITY"]["status"]=="CANDIDATE_PASS" and "legacy_jump" in result and legacy.get("input_sha256")==key and close_tree(legacy.get("result"),result["legacy_jump"])
        out["JUMP_PARITY"]={"status":"CANDIDATE_PASS" if jump_ok else "BLOCKED","reason":"CRO_JUMP_PUBLISHED_REPLAY_MATCH" if jump_ok else "CRO_JUMP_PUBLISHED_REPLAY_REQUIRED","sample_weeks":result["sample_weeks"]}
    except Exception as e:
        reason=str(e) if isinstance(e,Blocked) else "MC_SOURCE_OR_MODEL_UNAVAILABLE"
        try:
            from monte_carlo_acceptance import Blocked as MCBlocked,public_code
            if isinstance(e,MCBlocked):reason=public_code(str(e))
        except Exception:pass
        for k in ("MONTE_CARLO","JUMP_STRESS","MC_PARITY"):out[k]={"status":"BLOCKED","reason":reason}
    out.setdefault("MC_ALLOC_PENALTY_SHADOW",{"status":"BLOCKED","reason":"OPTIMIZER_PENALTY_SOURCE_OR_REPLAY_UNAVAILABLE"})
    out.setdefault("MC_ALLOC_SHADOW",{"status":"BLOCKED","reason":"OPTIMIZER_SOURCE_UNAVAILABLE_OR_STALE"})
    out.setdefault("MC_REDUCER",{"status":"BLOCKED","reason":"MC_FULL_JS_REDUCER_UNAVAILABLE"})
    out.setdefault("JUMP_PARITY",{"status":"BLOCKED","reason":"CRO_JUMP_PUBLISHED_REPLAY_REQUIRED"})
    # Promotion gates are explicit and fail closed. The published replay is not
    # a browser simulation; the legacy CRO jump uses a distinct risky-sleeve basis.
    out["MC_PROMOTION"]={"status":"BLOCKED","reason":"MC_BROWSER_NUMERICAL_PARITY_PENDING" if out["MC_PARITY"]["status"]=="CANDIDATE_PASS" else "MC_PUBLISHED_PARITY_REQUIRED"}
    out["JUMP_PROMOTION"]={"status":"BLOCKED","reason":"CRO_JUMP_INPUT_PARITY_PENDING"}
    return out
