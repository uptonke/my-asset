"""Origin-censored factor and frozen conditional covariance adapters."""
import numpy as np
from monte_carlo_factor import factor_scenario
from monte_carlo_history import conditional_covariance_research

FACTOR="FACTOR_SCENARIO"
HYBRIDS=("HYBRID_NORMAL_EWMA_SHRINK_0.25","HYBRID_T_EWMA_SHRINK_0.25")
EXTRA_MODELS=(FACTOR,"EWMA_SHRINK_0.25")+HYBRIDS


def origin_adapter(panel,holdings,assets,w):
    # Index only relevant series, then restrict both timestamps and rows BEFORE estimation.
    ids={a["asset_id"] for a in assets}|{"benchmark:"+h["bucket"] for h in holdings}
    ai=panel["columns"].index("asset_id")
    ti=panel["columns"].index("timestamp")
    by_date={}
    for row in panel["rows"]:
        if row[ai] in ids:by_date.setdefault(row[ti],[]).append(row)
    metadata=[a for a in panel["assets"] if a["asset_id"] in ids]
    grid=panel["timestamps"]
    index={d:i for i,d in enumerate(grid)}

    def run(td,tr,horizon,n_sims,seed):
        origin=td[-1]
        i=index[origin]
        # Auxiliary models have at most 104 historical observations; even in the
        # 52-week lane this is a predeclared additional information set.
        dates=grid[max(0,i-103):i+1]
        cut={"timestamps":dates,"assets":metadata,"columns":panel["columns"],
             "rows":[row for d in dates for row in by_date.get(d,[])]}
        inputs=(td,np.asarray(tr),w,holdings,assets,{})
        forecasts={}
        diagnostics={}
        try:
            record=factor_scenario(cut,inputs,horizon,n_sims,seed)
            forecasts[FACTOR]=record
            diagnostics[FACTOR]={"reason":record.get("reason"),
                "blocking_reasons":record.get("diagnostics",{}).get("blocking_reasons",[]),
                "blocked_assets":[{"asset_id":a["asset_id"],"reason":a["reason"]}
                    for a in record.get("diagnostics",{}).get("assets",[]) if a["status"]=="BLOCKED"],
                "factor_weeks":record.get("factor_weeks"),
                "residual_weeks":record.get("residual_weeks")}
        except Exception:
            forecasts[FACTOR]={"status":"UNAVAILABLE","reason":"FACTOR_ADAPTER_FAILED"}
        try:
            result=conditional_covariance_research(cut,inputs,horizon,n_sims,seed)
            for name in EXTRA_MODELS[1:]:
                rec=result.get("models",{}).get(name,{"status":"UNAVAILABLE","reason":result.get("reason","CONDITIONAL_MODEL_MISSING")})
                forecasts[name]=rec
                if name in HYBRIDS:
                    n="NORMAL" if name==HYBRIDS[0] else "T"
                    diagnostics[name]={"status":rec["status"],"fallback_count":rec.get("fallback_count"),
                        "fallback_weight":rec.get("fallback_weight"),
                        "fallback_assets":[{"asset_id":a["asset_id"],"reason":a.get(n+"_reason")}
                            for a in result.get("marginal_evidence",[]) if a.get(n)!="GARCH"]}
        except Exception:
            for name in EXTRA_MODELS[1:]:
                forecasts[name]={"status":"UNAVAILABLE","reason":"CONDITIONAL_ADAPTER_FAILED"}
        return forecasts,{"window_start":dates[0],"window_end":origin,
                           "auxiliary_weeks":len(dates),"models":diagnostics}
    return run
