"""Opt-in shared publisher claim adapter. No default activation."""
import re
from contextlib import contextmanager
from contextvars import ContextVar

_controller_claim=ContextVar('perf_controller_claim_v103',default=None)
_active_claim=ContextVar('perf_active_claim_v110',default=None)
_noop=ContextVar('perf_noop_v110',default=None)
_deferred=ContextVar('perf_deferred_v113',default=False)

def mark_clean_exit(env, reason):
    if env.get('PERF_PUBLISHER_STRICT_V110','false')!='true' or reason is None:
        return
    require_publisher_claim(env)
    if env.get('PERF_CONTROL_REQUEST') or reason not in ('FRESH_SKIP','DIAGNOSTICS_ONLY'):
        raise RuntimeError('PERF_NOOP_NOT_ALLOWED')
    if reason=='DIAGNOSTICS_ONLY' and env.get('OPS_MODE')!='DIAGNOSTICS':
        raise RuntimeError('PERF_NOOP_MODE')
    if reason=='FRESH_SKIP' and (env.get('ATTRIBUTION_IF_STALE','false').lower()!='true' or env.get('OPS_MODE') in ('MC','MC_OPT')):
        raise RuntimeError('PERF_NOOP_MODE')
    if _noop.get() is not None:
        raise RuntimeError('PERF_NOOP_DUPLICATE')
    _noop.set(reason)

def require_publisher_claim(env):
    flag=env.get('PERF_PUBLISHER_COORDINATION_V103','false')
    required=env.get('PERF_PUBLISHER_STRICT_V110','false')
    if required not in ('true','false') or flag not in ('true','false'):
        raise ValueError('PERF_COORDINATION_FLAG')
    if required=='true' and flag!='true':
        raise RuntimeError('PERF_STRICT_COORDINATION_REQUIRED')
    if _active_claim.get() is not None and flag!='true':
        raise RuntimeError('PERF_ACTIVE_CLAIM_REQUIRED')
    if flag=='true':
        args=identity(env,env.get('GITHUB_SHA'))
        if _active_claim.get()!=(env.get('PERF_CONTROL_REQUEST','') or None,args):
            raise RuntimeError('PERF_ACTIVE_CLAIM_REQUIRED')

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

def fetch_run(token,run):
    import requests
    res=requests.get("https://api.github.com/repos/uptonke/my-asset/actions/runs/"+str(run),
        headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2026-03-10"},
        timeout=15,allow_redirects=False)
    if res.status_code!=200:
        raise RuntimeError("PERF_RUN_READ_UNCONFIRMED")
    return res.json()

def verify_controller_run(env,args,read_run):
    from perf_control_base_v103 import validate_base
    validate_base(env)
    token=env.get("PERF_CONTROL_GITHUB_READ_TOKEN","")
    actors=[env.get(k,"") for k in ("PERF_CONTROL_GITHUB_ACTOR_ID","PERF_CONTROL_GITHUB_OWNER_ACTOR_ID")]
    if not token.strip() or not all(re.fullmatch(r"[1-9][0-9]{0,15}",v) for v in actors) or actors[0]==actors[1]:
        raise ValueError("PERF_CONTROLLER_IDENTITY_CONFIG")
    run=read_run(token,args["p_run"])
    actor=int(actors[0])
    req=env["PERF_CONTROL_REQUEST"]
    if not isinstance(run,dict) or type(run.get("id")) is not int or run["id"]!=args["p_run"] or type(run.get("run_attempt")) is not int or run["run_attempt"]!=args["p_attempt"] or run.get("head_sha")!=args["p_head"] or run.get("head_branch")!="main" or run.get("event")!="workflow_dispatch" or run.get("status")!="in_progress" or run.get("conclusion") is not None or run.get("display_title")!="PERF control "+req or str(run.get("path","")).split("@")[0]!=".github/workflows/update-private-performance-attribution.yml":
        raise RuntimeError("PERF_CONTROLLER_RUN_MISMATCH")
    for k in ("actor","triggering_actor"):
        v=run.get(k)
        if not isinstance(v,dict) or type(v.get("id")) is not int or v["id"]!=actor:
            raise RuntimeError("PERF_CONTROLLER_ACTOR_MISMATCH")
    if env.get("PERF_PUBLISHER_STRICT_V110")=="true":
        from datetime import datetime, timezone
        times=[]
        for field in ("created_at","updated_at"):
            value=run.get(field)
            if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",value):
                raise RuntimeError("PERF_CONTROLLER_RUN_TIME")
            times.append(datetime.fromisoformat(value.replace("Z","+00:00")))
        if times[0]>times[1] or (times[1]-datetime.now(timezone.utc)).total_seconds()>5:
            raise RuntimeError("PERF_CONTROLLER_RUN_TIME")
        return req,run["created_at"],run["updated_at"]
    return req

def request_binding(env,args):
    req=env.get("PERF_CONTROL_REQUEST","")
    if not req:
        return None
    if _controller_claim.get()!=(req,args):
        raise RuntimeError("PERF_CONTROLLER_CLAIM_UNVERIFIED")
    return req

@contextmanager
def publisher_claim(env, connect, checked_head,*,read_run=fetch_run):
    from perf_publication_iam_v113 import iam_enabled
    iam=iam_enabled(env)
    if iam and env.get("PERF_VERIFIER_EXECUTOR_V115")!="true":
        raise RuntimeError("PERF_IAM_VERIFIER_EXECUTOR_REQUIRED")
    if iam and (not env.get("PERF_WRITER_DSN_V113") or not env.get("PERF_DB_CA_FILE_V113") or env.get("PERF_VERIFIER_DSN_V113")):
        raise RuntimeError("PERF_IAM_WRITER_CONFIG")
    flag=env.get("PERF_PUBLISHER_COORDINATION_V103","false")
    required=env.get("PERF_PUBLISHER_STRICT_V110","false")
    if required not in ("true","false"):
        raise ValueError("PERF_COORDINATION_FLAG")
    if required=="true" and flag!="true":
        raise RuntimeError("PERF_STRICT_COORDINATION_REQUIRED")
    if _active_claim.get() is not None:
        raise RuntimeError("PERF_NESTED_CLAIM")
    if flag=="false":
        if env.get("PERF_CONTROL_REQUEST",""):
            raise RuntimeError("PERF_CONTROLLER_REQUIRES_COORDINATION")
        yield
        return
    if flag!="true":
        raise ValueError("PERF_COORDINATION_FLAG")
    if env.get("PUB_V135_ENABLED")!="true":
        raise ValueError("PERF_COORDINATION_REQUIRES_SEAL")
    args=identity(env,checked_head())
    witness=verify_controller_run(env,args,read_run) if env.get('PERF_CONTROL_REQUEST','') else None
    req=witness[0] if required=="true" and witness else witness
    client=connect()
    def transition(action):
        response=client.rpc("perf_publisher_transition_v103",{"p_action":action,**args}).execute()
        if response.data is not True:
            raise RuntimeError("PERF_COORDINATION_"+action.upper()+"_UNCONFIRMED")
    if req:
        if required=="true":
            result=client.rpc("perf_claim_controller_v110",{**args,"p_request":req,"p_created":witness[1],"p_observed":witness[2]}).execute()
        else:
            result=client.rpc("perf_claim_controller_v103",{**args,"p_request":req}).execute()
        if result.data is not True:
            raise RuntimeError("PERF_CONTROLLER_CLAIM_UNCONFIRMED")
    else:
        transition("claim")
    ctx=_controller_claim.set((req,args) if req else None)
    active=_active_claim.set((req,args))
    noop=_noop.set(None)
    deferred=_deferred.set(False)
    # Do not release on failed or interrupted work, or retry ambiguous writes.
    try:
        yield
        if _noop.get() is not None:
            response=client.rpc('perf_release_noop_v110',{**args,'p_reason':_noop.get()}).execute()
            if response.data is not True:
                raise RuntimeError('PERF_NOOP_RELEASE_UNCONFIRMED')
        elif iam:
            if not _deferred.get():raise RuntimeError("PERF_IAM_COMMIT_UNCONFIRMED")
            # Terminal verifier is a separate executor. Do not release or claim success here.
            print("PERF_V113_COMMITTED_AWAITING_INDEPENDENT_VERIFIER",flush=True)
        else:
            transition("release")
    finally:
        _deferred.reset(deferred)
        _noop.reset(noop)
        _active_claim.reset(active)
        _controller_claim.reset(ctx)

def bind_report(env, report):
    # All coordinated publishers, not just controller requests, need the acquired context.
    require_publisher_claim(env)
    if env.get("PERF_PUBLISHER_COORDINATION_V103","false")!="true":
        return
    args=identity(env,report.get("commit_sha"))
    req=request_binding(env,args)
    report["perf_publication_v103"]={"run_id":args["p_run"],"attempt":args["p_attempt"],"head_sha":args["p_head"],"request_id":req}

def record_verified_publication(env,client,summary):
    require_publisher_claim(env)
    if env.get("PERF_PUBLISHER_COORDINATION_V103","false")!="true":
        return
    args=identity(env,summary.get("commit_sha"))
    req=request_binding(env,args)
    binding={"run_id":args["p_run"],"attempt":args["p_attempt"],"head_sha":args["p_head"],"request_id":req}
    if summary.get("perf_publication_v103")!=binding:
        raise RuntimeError("PERF_RECEIPT_IDENTITY")
    manifest=summary["financial_econometrics"]
    report=summary["report_id"]
    source=summary["production_diagnostics"]["source_fingerprint"]
    detail=manifest["detail_sha256"]
    if manifest["report_id"]!=report or not all(isinstance(x,str) and re.fullmatch(r"[0-9a-f]{64}",x) for x in (source,detail)):
        raise RuntimeError("PERF_RECEIPT_MANIFEST")
    if not isinstance(report,str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",report):
        raise RuntimeError("PERF_RECEIPT_REPORT")
    from perf_publication_iam_v113 import iam_enabled
    if iam_enabled(env):
        state=client.rpc("perf_publication_state_v111",args).execute().data
        if state!={"state":"COMMITTED_UNVERIFIED","current_parent_matches":True}:
            raise RuntimeError("PERF_IAM_COMMIT_UNCONFIRMED")
        _deferred.set(True)
        return
    res=client.rpc("perf_record_publication_v103",{**args,"p_request":req,"p_report":report,"p_source":source,"p_detail":detail}).execute()
    if res.data is not True:
        raise RuntimeError("PERF_RECEIPT_UNCONFIRMED")
