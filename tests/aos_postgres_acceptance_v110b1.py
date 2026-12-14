"""Real PostgreSQL 16/17 integration tests on a fresh disposable CI database."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
DB="aos_v110b1_disposable"
TABLE="public.aos_gemini_probe_v110b"
OWNER="00000000-0000-4000-8000-000000000001"
APPROVAL="00000000-0000-4000-8000-000000000002"
OTHER="00000000-0000-4000-8000-000000000003"
MODEL="gemini-2.5-flash"
NEW_MODEL="gemini-3.8-flash"
CLAIM="public.aos_gemini_claim_v110b"
FINISH="public.aos_gemini_finish_v110b"
PAYLOAD="a"*64


def require(ok,message):
    if not ok:
        raise AssertionError(message)


def lit(x):
    return "'"+str(x).replace("'","''")+"'"


class DBTest:
    def __init__(self,port):
        require(1<=port<=65535,"invalid port")
        self.env={"PATH":os.environ["PATH"],"PGPASSWORD":"test-only",
                  "PGCONNECT_TIMEOUT":"5","LC_ALL":"C"}
        self.cmd=["psql","-X","-q","-A","-t","-v","ON_ERROR_STOP=1",
                  "-h","127.0.0.1","-p",str(port),"-U","postgres","-d",DB]

    def run(self,sql,*,role=None,denied=None,app="aos-test"):
        require(role in (None,"anon","authenticated","service_role"),"role")
        command="SET statement_timeout='15s';\n"
        if role:
            command+="SET ROLE "+role+";\n"
        r=subprocess.run(self.cmd,input="\\set VERBOSITY verbose\n"+command+sql+"\n",
                         env={**self.env,"PGAPPNAME":app},text=True,
                         capture_output=True,timeout=25)
        if denied:
            require(r.returncode!=0 and denied in r.stderr,"expected SQLSTATE "+denied)
            return ""
        require(r.returncode==0,"psql failure: "+r.stderr[-1600:])
        return r.stdout.strip()

    def file(self,path):
        r=subprocess.run(self.cmd+["-f",str(ROOT/path)],env=self.env,
                         text=True,capture_output=True,timeout=30)
        require(r.returncode==0,"SQL fixture failed: "+r.stderr[-1600:])

    def insert(self,*,model=MODEL,expiry="1 hour",reserve=6144,payload=PAYLOAD):
        vals=[APPROVAL,OWNER,model,model,payload,"b"*64]
        return ("INSERT INTO "+TABLE+" (approval_id,owner_id,model,expected_served_model,"
                "payload_sha256,rate_card_sha256,expires_at,input_upper,output_upper,input_rate,output_rate,reserved_micros) VALUES ("
                +",".join(lit(x) for x in vals)+",clock_timestamp()+interval "+lit(expiry)
                +",4096,1024,1000000,2000000,"+str(reserve)+");")

    def seed(self,**kw):
        # Admin reset ONLY in disposable tests between independent fixtures.
        self.run("DELETE FROM "+TABLE+";")
        self.run(self.insert(**kw))

    def claim(self,owner=OWNER,model=MODEL,payload=PAYLOAD,approval=APPROVAL):
        return "SELECT coalesce("+CLAIM+"("+",".join(lit(x) for x in (owner,approval,model,payload))+")::text,'DENIED');"

    def finish(self,receipt,owner=OWNER):
        return "SELECT "+FINISH+"("+",".join(lit(x) for x in (owner,APPROVAL,json.dumps(receipt,separators=(",",":"))))+"::jsonb);"

    def race(self,sql,*,first,second,label):
        # Witness actual row-lock contention, not simply two sequential calls.
        p=subprocess.Popen(self.cmd,env={**self.env,"PGAPPNAME":"aos-holder"},
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                           text=True,bufsize=1)
        worker=ThreadPoolExecutor(max_workers=1)
        try:
            p.stdin.write("SET statement_timeout='15s'; SET ROLE service_role; BEGIN;\n"+sql+"\n\\echo AOS_HELD\n")
            p.stdin.flush()
            line=p.stdout.readline().strip()
            require(line==first if first=="t" else line!="DENIED" and bool(json.loads(line)),label+" first")
            require(p.stdout.readline().strip()=="AOS_HELD",label+" holder")
            future=worker.submit(self.run,sql,role="service_role",app="aos-contender")
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                if self.run("SELECT count(*) FROM pg_stat_activity WHERE application_name='aos-contender' AND wait_event_type='Lock';")=="1":
                    break
                require(not future.done(),label+" no lock contention")
                time.sleep(.05)
            else:
                raise AssertionError(label+" lock not witnessed")
            p.stdin.write("COMMIT;\n\\q\n")
            p.stdin.flush()
            require(p.wait(timeout=5)==0,label+" commit")
            require(future.result(timeout=10)==second,label+" second")
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
            worker.shutdown(wait=True,cancel_futures=True)
            for stream in (p.stdin,p.stdout,p.stderr):
                if stream:
                    stream.close()
        print("AOS_V110B1_REAL_LOCK_RACE_PASS",label)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,required=True)
    args=p.parse_args()
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("AOS_DISPOSABLE_DB")=="1","CI disposable guard")
    major=os.environ.get("AOS_EXPECTED_PG_MAJOR")
    require(major in ("16","17"),"expected PostgreSQL major")
    d=DBTest(args.port)
    require(d.run("SELECT current_database()||':'||(current_setting('server_version_num')::int/10000)::text;")==DB+":"+major,"database/version")
    print("AOS_V110B2_POSTGRES_MAJOR",major)
    require(d.run("SELECT count(*) FROM pg_catalog.pg_tables WHERE schemaname='public';")=="0","database not empty")
    require(d.run("SELECT count(*) FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role');")=="0","roles already present")
    d.run("""CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
GRANT USAGE ON SCHEMA public TO anon,authenticated,service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon,authenticated,service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO anon,authenticated,service_role;""")
    d.file(Path("sql/aos_gemini_probe_v110b.sql"))
    require(d.run("SELECT count(*) FROM "+TABLE+";")=="0","unexpected approval")
    metadata=json.loads(d.run((ROOT/"tests/sql/aos_gemini_probe_v110b2_readback.sql").read_text(encoding="utf-8")))
    require(set(metadata)=={"server_major","empty_slot","rls_enabled","unprivileged_table_denied",
                           "service_table_limited","rpc_access_limited","invoker_and_search_path",
                           "guard_enabled","guard_not_callable"},"metadata shape")
    require(metadata.pop("server_major")==int(major) and all(x is True for x in metadata.values()),"deployment metadata")
    print("AOS_V110B2_METADATA_READBACK_PASS",major)
    require(d.run("SELECT relrowsecurity FROM pg_class WHERE oid='"+TABLE+"'::regclass;")=="t","RLS")
    d.file(Path("tests/sql/aos_gemini_probe_v110b_disposable.sql"))
    require(d.run("SELECT count(*) FROM "+TABLE+";")=="0","fixture rollback")
    d.seed()
    for role in ("anon","authenticated"):
        for sql in ("SELECT * FROM "+TABLE+";",d.claim(),d.finish({}),
                    "UPDATE "+TABLE+" SET state='CLAIMED';",d.insert(),"DELETE FROM "+TABLE+";"):
            d.run(sql,role=role,denied="42501")
    for sql in (d.insert(),"DELETE FROM "+TABLE+";","UPDATE "+TABLE+" SET reserved_micros=1;",
                "UPDATE "+TABLE+" SET model="+lit(NEW_MODEL)+";"):
        d.run(sql,role="service_role",denied="42501")
    d.run(d.insert(),denied="23505")
    for sql in (d.claim(owner=OTHER),d.claim(model=NEW_MODEL),d.claim(payload="c"*64),d.claim(approval=OTHER)):
        require(d.run(sql,role="service_role")=="DENIED","claim identity mismatch")
    for expiry in ("-1 second","25 hours"):
        d.seed(expiry=expiry)
        require(d.run(d.claim(),role="service_role")=="DENIED","expiry")
    d.run("DELETE FROM "+TABLE+";")
    for reserve in (0,6143,100001):
        d.run(d.insert(reserve=reserve),denied="23514")
    d.seed(model=NEW_MODEL)
    require(d.run(d.claim(model=MODEL),role="service_role")=="DENIED","old model admitted")
    require(json.loads(d.run(d.claim(model=NEW_MODEL),role="service_role"))["model"]==NEW_MODEL,"new model denied")
    require(d.run(d.claim(model=NEW_MODEL),role="service_role")=="DENIED","approval reuse")
    print("AOS_V110B1_ROLE_MODEL_BUDGET_PASS")
    d.seed()
    d.run("BEGIN;\n"+d.claim()+"\nROLLBACK;",role="service_role")
    require(d.run("SELECT state FROM "+TABLE+";")=="APPROVED","rollback")
    d.race(d.claim(),first="json",second="DENIED",label="claim")
    require(d.run("SELECT state FROM "+TABLE+";")=="CLAIMED","claim state")
    d.run("UPDATE "+TABLE+" SET state='APPROVED',claimed_at=NULL;",role="service_role",denied="23514")
    require(d.run(d.claim(),role="service_role")=="DENIED","interrupted claim reused")
    # Actual gateway-produced receipt, but Auth/RPC/provider in Node fixture mocked.
    raw=subprocess.check_output(["node",str(ROOT/"tests/aos_gemini_planner_fixture_v110b.mjs"),"emit"],text=True,timeout=20)
    fixture=json.loads(raw)
    receipt=fixture["packet"]["receipt"]
    require(receipt==fixture["stored"] and receipt["status"]=="PUBLIC_PLAN_VALIDATED","fixture receipt")
    d.seed(payload=receipt["payload_sha256"])
    require(d.run(d.finish(receipt),role="service_role")=="f","finish before claim")
    require(json.loads(d.run(d.claim(payload=receipt["payload_sha256"]),role="service_role"))["reserved_micros"]==6144,"reserve")
    for field,value in (("execution_permission",True),("billing_settled",True),("actual_billed_usd_micros",0),
                        ("served_model","different"),("reserved_assumed_usd_micros",1),
                        ("raw_body","fixture"),("http_status",{"bad":"nested"})):
        bad=deepcopy(receipt);bad[field]=value
        require(d.run(d.finish(bad),role="service_role")=="f","invalid receipt "+field)
    for field,value in (("input_tokens",4097),("output_tokens",513),("reasoning_tokens",2000),
                        ("total_tokens",0),("input_tokens",None),("cached_input_tokens",101),
                        ("input_tokens",{"bad":"nested"})):
        bad=deepcopy(receipt);bad["usage"][field]=value
        if field in ("input_tokens","output_tokens","reasoning_tokens") and type(value) is int:
            bad["usage"]["total_tokens"]=sum(bad["usage"][k] for k in ("input_tokens","output_tokens","reasoning_tokens"))
        require(d.run(d.finish(bad),role="service_role")=="f","invalid usage "+field)
    require(d.run(d.finish(receipt,owner=OTHER),role="service_role")=="f","wrong owner finish")
    d.race(d.finish(receipt),first="t",second="f",label="finish")
    stored=json.loads(d.run("SELECT receipt::text FROM "+TABLE+" WHERE state='RECORDED';",role="service_role"))
    require(stored==receipt,"independent session readback")
    h=stored.pop("receipt_sha256")
    require(hashlib.sha256(json.dumps(stored,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()==h,"digest")
    require(stored["actual_billed_usd_micros"] is None and stored["billing_settled"] is False,"billing")
    d.run("UPDATE "+TABLE+" SET state='APPROVED',claimed_at=NULL,recorded_at=NULL,receipt=NULL;",role="service_role",denied="23514")
    d.run("UPDATE "+TABLE+" SET receipt='{}'::jsonb;",role="service_role",denied="23514")
    require(d.run(d.finish(receipt),role="service_role")=="f","terminal finish reused")
    print("AOS_V110B1_RECEIPT_READBACK_PASS")
    d.seed(payload=receipt["payload_sha256"])
    d.run(d.claim(payload=receipt["payload_sha256"]),role="service_role")
    uncertain=deepcopy(receipt)
    uncertain.update(status="TRANSPORT_UNCERTAIN",served_model=None,plan_sha256=None,http_status=None,
                     usage={k:None for k in receipt["usage"]})
    uncertain.pop("receipt_sha256")
    uncertain["receipt_sha256"]=hashlib.sha256(json.dumps(uncertain,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    require(d.run(d.finish(uncertain),role="service_role")=="t","uncertain receipt")
    require(d.run(d.claim(payload=receipt["payload_sha256"]),role="service_role")=="DENIED","uncertain retry")
    print("AOS_V110B1_DISPOSABLE_POSTGRES_PASS")
    # B.5 proposed migration, only after all legacy regressions and with an empty disposable slot.
    d.run("DELETE FROM "+TABLE+";")
    # Full upgrade as a restricted, non-superuser session. Bootstrap grants
    # fixture prerequisites only; no claim about the managed production actor.
    d.run("""CREATE ROLE aos_migrator_fixture NOLOGIN CREATEROLE NOSUPERUSER NOBYPASSRLS;
GRANT CREATE ON DATABASE aos_v110b1_disposable TO aos_migrator_fixture;
GRANT USAGE,CREATE ON SCHEMA public TO aos_migrator_fixture WITH GRANT OPTION;
ALTER TABLE public.aos_gemini_probe_v110b OWNER TO aos_migrator_fixture;
ALTER FUNCTION public.aos_gemini_claim_v110b(uuid,uuid,text,text) OWNER TO aos_migrator_fixture;
ALTER FUNCTION public.aos_gemini_finish_v110b(uuid,uuid,jsonb) OWNER TO aos_migrator_fixture;
ALTER FUNCTION public.aos_gemini_transition_guard_v110b1() OWNER TO aos_migrator_fixture;""")
    require(d.run("SET SESSION AUTHORIZATION aos_migrator_fixture; SELECT rolsuper::text||':'||rolcreaterole::text FROM pg_roles WHERE rolname=current_user; RESET SESSION AUTHORIZATION;")=="false:true","restricted migration actor")
    preflight=(ROOT/"tests/sql/aos_gemini_probe_v110b7_preflight.sql").read_text(encoding="utf-8")
    def catalog():
        return json.loads(d.run("SET SESSION AUTHORIZATION aos_migrator_fixture;\n"+preflight+"\nRESET SESSION AUTHORIZATION;"))
    pf=catalog()
    for key in ("actor_non_superuser_createrole","actor_database_create","actor_public_create",
                "actor_public_usage_grant_option","actor_direct_table_owner","actor_direct_routine_owner","empty_slot","executor_absent",
                "private_schema_absent","bound_columns_absent","bound_wrappers_absent"):
        require(pf[key] is True,"preflight "+key)
    require(pf["managed_exposure_verified"] is None and pf["future_migration_actor_verified"] is None
            and pf["migration_authorized"] is False,"preflight fabricated permission")
    wrong_actor=json.loads(d.run(preflight))
    require(wrong_actor["actor_non_superuser_createrole"] is False and wrong_actor["actor_direct_table_owner"] is False,"preflight wrong actor")
    d.seed()
    require(catalog()["empty_slot"] is False,"preflight occupied slot")
    d.run("DELETE FROM "+TABLE+";")
    upgrade=(ROOT/"sql/aos_gemini_probe_v110b5_upgrade.sql").read_text(encoding="utf-8")
    def migrate(source,**kw):
        return d.run("SET SESSION AUTHORIZATION aos_migrator_fixture;\n"+source+"\nRESET SESSION AUTHORIZATION;",**kw)
    def assert_legacy_intact():
        snapshot=catalog()
        for key in ("empty_slot","executor_absent","private_schema_absent","bound_columns_absent","bound_wrappers_absent"):
            require(snapshot[key] is True,"failed upgrade rollback "+key)
        require(d.run("SELECT has_function_privilege('service_role','public.aos_gemini_claim_v110b(uuid,uuid,text,text)','EXECUTE')::text;")=="true","legacy claim privilege changed")
        require(d.run("SELECT has_column_privilege('service_role','public.aos_gemini_probe_v110b','state','UPDATE')::text;")=="true","legacy update privilege changed")
    # B7-M02: usable schema but no power to delegate USAGE. Fail before DDL.
    d.run("REVOKE GRANT OPTION FOR USAGE ON SCHEMA public FROM aos_migrator_fixture;")
    pf=catalog()
    require(pf["actor_public_create"] is True and pf["actor_public_usage_grant_option"] is False,"missing grant option fixture")
    migrate(upgrade,denied="AOS public schema USAGE grant option required")
    assert_legacy_intact()
    d.run("GRANT USAGE ON SCHEMA public TO aos_migrator_fixture WITH GRANT OPTION;")
    require(catalog()["actor_public_usage_grant_option"] is True,"grant option restored")
    # Fault-inject a missing necessary privilege at the final assertion boundary.
    # This fixture-only mutation must roll back every preceding upgrade change.
    marker="-- Verify required effective permissions, not merely successful GRANT statements."
    require(upgrade.count(marker)==1,"postcondition injection marker")
    faulty=upgrade.replace(marker,"REVOKE SELECT ON aos_probe_private_v110b5.execution_boundary FROM aos_probe_executor_v110b5;\n"+marker)
    migrate(faulty,denied="AOS required effective privilege missing")
    assert_legacy_intact()
    print("AOS_V110B71_MIGRATION_PRIVILEGE_NEGATIVE_PASS")
    migrate(upgrade)
    after=catalog()
    for key in ("executor_absent","private_schema_absent","bound_columns_absent","bound_wrappers_absent"):
        require(after[key] is False,"preflight detects upgrade "+key)
    print("AOS_V110B7_CATALOG_PREFLIGHT_PASS")
    require(d.run("SELECT pg_has_role('aos_migrator_fixture','aos_probe_executor_v110b5','SET')::text;")=="false","temporary SET grant not removed")
    require(d.run("SELECT count(*) FROM aos_probe_private_v110b5.execution_boundary;")=="0","boundary seeded")
    print("AOS_V110B51_RESTRICTED_MIGRATOR_PASS")
    require(d.run("SELECT count(*) FROM "+TABLE+";")=="0","b5 migration seeded a slot")
    d.run(d.insert().replace("reserved_micros)","reserved_micros,review_permit_sha256,execution_db_sha256)").replace(",6144);",",6144,'"+("d"*64)+"','"+("a"*64)+"');"))
    expected=json.loads(d.run("SELECT (to_jsonb(t)-array['slot','state','claimed_at','recorded_at','receipt'])::text FROM "+TABLE+" t;"))
    def bound_claim(x):
        return "SELECT coalesce(public.aos_gemini_claim_v110b5("+lit(json.dumps(x))+"::jsonb)::text,'DENIED');"
    def confirm(x):
        return "SELECT public.aos_gemini_confirm_v110b5("+lit(json.dumps(x))+"::jsonb);"
    require(d.run(bound_claim(expected),role="service_role")=="DENIED","unprovisioned DB boundary")
    d.run("INSERT INTO aos_probe_private_v110b5.execution_boundary VALUES (true,"+lit("b"*64)+");")
    require(d.run(bound_claim(expected),role="service_role")=="DENIED","wrong DB boundary")
    d.run("UPDATE aos_probe_private_v110b5.execution_boundary SET execution_db_sha256="+lit("a"*64)+";")
    require(d.run("SELECT state FROM "+TABLE+";")=="APPROVED","boundary mismatch consumed slot")
    d.run("UPDATE aos_probe_private_v110b5.execution_boundary SET execution_db_sha256="+lit("c"*64)+";",role="service_role",denied="42501")
    for role in ("anon","authenticated"):
        d.run(bound_claim(expected),role=role,denied="42501")
        d.run(confirm(expected),role=role,denied="42501")
    d.run(d.claim(),role="service_role",denied="42501")
    d.run(d.finish({}),role="service_role",denied="42501")
    d.run("UPDATE "+TABLE+" SET state='CLAIMED',claimed_at=clock_timestamp();",role="service_role",denied="42501")
    d.run("SELECT * FROM aos_probe_private_v110b5.receipt_evidence;",role="service_role",denied="42501")
    for field,value in (("input_rate",2000000),("expected_served_model","other"),("review_permit_sha256","e"*64),("execution_db_sha256","b"*64),("rate_card_sha256","f"*64),("reserved_micros",1)):
        bad=deepcopy(expected);bad[field]=value
        require(d.run(bound_claim(bad),role="service_role")=="DENIED","b5 mismatch "+field)
        require(d.run("SELECT state FROM "+TABLE+";")=="APPROVED","slot burned")
    require(d.run("SELECT public.aos_gemini_claim_v110b5(NULL) IS NULL;",role="service_role")=="t","no-op claim")
    require(d.run("SELECT public.aos_gemini_finish_v110b5(NULL,NULL,NULL,NULL);",role="service_role")=="f","no-op finish")
    d.race(bound_claim(expected),first="json",second="DENIED",label="bound-claim")
    require(d.run(confirm(expected),role="service_role")=="t","bound confirm")
    d.run("INSERT INTO aos_probe_private_v110b5.revoked_permits(permit_sha256) VALUES ("+lit(expected["review_permit_sha256"])+");")
    require(d.run(confirm(expected),role="service_role")=="f","revocation readback")
    blocked=deepcopy(receipt)
    blocked.update(payload_sha256=PAYLOAD,status="PRE_SEND_BLOCKED",network_attempted=False,http_status=None,latency_ms=None,served_model=None,plan_sha256=None,usage={k:None for k in receipt["usage"]})
    blocked.pop("receipt_sha256")
    blocked["receipt_sha256"]=hashlib.sha256(json.dumps(blocked,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    evidence={"version":"AOS_RECEIPT_EVIDENCE_V110B51","receipt_sha256":blocked["receipt_sha256"],"review_permit_sha256":expected["review_permit_sha256"],"project_ref_sha256":"a"*64,"execution_db_sha256":"a"*64,"credential_version":"fixture","deployment_source_sha256":"b"*64,"approved_cap_micros":10000,"provider_response_id_sha256":None,"service_tier":None,"tool_prompt_tokens":None,"evidence_sha256":"c"*64}
    def finish_bound(e):
        return "SELECT public.aos_gemini_finish_v110b5("+",".join(lit(x) for x in (OWNER,APPROVAL))+","+lit(json.dumps(blocked))+"::jsonb,"+lit(json.dumps(e))+"::jsonb);"
    require(d.run(finish_bound({**evidence,"review_permit_sha256":"e"*64}),role="service_role")=="f","sidecar mismatch")
    require(d.run(finish_bound({**evidence,"execution_db_sha256":"b"*64}),role="service_role")=="f","sidecar wrong DB")
    require(d.run(finish_bound({**evidence,"tool_prompt_tokens":0}),role="service_role")=="f","no-send provider fields")
    d.race(finish_bound(evidence),first="t",second="f",label="bound-finish")
    require(json.loads(d.run("SELECT evidence::text FROM aos_probe_private_v110b5.receipt_evidence;"))==evidence,"sidecar readback")
    require(d.run("SELECT state FROM "+TABLE+";")=="RECORDED","bound receipt state")
    print("AOS_V110B5_ATOMIC_BOUND_ROLE_REVOCATION_PASS")
    # No cleanup needed: CI database container is disposable.


if __name__=="__main__":
    main()
