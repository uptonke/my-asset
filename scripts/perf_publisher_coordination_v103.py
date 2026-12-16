"""Opt-in shared publisher claim adapter. No default activation."""
import re
from contextlib import contextmanager

def identity(env, checked_head):
    if env.get("GITHUB_ACTIONS") != "true" or env.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("PERF_COORDINATION_CONTEXT")
    head=env.get("GITHUB_SHA","")
    if not re.fullmatch(r"[0-9a-f]{40}",head) or head != checked_head:
        raise ValueError("PERF_COORDINATION_HEAD")
    result={"p_head":head}
    for source,target,limit in (("GITHUB_RUN_ID","p_run",2**63-1),("GITHUB_RUN_ATTEMPT","p_attempt",2**31-1)):
        raw=env.get(source,"")
        if not re.fullmatch(r"[1-9][0-9]{0,18}",raw) or int(raw)>limit:
            raise ValueError("PERF_COORDINATION_ID")
        result[target]=int(raw)
    return result

@contextmanager
def publisher_claim(env, connect, checked_head):
    flag=env.get("PERF_PUBLISHER_COORDINATION_V103","false")
    if flag=="false":
        yield
        return
    if flag!="true":
        raise ValueError("PERF_COORDINATION_FLAG")
    if env.get("PUB_V135_ENABLED")!="true":
        raise ValueError("PERF_COORDINATION_REQUIRES_SEAL")
    args=identity(env,checked_head())
    client=connect()
    def transition(action):
        response=client.rpc("perf_publisher_transition_v103",{"p_action":action,**args}).execute()
        if response.data is not True:
            raise RuntimeError("PERF_COORDINATION_"+action.upper()+"_UNCONFIRMED")
    transition("claim")
    # A failed or interrupted publisher retains the claim. Do not release on
    # exception, retry ambiguous RPCs, or infer termination from elapsed time.
    yield
    transition("release")

def bind_report(env, report):
    if env.get("PERF_PUBLISHER_COORDINATION_V103","false")!="true":
        return
    args=identity(env,report.get("commit_sha"))
    if env.get("PERF_CONTROL_REQUEST",""):
        raise RuntimeError("PERF_CONTROLLER_DISABLED")
    report["perf_publication_v103"]={"run_id":args["p_run"],"attempt":args["p_attempt"],"head_sha":args["p_head"],"request_id":None}

def record_verified_publication(env,client,summary):
    if env.get("PERF_PUBLISHER_COORDINATION_V103","false")!="true":
        return
    args=identity(env,summary.get("commit_sha"))
    binding={"run_id":args["p_run"],"attempt":args["p_attempt"],"head_sha":args["p_head"],"request_id":None}
    if summary.get("perf_publication_v103")!=binding or env.get("PERF_CONTROL_REQUEST",""):
        raise RuntimeError("PERF_RECEIPT_IDENTITY")
    manifest=summary["financial_econometrics"]
    report=summary["report_id"]
    source=summary["production_diagnostics"]["source_fingerprint"]
    detail=manifest["detail_sha256"]
    if manifest["report_id"]!=report or not all(isinstance(x,str) and re.fullmatch(r"[0-9a-f]{64}",x) for x in (source,detail)):
        raise RuntimeError("PERF_RECEIPT_MANIFEST")
    if not isinstance(report,str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",report):
        raise RuntimeError("PERF_RECEIPT_REPORT")
    res=client.rpc("perf_record_publication_v103",{**args,"p_request":None,"p_report":report,"p_source":source,"p_detail":detail}).execute()
    if res.data is not True:
        raise RuntimeError("PERF_RECEIPT_UNCONFIRMED")
