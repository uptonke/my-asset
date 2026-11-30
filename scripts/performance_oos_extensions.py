"""v3.9.1/2 research-only historical ledger cohorts and matched-date sensitivity."""
import math
import numpy as np
import pandas as pd
from performance_oos_risk_budget import validate_oos,METHODS
from performance_portfolio_risk import mark,CASH,BUCKETS

CATEGORIES={"美股":"USD","台股":"TWD","基金":"TWD","加密貨幣":"USD"}

def ledger_universe(tx,signal,market):
    # Date-only transaction records: exclude the signal date itself.
    positions={};categories={}
    for x in tx:
        if pd.Timestamp(x["date"])>=signal or x.get("type") not in ("buy","sell"):continue
        t=x["ticker"]
        positions[t]=positions.get(t,0.)+float(x["qty"])
        categories.setdefault(t,set()).add(x.get("category"))
    if any(not math.isfinite(v) or v< -1e-8 for v in positions.values()):
        raise ValueError("NEGATIVE_OR_INVALID_HISTORICAL_INVENTORY")
    active=sorted(t for t,v in positions.items() if v>1e-8)
    hs=[]
    for t in active:
        cats=categories[t];m=market["assets"].get(t,{})
        if len(cats)!=1:raise ValueError("AMBIGUOUS_HISTORICAL_CATEGORY: "+t)
        cat=next(iter(cats))
        if (cat not in CATEGORIES or m.get("currency")!=CATEGORIES[cat]
                or m.get("bucket") not in BUCKETS or m.get("error")
                or t in market.get("quarantined",{})):
            raise ValueError("HISTORICAL_ASSET_UNVERIFIED: "+t)
        hs.append({"ticker":t,"currency":m["currency"],"bucket":m["bucket"]})
    hs.append({"ticker":CASH,"currency":"TWD","bucket":"cash"})
    return hs

def cohort_returns(hs,market,dates):
    rows=[]
    for d in dates:
        row={}
        for h in hs:
            t=h["ticker"]
            try:row[t]=1. if t==CASH else mark(t,market["assets"][t],market["fx"],d)
            except Exception as exc:raise ValueError("MISSING_HISTORICAL_MARK: "+t+" "+str(d.date())) from exc
        rows.append(row)
    frame=pd.DataFrame(rows,index=dates)
    if not np.isfinite(frame.to_numpy()).all() or (frame<=0).any().any():
        raise ValueError("INVALID_HISTORICAL_MARK")
    return frame.pct_change(fill_method=None).iloc[1:]

def validate_ledger_cohorts(ex,tx,market,weeks=104,*,execution_mode="reject"):
    out={"version":"v3.9.1","status":"INSUFFICIENT_SAMPLE","execution_permission":False,
         "method":"LEDGER_AS_OF_ACTIVE_COHORTS_INDEPENDENT_FOLDS","execution_mode":execution_mode,"folds":[],
         "notes":["Universe from date-only ledger events strictly before each signal; includes previously sold assets when historically active, excludes future purchases. No present weights.",
                  "Independent five-week trials reset to a common feasible allocation per cohort. Not a linked portfolio NAV or actual historical investment return.",
                  "Retrospective ledger and current source metadata/price revisions; missing historical delisted prices, corrected transactions, and unknown full opportunity set remain limitations. Not certified point-in-time universe.",
                  "No missing asset removal, no future-period price availability used for membership. Failed folds remain visible; summaries conditional on evaluable folds.",
                  "52 training weeks, one execution delay week, four holding weeks. TWD price-only, no dividends. Current sandbox policy applied retrospectively."]}
    cutoff=pd.Timestamp(ex["cutoff"])
    dates=pd.date_range(cutoff-pd.Timedelta(weeks=weeks),cutoff,freq="7D")
    # Anchor schedule at the beginning of the declared lookback; no future
    # returns or membership determine the signal dates.
    for k in range(52,len(dates)-5,5):
        signal=dates[k]
        fold={"signal_date":str(signal.date()),"execution_date":str(dates[k+1].date()),
              "test_end":str(dates[k+5].date()),"status":"UNAVAILABLE","tickers":[]}
        try:
            hs=ledger_universe(tx,signal,market)
            fold["tickers"]=[h["ticker"] for h in hs]
            if len(hs)<2:raise ValueError("NO_HISTORICAL_RISK_ASSETS")
            # Membership is fixed before any quote access. Future missing quotes
            # invalidate the entire fold instead of removing that asset.
            returns=cohort_returns(hs,market,dates[k-52:k+6])
            result=validate_oos({"holdings":hs},returns,execution_mode=execution_mode)
            if result["status"]!="RESEARCH_ONLY":raise ValueError(result["status"])
            fold.update(status="RESEARCH_ONLY",initial_weights=result["initial_weights"],
                        methods=result["aggregates"])
        except Exception as exc:fold["reason"]=str(exc)[:180]
        out["folds"].append(fold)
    valid=[f for f in out["folds"] if f["status"]=="RESEARCH_ONLY"]
    out.update(candidate_folds=len(out["folds"]),valid_folds=len(valid),failed_folds=len(out["folds"])-len(valid))
    if valid:
        out["status"]="PARTIAL_RESEARCH_ONLY" if len(valid)!=len(out["folds"]) else "RESEARCH_ONLY"
        out["comparison"]={m:{"median_fold_return_pct":float(np.median([f["methods"][m]["net_return_pct"] for f in valid])),
                              "worst_fold_return_pct":min(f["methods"][m]["net_return_pct"] for f in valid),
                              "median_excess_vs_buy_hold_pp":float(np.median([f["methods"][m]["net_return_pct"]-f["methods"]["buy_hold"]["net_return_pct"] for f in valid])),
                              "failed_rebalances":sum(f["methods"][m]["failed_rebalances"] for f in valid)}
                           for m in METHODS}
    return out

# One-factor-at-a-time, not a Cartesian optimizer. The baseline is predeclared.
BASE={"training_weeks":52,"holding_weeks":4,"turnover_cap":.10,"cost_multiplier":1.,"initial_method":"equal_projection"}
VARIANTS=[("baseline",{}),("training_26",{"training_weeks":26}),("training_104",{"training_weeks":104}),
          ("turnover_5",{"turnover_cap":.05}),("turnover_15",{"turnover_cap":.15}),
          ("holding_8",{"holding_weeks":8}),("holding_12",{"holding_weeks":12}),
          ("cost_half",{"cost_multiplier":.5}),("cost_double",{"cost_multiplier":2.}),
          ("initial_min_variance",{"initial_method":"minimum_variance"})]

def sensitivity(ex,returns,*,execution_mode="reject"):
    out={"version":"v3.9.2","status":"INSUFFICIENT_SAMPLE","execution_permission":False,"execution_mode":execution_mode,"variants":[],
         "notes":["Current fixed universe, still selected retrospectively; this is robustness, not prospective validation.",
                  "Predeclared one-factor-at-a-time variants; same evaluation dates, execution delay, policy and return basis; no winner selection.",
                  "Unavailable training windows remain unavailable; no shortened training or data imputation. Final holding block may be truncated for equal dates.",
                  "Cost multiplier changes estimated transaction costs, not the variance/risk-budget objective. Initial min variance uses only first training window.",
                  "Risk-budget RMSE requires >=20 evaluation weeks. TWD price-only; no dividend adjustment. No strategic-weight variant without a dated approved target."]}
    # Require baseline plus five evaluation weeks. Longer training gets included
    # only if it also leaves at least five weeks; all runnable variants share dates.
    n=len(returns)
    offset=104 if n>=109 else 52
    out["available"]=n;out["required"]=57
    for label,change in VARIANTS:
        params={**BASE,**change}
        row={"id":label,"parameters":params,"status":"INSUFFICIENT_SAMPLE"}
        if n>=offset+5 and params["training_weeks"]<=offset:
            try:
                r=validate_oos(ex,returns,**params,evaluation_offset=offset,allow_partial_final=True,execution_mode=execution_mode)
                row.update(status=r["status"])
                if r["status"]=="RESEARCH_ONLY":
                    row.update(start=r["start"],end=r["end"],evaluation_weeks=r["evaluation_weeks"],
                               aggregates=r["aggregates"])
            except Exception as exc:row.update(status="UNAVAILABLE",reason=str(exc)[:180])
        out["variants"].append(row)
    valid=[v for v in out["variants"] if v["status"]=="RESEARCH_ONLY"]
    if not valid:return out
    if len({(v["start"],v["end"],v["evaluation_weeks"]) for v in valid})!=1:
        raise ValueError("Sensitivity date mismatch")
    out.update(status="RESEARCH_ONLY" if len(valid)==len(VARIANTS) else "PARTIAL_RESEARCH_ONLY",
               start=valid[0]["start"],end=valid[0]["end"],evaluation_weeks=valid[0]["evaluation_weeks"],
               valid_variants=len(valid),total_variants=len(VARIANTS))
    fields=("net_return_pct","annualized_vol_pct","max_drawdown_pct","turnover_sum_pct","cost_pct_initial_nav","realized_budget_rmse_pp","failed_rebalances","policy_breach_weeks","successful_rebalances","projected_rebalances")
    out["robustness"]={}
    for m in METHODS:
        out["robustness"][m]={}
        for key in fields:
            values=[v["aggregates"][m].get(key) for v in valid]
            values=[v for v in values if v is not None and math.isfinite(v)]
            if values:out["robustness"][m][key]={"min":min(values),"median":float(np.median(values)),"max":max(values),"count":len(values)}
    if out["evaluation_weeks"]<20:out["warnings"]=["SMALL_OOS_SAMPLE"]
    return out
