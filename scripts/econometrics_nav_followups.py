"""Separate NAV cutoff, ledger precision and cash-basis diagnostics."""
from collections import Counter,defaultdict
from decimal import Decimal,ROUND_HALF_UP
import math
from econometrics_historical_research import FLAGS,EPS
from performance_coverage import CASH_TOLERANCE_TWD

BASES=("RAW_SIGNED","ANCHOR_STRICT","RAW_FLOOR")
def _basis(row):
    mv=row["marked_assets_twd"];raw=row["ledger_cashflow_cumulative_twd"]
    vals={"RAW_SIGNED":None,"ANCHOR_STRICT":row["reconstructed_nav_twd"],"RAW_FLOOR":None}
    if mv is not None:
        if mv+raw>0:vals["RAW_SIGNED"]=mv+raw
        if mv+max(0.,raw)>0:vals["RAW_FLOOR"]=mv+max(0.,raw)
    return vals

def _errors(xs):
    return {"n":len(xs),"mae_twd":math.fsum(abs(x) for x in xs)/len(xs) if xs else None,
            "rmse_twd":math.sqrt(math.fsum(x*x for x in xs)/len(xs)) if xs else None,
            "max_abs_twd":max(map(abs,xs),default=None)}

def cutoff_reconciliation(daily,cash):
    rows=daily["rows"];caps={r["date"]:r for r in cash["evidence"]["captures"]}
    counts={r["date"]:r["event_count"] for r in cash["rows"]}
    out=[]
    for i,r in enumerate(rows):
        recorded=r["recorded_nav_twd"]
        if recorded is None:continue
        prev=rows[i-1] if i else None
        eod=_basis(r)["RAW_FLOOR"];prior=_basis(prev)["RAW_FLOOR"] if prev is not None else None
        cap=caps.get(r["date"])
        am=r["marked_assets_twd"];pm=prev["marked_assets_twd"] if prev else None
        change_assets=am-pm if am is not None and pm is not None else None
        change_cash=max(0.,r["ledger_cashflow_cumulative_twd"])-max(0.,prev["ledger_cashflow_cumulative_twd"]) if prev else None
        out.append({"date":r["date"],"recorded_nav_twd":recorded,"prior_cutoff":prev["date"] if prev else None,
                    "prior_completed_floor_nav_twd":prior,"eod_floor_nav_twd":eod,
                    "prior_error_twd":prior-recorded if prior is not None else None,
                    "eod_error_twd":eod-recorded if eod is not None else None,
                    "asset_change_twd":change_assets,"floored_cash_change_twd":change_cash,
                    "cutoff_identity_error_twd":eod-prior-change_assets-change_cash if eod is not None and prior is not None else None,
                    "same_date_events":counts.get(r["date"],0),"capture_mode":cap["capture_mode"] if cap else None,
                    "capture_cutoff":cap["cutoff_date"] if cap else None})
    matched=[r for r in out if r["prior_error_twd"] is not None and r["eod_error_twd"] is not None]
    return {"version":"1.0.11.3",**FLAGS,"status":"RESEARCH_ONLY" if matched else "PARTIAL",
            "matched_snapshots":len(matched),"prior_metrics":_errors([r["prior_error_twd"] for r in matched]),
            "eod_metrics":_errors([r["eod_error_twd"] for r in matched]),"rows":out,
            "notes":["Compare same recorded date using two predeclared cutoffs: prior calendar-day completed marks AND ledger through that prior date, versus EOD current date. Both use raw floored ledger cash solely for convention sensitivity.",
                     "First day has no prior reconstruction; no date compression, no best-cutoff selection, no attribution to historical mark without original capture. Asset change combines price and inventory effects; same-day events disclosed."]}

def precision_audit(cash):
    events=cash["evidence"]["events"];rows=cash["rows"];first=rows[0]["date"]
    by=defaultdict(list)
    for e in events:by[e["date"]].append(Decimal(str(e["amount_twd"])))
    cent=Decimal(".01");whole=Decimal("1")
    def rounded(v,q):return v.quantize(q,rounding=ROUND_HALF_UP)
    prior=[v for d,vs in by.items() if d<first for v in vs]
    exact=sum(prior,Decimal(0));cents=sum((rounded(v,cent) for v in prior),Decimal(0))
    units=sum((rounded(v,whole) for v in prior),Decimal(0));result=[]
    for r in rows:
        v=by[r["date"]];exact+=sum(v,Decimal(0))
        cents+=sum((rounded(x,cent) for x in v),Decimal(0))
        units+=sum((rounded(x,whole) for x in v),Decimal(0))
        raw=r["ledger_closing_twd"]
        classification="MATERIAL_NEGATIVE" if raw < -CASH_TOLERANCE_TWD else "MICRO_NEGATIVE" if raw < -EPS else "NONNEGATIVE"
        result.append({"date":r["date"],"raw_cash_twd":raw,"decimal_replay_twd":float(exact),
                       "decimal_minus_float_twd":float(exact)-raw,"sum_cent_rounded_events_twd":float(cents),
                       "sum_whole_rounded_events_twd":float(units),"cent_rounding_delta_twd":float(cents-exact),
                       "whole_rounding_delta_twd":float(units-exact),"classification":classification})
    counts=dict(Counter(r["classification"] for r in result))
    return {"version":"1.0.11.4",**FLAGS,"status":"RESEARCH_ONLY","micro_tolerance_twd":CASH_TOLERANCE_TWD,
            "counts":counts,"max_decimal_replay_error_twd":max(abs(r["decimal_minus_float_twd"]) for r in result),
            "max_cent_rounding_delta_twd":max(abs(r["cent_rounding_delta_twd"]) for r in result),
            "max_whole_rounding_delta_twd":max(abs(r["whole_rounding_delta_twd"]) for r in result),
            "rows":result,"notes":["Decimal replay uses normalized numeric ledger amounts converted to strings; original broker precision not available.",
              "Per-event cent and whole TWD rounding are counterfactual sensitivities, never applied to ledger. Micro threshold reuses existing 1 TWD coverage tolerance. Classification is not proof of actual rounding or fees."]}

def dual_basis(daily):
    out=[]
    for r in daily["rows"]:
        vals=_basis(r)
        recorded=r["recorded_nav_twd"]
        errors={k:v-recorded if v is not None and recorded is not None else None for k,v in vals.items()}
        raw=r["ledger_cashflow_cumulative_twd"]
        out.append({"date":r["date"],"recorded_nav_twd":recorded,"marked_assets_twd":r["marked_assets_twd"],
                    "raw_cash_twd":raw,"anchored_cash_twd":r["implied_cash_twd"],
                    "cash_floor_effect_twd":max(0.,raw)-raw,"nav_by_basis_twd":vals,"errors_by_basis_twd":errors})
    matched=[r for r in out if r["date"]!=daily["anchor_date"] and all(v is not None for v in r["errors_by_basis_twd"].values())]
    metrics={}
    for k in BASES:
        own=[r["errors_by_basis_twd"][k] for r in out if r["date"]!=daily["anchor_date"] and r["errors_by_basis_twd"][k] is not None]
        metrics[k]={"valid_days":sum(r["nav_by_basis_twd"][k] is not None for r in out),
                    "own_snapshot_metrics":_errors(own),"matched_snapshot_metrics":_errors([r["errors_by_basis_twd"][k] for r in matched])}
    return {"version":"1.0.11.5",**FLAGS,"status":"RESEARCH_ONLY" if any(m["valid_days"] for m in metrics.values()) else "PARTIAL",
            "basis_names":list(BASES),"matched_nonanchor_snapshots":len(matched),"metrics":metrics,"rows":out,
            "notes":["RAW_SIGNED includes negative raw ledger cash algebraically, ANCHOR_STRICT is unchanged 1.0.11 and blocks negative implied cash, RAW_FLOOR sets raw cash to zero only for diagnostic comparison.",
             "All are retrospective current-vintage estimates, not official NAV or proof of borrowing. No selection by fit, no synthetic deposits, no return/model inputs from counterfactual lanes. Compare common non-anchor snapshots separately from differing coverage."]}

def validate_followups(report):
    from econometrics_rolling_covariance import gap_audit,rolling_covariance,persistence_audit
    g=report["covariance_gap_audit"];r=report["rolling_covariance"];p=report["garch_persistence_audit"]
    h=report["extended_history"];e=report["extended_covariance_revalidation"]
    if g!=gap_audit(h,e,g["source_evidence"]) or r!=rolling_covariance(h,e,r) or p!=persistence_audit(r):
        raise ValueError("Covariance followup reconstruction mismatch")
    daily=report["daily_nav_reconstruction"];cash=report["historical_cash_audit"]
    if report["valuation_cutoff_audit"]!=cutoff_reconciliation(daily,cash) or report["ledger_precision_audit"]!=precision_audit(cash) or report["dual_basis_nav"]!=dual_basis(daily):
        raise ValueError("NAV followup reconstruction mismatch")
    for row in report["valuation_cutoff_audit"]["rows"]:
        if row["cutoff_identity_error_twd"] is not None and abs(row["cutoff_identity_error_twd"])>.01:
            raise ValueError("Cutoff identity mismatch")
    return True
