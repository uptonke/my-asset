"""Read-only actual-data acceptance: CRO source parity and v209 risk replay."""
import math
import os
import sys
from cro_policy_mc_binding_v1869 import private_mc_detail
from mc_optimizer_governance import shadow_evidence
from mc_optimizer_research import VERSION
from agent_research_telemetry_v1861 import sanitize_policy_mc_candidates

def verify_cro(parent,detail):
    o=parent.get("mc_optimizer_research") or {}
    if o.get("version")!=VERSION:raise ValueError("VERSION_MISMATCH")
    nav=parent["nav_as_of"]
    v=shadow_evidence(parent,detail,nav)
    safe=sanitize_policy_mc_candidates({"MC_ALLOC_SHADOW":v}).get("MC_ALLOC_SHADOW",{})
    if (safe.get("status")!="RESEARCH_ONLY" or safe.get("input_sha256")!=o.get("input_sha256")
        or safe.get("result_sha256")!=v.get("result_sha256")
        or safe.get("sample_weeks")!=o.get("training_weeks")
        or set(safe)!={"status","reason","input_sha256","result_sha256","sample_weeks"}):
        raise ValueError("TELEMETRY_CONTRACT")
    return safe

def same(a,b):
    if isinstance(a,dict) and isinstance(b,dict):
        return set(a)==set(b) and all(same(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):
        return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if type(a) in (int,float) and type(b) in (int,float):
        return math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-12)
    return type(a)==type(b) and a==b

def verify_matching(parent,detail):
    from monte_carlo_history import select_history
    from monte_carlo_acceptance import panel_inputs
    from mc_optimizer_risk_match import historical, VERSION as MATCH_VERSION
    from build_performance_attribution import clean_json
    o=parent["mc_optimizer_research"];published=o.get("risk_matched_v209") or {}
    if published.get("version")!=MATCH_VERSION:raise ValueError("MATCH_VERSION")
    if published.get("status")!="DESCRIPTIVE_ONLY" or published.get("failed_events")!=0 or not published.get("eligible_events"):
        raise ValueError("MATCH_EVENT_FAILURE_OR_NO_SAMPLE")
    selected,_=select_history(parent,detail,panel_inputs)
    if selected is None:raise ValueError("HISTORY_UNAVAILABLE")
    _,(dates,r,w,_,_,_)=selected
    replay=clean_json(historical(list(dates),r,w,o["walkforward"]))
    if not same(replay,published):raise ValueError("MATCH_REPLAY_MISMATCH")
    counts={"eligible":0,"matched":0,"unmatched":0,"incomplete":0}
    for l in replay["lanes"]:
        for g in l["groups"]:
            for v in g["models"].values():
                if v["planned"]!=v["eligible"]+v["incomplete"] or v["eligible"]!=v["matched"]+v["unmatched"]+v["failed"]:
                    raise ValueError("MATCH_COUNT_MISMATCH")
                for e in v["events"]:
                    if e["status"]=="MATCHED" and (abs(e["relative_risk_gap"])>.01+1e-12 or e["turnover"]>.10+1e-12 or abs(e["fee"]-.005*e["turnover"])>1e-12):
                        raise ValueError("MATCH_CONSTRAINT_MISMATCH")
                for k in counts:counts[k]+=v[k]
    if counts["eligible"]!=published["eligible_events"]:raise ValueError("MATCH_TOTAL_MISMATCH")
    return counts

def main():
    if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    stage="FETCH_PARENT"
    try:
        client=q.connect_supabase()
        row=q.fetch_portfolio_row(client)
        stage="PRIVATE_DETAIL"
        parent,detail=private_mc_detail(row)
    except Exception:
        print("MC_ALLOC_CRO_SOURCE_AUDIT BLOCKED",stage)
        return 1
    return audit_loaded(client,parent,detail)


def audit_loaded(client,parent,detail):
    """Run all existing read-only audit lanes on an already verified source."""
    failed=False
    try:
        safe=verify_cro(parent,detail)
        print("MC_ALLOC_CRO_SOURCE_AUDIT PASS",VERSION,parent["nav_as_of"],"sample_weeks",safe["sample_weeks"])
        print("MC_ALLOC_CRO_SOURCE_AUDIT_SCOPE REPORT_NAV_INPUT_PARITY_ONLY_NO_WRITES")
    except Exception:
        print("MC_ALLOC_CRO_SOURCE_AUDIT BLOCKED SOURCE_OR_TELEMETRY_CONTRACT")
        failed=True
    try:
        counts=verify_matching(parent,detail)
        print("MC_ALLOC_RISK_MATCH_REPLAY PASS",VERSION,*(k+"="+str(v) for k,v in counts.items()))
    except Exception as exc:
        allowed={"MATCH_VERSION","MATCH_EVENT_FAILURE_OR_NO_SAMPLE","HISTORY_UNAVAILABLE","MATCH_REPLAY_MISMATCH","MATCH_COUNT_MISMATCH","MATCH_CONSTRAINT_MISMATCH","MATCH_TOTAL_MISMATCH"}
        reason=str(exc) if isinstance(exc,ValueError) and str(exc) in allowed else "MATCH_REPLAY_UNAVAILABLE"
        print("MC_ALLOC_RISK_MATCH_REPLAY BLOCKED",reason)
        failed=True
    try:
        from mc_optimizer_cro_candidates_v211 import verify, CRO_KEY
        v=verify(parent,detail,parent["nav_as_of"])
        safe=sanitize_policy_mc_candidates({CRO_KEY:v}).get(CRO_KEY,{})
        if (safe.get("status")!="RESEARCH_ONLY" or len(v["comparison"])!=9 or "comparison" in safe or safe.get("result_sha256")!=v["result_sha256"]):
            raise ValueError("PENALTY_TELEMETRY_CONTRACT")
        print("MC_ALLOC_PENALTY_CANDIDATE_REPLAY PASS","rows=9","sample_weeks",v["sample_weeks"],"RESEARCH_ONLY_NO_WRITES")
        # Only the private candidate report enters the JS process via stdin.
        # The runner emits fixed status labels, never holdings or witness inputs.
        import json, subprocess
        from pathlib import Path
        o=parent["mc_optimizer_research"]
        projection={"nav_as_of":parent["nav_as_of"],"mc_optimizer_research":{
            k:o[k] for k in ("as_of","assets","input_sha256","source_binding","candidate_evidence_v211")}}
        script=Path(__file__).with_name("mc_opt_browser_audit_v216.mjs")
        check=subprocess.run(["node",str(script)],input=json.dumps(projection,allow_nan=False),
            text=True,capture_output=True,timeout=60)
        if check.returncode or check.stdout.strip()!="MC_OPT_BROWSER_SAMPLED_PARITY PASS paths=216 full_monte_carlo=false promotion=BLOCKED":
            print("MC_OPT_BROWSER_SAMPLED_PARITY BLOCKED NUMERICAL_OR_WITNESS_MISMATCH")
            failed=True
        else:print(check.stdout.strip())

    except Exception:
        print("MC_ALLOC_PENALTY_CANDIDATE_REPLAY BLOCKED SOURCE_OR_NUMERICAL_REPLAY")
        failed=True
    try:
        from mc_optimizer_prospective import read_records,settle
        from mc_optimizer_decision_v220 import digest,VERSION as DECISION_VERSION
        import pandas as pd
        prospective=parent.get("mc_optimizer_prospective") or {}
        if prospective.get("status")=="NOT_ENABLED":
            print("MC_OPT_V220_FORWARD_AUDIT NOT_ENABLED")
        else:
            published=prospective.get("decision_v220") or {}
            if published.get("version")!=DECISION_VERSION or published.get("status") not in ("INSUFFICIENT_MATURED_ORIGINS","DESCRIPTIVE_ONLY"):
                raise ValueError("V220_REPORT_UNAVAILABLE")
            latest=published["archive_latest"]
            records=[v for v in read_records(client) if latest is not None and v["origin"]<=latest]
            if digest(records)!=published["archive_sha256"]:raise ValueError("V220_ARCHIVE_HASH")
            replay=settle(records,pd.Timestamp(published["as_of"]))["decision_v220"]
            if not same(replay,published):raise ValueError("V220_SETTLEMENT_REPLAY")
            print("MC_OPT_V220_FORWARD_AUDIT PASS","registered",published["registered_origins"],
                  "matured",published["matured_origins"],"promotion=BLOCKED")
    except Exception:
        print("MC_OPT_V220_FORWARD_AUDIT BLOCKED ARCHIVE_OR_SETTLEMENT_MISMATCH")
        failed=True
    return int(failed)

if __name__=="__main__":sys.exit(main())
