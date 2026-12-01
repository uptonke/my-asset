"""v4.3: equal 7-day matched active risk, separate full and BF samples."""
import math
import numpy as np
import pandas as pd
from performance_brinson_historical import active_link

MIN_WEEKS=26
ANNUAL=52
TOL=1e-6

def weekly_blocks(nav,lane):
    # Saturday-to-Saturday: combine intervening actual snapshots with no
    # duplication. Missing Saturday or invalid subperiod => skip whole week.
    dates=sorted(nav)
    date_set=set(dates)
    index={(r["start"],r["end"]):r for r in lane.get("periods",[])}
    if len(index)!=len(lane.get("periods",[])):raise ValueError("Duplicate benchmark interval")
    rows=[];skipped=[]
    for a in pd.date_range(dates[0],dates[-1],freq="W-SAT"):
        b=a+pd.Timedelta(days=7)
        if b>dates[-1]:break
        s,e=str(a.date()),str(b.date())
        if a not in date_set or b not in date_set:
            skipped.append({"start":s,"end":e,"reason":"MISSING_WEEK_BOUNDARY"});continue
        ds=[d for d in dates if a<=d<=b]
        rr=[index.get((str(x.date()),str(y.date()))) for x,y in zip(ds[:-1],ds[1:])]
        if not rr or any(r is None for r in rr):
            skipped.append({"start":s,"end":e,"reason":"MISSING_MATCHED_SUBPERIOD"});continue
        p=np.array([r["portfolio_return_pct"]/100 for r in rr]);q=np.array([r["benchmark_return_pct"]/100 for r in rr])
        if not (np.isfinite(p).all() and np.isfinite(q).all()) or min(p.min(),q.min())<=-1:
            skipped.append({"start":s,"end":e,"reason":"INVALID_RETURN"});continue
        P=float(np.prod(1+p)-1);B=float(np.prod(1+q)-1)
        row={"start":s,"end":e,"subperiod_count":len(rr),"portfolio_return_pct":P*100,"benchmark_return_pct":B*100,
             "active_return_pp":(P-B)*100,"policy_versions":list(dict.fromkeys(r["policy_version"] for r in rr)),
             "bf_status":"UNAVAILABLE","screen_pass":False}
        if all(r.get("bf_status")=="MATCHED_RESEARCH_ONLY" for r in rr):
            keys=sorted(set().union(*(set(r["bf_effects_pp"]) for r in rr)))
            # Same fixed bucket universe; missing effect is not zero imputation.
            if all(set(r["bf_effects_pp"])==set(keys) for r in rr):
                c=np.array([[r["bf_effects_pp"][k]/100 for k in keys] for r in rr])
                try:
                    _,_,linked=active_link(p,q,c)
                    row.update(bf_status="MATCHED_RESEARCH_ONLY",bf_effects_pp={k:float(v*100) for k,v in zip(keys,linked)},
                               screen_pass=all(r["bf_quality"]["status"]=="RESEARCH_SCREEN_PASS" for r in rr))
                except ValueError:row["bf_status"]="IDENTITY_FAIL"
        rows.append(row)
    return rows,skipped

def risk_stats(rows,attribution=False):
    n=len(rows)
    out={"status":"INSUFFICIENT_SAMPLE","sample_count":n,"minimum_required":MIN_WEEKS,
         "sample_start":rows[0]["start"] if rows else None,"sample_end":rows[-1]["end"] if rows else None,
         "gap_count":sum(x["end"]!=y["start"] for x,y in zip(rows[:-1],rows[1:])),
         "tracking_error_annual_pct":None,"information_ratio":None,"contributions":[]}
    if n<MIN_WEEKS:return out
    a=np.array([r["active_return_pp"]/100 for r in rows],dtype=float)
    if not np.isfinite(a).all():out["status"]="INVALID_RETURN";return out
    sd=float(np.std(a,ddof=1))
    te=sd*math.sqrt(ANNUAL)
    out.update(status="RESEARCH_ONLY",mean_active_weekly_pp=float(a.mean()*100),
               arithmetic_active_annual_pp=float(a.mean()*ANNUAL*100),tracking_error_annual_pct=te*100,
               information_ratio=float(a.mean()*ANNUAL/te) if te>1e-12 else None)
    if not attribution:return out
    keys=sorted(rows[0]["bf_effects_pp"])
    if any(set(r["bf_effects_pp"])!=set(keys) for r in rows):
        out["status"]="COMPONENT_UNIVERSE_MISMATCH";return out
    c=np.array([[r["bf_effects_pp"][k]/100 for k in keys] for r in rows],dtype=float)
    if not np.isfinite(c).all() or not np.allclose(c.sum(axis=1),a,atol=1e-8,rtol=0):
        out["status"]="COMPONENT_IDENTITY_FAIL";return out
    if te<=1e-12:out["status"]="ZERO_TRACKING_ERROR";return out
    cov=(c-c.mean(axis=0)).T@(a-a.mean())/(n-1)
    contributions=cov/sd*math.sqrt(ANNUAL)*100
    error=float(contributions.sum()-te*100)
    if abs(error)>TOL:
        out["status"]="EULER_IDENTITY_FAIL";out["identity_error_pp"]=error;return out
    out["identity_error_pp"]=error
    out["contributions"]=[{"effect":k,"tracking_error_contribution_pp":float(v),
                            "share_of_tracking_error_pct":float(v/(te*100)*100),
                            "mean_active_weekly_pp":float(c[:,i].mean()*100)} for i,(k,v) in enumerate(zip(keys,contributions))]
    return out

def build_active_risk(nav,governance):
    out={"version":"v4.3","status":"RESEARCH_ONLY","execution_permission":False,"formal_attribution_permission":False,
         "annualization_weeks":ANNUAL,"minimum_weeks":MIN_WEEKS,
         "notes":["TWD recorded NAV Modified Dietz vs provider adjusted benchmark; active weekly return is difference of compounded matched subperiod returns.",
                  "Exact seven-calendar-day Saturday windows; extra snapshots combined, absent anchors or missing subperiods excluded. Noncontiguous weekly samples disclosed, not linked as continuous performance.",
                  "TE uses sample standard deviation of active weekly returns times sqrt(52); IR arithmetic weekly active mean times 52 / TE. No statistical skill claim. Minimum 26 is a research threshold, not a guarantee.",
                  "BF contribution uses Carino within each complete week, then covariance(component, active)/sd(active)*sqrt(52). Signed contributions sum to TE on the BF subset, not full sample TE. NAV bridge and execution/other retained. Not security-level exposure risk or causal skill.",
                  "Screen-pass subset separately recomputed; no dropping warnings silently. Policy changes included only in the approved lane; illustrative results never count as official."]}
    for name in ("illustrative","approved"):
        lane=governance.get(name)
        if lane is None:continue
        rows,skipped=weekly_blocks(nav,lane)
        bf=[r for r in rows if r["bf_status"]=="MATCHED_RESEARCH_ONLY"]
        screened=[r for r in bf if r["screen_pass"]]
        out[name]={"approved":lane["approved"],"weekly_rows":rows,"skipped_weeks":skipped,
                   "eligible_weeks":len(rows),"bf_matched_weeks":len(bf),"screen_pass_weeks":len(screened),
                   "full":risk_stats(rows),"bf_matched":risk_stats(bf,True),"screen_pass":risk_stats(screened,True)}
    if not any(k in out for k in ("illustrative","approved")):out["status"]="UNAVAILABLE"
    return out
