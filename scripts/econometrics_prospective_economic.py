"""Predeclared prospective paper-portfolio evaluation using immutable 1.5.20 observations.

Do not write trades, forecasts, revised labels or new archive records.
"""
from collections import Counter
import math
import numpy as np
import pandas as pd
from econometrics_historical_research import FLAGS
from econometrics_prospective import read_records,PROTOCOL as ARCHIVE_PROTOCOL,digest,SIGNAL_WEEKS
from econometrics_panel import decision
from econometrics_panel_oos import MODELS
from econometrics_panel_factor import HORIZONS
from econometrics_risk_economic import cash_rebalance,CASH,COST

VERSION="1.5.21"
PROTOCOL="PROSPECTIVE_TOP_QUARTILE_4W_25BP_V1"
START="2026-12-12"
HOLD=4
DELAY=1
BLOCKS=12
MIN_BLOCKS=6
MIN_ASSETS=10
CANDIDATES=("POOLED_OLS","ENTITY_FE","FAMA_MACBETH")
LEGS=("EQUAL_WEIGHT",*CANDIDATES)

def dateplus(d,n):return str((pd.Timestamp(d)+pd.Timedelta(weeks=n)).date())
def finite(v):return isinstance(v,(float,int)) and not isinstance(v,bool) and math.isfinite(v)
def valid(v):return finite(v) and v>-1

def evidence(records):
    return {"freeze":records[0]["freeze"] if records else None,
            "freeze_sha256":records[0]["freeze_sha256"] if records else None,
            "weeks":[{"origin":r["origin"],"observed_at":r["observed_at"],"rows":r["rows"]} for r in records]}

def _validate_evidence(e):
    f=e["freeze"];ws=e["weeks"]
    if not ws:
        if f is not None or e["freeze_sha256"] is not None:raise ValueError("Unexpected freeze")
        return
    if not isinstance(f,dict) or f["protocol"]!=ARCHIVE_PROTOCOL or digest(f)!=e["freeze_sha256"]:
        raise ValueError("Prospective economic freeze mismatch")
    if ws[0]["origin"]!=f["first_origin"] or len(ws)>64:raise ValueError("Invalid archive anchor")
    ids=f["eligible"];origins=[w["origin"] for w in ws]
    if not ids or len(ids)!=len(set(ids)) or origins!=sorted(set(origins)):raise ValueError("Invalid archive cohort")
    for w in ws:
        o=w["origin"];delta=(pd.Timestamp(o)-pd.Timestamp(f["first_origin"])).days
        if delta<0 or delta%7 or delta//7>=64:raise ValueError("Archive date")
        obs=pd.Timestamp(w["observed_at"])
        if not decision(o)<=obs<decision(o)+pd.Timedelta(days=1):raise ValueError("Archive timestamp")
        if [r["asset_id"] for r in w["rows"]]!=ids:raise ValueError("Archive row identity")
        for r in w["rows"]:
            v=r["weekly_return"];p=r["predictions"]
            if v is not None and not valid(v):raise ValueError("Invalid weekly return")
            if p is not None and (delta//7>=SIGNAL_WEEKS or len(p)!=len(MODELS) or any(len(q)!=len(HORIZONS) or not all(finite(x) for x in q) for q in p)):
                raise ValueError("Invalid archived predictions")

def _target(scores):
    """Top quartile with fractional allocation at a tied boundary."""
    n=len(scores);k=max(1,n//4);cut=sorted(scores.values(),reverse=True)[k-1]
    above=[a for a,v in scores.items() if v>cut];ties=[a for a,v in scores.items() if v==cut]
    return {**{a:1/k for a in sorted(above)},**{a:(k-len(above))/(k*len(ties)) for a in sorted(ties)}}

def _weights(rows):
    j=HORIZONS.index(HOLD)
    common=[r for r in rows if r["predictions"] is not None]
    if len(common)<MIN_ASSETS:return None
    ids=[r["asset_id"] for r in common]
    targets={"EQUAL_WEIGHT":{a:1/len(ids) for a in ids}}
    for n in CANDIDATES:
        k=MODELS.index(n);targets[n]=_target({r["asset_id"]:r["predictions"][k][j] for r in common})
    for t in targets.values():t[CASH]=max(0.,1-math.fsum(t.values()))
    return targets

def _wealth(h):return math.fsum(h.values())
def _drift(h,rows):
    return {a:v*(1+rows[a]) if a!=CASH else v for a,v in h.items()}

def _metrics(paths,trades):
    base=np.array([r["net_return"] for r in paths["EQUAL_WEIGHT"]],float)
    out=[]
    for n in LEGS:
        rows=paths[n];r=np.array([x["net_return"] for x in rows],float);g=np.array([x["gross_return"] for x in rows],float)
        wealth=np.r_[1.,np.cumprod(1+r)]
        vol=float(np.std(r,ddof=1)*np.sqrt(52))
        excess=r-base;te=float(np.std(excess,ddof=1)*np.sqrt(52))
        annual_return=float(wealth[-1]**(52/len(r))-1)
        ir=float(np.mean(excess)*52/te) if te>1e-12 else None
        gross=float(np.prod(1+g)-1)
        out.append({"name":n,"weeks":len(r),"gross_return":gross,"net_return":float(wealth[-1]-1),
                    "annualized_return":annual_return,"annualized_volatility":vol,
                    "return_over_volatility_rf0":annual_return/vol if vol>1e-12 else None,
                    "max_drawdown":float(np.min(wealth/np.maximum.accumulate(wealth)-1)),
                    "active_return":float(wealth[-1]-np.prod(1+base)),
                    "tracking_error":te,"information_ratio":ir,
                    "fees_per_initial_capital":math.fsum(x["fee"] for x in trades[n]),
                    "buy_turnover":math.fsum(x["buy"] for x in trades[n]),
                    "sell_turnover":math.fsum(x["sell"] for x in trades[n]),
                    "one_way_turnover":math.fsum((x["buy"]+x["sell"])/2 for x in trades[n])})
    return out

def evaluate(e,archive_status="NOT_ENABLED"):
    _validate_evidence(e)
    out={"version":VERSION,**FLAGS,"protocol":PROTOCOL,"start_not_before":START,"holding_weeks":HOLD,
         "delay_weeks":DELAY,"cost_bps_per_side":25,"planned_blocks":BLOCKS,"minimum_blocks":MIN_BLOCKS,
         "status":"NOT_ENABLED" if archive_status=="NOT_ENABLED" else "WAITING_FOR_FIRST_SIGNAL",
         "archive_status":archive_status,"evidence":e,"first_signal":None,"completed_blocks":0,
         "reason":None,"blocked_origin":None,"blocks":[],"paths":{n:[] for n in LEGS},
         "trades":{n:[] for n in LEGS},"metrics":[],"metrics_basis":None,
         "notes":["Separate predeclared 4-week top-quartile protocol, earliest signal 2026-12-12. Uses only immutable 1.5.20 records and deterministic rules; no old signal backfill, refit, outcome-based choice or trading.",
                  "One-week signal-to-entry delay; first scored return is the following week. All three score strategies and paired equal weight share a signal-date common eligible equity universe; fractional ties at quartile boundary.",
                  "Long-only fully invested paper portfolios; fee 25 bp per risky buy or sell, self-financed, drifted holdings retained, cash zero return. No turnover, weight, beta or volatility cap; risk-adjusted comparison is descriptive, not risk-matched.",
                  "12 nonoverlapping consecutive 4-week blocks, initial and final liquidation fees included (terminal only after all 12). A missing mature signal or required archived return permanently blocks the full path; no favorable-prefix scoring.",
                  "At least six consecutive complete blocks for provisional metrics; no metric on blocked paths. Only all 12 blocks receive RESEARCH_ONLY. Archive returns are first-observed current-vintage proxies, not actual execution or certified PIT."]}
    if not e["weeks"]:
        if archive_status=="ARCHIVE_FAILED":out["status"]="ARCHIVE_FAILED"
        return out
    f=e["freeze"];by={w["origin"]:{r["asset_id"]:r["weekly_return"] for r in w["rows"]} for w in e["weeks"]}
    signals={w["origin"]:w["rows"] for w in e["weeks"]};last=e["weeks"][-1]["origin"]
    start=max(START,f["first_origin"]);out["first_signal"]=start
    if last<start:return out
    held={n:{CASH:1.} for n in LEGS};gross={n:{CASH:1.} for n in LEGS}
    def block(reason,origin):
        out.update(status="BLOCKED",reason=reason,blocked_origin=origin,metrics=[],metrics_basis=None)
        return out
    for k in range(BLOCKS):
        origin=dateplus(start,k*HOLD);entry=dateplus(origin,DELAY);exit=dateplus(entry,HOLD)
        if last<origin:break
        if origin not in signals:return block("MISSING_ARCHIVED_SIGNAL",origin)
        if (pd.Timestamp(origin)-pd.Timestamp(f["first_origin"])).days//7>=SIGNAL_WEEKS:return block("SIGNAL_WINDOW_ENDED",origin)
        targets=_weights(signals[origin])
        if targets is None:return block("INSUFFICIENT_SIGNAL_ASSETS",origin)
        plan={"origin":origin,"entry":entry,"exit":exit,"eligible_assets":len(targets["EQUAL_WEIGHT"])-1,
              "targets":targets,"status":"PENDING_OUTCOMES"}
        out["blocks"].append(plan)
        if last<entry:break
        needed=[dateplus(entry,j) for j in range(1,HOLD+1)]
        # Entry observation itself must have been archived, even though no return from it is scored.
        if entry not in by:return block("MISSING_ENTRY_ARCHIVE",origin)
        risky=set(targets["EQUAL_WEIGHT"])-{CASH}
        for d in needed:
            if d>last:break
            if d not in by or any(not valid(by[d].get(a)) for a in risky):return block("MISSING_ARCHIVED_OUTCOME",origin)
        if last<exit:break
        for n in LEGS:
            old=_wealth(held[n]);oldgross=_wealth(gross[n])
            held[n],buy,sell,fee=cash_rebalance(held[n],old,targets[n])
            gross[n]={a:v*oldgross for a,v in targets[n].items()}
            out["trades"][n].append({"date":entry,"kind":"ENTRY" if k==0 else "REBALANCE","buy":buy,"sell":sell,"fee":fee})
            for j,d in enumerate(needed):
                before=old if j==0 else _wealth(held[n])
                bg=oldgross if j==0 else _wealth(gross[n])
                held[n]=_drift(held[n],by[d]);gross[n]=_drift(gross[n],by[d])
                if k==BLOCKS-1 and j==HOLD-1:
                    terminal=_wealth(held[n])
                    held[n],buy,sell,fee=cash_rebalance(held[n],terminal,{CASH:1.})
                    out["trades"][n].append({"date":d,"kind":"LIQUIDATE","buy":buy,"sell":sell,"fee":fee})
                out["paths"][n].append({"date":d,"net_return":_wealth(held[n])/before-1,"gross_return":_wealth(gross[n])/bg-1})
        plan["status"]="COMPLETE";out["completed_blocks"]+=1
    n=out["completed_blocks"]
    out["status"]="RESEARCH_ONLY" if n==BLOCKS else "COLLECTING"
    if n>=MIN_BLOCKS:
        out["metrics"]=_metrics(out["paths"],out["trades"])
        out["metrics_basis"]="FULL_PATH_LIQUIDATED" if n==BLOCKS else "PROVISIONAL_OPEN_POSITIONS"
    return out

def blank():return evaluate(evidence([]))
def collect(client,prospective):
    status=prospective["status"]
    if status in ("NOT_ENABLED","ARCHIVE_FAILED"):return evaluate(evidence([]),status)
    try:
        records=read_records(client)
        if len(records)!=prospective["archived_weeks"] or (records and records[0]["freeze_sha256"]!=prospective["freeze_sha256"]):
            raise ValueError("Prospective readback changed")
        return evaluate(evidence(records),status)
    except Exception:return evaluate(evidence([]),"ARCHIVE_FAILED")

def validate(value,prospective):
    if value!=evaluate(value["evidence"],value["archive_status"]):raise ValueError("Prospective economics replay mismatch")
    if value["archive_status"]!="ARCHIVE_FAILED":
        if len(value["evidence"]["weeks"])!=prospective["archived_weeks"] or value["evidence"]["freeze_sha256"]!=prospective["freeze_sha256"] or value["archive_status"]!=prospective["status"]:
            raise ValueError("Prospective economic archive coverage mismatch")
    return True
