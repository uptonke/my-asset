"""MC 2.4.3–2.4.6 coverage audit and separate conditional covariance lanes."""
import math
import numpy as np
import monte_carlo_research as mc


def valid(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>-1


def rows_by_asset(panel,assets):
    ids={a["asset_id"] for a in assets}
    out={a:{} for a in ids}
    for raw in panel["rows"]:
        r=dict(zip(panel["columns"],raw))
        if r["asset_id"] in ids:
            out[r["asset_id"]][r["timestamp"]]=r
    return out


def asset_suffix(panel,records):
    out=[]
    for d in reversed(panel["timestamps"]):
        r=records.get(d,{})
        v=r.get("twd_total_return_proxy")
        if not valid(v):break
        out.append(v)
    return np.asarray(out[::-1],dtype=float)


def coverage(panel,inputs):
    dates,_,w,_,assets,_=inputs
    by=rows_by_asset(panel,assets)
    result=[]
    for a,weight in zip(assets,w):
        r=by[a["asset_id"]]
        available=[d for d in panel["timestamps"] if valid(r.get(d,{}).get("twd_total_return_proxy"))]
        suffix=asset_suffix(panel,r)
        # Source evidence is not an inference of listing date.
        gap_date=panel["timestamps"][-len(suffix)-1] if len(suffix)<len(panel["timestamps"]) else None
        row=r.get(gap_date,{})
        result.append({"asset_id":a["asset_id"],"weight":weight,"valid_weeks":len(available),
                       "latest_contiguous_weeks":len(suffix),
                       "first_valid_return":available[0] if available else None,
                       "last_valid_return":available[-1] if available else None,
                       "first_blocking_date_backwards":gap_date,
                       "source_quality":row.get("quality"),"source_reason":row.get("reason"),
                       "gap_endpoint_evidence":mark_evidence(r,gap_date) if gap_date else None,
                       "classification":("NO_VALID_RETURN" if not available else
                           "LATEST_RETURN_MISSING" if not len(suffix) else
                           "INTERNAL_GAP" if gap_date and any(d<gap_date for d in available) else
                           "EARLIEST_AVAILABLE_BOUNDARY" if gap_date else "FULL_GRID")})
    return {"grid_weeks":len(panel["timestamps"]),"common_contiguous_weeks":len(dates),
            "assets":result,"limiting_assets":[a["asset_id"] for a in result
                if a["latest_contiguous_weeks"]==len(dates)]}


def prior_date(d):
    from datetime import date,timedelta
    return (date.fromisoformat(d)-timedelta(days=7)).isoformat()


def mark_evidence(records,d):
    fields=("raw_price","adjusted_price","fx_rate","price_date","fx_date","quality","reason")
    return {k:{name:records.get(day,{}).get(k) for name,day in
               (("previous",prior_date(d)),("current",d))} for k in fields}


def reconcile_return(records,d):
    """Recompute a reported return from its own two endpoints only."""
    r=records.get(d,{});p=records.get(prior_date(d),{})
    def ratio(k):
        a,b=r.get(k),p.get(k)
        return a/b-1 if all(valid(x) and x>0 for x in (a,b)) else None
    local,fx=ratio("adjusted_price"),ratio("fx_rate")
    reconstructed=(1+local)*(1+fx)-1 if local is not None and fx is not None else None
    stored=r.get("twd_total_return_proxy")
    status=("ENDPOINTS_MISSING" if reconstructed is None else
            "STORED_RETURN_MISSING" if not valid(stored) else
            "MATCHED" if math.isclose(stored,reconstructed,rel_tol=1e-9,abs_tol=1e-12) else
            "RETURN_IDENTITY_MISMATCH")
    return {"status":status,"local":local,"fx":fx,"reconstructed":reconstructed,
            "stored":stored,"residual_bp":(stored-reconstructed)*10000 if valid(stored) and reconstructed is not None else None}


def conflict_components(old,new,d):
    """Exact symmetric decomposition of reconstructed TWD difference; no repair."""
    o,n=reconcile_return(old,d),reconcile_return(new,d)
    result={"canonical":o,"extended":n,"classification":"ENDPOINTS_UNVERIFIED"}
    if o["status"]!="MATCHED" or n["status"]!="MATCHED":
        if "RETURN_IDENTITY_MISMATCH" in (o["status"],n["status"]):
            result["classification"]="RETURN_IDENTITY_MISMATCH"
        return result
    l=(n["local"]-o["local"])*(1+(n["fx"]+o["fx"])/2)
    f=(n["fx"]-o["fx"])*(1+(n["local"]+o["local"])/2)
    lc=not math.isclose(o["local"],n["local"],rel_tol=1e-9,abs_tol=1e-12)
    fc=not math.isclose(o["fx"],n["fx"],rel_tol=1e-9,abs_tol=1e-12)
    result.update(classification="LOCAL_AND_FX" if lc and fc else "LOCAL_RETURN" if lc else "FX_RETURN" if fc else "SMALL_COMPONENT_DIFFERENCES",
                  local_contribution_bp=l*10000,fx_contribution_bp=f*10000,
                  reconciliation_residual_bp=((n["stored"]-o["stored"])-l-f)*10000)
    return result


def precision_evidence(old,new,d,components):
    """Quantify representation-scale discrepancies, not a waiver of overlap.
    One float32 ULP per observation is a diagnostic envelope, not evidence
    that the provider rounded the same underlying number.
    """
    if components.get("classification") in ("ENDPOINTS_UNVERIFIED","RETURN_IDENTITY_MISMATCH"):
        return {"status":"ENDPOINTS_UNVERIFIED"}
    a=[old.get(day,{}) for day in (prior_date(d),d)]
    b=[new.get(day,{}) for day in (prior_date(d),d)]
    if any(x.get(k)!=y.get(k) for x,y in zip(a,b) for k in ("price_date","fx_date","quality")):
        return {"status":"SESSION_OR_QUALITY_DIFFERENCE"}
    if any(x.get("fx_rate")!=y.get("fx_rate") for x,y in zip(a,b)):
        return {"status":"FX_ENDPOINT_DIFFERENCE"}
    if any(x.get("raw_price")!=y.get("raw_price") for x,y in zip(a,b)):
        return {"status":"RAW_PRICE_ENDPOINT_DIFFERENCE"}
    ulps=[]
    for x,y in zip(a,b):
        u,v=x.get("adjusted_price"),y.get("adjusted_price")
        if not all(valid(z) and 0<z<1e30 for z in (u,v)):
            return {"status":"ADJUSTED_ENDPOINT_UNAVAILABLE"}
        step=max(abs(float(np.spacing(np.float32(u)))),abs(float(np.spacing(np.float32(v)))))
        if not math.isfinite(step) or step<=0:return {"status":"PRECISION_UNAVAILABLE"}
        ulps.append(abs(u-v)/step)
    return {"status":"FLOAT32_SCALE_COMPATIBLE_NOT_PROVEN" if max(ulps)<=2 else "ADJUSTED_VINTAGE_UNRESOLVED",
            "adjusted_endpoint_distance_float32_ulp":ulps,
            "raw_fx_session_exact":True,"eligibility_unchanged":True}


def overlap_check(canonical,extended,assets):
    old=rows_by_asset(canonical,assets);new=rows_by_asset(extended,assets)
    overlap=sorted(set(canonical["timestamps"])&set(extended["timestamps"]))
    pairs=0;changed=0;availability_changes=0;by_asset={};details=[]
    for a in sorted(old):
        item={"asset_id":a,"paired_valid_returns":0,"changed_pairs":0,
              "canonical_only":0,"extended_only":0,"max_abs_difference_bp":None,
              "max_difference_date":None,"first_changed_date":None,
              "last_changed_date":None,"source_field_differences":{},
              "max_difference_evidence":None,"conflict_classifications":{},"precision_classifications":{},
              "max_conflict_reconciliation":None}
        for d in overlap:
            o=old[a].get(d,{});n=new[a].get(d,{})
            x=o.get("twd_total_return_proxy");y=n.get("twd_total_return_proxy")
            if valid(x) and not valid(y):item["canonical_only"]+=1
            if valid(y) and not valid(x):item["extended_only"]+=1
            if not (valid(x) and valid(y)):continue
            item["paired_valid_returns"]+=1
            diff=abs(x-y)*10000
            if item["max_abs_difference_bp"] is None or diff>item["max_abs_difference_bp"]:
                item["max_abs_difference_bp"]=diff
                item["max_difference_date"]=d
                fields=("local_total_return_proxy","fx_return","twd_total_return_proxy",
                        "price_date","fx_date","quality","reason")
                item["max_difference_evidence"]={k:{"canonical":o.get(k),"extended":n.get(k)} for k in fields}
                item["max_conflict_reconciliation"]=conflict_components(old[a],new[a],d)
                item["max_conflict_reconciliation"]["endpoints"]={"canonical":mark_evidence(old[a],d),"extended":mark_evidence(new[a],d)}
                item["max_conflict_reconciliation"]["precision"]=precision_evidence(old[a],new[a],d,item["max_conflict_reconciliation"])
            if not math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-12):
                item["changed_pairs"]+=1
                components=conflict_components(old[a],new[a],d)
                category=components["classification"]
                precision=precision_evidence(old[a],new[a],d,components)["status"]
                item["precision_classifications"][precision]=item["precision_classifications"].get(precision,0)+1
                item["conflict_classifications"][category]=item["conflict_classifications"].get(category,0)+1
                item["first_changed_date"]=item["first_changed_date"] or d
                item["last_changed_date"]=d
                for k in ("local_total_return_proxy","fx_return","price_date","fx_date","quality","reason"):
                    u,v=o.get(k),n.get(k)
                    same=math.isclose(u,v,rel_tol=1e-9,abs_tol=1e-12) if isinstance(u,(int,float)) and isinstance(v,(int,float)) else u==v
                    if not same:item["source_field_differences"][k]=item["source_field_differences"].get(k,0)+1
        item["status"]=("VALUE_CONFLICT" if item["changed_pairs"] else
                        "INSUFFICIENT_OVERLAP" if item["paired_valid_returns"]<26 else
                        "MATCHED_WITH_AVAILABILITY_DIFFERENCE" if item["canonical_only"] or item["extended_only"] else "MATCHED")
        by_asset[a]=item["paired_valid_returns"]
        pairs+=item["paired_valid_returns"];changed+=item["changed_pairs"]
        availability_changes+=item["canonical_only"]+item["extended_only"]
        details.append(item)
    return {"paired_valid_returns":pairs,"changed_pairs":changed,
            "availability_changes":availability_changes,"paired_by_asset":by_asset,
            "minimum_paired_per_asset":26,"asset_details":details,
            "note":"Observed field differences are evidence, not proof of provider revision cause."}


def select_history(parent,detail,adapter):
    canonical=detail["panel"]
    base=adapter(parent,detail,minimum=0)
    audit={"canonical":coverage(canonical,base),"extended":None,
           "extended_status":"UNAVAILABLE","selected":None,
           "selection_rule":"LONGER_LATEST_COMMON_SUFFIX_WITH_MATCHED_IDENTITY_AND_OVERLAP_NO_STITCH"}
    candidates=[("CANONICAL",canonical,base)]
    extended=detail.get("extended_history",{}).get("panel")
    if isinstance(extended,dict):
        try:
            if extended.get("observed_at")!=canonical.get("observed_at"):
                raise ValueError("VINTAGE_MISMATCH")
            ext=adapter(parent,{**detail,"panel":extended},minimum=0)
            if [a["asset_id"] for a in base[4]]!=[a["asset_id"] for a in ext[4]]:
                raise ValueError("IDENTITY_MISMATCH")
            audit["extended"]=coverage(extended,ext)
            check=overlap_check(canonical,extended,base[4])
            audit["overlap"]=check
            if check["changed_pairs"] or any(n<26 for n in check["paired_by_asset"].values()):
                audit["extended_status"]="OVERLAP_CONFLICT_OR_UNVERIFIED"
                audit["extended_reason"]=("VALUE_CONFLICT" if check["changed_pairs"] else "INSUFFICIENT_OVERLAP")
            else:
                audit["extended_status"]="MATCHED"
                candidates.append(("EXTENDED",extended,ext))
        except Exception as exc:
            audit["extended_status"]="VALIDATION_FAILED"
            audit["extended_reason"]=str(exc) if str(exc) in {"VINTAGE_MISMATCH","IDENTITY_MISMATCH","PANEL_VALIDATION_FAILED","PANEL_EXPOSURE_DATE_MISMATCH","ACTIVE_ASSET_IDENTITY_OR_CURRENCY_UNVERIFIED"} else "EXTENDED_VALIDATION_FAILED"
    name,panel,inputs=max(candidates,key=lambda x:len(x[2][0]))
    audit["selected"]=name
    if len(inputs[0])<mc.SHORT_MIN_WEEKS:
        return None,audit
    return (panel,inputs),audit


def covariance_path(mu,cov,w,cash,horizon,n_sims,seed):
    l=mc.factor(cov)
    rng=np.random.default_rng(seed)
    wealth=np.ones(n_sims);peak=wealth.copy();dd=np.zeros(n_sims)
    with np.errstate(over="raise",invalid="raise"):
        for _ in range(horizon):
            gross=cash+np.exp(mu+rng.normal(size=(n_sims,len(w)))@l.T)@w
            wealth*=gross
            if np.any(wealth<=0) or not np.isfinite(wealth).all():
                raise ValueError("INVALID_WEALTH")
            peak=np.maximum(peak,wealth)
            dd=np.maximum(dd,1-wealth/peak)
    return mc.risk_metrics(wealth-1,dd)


def conditional_covariance_research(panel,inputs,horizon,n_sims,seed):
    """Recompute established EWMA/hybrid method on actual held cohort, log basis.
    Existing historical report stores scalar equal-weight variance, not a
    reusable full matrix. No implied matrix is reconstructed from those scalars.
    """
    from econometrics_volatility import baseline,fit_candidate,positive
    from econometrics_covariance_extensions import SHRINKAGES
    dates,r,w,_,assets,_=inputs
    w=np.asarray(w,dtype=float);cash=max(0.,1-w.sum())
    x=np.log1p(r);mu=x.mean(axis=0);y=x-mu
    result={"status":"PARTIAL_RESEARCH","execution_permission":False,
            "basis":"FROZEN_ONE_STEP_CONDITIONAL_LOG_COVARIANCE_NOT_DYNAMIC_PATH",
            "correlation_weeks":len(dates),"marginal_max_weeks":104,
            "models":{},"marginal_evidence":[]}
    try:
        corr=np.atleast_2d(np.corrcoef(y,rowvar=False)) if len(w)>1 else np.ones((1,1))
        if not np.isfinite(corr).all():raise ValueError("INVALID_CORRELATION")
        by=rows_by_asset(panel,assets)
        ew=[];hybrids={"NORMAL":[],"T":[]};fallback={"NORMAL":[],"T":[]}
        for a in assets:
            own=asset_suffix(panel,by[a["asset_id"]])[-104:]
            z=np.log1p(own);z=(z-z.mean())*100
            v=baseline(z,"EWMA")/10000
            if not positive(v):raise ValueError("INVALID_EWMA")
            ew.append(v)
            item={"asset_id":a["asset_id"],"marginal_weeks":len(own),"ewma_variance":v}
            for n in hybrids:
                vv=None
                failure=None
                if len(own)>=104:
                    try:
                        f,_=fit_candidate(z,"GARCH_"+n)
                        if positive(f):vv=f/10000
                        else:failure="INVALID_VARIANCE"
                    except Exception as exc:failure=mc.fit_failure_code(exc)
                if vv is None:
                    fallback[n].append(a["asset_id"]);vv=v
                    item[n]="EWMA_SHORT_HISTORY" if len(own)<104 else "EWMA_FIT_FAILED"
                    item[n+"_reason"]="INSUFFICIENT_MARGINAL_HISTORY" if len(own)<104 else failure or "GARCH_FIT_EXCEPTION"
                else:item[n]="GARCH"
                hybrids[n].append(vv)
            result["marginal_evidence"].append(item)
        def run(name,vs,intensity):
            try:
                shrunk=(1-intensity)*corr+intensity*np.eye(len(w))
                sd=np.sqrt(vs);cov=shrunk*np.outer(sd,sd)
                result["models"][name]={"status":"RESEARCH_ONLY","shrinkage":intensity,
                    "min_eigenvalue":float(np.linalg.eigvalsh(cov)[0]),
                    **covariance_path(mu,cov,w,cash,horizon,n_sims,seed)}
            except Exception:
                result["models"][name]={"status":"UNAVAILABLE","reason":"COVARIANCE_OR_PATH_FAILED"}
        for intensity in SHRINKAGES:
            run("EWMA_SHRINK_"+format(intensity,"g"),ew,intensity)
        for n in hybrids:
            name="HYBRID_"+n+"_EWMA_SHRINK_0.25"
            run(name,hybrids[n],.25)
            result["models"][name]["fallback_assets"]=fallback[n]
            result["models"][name]["garch_marginals"]=len(w)-len(fallback[n])
            result["models"][name]["fallback_weight"]=float(sum(weight for a,weight in zip(assets,w) if a["asset_id"] in fallback[n]))
            result["models"][name]["fallback_count"]=len(fallback[n])
            if len(fallback[n])==len(w) and result["models"][name]["status"]=="RESEARCH_ONLY":
                result["models"][name]["status"]="DEGENERATES_TO_EWMA"
        if all(m["status"]=="RESEARCH_ONLY" for m in result["models"].values()):
            result["status"]="RESEARCH_ONLY"
    except Exception:
        result["reason"]="CONDITIONAL_COVARIANCE_INPUT_FAILED"
    return result
