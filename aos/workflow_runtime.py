"""V032/V034 deterministic bounded synthetic DAG runtime.

Only V022 fixed local replay is invoked. No external scheduler, live provider,
network, data retrieval, financial ledger mutation or promotion.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json

from .answer_ledger import AnswerLedger, VERSION as LEDGER_VERSION
from .dynamic_plan import validate_plan
from .provider_contract import VERSION as PROVIDER_VERSION
from .quant_tool_registry import offline_definitions
from .safe_function_calling import (ContractError, SafeDispatcher, require, digest,
                                    resources, check_resources, uint, validate_output)

VERSION = "AOS_WORKFLOW_RUNTIME_V032_034"
SUCCESS = ("SUCCEEDED", "CACHED")
FAILURE = ("FAILED", "PARTIAL", "UNAVAILABLE", "SKIPPED_DEPENDENCY")
TERMINAL = ("COMPLETE", "INCOMPLETE", "CANCELLED", "INTERRUPTED")


def _signature(step):
    # Ordering/renaming metric IDs cannot bypass repeated-attempt protection.
    args = {**step["arguments"], "metric_ids": sorted(step["arguments"]["metric_ids"])}
    return digest([step["tool"], args])


def _execute_step(step, revision, plan_id, context, policy):
    """Internal fixture envelope, not an actual provider receipt or inference."""
    call = {"id": f"r{revision}-{step['id']}", "name": step["tool"],
            "arguments": step["arguments"]}
    request = {"contract": PROVIDER_VERSION, "request_id": f"fixture-{plan_id}-{call['id']}",
               "model": {"provider": "gemini", "id": "synthetic-runtime", "version": None},
               "messages": [{"role": "user", "content": "Synthetic replay only"}],
               "output_schema": None, "tools": offline_definitions((step["tool"],)),
               "max_output_tokens": 1}
    response = {"contract": PROVIDER_VERSION, "request_id": request["request_id"],
                "requested_model": request["model"], "served_model": None,
                "status": "TOOL_CALLS", "output": None, "tool_calls": [call],
                "usage": dict.fromkeys(("input_tokens","output_tokens","reasoning_tokens",
                                         "cached_input_tokens","total_tokens")),
                "cost": {"basis": "UNKNOWN","usd_micros": None,"reference": None},
                "latency_ms": None,"error": None}
    try:
        out = SafeDispatcher(context, policy).dispatch(request, response,
                      expected_request_sha256=digest(request))["results"][0]
        result = out["result"]
        if result is None:
            return {"status": "FAILED", "result": None, "receipt": out["receipt"],
                    "reason": "REPLAY_BLOCKED"}
        status = {"CANDIDATE_ONLY":"SUCCEEDED", "PARTIAL":"PARTIAL",
                  "NO_CANDIDATE":"UNAVAILABLE"}[result["status"]]
        return {"status":status, "result":result, "receipt":out["receipt"],
                "reason":None if status=="SUCCEEDED" else "EVIDENCE_INCOMPLETE"}
    except Exception:
        # Unexpected worker exceptions are never copied into receipts/logs.
        return {"status":"FAILED","result":None,"receipt":None,"reason":"WORKER_FAILURE"}


def _pending():
    return {"status":"PENDING","result":None,"receipt":None,"reason":None}


def _current(state):
    return state["revisions"][-1]


def _status(state):
    if state["interrupted"]:
        return "INTERRUPTED"
    if state["claim"] is not None:
        return "IN_FLIGHT"
    if state["cancelled"]:
        return "CANCELLED"
    vals = [v["status"] for v in _current(state)["steps"].values()]
    if "PENDING" in vals:
        return "RUNNING"
    return "COMPLETE" if all(v in SUCCESS for v in vals) else "INCOMPLETE"


class WorkflowRuntime:
    """Caller supplies original trusted context/policy/plan on every open.

    Create in an isolated private temporary directory. No automatic reclaim.
    The caller can record the last checkpoint hash externally to detect
    rollback; the local chain alone does not authenticate history.
    """
    def __init__(self, path, raw_plan, *, context, policy, required_evidence,
                 max_parallel=1, max_revisions=0, create=False,
                 expected_checkpoint_sha256=None):
        require(type(max_parallel) is int and 1 <= max_parallel <= 4
                and uint(max_revisions, 2), "RUNTIME_LIMIT")
        self.context, self.policy = context, policy
        self.required = required_evidence
        self.parallel, self.max_revisions = max_parallel, max_revisions
        initial = validate_plan(raw_plan, context=context, policy=policy,
                                required_evidence=required_evidence)
        self.initial_admission_sha256 = initial["admission_sha256"]
        self.binding = digest([VERSION, LEDGER_VERSION, self.initial_admission_sha256,
                               max_parallel, max_revisions])
        self.ledger = AnswerLedger(path, create=create)
        with self.ledger.transaction() as db:
            state, head, count, total = self.ledger.read(db)
            if create:
                require(state is None and expected_checkpoint_sha256 is None, "RUNTIME_CREATE")
                state = {"ledger_version":LEDGER_VERSION, "runtime_version":VERSION,
                         "binding":self.binding,"used":resources([],context),"attempted":[],
                         "claim":None,"cancelled":False,"interrupted":False,
                         "revisions":[self._revision(initial)]}
                self.ledger.append(db,state,head,count,total)
            else:
                self._verify(state)
                require(expected_checkpoint_sha256 is None or expected_checkpoint_sha256==head,
                        "RUNTIME_CHECKPOINT_MISMATCH")

    @staticmethod
    def _revision(admission):
        return {"admission_sha256":admission["admission_sha256"],
                "plan":admission["plan"],"order":admission["order"],
                "steps":{s["id"]:_pending() for s in admission["plan"]["steps"]}}

    def _verify(self,state):
        require(type(state) is dict and state.get("binding")==self.binding
                and state.get("runtime_version")==VERSION, "RUNTIME_BINDING")
        require(1 <= len(state["revisions"]) <= 1+self.max_revisions, "RUNTIME_REVISIONS")
        require(state["revisions"][0]["admission_sha256"] == self.initial_admission_sha256,
                "RUNTIME_INITIAL_ADMISSION")
        check_resources(state["used"],self.policy)
        for revision in state["revisions"]:
            a=validate_plan(json.dumps(revision["plan"]),context=self.context,policy=self.policy,
                            required_evidence=self.required)
            require(a["admission_sha256"]==revision["admission_sha256"] and a["order"]==revision["order"],
                    "RUNTIME_ADMISSION_DRIFT")
            require(set(revision["steps"])=={s["id"] for s in a["plan"]["steps"]},"RUNTIME_STEP_BINDING")
        # Verify successful stored projections again before reuse. Canonical
        # eligibility still depends on reviewed V021 worker, not a signature.
        for revision in state["revisions"]:
            for s in revision["plan"]["steps"]:
                row=revision["steps"][s["id"]]
                if row["status"] in SUCCESS:
                    r=validate_output(row["result"],s["tool"],s["arguments"],self.context)
                    require(r["status"]=="CANDIDATE_ONLY" and row["receipt"]["result_sha256"]==digest(r),
                            "RUNTIME_CACHE_BINDING")

    def _read(self,db):
        state, head, count, total=self.ledger.read(db)
        self._verify(state)
        return state,head,count,total

    @staticmethod
    def _view(state,head):
        current=_current(state)
        status=_status(state)
        return {"version":VERSION,"mode":"SYNTHETIC_ONLY","status":status,
                "revision":len(state["revisions"])-1,"checkpoint_sha256":head,
                "admission_sha256":current["admission_sha256"],"steps":deepcopy(current["steps"]),
                "order":list(current["order"]),"resources_reserved":dict(state["used"]),
                "claim":deepcopy(state["claim"]),"completion_satisfied":status=="COMPLETE",
                "abstain":status in ("INCOMPLETE","CANCELLED","INTERRUPTED"),
                "source_verified":False,"provider_permission":False,"execution_permission":False,
                "ledger_write_permission":False,"model_promotion_enabled":False}

    def snapshot(self):
        with self.ledger.transaction() as db:
            s,h,_,_=self._read(db)
            return self._view(s,h)

    def history(self):
        with self.ledger.transaction() as db:
            s,_,_,_=self._read(db)
            return deepcopy(s["revisions"])

    def advance(self):
        """Atomic wave claim, then bounded local parallel work, then checkpoint.

        No second caller can claim while a wave is in flight. Cancellation
        prevents later waves; a fixed worker may finish its current timeout.
        A process interruption leaves the reserved claim in flight.
        """
        with self.ledger.transaction() as db:
            s,h,n,total=self._read(db)
            if _status(s)!="RUNNING":
                return self._view(s,h)
            current=_current(s)
            by_id={step["id"]:step for step in current["plan"]["steps"]}
            steps=current["steps"]
            changed=False
            for sid in current["order"]:
                if steps[sid]["status"]=="PENDING" and any(
                    steps[d]["status"] in FAILURE for d in by_id[sid]["depends_on"]):
                    steps[sid]={**_pending(),"status":"SKIPPED_DEPENDENCY","reason":"DEPENDENCY_FAILED"}
                    changed=True
            ready=[by_id[sid] for sid in current["order"] if steps[sid]["status"]=="PENDING"
                   and all(steps[d]["status"] in SUCCESS for d in by_id[sid]["depends_on"])][:self.parallel]
            if not ready:
                require(_status(s)=="INCOMPLETE","RUNTIME_NO_READY")
                if changed:
                    h=self.ledger.append(db,s,h,n,total)
                return self._view(s,h)
            keys=[_signature(step) for step in ready]
            require(len(set(keys))==len(keys) and not set(keys)&set(s["attempted"]),
                    "RUNTIME_REPEAT_ATTEMPT")
            delta=resources(ready,self.context)
            used={k:s["used"][k]+v for k,v in delta.items()}
            check_resources(used,self.policy)
            s["used"]=used
            s["attempted"].extend(keys)
            rev=len(s["revisions"])-1
            claim={"id":digest([h,rev,[x["id"] for x in ready]]),
                   "revision":rev,"step_ids":[x["id"] for x in ready]}
            s["claim"]=claim
            for step in ready:
                steps[step["id"]]["status"]="CLAIMED"
            self.ledger.append(db,s,h,n,total)
            plan_id=current["plan"]["plan_id"]
        # Claim is committed BEFORE workers start. Result order follows claim,
        # not completion order. No automatic retry after crash or timeout.
        with ThreadPoolExecutor(max_workers=self.parallel) as pool:
            futures=[pool.submit(_execute_step,x,rev,plan_id,self.context,self.policy) for x in ready]
            results=[f.result() for f in futures]
        with self.ledger.transaction() as db:
            s,h,n,total=self._read(db)
            require(s["claim"]==claim,"RUNTIME_CLAIM_LOST")
            for step,out in zip(ready,results):
                _current(s)["steps"][step["id"]]=out
            s["claim"]=None
            h=self.ledger.append(db,s,h,n,total)
            return self._view(s,h)

    def run(self):
        """Synchronous bounded execution. In-flight concurrent claim is returned."""
        for _ in range(33):
            out=self.advance()
            if out["status"]!="RUNNING":
                return out
        raise ContractError("RUNTIME_LOOP_LIMIT")

    def cancel(self):
        with self.ledger.transaction() as db:
            s,h,n,total=self._read(db)
            if _status(s) not in TERMINAL and not s["cancelled"]:
                s["cancelled"]=True
                h=self.ledger.append(db,s,h,n,total)
            return self._view(s,h)

    def abandon_interrupted_claim(self, *, expected_claim_id):
        """Explicit caller reconciliation; never reclaim or refund unknown work.

        Caller must independently establish that worker has stopped. A late
        completion cannot overwrite this terminal checkpoint.
        """
        with self.ledger.transaction() as db:
            s,h,n,total=self._read(db)
            require(s["claim"] is not None and s["claim"]["id"]==expected_claim_id,
                    "RUNTIME_CLAIM_MISMATCH")
            for sid in s["claim"]["step_ids"]:
                _current(s)["steps"][sid]={**_pending(),"status":"UNKNOWN","reason":"INTERRUPTED_CLAIM"}
            s["claim"]=None
            s["interrupted"]=True
            h=self.ledger.append(db,s,h,n,total)
            return self._view(s,h)

    def replan(self, raw_plan):
        """Caller-supplied alternative only; no LLM, no retries of attempted work.

        Preserve original mandatory evidence and context. Cache only identical
        previously successful step definitions, including dependencies and IDs.
        Rejected or failed prior revisions remain archived.
        """
        a=validate_plan(raw_plan,context=self.context,policy=self.policy,
                        required_evidence=self.required)
        with self.ledger.transaction() as db:
            s,h,n,total=self._read(db)
            require(_status(s)=="INCOMPLETE" and len(s["revisions"])<=self.max_revisions,
                    "REPLAN_NOT_ALLOWED")
            revision=self._revision(a)
            old=_current(s)
            old_defs={x["id"]:x for x in old["plan"]["steps"]}
            new_steps=revision["plan"]["steps"]
            new_keys={_signature(x) for x in new_steps}
            require(all(new_keys!={_signature(x) for x in r["plan"]["steps"]}
                        for r in s["revisions"]), "REPLAN_LOOP")
            carried=set()
            by_id={x["id"]:x for x in new_steps}
            for sid in revision["order"]:
                x=by_id[sid]
                if (x==old_defs.get(sid) and old["steps"][sid]["status"] in SUCCESS
                        and all(d in carried for d in x["depends_on"])):
                    cached=deepcopy(old["steps"][sid])
                    cached["status"]="CACHED"
                    revision["steps"][sid]=cached
                    carried.add(sid)
            new=[x for x in new_steps if x["id"] not in carried]
            require(bool(new) and not {_signature(x) for x in new}&set(s["attempted"]),
                    "REPLAN_REPEAT_ATTEMPT")
            delta=resources(new,self.context)
            check_resources({k:s["used"][k]+v for k,v in delta.items()},self.policy)
            s["revisions"].append(revision)
            h=self.ledger.append(db,s,h,n,total)
            return self._view(s,h)
