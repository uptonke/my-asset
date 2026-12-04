"""Turnover-aware, common-period economic research, 1.5.11–1.5.15.

All signals are the existing purged panel forecasts. These are hypothetical
long-only paths on current-vintage adjusted TWD return proxies, not executions.
"""
from collections import defaultdict,Counter
import math
import numpy as np
from econometrics_panel import COLUMNS
from econometrics_panel_factor import HORIZONS,finite,contiguous,hac_ols,apply_family_holm
from econometrics_panel_oos import MODELS,MIN_ENTITIES
from econometrics_research_extensions import envelope

CANDIDATES=MODELS[2:]
NAMES=("EQUAL_WEIGHT","BUY_HOLD","VT",*CANDIDATES)
VT="benchmark:global_equity"
TW="benchmark:taiwan_equity"
COSTS=(10,25,50)
DELAYS=(1,2)
FRACTIONS=(20,25,33)
PRIMARY=(25,1,25)
MIN_WEEKS=26
EXPOSURES=("market_beta_52w","realized_vol_annual_26w","momentum_1m","momentum_3m")

def equal(ids):
    return {a:1./len(ids) for a in ids} if ids else {}

def upper_group(scores,ids,pct):
    # Same cutoff tie convention as 1.5.10; cannot overlap the low group.
    k=len(ids)*pct//100
    if k<2:return []
    order=sorted(scores)
    lo,hi=order[k-1],order[-k]
    if lo>=hi:return []
    return [a for a,v in zip(ids,scores) if v>=hi]

def rebalance(old,wealth,target,cost):
    """Self-financing post-fee target weights, not target-minus-old naive fees.
    Solve V' + c * sum_i |V' w_i - old_i| = V.
    Includes initial cash (old empty). No borrowing or cash residual.
    """
    if wealth<=0 or cost<0 or cost>=1 or not target or any(v<0 for v in target.values()) or abs(sum(target.values())-1)>1e-12:
        raise ValueError("Invalid rebalance contract")
    ids=sorted(set(old)|set(target))
    w=np.array([target.get(a,0.) for a in ids],float)
    held=np.array([old.get(a,0.) for a in ids],float)
    post=float(wealth)
    for _ in range(16):
        post=float(wealth-cost*np.abs(post*w-held).sum())
    new=post*w;delta=new-held
    buy=float(np.maximum(delta,0).sum());sell=float(np.maximum(-delta,0).sum())
    fee=cost*(buy+sell)
    if post<=0 or abs(post+fee-wealth)>1e-10*wealth:
        raise ValueError("Self financing residual")
    return {a:float(v) for a,v in zip(ids,new) if v>0},buy,sell,fee

def inputs(panel,oos):
    dates=panel["timestamps"];rows={}
    for v in panel["rows"]:
        r=dict(zip(COLUMNS,v));rows[(r["asset_id"],r["timestamp"])]=r
    meta={a["asset_id"]:a for a in panel["assets"]}
    origins=[o for f in oos["walkforward"]["folds"] for o in f["origins"]]
    return dates,rows,meta,origins

def schedule(dates,origins,h,delay,pct):
    j=HORIZONS.index(h);index={d:i for i,d in enumerate(dates)};plans=[]
    for o in origins[::h]:
        i=index[o["feature_date"]];entry=i+delay;end=entry+h
        candidates=[r for r in o["rows"] if all(finite(v) for p in r["predictions"] for v in p)]
        ids=[r["asset_id"] for r in candidates]
        targets={"EQUAL_WEIGHT":equal(ids)}
        for k,name in enumerate(CANDIDATES,2):
            targets[name]=equal(upper_group([r["predictions"][k][j] for r in candidates],ids,pct))
        status="READY"
        if len(ids)<MIN_ENTITIES:status="INSUFFICIENT_PREDICTIONS"
        elif not all(targets.values()):status="TIED_OR_SMALL_GROUP"
        elif end>=len(dates):status="UNMATURED_DELAYED_LABEL"
        elif not contiguous(dates[i:end+1]):status="IRREGULAR_DATES"
        plans.append({"origin":o["feature_date"],"entry":dates[entry] if entry<len(dates) else None,
                      "exit":dates[end] if end<len(dates) else None,"entry_i":entry,"exit_i":end,
                      "eligible":len(ids),"targets":targets,"status":status})
    return plans

def bucket(meta,aid):
    return meta.get(aid,{}).get("bucket") or "UNKNOWN"

def exposure(weights,rows,meta,origin):
    out={"origin":origin,"holdings":len(weights),"hhi":float(sum(w*w for w in weights.values())),"bucket_weights":{},"currency_weights":{},"features":{}}
    for key,field in (("bucket_weights","bucket"),("currency_weights","currency")):
        groups=defaultdict(float)
        for a,w in weights.items():groups[meta.get(a,{}).get(field) or "UNKNOWN"]+=w
        out[key]=dict(sorted(groups.items()))
    for k in EXPOSURES:
        observed=[(w,rows.get((a,origin),{}).get(k)) for a,w in weights.items()]
        coverage=sum(w for w,v in observed if finite(v))
        out["features"][k]={"coverage":float(coverage),
            "value":float(sum(w*v for w,v in observed if finite(v))) if coverage>=1-1e-10 else None}
    return out

def simulate(dates,rows,meta,plans,bps,detail=False):
    c=bps/10000.
    report={"status":"INSUFFICIENT_DATA","reason":"NO_BLOCKS","first_entry":None,"last_exit":None,
            "scheduled_blocks":len(plans),"completed_blocks":0,"weeks":0,"models":[]}
    if not plans:return report
    report.update(first_entry=plans[0]["entry"],last_exit=plans[-1]["exit"])
    invalid=next((p for p in plans if p["status"]!="READY"),None)
    if invalid is not None:
        report.update(reason=invalid["status"],blocked_origin=invalid["origin"]);return report
    if any(a["exit"]!=b["entry"] for a,b in zip(plans,plans[1:])):
        report["reason"]="NONCONTIGUOUS_BLOCKS";return report
    holdings={n:{} for n in NAMES};wealth={n:1. for n in NAMES}
    path={n:[] for n in NAMES};trades={n:[] for n in NAMES};exps={n:[] for n in NAMES}
    for pidx,p in enumerate(plans):
        targets=dict(p["targets"])
        if pidx==0:targets.update(BUY_HOLD=targets["EQUAL_WEIGHT"],VT={VT:1.})
        for name in NAMES:
            old=holdings[name];pre=wealth[name]
            if name in targets:
                new,buy,sell,fee=rebalance(old,pre,targets[name],c)
                holdings[name]=new
            else:
                buy=sell=fee=0.
            weights={a:v/sum(holdings[name].values()) for a,v in holdings[name].items()}
            if detail:
                exps[name].append(exposure(weights,rows,meta,p["origin"]))
            trades[name].append({"date":p["entry"],"kind":"INITIAL" if pidx==0 else "REBALANCE",
                                  "buy":buy/pre,"sell":sell/pre,"fee":fee/pre,"fee_initial_capital":fee})
        # Missing prices never cause retroactive member replacement or selective
        # deletion of weeks. All paths stop on the first common holding gap.
        for i in range(p["entry_i"]+1,p["exit_i"]+1):
            d=dates[i];needed=sorted(set().union(*(set(v) for v in holdings.values())))
            rr={a:rows.get((a,d),{}).get("twd_total_return_proxy") for a in needed}
            if any(not finite(v) or v<=-1 for v in rr.values()):
                report.update(reason="MISSING_COMMON_HOLDING_RETURN",blocked_date=d,blocked_origin=p["origin"],
                              weeks=len(path["VT"]));return report
            last=pidx==len(plans)-1 and i==p["exit_i"]
            for name in NAMES:
                pre=wealth[name];old=holdings[name]
                # Contribution on beginning wealth, including initial/rebalance fee.
                by=defaultdict(float)
                for a,v in old.items():by[bucket(meta,a)]+=v*rr[a]/pre
                after={a:v*(1+rr[a]) for a,v in old.items()}
                invest=sum(old.values());trade_fee=(pre-invest) if i==p["entry_i"]+1 else 0.
                # At terminal date liquidate everything, with fee on actual exit value.
                terminal=sum(after.values())*c if last else 0.
                post=sum(after.values())-terminal
                if last:
                    trades[name].append({"date":d,"kind":"TERMINAL","buy":0.,"sell":1.,"fee":c,"fee_initial_capital":terminal})
                holdings[name]=after;wealth[name]=post
                net=post/pre-1
                friction=-(trade_fee+terminal)/pre
                residual=net-(sum(by.values())+friction)
                if abs(residual)>1e-10:raise ValueError("Weekly contribution residual")
                path[name].append({"date":d,"return":float(net),"nav":float(post),
                                   "bucket_contribution":dict(sorted(by.items())),"friction":float(friction),"residual":float(residual)})
        report["completed_blocks"]+=1
    report.update(status="RESEARCH_ONLY",reason="COMPLETE",weeks=len(path["VT"]))
    for name in NAMES:
        tt=trades[name];interior=[r for r in tt if r["kind"]=="REBALANCE"]
        net=float(wealth[name]-1)
        report["models"].append({"name":name,"net_return":net,"buy_notional_sum":sum(r["buy"] for r in tt),
            "sell_notional_sum":sum(r["sell"] for r in tt),"internal_two_way_turnover":sum(r["buy"]+r["sell"] for r in interior),
            "internal_one_way_turnover":sum((r["buy"]+r["sell"])/2 for r in interior),
            "fee_initial_capital":sum(r["fee_initial_capital"] for r in tt),
            "rebalance_count":sum(r["buy"]+r["sell"]>1e-12 for r in interior),
            **({"path":path[name],"trades":tt,"exposures":exps[name]} if detail else {})})
    return report

def risk_metrics(model,benchmark):
    p=model["path"];b=benchmark["path"]
    if [v["date"] for v in p]!=[v["date"] for v in b]:raise ValueError("Risk date mismatch")
    n=len(p);out={"name":model["name"],"benchmark":benchmark["name"],"n":n,"status":"INSUFFICIENT_DATA",
        "annual_return":None,"annual_vol":None,"sharpe_zero":None,"sortino_zero":None,"max_drawdown":None,
        "tracking_error":None,"information_ratio":None,"annual_active_mean":None}
    if n<MIN_WEEKS:return out
    r=np.array([v["return"] for v in p]);base=np.array([v["return"] for v in b]);active=r-base
    nav=np.r_[1.,[v["nav"] for v in p]]
    vol=float(np.std(r,ddof=1)*math.sqrt(52));down=float(np.sqrt(np.mean(np.minimum(r,0)**2))*math.sqrt(52))
    te=float(np.std(active,ddof=1)*math.sqrt(52));mean=float(np.mean(r)*52);am=float(np.mean(active)*52)
    return {**out,"status":"RESEARCH_ONLY","annual_return":float(nav[-1]**(52/n)-1),"annual_vol":vol,
        "sharpe_zero":mean/vol if vol>0 else None,"sortino_zero":mean/down if down>0 else None,
        "max_drawdown":float(np.min(nav/np.maximum.accumulate(nav)-1)),"tracking_error":te,
        "information_ratio":am/te if te>0 else None,"annual_active_mean":am}

def attribution(model,base,rows):
    p=model["path"];b=base["path"];dates=[v["date"] for v in p]
    if dates!=[v["date"] for v in b]:raise ValueError("Attribution date mismatch")
    y=np.array([a["return"]-q["return"] for a,q in zip(p,b)])
    groups=sorted(set().union(*(set(v["bucket_contribution"]) for v in p+b)))
    contrib={g:float(np.mean([a["bucket_contribution"].get(g,0.)-q["bucket_contribution"].get(g,0.) for a,q in zip(p,b)])) for g in groups}
    friction=float(np.mean([a["friction"]-q["friction"] for a,q in zip(p,b)]))
    active=float(np.mean(y));residual=active-sum(contrib.values())-friction
    if abs(residual)>1e-10:raise ValueError("Active contribution residual")
    bench=[[rows.get((aid,d),{}).get("twd_total_return_proxy") for aid in (VT,TW)] for d in dates]
    alpha={"status":"INSUFFICIENT_DATA","n":len(dates),"inference_status":"INCOMPLETE_BENCHMARK_MATCH","coefficients":[]}
    decomposition=None
    if all(all(finite(v) and v>-1 for v in r) for r in bench):
        x=np.column_stack((np.ones(len(dates)),np.asarray(bench,float)))
        alpha=hac_ols(dates,x,y,("alpha",VT,TW),1)
        if alpha["coefficients"]:
            co=np.array([r["coefficient"] for r in alpha["coefficients"]]);mean=x.mean(axis=0)
            decomposition={"intercept":float(co[0]),"global_beta_component":float(co[1]*mean[1]),
                           "taiwan_beta_component":float(co[2]*mean[2]),"mean_residual":float(np.mean(y-x@co))}
    return {"name":model["name"],"benchmark":base["name"],"n":len(dates),"mean_active":active,
            "bucket_contributions":contrib,"friction_contribution":friction,"reconciliation":float(residual),
            "alpha":alpha,"regression_decomposition":decomposition,"exposures":model["exposures"]}

def build_economic_extensions(panel,oos):
    dates,rows,meta,origins=inputs(panel,oos)
    turnover=[];relative=[];risk=[];attrib=[];sensitivity=[];tests=[]
    for h in HORIZONS:
        scenarios=[];primary=None
        for delay in DELAYS:
            for pct in FRACTIONS:
                plans=schedule(dates,origins,h,delay,pct)
                for bps in COSTS:
                    is_primary=(bps,delay,pct)==PRIMARY
                    result=simulate(dates,rows,meta,plans,bps,detail=is_primary)
                    if is_primary:primary=result
                    summary={k:v for k,v in result.items() if k!="models"}
                    summary.update(delay_weeks=delay,group_percent=pct,bps_per_side=bps)
                    summary["models"]=[{k:v for k,v in m.items() if k not in ("path","trades","exposures")} for m in result["models"]]
                    if summary["models"]:
                        comp={m["name"]:m["net_return"] for m in summary["models"]}
                        for m in summary["models"]:
                            m["excess_vs_equal_weight"]=m["net_return"]-comp["EQUAL_WEIGHT"]
                            m["excess_vs_buy_hold"]=m["net_return"]-comp["BUY_HOLD"]
                            m["excess_vs_vt"]=m["net_return"]-comp["VT"]
                    scenarios.append(summary)
        assert primary is not None
        ok=primary["status"]=="RESEARCH_ONLY"
        turnover.append({"weeks":h,"holding_weeks":primary["weeks"],**{k:v for k,v in primary.items() if k not in ("models","weeks")},
                        "models":[{k:v for k,v in m.items() if k!="exposures"} for m in primary["models"]]})
        relative.append({"weeks":h,"status":primary["status"],"first_entry":primary["first_entry"],"last_exit":primary["last_exit"],
                         "scenarios":[s for s in scenarios if s["delay_weeks"]==1 and s["group_percent"]==25]})
        rr=[];aa=[]
        if ok:
            by={m["name"]:m for m in primary["models"]}
            for n in NAMES:
                for base in ("EQUAL_WEIGHT","BUY_HOLD","VT"):
                    rr.append(risk_metrics(by[n],by[base]))
            for n in CANDIDATES:
                v=attribution(by[n],by["EQUAL_WEIGHT"],rows)
                aa.append(v);tests.append(next((r for r in v["alpha"]["coefficients"] if r["feature"]=="alpha"),None))
        else:tests.extend([None]*len(CANDIDATES))
        risk.append({"weeks":h,"status":"RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in rr) else "INSUFFICIENT_DATA","models":rr})
        attrib.append({"weeks":h,"status":"RESEARCH_ONLY" if aa else "INSUFFICIENT_DATA","models":aa,
                       "equal_weight_exposures":by["EQUAL_WEIGHT"]["exposures"] if ok else []})
        sensitivity.append({"weeks":h,"status":"RESEARCH_ONLY" if any(s["status"]=="RESEARCH_ONLY" for s in scenarios) else "INSUFFICIENT_DATA",
                            "complete_scenarios":sum(s["status"]=="RESEARCH_ONLY" for s in scenarios),"scenarios":scenarios})
    apply_family_holm(tests)
    def section(v,horizons,notes,**kwargs):
        return {**envelope(v,"RESEARCH_ONLY" if any(h["status"]=="RESEARCH_ONLY" for h in horizons) else "INSUFFICIENT_DATA"),
                "horizons":horizons,"notes":notes,**kwargs}
    return {"revision":"1.5.15","research_only":True,"execution_permission":False,"forecast_permission":False,
        "turnover":section("1.5.11",turnover,["Primary 25bp per side, one-week delay, top quartile. Rebalance drifted holdings with exact self-financing fees; initial purchase and terminal liquidation included. Weekly adjusted TWD returns assume reinvestment; not actual fills. Internal turnover is sum of traded notional / pretrade NAV; half is one-way convention, not a turnover cap."]),
        "relative":section("1.5.12",relative,["Same dates and costs within each horizon: forecast-universe equal-weight rebalancing, initial universe buy-and-hold, VT buy-and-hold. Missing any held return blocks the whole common path. Cumulative excess is percentage-point difference, not alpha. Different horizons can cover different periods."]),
        "risk":section("1.5.13",risk,["At least 26 contiguous weekly net returns. CAGR and annualized sample volatility; Sharpe and Sortino use zero hurdle, not risk-free excess. Weekly marked drawdown incl. inception; TE/IR vs named net benchmark. No inference of skill."]),
        "attribution":section("1.5.14",attrib,["Arithmetic weekly active contribution by asset policy bucket and trading friction, exact reconciliation. Weighted origin-time beta/volatility/momentum only with full exposure coverage; currency and bucket weights are not look-through sector/country weights. Proxy alpha is intercept of net active return vs equal-weight on gross VT and Taiwan TWD proxies, HAC 4, at least 52 weeks. Holm across nine fixed intercept tests. Not causal or certified factor alpha."],holm_family_size=9),
        "sensitivity":section("1.5.15",sensitivity,["Fixed grid 10/25/50bp per side, one/two-week execution delay, top 20/25/33 percent, offset zero, three existing models and same baselines. Membership determined before future returns. Compare only within a scenario; different delays shift dates. No best-parameter selection or independent confirmation."],
                               costs_bps=list(COSTS),delays_weeks=list(DELAYS),group_percent=list(FRACTIONS))}
 
def validate_economic_extensions(value,panel,oos):
    if value!=build_economic_extensions(panel,oos):raise ValueError("Economic extensions contract mismatch")
    return True
