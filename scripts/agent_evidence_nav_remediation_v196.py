"""Read-only evidence-backed hybrid daily coverage preview; never repairs PIT or official NAV."""
from collections import Counter, defaultdict
from datetime import timedelta
import math
from agent_evidence_nav_lanes_v194 import day, number, close, rounded, dietz, metrics
from agent_evidence_cash_reconciliation_v195 import IDS, EPS, scenario_summary

VERSION="CRO_NAV_REMEDIATION_V196"
BASES=("CERTIFIED_ACTUAL","RECORDED_HISTORICAL","RECONSTRUCTED_HISTORICAL")
ASSETS={"BTC-USD","ETH-USD"}
REASONS={"MISSING_PRICE","MISSING_SESSION_PRICE","MISSING_FX","MISSING_SESSION_FX","INVALID_PRICE","INVALID_FX","OTHER"}
MAX_GAPS=24
MAX_PATCHES=12

def windows(xs,end,rf):
    # Newest-first, tie goes to the most recent maximal segment.
    segments=[];i=0
    while i<len(xs):
        if xs[i] is None:i+=1;continue
        a=i
        while i<len(xs) and xs[i] is not None:i+=1
        segments.append((a,i))
    def one(pair):
        if pair is None:return {"start":None,"end":None,**metrics([],rf)}
        a,b=pair
        return {"start":str(end-timedelta(weeks=b)),"end":str(end-timedelta(weeks=a)),**metrics(xs[a:b],rf)}
    return {"valid_weeks":sum(x is not None for x in xs),"latest":one(segments[0] if segments and segments[0][0]==0 else None),
            "longest":one(max(segments,key=lambda x:x[1]-x[0]) if segments else None)}

def canonical(v,lanes,cash):
    if not all(isinstance(x,dict) for x in (v,lanes,cash)) or v.get("version")!=VERSION:return None
    if not v.get("nav_date")==lanes.get("nav_date")==cash.get("nav_date") or not v.get("detail_sha256")==lanes.get("detail_sha256")==cash.get("detail_sha256"):return None
    end=day(v["nav_date"]);first=end-timedelta(days=364);rf=lanes["rf_pct"]
    gaps=v.get("gaps");patches=v.get("patches");root=v.get("cash_root")
    if not isinstance(gaps,list) or len(gaps)>MAX_GAPS or not isinstance(patches,list) or len(patches)>MAX_PATCHES:return None
    dates=[]
    for g in gaps:
        if not isinstance(g,list) or len(g)!=3 or not first<=day(g[0])<=end or (not isinstance(g[1],str) or not 1<=len(g[1])<=48 or not g[1].isprintable()) or g[2] not in REASONS:return None
        dates.append(tuple(g))
    if dates!=sorted(set(dates)):return None
    total=v.get("gap_count")
    if type(total) is not int or total<len(gaps) or len(gaps)!=min(total,MAX_GAPS):return None
    if not isinstance(root,dict) or set(root)!={"post_anchor_days","zero_offset_negative_days","offset_only_negative_days","largest_residuals","capture_components","independent_cash_evidence"} or root["independent_cash_evidence"] is not False:return None
    if any(type(root[k]) is not int or root[k]<0 for k in ("post_anchor_days","zero_offset_negative_days","offset_only_negative_days")):return None
    if root["post_anchor_days"]!=sum(c!="U" for c in cash["daily_mask"]) or root["post_anchor_days"]<root["zero_offset_negative_days"] or root["offset_only_negative_days"]>cash["negative_days"]:return None
    residuals=root["largest_residuals"];components=root["capture_components"]
    if not isinstance(residuals,list) or len(residuals)>5 or not isinstance(components,list) or len(components)>8:return None
    for r in residuals:
        if not isinstance(r,list) or len(r)!=4 or not first<=day(r[0])<=end or not all(map(number,r[1:3])) or type(r[3]) is not int or r[3]<0:return None
    for r in components:
        if not isinstance(r,list) or len(r)!=6 or not first<=day(r[0])<=end or not all(map(number,r[1:])) or abs(r[1]-sum(r[2:5])-r[5])>.011:return None
    prev=None
    for p in patches:
        if not isinstance(p,dict) or set(p)!={"date","capture_date","captured_at","mark_twd","cash_twd","symbols","proofs","basis"}:return None
        d=day(p["date"])
        if not first<=d<end or d.weekday()==5 or p["capture_date"]!=str(d+timedelta(days=1)) or prev is not None and d<=prev:return None
        prev=d
        if p["basis"]!="CAPTURED_FULL_DAY_MARKS_HYBRID" or not number(p["mark_twd"]) or p["mark_twd"]<=0 or not number(p["cash_twd"]):return None
        syms=p["symbols"];proofs=p["proofs"]
        if not isinstance(syms,list) or not syms or syms!=sorted(set(syms)) or any(t not in ASSETS for t in syms) or not isinstance(proofs,list) or len(proofs)!=len(syms):return None
        from datetime import datetime
        from nav_crypto_recovery_v2410 import validate_crypto_receipt
        stamp=datetime.fromisoformat(p["captured_at"].replace("Z","+00:00"))
        import pandas as pd
        for t,proof in zip(syms,proofs):
            validate_crypto_receipt({"category":"加密貨幣","instrument_id":t,"quote_recovery":proof},pd.Timestamp(d),stamp,proof["coinbase_close"])
    # Bounded eight-day inputs for independent numerical receipt replay.
    intervals=v.get("intervals")
    if not isinstance(intervals,list) or len(intervals)>MAX_PATCHES:return None
    inputs={};patch_by={p["date"]:p for p in patches}
    previous=-1
    for entry in intervals:
        if not isinstance(entry,list) or len(entry)!=2:return None
        i,ds=entry
        if type(i) is not int or not previous<i<52 or not isinstance(ds,list) or len(ds)!=8:return None
        previous=i
        b=end-timedelta(weeks=i);a=b-timedelta(days=7)
        if not any(a<day(p["date"])<b for p in patches):return None
        for j,vals in enumerate(ds):
            if not isinstance(vals,list) or len(vals)!=3 or not all(map(number,vals)) or vals[0]<0:return None
            d=a+timedelta(days=j);k=str(d)
            state=cash["daily_mask"][(d-first).days]
            if state!=("N" if vals[1]<-EPS else "P"):return None
            if k in patch_by and (not close(vals[0],patch_by[k]["mark_twd"]) or not close(vals[1],patch_by[k]["cash_twd"])):return None
        inputs[i]=ds
    before=[s["returns"] for s in cash["scenarios"]]
    after=v.get("preview_returns")
    if not isinstance(after,list) or len(after)!=4:return None
    impacted={i for i in range(52) if any(end-timedelta(weeks=i+1)<day(p["date"])<end-timedelta(weeks=i) for p in patches)}
    results=[]
    for j,(old,new) in enumerate(zip(before,after)):
        if not isinstance(new,list) or len(new)!=52:return None
        if any(x is not None and (not number(x) or x<=-1) for x in new):return None
        shift=cash["scenarios"][j]["shift_twd"]
        for i,(x,y) in enumerate(zip(old,new)):
            if i not in impacted:
                if x!=y:return None
                continue
            if x is not None:return None
            ds=inputs.get(i);expected=None
            if ds is not None and all(c+shift>=-EPS and mv+c+shift>0 for mv,c,_ in ds):
                expected=rounded(dietz(ds[0][0]+ds[0][1]+shift,ds[7][0]+ds[7][1]+shift,[(k,ds[k][2]) for k in range(1,8)]))
            if y!=expected:return None
        # Before/after common-week differences must be identically zero: only internal coverage restored.
        rec=[r[2] for r in lanes["rows"]]
        results.append({"id":IDS[j],"shift_twd":cash["scenarios"][j]["shift_twd"],
                        "before":windows(old,end,rf),"after":windows(new,end,rf),
                        "restored_weeks":[str(end-timedelta(weeks=i)) for i,(x,y) in enumerate(zip(old,new)) if x is None and y is not None],
                        "comparison":scenario_summary(new,rec,old,rf)})
    return {"version":VERSION,"nav_date":str(end),"detail_sha256":lanes["detail_sha256"],
            "gap_count":total,"gaps":gaps,"patches":patches,"intervals":intervals,"cash_root":root,
            "source_windows":[{"basis":b,**windows([r[i] for r in lanes["rows"]],end,rf)} for i,b in enumerate(BASES,1)],
            "preview_returns":after,"scenarios":results,"research_only":True,"execution_permission":False,
            "ranking_permission":False,"ledger_write_permission":False,"pit_permission":False}

def build(row,tx,detail,lanes,cash):
    from econometrics_extended_cov_cash import cash_root_audit
    from performance_pit_nav import validate_snapshot
    from nav_crypto_recovery_v2410 import validate_crypto_receipt
    import pandas as pd
    from datetime import datetime
    end=day(lanes["nav_date"]);first=end-timedelta(days=364)
    if cash["detail_sha256"]!=lanes["detail_sha256"] or row["performance_attribution"]["financial_econometrics"]["detail_sha256"]!=cash["detail_sha256"]:raise ValueError("SOURCE_MISMATCH")
    daily=detail["daily_nav_reconstruction"];econ_cash=detail["historical_cash_audit"];root=detail["cash_root_cause_audit"]
    if root!=cash_root_audit(econ_cash,root["capture_evidence"]) or root["root_cause_verified"] is not False:raise ValueError("CASH_ROOT_REPLAY")
    by={r["date"]:r for r in daily["rows"]};cb={r["date"]:r for r in econ_cash["rows"]}
    snapshots=defaultdict(list)
    for r in row["history_data"]:snapshots[r["date"]].append(r)
    gaps=set();patches=[];values={};marks={};flows={}
    for k,r in sorted(by.items()):
        d=day(k)
        if not first<=d<=end:continue
        for m in r["missing"]:
            reason=m["reason"] if m["reason"] in REASONS else "OTHER"
            t="USD/TWD" if "FX" in reason else m["ticker"] if isinstance(m["ticker"],str) and 1<=len(m["ticker"])<=48 and m["ticker"].isprintable() else "OTHER_ASSET"
            gaps.add((k,t,reason))
        c=r["implied_cash_twd"]
        if c is None:continue
        if not number(c) or not close(c,r["ledger_cashflow_cumulative_twd"]+daily["opening_cash_offset_twd"]) or not close(r["ledger_cashflow_cumulative_twd"],cb[k]["ledger_closing_twd"]):raise ValueError("CASH_IDENTITY")
        values[k]=c;flows[k]=r["external_flow_twd"]
        mv=r["marked_assets_twd"]
        if number(mv) and mv>=0 and not r["missing"] and r.get("reason") in (None,"NEGATIVE_IMPLIED_CASH","NONPOSITIVE_NAV"):marks[k]=mv
        # Interior dates only; don't mix endpoint prices/FX or invent a return denominator.
        if len(patches)>=MAX_PATCHES or d.weekday()==5 or d==end or r.get("reason")!="INCOMPLETE_MARKS" or not r["missing"]:continue
        if any(m["reason"]!="MISSING_PRICE" or m["ticker"] not in ASSETS for m in r["missing"]):continue
        target=str(d+timedelta(days=1));records=snapshots[target]
        if len(records)!=1:continue
        try:
            cap=validate_snapshot(records[0],tx)
            if cap["capture_mode"]!="automated_completed_daily_marks" or cap["quote_dates_verified"] is not True or cap["cutoff_date"]!=k or cap["fallback_count"]:continue
            syms=sorted(set(m["ticker"] for m in r["missing"]));proofs=[]
            stamp=datetime.fromisoformat(cap["captured_at"].replace("Z","+00:00"))
            for t in syms:
                h=cap["holdings"][t]
                if h["instrument_id"]!=t or h["quote_as_of"]!=k:raise ValueError("CAPTURE_QUOTE")
                validate_crypto_receipt(h,pd.Timestamp(d),stamp,h["native_price"])
                proofs.append(h["quote_recovery"])
            # validate_snapshot already verifies full inventory, prior-day cutoff, exact quote dates, FX and cash identity.
            # Raw cash from the same date must match; capture cash is ledger-derived, not independent.
            if not close(cap["cash_twd"],cb[k]["ledger_closing_twd"]):continue
            mark=math.fsum(h["market_value_twd"] for h in cap["holdings"].values())
            patches.append({"date":k,"capture_date":target,"captured_at":cap["captured_at"],"mark_twd":mark,
                            "cash_twd":c,"symbols":syms,"proofs":proofs,"basis":"CAPTURED_FULL_DAY_MARKS_HYBRID"})
        except (ValueError,KeyError,TypeError,OverflowError):continue
    repaired={**marks,**{p["date"]:p["mark_twd"] for p in patches}}
    def replay(marks,shift):
        series={k:mv+values[k]+shift for k,mv in marks.items() if values[k]+shift>=-EPS and mv+values[k]+shift>0}
        out=[]
        for i in range(52):
            b=end-timedelta(weeks=i);a=b-timedelta(days=7);keys=[str(a+timedelta(days=j)) for j in range(8)]
            r=dietz(series[keys[0]],series[keys[-1]],[(j,flows[keys[j]]) for j in range(1,8)]) if all(k in series for k in keys) else None
            out.append(rounded(r))
        return out
    intervals=[]
    for i in range(52):
        b=end-timedelta(weeks=i);a=b-timedelta(days=7)
        if not any(a<day(p["date"])<b for p in patches):continue
        keys=[str(a+timedelta(days=j)) for j in range(8)]
        if all(k in repaired and k in values and k in flows for k in keys):
            intervals.append([i,[[repaired[k],values[k],flows[k]] for k in keys]])
    after=[]
    for s in cash["scenarios"]:
        old=replay(marks,s["shift_twd"])
        if old!=s["returns"]:raise ValueError("CASH_BASELINE_PARITY")
        after.append(replay(repaired,s["shift_twd"]))
    ranked=sorted((r for r in root["snapshot_checks"] if first<=day(r["date"])<=end and r["date"]!=daily["anchor_date"] and r["cash_residual_twd"] is not None),key=lambda r:(-abs(r["cash_residual_twd"]),r["date"]))
    residuals=[[r["date"],r["cash_residual_twd"],r["raw_ledger_cash_twd"],r["same_date_events"]] for r in ranked[:5]]
    components=[]
    for r in root["snapshot_checks"]:
        c=r["capture_decomposition"]
        if c and first<=day(r["date"])<=end:
            components.append([r["date"],r["cash_residual_twd"],c["rounding_twd"],c["captured_vs_eod_assets_twd"],c["captured_cash_vs_implied_twd"],c["captured_nav_identity_error_twd"]])
    post=[r for r in cb.values() if first<=day(r["date"])<=end and r["closing_implied_cash_twd"] is not None]
    diagnostic={"post_anchor_days":len(post),"zero_offset_negative_days":sum(r["ledger_closing_twd"]<-EPS for r in post),
        "offset_only_negative_days":sum(r["closing_implied_cash_twd"]<-EPS and r["ledger_closing_twd"]>=-EPS for r in post),"largest_residuals":residuals,
        "capture_components":components[-8:],"independent_cash_evidence":False}
    raw={"version":VERSION,"nav_date":str(end),"detail_sha256":lanes["detail_sha256"],"gap_count":len(gaps),
         "gaps":[list(x) for x in sorted(gaps)[-MAX_GAPS:]],"patches":patches,"intervals":intervals,"cash_root":diagnostic,"preview_returns":after}
    clean=canonical(raw,lanes,cash)
    if clean is None:raise ValueError("REMEDIATION_PARITY")
    return clean
