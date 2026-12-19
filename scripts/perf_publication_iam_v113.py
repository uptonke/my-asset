"""Restricted V113 database adapters. No default activation or credential provisioning.
Direct/session-mode PostgreSQL only; never send DSN through the Data API.
The verifier is deliberately not callable from the canonical publisher.
"""
import json
from perf_publisher_coordination_v103 import identity, require_publisher_claim

_ROLES={
    "writer":("perf_writer_login_v113","perf_publication_writer_v111","PERF_WRITER_DSN_V113"),
    "verifier":("perf_verifier_login_v113","perf_publication_verifier_v111","PERF_VERIFIER_DSN_V113"),
}
_GROUPS=("perf_publication_writer_v111","perf_publication_verifier_v111","perf_recovery_observer_v103","perf_reconcile_approver_v112","service_role","authenticated","anon","postgres")

def iam_enabled(env):
    v=env.get("PERF_PUBLICATION_IAM_V113","false")
    if v not in ("true","false"):raise ValueError("PERF_IAM_FLAG")
    if v=="true" and (env.get("PERF_PUBLISHER_STRICT_V110")!="true" or env.get("PERF_PUBLISHER_COORDINATION_V103")!="true" or env.get("PUB_V135_ENABLED")!="true"):
        raise RuntimeError("PERF_IAM_REQUIRES_STRICT")
    return v=="true"

def restricted_call(env,kind,statement,parameters,*,connect=None,decode=None):
    login,role,secret=_ROLES[kind]
    dsn=env.get(secret,"")
    ca=env.get("PERF_DB_CA_FILE_V113","")
    if not dsn or not ca:raise RuntimeError("PERF_IAM_CONFIG_MISSING")
    if connect is None:
        import psycopg
        connect=psycopg.connect
    try:
        with connect(dsn,sslmode="verify-full",sslrootcert=ca,connect_timeout=10,options="-c statement_timeout=60000") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT session_user,current_user,rolcanlogin AND NOT(rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication) FROM pg_catalog.pg_roles WHERE rolname=session_user")
                if cur.fetchone()!=(login,login,True):raise RuntimeError("PERF_IAM_LOGIN")
                for group in _GROUPS:
                    cur.execute("SELECT pg_catalog.pg_has_role(session_user,%s,'MEMBER')",(group,))
                    if cur.fetchone()!= (group==role,):raise RuntimeError("PERF_IAM_MEMBERSHIP")
                cur.execute("SELECT pg_catalog.has_table_privilege(session_user,'public.portfolio_db','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')")
                if cur.fetchone()!=(False,):raise RuntimeError("PERF_IAM_DIRECT_PRIVILEGE")
                # Roles are constants, not caller input.
                cur.execute("SET LOCAL ROLE "+role)
                cur.execute("SELECT current_user,session_user,pg_catalog.has_table_privilege(current_user,'public.portfolio_db','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')")
                if cur.fetchone()!=(role,login,False):raise RuntimeError("PERF_IAM_EFFECTIVE_ROLE")
                cur.execute(statement,parameters)
                row=cur.fetchone()
                if decode is None:
                    if row!=(True,):raise RuntimeError("PERF_IAM_RPC_DENIED")
                    result=True
                else:
                    result=decode(row)
        return result
    except Exception:
        # Connection exceptions can contain credentials or SQL payload. Do not propagate them.
        raise RuntimeError("PERF_IAM_CALL_UNCONFIRMED") from None

def finalize_v113(env,row_id,row,summary,*,connect=None):
    if not iam_enabled(env):raise RuntimeError("PERF_IAM_DISABLED")
    require_publisher_claim(env)
    identity(env,summary.get("commit_sha"))
    prior=row.get("performance_attribution")
    values=(row_id,json.dumps(row["ledger_data"],allow_nan=False),json.dumps(row["history_data"],allow_nan=False),json.dumps(row.get("attribution_benchmark_policy"),allow_nan=False),prior.get("generated_at") if isinstance(prior,dict) else None,json.dumps(summary,allow_nan=False))
    # SQL NULL differs from JSON null for source columns.
    values=tuple(None if i in (1,2,3) and v=="null" else v for i,v in enumerate(values))
    return restricted_call(env,"writer","SELECT public.perf_finalize_publication_v111(%s,%s::jsonb,%s::jsonb,%s::jsonb,%s,%s::jsonb)",values,connect=connect)

def verify_terminal_v113(env,claim,token,*,approved,read_attempt=None,now=None,connect=None):
    from perf_publisher_recovery_v103 import terminal_witness,fetch_attempt
    if approved is not True:raise RuntimeError("PERF_VERIFY_NOT_APPROVED")
    if env.get("PERF_WRITER_DSN_V113"):raise RuntimeError("PERF_VERIFY_WRITER_CREDENTIAL_PRESENT")
    reader=read_attempt or fetch_attempt
    evidence=terminal_witness(claim,token,lambda t,r:reader(t,r,claim["attempt"]),now=now)
    if evidence["p_terminal"]!="success":raise RuntimeError("PERF_VERIFY_TERMINAL_NOT_SUCCESS")
    return restricted_call(env,"verifier","SELECT public.perf_verify_release_v113(%s,%s,%s,%s::timestamptz)",(evidence["p_run"],evidence["p_attempt"],evidence["p_head"],evidence["p_terminal_at"]),connect=connect)
