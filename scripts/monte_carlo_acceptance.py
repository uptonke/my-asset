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
VERSION="MC 2.4.1"


class Blocked(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Blocked(reason)


def panel_inputs(parent, detail):
    from econometrics_panel import validate_panel
    require(parent.get("execution_permission") is False and
            detail.get("status")=="RESEARCH_ONLY" and
            detail.get("execution_permission") is False and
            detail.get("research_only") is True, "INVALID_RESEARCH_CONTRACT")
    panel=detail["panel"]
    validate_panel(panel)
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
    require(len(dates)>=mc.MIN_WEEKS,"INSUFFICIENT_COMMON_HISTORY")
    w=[h["weight"] for h in active]
    r=np.asarray(rows,dtype=float)
    mc.prepare(dates,r,w,as_of)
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


def build(parent,detail,*,n_sims=20000,horizon=13,seed=42):
    out={"version":VERSION,"status":"BLOCKED","research_only":True,
         "execution_permission":False,"trade_signal_enabled":False}
    started=time.perf_counter()
    try:
        dates,r,w,holdings,assets,ex=panel_inputs(parent,detail)
        spec=[legacy_policy(h["ticker"],h["bucket"]) for h in holdings]
        # New log jumps use explicitly transformed simple jump mean and approximate log sigma
        # (delta method). Scenario only, not a fitted process or exact distribution transform.
        log_spec=[[a,math.log1p(b),c/(1+b)] for a,b,c in spec]
        out["simulation"]=mc.simulate(dates,r,w,dates[-1],n_sims=n_sims,horizon=horizon,
                                     seed=seed,jump_specs=log_spec)
        out["simulation"]["ordered_assets"]=[a["asset_id"] for a in assets]
        out["simulation"]["ordered_weights"]=w
        out["exposure"]={"basis":ex["basis"],"as_of":ex["as_of"],
                         "nav_gap_pct":ex["nav_gap_pct"],"warnings":ex["warnings"]}
        out["source"]={"panel_observed_at":detail["panel"]["observed_at"],
                       "parent_generated_at":parent["generated_at"],
                       "panel_sha256":hashlib.sha256(json.dumps(detail["panel"],sort_keys=True,
                                                 allow_nan=False).encode()).hexdigest(),
                       "start":dates[0],"end":dates[-1],"weeks":len(dates),
                       "return_basis":"TWD_TOTAL_RETURN_PROXY_UNCERTIFIED_PIT"}
        out["clipping_audit"]=clipping_audit(r,np.asarray(w),spec,horizon,n_sims,seed)
        out["status"]="RESEARCH_ONLY" if (out["simulation"]["status"]=="RESEARCH_ONLY"
                   and out["clipping_audit"]["unclipped_tail"] is not None) else "PARTIAL_RESEARCH"
    except Blocked as exc:
        out["reason"]=str(exc)
    finally:
        out["elapsed_seconds"]=time.perf_counter()-started
    return out


def load_private():
    """Read existing authenticated manifest and hash-verified chunks; no writes."""
    if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    from build_performance_attribution import read_prior_econometrics,parse_inputs
    client=q.connect_supabase()
    row=q.fetch_portfolio_row(client)
    parent=row.get("performance_attribution")
    require(isinstance(parent,dict),"PRIVATE_PARENT_MISSING")
    nav,tx,_=parse_inputs(row)
    require(parent.get("nav_as_of")==str(max(nav).date()) and
            parent.get("ledger_count")==len(tx) and parent.get("history_count")==len(nav),
            "PARENT_SNAPSHOT_STALE")
    detail=read_prior_econometrics(client,row,int(q.PORTFOLIO_ROW_ID))
    require(isinstance(detail,dict),"PRIVATE_DETAIL_UNAVAILABLE")
    # Verify manifest unchanged across the multi-request read.
    current=q.fetch_portfolio_row(client)
    require(current.get("performance_attribution")==parent and
            current.get("ledger_data")==row.get("ledger_data") and current.get("history_data")==row.get("history_data"),
            "PRIVATE_SOURCE_CHANGED_DURING_READ")
    return parent,detail


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",help="local PRIVATE JSON file; never use public Actions artifact")
    p.add_argument("--n-sims",type=int,default=20000)
    a=p.parse_args()
    # Public Actions logs must contain no personal holdings, dates, metrics, or exceptions.
    try:
        with open(os.devnull,"w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
            parent,detail=load_private()
            result=build(parent,detail,n_sims=a.n_sims)
        if a.output:
            fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump(result,f,indent=2,allow_nan=False)
        print("MC_ACCEPTANCE_COMPLETE" if result["status"]=="RESEARCH_ONLY"
              else "MC_ACCEPTANCE_INCOMPLETE",flush=True)
        return 0 if result["status"]=="RESEARCH_ONLY" else 1
    except (Exception,SystemExit):
        print("MC_ACCEPTANCE_INCOMPLETE",flush=True)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
