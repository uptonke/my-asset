"""Read-only GitHub terminal witness for a separately authorized recovery executor.

No CLI, scheduled caller, credential provisioning or automatic unlock.
The restricted database client must be supplied by the independently provisioned observer.
"""
from datetime import datetime, timezone
import re
from perf_publisher_coordination_v103 import fetch_run

WORKFLOW_PATHS=frozenset({
    ".github/workflows/update-private-performance-attribution.yml",
    ".github/workflows/update-all-private-research.yml",
    ".github/workflows/update-financial-econometrics.yml",
    ".github/workflows/update-monte-carlo-research.yml",
    ".github/workflows/update-mc-optimizer-research.yml",
    ".github/workflows/research-performance-diagnostics.yml",
    ".github/workflows/capture-private-nav.yml",
    ".github/workflows/weekly_macro_update.yml.yml",
    ".github/workflows/update_holdings.yml.yml",
})
OUTCOMES=frozenset({"success","failure","cancelled","timed_out","skipped","neutral","stale","action_required","startup_failure"})

def terminal_witness(claim, token, read_run=fetch_run, *, now=None):
    if not isinstance(claim,dict) or set(claim)!={"run_id","attempt","head_sha"}:
        raise ValueError("PERF_RECOVERY_CLAIM")
    run_id,attempt,head=claim["run_id"],claim["attempt"],claim["head_sha"]
    if type(run_id) is not int or not 0<run_id<=2**63-1 or type(attempt) is not int or not 0<attempt<=2**31-1 or not isinstance(head,str) or not re.fullmatch(r"[0-9a-f]{40}",head) or not isinstance(token,str) or not token.strip():
        raise ValueError("PERF_RECOVERY_IDENTITY")
    observed=read_run(token,run_id)
    if not isinstance(observed,dict) or type(observed.get("id")) is not int or observed["id"]!=run_id or type(observed.get("run_attempt")) is not int or observed["run_attempt"]!=attempt or observed.get("head_sha")!=head or observed.get("head_branch")!="main" or str(observed.get("path","")).split("@")[0] not in WORKFLOW_PATHS or observed.get("event") not in ("workflow_dispatch","schedule","push") or observed.get("status")!="completed" or observed.get("conclusion") not in OUTCOMES:
        raise RuntimeError("PERF_RECOVERY_TERMINAL_UNCONFIRMED")
    try:
        stamp=observed["updated_at"]
        if not isinstance(stamp,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z",stamp):
            raise ValueError()
        ended=datetime.fromisoformat(stamp.replace("Z","+00:00"))
    except (ValueError,KeyError,TypeError):
        raise RuntimeError("PERF_RECOVERY_TIMESTAMP") from None
    current=now or datetime.now(timezone.utc)
    if (ended-current).total_seconds()>5:
        raise RuntimeError("PERF_RECOVERY_FUTURE")
    return {"p_run":run_id,"p_attempt":attempt,"p_head":head,"p_terminal":observed["conclusion"],"p_terminal_at":stamp}

def recover_explicitly(claim, token, restricted_client, *, approved, read_run=fetch_run, now=None):
    if approved is not True:
        raise RuntimeError("PERF_RECOVERY_NOT_APPROVED")
    args=terminal_witness(claim,token,read_run,now=now)
    # No retry, no fallback to service role, no public log or receipt.
    res=restricted_client.rpc("perf_recover_publisher_v103",args).execute()
    if res.data is not True:
        raise RuntimeError("PERF_RECOVERY_UNCONFIRMED")
    return True

def fetch_attempt(token,run,attempt):
    """Read the exact historical attempt, never a newer rerun."""
    import requests
    url=f"https://api.github.com/repos/uptonke/my-asset/actions/runs/{run}/attempts/{attempt}"
    res=requests.get(url,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2026-03-10"},timeout=15,allow_redirects=False)
    if res.status_code!=200:
        raise RuntimeError("PERF_RECOVERY_ATTEMPT_UNCONFIRMED")
    return res.json()

def recover_v110(claim, token, restricted_client, *, approved, read_attempt=fetch_attempt, now=None):
    """Explicit recovery with a pre-provisioned observer; no legacy fallback."""
    if approved is not True:
        raise RuntimeError("PERF_RECOVERY_NOT_APPROVED")
    args=terminal_witness(claim,token,lambda t,r:read_attempt(t,r,claim["attempt"]),now=now)
    res=restricted_client.rpc("perf_recover_publisher_v110",args).execute()
    if res.data is not True:
        raise RuntimeError("PERF_RECOVERY_UNCONFIRMED")
    return True
