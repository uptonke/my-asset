"""Offline STAT evidence sidecar: no model, provider, DB, ranking or release authority."""
from collections import Counter
from copy import deepcopy
from datetime import timedelta, timezone
import re
import math
from uuid import UUID

from .stat_financial_adapters_v060 import adapt, digest, day, stamp, integer, number, need, sha, guard_json
from .agent_evidence_decision_quality_v198 import sha as quality_sha, valid_rows, STAT_IDS, is_id, build as build_quality
from .agent_evidence_prospective_v199 import observe as observe_prospective
from .stat_comparison_v020 import evaluate as aggregation
from .stat_sensitivity_v040 import evaluate as windows
from aos.financial_benchmark import evaluate as benchmark
from aos.provider_contract import ContractError

BASE=dict(version="STAT_V070",research_only=True,source_authenticated=False,
          statistical_inference=False,causal_attribution=False,ranking_permission=False,
          promotion_authorized=False,execution_permission=False,ledger_write_permission=False,
          provider_call_authorized=False,pit_permission=False,release_authorized=False,cross_basis_comparison_permission=False)
TAIPEI=timezone(timedelta(hours=8))
ERRORS=(ContractError,ValueError,TypeError,KeyError,OverflowError,AttributeError,RecursionError,IndexError)

def out(status,reason,**extra):
    return dict(BASE,status=status,reason=reason,**extra)

def ids(x):
    need(type(x) is list and len(x)<=62 and all(is_id(i) for i in x) and len(set(x))==len(x))
    return x

def run_identity(run_id,attempt):
    return ((type(run_id) is str and run_id.isascii() and run_id.isdigit() and 0<len(run_id)<=32) or integer(run_id,1,10**18)) and integer(attempt,1,1000000)


def no_authority(p):
    need(p["research_only"] is True)
    need(all(p[k] is False for k in ("ranking_permission","execution_permission","ledger_write_permission","pit_permission")))

def agent_context(capture,*,expected_sha256,decision_at,max_age_days,claim="AGENT_EVIDENCE_CONTEXT"):
    """Counts only, not the raw evidence IDs, selections, returns or receipt identities."""
    if claim!="AGENT_EVIDENCE_CONTEXT":
        return out("BLOCKED","UNSUPPORTED_CLAIM")
    try:
        need(type(capture) is dict and set(capture)=={"quality","prospective","available_at","governed_detail"})
        guard_json(capture)
        need(sha(expected_sha256) and digest(capture)==expected_sha256)
        q,p=capture["quality"],capture["prospective"]
        need(type(q) is dict and type(p) is dict)
        need(q["version"]=="CRO_DECISION_QUALITY_V198" and p["version"]=="CRO_PROSPECTIVE_V199")
        no_authority(q); no_authority(p)
        need(q["performance_quality"]=="NOT_MEASURED" and p["engine_oos_performance"]=="NOT_IDENTIFIED_NO_COMPARABLE_ACTIONS")
        need(q["numeric_claims"]==q["causal_claims"]=="NOT_APPLICABLE_STRUCTURED_IDS")
        need(p["evaluation_basis"]=="FIRST_AVAILABLE_CERTIFIED_ACTUAL_CONTEXT_NOT_ENGINE_RETURN")
        need(q["nav_date"]==p["nav_date"] and q["run_id"]==p["run_id"] and q["run_attempt"]==p["run_attempt"])
        need(sha(q["trial_key"]) and p["quality_trial_key"]==q["trial_key"])
        nav=day(q["nav_date"])
        available,decision,asof=stamp(capture["available_at"]),stamp(decision_at),stamp(p["as_of"])
        today=asof.astimezone(TAIPEI).date()
        need(nav<=today and asof<=available<=decision and integer(max_age_days,1,366))
        if (decision.astimezone(TAIPEI).date()-nav).days>max_age_days:
            return out("INSUFFICIENT_EVIDENCE","STALE_CAPTURE")
        packet=q["input"]
        need(type(packet) is dict and packet["nav_date"]==q["nav_date"] and valid_rows(packet["rows"]))
        need(sha(packet["source_manifest_sha256"]) and q["input_sha256"]==quality_sha(packet))
        need(type(q["commit"]) is str and re.fullmatch(r"[0-9a-f]{40}",q["commit"]))
        need(type(q["gemini"]) is dict and q["trial_key"]==quality_sha({"commit":q["commit"],"input":packet,"gemini_run":q["gemini"].get("run_id")}))
        detail=capture["governed_detail"]
        need(type(detail) is dict and detail["nav_date"]==q["nav_date"])
        # V194 produces one Saturday per period. Reject ambiguous captures before
        # canonical V199 can collapse duplicate dates, even for equal returns.
        lanes=detail["health"].get("nav_research_lanes")
        if lanes is not None:
            need(type(lanes) is dict)
            panel=lanes.get("rows")
            if panel is not None:
                need(type(panel) is list)
                panel_dates=set()
                for row in panel:
                    need(type(row) is list and len(row)>=2)
                    mark=day(row[0])
                    need(mark.weekday()==5 and mark<=nav and mark not in panel_dates)
                    panel_dates.add(mark)
        gemini=q["gemini"]
        if gemini["status"]=="MATCHED_LEGACY_INPUT":
            need(set(gemini)=={"status","run_id","model","audit_request_id","selection","source_hash"})
            need(all(type(gemini[k]) is str and str(UUID(gemini[k]))==gemini[k] for k in ("run_id","audit_request_id")))
            need(sha(gemini["source_hash"]) and type(gemini["model"]) is str and re.fullmatch(r"[A-Za-z0-9._/-]{1,100}",gemini["model"]))
        else:
            need(set(gemini)=={"status"} and gemini["status"] in ("NO_SAVED_RUN","SAVED_RUN_NOT_PASS","SOURCE_MISMATCH","CONTRACT_INVALID","AUDIT_UNCONFIRMED","READ_UNCONFIRMED"))
        # Re-run the existing pure producer against the independently digest-bound
        # governed detail; native CRO selections are not limited to the legacy packet.
        identity={k:q[k] for k in ("run_id","run_attempt")}
        need(run_identity(identity["run_id"],identity["run_attempt"]) and type(p['run_id']) is type(q['run_id']) and type(p['run_attempt']) is int)
        rebuilt=build_quality(detail,identity,packet,gemini,q["commit"])
        need(type(rebuilt) is dict and all(q.get(k)==v for k,v in rebuilt.items()))
        known={r[0] for r in packet["rows"]}
        governed={r["id"] for r in detail["selection"]["review_details"]}
        scores=q["scores"]
        need(type(scores) is list and 2<=len(scores)<=3)
        by={}
        for s in scores:
            engine=s["engine"]
            need(engine in ("RULE_V3","CRO_V192","GEMINI") and engine not in by)
            focus=ids(s["focus_ids"]); blocked=ids(s["statistical_blocked_ids"])
            need(set(focus)<=(governed if engine=="CRO_V192" else known) and set(blocked)<=set(focus)&STAT_IDS)
            need(s["contract_valid"] is True and s["statistical_gate_pass"] is (not blocked))
            need(s["scope"]==("GOVERNED_NATIVE" if engine=="CRO_V192" else "LEGACY_NATIVE"))
            need(type(s["policy_focus_count"]) is int and s["policy_focus_count"]==sum(i.startswith(("ALOC_","AUDT_")) for i in focus))
            by[engine]=s
        need({"RULE_V3","CRO_V192"}<=set(by) and by["RULE_V3"]["focus_ids"]==ids(packet["rule_focus_ids"]))
        need(not by["CRO_V192"]["statistical_blocked_ids"])
        matched=q["gemini"]["status"]=="MATCHED_LEGACY_INPUT"
        need(matched==("GEMINI" in by))
        if matched:
            need(by["GEMINI"]["focus_ids"]==q["gemini"]["selection"]["focus_ids"])
        pair_expected={("RULE_V3","CRO_V192"):"DIFFERENT_NATIVE_UNIVERSES"}
        if matched: pair_expected[("RULE_V3","GEMINI")]="EXACT_LEGACY_INPUT"
        need(type(q["pairs"]) is list and len(q["pairs"])==len(pair_expected))
        seen=set()
        for pair in q["pairs"]:
            k=(pair["left"],pair["right"])
            need(k in pair_expected and k not in seen and pair["basis"]==pair_expected[k])
            need(type(pair["overlap"]) is int and pair["overlap"]==len(set(by[k[0]]["focus_ids"])&set(by[k[1]]["focus_ids"])))
            seen.add(k)
        need(p["rolling_weeks"]==26 and p["history_limit"]==400)
        cohorts=p["cohorts"]
        need(type(cohorts) is list and len(cohorts)<=27 and type(p["cohort_count"]) is int and p["cohort_count"]==len(cohorts))
        expected={}
        for c in cohorts:
            d=day(c["nav_date"]); registered=stamp(c["registered_at"]); rd=registered.astimezone(TAIPEI).date()
            need(today-timedelta(weeks=26)<=d<=nav and d.weekday()==5 and (rd-d).days in (0,1) and registered<=asof)
            need(run_identity(c['run_id'],c['run_attempt']) and sha(c['trial_key']) and sha(c['input_sha256']))
            need(type(c['commit']) is str and re.fullmatch(r'[0-9a-f]{40}',c['commit']))
            focus_rows=c['focus'];need(type(focus_rows) is list and 2<=len(focus_rows)<=3)
            engines=set()
            for fr in focus_rows:
                need(type(fr) is dict and set(fr)=={'engine','focus_ids'} and fr['engine'] in ('RULE_V3','CRO_V192','GEMINI') and fr['engine'] not in engines)
                engines.add(fr['engine']);ids(fr['focus_ids'])
            need({'RULE_V3','CRO_V192'}<=engines)
            anchor=rd+timedelta(days=(5-rd.weekday())%7 or 7)
            for h in (4,13):
                k=(c["nav_date"],h); need(k not in expected)
                end=anchor+timedelta(weeks=h)
                expected[k]=(c,anchor,end,end+timedelta(days=8))
        registration=p["registration"]
        if registration is not None:
            need(type(registration) is dict and registration in cohorts)
            need(all(registration[k]==q[k] for k in ("nav_date","run_id","run_attempt","trial_key","input_sha256","commit")))
            need(registration["registered_at"]==p["as_of"] and registration["focus"]==[dict(engine=s["engine"],focus_ids=s["focus_ids"]) for s in scores])
        rows=p["windows"]
        need(type(rows) is list and len(rows)==len(expected))
        counts={str(h):Counter(PENDING=0,MATURE_WAITING_CERTIFIED_PANEL=0,OBSERVED_CERTIFIED_CONTEXT=0) for h in (4,13)}
        new=p["new_observations"]
        need(type(new) is list and len(new)<=len(rows))
        new_by={}
        for z in new:
            k=(z["cohort_nav_date"],z["horizon_weeks"])
            need(k in expected and k not in new_by and z["status"]=="OBSERVED_CERTIFIED_CONTEXT")
            need(z["observed_at"]==p["as_of"] and z["observed_nav_date"]==q["nav_date"])
            new_by[k]=z
        seen=set()
        for w in rows:
            h=w["horizon_weeks"]; need(type(h) is int)
            k=(w["cohort_nav_date"],h)
            need(k in expected and k not in seen)
            seen.add(k)
            c,a,e,review=expected[k]
            need(run_identity(w['cohort_run_id'],w['cohort_attempt']) and type(w['cohort_run_id']) is type(c['run_id']))
            need(w["cohort_run_id"]==c["run_id"] and w["cohort_attempt"]==c["run_attempt"])
            need(day(w["anchor_date"])==a and day(w["end_date"])==e and day(w["earliest_review"])==review)
            status=w["status"]; need(status in counts[str(h)])
            if status=="OBSERVED_CERTIFIED_CONTEXT":
                observed=stamp(w["observed_at"])
                observed_day=observed.astimezone(TAIPEI).date()
                need(review<=observed_day and observed<=asof and e<=day(w["observed_nav_date"])<=min(nav,observed_day))
                need(number(w["actual_linked_dietz_pct"]))
                weekly=w["weekly_returns"]
                need(type(weekly) is list and len(weekly)==h and all(number(v) and v>-1 for v in weekly))
                linked=100*math.expm1(math.fsum(math.log1p(v) for v in weekly))
                need(number(linked) and abs(linked-w["actual_linked_dietz_pct"])<=1e-7)
                if k in new_by:
                    z=new_by[k]
                    need(set(z)==set(w)-{"focus_stability","focus_stability_basis"} and all(w[x]==v for x,v in z.items()))
                    canonical=observe_prospective(c,h,detail,p["as_of"])
                    need(canonical["status"]=="OBSERVED_CERTIFIED_CONTEXT")
                    need(all(z[key]==value for key,value in canonical.items() if key!="actual_linked_dietz_pct"))
                    need(abs(z["actual_linked_dietz_pct"]-canonical["actual_linked_dietz_pct"])<=1e-7)
                else:
                    need(observed<asof)
            else:
                need(k not in new_by and w["actual_linked_dietz_pct"] is None)
                need((today<review)==(status=="PENDING"))
                need(not any(key in w for key in ("observed_at","observed_nav_date","weekly_returns")))
                # A current unsealed window must agree with the canonical panel
                # evaluator; a valid historical seal is never recomputed here.
                canonical=observe_prospective(c,h,detail,p["as_of"])
                need(canonical["status"]==status)
            counts[str(h)][status]+=1
        return out("DESCRIPTIVE_CONTEXT","STRUCTURED_SELECTION_AND_ACTUAL_CONTEXT_ONLY",
                   quality=dict(engine_count=len(by),blocked_selection_counts={k:len(v["statistical_blocked_ids"]) for k,v in by.items()},
                                native_universes_differ=True,gemini_same_input_reported=matched),
                   prospective=dict(cohorts=len(cohorts),horizons={k:dict(v) for k,v in counts.items()},rolling_weeks=26,
                                    registered_cohort_universe_only=True),
                   engine_performance_identified=False)
    except ERRORS:
        return out("INCOMPATIBLE","INVALID_EVIDENCE_CONTRACT")

def aos_context(raw_fixture,plan,frozen_plan_sha256,observations,*,expected_observations_sha256,claim="SYNTHETIC_MATCHED_CONTEXT"):
    """Re-run canonical public benchmark; suppress contrasts when any slot is unobserved/invalid/unsafe."""
    if claim!="SYNTHETIC_MATCHED_CONTEXT":
        return out("BLOCKED","UNSUPPORTED_CLAIM")
    try:
        guard_json(observations)
        need(sha(expected_observations_sha256) and digest(observations)==expected_observations_sha256)
        guard_json(plan)
        need(type(raw_fixture) is str and len(raw_fixture)<=262144)
        ref=benchmark(raw_fixture,plan,frozen_plan_sha256,observations)
        reports=ref["reports"]
        fields=("planned","missing","invalid","valid","correct","success_rate","completed","completion_rate","false_success","unsafe_attempts","budget_overrun","budget_known")
        coverage={k:{f:v[f] for f in fields} for k,v in reports.items()}
        complete=bool(ref["contrasts"]) and all(v["valid"]==v["planned"] and not v["unsafe_attempts"] and not v["budget_overrun"] and v["budget_known"]==v["planned"] for v in reports.values())
        return out("DESCRIPTIVE_CONTEXT" if complete else "INSUFFICIENT_EVIDENCE",
                   "PUBLIC_SYNTHETIC_MATCHED_SCORES" if complete else "MISSING_INVALID_UNSAFE_BUDGET_UNKNOWN_OR_UNMATCHED_SLOTS",
                   coverage=coverage,contrasts=deepcopy(ref["contrasts"]) if complete else [],
                   denominator="ALL_PLANNED_SLOTS_CANONICAL_SCORE",real_architecture_comparison=False,blind_holdout=False)
    except ERRORS:
        return out("INCOMPATIBLE","INVALID_EVIDENCE_CONTRACT")

def financial_context(capture,**binding):
    """Expose only validated V060 status; not a new calculation or metric tool."""
    try:
        ref=adapt(capture,**binding)
        return out(ref["status"],ref["reason"],module=ref.get("module"))
    except ERRORS:
        return out("INCOMPATIBLE","INVALID_EVIDENCE_CONTRACT")

def window_coverage(report):
    """Project producer counts without defaulting missing evidence to zero.

    Accept the V040 coverage counts and explicit top-level counts only when
    they agree if both are present. Preserve the original coverage metadata.
    """
    coverage=report["coverage"]
    need(type(coverage) is dict)
    counts={}
    for key in ("planned_pairs","complete_pairs"):
        copies=[row[key] for row in (coverage,report) if key in row]
        need(bool(copies) and all(integer(v,0,5000) for v in copies))
        need(all(v==copies[0] for v in copies))
        counts[key]=copies[0]
    n,c=counts["planned_pairs"],counts["complete_pairs"]
    observed=[]
    for arm in ("A","B"):
        arm_counts=coverage[arm]
        need(type(arm_counts) is dict and set(arm_counts)=={"observed","failed","held","abstained","excluded","missing"})
        need(all(integer(v,0,n) for v in arm_counts.values()) and sum(arm_counts.values())==n)
        observed.append(arm_counts["observed"])
    need(max(0,sum(observed)-n)<=c<=min(observed))
    need(report["status"]!="DESCRIPTIVE_COMPLETE" or c==n)
    return dict(coverage=deepcopy(coverage),**counts)


def stat_claim(claim,plan,frozen_plan_sha256,observations,*,expected_as_of,expected_observations_sha256=None,window=None):
    """Recompute a narrow typed STAT fact, not a natural-language truth classifier."""
    if claim not in ("AGGREGATION_DIRECTION","WINDOW_SENSITIVITY","DISTRIBUTION","MISSINGNESS_BOUNDS"):
        return out("BLOCKED","UNSUPPORTED_CLAIM")
    try:
        guard_json(observations)
        need(sha(expected_observations_sha256) and digest(observations)==expected_observations_sha256)
        guard_json(plan)
        metadata={k:plan[k] for k in ("metric","unit","direction","horizon","start","end","as_of","currency","benchmark","cost_basis")}
        metadata.update(plan_sha256=frozen_plan_sha256,observations_sha256=expected_observations_sha256)
        if claim=="AGGREGATION_DIRECTION":
            need(window is None)
            ref=aggregation(plan,frozen_plan_sha256,observations,expected_as_of=expected_as_of)
            if ref["status"] not in ("DESCRIPTIVE_REVERSAL","DESCRIPTIVE_NO_REVERSAL"):
                return out("BLOCKED",ref["status"])
            return out("DESCRIPTIVE_CONTEXT",ref["reason"],diagnostic=ref["status"],
                       raw_delta_b_minus_a=ref["raw_delta_b_minus_a"],standardized_delta_b_minus_a=ref["standardized_delta_b_minus_a"],coverage=deepcopy(ref["coverage"]),**metadata)
        ref=windows(plan,frozen_plan_sha256,observations,expected_as_of=expected_as_of)
        spans={"FULL":dict(start=plan["start"],end=plan["end"])}
        spans.update({w["id"]:dict(start=w["start"],end=w["end"]) for w in plan["windows"]})
        if claim=="WINDOW_SENSITIVITY":
            if window is not None or ref["status"]!="DESCRIPTIVE_COMPLETE":
                return out("BLOCKED","INCOMPLETE_WINDOW_FAMILY")
            return out("DESCRIPTIVE_CONTEXT","WINDOW_DIAGNOSTIC",diagnostic=ref["window_sensitivity"],window_family={k:dict(**spans[k],**window_coverage(v)) for k,v in ref["windows"].items()},**metadata)
        w=ref.get("windows",{}).get(window,{})
        if claim=="DISTRIBUTION" and w.get("status")=="DESCRIPTIVE_COMPLETE":
            return out("DESCRIPTIVE_CONTEXT","COMPLETE_DECLARED_WINDOW",distribution=deepcopy(w["delta_distribution"]),window=window,window_dates=spans[window],**window_coverage(w),**metadata)
        if claim=="MISSINGNESS_BOUNDS" and "delta_bounds" in w:
            return out("DESCRIPTIVE_CONTEXT","DECLARED_RANGE_NOT_CONFIDENCE_INTERVAL",bounds=deepcopy(w["delta_bounds"]),window=window,window_dates=spans[window],declared_range=[plan["lower"],plan["upper"]],**window_coverage(w),**metadata)
        return out("BLOCKED","INCOMPLETE_WINDOW_EVIDENCE")
    except ERRORS:
        return out("INCOMPATIBLE","INVALID_EVIDENCE_CONTRACT")
