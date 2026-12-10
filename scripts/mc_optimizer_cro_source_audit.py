"""Manual read-only live CRO optimizer source audit; no report or health writes."""
import os
import sys
from cro_policy_mc_binding_v1869 import private_mc_detail
from mc_optimizer_governance import shadow_evidence
from mc_optimizer_research import VERSION
from agent_research_telemetry_v1861 import health_payload

def main():
    if not os.getenv("SUPABASE_SECRET_KEY") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"):
        os.environ["SUPABASE_SECRET_KEY"]=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    import update_stock_meta as q
    try:
        row=q.fetch_portfolio_row(q.connect_supabase())
        parent,detail=private_mc_detail(row)
        o=parent.get("mc_optimizer_research") or {}
        if o.get("version")!=VERSION:raise ValueError("VERSION_MISMATCH")
        # Uses report NAV cutoff; this is not a live trade-anchor freshness test.
        nav=parent["nav_as_of"]
        v=shadow_evidence(parent,detail,nav)
        safe=health_payload({"nav_date":nav,"verified_contiguous_weeks":0,"coverage":{},
                             "policy_mc_candidates":{"MC_ALLOC_SHADOW":v}},"SKIPPED_OUTSIDE_WINDOW")["policy_mc_candidates"]["MC_ALLOC_SHADOW"]
        if (safe.get("status")!="RESEARCH_ONLY" or safe.get("input_sha256")!=o.get("input_sha256")
            or safe.get("result_sha256")!=v.get("result_sha256")
            or set(safe)-{"status","reason","input_sha256","result_sha256","sample_weeks"}):
            raise ValueError("TELEMETRY_CONTRACT")
        print("MC_ALLOC_CRO_SOURCE_AUDIT PASS",VERSION,nav,"sample_weeks",safe.get("sample_weeks"))
        print("MC_ALLOC_CRO_SOURCE_AUDIT_SCOPE REPORT_NAV_INPUT_PARITY_ONLY_NO_WRITES")
    except Exception:
        print("MC_ALLOC_CRO_SOURCE_AUDIT BLOCKED")
        return 1
    return 0

if __name__=="__main__":sys.exit(main())
