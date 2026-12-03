"""1.5.3: delayed-execution retrospective equity-basket cost sensitivity."""
import math
from datetime import date,timedelta
import numpy as np
from cost_walk_forward import trade_cost
from econometrics_research_extensions import envelope
from econometrics_walkforward import TARGET_WEEKS,valid_prediction,valid_return

METHODS=("BUY_HOLD","EQUAL_WEIGHT","EWMA_INVERSE_VOL","GARCH_NORMAL_INVERSE_VOL","GARCH_T_INVERSE_VOL")
COST_MULTIPLIERS=(0,1,2)
COST_BPS={"global_equity":15,"taiwan_equity":35}
TURNOVER_CAP=.10
MIN_ASSETS=10

def forecast(f,name):
    return next(v["value"] for v in f["forecasts"] if v["name"]==name)

def weights_for(method,before,folds):
    n=len(before)
    if method=="BUY_HOLD":return before.copy(),0,"NO_TRADE"
    if method=="EQUAL_WEIGHT":return np.full(n,1/n),0,"OK"
    name=method.replace("_INVERSE_VOL","")
    vals=[];fallbacks=0
    for f in folds:
        v=forecast(f,name)
        if not valid_prediction(v,"VOLATILITY") and name!="EWMA":
            v=forecast(f,"EWMA");fallbacks+=1
        if not valid_prediction(v,"VOLATILITY"):return before.copy(),fallbacks,"HOLD_MISSING_VARIANCE"
        vals.append(v)
    # Normalization in log scale prevents tiny positive estimates from overflow.
    logs=-.5*np.log(np.asarray(vals,float));w=np.exp(logs-np.max(logs));w=w/w.sum()
    return w,fallbacks,"FALLBACK_EWMA" if fallbacks else "OK"

def run_simulation(dates,rows,rates,multiplier,method):
    n=len(rows);w=np.full(n,1/n);nav=1.;gross_nav=1.;cost_total=0.;folds=[];reason=None
    for i in range(len(dates)-1):
        signal=str(date.fromisoformat(dates[i])-timedelta(days=7))
        fs=[r["folds"][i] for r in rows]
        if i==0 and not all(valid_return(f["actual"]) for f in fs):
            reason="MISSING_INITIAL_EXECUTION_MARK";break
        actual=[r["folds"][i+1]["actual"] for r in rows]
        if not all(valid_return(v) for v in actual):
            reason="MISSING_HELD_RETURN";break
        if any(f["train_end"] is not None and f["train_end"]!=signal for f in fs):raise ValueError("Economic lookahead")
        target,fallbacks,status=weights_for(method,w,fs)
        proposed=float(np.abs(target-w).sum()/2)
        if proposed>TURNOVER_CAP:target=w+(target-w)*(TURNOVER_CAP/proposed)
        turn=float(np.abs(target-w).sum()/2)
        if turn>TURNOVER_CAP+1e-10:raise ValueError("Nominal turnover violation")
        if multiplier==0 or np.array_equal(w,target):cost,actual_turn=0.,turn
        else:cost,actual_turn=trade_cost(w,target,rates*multiplier)
        # Identical weights gross counterfactual, with no contribution of external flows.
        gross=float(target@np.asarray(actual,float));net=(1-cost)*(1+gross)-1
        if not math.isfinite(net) or net<=-1:raise ValueError("Invalid linked NAV")
        cost_total+=nav*cost;nav*=1+net;gross_nav*=1+gross
        folds.append({"signal_date":signal,"execution_date":dates[i],"target_date":dates[i+1],
            "status":status,"fallback_assets":fallbacks,"before_weights":w.tolist(),"target_weights":target.tolist(),
            "turnover":turn,"actual_half_gross_traded":actual_turn,"cost_fraction":cost,"gross_return":gross,"net_return":net})
        w=target*(1+np.asarray(actual,float))/(1+gross)
    out={"method":method,"cost_multiplier":multiplier,"folds":folds,"status":"RESEARCH_ONLY" if len(folds)==len(dates)-1 else "INCOMPLETE",
        "reason":reason,"metrics":None}
    if out["status"]=="RESEARCH_ONLY":
        returns=np.asarray([f["net_return"] for f in folds]);curve=np.r_[1.,np.cumprod(1+returns)]
        out["metrics"]={"net_return_pct":(nav-1)*100,"gross_return_pct":(gross_nav-1)*100,
            "annualized_vol_pct":float(np.std(returns,ddof=1)*np.sqrt(52)*100),
            "max_drawdown_pct":float(np.min(curve/np.maximum.accumulate(curve)-1)*100),
            "paid_cost_pct_initial_nav":cost_total*100,
            "mean_nominal_turnover_pct":float(np.mean([f["turnover"] for f in folds])*100),
            "hold_folds":sum(f["status"]=="HOLD_MISSING_VARIANCE" for f in folds),
            "fallback_asset_folds":sum(f["fallback_assets"] for f in folds)}
    return out

def build_economic(panel,walk):
    dates=walk["target_dates"]
    assets={a["asset_id"]:a for a in panel["assets"] if a["kind"]=="asset" and not a.get("fund") and a.get("bucket") in COST_BPS}
    # Fixed basket formed using first origin's training history only. No
    # future completeness filter, no optimization against realized returns.
    rows=sorted([r for r in walk["rows"] if r["family"]=="VOLATILITY" and r["window"]=="EXPANDING"
                 and r["series"]=="twd_total_simple_return_proxy" and r["asset_id"] in assets
                 and r["folds"] and r["folds"][0]["train_n"]>=104
                 and valid_prediction(forecast(r["folds"][0],"EWMA"),"VOLATILITY")],key=lambda r:r["asset_id"])
    out={**envelope("1.5.3","INSUFFICIENT_DATA"),"target_dates":dates,"asset_ids":[r["asset_id"] for r in rows],
        "cost_bps_per_side":COST_BPS.copy(),"cost_multipliers":list(COST_MULTIPLIERS),"turnover_cap":TURNOVER_CAP,
        "minimum_assets":MIN_ASSETS,"methods":list(METHODS),"simulations":[],
        "notes":["Retrospective fixed equity/ETF basket formed at first historical signal using prior training eligibility; ledger-union identity selection is not certified PIT.",
                 "Common initial equal weights at first execution, assumed already invested; no initial entry or terminal liquidation cost. One-week signal-to-execution delay, then one-week holding return.",
                 "Risk estimate for execution week is a stale proxy at execution; not a two-step-ahead forecast. Long-only inverse-volatility, not risk parity or portfolio covariance optimization.",
                 "Nominal one-way turnover capped at 10%; actual traded notional and self-financing cost reported. Fixed hypothetical 15/35 bps per side; 0x/1x/2x sensitivity. No actual fill/tax certification.",
                 "GARCH missing forecast uses predeclared per-asset EWMA fallback; unavailable required variance holds weights. Missing held realized return blocks complete comparison; no dropping assets.",
                 "25 weekly holdings, no full-portfolio policy constraints, not the actual portfolio, no promotion or trading permission."]}
    if len(dates)!=TARGET_WEEKS or len(rows)<MIN_ASSETS:return out
    rates=np.asarray([COST_BPS[assets[r["asset_id"]]["bucket"]]/10000 for r in rows])
    for mult in COST_MULTIPLIERS:
        sims=[run_simulation(dates,rows,rates,mult,m) for m in METHODS]
        benchmark=sims[1]["metrics"]
        for s in sims:
            m=s["metrics"]
            s["net_improvement_vs_equal_weight_pp"]=m["net_return_pct"]-benchmark["net_return_pct"] if m is not None and benchmark is not None else None
        out["simulations"].extend(sims)
    out["status"]="RESEARCH_ONLY" if all(s["status"]=="RESEARCH_ONLY" for s in out["simulations"]) else "INCOMPLETE"
    return out
