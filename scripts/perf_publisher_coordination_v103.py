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
