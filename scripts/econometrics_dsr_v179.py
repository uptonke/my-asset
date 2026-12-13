"""ECON 1.7.9.1–1.7.9.6: DSR readiness and conditional sensitivity.

Never certify historical trial coverage from a declared exported family.
Weekly return proxies are last-common-mark to last-common-mark, not certified
fixed-time marks. The classical DSR uses per-period excess Sharpe and moments.
Production formal DSR remains blocked; hypothetical zero-RF/IID calculations
are explicitly diagnostic, not a calibrated probability of investment skill.
"""
from datetime import date,timedelta
from functools import lru_cache
from statistics import NormalDist
import math
import re
import numpy as np
from econometrics_research_governance_v174 import FLAGS,digest

VERSION="ECON_1.7.9.1-1.7.9.6"
NAMES=("buy_hold","strategic_rebalance","constrained_cvar","cost_aware_cvar","cost_aware_mean_variance")
COSTS=(.5,1.,2.)
N_GRID=(1,2,5,10,20,50,100)
MIN_WEEKS=104
MAX_MARK_GAP=7
NORMAL=NormalDist()
GAMMA=.5772156649015329

def sha(v):
    return isinstance(v,str) and re.fullmatch("[a-f0-9]{64}",v) is not None

def moments(x):
    x=np.asarray(x,float)
    if x.ndim!=1 or len(x)<4 or not np.isfinite(x).all():return None
    mu=float(x.mean()); sd=float(x.std(ddof=1)); z=x-mu
    v=float(np.mean(z*z))
    if not math.isfinite(v) or v<=0 or sd<=0:return None
    a=z/math.sqrt(v)
    skew=float(np.mean(a**3));kurt=float(np.mean(a**4))
    sr=mu/sd
    if not all(math.isfinite(q) for q in (mu,sd,skew,kurt,sr)):return None
    return {"n":len(x),"mean":mu,"sample_sd":sd,"sharpe_zero_rate_proxy":sr,
            "skewness":skew,"raw_kurtosis":kurt}

def psr(sr,threshold,n,skew,kurt):
    """Classical per-period PSR, raw (not excess) kurtosis."""
    if not all(math.isfinite(x) for x in (sr,threshold,skew,kurt)) or type(n) is not int or n<4 or kurt<1:
        raise ValueError("PSR_DOMAIN")
    # Pearson moment inequality, with roundoff tolerance.
    if kurt+1e-10<1+skew*skew:raise ValueError("INVALID_MOMENTS")
    rad=1-skew*sr+(kurt-1)*sr*sr/4
    if not math.isfinite(rad) or rad<=0:raise ValueError("INVALID_SHARPE_VARIANCE")
    z=(sr-threshold)*math.sqrt(n-1)/math.sqrt(rad)
    if not math.isfinite(z):raise ValueError("INVALID_PSR")
    return NORMAL.cdf(z)

@lru_cache(maxsize=32)
def expected_standard_max(n):
    """Numerical integral of the exact IID standard-normal maximum mean.
    Simpson quadrature on [0,12]; tail negligible for capped N<=10000.
    Avoid the large-N approximation at small N; compare it separately.
    """
    if type(n) is not int or not 1<=n<=10000:raise ValueError("TRIAL_COUNT")
    if n==1:return 0.
    steps=2400;dx=12/steps
    def f(x):
        q=.5*math.erfc(x/math.sqrt(2))
        return -math.expm1(n*math.log1p(-q))-q**n
    return dx/3*(f(0)+f(12)+4*math.fsum(f(i*dx) for i in range(1,steps,2))
                              +2*math.fsum(f(i*dx) for i in range(2,steps,2)))

def expected_max(n,sigma):
    if not math.isfinite(sigma) or sigma<0:raise ValueError("SHARPE_DISPERSION")
    exact=sigma*expected_standard_max(n)
    approx=(sigma*((1-GAMMA)*NORMAL.inv_cdf(1-1/n)+GAMMA*NORMAL.inv_cdf(1-1/(n*math.e)))) if n>=2 else None
    return {"assumed_independent_trials":n,"assumed_null_mean":0.,
            "assumed_trial_sharpe_sd":sigma,"expected_max_sharpe":exact,
            "bailey_large_n_approximation":approx}

def conditional_grid(x,sigma):
    """Formula engine; input is one regular-period excess-return proxy.
    Assumptions are hypothetical, never inferred from trial correlation.
    """
    m=moments(x)
    if m is None or m["n"]<MIN_WEEKS or sigma<=0 or not math.isfinite(sigma):return []
    out=[]
    for n in N_GRID:
        for scale in (.5,1.,2.):
            a=expected_max(n,sigma*scale)
            a.update(dispersion_scale=scale,conditional_dsr=psr(m["sharpe_zero_rate_proxy"],
                a["expected_max_sharpe"],m["n"],m["skewness"],m["raw_kurtosis"]),
                status="HYPOTHETICAL_IID_ZERO_RATE_PROXY")
            out.append(a)
    return out

def dependence(a):
    a=np.asarray(a,float)
    if a.ndim!=2 or not np.isfinite(a).all() or len(a)<4 or np.any(np.std(a,axis=0)==0):
        return {"status":"DEGENERATE_OR_INSUFFICIENT"}
    c=np.corrcoef(a,rowvar=False)
    if not np.isfinite(c).all():return {"status":"INVALID_CORRELATION"}
    eig=np.linalg.eigvalsh(c)
    if eig.min()<-1e-8:raise ValueError("CORRELATION_PSD")
    eig=np.maximum(eig,0)
    eff=float(eig.sum()**2/(eig@eig))
    lag1=[]
    for v in a.T:
        z=v-v.mean();den=float(z@z)
        lag1.append(float(z[1:]@z[:-1]/den) if den>0 else None)
    off=c[np.triu_indices(len(c),1)]
    return {"status":"DESCRIPTIVE_ONLY","return_correlation":c.tolist(),
            "mean_pairwise_correlation":float(off.mean()) if len(off) else None,
            "eigenvalues":eig.tolist(),"participation_ratio_effective_dimension":eff,
            "lag1_autocorrelation":lag1,"independent_trial_count":None,
            "effective_dimension_is_not_independent_trial_count":True}

def parse_marks(ds,a):
    d=[date.fromisoformat(x) for x in ds]
    if any(x.isoformat()!=s for x,s in zip(d,ds)) or d!=sorted(set(d)) or len(d)!=len(a):
        raise ValueError("MARK_IDENTITY")
    if a.ndim!=2 or a.shape[1]!=len(NAMES) or not np.isfinite(a).all() or np.any(a<=-1) or len(d)<4:
        raise ValueError("RETURN_MATRIX")
    return d

def weekly_proxy(ds,a):
    """Non-overlapping last-common-mark intervals, no fabricated returns.
    An interval crossing a missing calendar week or a >7-day mark gap is
    excluded and breaks the contiguous segment. First and final week omitted.
    Retain all valid intervals; fixed longest-segment rule, earliest tie.
    """
    d=parse_marks(ds,a)
    weeks={}
    for i,t in enumerate(d):weeks.setdefault(t-timedelta(days=t.weekday()),[]).append(i)
    keys=sorted(weeks);rows=[];segments=[];current=[];invalid=[]
    for k in range(1,len(keys)-1):
        w=keys[k];p=keys[k-1];lo=weeks[p][-1];hi=weeks[w][-1]
        gaps=[(d[j]-d[j-1]).days for j in range(lo+1,hi+1)]
        # Also guard sparse/stale weekly endpoints with a fixed calendar rule.
        if w-p!=timedelta(days=7) or max(gaps,default=0)>MAX_MARK_GAP:
            invalid.append({"week":w.isoformat(),"reason":"MISSING_WEEK_OR_LONG_MARK_GAP"})
            if current:segments.append(current);current=[]
            continue
        v=np.expm1(np.log1p(a[lo+1:hi+1]).sum(axis=0))
        if not np.isfinite(v).all() or np.any(v<=-1):raise ValueError("WEEKLY_COMPOUND")
        row={"week":w.isoformat(),"start_mark":d[lo].isoformat(),"end_mark":d[hi].isoformat(),
             "span_days":(d[hi]-d[lo]).days,"mark_count":hi-lo,"returns":v.tolist()}
        if current and date.fromisoformat(current[-1]["week"])+timedelta(days=7)!=w:
            segments.append(current);current=[]
        rows.append(row);current.append(row)
    if current:segments.append(current)
    best=max(segments,key=len,default=[])
    return {"observed_calendar_weeks":len(keys),"missing_calendar_weeks":((keys[-1]-keys[0]).days//7+1)-len(keys),
            "excluded_first_and_final_weeks":True,"max_mark_gap_days":max((b-a).days for a,b in zip(d,d[1:])),
            "valid_weekly_intervals":len(rows),"invalid_intervals":invalid,
            "segments":[{"first":s[0]["week"],"last":s[-1]["week"],"n":len(s)} for s in segments],
            "longest_contiguous_n":len(best),"selected_segment_rule":"LONGEST_THEN_EARLIEST_BY_CALENDAR_ONLY",
            "selected_weekly_rows":best,"weekly_rows":rows,
            "basis":"LAST_COMMON_MARK_PROXY_NOT_FIXED_TIME_OR_CERTIFIED_PIT"}

def trial_audit(source):
    if source.get("status")!="RESEARCH_ONLY" or source.get("basis")!="FIXED_PUBLIC_ILLUSTRATIVE_UNIVERSE_CONTAMINATED":
        raise ValueError("SOURCE_STATUS")
    if not sha(source.get("source_input_sha256")) or not sha(source.get("artifact_sha256")):
        raise ValueError("SOURCE_HASH")
    if tuple(s["cost_multiplier"] for s in source["scenarios"])!=COSTS:
        raise ValueError("COST_SCENARIOS")
    groups={};seen=set();configs=set()
    for t in source["trials"]:
        s=t["specification"]
        if t["trial_id"]!=digest(s) or t["trial_id"] in seen or s["engine"]!="COST_WALK_FORWARD":
            raise ValueError("TRIAL_IDENTITY")
        seen.add(t["trial_id"])
        if s["source_input_sha256"]!=source["source_input_sha256"] or not sha(s["config_sha256"]):
            raise ValueError("TRIAL_SOURCE")
        configs.add(s["config_sha256"])
        if s["method"] not in NAMES or s["cost_multiplier"] not in COSTS:
            raise ValueError("TRIAL_FAMILY")
        if not s["train_start"]<=s["train_end"]<s["execution_date"]<s["test_start"]<=s["test_end"]:
            raise ValueError("TRIAL_CALENDAR")
        k=(s["cost_multiplier"],s["train_start"],s["train_end"],s["execution_date"],s["test_start"],s["test_end"])
        g=groups.setdefault(k,{})
        if s["method"] in g:raise ValueError("DUPLICATE_TRIAL")
        g[s["method"]]=t["status"]
    if len(configs)!=1 or not groups or any(set(g)!=set(NAMES) for g in groups.values()):
        raise ValueError("INCOMPLETE_DECLARED_FAMILY")
    out=[];template=None
    for scenario in source["scenarios"]:
        cost=scenario["cost_multiplier"];m=scenario["period_matrix"]
        if tuple(m["candidate_names"])!=NAMES:raise ValueError("STRATEGY_NAMES")
        ds=m["dates"];a=np.asarray(m["net_returns"],float);parse_marks(ds,a)
        if scenario["common_observations"]!=len(ds):raise ValueError("OBSERVATION_COUNT")
        windows=sorted(k[1:] for k in groups if k[0]==cost)
        if template is None:template=(ds,windows)
        if (ds,windows)!=template:raise ValueError("COST_ALIGNMENT")
        covered=[]
        for w in windows:
            sub=[d for d in ds if w[3]<=d<=w[4]]
            if not sub or sub[0]!=w[3] or sub[-1]!=w[4]:raise ValueError("FOLD_ALIGNMENT")
            covered.extend(sub)
        if covered!=ds:raise ValueError("FOLD_COVERAGE")
        out.append({"cost_multiplier":cost,"fit_windows":len(windows),
                    "declared_records":len(windows)*len(NAMES),
                    "hold_or_failure_records":sum(v!="OK" for k,g in groups.items() if k[0]==cost for v in g.values())})
    return {"status":"DECLARED_FAMILY_COMPLETE","source_trial_records":len(seen),
            "scenario_audits":out,"candidate_paths_per_scenario":len(NAMES),
            "cost_scenarios_are_not_independent_trials":True,
            "fold_fits_are_not_independent_strategy_trials":True,
            "historical_search_complete":False,"independent_trial_count":None}

def summarize(a):
    ms=[moments(a[:,k]) for k in range(a.shape[1])]
    vals=[m["sharpe_zero_rate_proxy"] for m in ms if m is not None]
    sd=float(np.std(vals,ddof=1)) if len(vals)==len(NAMES) else None
    return {"strategies":[{"method":name,"moments":m} for name,m in zip(NAMES,ms)],
            "cross_strategy_sharpe_sd":sd,"dependence":dependence(a)}

def build(source):
    out={"version":VERSION,**FLAGS,"inference_permission":False,"formal_confirmation":False,
         "status":"BLOCKED","formal_dsr_status":"BLOCKED_INCOMPLETE_HISTORICAL_TRIAL_REGISTRY",
         "formal_dsr":None,"reason":None,"independent_trial_count":None,"historical_search_complete":False,
         "holdout_status":"CONTAMINATED_HOLDOUT","minimum_contiguous_weeks_policy":MIN_WEEKS,
         "primary_cost_multiplier":1.,"trial_count_sensitivity":list(N_GRID),"scenarios":[],
         "notes":["Only declared fixed-universe cost-aware paths; historical model and parameter search incomplete.",
                  "Cost scenarios and fold fits are not independent strategy trials. Effective dimension is a correlation diagnostic, not N.",
                  "No risk-free series supplied: raw net-return zero-rate Sharpe proxy only, no annualization.",
                  "Weekly intervals use last common marks; variable spans, asynchronous marks and missing weeks are not repaired.",
                  "Classical DSR conditional grid assumes IID zero-rate proxy and hypothetical N/dispersion; not calibrated formal inference. No selection or promotion."]}
    try:
        audit=trial_audit(source)
        out.update(trial_audit=audit,source_artifact_sha256=source["artifact_sha256"],
                   source_input_sha256=source["source_input_sha256"])
        for s in source["scenarios"]:
            m=s["period_matrix"];a=np.asarray(m["net_returns"],float)
            proxy=weekly_proxy(m["dates"],a)
            common=summarize(a)
            r={"cost_multiplier":s["cost_multiplier"],"common_mark_observations":len(a),
               "common_mark_diagnostics":common,"calendar_audit":proxy,"conditional_status":"BLOCKED_INSUFFICIENT_CONTIGUOUS_WEEKS",
               "weekly_diagnostics":None,"conditional_dsr_grid":[]}
            best=proxy["selected_weekly_rows"]
            if len(best)>=4:
                w=np.asarray([z["returns"] for z in best],float)
                r["weekly_diagnostics"]=summarize(w)
                sigma=r["weekly_diagnostics"]["cross_strategy_sharpe_sd"]
                if len(best)>=MIN_WEEKS:
                    if sigma is None or sigma<=0 or any(moments(w[:,k]) is None for k in range(len(NAMES))):
                        r["conditional_status"]="BLOCKED_DEGENERATE_SHARPE_DISTRIBUTION"
                    else:
                        r["conditional_dsr_grid"]=[{"method":name,"sensitivity":conditional_grid(w[:,k],sigma)} for k,name in enumerate(NAMES)]
                        r["conditional_status"]="HYPOTHETICAL_DIAGNOSTIC_ONLY"
            out["scenarios"].append(r)
        out["status"]="READINESS_DIAGNOSTIC"
        out["formal_blockers"]=["INCOMPLETE_HISTORICAL_TRIAL_REGISTRY","UNKNOWN_INDEPENDENT_TRIAL_COUNT",
                                 "RISK_FREE_NOT_AVAILABLE","FIXED_TIME_RETURN_NOT_CERTIFIED",
                                 "SERIAL_DEPENDENCE_NOT_CERTIFIED","CONTAMINATED_HOLDOUT"]
        if not any(s["conditional_status"]=="HYPOTHETICAL_DIAGNOSTIC_ONLY" for s in out["scenarios"]):
            out["formal_blockers"].append("NO_ADMITTED_CONDITIONAL_SAMPLE")
        return out
    except (ValueError,KeyError,TypeError,ArithmeticError,IndexError,np.linalg.LinAlgError):
        return {**out,"status":"BLOCKED","reason":"INVALID_OR_INCOMPLETE_DECLARED_SOURCE","scenarios":[]}
