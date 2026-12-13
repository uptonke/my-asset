"""ECON 1.7.0–1.7.4: private retrospective research data capture, not inference.
Only capture verified reports; never backfill an allegedly untouched holdout.
"""
import hashlib
import json
import math
import re
from collections import Counter
from datetime import date, timedelta
from uuid import UUID

VERSION = "ECON_1.7.0-1.7.4"
MAX_BYTES = 4_000_000
MIN_WEEKS = 104  # conservative engineering policy, not a power theorem
FLAGS = dict(research_only=True, execution_permission=False, ranking_permission=False,
             model_promotion_permission=False, pit_permission=False)

def canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def finite(v):
    return type(v) in (float, int) and math.isfinite(v)

def weeks(ds):
    if not isinstance(ds, list) or len(set(ds)) != len(ds):
        raise ValueError("DATE_IDENTITY")
    d = [date.fromisoformat(x) for x in ds]
    if any(x.isoformat() != y or x.weekday() != 5 for x,y in zip(d,ds)):
        raise ValueError("WEEK_IDENTITY")
    if any(b-a != timedelta(days=7) for a,b in zip(d,d[1:])):
        raise ValueError("NONCONTIGUOUS_WEEKS")
    return ds

def trial_key(commit, panel_hash, specification):
    return digest([commit, panel_hash, specification])

def forecast_matrices(walk, commit, panel_hash):
    dates = weeks(walk["target_dates"])
    specs = walk["specs"]
    rows = []
    registry = []
    identities = set()
    for r in walk["rows"]:
        ident = (r["asset_id"], r["family"], r["window"], r["series"])
        if ident in identities:
            raise ValueError("DUPLICATE_FORECAST_SERIES")
        identities.add(ident)
        family = r["family"]
        names = specs[family]["names"]
        if not names or len(set(names)) != len(names):
            raise ValueError("FORECAST_CANDIDATE_IDENTITY")
        if [f["target_date"] for f in r["folds"]] != dates:
            raise ValueError("FORECAST_DATE_ALIGNMENT")
        actuals, losses, reasons, training, predictions = [], [], [], [], []
        for f in r["folds"]:
            fs = f["forecasts"]
            if [v["name"] for v in fs] != names:
                raise ValueError("INCOMPLETE_CANDIDATE_FAMILY")
            if f["train_end"] is not None and not f["train_start"] <= f["train_end"] < f["target_date"]:
                raise ValueError("TRAIN_LOOKAHEAD")
            training.append([f["train_start"], f["train_end"], f["train_n"]])
            y = f["actual"]
            if y is not None and not finite(y):
                raise ValueError("INVALID_ACTUAL")
            actuals.append(y)
            ls, rs, ps = [], [], []
            for v in fs:
                x, l = v["value"], v["loss"]
                if x is not None and not finite(x):
                    raise ValueError("INVALID_PREDICTION")
                if l is not None:
                    if not finite(l) or not finite(y) or not finite(x):
                        raise ValueError("INVALID_LOSS")
                    if family == "RETURN":
                        expected = (100*(x-y))**2
                    elif family == "VOLATILITY" and x > 0:
                        expected = math.log(x)+(100*y)**2/x
                    else:
                        raise ValueError("LOSS_DOMAIN")
                    if not math.isclose(l, expected, rel_tol=1e-10, abs_tol=1e-12):
                        raise ValueError("LOSS_MISMATCH")
                ls.append(l)
                ps.append(x)
                rs.append(v["reason"] or ("MISSING_TARGET_OR_INVALID_LOSS" if l is None else None))
            losses.append(ls)
            predictions.append(ps)
            reasons.append(rs)
        keys=[]
        for i, name in enumerate(names):
            spec={"lane":"FORECAST", "asset_id":ident[0], "family":family,
                  "window":ident[2], "series":ident[3], "candidate":name,
                  "dates":dates, "minimum_training":specs[family]["min_train"]}
            key=trial_key(commit,panel_hash,spec)
            keys.append(key)
            n=sum(v[i] is not None for v in losses)
            registry.append({"trial_key":key,"specification":spec,
                             "scheduled":len(dates),"training_eligible":sum(t[2]>0 for t in training),
                             "valid":n,"missing_or_failed":len(dates)-n,
                             "status":"COMPLETE" if n==len(dates) and n else "PARTIAL" if n else "UNAVAILABLE"})
        rows.append({"asset_id":ident[0],"family":family,"window":ident[2],"series":ident[3],
                     "candidate_names":names,"trial_keys":keys,"actuals":actuals,"predictions":predictions,
                     "losses":losses,"reasons":reasons,"training":training})
    # Fixed complete cohort by family/window/series; one mean loss per week, not per asset-week.
    groups=[]
    for k in sorted({(r["family"],r["window"],r["series"]) for r in rows}):
        all_rows=[r for r in rows if (r["family"],r["window"],r["series"])==k]
        common=[r for r in all_rows if dates and all(all(v is not None for v in x) for x in r["losses"])]
        names=specs[k[0]]["names"]
        mat=[[math.fsum(r["losses"][t][i] for r in common)/len(common)
              for i in range(len(names))] for t in range(len(dates))] if common else []
        groups.append({"family":k[0],"window":k[1],"series":k[2],"candidate_names":names,
                       "baseline": "HISTORICAL_MEAN" if k[0]=="RETURN" else "HISTORICAL_26",
                       "loss_metric":"MSE_PERCENT_SQUARED" if k[0]=="RETURN" else "QLIKE_PERCENT_VARIANCE",
                       "complete_asset_ids":[r["asset_id"] for r in common],
                       "excluded_asset_count":len(all_rows)-len(common),"mean_loss_matrix":mat,
                       "common_weeks":len(mat),"cohort_basis":"RETROSPECTIVE_COMPLETE_CASE_NOT_PIT"})
    return {"dates":dates,"series":rows,"matched_groups":groups},registry

def strategy_matrices(economic, commit, panel_hash):
    target=weeks(economic["target_dates"])
    ds=target[1:]
    names=economic["methods"]
    mults=economic["cost_multipliers"]
    if not names or len(set(names))!=len(names) or len(set(mults))!=len(mults):
        raise ValueError("STRATEGY_IDENTITY")
    simulations={}
    for s in economic["simulations"]:
        k=(s["cost_multiplier"],s["method"])
        if k in simulations or k[0] not in mults or k[1] not in names:
            raise ValueError("STRATEGY_IDENTITY")
        simulations[k]=s
    registry=[]; matrices=[]
    for mult in mults:
        net_cols=[]; gross_cols=[]; status_cols=[]; keys=[]
        for name in names:
            spec={"lane":"STRATEGY","method":name,"cost_multiplier":mult,
                  "dates":ds,"asset_ids":economic["asset_ids"],"cost_bps_per_side":economic["cost_bps_per_side"],
                  "turnover_cap":economic["turnover_cap"],"execution_delay_weeks":1}
            key=trial_key(commit,panel_hash,spec);keys.append(key)
            s=simulations.get((mult,name))
            fs=s["folds"] if s else []
            if [f["target_date"] for f in fs]!=ds[:len(fs)]:
                raise ValueError("STRATEGY_DATE_ALIGNMENT")
            net=[];gross=[];statuses=[]
            for i,f in enumerate(fs):
                if f["execution_date"]!=target[i] or date.fromisoformat(f["signal_date"])!=date.fromisoformat(target[i])-timedelta(days=7):
                    raise ValueError("STRATEGY_LOOKAHEAD")
                a,b,c=f["net_return"],f["gross_return"],f["cost_fraction"]
                if not all(finite(v) for v in (a,b,c)) or min(a,b)<=-1 or not 0<=c<1 or not math.isclose(a,(1-c)*(1+b)-1,rel_tol=1e-10,abs_tol=1e-12):
                    raise ValueError("STRATEGY_COST_IDENTITY")
                net.append(a);gross.append(b);statuses.append(f["status"])
            n=len(net)
            net_cols.append(net+[None]*(len(ds)-n))
            gross_cols.append(gross+[None]*(len(ds)-n))
            status_cols.append(statuses+[s.get("reason") or "NOT_EVALUATED" if s else "NOT_EVALUATED"]*(len(ds)-n))
            registry.append({"trial_key":key,"specification":spec,"scheduled":len(ds),
                             "valid":n,"missing_or_failed":len(ds)-n,
                             "fallback_or_hold_periods":sum(x not in ("OK","NO_TRADE") for x in statuses),
                             "source_status":s["status"] if s else "NOT_EVALUATED",
                             "status":"COMPLETE" if n==len(ds) and n else "PARTIAL" if n else "UNAVAILABLE"})
        mat=[list(x) for x in zip(*net_cols)]
        matrices.append({"cost_multiplier":mult,"candidate_names":names,"trial_keys":keys,
                         "baseline":"EQUAL_WEIGHT","net_returns":mat,
                         "gross_returns":[list(x) for x in zip(*gross_cols)],
                         "period_status":[list(x) for x in zip(*status_cols)],
                         "common_weeks":sum(all(v is not None for v in x) for x in mat),
                         "basis":"WEEKLY_HYPOTHETICAL_TWD_TOTAL_RETURN_PROXY"})
    return {"dates":ds,"scenarios":matrices},registry

def build(detail, report_id, commit):
    if str(UUID(report_id))!=report_id or not re.fullmatch(r"[a-f0-9]{40}",commit):
        raise ValueError("REPORT_IDENTITY")
    if detail.get("status")!="RESEARCH_ONLY" or detail.get("execution_permission") is not False:
        raise ValueError("SOURCE_NOT_RESEARCH")
    # Ignore capture wall clock for identical observed input content. Commit differences
    # are version identities, never counts of independent statistical trials.
    panel=detail["panel"]
    panel_hash=digest({k:v for k,v in panel.items() if k!="observed_at"})
    forecast, a=forecast_matrices(detail["walkforward"],commit,panel_hash)
    strategy,b=strategy_matrices(detail["economic_validation"],commit,panel_hash)
    trials=a+b
    if len({r["trial_key"] for r in trials})!=len(trials):
        raise ValueError("DUPLICATE_TRIAL")
    f=[x["common_weeks"] for x in forecast["matched_groups"]]
    s=[x["common_weeks"] for x in strategy["scenarios"]]
    counts=dict(Counter(r["status"] for r in trials))
    result={"version":VERSION,**FLAGS,"report_id":report_id,"commit":commit,
            "source_panel_sha256":panel_hash,"source_observed_at":panel["observed_at"],
            "source_report_sections_sha256":digest([detail["walkforward"],detail["economic_validation"]]),
            "trial_registry":{"coverage":"OBSERVED_SOURCE_FAMILIES_ONLY_NOT_ALL_HISTORICAL_SEARCH",
                              "trials":trials,"counts":counts,"independent_trial_count":None},
            "forecast_loss_matrix":forecast,"strategy_return_matrix":strategy,
            "holdout_audit":{"status":"CONTAMINATED_HOLDOUT","basis":"PREVIOUSLY_RESEARCHED_RETROSPECTIVE_PROTOCOLS",
                             "forecast_target_dates":forecast["dates"],"strategy_target_dates":strategy["dates"],
                             "overlap_dates":sorted(set(forecast["dates"])&set(strategy["dates"])),
                             "untouched_holdout_certified":False,
                             "prospective_archive_status":detail.get("prospective",{}).get("status","UNKNOWN")},
            "readiness":{"status":"RESEARCH_CAPTURE_ONLY","minimum_common_weeks_policy":MIN_WEEKS,
                         "max_forecast_common_weeks":max(f,default=0),"max_strategy_common_weeks":max(s,default=0),
                         "dsr":"BLOCKED_INCOMPLETE_TRIAL_REGISTRY","pbo":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY",
                         "reality_check":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY","spa":"BLOCKED_NO_ADMITTED_TRIAL_FAMILY"}}
    if len(canonical(result))>MAX_BYTES:
        raise ValueError("ARCHIVE_PAYLOAD_LIMIT")
    return result

def capture(client, detail, report_id, commit):
    # Compact acknowledgement only; never log raw report or exception text.
    try:
        value=build(detail,report_id,commit)
        raw=canonical(value)
        sha=hashlib.sha256(raw).hexdigest()
        receipt=client.rpc("archive_econ_research_v174",{"p_report_id":report_id,"p_commit":commit,
                            "p_sha256":sha,"p_payload":raw.decode("utf-8")}).execute().data
        if not isinstance(receipt,dict) or receipt.get("status") not in ("ARCHIVED","ALREADY_ARCHIVED") or receipt.get("payload_sha256")!=sha or receipt.get("report_id")!=report_id:
            return "ARCHIVE_UNCONFIRMED"
        return receipt["status"]
    except Exception as exc:
        if getattr(exc,"code",None) in ("PGRST202","42883"):
            return "NOT_ENABLED"
        return "ARCHIVE_BLOCKED"
