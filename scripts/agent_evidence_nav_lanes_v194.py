"""Private historical NAV research lanes. No source repair, PIT backfill or ranking."""
from datetime import date, timedelta, datetime
import math
from statistics import mean, stdev

VERSION="CRO_NAV_LANES_V194"
BASES=("CERTIFIED_ACTUAL","RECORDED_HISTORICAL","RECONSTRUCTED_HISTORICAL")
RECON_BASIS="CURRENT_VINTAGE_EOD_LEDGER_IMPLIED_SINGLE_RECORDED_ANCHOR"
REASONS={"OK","SOURCE_UNAVAILABLE","DAILY_GAP","NEGATIVE_IMPLIED_CASH","INCOMPLETE_MARKS",
         "NO_VALID_RECORDED_ANCHOR","NONPOSITIVE_NAV","IDENTITY_OR_FLOW_MISMATCH","DIETZ_INVALID"}
def number(x):return type(x) in (int,float) and math.isfinite(x)
def rounded(x):return round(x,10) if number(x) else None
def close(a,b):return number(a) and number(b) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-6)
def day(s):
    d=date.fromisoformat(s)
    if str(d)!=s:raise ValueError("DATE")
    return d
def dietz(a,b,flows):
    if not number(a) or not number(b) or min(a,b)<=0:return None
    den=a+math.fsum(v*(7-i)/7 for i,v in flows)
    if den<=0:return None
    r=(b-a-math.fsum(v for _,v in flows))/den
    return r if number(r) and r>-1 else None
def metrics(xs,rf):
    n=len(xs); cumulative=annual=vol=sharpe=None
    if n:
        try:
            log_return=math.fsum(math.log1p(x) for x in xs)
            cumulative=rounded(100*math.expm1(log_return))
            if n>=2:annual=rounded(100*math.expm1(log_return*365.25/(7*n)))
        except (ValueError,OverflowError):pass
    if n>=2:
        sd=stdev(xs)
        vol=rounded(sd*math.sqrt(52)*100)
        if sd>1e-12:sharpe=rounded((mean(xs)-math.expm1(math.log1p(rf/100)/52))/sd*math.sqrt(52))
    return {"weeks":n,"linked_dietz_pct":cumulative,"annualized_dietz_pct":annual,
            "annualized_vol_pct":vol,"sharpe":sharpe}
def summarize(rows,rf):
    # Rows ordered newest first. Only the latest contiguous segment is compounded.
    lanes=[]
    for k,base in enumerate(BASES,1):
        values=[]
        for r in rows:
            if r[k] is None:break
            values.append(r[k])
        m=metrics(values,rf)
        lanes.append({"basis":base,"valid_intervals":sum(r[k] is not None for r in rows),
                      "start":str(day(rows[len(values)-1][0])-timedelta(days=7)) if values else None,
                      "end":rows[0][0] if values else None,**m,
                      "qualification":"ACTUAL_POLICY_ONLY" if k==1 else "DIAGNOSTIC_ONLY"})
    comparisons=[]
    for i,j in ((1,2),(1,3),(2,3)):
        common=[r for r in rows if r[i] is not None and r[j] is not None]
        differences=[100*(r[j]-r[i]) for r in common]
        # Matched, potentially gapped intervals: never compound or annualize this intersection.
        comparisons.append({"left":BASES[i-1],"right":BASES[j-1],"matched_weeks":len(common),
            "mean_diff_pp":rounded(mean(differences)) if differences else None,
            "mean_abs_diff_pp":rounded(mean(map(abs,differences))) if differences else None,
            "max_abs_diff_pp":rounded(max(map(abs,differences))) if differences else None})
    gaps=[abs(r[5]) for r in rows if r[5] is not None]
    return lanes,comparisons,{"matched_endpoints":len(gaps),"mean_abs_nav_diff_pct":rounded(mean(gaps)) if gaps else None,
                              "max_abs_nav_diff_pct":rounded(max(gaps)) if gaps else None}

def canonical(raw,anchor,audit):
    if not isinstance(raw,dict) or raw.get("version")!=VERSION or raw.get("nav_date")!=anchor:return None
    if not isinstance(audit,dict) or audit.get("nav_date")!=anchor:return None
    rf=raw.get("rf_pct");rows=raw.get("rows");source=raw.get("reconstruction_source")
    if not number(rf) or rf<=-100 or not isinstance(rows,list) or len(rows)!=52:return None
    if source not in ("VERIFIED_ECON_DETAIL","UNAVAILABLE"):return None
    sha=raw.get("detail_sha256")
    if source=="VERIFIED_ECON_DETAIL":
        if not isinstance(sha,str) or len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):return None
    elif sha is not None:return None
    n=audit["verified_weeks"]
    anchors=audit["anchors"]
    if len(anchors)!=53:return None
    for i,r in enumerate(rows):
        if not isinstance(r,list) or len(r)!=6 or r[0]!=anchors[i][0] or r[4] not in REASONS:return None
        if any(v is not None and (not number(v) or v<=-1) for v in r[1:4]):return None
        if r[5] is not None and not number(r[5]):return None
        if (r[1] is not None)!=(i<n) or (i<n and r[1]!=r[2]):return None
        if (r[3] is not None)!=(r[4]=="OK"):return None
        if source=="UNAVAILABLE" and (r[3] is not None or r[5] is not None or r[4]!="SOURCE_UNAVAILABLE"):return None
        if r[2] is not None and any(a[1] in ("NAV_MISSING","NAV_DUPLICATE") for a in anchors[i:i+2]):return None
    lanes,comparisons,residuals=summarize(rows,rf)
    return {"version":VERSION,"nav_date":anchor,"rf_pct":rf,"reconstruction_source":source,
            "detail_sha256":sha,"rows":rows,"lanes":lanes,"comparisons":comparisons,"nav_residuals":residuals,
            "research_only":True,"execution_permission":False,"ranking_permission":False}

def matches_actual_governance(lanes,selection):
    g=selection.get("statistical_governance")
    if not isinstance(g,dict) or not isinstance(g.get("rows"),list):return False
    actual=lanes["lanes"][0]
    keys={"RET_DIETZ":"annualized_dietz_pct","EFF_VOL":"annualized_vol_pct","EFF_SHARPE":"sharpe"}
    for r in g["rows"]:
        k=keys.get(r["id"])
        if k is not None:
            x,y=actual[k],r["value"]
            if not number(x) or not number(y) or not math.isclose(x,y,rel_tol=1e-5,abs_tol=.0051):return False
    return True

def build(row,nav,tx,dates,worker,payload,audit,detail,now):
    latest=dates[-1]; anchor=str(latest);rf=payload["rfPct"]
    recorded={str(k.date()):v for k,v in nav.items()}
    external={}; ledger_by_day={}
    for x in tx:
        k=str(x["date"].date());ledger_by_day.setdefault(k,[]).append(x["flow"])
        if x["type"] in ("deposit","withdraw"):
            k=str(x["date"].date());external.setdefault(k,[]).append(x["flow"])
    def flow(day):return math.fsum(external.get(str(day),[]))
    def period(a,b,series):
        flows=[(i,flow(a+timedelta(days=i))) for i in range(1,8)]
        return dietz(series.get(str(a)),series.get(str(b)),flows)
    # Re-use the already hash/source-fingerprint-verified ECON detail from this dry run.
    reconstruction={};source="UNAVAILABLE";sha=None
    parent=row.get("performance_attribution") or {};manifest=parent.get("financial_econometrics") or {}
    if isinstance(detail,dict):
        panel=detail.get("panel") or {};daily=detail.get("daily_nav_reconstruction") or {}
        stamp=datetime.fromisoformat(str(panel.get("observed_at","")).replace("Z","+00:00")) if panel.get("observed_at") else None
        valid=(detail.get("status")=="RESEARCH_ONLY" and detail.get("research_only") is True
               and detail.get("execution_permission") is False and detail.get("version")==manifest.get("version")
               and parent.get("nav_as_of")==panel.get("nav_as_of")==anchor
               and stamp is not None and stamp.tzinfo is not None and timedelta(0)<=now-stamp<=timedelta(days=7)
               and daily.get("version")=="1.0.11" and daily.get("basis")==RECON_BASIS
               and daily.get("research_only") is True and daily.get("execution_permission") is False
               and daily.get("historical_pit_training_rows")==0 and daily.get("opening_cash_independently_verified") is False
               and isinstance(daily.get("rows"),list))
        if valid:
            drows=daily["rows"];keys=[r.get("date") for r in drows]
            if not keys or keys[-1]!=anchor or len(set(keys))!=len(keys) or any((day(b)-day(a)).days!=1 for a,b in zip(keys,keys[1:])):
                raise ValueError("RECONSTRUCTION_GRID")
            source="VERIFIED_ECON_DETAIL";sha=manifest.get("detail_sha256")
            anchor_day=daily.get("anchor_date");offset=daily.get("opening_cash_offset_twd")
            opening=next((r for r in drows if r["date"]==anchor_day),None)
            if not opening or not number(offset) or not number(opening.get("marked_assets_twd")) or not number(opening.get("ledger_cashflow_cumulative_twd")) or not number(recorded.get(anchor_day)) or not close(offset,recorded[anchor_day]-opening["marked_assets_twd"]-opening["ledger_cashflow_cumulative_twd"]):
                raise ValueError("RECONSTRUCTION_ANCHOR")
            raw_running=math.fsum(v for k,vs in ledger_by_day.items() if k<keys[0] for v in vs)
            for r in drows:
                k=r["date"];reason=r.get("reason");v=r.get("reconstructed_nav_twd")
                raw_running=math.fsum([raw_running,*ledger_by_day.get(k,[])])
                if not close(r.get("ledger_cashflow_cumulative_twd"),raw_running):
                    reconstruction[k]=(None,"IDENTITY_OR_FLOW_MISMATCH");continue
                if (r.get("recorded_nav_twd") is None)!=(recorded.get(k) is None) or (recorded.get(k) is not None and not close(r.get("recorded_nav_twd"),recorded[k])) or not close(r.get("external_flow_twd"),flow(k)):
                    reconstruction[k]=(None,"IDENTITY_OR_FLOW_MISMATCH");continue
                if reason or r.get("missing") or not number(v) or v<=0:
                    reconstruction[k]=(None,reason if reason in REASONS and reason!="OK" else "INCOMPLETE_MARKS");continue
                mv=r.get("marked_assets_twd");cash=r.get("implied_cash_twd");rawcash=r.get("ledger_cashflow_cumulative_twd")
                offset=daily.get("opening_cash_offset_twd");a=daily.get("anchor_date")
                if (not all(map(number,(mv,cash,rawcash,offset))) or cash< -1e-8 or mv<0 or not a or k<a
                    or not close(cash,rawcash+offset) or not close(v,mv+cash)):
                    reconstruction[k]=(None,"IDENTITY_OR_FLOW_MISMATCH");continue
                reconstruction[k]=(v,"OK")
    rows=[];n=audit["verified_weeks"]
    for i in range(52):
        b=latest-timedelta(weeks=i);a=b-timedelta(days=7)
        rec=period(a,b,recorded)
        actual=rec if i<n else None
        recon=None;residual=None;reason="SOURCE_UNAVAILABLE"
        if source=="VERIFIED_ECON_DETAIL":
            interval=[reconstruction.get(str(a+timedelta(days=j)),(None,"DAILY_GAP")) for j in range(8)]
            reason=next((code for v,code in interval if v is None),"OK")
            if reason=="OK":
                recon=period(a,b,{str(a):interval[0][0],str(b):interval[-1][0]})
                if recon is None:reason="DIETZ_INVALID"
            v,_=interval[-1]
            if v is not None and str(b) in recorded and recorded[str(b)]>0:
                residual=100*(v-recorded[str(b)])/recorded[str(b)]
        rows.append([str(b),rounded(actual),rounded(rec),rounded(recon),reason,rounded(residual)])
    clean=canonical({"version":VERSION,"nav_date":anchor,"rf_pct":rf,"rows":rows,
                     "reconstruction_source":source,"detail_sha256":sha},anchor,audit)
    if clean is None:raise ValueError("LANE_INPUT")
    # Same certified lane as the existing worker, not a second actual-performance definition.
    m=clean["lanes"][0];weekly=worker["weekly"]
    if m["weeks"]!=weekly["eligible"]:raise ValueError("ACTUAL_COUNT_MISMATCH")
    for x,y in ((m["annualized_vol_pct"],weekly.get("vol")),(m["sharpe"],weekly.get("sharpe")),
                (m["annualized_dietz_pct"],worker["return_diagnostics"].get("annualized_dietz_pct"))):
        if (x is None)!=(y is None) or (x is not None and not math.isclose(x,y,rel_tol=1e-5,abs_tol=.0051)):
            raise ValueError("ACTUAL_METRIC_MISMATCH")
    return clean
