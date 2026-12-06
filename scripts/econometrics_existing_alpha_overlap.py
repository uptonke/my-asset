"""Validate existing score artifacts and dated ETF holdings without retroactive features."""
from collections import Counter,defaultdict
from datetime import timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from econometrics_historical_research import FLAGS
from econometrics_panel_factor import compound,ols,mean_hac,term
from econometrics_panel_regression import FEATURES
from econometrics_extended_cov_cash import _eligible_assets
from econometrics_walkforward import valid_return

ROOT=Path(__file__).resolve().parents[1]
ALPHA_PATH="data/alpha/alpha_research_sandbox_latest.json"
HORIZONS=(1,4,12)
MIN_ASSETS=10
MIN_ORIGINS=26
MAX_AGE_DAYS=14
MAX_ALPHA_REVISIONS=64
MAX_HOLDINGS_DAYS=366
MIN_IDENTITY_WEIGHT=.90

def finite(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def utc(s):
    t=pd.Timestamp(s)
    if t.tzinfo is None:raise ValueError("Timestamp requires timezone")
    return t.tz_convert("UTC")

def _git(*args):
    return subprocess.check_output(["git","-C",str(ROOT),*args],text=True,timeout=20,stderr=subprocess.DEVNULL)

def score_evidence():
    """Reachable committed artifact revisions, not reconstructed scores."""
    try:
        log=_git("log","--first-parent","-n",str(MAX_ALPHA_REVISIONS),"--format=%H%x09%cI","--",ALPHA_PATH)
        shallow=_git("rev-parse","--is-shallow-repository").strip()=="true"
    except (OSError,subprocess.SubprocessError):return {"status":"UNAVAILABLE","shallow":None,"revisions":[]}
    if shallow:return {"status":"UNAVAILABLE","shallow":True,"revisions":[]}
    out=[];seen=set()
    for line in reversed(log.splitlines()):
        try:
            commit,stamp=line.split("\t");raw=_git("show",commit+":"+ALPHA_PATH);p=json.loads(raw)
            digest=sha256(raw.encode()).hexdigest()
            if digest in seen:continue
            generated=utc(p["generated_at"]);available=max(generated,utc(stamp))
            if p.get("version")!="v5.1" or p.get("research_only") is not True or p.get("execution_permission") is not False:continue
            rows=[];counts=Counter(str(r.get("ticker","")) for r in p["asset_alpha_research"])
            for r in p["asset_alpha_research"]:
                ticker=str(r.get("ticker",""));score=r.get("alpha_research_score")
                if counts[ticker]!=1 or not ticker or not finite(score) or not -5<=score<=5:continue
                rows.append({"ticker":ticker,"score":score,"feature_status":str(r.get("feature_status",""))})
            seen.add(digest);out.append({"commit":commit,"sha256":digest,"generated_at":generated.isoformat(),
                 "commit_at":utc(stamp).isoformat(),"available_at":available.isoformat(),"rows":rows})
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError):continue
    return {"status":"AVAILABLE" if out else "UNAVAILABLE","shallow":shallow,"revisions":out}

def _panel(panel):
    dates=panel["timestamps"];g={(r[0],r[1]):dict(zip(panel["columns"],r)) for r in panel["rows"]}
    decision={d:utc(next(g[(a["asset_id"],d)]["decision_at"] for a in panel["assets"])) for d in dates} if panel["assets"] else {}
    assets=_eligible_assets(panel)
    counts=Counter(a["ticker"] for a in assets.values())
    tickers={a["ticker"]:k for k,a in assets.items() if counts[a["ticker"]]==1}
    return dates,g,decision,tickers

def _target(g,aid,dates,i,h):
    if i+h>=len(dates):return None
    return compound([g.get((aid,d),{}).get("twd_total_return_proxy") for d in dates[i+1:i+h+1]])

def _corr(x,y):
    if len(x)<MIN_ASSETS or np.ptp(x)<=1e-12 or np.ptp(y)<=1e-12:return None
    v=float(np.corrcoef(x,y)[0,1]);return v if math.isfinite(v) else None

def _rank_metrics(rows,h):
    y=[r["labels"][str(h)] for r in rows];x=[r["score"] for r in rows];m=[r["momentum_3m"] for r in rows]
    if len(rows)<MIN_ASSETS or any(v is None for v in y):return None
    q=max(1,len(rows)//4)
    ordered=sorted(rows,key=lambda r:(-r["score"],r["asset_id"]))
    # Ties at the quartile boundary block spread rather than select by ticker.
    spread=None
    if ordered[q-1]["score"]>ordered[q]["score"] and ordered[-q-1]["score"]>ordered[-q]["score"]:
        spread=float(np.mean([r["labels"][str(h)] for r in ordered[:q]])-np.mean([r["labels"][str(h)] for r in ordered[-q:]]))
    return {"pearson_ic":_corr(x,y),"rank_ic":_corr(rankdata(x),rankdata(y)),
        "momentum_rank_ic":_corr(rankdata(m),rankdata(y)),"gross_top_minus_bottom_return":spread}

def alpha_validation(panel,evidence):
    dates,g,decision,tickers=_panel(panel)
    out={"version":"1.4.8",**FLAGS,"status":"INSUFFICIENT_DATA","evidence":evidence,"origins":[],"horizons":[],
         "notes":["Existing committed v5.1 score only; do not reconstruct using present holdings or regime priors. Artifact generation and commit timestamp both precede decision; repository timestamps are not independently certified PIT.",
                  "One origin per distinct artifact, first eligible weekly decision, newest revision if collision; max 14 calendar days old. One-week execution delay: return label begins after next weekly mark.",
                  "Fixed equity universe with available existing score, momentum control and identity; no future completeness selection. Full cohort outcome required per origin/horizon. Gross spreads descriptive, not cost-aware trades.",
                  "At least 10 assets and 26 scored origins for aggregate inference; overlapping horizons HAC; missing dates block HAC. No official alpha or promotion."]}
    selected={}
    for r in evidence["revisions"]:
        try:
            available=utc(r["available_at"])
            if available!=max(utc(r["generated_at"]),utc(r["commit_at"])):raise ValueError("Bad score availability")
            i=next((i for i,d in enumerate(dates) if decision[d]>available),None)
            if i is None or (decision[dates[i]]-available).total_seconds()>MAX_AGE_DAYS*86400:continue
            old=selected.get(i)
            if old is None or utc(old["available_at"])<available:selected[i]=r
        except (ValueError,KeyError,TypeError):continue
    for i,r in sorted(selected.items()):
        d=dates[i];entry=i+1;rows=[];excluded=[]
        for x in r["rows"]:
            a=tickers.get(x["ticker"])
            m=g.get((a,d),{}).get("momentum_3m")
            if a is None or x["feature_status"]!="price_return_features_available" or not finite(m):
                excluded.append({"ticker":x["ticker"],"reason":"IDENTITY_FEATURE_OR_CONTROL_UNAVAILABLE"});continue
            rows.append({"asset_id":a,"ticker":x["ticker"],"score":x["score"],"momentum_3m":m,
                         "labels":{str(h):_target(g,a,dates,entry,h) if entry<len(dates) else None for h in HORIZONS}})
        out["origins"].append({"date":d,"entry_date":dates[entry] if entry<len(dates) else None,"commit":r["commit"],
                               "eligible_assets":len(rows),"excluded":excluded,"rows":rows,
                               "metrics":{str(h):_rank_metrics(rows,h) for h in HORIZONS}})
    for h in HORIZONS:
        complete=[o for o in out["origins"] if o["metrics"][str(h)] is not None and all(o["metrics"][str(h)][k] is not None for k in ("rank_ic","momentum_rank_ic"))]
        ds=[o["date"] for o in complete];score=[o["metrics"][str(h)]["rank_ic"] for o in complete];base=[o["metrics"][str(h)]["momentum_rank_ic"] for o in complete]
        def avg(v):return float(np.mean(v)) if v else None
        delta=[a-b for a,b in zip(score,base)]
        inference=mean_hac(ds,delta,h,"rank_ic_delta") if len(ds)>=MIN_ORIGINS else None
        out["horizons"].append({"weeks":h,"origins":len(ds),"dates":ds,"mean_rank_ic":avg(score),"mean_momentum_rank_ic":avg(base),
                                "mean_rank_ic_delta":avg(delta),"inference":inference,
                                "status":"RESEARCH_ONLY" if len(ds)>=MIN_ORIGINS else "INSUFFICIENT_DATA"})
    out["status"]="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in out["horizons"]) else "INSUFFICIENT_DATA"
    return out

def _security_key(h):
    # Strict identifier matching only; map US/CA ISIN embedded CUSIP to CUSIP.
    typ=str(h.get("id_type","")).upper();v=str(h.get("id","")).strip().upper()
    if typ=="ISIN" and len(v)==12 and v.isalnum():
        return "CUSIP:"+v[2:11] if v[:2] in ("US","CA") else "ISIN:"+v
    if typ=="CUSIP" and len(v)==9 and v.isalnum():return "CUSIP:"+v
    return None

def _holdings_record(p,archive_day):
    if p.get("source_quality") not in ("OFFICIAL_DAILY","OFFICIAL_MONTHLY"):return None
    asof=pd.Timestamp(p["as_of"]).date();fetched=utc(p["fetched_at"])
    if asof>fetched.date() or fetched.date()>archive_day:return None
    available=max(fetched,pd.Timestamp(archive_day,tz="UTC")+pd.Timedelta(days=1))
    weights=defaultdict(float)
    for h in p["holdings"]:
        if h.get("asset_class")!="equity":continue
        k=_security_key(h);w=h.get("weight")
        if k and finite(w) and w>0:weights[k]+=w
    total=math.fsum(weights.values())
    if not MIN_IDENTITY_WEIGHT<=total<=1.03:return None
    return {"ticker":str(p["fund"]),"as_of":str(asof),"available_at":available.isoformat(),
            "archive_day":str(archive_day),"source_quality":p["source_quality"],"identity_weight":total,
            "weights":dict(sorted(weights.items()))}

def holdings_evidence(panel):
    dates,g,decision,tickers=_panel(panel);observed=utc(panel["observed_at"]).date()
    path=ROOT/"data/holdings/archive";out=[];rejected=Counter();seen=set()
    for folder in sorted(path.glob("*"),reverse=True):
        try:day=pd.Timestamp(folder.name).date()
        except ValueError:continue
        if not 0<=(observed-day).days<=MAX_HOLDINGS_DAYS:continue
        for f in sorted(folder.glob("*.json")):
            if f.stem not in tickers:continue
            try:
                if f.stat().st_size>8_000_000:raise ValueError("Oversize")
                p=json.loads(f.read_text(encoding="utf-8"));r=_holdings_record(p,day)
                if r is None or r["ticker"]!=f.stem:rejected["SOURCE_OR_IDENTITY_COVERAGE"]+=1;continue
                # Keep first recorded observation of each unchanged snapshot by choosing earliest archive day below.
                digest=sha256(json.dumps({k:v for k,v in r.items() if k not in ("archive_day","available_at")},sort_keys=True).encode()).hexdigest()
                out.append({**r,"snapshot_sha256":digest})
            except (ValueError,KeyError,TypeError,OSError):rejected["INVALID_SNAPSHOT"]+=1
    unique={}
    for r in sorted(out,key=lambda x:x["available_at"]):unique.setdefault((r["ticker"],r["snapshot_sha256"]),r)
    # Publish only snapshots selected by the predeclared weekly chronology, not every daily constituent file.
    by=defaultdict(list)
    for r in unique.values():by[r["ticker"]].append(r)
    chosen={}
    for d in dates:
        at=decision[d]
        for t,ss in by.items():
            eligible=[r for r in ss if utc(r["available_at"])<at and 0<=(at.date()-pd.Timestamp(r["as_of"]).date()).days<=(45 if r["source_quality"]=="OFFICIAL_MONTHLY" else 5)]
            if eligible:
                r=max(eligible,key=lambda s:(s["as_of"],s["available_at"],s["snapshot_sha256"]))
                chosen[(t,r["snapshot_sha256"])]=r
    return {"snapshots":list(chosen.values()),"rejected_counts":dict(rejected)}

def _overlap(a,b):
    return math.fsum(min(a[k],b[k]) for k in sorted(set(a)&set(b)))

def overlap_regression(panel,evidence):
    dates,g,decision,tickers=_panel(panel);by=defaultdict(list)
    for s in evidence["snapshots"]:by[s["ticker"]].append(s)
    out={"version":"1.4.9",**FLAGS,"status":"INSUFFICIENT_DATA","evidence":evidence,"origins":[],"horizons":[],
         "notes":["Dated archived official holdings only; available after fetch AND archive UTC day end. No latest snapshot backfill. Repository archive provenance not independently certified.",
                  "Strict ISIN/CUSIP identity, US/CA ISIN mapped to embedded CUSIP; require >=90% identified equity weight, no renormalization. Observed overlap is a lower-bound proxy, not full economic exposure.",
                  "At each origin eligible ETF set and overlap weights fixed before labels. 5-day daily /45-day monthly holdings freshness, one-week delay, 1/4/12-week compounded TWD outcomes.",
                  "Compare unweighted cross-sectional OLS vs weighted LS with weight 1/(1+sum pairwise overlap) on identical fixed rows and features. At least 10 ETFs, all outcomes required, rank failure blocks both; no p-value selection. Mean coefficients only after 26 origins; no production use."]}
    for i,d in enumerate(dates):
        at=decision[d];selected={}
        for t,ss in by.items():
            a=tickers.get(t)
            if a is None:continue
            candidates=[s for s in ss if utc(s["available_at"])<at and 0<=(at.date()-pd.Timestamp(s["as_of"]).date()).days<=(45 if s["source_quality"]=="OFFICIAL_MONTHLY" else 5)]
            if not candidates:continue
            r=max(candidates,key=lambda s:(s["as_of"],s["available_at"],s["snapshot_sha256"]))
            features=[g.get((a,d),{}).get(k) for k in FEATURES]
            if all(finite(v) for v in features):selected[t]=(a,r,features)
        if not selected:continue
        rows=[];ts=sorted(selected)
        for t in ts:
            a,r,x=selected[t];pairs={u:_overlap(r["weights"],selected[u][1]["weights"]) for u in ts if u!=t}
            redundancy=math.fsum(pairs.values());weight=1/(1+redundancy)
            rows.append({"ticker":t,"asset_id":a,"snapshot_sha256":r["snapshot_sha256"],"features":x,
                         "overlaps":pairs,"regression_weight":weight,
                         "labels":{str(h):_target(g,a,dates,i+1,h) if i+1<len(dates) else None for h in HORIZONS}})
        fits={}
        for h in HORIZONS:
            y=[r["labels"][str(h)] for r in rows];reason=None;b=w=None
            if len(rows)<MIN_ASSETS:reason="INSUFFICIENT_ETFS"
            elif any(v is None for v in y):reason="INCOMPLETE_FUTURE_LABELS"
            else:
                x=np.column_stack((np.ones(len(rows)),np.asarray([r["features"] for r in rows],float)))
                sw=np.sqrt([r["regression_weight"] for r in rows])
                b=ols(x,y);w=ols(x*sw[:,None],np.asarray(y)*sw)
                if b is None or w is None:reason="RANK_OR_NUMERIC_FAILURE";b=w=None
            fits[str(h)]={"reason":reason,"ols":b.tolist() if b is not None else None,"overlap_wls":w.tolist() if w is not None else None}
        out["origins"].append({"date":d,"entry_date":dates[i+1] if i+1<len(dates) else None,"eligible_etfs":len(rows),"rows":rows,"fits":fits})
    for h in HORIZONS:
        ok=[o for o in out["origins"] if o["fits"][str(h)]["reason"] is None]
        coefficients=[]
        if len(ok)>=MIN_ORIGINS:
            for j,k in enumerate(("const",*FEATURES)):
                a=[o["fits"][str(h)]["ols"][j] for o in ok];b=[o["fits"][str(h)]["overlap_wls"][j] for o in ok]
                coefficients.append({"feature":k,"ols_mean":float(np.mean(a)),"overlap_wls_mean":float(np.mean(b)),
                                     "delta_hac":mean_hac([o["date"] for o in ok],[v-u for u,v in zip(a,b)],h,"difference")})
        out["horizons"].append({"weeks":h,"matched_origins":len(ok),"status":"RESEARCH_ONLY" if len(ok)>=MIN_ORIGINS else "INSUFFICIENT_DATA",
                                "blocked_counts":dict(Counter(o["fits"][str(h)]["reason"] for o in out["origins"] if o["fits"][str(h)]["reason"])),
                                "coefficients":coefficients})
    out["status"]="RESEARCH_ONLY" if any(r["status"]=="RESEARCH_ONLY" for r in out["horizons"]) else "INSUFFICIENT_DATA"
    return out

def validate_extensions(report):
    from econometrics_covariance_extensions import covariance_extensions
    h,s=covariance_extensions(report["extended_history"],report["rolling_covariance"])
    if report["hybrid_covariance"]!=h or report["shrinkage_covariance"]!=s:raise ValueError("Covariance extensions mismatch")
    a=report["existing_alpha_validation"];o=report["overlap_regression"]
    if a!=alpha_validation(report["panel"],a["evidence"]) or o!=overlap_regression(report["panel"],o["evidence"]):
        raise ValueError("Score or overlap validation mismatch")
    return True
