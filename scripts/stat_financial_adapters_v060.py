"""Offline, read-only diagnostic adapters for captured canonical producer reports.

No retrieval, publication, metric recalculation, pooling or admission authority.
"""
from collections import Counter
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
import re

METHODS=("buy_hold","strategic_rebalance","minimum_variance","risk_budget")
PERF_FIELDS=("net_return_pct","max_drawdown_pct","annualized_vol_pct")
OPT_FIELDS=("net_cumulative","annualized_vol","sharpe_zero_cash","max_drawdown_weekly","total_turnover","cost_initial_nav")
OPT_FAMILY=frozenset((s,p) for s in ("MIN_VARIANCE","ROBUST_MINIMAX_VARIANCE") for p in ("ADAPTIVE",0.,.01,.05,.20))
MC_MODELS=frozenset(("NORMAL_SAMPLE","NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS","GARCH_NORMAL","GARCH_T","FHS_EWMA_BLOCK","GARCH_CONSTRAINED_NORMAL","GARCH_CONSTRAINED_T","GARCH_IGARCH_NORMAL"))
ECON_STATUSES=("PENDING","MISSING_SIGNAL_FINAL","MISSING_OUTCOME_FINAL","INSUFFICIENT_COMMON_ASSETS_FINAL","OBSERVED_PROXY")
BASE=dict(version="STAT_V060",research_only=True,source_authenticated=False,
          pooling_permission=False,inference_permission=False,causal_attribution=False,
          promotion_authorized=False,execution_permission=False,cross_basis_comparison_permission=False)

class Invalid(ValueError):
    pass

def need(condition):
    if not condition:
        raise Invalid("INVALID_CAPTURE_OR_CONTRACT")

def guard_json(value):
    """Bound JSON work before canonical serialization. Conservative encoded-size estimate."""
    stack=[(value,0)]
    nodes=0; budget=0
    while stack:
        v,depth=stack.pop()
        nodes+=1
        need(nodes<=300000 and depth<=24)
        t=type(v)
        if t is str:
            need(len(v)<=65536)
            budget+=12*len(v)+2  # upper bound on ASCII escaping, including surrogate pairs
        elif t is dict:
            need(len(v)<=20000 and nodes+len(stack)+2*len(v)<=300000)
            budget+=2+2*len(v)
            for k,x in v.items():
                need(type(k) is str)
                stack.append((k,depth+1)); stack.append((x,depth+1))
        elif t is list:
            need(len(v)<=20000 and nodes+len(stack)+len(v)<=300000)
            budget+=2+len(v)
            stack.extend((x,depth+1) for x in v)
        elif t is int:
            need(v.bit_length()<=256)
            budget+=80
        elif t is float:
            need(math.isfinite(v))
            budget+=32
        else:
            need(v is None or t is bool)
            budget+=5
        need(budget<=32*1024*1024)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()).hexdigest()

def sha(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}",value) is not None

def day(s):
    need(type(s) is str)
    d=date.fromisoformat(s)
    need(d.isoformat()==s)
    return d

def stamp(s):
    need(type(s) is str)
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    need(t.tzinfo is not None and t.utcoffset() is not None)
    return t.astimezone(timezone.utc)

def integer(n,minimum=0,maximum=1000000):
    return type(n) is int and minimum<=n<=maximum

def number(x):
    return type(x) in (int,float) and math.isfinite(x)

def family(values):
    need(type(values) in (list,tuple) and 0<len(values)<=100 and all(type(x) is str and x for x in values))
    need(len(set(values))==len(values))
    return set(values)

def fields(row,names):
    need(type(row) is dict and set(row)==set(names))
    need(all(v is None or number(v) for v in row.values()))
    return all(v is not None for v in row.values())

def result(complete,context,reason="PRODUCER_CONTEXT_ONLY"):
    return dict(status="DESCRIPTIVE_CONTEXT" if complete else "INSUFFICIENT_EVIDENCE",
                reason=reason if complete else "INCOMPLETE_OR_UNAVAILABLE_PRODUCER_EVIDENCE",context=context)

def perf(p,asof,expected,expected_initial_weights_sha256=None):
    wanted=family(expected)
    need(len(wanted)>=2)
    need(p["status"] in ("RESEARCH_ONLY","PARTIAL_RESEARCH_ONLY","UNAVAILABLE","INSUFFICIENT_SAMPLE"))
    branches=p["branches"]
    need(type(branches) is dict and set(branches)<=wanted)
    if set(branches)!=wanted or p["status"] in ("UNAVAILABLE","INSUFFICIENT_SAMPLE"):
        return result(False,{"expected_branches":len(wanted),"reported_branches":len(branches)})
    n=p["evaluation_weeks"]
    start,end=day(p["start"]),day(p["end"])
    need(integer(n,1) and end<=asof and (end-start).days==7*n)
    weights=p["initial_weights"]
    need(type(weights) is dict and bool(weights) and all(type(k) is str and k and number(v) and 0<=v<=1 for k,v in weights.items()))
    need(math.isclose(math.fsum(weights.values()),1.,rel_tol=0,abs_tol=1e-7))
    if expected_initial_weights_sha256 is not None:
        need(sha(expected_initial_weights_sha256) and digest(weights)==expected_initial_weights_sha256)
    rows=p["comparison"]
    need(type(rows) is dict and set(rows)==wanted)
    complete=p["status"]=="RESEARCH_ONLY"
    coverage={}
    for k,b in branches.items():
        weeks,planned,excluded=b["evaluation_weeks"],b["planned_weeks"],b["excluded_after_common_weeks"]
        need(integer(weeks,n) and integer(excluded) and excluded==weeks-n)
        need(planned is None or integer(planned,weeks))
        need(day(b["start"])==start and day(b["end"])<=asof and (day(b["end"])-start).days==7*weeks)
        complete=complete and b["status"]=="RESEARCH_ONLY" and planned==weeks==n and not b.get("stop_reason")
        coverage[k]=dict(completed=weeks,planned=planned,excluded_after_common=excluded)
        need(type(rows[k]) is dict and set(rows[k])==set(METHODS))
        for v in rows[k].values():
            valid=fields(v,PERF_FIELDS)
            need(v["net_return_pct"] is None or v["net_return_pct"]>=-100)
            need(v["annualized_vol_pct"] is None or v["annualized_vol_pct"]>=0)
            need(v["max_drawdown_pct"] is None or -100<=v["max_drawdown_pct"]<=0)
            complete=complete and valid
    return result(complete,dict(start=p["start"],end=p["end"],common_weeks=n,coverage=coverage,
                  unit="PERCENT",comparison=deepcopy(rows),basis="PRODUCER_MATCHED_PREFIX_NOT_FULL_PERIOD",
                  initial_weights_sha256=digest(weights),initial_weights_binding="CALLER_DIGEST_MATCH" if expected_initial_weights_sha256 is not None else "NOT_INDEPENDENTLY_BOUND",currency="NOT_ATTESTED_BY_MATCHED_SUMMARY",cost_basis="NOT_ATTESTED_BY_MATCHED_SUMMARY",hold_coverage="UNKNOWN",comparison_basis_status="UNVERIFIED_PRODUCER_CONTEXT_ONLY"))

def mc(p,asof,expected):
    wanted=family(expected)
    need(wanted<=MC_MODELS and p["version"]=="MC 2.4")
    need(p["status"] in ("RESEARCH_ONLY","PARTIAL_RESEARCH") and p["execution_permission"] is False and p["trade_signal_enabled"] is False)
    need(sha(p["input_sha256"]) and day(p["as_of"])==asof)
    need(p["basis"]=="TWD_SIMPLE_INPUT_LOG_ASSET_PATH_WEEKLY_CONSTANT_WEIGHT_ZERO_CASH_RETURN")
    n,minimum,weeks,h=p["simulation_count"],p["minimum_weeks"],p["sample_weeks"],p["horizon_weeks"]
    need(integer(n,1000,100000) and integer(h,1,52) and type(minimum) is int and minimum in (52,104) and integer(weeks,minimum))
    if minimum==52:
        need(wanted<={"NORMAL_SAMPLE","NORMAL_SHRINK","STUDENT_T_SHRINK","JUMP_STRESS"})
    rows=p["models"]
    need(type(rows) is dict and set(rows)<=wanted)
    complete=set(rows)==wanted and p["status"]=="RESEARCH_ONLY"
    selected={}
    for k,v in rows.items():
        need(type(v) is dict and v["status"] in ("RESEARCH_ONLY","UNAVAILABLE"))
        if v["status"]=="UNAVAILABLE":
            complete=False
            selected[k]={"status":"UNAVAILABLE"}
            continue
        tail=v["tail"]
        need(type(tail) is dict and set(tail)=={"0.95","0.975","0.99"})
        for level,q in tail.items():
            need(fields(q,("var_loss","es_loss","expected_tail_count")))
            need(math.isclose(q["expected_tail_count"],n*(1-float(level)),rel_tol=1e-12,abs_tol=1e-9))
            # Positive simulated wealth bounds losses above by one; permit numerical roundoff only.
            need(q["var_loss"]<=1+1e-12 and q["es_loss"]<=1+1e-12)
            # Inverted-CDF VaR and fractional upper-tail ES share the same ordered loss sample.
            need(q['es_loss']>=q['var_loss']-1e-12*max(1,abs(q['var_loss']),abs(q['es_loss'])))
        for field in ('var_loss','es_loss'):
            seq=[tail[level][field] for level in ('0.95','0.975','0.99')]
            need(all(b>=a-1e-12*max(1,abs(a),abs(b)) for a,b in zip(seq,seq[1:])))
        for key,ks in (("terminal_return_quantiles",("0.05","0.5","0.95")),("max_drawdown_quantiles",("0.5","0.95","0.99"))):
            q=v[key]
            need(fields(q,ks))
            seq=[q[x] for x in ks]
            need(seq==sorted(seq))
            need(all(-1<=x for x in seq) if key=="terminal_return_quantiles" else all(0<=x<=1 for x in seq))
        need(number(v["loss_probability"]) and 0<=v["loss_probability"]<=1)
        selected[k]={x:deepcopy(v[x]) for x in ("status","tail","terminal_return_quantiles","max_drawdown_quantiles","loss_probability")}
    return result(complete,dict(sample_weeks=weeks,minimum_weeks=minimum,horizon_weeks=h,simulation_count=n,
                  expected_models=len(wanted),reported_models=len(rows),unit="FRACTION",
                  models=selected,basis=p["basis"],tail_count_is_expected_mass=True))

def opt(p,asof):
    need(p["version"]=="MC OPT 2.0.10b.4" and p["research_only"] is True and p["execution_permission"] is False)
    need(p["status"] in ("DESCRIPTIVE_ONLY","PARTIAL_RESEARCH","INSUFFICIENT_SAMPLE"))
    n=p["common_weeks"]
    need(integer(n))
    if n:
        start,end=day(p["start"]),day(p["end"])
        need(end<=asof and (end-start).days==7*(n-1))
    else:
        need(p["start"] is None and p["end"] is None)
    rows=p["rows"]
    need(type(rows) is list and len(rows)<=len(OPT_FAMILY))
    seen=set()
    complete=n>=26 and p["status"]=="DESCRIPTIVE_ONLY"
    selected=[]
    for v in rows:
        need(type(v) is dict and type(v["strategy"]) is str and (type(v["penalty"]) is str or number(v["penalty"])))
        k=(v["strategy"],v["penalty"])
        need(k in OPT_FAMILY and k not in seen)
        seen.add(k)
        m=v["metrics"]
        if m is not None:
            fields(m,OPT_FIELDS)
            need(m["net_cumulative"] is None or m["net_cumulative"]>=-1)
            need(m["max_drawdown_weekly"] is None or 0<=m["max_drawdown_weekly"]<=1)
            need(all(m[x] is None or m[x]>=0 for x in ("annualized_vol","total_turnover","cost_initial_nav")))
            # Undefined Sharpe is valid context, not zero and not a comparison.
            complete=complete and all(m[x] is not None for x in OPT_FIELDS if x!="sharpe_zero_cash")
        else:
            complete=False
        complete=complete and v["failure"] is None
        selected.append(dict(strategy=k[0],penalty=k[1],failure=None if v["failure"] is None else "REPORTED_FAILURE",metrics=deepcopy(m)))
    return result(complete and seen==OPT_FAMILY,dict(common_weeks=n,start=p["start"],end=p["end"],
                  expected_rows=len(OPT_FAMILY),reported_rows=len(rows),rows=selected,
                  unit="FRACTION_EXCEPT_DIMENSIONLESS_SHARPE",basis="MATCHED_NET_OF_PRODUCER_COSTS"))

def econ(p,asof,available,protocol):
    need(p["version"]=="ECON_1.7.13.1-1.7.13.7" and p["inference_permission"] is False and p["formal_confirmation"] is False and sha(protocol))
    need(p["status"] in ("BLOCKED","READINESS_DIAGNOSTIC"))
    if p["forward"] is None:
        need(p["status"]=="BLOCKED")
        return result(False,{"forward_available":False})
    f=p["forward"]
    need(p["status"]=="READINESS_DIAGNOSTIC" and f["inference_permission"] is False)
    reg=f["registration"]
    need(reg["protocol_sha256"]==protocol)
    spec=reg["spec"]
    need(type(spec) is dict and sha(spec["freeze_sha256"]) and sha(spec["implementation_sha256"]))
    # Exact ASCII-only spec mirrors the immutable V1713 producer contract.
    expected_spec={"protocol":"ECON_PANEL_FORWARD_48_V1","start":"2026-12-19","signal_weeks":48,"followup_weeks":12,
                   "models":["ZERO","TRAIN_MEAN","POOLED_OLS","ENTITY_FE","FAMA_MACBETH"],"horizons":[1,4,12],
                   "baseline":"TRAIN_MEAN","loss":"MSE","min_assets":10,"missing_policy":"NO_BACKFILL_NO_FAVORABLE_SUBSET",
                   "freeze_sha256":spec["freeze_sha256"],"implementation_sha256":spec["implementation_sha256"],
                   "research_only":True,"inference_permission":False}
    need(digest(spec)==digest(expected_spec)==protocol)
    trials=f["trial_definitions"]
    need(type(trials) is list and len(trials)==15)
    seen=set(); parameters={}
    for trial in trials:
        need(type(trial) is dict and set(trial)=={"trial_id","specification"})
        ident=trial["specification"]
        need(type(ident) is dict and set(ident)=={"protocol_sha256","model","horizon","parameter_sha256"})
        model,h=ident["model"],ident["horizon"]
        need(model in expected_spec["models"] and type(h) is int and h in (1,4,12))
        need(ident["protocol_sha256"]==protocol and sha(ident["parameter_sha256"]) and trial["trial_id"]==digest(ident))
        need((model,h) not in seen)
        seen.add((model,h))
        need(parameters.setdefault(model,ident["parameter_sha256"])==ident["parameter_sha256"])
    t=stamp(f["as_of"])
    taipei=timezone(timedelta(hours=8))
    registered=stamp(reg["registered_at"])
    need(registered<datetime(2026,12,19,tzinfo=taipei) and registered<=t)
    need(t<=available and t.astimezone(taipei).date()==asof)
    hs=f["horizons"]
    need(type(hs) is list and len(hs)==3 and {x["horizon"] for x in hs}=={1,4,12})
    first=date(2026,12,19)
    archive=f["weeks"]
    need(type(archive) is list and len(archive)==60 and type(f["scheduled_archive_weeks"]) is int and f["scheduled_archive_weeks"]==60)
    archive_status={}
    from datetime import time
    for i,w in enumerate(archive):
        d=first+timedelta(weeks=i)
        boundary=datetime.combine(d,time(23,59,59),taipei)
        deadline=boundary+timedelta(days=1)
        need(day(w["origin"])==d and w["phase"]==("SIGNAL" if i<48 else "FOLLOWUP"))
        state=w["status"]
        if state=="ARCHIVED":
            recorded=stamp(w["recorded_at"])
            need(sha(w["source_payload_sha256"]) and registered<recorded<=t and boundary<=recorded<deadline and d<=asof)
        else:
            need(state==("MISSING_FINAL" if t>=deadline else "PENDING"))
            need(w["source_payload_sha256"] is None and w["recorded_at"] is None)
        archive_status[d]=state
    summaries=[]
    complete=True
    for h in hs:
        n=h["horizon"]
        need(type(n) is int and type(h["scheduled"]) is int and h["scheduled"]==48)
        rows=h["origins"]
        need(type(rows) is list and len(rows)==48)
        counts=Counter()
        for i,row in enumerate(rows):
            origin=first+timedelta(weeks=i)
            target=origin+timedelta(weeks=n)
            need(day(row["origin"])==origin and day(row["target"])==target)
            status=row["status"]
            need(type(status) is str and status in ECON_STATUSES)
            counts[status]+=1
            needed=[archive_status[origin+timedelta(weeks=j)] for j in range(n+1)]
            expected=("MISSING_SIGNAL_FINAL" if needed[0]=="MISSING_FINAL" else
                      "MISSING_OUTCOME_FINAL" if "MISSING_FINAL" in needed[1:] else
                      "PENDING" if any(x!="ARCHIVED" for x in needed) else None)
            need(status==expected if expected else status in ("OBSERVED_PROXY","INSUFFICIENT_COMMON_ASSETS_FINAL"))
            if status=="OBSERVED_PROXY":
                loss=row["losses"]
                need(target<=asof and integer(row["asset_count"],10) and type(loss) is list and len(loss)==5 and all(number(x) and x>=0 for x in loss))
            else:
                need(row["losses"] is None and type(row["asset_count"]) is int and row["asset_count"]==0)
        need(type(h["counts"]) is dict and all(integer(x,1,48) for x in h["counts"].values()) and h["counts"]==dict(counts))
        complete=complete and counts["OBSERVED_PROXY"]==48
        summaries.append(dict(horizon=n,scheduled=48,counts=dict(counts)))
    need(type(f["complete_loss_family"]) is bool and f["complete_loss_family"]==complete)
    need(type(f["full_followup_elapsed"]) is bool)
    need(f["admission"] in ("BLOCKED_MISSING_MATURE_EVIDENCE","DATA_COMPLETE_RESEARCH_ONLY","COLLECTING"))
    # Coverage context, not independent registry/archival verification.
    elapsed=t>=datetime.combine(first+timedelta(weeks=59),time(23,59,59),taipei)+timedelta(days=1)
    need(f["full_followup_elapsed"]==elapsed)
    failed="MISSING_FINAL" in archive_status.values() or any(any(k.endswith("_FINAL") for k in h["counts"]) for h in summaries)
    expected_admission=("BLOCKED_MISSING_MATURE_EVIDENCE" if failed else "DATA_COMPLETE_RESEARCH_ONLY" if complete and elapsed and all(x=="ARCHIVED" for x in archive_status.values()) else "COLLECTING")
    need(f["admission"]==expected_admission)
    complete=expected_admission=="DATA_COMPLETE_RESEARCH_ONLY"
    return result(complete,dict(forward_available=True,admission=f["admission"],horizons=summaries,
                  independent_trial_count=None,historical_search_complete=False))

def adapt(capture,*,expected_sha256,decision_at,max_age_days,expected_family=None,expected_protocol_sha256=None,expected_initial_weights_sha256=None):
    """Validate caller-bound captured JSON. Output remains private in-memory context."""
    try:
        need(type(capture) is dict and set(capture)=={"module","as_of","available_at","payload"})
        module=capture["module"]
        need(type(module) is str and module in ("PERF","MC","OPT","ECON"))
        guard_json(capture)
        need(sha(expected_sha256) and digest(capture)==expected_sha256)
        asof,available,decision=day(capture["as_of"]),stamp(capture["available_at"]),stamp(decision_at)
        need(integer(max_age_days,1,366) and asof<=available.astimezone(timezone(timedelta(hours=8))).date() and available<=decision)
        if (decision.astimezone(timezone(timedelta(hours=8))).date()-asof).days>max_age_days:
            return dict(BASE,module=module,status="INSUFFICIENT_EVIDENCE",reason="STALE_CAPTURE")
        p=capture["payload"]
        need(type(p) is dict)
        if module=="PERF": out=perf(p,asof,expected_family,expected_initial_weights_sha256)
        elif module=="MC": out=mc(p,asof,expected_family)
        elif module=="OPT": out=opt(p,asof)
        else: out=econ(p,asof,available,expected_protocol_sha256)
        return dict(BASE,module=module,capture_sha256=expected_sha256,as_of=capture["as_of"],**out)
    except (Invalid,ValueError,TypeError,KeyError,OverflowError,AttributeError,RecursionError):
        return dict(BASE,status="INCOMPATIBLE",reason="INVALID_CAPTURE_OR_CONTRACT")
