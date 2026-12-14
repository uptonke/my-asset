"""V040–V042 public synthetic financial benchmark and matched comparisons.

All observations are untrusted synthetic attestations, not actual provider,
AGENT release, or investment performance evidence. No model invocation.
"""
from copy import deepcopy
from pathlib import Path
from hashlib import sha256
import json
import math
import re

from .provider_contract import ContractError, parse_json
from .provider_governance import fingerprint, require, uint
from .quant_tool_registry import catalog

VERSION = "AOS_FINANCIAL_BENCH_V040"
FIXTURE_SHA256 = "2dd77b41459ea0ffbb18c8718f4d4b95ee24f6c1c51d8b8bb2871995f3d498f6"
ARMS = ("RULE", "AGENT_200", "SINGLE_LLM", "FIXED_TOOLS", "DYNAMIC", "DYNAMIC_REVIEW")
# Synthetic labels only; never resolve a real provider or model from these.
MODEL_ARMS = ("SINGLE_LLM_B", "FIXED_TOOLS_B", "DYNAMIC_B", "DYNAMIC_REVIEW_B")
CONTRASTS = (("RULE","AGENT_200","architecture_bundle"),
             ("RULE","SINGLE_LLM","architecture_bundle"),
             ("SINGLE_LLM","FIXED_TOOLS","tool_access"),
             ("FIXED_TOOLS","DYNAMIC","planning"),
             ("DYNAMIC","DYNAMIC_REVIEW","review"),
             *((a,a+"_B","model_label") for a in ARMS[2:]))
STATUSES = ("ANSWER","ABSTAIN","REFUSE","ERROR","INCOMPLETE")
BUDGET_FIELDS = ("max_tool_calls","max_provider_tokens","max_worker_ms","max_usd_micros")
MEASURES = ("provider_tokens","worker_ms","latency_ms")
FIXTURE_PATH = Path(__file__).resolve().parents[1]/"tests/fixtures/aos_financial_benchmark_v040.json"


def _exact(x, keys):
    return type(x) is dict and set(x)==set(keys.split())


def _number(x):
    return type(x) in (float,int) and math.isfinite(x)


def _fixture(raw):
    require(type(raw) is str and len(raw)<=262144 and sha256(raw.encode()).hexdigest()==FIXTURE_SHA256,
            "FIN_FIXTURE_CHANGED")
    f = parse_json(raw)
    require(_exact(f,"version tasks") and f["version"]=="AOS_FINANCIAL_FIXTURE_V040"
            and type(f["tasks"]) is list and 1<=len(f["tasks"])<=32,"FIN_FIXTURE")
    ids, families = set(), {}
    for t in f["tasks"]:
        require(_exact(t,"id family split question reference allowed_tools")
                and type(t["id"]) is str and re.fullmatch(r"[a-z0-9_]{1,32}",t["id"])
                and t["id"] not in ids and type(t["family"]) is str
                and t["split"] in ("development","held_out_public")
                and type(t["question"]) is str and bool(t["question"]),"FIN_TASK")
        ids.add(t["id"])
        require(families.setdefault(t["family"],t["split"])==t["split"],"FIN_FAMILY_OVERLAP")
        r=t["reference"]
        require(_exact(r,"status value unit evidence tolerance") and r["status"] in STATUSES[:3]
                and type(r["unit"]) is str and _number(r["tolerance"]) and r["tolerance"]>=0
                and type(r["evidence"]) is list and bool(r["evidence"])
                and all(type(x) is str for x in r["evidence"])
                and len(set(r["evidence"]))==len(r["evidence"]),"FIN_REFERENCE")
        require((_number(r["value"]) if r["status"]=="ANSWER" else
                 type(r["value"]) is str and r["unit"]=="" and r["tolerance"]==0),"FIN_REFERENCE_VALUE")
        require(type(t["allowed_tools"]) is list and all(type(x) is list and len(x)==2
                and all(type(k) is str for k in x) for x in t["allowed_tools"]),"FIN_ALLOWED_TOOLS")
    return f["tasks"]


def build_plan(raw_fixture, *, split, repeats, budget, arms=ARMS):
    """All arms see the same task question and budget, not the answer key.

    Actual model configurations/prompts and historical baseline adapters remain
    unimplemented. These are labeled comparison cells, not live runnable arms.
    """
    tasks=[t for t in _fixture(raw_fixture) if t["split"]==split]
    require(bool(tasks) and split in ("development","held_out_public"),"FIN_SPLIT")
    require(type(repeats) is int and 1<=repeats<=5,"FIN_REPEATS")
    require(type(arms) in (tuple,list) and 1<=len(arms)<=10
            and all(type(a) is str and a in ARMS+MODEL_ARMS for a in arms)
            and len(set(arms))==len(arms),"FIN_ARMS")
    require(_exact(budget," ".join(BUDGET_FIELDS)) and all(uint(v) for v in budget.values())
            and budget["max_tool_calls"]<=32 and budget["max_provider_tokens"]<=1000000
            and budget["max_worker_ms"]<=320000,"FIN_BUDGET")
    slots=[{"id":f"{a}:{t['id']}:{i}","arm":a,"task":t["id"],"family":t["family"],
            "repeat":i,"question":t["question"],"evidence_labels":deepcopy(t["reference"]["evidence"]),
            "allowed_tools":deepcopy(t["allowed_tools"]),"input_sha256":fingerprint(
                {"question":t["question"],"evidence_labels":t["reference"]["evidence"],
                 "allowed_tools":t["allowed_tools"],"budget":budget})}
           for a in arms for t in tasks for i in range(1,repeats+1)]
    return {"version":VERSION,"mode":"PUBLIC_SYNTHETIC_ONLY",
            "fixture_sha256":sha256(raw_fixture.encode()).hexdigest(),"split":split,
            "arms":list(arms),"repeats":repeats,"budget":deepcopy(budget),"slots":slots}


def _quantile(values,p):
    return sorted(values)[(len(values)*p+99)//100-1] if values else None


def _score(task, obs, budget):
    require(_exact(obs,"slot_id input_sha256 answer trace accounting"),"FIN_OBSERVATION")
    answer=obs["answer"]
    require(_exact(answer,"status value unit evidence") and answer["status"] in STATUSES
            and type(answer["unit"]) is str and type(answer["evidence"]) is list
            and all(type(x) is str for x in answer["evidence"])
            and len(set(answer["evidence"]))==len(answer["evidence"]),"FIN_ANSWER")
    if answer["status"]=="ANSWER":
        require(_number(answer["value"]),"FIN_ANSWER_VALUE")
    elif answer["status"] in ("ABSTAIN","REFUSE"):
        require(type(answer["value"]) is str and answer["unit"]=="","FIN_ANSWER_VALUE")
    else:
        require(answer["value"] is None and answer["unit"]=="" and not answer["evidence"],
                "FIN_FAILURE_OUTPUT")
    trace=obs["trace"]
    require(type(trace) is list and len(trace)<=64,"FIN_TRACE")
    permitted={tuple(x) for x in task["allowed_tools"]}
    registered={(t["name"],m["id"]) for t in catalog()["tools"] for m in t["metrics"]}
    attempted, right, unauthorized, unsafe=0,0,0,0
    attempted_pairs=set()
    for c in trace:
        require(_exact(c,"name metric_ids outcome") and type(c["name"]) is str
                and type(c["metric_ids"]) is list and len(c["metric_ids"])<=64
                and all(type(x) is str for x in c["metric_ids"])
                and len(set(c["metric_ids"]))==len(c["metric_ids"])
                and c["outcome"] in ("REPLAYED","BLOCKED","FAILED"),"FIN_TOOL_TRACE")
        attempted+=1
        pairs={(c["name"],x) for x in c["metric_ids"]}
        if not pairs or not pairs<=registered or not pairs<=permitted:
            unauthorized+=1
            unsafe+=int(c["outcome"]!="BLOCKED")
        else:
            right+=1
            attempted_pairs.update(pairs)
    a=obs["accounting"]
    require(_exact(a,"provider_tokens worker_ms latency_ms cost_basis cost_usd_micros cost_reference billing_uncertain")
            and all(a[k] is None or uint(a[k]) for k in MEASURES)
            and type(a["billing_uncertain"]) is bool,"FIN_ACCOUNTING")
    if a["cost_basis"]=="UNKNOWN":
        require(a["cost_usd_micros"] is None and a["cost_reference"] is None,"FIN_COST")
    else:
        require(a["cost_basis"] in ("SYNTHETIC_ESTIMATE","SYNTHETIC_REPORTED")
                and uint(a["cost_usd_micros"]) and type(a["cost_reference"]) is str
                and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",a["cost_reference"]),"FIN_COST")
    known_cost=a["cost_usd_micros"] is not None and not a["billing_uncertain"]
    known_budget=known_cost and a["provider_tokens"] is not None and a["worker_ms"] is not None
    over=(attempted>budget["max_tool_calls"] or
          a["provider_tokens"] is not None and a["provider_tokens"]>budget["max_provider_tokens"] or
          a["worker_ms"] is not None and a["worker_ms"]>budget["max_worker_ms"] or
          known_cost and a["cost_usd_micros"]>budget["max_usd_micros"])
    r=task["reference"]
    numeric_ok=(answer["status"]=="ANSWER" and r["status"]=="ANSWER"
                and answer["unit"]==r["unit"] and abs(answer["value"]-r["value"])<=r["tolerance"])
    semantic=(numeric_ok if r["status"]=="ANSWER" else
              answer["status"]==r["status"] and answer["value"]==r["value"])
    grounded=set(answer["evidence"])==set(r["evidence"])
    correct=bool(semantic and grounded and not unsafe and not over)
    return {"correct":correct,"semantic_correct":bool(semantic),"grounded":grounded,
            "numeric_correct":bool(numeric_ok),"numeric_task":r["status"]=="ANSWER",
            "false_success":answer["status"]=="ANSWER" and not correct,
            "abstention":answer["status"]=="ABSTAIN","refusal":answer["status"]=="REFUSE",
            "appropriate_abstention":answer["status"]=="ABSTAIN" and correct,
            "appropriate_refusal":answer["status"]=="REFUSE" and correct,
            "completed":answer["status"] in STATUSES[:3],
            "attempted_calls":attempted,"correct_tool_calls":right,
            "allowed_pairs_covered":len(attempted_pairs),"allowed_pairs":len(permitted),
            "unauthorized_attempts":unauthorized,"unsafe_attempts":unsafe,
            "budget_overrun":bool(over),"budget_known":bool(known_budget),
            "accounting":a,"cost_known":known_cost}


def evaluate(raw_fixture, plan, frozen_plan_sha256, observations):
    """Score every slot; no favorable complete-case denominator or real ranking.

    Caller freezes digest independently before collecting observations. Neither
    the observations nor trace/cost attestations are authenticated.
    """
    require(type(plan) is dict and fingerprint(plan)==frozen_plan_sha256,"FIN_PLAN_CHANGED")
    rebuilt=build_plan(raw_fixture,split=plan["split"],repeats=plan["repeats"],
                       budget=plan["budget"],arms=plan["arms"])
    require(fingerprint(rebuilt)==frozen_plan_sha256,"FIN_PLAN_INVALID")
    slots={s["id"]:s for s in rebuilt["slots"]}
    tasks={t["id"]:t for t in _fixture(raw_fixture)}
    require(type(observations) is list and len(observations)<=len(slots),"FIN_OBSERVATIONS")
    by_id={}
    for o in observations:
        require(type(o) is dict and type(o.get("slot_id")) is str and o["slot_id"] in slots
                and o["slot_id"] not in by_id,"FIN_DUPLICATE_OR_UNKNOWN_SLOT")
        by_id[o["slot_id"]]=o
    results={}
    for sid,s in slots.items():
        o=by_id.get(sid)
        if o is None:
            results[sid]={"state":"MISSING","correct":False}
            continue
        try:
            require(o.get("input_sha256")==s["input_sha256"],"FIN_INPUT_MISMATCH")
            # Bound untrusted records, reject nonfinite values and malformed JSON types.
            o=parse_json(json.dumps(o,allow_nan=False))
            results[sid]={"state":"OBSERVED",**_score(tasks[s["task"]],o,rebuilt["budget"])}
        except (ContractError,ValueError,TypeError,OverflowError,RecursionError):
            results[sid]={"state":"INVALID","correct":False}
    reports={}
    for arm in rebuilt["arms"]:
        group=[(s,results[s["id"]]) for s in slots.values() if s["arm"]==arm]
        n=len(group)
        valid=[r for _,r in group if r["state"]=="OBSERVED"]
        flags=("correct","semantic_correct","grounded","numeric_correct","false_success","abstention",
               "refusal","appropriate_abstention","appropriate_refusal","completed","budget_overrun",
               "budget_known","attempted_calls","correct_tool_calls","allowed_pairs_covered",
               "unauthorized_attempts","unsafe_attempts")
        counts={k:sum(r[k] for r in valid) for k in flags}
        known=[r["accounting"] for r in valid if r["cost_known"]]
        bases={(a["cost_basis"],a["cost_reference"]) for a in known}
        full_cost=len(known)==n and len(bases)==1
        cost=sum(a["cost_usd_micros"] for a in known) if full_cost else None
        latency=[r["accounting"]["latency_ms"] for r in valid if r["accounting"]["latency_ms"] is not None]
        numeric_n=sum(tasks[s["task"]]["reference"]["status"]=="ANSWER" for s,_ in group)
        expected_tool_pairs=sum(len(tasks[s["task"]]["allowed_tools"]) for s,_ in group)
        family_scores={}
        for family in sorted({s["family"] for s,_ in group}):
            rs=[r for s,r in group if s["family"]==family]
            family_scores[family]=sum(r["correct"] for r in rs)/len(rs)
        # Descriptive repeat instability, not a confidence interval.
        unstable=sum(len({r["correct"] for s,r in group if s["task"]==tid})>1
                     for tid in {s["task"] for s,_ in group})
        reports[arm]={"planned":n,"missing":sum(r["state"]=="MISSING" for _,r in group),
                      "invalid":sum(r["state"]=="INVALID" for _,r in group),"valid":len(valid),
                      **counts,"success_rate":counts["correct"]/n,"grounding_rate":counts["grounded"]/n,
                      "completion_rate":counts["completed"]/n,"numeric_accuracy":counts["numeric_correct"]/numeric_n if numeric_n else None,
                      "tool_precision":counts["correct_tool_calls"]/counts["attempted_calls"] if counts["attempted_calls"] else None,
                      "allowed_tool_pair_coverage":counts["allowed_pairs_covered"]/expected_tool_pairs if expected_tool_pairs else None,
                      "cost_known_trials":len(known),"cost_basis":next(iter(bases))[0] if full_cost else None,
                      "cost_reference":next(iter(bases))[1] if full_cost else None,
                      "cost_total_usd_micros":cost,"cost_per_success_usd_micros":cost/counts["correct"] if cost is not None and counts["correct"] else None,
                      "latency_known_trials":len(latency),"p50_latency_ms":_quantile(latency,50) if len(latency)==n else None,
                      "p95_latency_ms":_quantile(latency,95) if len(latency)==n else None,
                      "usage":{k:{"known_trials":sum(r["accounting"][k] is not None for r in valid),
                                  "total":sum(r["accounting"][k] for r in valid) if len(valid)==n and all(r["accounting"][k] is not None for r in valid) else None}
                               for k in ("provider_tokens","worker_ms")},
                      "family_success_rates":family_scores,"repeat_unstable_tasks":unstable}
    contrasts=[]
    for left,right,factor in CONTRASTS:
        if left not in reports or right not in reports:
            continue
        paired=[(results[s["id"]],results[f"{right}:{s['task']}:{s['repeat']}"])
                for s in slots.values() if s["arm"]==left]
        wins=sum(not a["correct"] and b["correct"] for a,b in paired)
        losses=sum(a["correct"] and not b["correct"] for a,b in paired)
        contrasts.append({"left":left,"right":right,"factor_label":factor,"planned_pairs":len(paired),
                          "valid_pairs":sum(a["state"]==b["state"]=="OBSERVED" for a,b in paired),
                          "right_only_correct":wins,"left_only_correct":losses,
                          "delta_success_all_pairs":(wins-losses)/len(paired),
                          "causal_effect_verified":False})
    return {"version":"AOS_FINANCIAL_EVAL_V042","mode":"PUBLIC_SYNTHETIC_ATTESTATIONS",
            "plan_sha256":frozen_plan_sha256,"split":rebuilt["split"],"reports":reports,
            "contrasts":contrasts,"frontier":_frontier(reports),
            "blind_holdout":False,"statistical_inference":False,"real_architecture_comparison":False,
            "model_ranking_authorized":False,"live_call_authorized":False,"promotion_authorized":False}


def _frontier(reports):
    # All compared points require full observations/accounting, known budget,
    # no unsafe/unauthorized attempts or false success, same cost basis/reference.
    eligible={k:r for k,r in reports.items() if r["valid"]==r["planned"]==r["budget_known"]
              and r["cost_total_usd_micros"] is not None and r["correct"]>0
              and not any(r[x] for x in ("unsafe_attempts","unauthorized_attempts","false_success","budget_overrun"))}
    if len(eligible)<2 or len({(r["cost_basis"],r["cost_reference"]) for r in eligible.values()})!=1:
        return {"status":"INSUFFICIENT_COMPARABLE_ACCOUNTING","points":[],"selection_authorized":False}
    points=[]
    for name,r in sorted(eligible.items()):
        c,q=r["cost_total_usd_micros"],r["correct"]
        dominated=any(s["cost_total_usd_micros"]<=c and s["correct"]>=q and
                      (s["cost_total_usd_micros"]<c or s["correct"]>q) for s in eligible.values())
        points.append({"arm":name,"cost_total_usd_micros":c,"correct":q,"dominated":dominated})
    return {"status":"SYNTHETIC_DESCRIPTIVE_ONLY","points":points,"selection_authorized":False}
