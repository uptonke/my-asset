"""Opt-in independent verifier executor; does not publish or unlock by timeout."""
import json
import os
import re
from perf_publication_iam_v113 import restricted_call, verify_terminal_v113

def valid_claim(value):
    return (isinstance(value,dict) and set(value)=={"run_id","attempt","head_sha"}
            and type(value["run_id"]) is int and 0<value["run_id"]<=2**63-1
            and type(value["attempt"]) is int and 0<value["attempt"]<=2**31-1
            and isinstance(value["head_sha"],str) and re.fullmatch(r"[0-9a-f]{40}",value["head_sha"]) is not None)

def decode_pending(row):
    if not isinstance(row,tuple) or len(row)!=1:raise RuntimeError("PERF_PENDING_SHAPE")
    value=row[0]
    if value is not None and not valid_claim(value):raise RuntimeError("PERF_PENDING_SHAPE")
    return value

def discover_pending(env):
    return restricted_call(env,"verifier","SELECT public.perf_pending_verification_v115()",(),decode=decode_pending)

def run_pending(env,token,*,event_claim=None,discover=discover_pending,verify=verify_terminal_v113):
    flag=env.get("PERF_VERIFIER_EXECUTOR_V115","false")
    if flag=="false":return "DISABLED"
    if flag!="true" or env.get("GITHUB_ACTIONS")!="true" or env.get("GITHUB_REF")!="refs/heads/main" or env.get("GITHUB_REPOSITORY")!="uptonke/my-asset":
        raise RuntimeError("PERF_VERIFIER_CONTEXT")
    if not token or env.get("PERF_WRITER_DSN_V113") or not env.get("PERF_VERIFIER_DSN_V113") or not env.get("PERF_DB_CA_FILE_V113"):
        raise RuntimeError("PERF_VERIFIER_CONFIG")
    if event_claim is not None and not valid_claim(event_claim):raise RuntimeError("PERF_VERIFIER_EVENT")
    claim=discover(env)
    if claim is None:return "NO_PENDING"
    if not valid_claim(claim):raise RuntimeError("PERF_PENDING_SHAPE")
    if event_claim is not None and event_claim!=claim:return "NO_MATCH"
    if verify(env,claim,token,approved=True) is not True:raise RuntimeError("PERF_VERIFIER_UNCONFIRMED")
    return "VERIFIED"

def main():
    env=os.environ
    if env.get("PERF_VERIFIER_EXECUTOR_V115","false")=="false":
        print("PERF_V115_DISABLED");return
    if env.get("GITHUB_EVENT_NAME")=="workflow_run":
        with open(env["GITHUB_EVENT_PATH"],encoding="utf-8") as f:event=json.load(f)
        run=event["workflow_run"]
        if run.get("head_branch")!="main" or run.get("head_repository",{}).get("full_name")!="uptonke/my-asset":
            raise RuntimeError("PERF_VERIFIER_EVENT_REPOSITORY")
        claim={"run_id":run["id"],"attempt":run["run_attempt"],"head_sha":run["head_sha"]}
    elif env.get("GITHUB_EVENT_NAME")=="workflow_dispatch":
        claim=None
    else:raise RuntimeError("PERF_VERIFIER_EVENT")
    print("PERF_V115_"+run_pending(env,env.get("GITHUB_TOKEN",""),event_claim=claim),flush=True)

if __name__=="__main__":
    try:main()
    except Exception:
        # Never print connection strings, report contents, or request/response payloads.
        raise SystemExit("PERF_V115_VERIFIER_UNCONFIRMED") from None
