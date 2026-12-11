"""Research/governance preview adapters. No model calls, writes, or promotion.
Historical counts are as of the recorded NAV capture, not as of the later dry-run.
"""
import math
import os
from collections import Counter
from datetime import date, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

def number(v):return type(v) in (int,float) and math.isfinite(v)
def count(v):return type(v) is int and v>=0
def digest_ok(v):return isinstance(v,str) and len(v)==64 and all(c in "0123456789abcdef" for c in v)

def market(row,nav_date,capture,add,utc):
    m=(row.get("macro_meta") or {}).get("market_compass") or {}
    try:stamp=utc(m["updated_at"])
    except (KeyError,ValueError,TypeError,AttributeError):return
    dq=m.get("data_quality") or {}
    # Do not backdate the latest daily compass or use its AI-written text.
    # Producer scores are descriptive, not independently timestamp-certified market vintages.
    if (m.get("version")!="phase3_adjusted_fred_yahoo_v3" or m.get("date")!=nav_date
        or stamp.astimezone(ZoneInfo("Asia/Taipei")).date().isoformat()!=nav_date
        or stamp>capture or dq.get("overall")!="OK"
        or dq.get("yahoo_status")!="OK" or dq.get("fred_status")!="ON"
        or dq.get("missing_core_yahoo")!=[] or dq.get("missing_core_fred")!=[]):return
    mods=m.get("modules") or {}
    for id,v,part in (("MKT_COMPASS_SCORE",m.get("adjusted_score"),"adjusted_score"),
        ("MKT_TREND_SCORE",(mods.get("trend") or {}).get("score"),"trend"),
        ("MKT_CREDIT_SCORE",(mods.get("credit") or {}).get("score"),"credit")):
        if part=="credit" and dq.get("credit_quality")!="FULL":continue
        add(id,v,"score",{"date":m["date"],"updated_at":m["updated_at"],"data_quality":dq,
            "metric":part,"modules":mods,"raw_score":m.get("raw_score"),"adjusted_score":m.get("adjusted_score"),
            "weights":m.get("weights"),"penalty_points":m.get("penalty_points")},stamp,"MARKET_COMPASS_V3")

def econ_and_opt(report,detail,governed,nav_date,capture,now,add,utc):
    # detail is supplied only by the existing private_mc_detail hash-verified reader.
    if not isinstance(detail,dict) or not isinstance(report,dict):return
    manifest=report.get("financial_econometrics") or {}
    panel=detail.get("panel") or {}
    try:stamp=utc(panel["observed_at"])
    except (KeyError,ValueError,TypeError,AttributeError):return
    if (detail.get("status")!="RESEARCH_ONLY" or detail.get("research_only") is not True
        or any(detail.get(k) is not False for k in ("execution_permission","trade_signal_enabled","production_optimizer_enabled","official_expected_returns_enabled","model_promotion_enabled"))
        or detail.get("version")!=manifest.get("version") or not digest_ok(manifest.get("detail_sha256"))
        or panel.get("nav_as_of")!=nav_date or report.get("nav_as_of")!=nav_date
        or panel.get("research_only") is not True or panel.get("execution_permission") is not False
        or not capture<=stamp<=now or now-stamp>timedelta(days=7)):return
    src={"manifest_sha256":manifest["detail_sha256"],"panel_observed_at":panel["observed_at"]}
    c=panel.get("coverage") or {}; dates=panel.get("timestamps")
    balanced=c.get("balanced_total_return_dates")
    assets=panel.get("assets")
    if (isinstance(assets,list) and all(isinstance(a,dict) for a in assets)
        and count(c.get("asset_count")) and c["asset_count"]==sum(a.get("kind")=="asset" for a in assets)):
        add("ECON_PANEL_ASSETS",c["asset_count"],"",{**src,"coverage":c},stamp,"ECON_PANEL_COVERAGE")
    if (isinstance(dates,list) and isinstance(balanced,list) and all(isinstance(d,str) for d in dates+balanced)
        and len(set(balanced))==len(balanced) and set(balanced)<=set(dates) and all(d<=nav_date for d in dates)):
        add("ECON_BALANCED_WEEKS",len(balanced),"",{**src,"balanced":balanced},stamp,"ECON_PANEL_COVERAGE")
    for id,key in (("ECON_TS_RESEARCH_SERIES","time_series_models"),("ECON_VOL_RESEARCH_SERIES","volatility_models")):
        section=detail.get(key) or {};rows=section.get("rows")
        if (section.get("research_only") is True and section.get("execution_permission") is False
            and section.get("forecast_permission") is False and isinstance(rows,list)
            and all(isinstance(r,dict) and isinstance(r.get("status"),str) for r in rows)
            and dict(Counter(r["status"] for r in rows))==section.get("status_counts")):
            add(id,sum(r["status"]=="RESEARCH_ONLY" for r in rows),"",{**src,"section":key,
                "status_counts":section["status_counts"]},stamp,"ECON_MODEL_COVERAGE")
    opt=(governed or {}).get("MC_ALLOC_SHADOW") or {}
    if (opt.get("status")=="RESEARCH_ONLY" and opt.get("reason")=="OPTIMIZER_INPUT_MATCH_NOT_NUMERICAL_REPLAY"
        and opt.get("promotion")=="BLOCKED" and opt.get("execution_permission") is False
        and opt.get("research_only") is True and digest_ok(opt.get("input_sha256")) and digest_ok(opt.get("result_sha256"))
        and count(opt.get("sample_weeks"))):
        add("OPT_BOUND_SAMPLE_WEEKS",opt["sample_weeks"],"",{**src,"verification":opt},stamp,"MC_OPT_INPUT_MATCH")
    replay=(governed or {}).get("MC_ALLOC_PENALTY_SHADOW") or {}
    rows=replay.get("comparison")
    if not (replay.get("status")=="RESEARCH_ONLY" and replay.get("reason")=="OPTIMIZER_PENALTY_REPLAY_MATCH"
        and digest_ok(replay.get("input_sha256")) and digest_ok(replay.get("result_sha256"))
        and isinstance(rows,list) and all(isinstance(r,dict) and isinstance(r.get("id"),str) for r in rows)
        and len({r["id"] for r in rows})==len(rows)):return
    current=[r for r in rows if r["id"]=="CURRENT"]
    if len(current)!=1:return
    evidence={**src,"verification":replay}
    add("OPT_REPLAY_CANDIDATE_COUNT",len(rows)-1,"",evidence,stamp,"MC_OPT_PENALTY_REPLAY")
    risk=(current[0].get("risk") or {}).get("STUDENT_T_SHRINK") or {}
    var,es,med=(risk.get(k) for k in ("var95_loss","es95_loss","median_return"))
    if number(var) and number(es) and es>=var-1e-10:
        add("OPT_CURRENT_T_ES95",es*100,"%",evidence,stamp,"MC_OPT_13W_STUDENT_T_LOSS")
    if number(med):add("OPT_CURRENT_T_MEDIAN",med*100,"%",evidence,stamp,"MC_OPT_13W_STUDENT_T_RETURN")

def policy_audit(report,nav_date,nav,report_add):
    pol=report.get("portfolio_policy_monitoring") or {}
    active=pol.get("active_policy") or {}
    bands=pol.get("rows");limits=pol.get("limit_checks")
    if (pol.get("version")=="v4.4" and pol.get("as_of")==nav_date
        and pol.get("execution_permission") is False and pol.get("formal_compliance_permission") is False
        and pol.get("exposure_status")=="CAPTURED_RESEARCH_ONLY"
        and active.get("approved") is True and isinstance(active.get("effective_date"),str) and active["effective_date"]<=nav_date
        and number(pol.get("model_nav_twd")) and abs(pol["model_nav_twd"]-nav)<=.01
        and isinstance(bands,list) and isinstance(limits,list)):
        targets=active.get("targets");configured=active.get("limits")
        if (isinstance(targets,dict) and targets and all(isinstance(r,dict) and isinstance(r.get("bucket"),str) for r in bands)
            and len(bands)==len(targets) and {r["bucket"] for r in bands}==set(targets)
            and all(r.get("band_status") in ("WITHIN_BAND","ABOVE_MAX","BELOW_MIN") for r in bands)):
            report_add("ALOC_BAND_BREACH_COUNT",sum(r["band_status"]!="WITHIN_BAND" for r in bands),"",pol,"POLICY_MONITOR_V44")
        if (isinstance(configured,dict) and all(isinstance(r,dict) and isinstance(r.get("metric"),str) for r in limits)
            and len(limits)==len(configured) and {r["metric"] for r in limits}==set(configured)
            and all(r.get("status") in ("WITHIN_LIMIT","ABOVE_LIMIT","UNAVAILABLE") for r in limits)):
            for id,state in (("ALOC_LIMIT_BREACH_COUNT","ABOVE_LIMIT"),("ALOC_LIMIT_UNKNOWN_COUNT","UNAVAILABLE")):
                report_add(id,sum(r["status"]==state for r in limits),"",pol,"POLICY_MONITOR_V44")
    audit=report.get("actual_portfolio_audit") or {};rem=audit.get("remediation") or {}
    close=rem.get("closeout") or {};cases=rem.get("cases")
    if (rem.get("version")=="v4.9.18" and rem.get("status")=="REVIEW_REQUIRED"
        and close.get("status")=="RESEARCH_CLOSEOUT_ONLY" and close.get("execution_permission") is False
        and close.get("formal_attribution_permission") is False and isinstance(cases,list)
        and all(isinstance(r,dict) for r in cases) and close.get("legacy_open_count")==len(cases)):
        report_add("AUDT_OPEN_CASE_COUNT",len(cases),"",rem,"AUDT_CLOSEOUT_V4918")
        reconciled=sum(r.get("resolution_state")=="RESEARCH_RECONCILED_LEGACY_OPEN" for r in cases)
        if close.get("research_reconciled_count")==reconciled:
            report_add("AUDT_RESEARCH_RECONCILED_COUNT",reconciled,"",rem,"AUDT_CLOSEOUT_V4918")
    fp=audit.get("capture_fingerprint_diagnostics") or {};rows=fp.get("rows")
    if (fp.get("version")=="v4.9.17" and fp.get("status")=="RESEARCH_ONLY"
        and fp.get("execution_permission") is False and isinstance(rows,list)
        and all(isinstance(r,dict) and r.get("status") in ("REVIEW_REQUIRED","PROVENANCE_CHECK_PASS") for r in rows)):
        report_add("AUDT_FINGERPRINT_REVIEW_COUNT",sum(r["status"]=="REVIEW_REQUIRED" for r in rows),"",fp,"AUDT_CAPTURE_V4917")

def read_history(row,capture):
    """Owner-scoped read only; exact small result sets, fail closed on truncation or errors."""
    import update_stock_meta as q
    owner=str(UUID(os.environ["CRO_COUNTERFACTUAL_OWNER_UID"]))
    if (str(q.PORTFOLIO_ROW_ID)!="1" or q.SUPABASE_TABLE!="portfolio_db"
        or (row.get("user_id") is not None and str(row["user_id"])!=owner)):return {}
    client=q.connect_supabase();out={}
    for key,table,owner_col,time_col,fields in (
        ("decisions","cro_decision_log_v160","user_id","recorded_at","review_client_generated_at,recorded_at,decision"),
        ("human_cf","cro_counterfactual_result_v1710","user_id","published_at","review_client_generated_at,decision_recorded_at,horizon_weeks,published_at,result"),
        ("shadow_cf","agent_shadow_outcome_v187","owner_id","published_at","run_id,horizon_weeks,published_at,result")):
        try:
            rows=client.table(table).select(fields).eq(owner_col,owner).lte(time_col,capture.isoformat()).limit(1000).execute().data
            if isinstance(rows,list) and len(rows)<1000:out[key]=rows
        except Exception:continue
    return out

def history(sources,nav_date,capture,add,utc):
    if not isinstance(sources,dict):return
    ds=sources.get("decisions")
    def before(v):
        try:return utc(v)<=capture
        except (ValueError,TypeError,AttributeError):return False
    if (isinstance(ds,list) and all(isinstance(r,dict) and before(r.get("recorded_at"))
        and before(r.get("review_client_generated_at")) and r.get("decision") in ("NO_ACTION","DEFER","EXECUTION_REPORTED","REVIEW_ONLY") for r in ds)
        and len({(r["review_client_generated_at"],r["recorded_at"]) for r in ds})==len(ds)):
        add("AGENT_HUMAN_DECISION_COUNT",len(ds),"",{"cutoff":capture.isoformat(),"rows":ds},capture,"HUMAN_DECISION_ASOF")
    for lane,prefix in (("human_cf","AGENT_HUMAN_CF"),("shadow_cf","AGENT_SHADOW_CF")):
        rows=sources.get(lane)
        if not isinstance(rows,list):continue
        good=True;eligible=[];ids=set()
        for r in rows:
            if not isinstance(r,dict) or not before(r.get("published_at")) or r.get("horizon_weeks") not in (4,13):
                good=False;break
            identity=(r.get("run_id"),r["horizon_weeks"]) if lane=="shadow_cf" else (r.get("review_client_generated_at"),r.get("decision_recorded_at"),r["horizon_weeks"])
            if None in identity or identity in ids:good=False;break
            ids.add(identity)
            v=r.get("result") or {}
            if (v.get("version")!="1.7.10" or v.get("protocol")!="FIRST_WEEK_VINTAGE_V1"
                or v.get("horizon_weeks")!=r["horizon_weeks"] or v.get("research_only") is not True
                or v.get("execution_permission") is not False or v.get("causal_attribution") is not False
                or v.get("status") not in ("ARCHIVED_PROXY_RESEARCH_ONLY","UNAVAILABLE")):good=False;break
            if v.get("status")=="ARCHIVED_PROXY_RESEARCH_ONLY":
                try:end=date.fromisoformat(v["end_date"])
                except (ValueError,TypeError,KeyError):good=False;break
                if end+timedelta(days=8)>date.fromisoformat(nav_date):good=False;break
                eligible.append(r)
        if good:
            for h in (4,13):
                add(prefix+str(h)+"_COUNT",sum(r["horizon_weeks"]==h for r in eligible),"",
                    {"cutoff":capture.isoformat(),"lane":lane,"rows":rows},capture,"ARCHIVED_PROXY_OUTCOME_ASOF")
