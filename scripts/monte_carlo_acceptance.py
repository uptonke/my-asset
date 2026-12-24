"""MC 2.4.1: read-only acceptance on private, fixed-weight research inputs."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import json
import math
import os
from pathlib import Path
import time

import numpy as np
import monte_carlo_research as mc

CASH="__TWD_CASH__"
VERSION="MC 2.7.11c"

# Only fixed operational categories, never raw exceptions or report values.
PUBLIC_CODES=frozenset({
    "INVALID_RESEARCH_CONTRACT","PANEL_VALIDATION_FAILED",
    "PANEL_EXPOSURE_DATE_MISMATCH","UNKNOWN_EXPOSURE_BASIS",
    "INVALID_HOLDINGS","MISSING_CASH","INVALID_WEIGHTS",
    "WEIGHT_SUM_MISMATCH","MODEL_NAV_MISMATCH","WEIGHT_VALUE_MISMATCH",
    "NO_RISKY_ASSETS","ACTIVE_ASSET_IDENTITY_OR_CURRENCY_UNVERIFIED",
    "INSUFFICIENT_COMMON_HISTORY","INVALID_SIMULATION_INPUT",
    "ZERO_PORTFOLIO_VARIANCE","PRIVATE_PARENT_MISSING",
    "PARENT_SNAPSHOT_STALE","PRIVATE_DETAIL_UNAVAILABLE",
    "PRIVATE_SOURCE_CHANGED_DURING_READ","PRIVATE_CONFIGURATION_UNAVAILABLE",
    "PRIVATE_CONNECTION_FAILED","PRIVATE_ROW_READ_FAILED",
    "PRIVATE_SOURCE_PARSE_FAILED","PRIVATE_DETAIL_READ_FAILED",
    "PRIVATE_SOURCE_RECHECK_FAILED","PANEL_INPUT_FAILED",
    "SIMULATION_FAILED","MODEL_UNAVAILABLE","CLIPPING_AUDIT_FAILED",
    "UNCLIPPED_PATH_INVALID","MODEL_AND_CLIPPING_INCOMPLETE",
    "PRIVATE_LOAD_FAILED","PRIVATE_OUTPUT_FAILED","UNKNOWN_FAILURE",
    "SHORT_HISTORY_RESEARCH_ONLY","SHORT_HISTORY_MODELS_INCOMPLETE","EXTENDED_PANEL_OVERLAP_CONFLICT",
    "COVARIANCE_RESEARCH_INCOMPLETE",
})


def public_code(value):
    return value if isinstance(value,str) and value in PUBLIC_CODES else "UNKNOWN_FAILURE"


class Blocked(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Blocked(reason)


def panel_inputs(parent, detail, *, minimum=mc.MIN_WEEKS):
    from econometrics_panel import validate_panel
    require(parent.get("execution_permission") is False and
            detail.get("status")=="RESEARCH_ONLY" and
            detail.get("execution_permission") is False and
            detail.get("research_only") is True, "INVALID_RESEARCH_CONTRACT")
    panel=detail["panel"]
    try:
        validate_panel(panel)
    except Exception as exc:
        raise Blocked("PANEL_VALIDATION_FAILED") from exc
    ex=parent.get("portfolio_risk",{}).get("exposure",{})
    as_of=parent.get("nav_as_of")
    require(ex.get("as_of")==as_of and panel["timestamps"][-1]==as_of,
            "PANEL_EXPOSURE_DATE_MISMATCH")
    require(ex.get("basis") in ("VALID_AUTOMATED_CAPTURE","RECONSTRUCTED_LEDGER"),
            "UNKNOWN_EXPOSURE_BASIS")
    holdings=ex.get("holdings",[])
    require(bool(holdings) and len({h["ticker"] for h in holdings})==len(holdings),
            "INVALID_HOLDINGS")
    require(sum(h["ticker"]==CASH for h in holdings)==1,"MISSING_CASH")
    require(all(math.isfinite(h["weight"]) and h["weight"]>=0 and
                math.isfinite(h["market_value_twd"]) and h["market_value_twd"]>=0
                for h in holdings),"INVALID_WEIGHTS")
    require(math.isclose(sum(h["weight"] for h in holdings),1,abs_tol=1e-10),
            "WEIGHT_SUM_MISMATCH")
    nav=ex["model_nav_twd"]
    require(math.isfinite(nav) and nav>0 and math.isclose(
        sum(h["market_value_twd"] for h in holdings),nav,rel_tol=1e-10),
        "MODEL_NAV_MISMATCH")
    require(all(math.isclose(h["market_value_twd"]/nav,h["weight"],abs_tol=1e-10)
                for h in holdings),"WEIGHT_VALUE_MISMATCH")
    active=sorted([h for h in holdings if h["ticker"]!=CASH and h["weight"]>0],
                  key=lambda h:h["ticker"])
    require(bool(active),"NO_RISKY_ASSETS")
    assets=[]
    for h in active:
        matches=[a for a in panel["assets"] if a["kind"]=="asset" and a["ticker"]==h["ticker"]]
        require(len(matches)==1 and matches[0]["identity_status"]=="VERIFIED_PROVIDER_ID" and
                matches[0]["currency"]==h["currency"],"ACTIVE_ASSET_IDENTITY_OR_CURRENCY_UNVERIFIED")
        assets.append(matches[0])
    ids=[a["asset_id"] for a in assets]
    records={}
    for raw in panel["rows"]:
        r=dict(zip(panel["columns"],raw))
        if r["asset_id"] in ids:
            records[(r["asset_id"],r["timestamp"])]=r["twd_total_return_proxy"]
    # Last contiguous common block only. Never drop holdings, bridge gaps, or move the as-of.
    dates=[]
    rows=[]
    for d in reversed(panel["timestamps"]):
        v=[records.get((a,d)) for a in ids]
        if any(z is None or not math.isfinite(z) or z<=-1 for z in v):
            break
        dates.append(d);rows.append(v)
    dates.reverse();rows.reverse()
    require(len(dates)>=minimum,"INSUFFICIENT_COMMON_HISTORY")
    w=[h["weight"] for h in active]
    r=np.asarray(rows,dtype=float).reshape(len(dates),len(w))
    if minimum:
        try:
            mc.prepare(dates,r,w,as_of,minimum=minimum)
        except ValueError as exc:
            raise Blocked("INVALID_SIMULATION_INPUT") from exc
    return dates,r,w,active,assets,ex


def legacy_policy(ticker,bucket):
    # Reproduce class assumptions of main.py, not empirical estimates.
    t=ticker.strip().upper()
    if t in {"SHY","BOXX"}:return [.4,-.03,.02]
    if t=="USMV":return [.7,-.05,.03]
    if bucket=="crypto" or t.endswith("-USD") or "BTC" in t or "ETH" in t or t in {"SSO","00631L","00675L"}:
        return [2.,-.18,.08]
    return [1.2,-.10,.05]


def clipping_audit(r,w,specs,horizon,n_sims,seed):
    """Paired simple-return legacy-style sensitivity, not production parity."""
    rng=np.random.default_rng(seed)
    series=r@w
    sigma=float(series.std(ddof=1))
    require(sigma>0,"ZERO_PORTFOLIO_VARIANCE")
    j=np.asarray(specs,dtype=float)
    lam=j[:,0]/52
    mean=j[:,1];std=j[:,2]
    drift=float(series.mean()-np.dot(w,lam*mean))
    clipped=np.ones(n_sims);raw=np.ones(n_sims)
    low=high=invalid=0
    valid=np.ones(n_sims,dtype=bool)
    for _ in range(horizon):
        jump=np.zeros(n_sims)
        for i in range(len(w)):
            k=rng.poisson(lam[i],n_sims)
            mask=k>0
            jump[mask]+=w[i]*(k[mask]*mean[i]+np.sqrt(k[mask])*std[i]*rng.normal(size=mask.sum()))
        z=drift+sigma*rng.normal(size=n_sims)+jump
        low+=int(np.count_nonzero(z<-.95))
        high+=int(np.count_nonzero(z>3))
        invalid+=int(np.count_nonzero(z<=-1))
        valid &= z>-1
        clipped*=1+np.clip(z,-.95,3.)
        raw[valid]*=1+z[valid]
    def tail(x):
        return mc.risk_metrics(x-1,np.zeros(len(x)))["tail"]
    return {"basis":"SAME_TWD_PROXY_FIXED_WEIGHTS_LEGACY_STYLE_SIMPLE_RETURN_NOT_LIVE_PARITY",
            "clipped_lower_steps":low,"clipped_upper_steps":high,
            "nonpositive_gross_steps":invalid,"invalid_unclipped_paths":int((~valid).sum()),
            "total_steps":horizon*n_sims,"clipped_tail":tail(clipped),
            "unclipped_tail":tail(raw) if valid.all() else None,
            "note":"Unclipped tail unavailable if any path has nonpositive gross return; no surviving-path bias."}


def risk_comparison_chart(simulation,conditional):
    """Presentation only: common signed scale, one-sided when all losses are nonnegative."""
    rows=[]
    for label,group in (("BASE",simulation.get("models",{})),("CONDITIONAL",conditional.get("models",{}))):
        for name,record in group.items():
            if record.get("status") not in ("RESEARCH_ONLY","DEGENERATES_TO_EWMA"):continue
            t=record.get("tail",{}).get("0.95",{})
            v,e=t.get("var_loss"),t.get("es_loss")
            if all(isinstance(x,(int,float)) and math.isfinite(x) for x in (v,e)):
                rows.append({"name":name,"group":label,"var95":v,"es95":e})
    bound=max((abs(row[k]) for row in rows for k in ("var95","es95")),default=0.)
    bound=math.ceil(bound*100)/100 if bound else .01
    signed=any(row[k]<0 for row in rows for k in ("var95","es95"))
    zero=50. if signed else 0.
    span=50. if signed else 100.
    labels={"NORMAL_SAMPLE":"Normal Sample","NORMAL_SHRINK":"Normal Shrink",
            "STUDENT_T_SHRINK":"Student-t","JUMP_STRESS":"Jump Stress",
            "GARCH_NORMAL":"GARCH Normal","GARCH_T":"GARCH-t",
            "FHS_EWMA_BLOCK":"FHS EWMA",
            "EWMA_SHRINK_0":"EWMA 0%","EWMA_SHRINK_0.25":"EWMA 25%",
            "EWMA_SHRINK_0.5":"EWMA 50%","EWMA_SHRINK_1":"EWMA 100%",
            "HYBRID_NORMAL_EWMA_SHRINK_0.25":"Hybrid Normal 25%",
            "HYBRID_T_EWMA_SHRINK_0.25":"Hybrid t 25%"}
    for row in rows:
        row["label"]=labels.get(row["name"],row["name"])
        for key in ("var95","es95"):
            width=min(span,span*abs(row[key])/bound)
            row[key+"_width"]=width
            row[key+"_left"]=zero-width if row[key]<0 else zero
    return {"rows":rows,"axis_abs_max":bound,"signed_axis":signed,"zero_position":zero,
            "basis":"SAME_HORIZON_SCENARIO_ESTIMATES_NOT_MODEL_RANKING"}


def build(parent,detail,*,n_sims=20000,horizon=13,seed=42,backtesting=False,origin_budget=104,innovation_diagnostics=False):
    out={"version":VERSION,"status":"BLOCKED","research_only":True,
         "execution_permission":False,"trade_signal_enabled":False}
    out["parameters"]={"horizon_weeks":horizon,"simulation_count":n_sims,"seed":seed,
                       "confidence_levels":list(mc.LEVELS),"full_minimum_weeks":mc.MIN_WEEKS,
                       "short_minimum_weeks":mc.SHORT_MIN_WEEKS}
    started=time.perf_counter()
    stage="PANEL_INPUT_FAILED"
    try:
        from monte_carlo_history import select_history, conditional_covariance_research
        selected,audit=select_history(parent,detail,panel_inputs)
        out["history_audit"]=audit
        from monte_carlo_factor import factor_scenario, eligible_comparison
        # Independent research lanes can run even if the static full-cohort gate is blocked.
        if selected is None:
            panel=detail["extended_history"]["panel"] if audit["selected"]=="EXTENDED" else detail["panel"]
            inputs=panel_inputs(parent,{**detail,"panel":panel},minimum=0)
        else:
            panel,inputs=selected
        out["factor_scenario"]=factor_scenario(panel,inputs,horizon,n_sims,seed)
        out["eligible_comparison"]=eligible_comparison(panel,inputs,horizon,n_sims,seed)
        # Independent research lane: a backtest failure never blocks the existing MC.
        if backtesting:
            try:
                from monte_carlo_backtest import build as build_backtest
                out["backtesting"]=build_backtest(panel,inputs,legacy_policy,cap=origin_budget)
            except Exception:
                out["backtesting"]={"version":"MC 2.6.7–2.6.10","status":"BLOCKED","research_only":True,
                    "execution_permission":False,"reason":"BACKTEST_BUILD_FAILED"}

        if backtesting:
            try:
                from monte_carlo_dcc import build as build_dcc
                out["dcc_research"]=build_dcc(panel,inputs,horizon=horizon,n_sims=n_sims,
                                               seed=seed,cap=origin_budget)
            except Exception:
                out["dcc_research"]={"version":"MC 2.7.11c","status":"BLOCKED",
                    "research_only":True,"execution_permission":False,
                    "reason":"DCC_BUILD_FAILED"}
        if innovation_diagnostics:
            try:
                from monte_carlo_innovation_eval import build_private_panel_innovation_report
                out["innovation_diagnostics"]=build_private_panel_innovation_report(
                    panel,inputs,n_sims=min(n_sims,5000),cap=origin_budget)
            except Exception:
                out["innovation_diagnostics"]={"schema_version":"MC_INNOVATION_DIAGNOSTICS_BUNDLE_V1",
                    "status":"BLOCKED","research_only":True,"execution_permission":False,
                    "trade_signal_enabled":False,"promotion_authorized":False,
                    "reason":"INNOVATION_DIAGNOSTICS_BUILD_FAILED"}
        if selected is None:
            raise Blocked("INSUFFICIENT_COMMON_HISTORY")
        dates,r,w,holdings,assets,ex=inputs
        minimum=mc.MIN_WEEKS if len(dates)>=mc.MIN_WEEKS else mc.SHORT_MIN_WEEKS
        models=mc.MODELS if minimum==mc.MIN_WEEKS else mc.SHORT_MODELS
        out["sample_eligibility"]={"minimum_weeks":minimum,"eligible_models":list(models),
                                  "deferred_models":[m for m in mc.MODELS if m not in models],
                                  "full_gate_eligible":minimum==mc.MIN_WEEKS}
        stage="SIMULATION_FAILED"
        spec=[legacy_policy(h["ticker"],h["bucket"]) for h in holdings]
        # New log jumps use explicitly transformed simple jump mean and approximate log sigma
        # (delta method). Scenario only, not a fitted process or exact distribution transform.
        log_spec=[[a,math.log1p(b),c/(1+b)] for a,b,c in spec]
        out["simulation"]=mc.simulate(dates,r,w,dates[-1],n_sims=n_sims,horizon=horizon,
                                     seed=seed,jump_specs=log_spec,models=models,minimum=minimum)
        out["simulation"]["ordered_assets"]=[a["asset_id"] for a in assets]
        out["simulation"]["ordered_weights"]=w
        out["exposure"]={"basis":ex["basis"],"as_of":ex["as_of"],
                         "nav_gap_pct":ex["nav_gap_pct"],"warnings":ex["warnings"]}
        out["source"]={"panel_observed_at":panel["observed_at"],
                       "parent_generated_at":parent["generated_at"],
                       "panel_sha256":hashlib.sha256(json.dumps(panel,sort_keys=True,
                                                 allow_nan=False).encode()).hexdigest(),
                       "start":dates[0],"end":dates[-1],"weeks":len(dates),
                       "return_basis":"TWD_TOTAL_RETURN_PROXY_UNCERTIFIED_PIT"}
        stage="CLIPPING_AUDIT_FAILED"
        out["clipping_audit"]=clipping_audit(r,np.asarray(w),spec,horizon,n_sims,seed)
        out["conditional_covariance_research"]=conditional_covariance_research(panel,inputs,horizon,n_sims,seed)
        out["risk_comparison_chart"]=risk_comparison_chart(out["simulation"],out["conditional_covariance_research"])
        if backtesting:
            try:
                from monte_carlo_model_risk import build as build_model_risk
                out["model_risk"]=build_model_risk(panel,inputs,out,horizon=horizon)
            except Exception:
                out["model_risk"]={"version":"MC 2.6.16","status":"BLOCKED",
                    "research_only":True,"execution_permission":False,"reason":"MODEL_RISK_BUILD_FAILED"}
        model_ok=out["simulation"]["status"]=="RESEARCH_ONLY"
        clip_ok=out["clipping_audit"]["unclipped_tail"] is not None
        out["status"]="RESEARCH_ONLY" if model_ok and clip_ok else "PARTIAL_RESEARCH"
        if minimum!=mc.MIN_WEEKS:
            out["status"]="PARTIAL_RESEARCH"
            out["reason"]="SHORT_HISTORY_RESEARCH_ONLY" if model_ok and clip_ok else "SHORT_HISTORY_MODELS_INCOMPLETE"
        elif not model_ok or not clip_ok:
            out["reason"]=("MODEL_AND_CLIPPING_INCOMPLETE" if not model_ok and not clip_ok
                           else "MODEL_UNAVAILABLE" if not model_ok else "UNCLIPPED_PATH_INVALID")
    except Blocked as exc:
        out["reason"]=public_code(str(exc))
    except Exception:
        out["reason"]=stage
    finally:
        out["elapsed_seconds"]=time.perf_counter()-started
    return out


def validate_private_parent(row,parse_inputs):
    """Same source freshness gate for standalone and shared acceptance."""
    parent=row.get("performance_attribution")
    require(isinstance(parent,dict),"PRIVATE_PARENT_MISSING")
    try:
        nav,tx,_=parse_inputs(row)
    except Exception as exc:
        raise Blocked("PRIVATE_SOURCE_PARSE_FAILED") from exc
    require(parent.get("nav_as_of")==str(max(nav).date()) and
            parent.get("ledger_count")==len(tx) and parent.get("history_count")==len(nav),
            "PARENT_SNAPSHOT_STALE")
    return parent


def load_private():
    """Read existing authenticated manifest and hash-verified chunks; no writes."""
    if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    try:
        import update_stock_meta as q
        from build_performance_attribution import read_prior_econometrics,parse_inputs
    except (Exception,SystemExit) as exc:
        raise Blocked("PRIVATE_CONFIGURATION_UNAVAILABLE") from exc
    try:
        client=q.connect_supabase()
    except (Exception,SystemExit) as exc:
        raise Blocked("PRIVATE_CONNECTION_FAILED") from exc
    try:
        row=q.fetch_portfolio_row(client)
    except (Exception,SystemExit) as exc:
        raise Blocked("PRIVATE_ROW_READ_FAILED") from exc
    parent=validate_private_parent(row,parse_inputs)
    try:
        detail=read_prior_econometrics(client,row,int(q.PORTFOLIO_ROW_ID))
    except (Exception,SystemExit) as exc:
        raise Blocked("PRIVATE_DETAIL_READ_FAILED") from exc
    require(isinstance(detail,dict),"PRIVATE_DETAIL_UNAVAILABLE")
    # Verify manifest unchanged across the multi-request read.
    try:
        current=q.fetch_portfolio_row(client)
    except (Exception,SystemExit) as exc:
        raise Blocked("PRIVATE_SOURCE_RECHECK_FAILED") from exc
    require(current.get("performance_attribution")==parent and
            current.get("ledger_data")==row.get("ledger_data") and current.get("history_data")==row.get("history_data"),
            "PRIVATE_SOURCE_CHANGED_DURING_READ")
    return parent,detail


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",help="local PRIVATE JSON file; never use public Actions artifact")
    p.add_argument("--n-sims",type=int,default=20000)
    p.add_argument("--backtesting",action="store_true",help="also compute retrospective research lanes")
    p.add_argument("--innovation-diagnostics",action="store_true",help="also compute offline innovation diagnostics and OFAT walk-forward lanes (read-only)")
    a=p.parse_args()
    # Public Actions logs must contain no personal holdings, dates, metrics, or exceptions.
    stage="PRIVATE_LOAD_FAILED"
    try:
        with open(os.devnull,"w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
            parent,detail=load_private()
            stage="SIMULATION_FAILED"
            result=build(parent,detail,n_sims=a.n_sims,backtesting=a.backtesting,innovation_diagnostics=a.innovation_diagnostics)
        if a.output:
            stage="PRIVATE_OUTPUT_FAILED"
            fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump(result,f,indent=2,allow_nan=False)
        if result["status"]=="RESEARCH_ONLY":
            print("MC_ACCEPTANCE_COMPLETE",flush=True)
            return 0
        print("MC_ACCEPTANCE_INCOMPLETE reason="+public_code(result.get("reason")),flush=True)
        return 1
    except Blocked as exc:
        print("MC_ACCEPTANCE_INCOMPLETE reason="+public_code(str(exc)),flush=True)
        return 1
    except (Exception,SystemExit):
        print("MC_ACCEPTANCE_INCOMPLETE reason="+public_code(stage),flush=True)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
