"""Pretrade repository-archived supported-equity ETF proxy; no net FX claims."""
import hashlib
import json
import math
import re
import subprocess
from datetime import datetime, time, timedelta
from pathlib import Path
from cro_trade_detection_v185 import TAIPEI, day
from enrich_xray_lookthrough import SUPPORTED_FUNDS, security_key

ROOT=Path(__file__).resolve().parents[1]
ARCHIVE="data/holdings/archive/"
PATH_PATTERN=re.compile(r"^data/holdings/archive/(\d{4}-\d{2}-\d{2})/([A-Z0-9.-]+)\.json$")

def git(*args):
    return subprocess.run(["git","-C",str(ROOT),*args],check=True,capture_output=True,timeout=30).stdout

def aware(value):
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.tzinfo is None: raise ValueError("TIMEZONE_REQUIRED")
    return d

def load_pretrade_snapshots(funds,trade_date,anchor_date):
    cutoff=datetime.combine(day(trade_date),time.min,tzinfo=TAIPEI)
    # First-parent history of the checked-out main, never current latest files.
    commit=git("rev-list","--first-parent","-1","--before="+(cutoff-timedelta(microseconds=1)).isoformat(timespec="seconds"),"HEAD").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}",commit):
        raise ValueError("PRETRADE_GIT_HISTORY_UNAVAILABLE")
    committed=git("show","-s","--format=%cI",commit).decode().strip()
    if aware(committed)>=cutoff: raise ValueError("GIT_CUTOFF")
    paths=git("ls-tree","-r","--name-only",commit,"--",ARCHIVE).decode().splitlines()
    selected={}
    for path in paths:
        m=PATH_PATTERN.fullmatch(path)
        if m and m[2] in funds and day(m[1])<day(trade_date):
            if m[2] not in selected or path>selected[m[2]]: selected[m[2]]=path
    snapshots={};errors={}
    for fund in funds:
        if fund not in selected: errors[fund]="MISSING_PRETRADE_SNAPSHOT";continue
        path=selected[fund]
        try:
            raw=git("show",commit+":"+path)
            if len(raw)>8_000_000: raise ValueError("SIZE")
            p=json.loads(raw)
            asof=day(p["as_of"]);fetched=aware(p["fetched_at"])
            source=p.get("source_quality","")
            limit=45 if "MONTHLY" in source else 5
            if (p.get("fund")!=fund or p.get("schema_version")!=1 or p.get("lookthrough_mode")!="EQUITY_LOOKTHROUGH" or not source.startswith("OFFICIAL")
                or fetched>=cutoff or fetched>aware(committed) or asof>day(anchor_date) or asof>fetched.astimezone(TAIPEI).date()
                or not 0<=(day(trade_date)-asof).days<=limit):
                raise ValueError("PRETRADE_SOURCE_OR_FRESHNESS_GATE")
            snapshots[fund]=(p,{"fund":fund,"path":path,"git_commit":commit,"git_commit_time":committed,"sha256":hashlib.sha256(raw).hexdigest(),"as_of":p["as_of"],"fetched_at":p["fetched_at"],"source_quality":source})
        except (ValueError,KeyError,TypeError,subprocess.SubprocessError):
            errors[fund]="SNAPSHOT_VALIDATION_FAILED"
    return snapshots,errors

def constituent_weights(p):
    equity={};currencies={}
    rows=p.get("holdings")
    if not isinstance(rows,list) or not rows: raise ValueError("MISSING_HOLDINGS")
    total=0.0
    for h in rows:
        if not isinstance(h,dict): raise ValueError("INVALID_HOLDING")
        w=h.get("weight")
        if type(w) not in (int,float) or not math.isfinite(w) or w<0: raise ValueError("INVALID_LONG_ONLY_HOLDING")
        total+=w
        if h.get("asset_class","").lower()!="equity" or not w: continue
        k=security_key(h)
        if not k: continue
        equity[k]=equity.get(k,0)+w
        c=h.get("currency")
        c=c.upper() if isinstance(c,str) and re.fullmatch(r"[A-Za-z]{3}",c) else "UNKNOWN"
        currencies[c]=currencies.get(c,0)+w
    if not 0<total<=1.001 or not 0<sum(equity.values())<=1.001:
        raise ValueError("WEIGHT_COVERAGE_INVALID")
    return equity,currencies

def compare_snapshots(pre,post,snapshots,errors):
    funds=sorted(set(SUPPORTED_FUNDS)&(set(pre)|set(post)))
    funds=[f for f in funds if pre.get(f,0)>0 or post.get(f,0)>0]
    maps={};receipts=[];errors=dict(errors)
    for fund in funds:
        if fund not in snapshots:
            errors.setdefault(fund,"MISSING_PRETRADE_SNAPSHOT");continue
        try:
            p,r=snapshots[fund]
            maps[fund]=constituent_weights(p);receipts.append(r)
        except (KeyError,TypeError,ValueError):
            errors[fund]="CONSTITUENT_WEIGHT_GATE"
    def aggregate(w):
        stocks={};curr={}
        for f,(equities,fx) in maps.items():
            for k,v in equities.items():stocks[k]=stocks.get(k,0)+w.get(f,0)*v
            for k,v in fx.items():curr[k]=curr.get(k,0)+w.get(f,0)*v
        mapped=sum(stocks.values())
        supported=sum(w.get(f,0) for f in funds)
        return {"supported_etf_sleeve_pct":supported,"mapped_equity_pct_of_nav":mapped,"unmapped_supported_sleeve_pct":max(0,supported-mapped),"mapped_equity_hhi":sum((x/mapped)**2 for x in stocks.values()) if mapped else None,"underlying_equity_currency_pct_of_nav":curr},stocks
    a,ax=aggregate(pre);b,bx=aggregate(post)
    keys=set(ax)|set(bx)
    ranked=sorted(keys,key=lambda k:(-abs(bx.get(k,0)-ax.get(k,0)),k))[:20]
    cs=set(a["underlying_equity_currency_pct_of_nav"])|set(b["underlying_equity_currency_pct_of_nav"])
    return {"status":"REPO_ARCHIVED_SUPPORTED_ETF_PROXY" if maps and not errors else "PARTIAL_SUPPORTED_ETF_PROXY" if maps else "UNAVAILABLE","reason":None if maps else "NO_VALID_PRETRADE_ETF_SNAPSHOT","pre":a,"post":b,"currency_delta_pp":{k:b["underlying_equity_currency_pct_of_nav"].get(k,0)-a["underlying_equity_currency_pct_of_nav"].get(k,0) for k in sorted(cs)},"largest_underlying_changes":[{"security_key_proxy":k,"pre_pct":ax.get(k,0),"post_pct":bx.get(k,0),"delta_pp":bx.get(k,0)-ax.get(k,0)} for k in ranked],"fund_receipts":receipts,"missing_or_invalid_funds":errors,"net_economic_fx_exposure":None,"limitations":["SUPPORTED_EQUITY_ETF_SLEEVE_ONLY","REPOSITORY_TIMESTAMP_NOT_INDEPENDENT_PIT_CERTIFICATION","SECURITY_KEY_IS_ISSUER_MATCHING_PROXY","DENOMINATION_NOT_NET_ECONOMIC_FX_OR_HEDGING_EXPOSURE"]}

def attach_lookthrough(candidate,proxy):
    base={"status":"UNAVAILABLE","net_economic_fx_exposure":None}
    if proxy.get("status")!="PRIOR_MARK_WEIGHT_SCENARIO_ONLY":
        return {**base,"reason":"PRIOR_MARK_SCENARIO_UNAVAILABLE"}
    pre=proxy["pre"]["weights_pct"];post=proxy["post"]["weights_pct"]
    funds=sorted(set(SUPPORTED_FUNDS)&(set(pre)|set(post)))
    if not funds: return {**base,"reason":"NO_SUPPORTED_ETF"}
    try:
        snapshots,errors=load_pretrade_snapshots(funds,candidate["trade"]["date"],proxy["anchor_date"])
        return compare_snapshots(pre,post,snapshots,errors)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        return {**base,"reason":"PRETRADE_REPOSITORY_ARCHIVE_UNAVAILABLE"}
