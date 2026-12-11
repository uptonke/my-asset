"""MC OPT 2.1.1: private current-allocation comparison; never a trading signal."""
import math
import hashlib
import json
import numpy as np
import monte_carlo_research as mc
import mc_optimizer_research as opt
import mc_optimizer_walkforward as wf
from mc_optimizer_turnover_v210 import NAMES, PENALTIES, solve_penalized
from mc_optimizer_governance import digest, source_binding
from monte_carlo_acceptance import legacy_policy

VERSION="MC OPT 2.1.1"
MODELS=("NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS")
KEY="candidate_evidence_v211"
CRO_KEY="MC_ALLOC_PENALTY_SHADOW"

def shared_paths(dates,r,w,targets,fees,jump_specs,*,n_sims=20000,horizon=13,seed=42,witness=None):
    """Same asset shocks for every target, including zero-weight assets.
    Constant-weight hypothetical portfolios; initial fee only, no recurring costs.
    """
    x,_,_=mc.prepare(dates,r,w,str(dates[-1]),minimum=mc.SHORT_MIN_WEEKS)
    targets=np.asarray(targets,float);fees=np.asarray(fees,float)
    if (targets.ndim!=2 or targets.shape[1]!=len(w)+1 or fees.shape!=(len(targets),)
        or not np.isfinite(targets).all() or np.any(targets<0)
        or not np.allclose(targets.sum(axis=1),1,rtol=0,atol=1e-10)
        or not np.isfinite(fees).all() or np.any(fees<0) or np.any(fees>=1)):
        raise ValueError("INVALID_CANDIDATE_TARGET")
    j=np.asarray(jump_specs,float)
    if j.shape!=(len(w),3) or not np.isfinite(j).all() or np.any(j[:,[0,2]]<0):
        raise ValueError("INVALID_JUMP_POLICY")
    lam,mean,std=j.T;lam=lam/52
    mu=x.mean(axis=0);l=mc.factor(mc.covariance(x,.2))
    result=[{} for _ in targets]
    for name in MODELS:
        rng=np.random.default_rng(seed)
        wealth=np.broadcast_to(1-fees,(n_sims,len(targets))).copy()
        peak=np.ones_like(wealth);dd=1-wealth
        indices=np.linspace(0,n_sims-1,8,dtype=int) if witness is not None else None
        steps=[]
        for _ in range(horizon):
            shock=rng.normal(size=(n_sims,len(w)))@l.T
            if name=="STUDENT_T_SHRINK":
                shock*=np.sqrt(3/rng.chisquare(5,size=n_sims))[:,None]
            if name=="JUMP_STRESS":
                k=rng.poisson(lam,size=(n_sims,len(w)))
                shock+=k*mean+np.sqrt(k)*std*rng.normal(size=k.shape)-lam*mean
            with np.errstate(over="raise",invalid="raise"):
                gross=np.exp(mu+shock)
                wealth*=targets[:,-1]+gross@targets[:,:-1].T
                if witness is not None:steps.append(gross[indices].tolist())
            if not np.isfinite(wealth).all() or np.any(wealth<=0):
                raise ValueError("INVALID_WEALTH")
            peak=np.maximum(peak,wealth);dd=np.maximum(dd,1-wealth/peak)
        if witness is not None:
            witness[name]={"indices":indices.tolist(),"gross":steps,"terminal":(wealth[indices]-1).tolist(),"drawdown":dd[indices].tolist()}
        for i in range(len(targets)):
            m=mc.risk_metrics(wealth[:,i]-1,dd[:,i]);t=m["tail"]["0.95"]
            result[i][name]={"var95_loss":t["var_loss"],"es95_loss":t["es_loss"],
                "loss_probability":m["loss_probability"],"median_return":m["terminal_return_quantiles"]["0.5"],
                "p95_max_drawdown":m["max_drawdown_quantiles"]["0.95"]}
    return result

def build(parent,panel,o,dates,r,w,holdings,assets,ex):
    ids=[a["asset_id"] for a in assets];n=o["training_weeks"]
    if (n not in (52,104) or len(dates)<n or ex.get("basis")!="VALID_AUTOMATED_CAPTURE"
        or len(holdings)!=len(ids) or len(w)!=len(ids) or len(set(ids))!=len(ids)):
        raise ValueError("CANDIDATE_SOURCE_UNAVAILABLE")
    binding=source_binding(parent,panel,o,dates,r,w,ids)
    if binding!=o.get("source_binding"):raise ValueError("CANDIDATE_SOURCE_MISMATCH")
    dates=list(dates[-n:]);r=np.asarray(r[-n:],float);w=np.asarray(w,float)
    pre=wf.full_weights(w)
    rows=[{"id":"CURRENT","strategy":"CURRENT","penalty":None,"weights":pre.tolist(),
        "fee_fraction":0.,"turnover_oneway":0.,"cap_adjusted":False}]
    raw_targets={"CURRENT":pre.copy()}
    for name in NAMES:
        for p in PENALTIES:
            target=solve_penalized(r,w,name,p)
            raw_targets[name+":"+str(p)]=target.copy()
            target,fee,turn,clip,_=wf.execute(pre,target)
            if np.any(target[:-1]>np.maximum(.2,w)+1e-7) or abs(target[-1]-pre[-1])>1e-9:
                raise ValueError("CANDIDATE_CONSTRAINT_MISMATCH")
            rows.append({"id":name+":"+str(p),"strategy":name,"penalty":p,"weights":target.tolist(),
                "fee_fraction":fee,"turnover_oneway":turn,"cap_adjusted":clip})
    spec=[legacy_policy(h["ticker"],h["bucket"]) for h in holdings]
    jump=[[a,math.log1p(b),c/(1+b)] for a,b,c in spec]
    witness={}
    risk=shared_paths(dates,r,w,[v["weights"] for v in rows],[v["fee_fraction"] for v in rows],jump,witness=witness)
    cov=mc.covariance(r,.2)
    for row,m in zip(rows,risk):
        target=np.asarray(row["weights"][:-1])
        row["annualized_volatility"]=float(np.sqrt(52*target@cov@target))
        row["risk"]=m
    out={"version":VERSION,"status":"RESEARCH_ONLY","research_only":True,"execution_permission":False,
        "trade_signal_enabled":False,"optimizer_permission":False,"promotion":"BLOCKED",
        "basis":"CURRENT_COHORT_HISTORICAL_LOG_DRIFT_CONSTANT_WEIGHT_ONEOFF_FEE_NOT_PIT",
        "source":binding,"training_weeks":n,"assets":ids,"tickers":[h["ticker"] for h in holdings],
        "cash_index":len(ids),"horizon_weeks":13,"simulation_count":20000,"seed":42,"shrinkage":.2,"student_df":5,
        "cost_per_side":opt.COST,"turnover_cap_oneway":opt.CAP,"jump_policy":jump,"rows":rows}
    from mc_optimizer_candidate_comparison_v212 import build as compare_candidates
    out["comparison_v212"]=compare_candidates(rows)
    from mc_optimizer_candidate_diagnostics_v214b import build as candidate_diagnostics
    out["diagnostics_v214b"]=candidate_diagnostics(rows,raw_targets,r,pre)
    witness_text=json.dumps({"version":"MC_OPT_BROWSER_WITNESS_V216","source":binding,"assets":ids,
        "candidate_ids":[v["id"] for v in rows],"covariance":cov.tolist(),"models":witness},
        sort_keys=True,allow_nan=False,separators=(",",":"))
    out["browser_witness_v216"]={"payload":witness_text,"sha256":hashlib.sha256(witness_text.encode("utf-8")).hexdigest()}
    out["result_sha256"]=digest(out)
    return out

def close(a,b):
    if type(a) is bool or type(b) is bool:return type(a) is type(b) and a==b
    if type(a) in (int,float) and type(b) in (int,float):
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-10)
    if isinstance(a,dict) and isinstance(b,dict):return a.keys()==b.keys() and all(close(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(close(x,y) for x,y in zip(a,b))
    return type(a) is type(b) and a==b

def verify(parent,detail,nav_date,*,selected=None):
    """Reconstruct from verified report, not the published weights or metrics."""
    from monte_carlo_history import select_history
    from monte_carlo_acceptance import panel_inputs
    o=parent.get("mc_optimizer_research") or {};stored=o.get(KEY) or {}
    if (o.get("as_of")!=nav_date or parent.get("nav_as_of")!=nav_date or o.get("research_only") is not True
        or any(o.get(k) is not False for k in ("execution_permission","optimizer_permission","trade_signal_enabled"))
        or stored.get("status")!="RESEARCH_ONLY" or stored.get("version")!=VERSION):
        raise ValueError("CANDIDATE_SOURCE_UNAVAILABLE")
    if selected is None:
        selected,audit=select_history(parent,detail,panel_inputs)
        if selected is None or audit["selected"]!=o.get("history_source"):raise ValueError("CANDIDATE_SOURCE_MISMATCH")
    panel,inputs=selected
    if stored.get("result_sha256")!=digest({k:v for k,v in stored.items() if k!="result_sha256"}):
        raise ValueError("CANDIDATE_HASH_MISMATCH")
    fresh=build(parent,panel,o,*inputs)
    # Witness text has an independent exact byte digest; compare parsed numeric values
    # against fresh replay to preserve the existing cross-runtime tolerance.
    sw=stored.get("browser_witness_v216") or {};fw=fresh["browser_witness_v216"]
    if not isinstance(sw.get("payload"),str) or sw.get("sha256")!=hashlib.sha256(sw["payload"].encode("utf-8")).hexdigest():
        raise ValueError("CANDIDATE_WITNESS_HASH_MISMATCH")
    if not close(json.loads(sw["payload"]),json.loads(fw["payload"])):
        raise ValueError("CANDIDATE_WITNESS_REPLAY_MISMATCH")
    exclude={"result_sha256","browser_witness_v216"}
    if not close({k:v for k,v in stored.items() if k not in exclude},{k:v for k,v in fresh.items() if k not in exclude}):
        raise ValueError("CANDIDATE_REPLAY_MISMATCH")
    return {"status":"RESEARCH_ONLY","reason":"OPTIMIZER_PENALTY_REPLAY_MATCH","sample_weeks":fresh["training_weeks"],
        "input_sha256":fresh["source"]["input_sha256"],"result_sha256":stored["result_sha256"],
        "comparison":[{k:v for k,v in row.items() if k!="weights"} for row in stored["rows"]]}

def blocked():
    return {"version":VERSION,"status":"BLOCKED","reason":"OPTIMIZER_PENALTY_SOURCE_OR_REPLAY_UNAVAILABLE",
            "research_only":True,"execution_permission":False,"trade_signal_enabled":False,"optimizer_permission":False,"promotion":"BLOCKED","rows":[]}
