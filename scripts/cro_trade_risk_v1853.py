"""Prior-vintage, fixed-weight research only; never actual trade-time risk."""
from datetime import datetime, timedelta, time
import hashlib
import json
import math
import numpy as np
import pandas as pd
from cro_trade_detection_v185 import day, digest, TAIPEI
from econometrics_vintage_archive import ARCHIVE_COLUMNS, as_of_vintage
from performance_portfolio_risk import risk_contributions, RiskBlocked, CASH
from monte_carlo_research import covariance, factor, risk_metrics

VERSION = "1.8.5.3"
LIMIT = 104
SEED = 42
SIMS = 20000
HORIZON = 13
BENCHMARK = "SPY"

def stamp(x):
    t = pd.Timestamp(x)
    if pd.isna(t) or t.tzinfo is None:
        raise ValueError("INVALID_ARCHIVE_TIMESTAMP")
    return t

def positive(x):
    return type(x) in (float,int) and math.isfinite(x) and x > 0

def close(x,y):
    return math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-10)

def mark(r, d, currency, raw_required):
    cutoff = day(d) - timedelta(days=1)
    if r["quality"] != "RETROSPECTIVE_ADJUSTED_PROXY" or not positive(r["adjusted_price"]) or not positive(r["fx_rate"]) or (raw_required and not positive(r["raw_price"])):
        raise ValueError("MISSING_MARK")
    age = (cutoff-day(r["price_date"])).days
    if not 0 <= age <= 7:
        raise ValueError("STALE_PRICE")
    if currency == "TWD":
        if r["fx_rate"] != 1 or r["fx_date"] is not None:
            raise ValueError("TWD_FX_IDENTITY")
    elif currency == "USD":
        if not 0 <= (cutoff-day(r["fx_date"])).days <= 4:
            raise ValueError("STALE_FX")
    else:
        raise ValueError("UNSUPPORTED_CURRENCY")
    return r["adjusted_price"] * r["fx_rate"]

def archived_panel(record, cutoff, anchor_date, holdings):
    # The exact archive must have existed before the trade's local calendar day.
    if stamp(record["recorded_at"]) >= stamp(cutoff) or as_of_vintage([record],cutoff) is None:
        raise ValueError("ARCHIVE_NOT_PRETRADE")
    p = json.loads(record["payload"])
    if p.get("columns") != ARCHIVE_COLUMNS or p.get("frequency") != "W-SAT" or p.get("research_only") is not True:
        raise ValueError("ARCHIVE_CONTRACT")
    dates = p["timestamps"]
    if not isinstance(dates,list) or len(set(dates)) != len(dates) or any(day(d).weekday()!=5 for d in dates):
        raise ValueError("INVALID_WEEK_GRID")
    observed_day = stamp(record["observed_at"]).tz_convert("Asia/Taipei").date()
    cap = min(day(anchor_date),observed_day)
    dates = sorted(d for d in dates if day(d)<=cap)
    if not dates or (day(anchor_date)-day(dates[-1])).days>7:
        raise ValueError("STALE_OR_MISSING_PANEL")
    assets = p["assets"]
    if len({a["asset_id"] for a in assets})!=len(assets):
        raise ValueError("DUPLICATE_ASSET")
    names = sorted(h["id"] for h in holdings)
    if len(set(names))!=len(names) or not names or CASH in names:
        raise ValueError("INVALID_UNIVERSE")
    hmap = {h["id"]:h for h in holdings}
    ids = {}
    for name in names:
        h=hmap[name]
        matches=[a for a in assets if a.get("kind")=="asset" and a.get("ticker")==name and a.get("currency")==h["currency"] and a.get("identity_status")=="VERIFIED_PROVIDER_ID" and a.get("provider_symbol")==h["provider_symbol"]]
        if len(matches)!=1:
            raise ValueError("HOLDING_IDENTITY_UNAVAILABLE")
        ids[name]=matches[0]
    # Prefer configured SPY proxy; fall back to an independently verified SPY asset.
    bm=[a for a in assets if a.get("ticker")==BENCHMARK and a.get("currency")=="USD" and a.get("kind")=="benchmark" and a.get("identity_status")=="CONFIGURED_PROXY"]
    if not bm:
        bm=[a for a in assets if a.get("ticker")==BENCHMARK and a.get("currency")=="USD" and a.get("kind")=="asset" and a.get("identity_status")=="VERIFIED_PROVIDER_ID" and a.get("provider_symbol")==BENCHMARK]
    benchmark=bm[0] if len(bm)==1 else None
    relevant={a["asset_id"] for a in ids.values()}
    if benchmark: relevant.add(benchmark["asset_id"])
    rows={}
    for raw in p["rows"]:
        if not isinstance(raw,list) or len(raw)!=len(ARCHIVE_COLUMNS):
            raise ValueError("ARCHIVE_ROW_CONTRACT")
        if raw[0] not in relevant or raw[1] not in dates: continue
        key=(raw[0],raw[1])
        if key in rows: raise ValueError("DUPLICATE_MARK")
        rows[key]=dict(zip(ARCHIVE_COLUMNS,raw))
    def ret(a,prev,end):
        b=rows[(a["asset_id"],prev)];e=rows[(a["asset_id"],end)]
        rb=mark(b,prev,a["currency"],a["kind"]=="asset")
        re=mark(e,end,a["currency"],a["kind"]=="asset")
        value=re/rb-1
        reported=e["twd_total_return_proxy"]
        if not math.isfinite(value) or value<=-1 or type(reported) not in (int,float) or not close(value,reported):
            raise ValueError("RETURN_RECONCILIATION")
        return value
    history=[];beta_values=[]
    # Retain the latest contiguous complete suffix; never bridge gaps or drop assets.
    for i in range(len(dates)-1,max(0,len(dates)-1-LIMIT),-1):
        prev,end=dates[i-1],dates[i]
        if (day(end)-day(prev)).days!=7: break
        try: values=[ret(ids[n],prev,end) for n in names]
        except (KeyError,TypeError,ValueError): break
        history.append((end,values))
        try: beta_values.append(ret(benchmark,prev,end) if benchmark else None)
        except (KeyError,TypeError,ValueError): beta_values.append(None)
    history.reverse();beta_values.reverse()
    if len(history)<26: raise ValueError("INSUFFICIENT_CONTIGUOUS_COMPLETE_WEEKS")
    frame=pd.DataFrame([r[1] for r in history],index=pd.to_datetime([r[0] for r in history]),columns=names)
    if list(frame.columns)!=names or not np.isfinite(frame.to_numpy()).all():
        raise ValueError("INVALID_RETURN_MATRIX")
    return frame,beta_values,{"vintage_week":record["vintage_week"],"observed_at":record["observed_at"],"recorded_at":record["recorded_at"],"payload_sha256":record["payload_sha256"],"sample_weeks":len(frame),"sample_start":str((frame.index[0]-pd.Timedelta(days=7)).date()),"sample_end":str(frame.index[-1].date()),"benchmark":BENCHMARK if benchmark else None,"return_basis":"TWD_PROVIDER_ADJUSTED_PROXY","cash_return_assumption":"ZERO","historical_universe_certified":False}

def weight_vector(frame, sleeve):
    weights=sleeve["weights_pct"]
    if set(weights)!=set(frame.columns):
        raise ValueError("WEIGHT_UNIVERSE_MISMATCH")
    w=np.array([weights[k]/100 for k in frame.columns]+[sleeve["cash_pct"]/100])
    if not np.isfinite(w).all() or np.any(w<0) or not np.isclose(w.sum(),1,atol=1e-10,rtol=0):
        raise ValueError("INVALID_WEIGHTS")
    return w

def historical_risk(frame,beta,w):
    data=frame.assign(**{CASH:0.0})
    ex={"holdings":[{"ticker":n,"weight":float(z),"bucket":"cash" if n==CASH else "asset"} for n,z in zip(data.columns,w)]}
    if np.all(w[:-1]==0):
        # Deterministic all-cash scenario; no undefined zero-volatility Euler division.
        tail=0.0 if len(frame)>=52 else None
        return {"annual_vol_pct":0.0,"beta_spy_twd":0.0 if all(v is not None for v in beta) and np.var(beta,ddof=1)>1e-14 else None,"historical_weekly_var95_loss_pct":tail,"historical_weekly_es95_loss_pct":tail,"components":{n:{"vol_pp":0.0,"es95_pp":tail} for n in data.columns},"warnings":["ZERO_RETURN_CASH_ASSUMPTION"]}
    r=risk_contributions(data,ex)
    x=data.to_numpy()
    b=None
    if all(v is not None for v in beta):
        m=np.asarray(beta,float)
        if np.isfinite(m).all() and np.var(m,ddof=1)>1e-14:
            b=float(np.cov(x@w,m,ddof=1)[0,1]/np.var(m,ddof=1))
    return {"annual_vol_pct":r["annualized_vol_pct"],"beta_spy_twd":b,"historical_weekly_var95_loss_pct":r["tail"]["var95_loss_pct"] if r["tail"] else None,"historical_weekly_es95_loss_pct":r["tail"]["es95_loss_pct"] if r["tail"] else None,"components":{q["ticker"]:{"vol_pp":q["component_ann_vol_pp"],"es95_pp":q["es95_component_loss_pp"]} for q in r["rows"]},"warnings":r["warnings"]}

def paired_mc(frame,before,after):
    # Reuse the MC covariance/factor and tail estimator. Common draws, same
    # universe even when a sale reduces one weight to zero. Constant weight,
    # cash earns zero, normal log-return shrink model; not a forecast.
    if len(frame)<104: return {"status":"UNAVAILABLE","reason":"MC_REQUIRES_104_WEEKS"}
    try:
        x=np.log1p(frame.to_numpy())
        if np.any(x.std(axis=0,ddof=1)<=1e-12): raise ValueError("ZERO_ASSET_VARIANCE")
        l=factor(covariance(x,.2));mu=x.mean(axis=0)
        rng=np.random.default_rng(SEED)
        w=np.stack((before,after));wealth=np.ones((SIMS,2));peak=wealth.copy();dd=np.zeros_like(wealth)
        for _ in range(HORIZON):
            with np.errstate(over="raise",invalid="raise"):
                gross=np.exp(mu+rng.normal(size=(SIMS,len(mu)))@l.T)@w[:,:-1].T+w[:,-1]
                wealth*=gross
                peak=np.maximum(peak,wealth);dd=np.maximum(dd,1-wealth/peak)
            if not np.isfinite(wealth).all() or np.any(wealth<=0): raise ValueError("INVALID_MC_WEALTH")
        results=[]
        for i in range(2):
            t=risk_metrics(wealth[:,i]-1,dd[:,i])["tail"]["0.95"]
            results.append({"var95_loss_pct":100*t["var_loss"],"es95_loss_pct":100*t["es_loss"]})
        return {"status":"RESEARCH_ONLY","model":"NORMAL_SHRINK_LOG_RETURN","horizon_weeks":HORIZON,"simulation_count":SIMS,"seed":SEED,"shrinkage":.2,"common_random_numbers":True,"pre":results[0],"post":results[1],"delta":{k:results[1][k]-results[0][k] for k in results[0]}}
    except (ValueError,ArithmeticError,np.linalg.LinAlgError):
        return {"status":"UNAVAILABLE","reason":"MC_COVARIANCE_OR_NUMERICAL_GATE"}

def compare(frame,beta,proxy,receipt):
    before=weight_vector(frame,proxy["pre"]);after=weight_vector(frame,proxy["post"])
    pre=historical_risk(frame,beta,before);post=historical_risk(frame,beta,after)
    keys=("annual_vol_pct","beta_spy_twd","historical_weekly_var95_loss_pct","historical_weekly_es95_loss_pct")
    delta={k:post[k]-pre[k] if pre[k] is not None and post[k] is not None else None for k in keys}
    components={k:{m:post["components"][k][m]-pre["components"][k][m] if pre["components"][k][m] is not None and post["components"][k][m] is not None else None for m in ("vol_pp","es95_pp")} for k in pre["components"]}
    if not close(sum(v["vol_pp"] for v in components.values()),delta["annual_vol_pct"]): raise ValueError("DELTA_EULER_IDENTITY")
    if delta["historical_weekly_es95_loss_pct"] is not None and not close(sum(v["es95_pp"] for v in components.values()),delta["historical_weekly_es95_loss_pct"]): raise ValueError("DELTA_ES_IDENTITY")
    return {"status":"ARCHIVED_FIXED_WEIGHT_RESEARCH_ONLY","version":VERSION,"research_only":True,"execution_permission":False,"causal_attribution":False,"receipt":receipt,"pre":pre,"post":post,"delta":delta,"component_delta":components,"mc":paired_mc(frame,before,after),"limits":["NOT_TRADE_TIME_RISK","NOT_CERTIFIED_HISTORICAL_UNIVERSE","NO_BROKER_COST_CERTIFICATION"]}

def attach_archived_risk(client,row,candidate,proxy):
    base={"version":VERSION,"status":"UNAVAILABLE","research_only":True,"execution_permission":False,
          "lookthrough":{"status":"UNAVAILABLE","reason":"NO_PRETRADE_CONSTITUENT_AND_NET_FX_RECEIPT"}}
    if proxy.get("status")!="PRIOR_MARK_WEIGHT_SCENARIO_ONLY":
        return {**base,"reason":"PRIOR_MARK_SCENARIO_UNAVAILABLE"}
    from cro_trade_lookthrough_v1853 import attach_lookthrough
    base["lookthrough"]=attach_lookthrough(candidate,proxy)
    base["direct_fx_sensitivity"]={"status":"DIRECT_USD_CAPITAL_SLEEVE_SCENARIO_ONLY","usd_twd_shock_pct":1.0,"pre_nav_impact_pct":proxy["pre"]["usd_capital_sleeve_pct"]/100,"post_nav_impact_pct":proxy["post"]["usd_capital_sleeve_pct"]/100,"delta_pp":proxy["delta"]["usd_capital_sleeve_pct"]/100,"not_net_lookthrough":True}
    from publish_cro_counterfactual_v1710 import read_anchor
    anchor=read_anchor(row,day(proxy["anchor_date"]))
    if digest(anchor)!=proxy["anchor_sha256"]:
        return {**base,"reason":"ANCHOR_CHANGED"}
    cutoff=datetime.combine(day(candidate["trade"]["date"]),time.min,tzinfo=TAIPEI)
    try:
        records=client.table("econometrics_market_vintages").select("vintage_week,recorded_at,observed_at,payload_sha256,payload").lt("recorded_at",cutoff.isoformat()).order("recorded_at",desc=True).limit(1).execute().data
    except Exception:
        return {**base,"reason":"ARCHIVE_READ_UNAVAILABLE"}
    if not isinstance(records,list) or len(records)!=1:
        return {**base,"reason":"NO_PRETRADE_ARCHIVE"}
    try:
        frame,beta,receipt=archived_panel(records[0],cutoff,proxy["anchor_date"],anchor["holdings"])
        return {**base,**compare(frame,beta,proxy,receipt)}
    except (KeyError,TypeError,ValueError,RiskBlocked,np.linalg.LinAlgError):
        return {**base,"reason":"ARCHIVE_OR_RISK_VALIDATION_FAILED"}
