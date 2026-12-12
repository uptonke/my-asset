"""Forward-only research registration and observation, never a trading result or an OOS fitted model."""
from datetime import datetime,date,timedelta,timezone
from zoneinfo import ZoneInfo
import math
from agent_evidence_decision_quality_v198 import sha
VERSION="CRO_PROSPECTIVE_V199"
TAIPEI=ZoneInfo("Asia/Taipei")
HORIZONS=(4,13)
LIMIT=400
def window(stamp,h):
    d=datetime.fromisoformat(stamp.replace("Z","+00:00")).astimezone(TAIPEI).date()
    a=d+timedelta(days=(5-d.weekday())%7 or 7)
    return a,a+timedelta(weeks=h)
def cohort(q,stamp):
    nav=date.fromisoformat(q["nav_date"]);d=datetime.fromisoformat(stamp).astimezone(TAIPEI).date()
    if nav.weekday()!=5 or (d-nav).days not in (0,1):return None
    return {"nav_date":str(nav),"registered_at":stamp,"trial_key":q["trial_key"],"input_sha256":q["input_sha256"],
            "run_id":q["run_id"],"run_attempt":q["run_attempt"],"commit":q["commit"],
            "focus":[{"engine":s["engine"],"focus_ids":s["focus_ids"]} for s in q["scores"]]}
def observe(reg,h,detail,stamp):
    a,e=window(reg["registered_at"],h)
    today=datetime.fromisoformat(stamp).astimezone(TAIPEI).date()
    base={"cohort_run_id":reg["run_id"],"cohort_attempt":reg["run_attempt"],"cohort_nav_date":reg["nav_date"],"horizon_weeks":h,
          "anchor_date":str(a),"end_date":str(e),"earliest_review":str(e+timedelta(days=8))}
    if today<e+timedelta(days=8):return {**base,"status":"PENDING","actual_linked_dietz_pct":None}
    lanes=detail.get("health",{}).get("nav_research_lanes") or {}
    rows=lanes.get("rows") or []
    by={r[0]:r[1] for r in rows}
    dates=[str(a+timedelta(weeks=i)) for i in range(1,h+1)]
    xs=[by.get(d) for d in dates]
    if any(type(x) not in (int,float) or not math.isfinite(x) or x<=-1 for x in xs):
        return {**base,"status":"MATURE_WAITING_CERTIFIED_PANEL","actual_linked_dietz_pct":None}
    value=100*math.expm1(math.fsum(math.log1p(x) for x in xs))
    if not math.isfinite(value):return {**base,"status":"MATURE_WAITING_CERTIFIED_PANEL","actual_linked_dietz_pct":None}
    return {**base,"status":"OBSERVED_CERTIFIED_CONTEXT","actual_linked_dietz_pct":round(value,8),
            "observed_at":stamp,"observed_nav_date":detail["nav_date"],"weekly_returns":xs}
def build(detail,q,history,stamp,identity):
    if not isinstance(history,list) or len(history)>=LIMIT:raise ValueError("HISTORY_LIMIT")
    if q["nav_date"]!=detail["nav_date"]:raise ValueError("SOURCE")
    prior={};sealed={}
    cutoff=datetime.fromisoformat(stamp).astimezone(TAIPEI).date()-timedelta(weeks=26)
    for row in sorted(history,key=lambda r:(r["finished_at"],r["run_id"],r["run_attempt"])):
        v=row.get("prospective_v199")
        if v is None:continue
        if v.get("version")!=VERSION or v.get("run_id")!=row["run_id"] or v.get("run_attempt")!=row["run_attempt"] or v.get("research_only") is not True or v.get("ranking_permission") is not False:raise ValueError("HISTORY_INVALID")
        r=v.get("registration")
        if r is not None:
            if r["run_id"]!=row["run_id"] or r["run_attempt"]!=row["run_attempt"] or r["nav_date"] in prior:raise ValueError("DUPLICATE_COHORT")
            prior[r["nav_date"]]=r
        for z in v.get("new_observations",[]):
            key=(z["cohort_nav_date"],z["horizon_weeks"])
            if date.fromisoformat(key[0])<cutoff:continue
            if key in sealed or key[0] not in prior or z["status"]!="OBSERVED_CERTIFIED_CONTEXT":raise ValueError("OBSERVATION_HISTORY")
            sealed[key]=z
    registration=None if q["nav_date"] in prior else cohort(q,stamp)
    if registration is not None:prior[registration["nav_date"]]=registration
    # A fixed 26-week rolling cohort view, never cherry-pick by realized return.
    # Old immutable observations remain in previous receipts; no cumulative performance claim.
    cohorts=[r for k,r in sorted(prior.items()) if date.fromisoformat(k)>=cutoff]
    status=[];new=[]
    for r in cohorts:
        for h in HORIZONS:
            key=(r["nav_date"],h);z=sealed.get(key)
            if z is None:
                z=observe(r,h,detail,stamp)
                if z["status"]=="OBSERVED_CERTIFIED_CONTEXT":new.append(z)
            target=prior.get(z["end_date"])
            stability=[]
            if target is not None:
                later={v["engine"]:v["focus_ids"] for v in target["focus"]}
                stability=[{"engine":v["engine"],"original_count":len(v["focus_ids"]),"future_count":len(later[v["engine"]]),
                    "overlap":len(set(v["focus_ids"])&set(later[v["engine"]]))} for v in r["focus"] if v["engine"] in later]
            status.append({**z,"focus_stability":stability,"focus_stability_basis":"EXACT_FUTURE_NAV_COHORT_ONLY"})
    # No compounding of overlapping outcomes and no engine-level performance attribution.
    return {"version":VERSION,"nav_date":q["nav_date"],"run_id":identity["run_id"],"run_attempt":identity["run_attempt"],
            "quality_trial_key":q["trial_key"],"as_of":stamp,"registration":registration,"cohort_count":len(cohorts),
            "cohorts":cohorts,"new_observations":new,"windows":status,"history_limit":LIMIT,"rolling_weeks":26,
            "evaluation_basis":"FIRST_AVAILABLE_CERTIFIED_ACTUAL_CONTEXT_NOT_ENGINE_RETURN",
            "engine_oos_performance":"NOT_IDENTIFIED_NO_COMPARABLE_ACTIONS",
            "research_only":True,"ranking_permission":False,"execution_permission":False,"ledger_write_permission":False,"pit_permission":False}
def archived_proxy_summary(client,owner):
    """Existing archived AI hypothetical scenarios, separate from certified actual context."""
    try:
        rs=client.table("agent_shadow_registry_v187").select("run_id,registered_at").eq("owner_id",owner).order("registered_at",desc=True).limit(101).execute().data
        os=client.table("agent_shadow_outcome_v187").select("run_id,horizon_weeks,result").eq("owner_id",owner).limit(201).execute().data
        if not isinstance(rs,list) or not isinstance(os,list) or len(rs)>100 or len(os)>200:return {"status":"LIMIT_OR_READ_UNAVAILABLE","rows":[]}
        by={r["run_id"]:r for r in rs};seen=set();out=[]
        for r in os:
            z=r["result"];h=r["horizon_weeks"];key=(r["run_id"],h)
            if key in seen or key[0] not in by or h not in HORIZONS:raise ValueError("ARCHIVE")
            seen.add(key)
            a,e=window(by[key[0]]["registered_at"],h)
            if z.get("version")!="1.7.10" or z.get("protocol")!="FIRST_WEEK_VINTAGE_V1" or z.get("research_only") is not True or z.get("execution_permission") is not False or z.get("horizon_weeks")!=h or z.get("anchor_date")!=str(a) or z.get("end_date")!=str(e):raise ValueError("ARCHIVE")
            st=z.get("status")
            if st not in ("ARCHIVED_PROXY_RESEARCH_ONLY","UNAVAILABLE"):raise ValueError("ARCHIVE")
            v=[z.get(k) for k in ("baseline_return_pct","alternative_return_pct","incremental_return_pp")]
            if st=="ARCHIVED_PROXY_RESEARCH_ONLY" and (not all(type(x) in (int,float) and math.isfinite(x) for x in v) or abs(v[1]-v[0]-v[2])>1e-7 or z.get("actual_baseline_certified") is not False or z.get("causal_attribution") is not False):raise ValueError("ARCHIVE")
            out.append({"run_id":key[0],"horizon_weeks":h,"anchor_date":str(a),"end_date":str(e),"status":st,
                        "incremental_return_pp":round(v[2],8) if st=="ARCHIVED_PROXY_RESEARCH_ONLY" else None})
        return {"status":"READ_ONLY_ARCHIVED_PROXY","registered_runs":len(rs),"rows":sorted(out,key=lambda x:(x["end_date"],x["run_id"],x["horizon_weeks"]))[-20:],
                "total_outcomes":len(out)}
    except Exception:return {"status":"LIMIT_OR_READ_UNAVAILABLE","rows":[]}
def read_history(client,owner,stamp):
    # Enough lookback for current 26-week view and all relevant first observations.
    cutoff=(datetime.fromisoformat(stamp)-timedelta(weeks=27)).isoformat()
    return client.table("agent_research_telemetry_v1861").select("run_id,run_attempt,finished_at,prospective_v199").eq("owner_id",owner).eq("lane","SHADOW").eq("mode","DRY_RUN").gte("finished_at",cutoff).order("finished_at").limit(LIMIT).execute().data
