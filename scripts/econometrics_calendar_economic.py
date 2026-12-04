"""Calendar, inception-aware coverage and retrospective economic diagnostics.

No certification of historical vintages, actual fills, short availability,
or investment permissions. Preserve the original research sections.
"""
from collections import Counter,defaultdict
import math
import numpy as np
import pandas as pd
from performance_calendar import HISTORICAL_CLOSURES,exchange,required_session
from econometrics_panel import COLUMNS
from econometrics_panel_factor import HORIZONS,compound,finite,contiguous
from econometrics_panel_oos import (panel_inputs,run_protocol,aggregate,REGIMES,MIN_REGIME_DATES,
    MIN_ENTITIES,MODELS)
from econometrics_oos_extensions import sort_members
from econometrics_research_extensions import envelope

INCEPTION={"BOXX":{"date":"2022-12-27","evidence":"https://funds.alphaarchitect.com/funds/",
                   "basis":"ISSUER_REPORTED_INCEPTION"}}
EXTENDED=104
COST_BPS=(10,25,50)
DELAY=1
MIN_BLOCKS=4
CANDIDATES=MODELS[2:]

def calendar_audit(panel):
    corrections=[]
    for name,entries in sorted(HISTORICAL_CLOSURES.items()):
        for d,url in sorted(entries.items()):
            expected=required_session(name,d)
            if expected>=d:raise ValueError("Historical closure conflict")
            corrections.append({"calendar":name,"closure_date":str(d.date()),"expected_session":str(expected.date()),"evidence":url})
    # Audit the actual weekly canonical marks, never infer a price from calendar.
    affected=[]
    for a in panel["assets"]:
        if a["kind"]!="benchmark" or not a["ticker"].endswith((".TW",".TWO")):continue
        for v in panel["rows"]:
            r=dict(zip(COLUMNS,v))
            if r["asset_id"]!=a["asset_id"]:continue
            cutoff=pd.Timestamp(r["timestamp"])-pd.Timedelta(days=1)
            # Include only the historically verified closure interval.
            entries=HISTORICAL_CLOSURES["XTAI"]
            if not entries or not min(entries)<=cutoff<=max(entries)+pd.Timedelta(days=2):continue
            expected=required_session("XTAI",cutoff)
            baseline=pd.Timestamp(exchange("XTAI").date_to_session(cutoff,direction="previous")).tz_localize(None).normalize()
            mark=r["price_date"]
            expected_str=str(expected.date())
            affected.append({"ticker":a["ticker"],"week":r["timestamp"],"package_session":str(baseline.date()),
                "expected_session":expected_str,"observed_mark":mark,
                "status":"MATCHED" if mark==expected_str and finite(r["adjusted_price"]) else "MISSING_OR_CONFLICT",
                "reason":r["reason"]})
    return {**envelope("1.0.8","RESEARCH_ONLY" if affected and all(r["status"]=="MATCHED" for r in affected) else "PARTIAL" if affected else "INSUFFICIENT_DATA"),
            "corrections":corrections,"affected_marks":affected,"matched_marks":sum(r["status"]=="MATCHED" for r in affected),
            "notes":["Verified TWSE January 2023 settlement-only/holiday dates override the package; existing strict exact-session price checks remain.",
                     "This is a targeted historical correction, not a complete independent audit of every exchange date. No synthesized prices."]}

def inception_audit(coverage,dates):
    prev={d:dates[i-1] for i,d in enumerate(dates) if i}
    rows=[]
    for r in coverage["series"]:
        meta=INCEPTION.get(r["ticker"]);pre=0;missing=[]
        for m in r["missing"]:
            # A weekly return requires two post-inception valuation boundaries.
            # Do not classify unknown or provider-only first dates as inception.
            d=m["date"];p=prev.get(d)
            before=bool(meta and p and pd.Timestamp(p)-pd.Timedelta(days=1)<pd.Timestamp(meta["date"]))
            classification="PRE_INCEPTION_BOUNDARY" if before else "UNRESOLVED_GAP"
            pre+=int(before)
            missing.append({"date":d,"classification":classification,"original_reason":m["reason"]})
        expected=r["expected_returns"]-pre
        unresolved=r["missing_returns"]-pre
        rows.append({"ticker":r["ticker"],"inception":meta,"raw_expected":r["expected_returns"],"valid":r["valid_returns"],
                     "pre_inception":pre,"eligible_expected":expected,"unresolved":unresolved,
                     "status":"RESEARCH_ONLY" if expected>0 and unresolved==0 else "PARTIAL" if r["valid_returns"] else "INSUFFICIENT_DATA",
                     "missing":missing})
    return {**envelope("1.0.9","RESEARCH_ONLY" if rows and all(r["status"]=="RESEARCH_ONLY" for r in rows) else "PARTIAL" if any(r["valid"] for r in rows) else "INSUFFICIENT_DATA"),
            "series":rows,"notes":["Raw 1.0.7 counts are unchanged. Only issuer-documented inception boundaries can be excluded from the diagnostic denominator.",
                                   "No inferred inception from first provider quote; unresolved gaps remain unresolved."]}

def grouped(origins):
    rows=[]
    for name in REGIMES:
        subset=[o for o in origins if o["regime"]["name"]==name]
        scores=aggregate(subset,MIN_REGIME_DATES,with_tests=False) if name!="UNKNOWN" else []
        rows.append({"name":name,"scheduled_origins":len(subset),"horizons":scores,
                     "status":"UNCLASSIFIED" if name=="UNKNOWN" else "RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in scores) else "INSUFFICIENT_DATA"})
    return rows

def extended_regime(panel,cross,oos):
    _,dates,x,y,g=panel_inputs(panel,cross)
    folds,targets=run_protocol("PURGED_EXPANDING",dates,x,y,g,count_override=EXTENDED)
    ext=[o for f in folds for o in f["origins"]]
    recent=[o for f in oos["walkforward"]["folds"] for o in f["origins"]]
    recent_dates={o["feature_date"] for o in recent}
    scopes=[]
    for name,oo in (("ORIGINAL_52",recent),("EXTENDED_104",ext),("EARLIER_ONLY",[o for o in ext if o["feature_date"] not in recent_dates])):
        rows=grouped(oo)
        scopes.append({"name":name,"scheduled_origins":len(oo),"first":oo[0]["feature_date"] if oo else None,
                       "last":oo[-1]["feature_date"] if oo else None,"groups":rows,
                       "status":"RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rows) else "INSUFFICIENT_DATA"})
    return {**envelope("1.5.6.3",scopes[1]["status"]),"extended_origins":len(targets),"scheduled_folds":len(folds),
            "valid_folds":sum(f["status"]=="RESEARCH_ONLY" and all(m["status"]=="RESEARCH_ONLY" for m in f["models"]) for f in folds),
            "folds":[{k:f[k] for k in ("fit_origin","test_start","test_end","train_dates","train_rows","last_train_label_end","label_cutoff","status")} for f in folds],
            "scopes":scopes,"notes":["Fixed latest 104 mature origins, original 52 unchanged and earlier-only subset. Same 4-week expanding fits, maturity purge, 26-week regime and 20% cutoff.",
                                    "Early folds lacking training history remain scheduled and unscored. At least 12 matched origins per state; no regime refit, tuning or independent confirmation."]}

def roundtrip(r,bps):
    c=bps/10000.
    # Spend 100% cash inclusive of buy fee; liquidate net of sell fee.
    return float((1+r)*(1-c)/(1+c)-1)

def sort_backtest(panel,oos):
    dates=panel["timestamps"];idx={d:i for i,d in enumerate(dates)}
    values={}
    for v in panel["rows"]:
        r=dict(zip(COLUMNS,v))
        values[(r["asset_id"],r["timestamp"])]=r["twd_total_return_proxy"]
    origins=[o for f in oos["walkforward"]["folds"] for o in f["origins"]]
    horizons=[]
    for j,h in enumerate(HORIZONS):
        blocks=[]
        # Fixed offset zero, nonoverlapping h-week holdings. No rolling overlap.
        for o in origins[::h]:
            i=idx[o["feature_date"]];entry=i+DELAY;exit=entry+h
            cand=[r for r in o["rows"] if all(finite(v) for p in r["predictions"] for v in p)]
            ids=[r["asset_id"] for r in cand]
            high={}
            for k,name in enumerate(CANDIDATES,2):
                _,hi=sort_members([r["predictions"][k][j] for r in cand],ids) if len(ids)>=MIN_ENTITIES else (None,None)
                high[name]=hi
            block={"origin":o["feature_date"],"entry":dates[entry] if entry<len(dates) else None,
                   "exit":dates[exit] if exit<len(dates) else None,"eligible":len(ids),
                   "groups":{k:v or [] for k,v in high.items()},"status":"INSUFFICIENT_PREDICTIONS",
                   "gross":None,"net":[]}
            # Fix all memberships BEFORE checking future returns. Common complete
            # universe across all candidates and equal-weight benchmark.
            if len(ids)>=MIN_ENTITIES and all(high.values()):
                if exit>=len(dates):block["status"]="UNMATURED_DELAYED_LABEL"
                elif not contiguous(dates[i:exit+1]):block["status"]="IRREGULAR_DATES"
                else:
                    realized={a:compound([values.get((a,d)) for d in dates[entry+1:exit+1]]) for a in ids}
                    if any(r is None for r in realized.values()):block["status"]="MISSING_HOLDING_RETURN"
                    else:
                        gross={"EQUAL_WEIGHT":float(np.mean(list(realized.values())))}
                        gross.update({k:float(np.mean([realized[a] for a in v])) for k,v in high.items()})
                        block.update(status="MATCHED",gross=gross,net=[{"bps_per_side":b,"returns":{k:roundtrip(v,b) for k,v in gross.items()}} for b in COST_BPS])
            elif len(ids)>=MIN_ENTITIES:block["status"]="TIED_GROUPS"
            blocks.append(block)
        valid=[b for b in blocks if b["status"]=="MATCHED"]
        # Do not silently compound across missing blocks. Means are descriptive,
        # linked paths only when every scheduled block is complete.
        scenarios=[]
        for bps in COST_BPS:
            metrics=[]
            for name in ("EQUAL_WEIGHT",*CANDIDATES):
                ret=[next(n["returns"][name] for n in b["net"] if n["bps_per_side"]==bps) for b in valid]
                base=[next(n["returns"]["EQUAL_WEIGHT"] for n in b["net"] if n["bps_per_side"]==bps) for b in valid]
                enough=len(ret)>=MIN_BLOCKS
                link=bool(enough and len(valid)==len(blocks) and all(a["exit"]==b["entry"] for a,b in zip(blocks,blocks[1:])))
                metrics.append({"model":name,"n":len(ret),"mean_net":float(np.mean(ret)) if enough else None,
                    "mean_excess":float(np.mean(np.asarray(ret)-np.asarray(base))) if enough else None,
                    "mean_gross":float(np.mean([b["gross"][name] for b in valid])) if enough else None,
                    "linked_net":float(np.prod(1+np.asarray(ret))-1) if link else None})
            scenarios.append({"bps_per_side":bps,"metrics":metrics})
        horizons.append({"weeks":h,"status":"RESEARCH_ONLY" if len(valid)>=MIN_BLOCKS else "INSUFFICIENT_DATA",
            "scheduled_blocks":len(blocks),"matched_blocks":len(valid),"reason_counts":dict(Counter(b["status"] for b in blocks)),
            "blocks":blocks,"scenarios":scenarios})
    return {**envelope("1.5.10","RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in horizons) else "INSUFFICIENT_DATA"),
            "delay_weeks":DELAY,"cost_bps_per_side":list(COST_BPS),"minimum_blocks":MIN_BLOCKS,"horizons":horizons,
            "notes":["Long-only top quartile vs equal-weight same forecast universe; full cash purchase and liquidation each block, no within-block rebalance, no shorts.",
                     "Original 52 forecasts; fixed nonoverlap offset zero. Signal t, hypothetical entry at t+1 weekly mark, h-week holding ending t+1+h. All model groups fixed before matching return labels.",
                     "Equal initial weights, compound each holding's TWD adjusted proxy returns. Every forecast-eligible asset requires complete holding returns or the entire common block is unscored.",
                     "Cost sensitivity 10/25/50 bp per side, includes hypothetical combined trading/FX/slippage friction; not verified taxes, fills, liquidity, or borrow. Cash-inclusive buy and liquidation fees: (1+gross)*(1-c)/(1+c)-1.",
                     "Four matched blocks minimum for descriptive means, no significance or annualization. Linked returns only if every scheduled block matched and adjacent entry/exit dates coincide. Current-vintage post-hoc research, not production economic validation."]}

def build_calendar_economic(panel,cross,oos,recovery):
    return {"revision":"1.0.9+1.5.10","research_only":True,"execution_permission":False,"forecast_permission":False,
            "calendar":calendar_audit(panel),"inception":inception_audit(recovery["coverage"],panel["timestamps"]),
            "extended_regime":extended_regime(panel,cross,oos),"sort_backtest":sort_backtest(panel,oos)}

def validate_calendar_economic(value,panel,cross,oos,recovery):
    if value!=build_calendar_economic(panel,cross,oos,recovery):raise ValueError("Calendar economic research contract mismatch")
    return True
