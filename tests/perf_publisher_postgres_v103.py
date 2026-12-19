"""Disposable PostgreSQL test for the isolated V103 coordination primitive."""
import argparse, os, json, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from aos_postgres_acceptance_v110b1 import DBTest, require, DB
p=argparse.ArgumentParser()
p.add_argument('--port', type=int, required=True)
a=p.parse_args()
require(os.getenv('AOS_DISPOSABLE_DB')=='1','disposable CI only')
db=DBTest(a.port)
require(db.run('SELECT current_database();')==DB,'wrong database')
db.run('CREATE DATABASE perf_v103_disposable;')
db.cmd[-1]='perf_v103_disposable'
require(db.run('SELECT current_database();')=='perf_v103_disposable','wrong database')
sql=(Path(__file__).resolve().parents[1]/'sql/perf_publisher_coordination_v103.sql').read_text()
db.run(sql)
f='public.perf_publisher_transition_v103'
head='a'*40
def call(action,run,attempt=1,sha=head):
 return db.run(f"SELECT {f}('{action}',{run},{attempt},'{sha}');",role='service_role')=='t'
for role in ('anon','authenticated'):
 db.run(f"SELECT {f}('claim',1,1,'{head}');",role=role,denied='42501')
with ThreadPoolExecutor(max_workers=2) as pool:
 results=list(pool.map(lambda n:call('claim',n),[1,2]))
require(sum(results)==1,'concurrent claim')
winner=1 if results[0] else 2
loser=3-winner
require(not call('release',loser),'foreign release')
require(not call('claim',loser),'no automatic takeover')
require(not call('release',winner,2),'wrong attempt release')
require(call('release',winner),'exact release')
require(not call('claim',winner),'replay')
require(not call('claim',winner,2,'b'*40),'head substitution')
require(call('claim',winner,2),'new attempt')
require(not call('release',winner,1),'stale attempt release')
require(call('release',winner,2),'exact attempt release')
require(call('claim',loser),'other publisher after release')
db.run('DELETE FROM public.perf_publisher_history_v103;',role='service_role',denied='42501')
print('PERF_V103_COORDINATION_PRIMITIVE_PASS')

# Disposable synthetic active report, never a production portfolio row.
db.run("CREATE TABLE public.portfolio_db(id bigint PRIMARY KEY, performance_attribution jsonb); GRANT SELECT,UPDATE ON public.portfolio_db TO service_role;")
rid='12345678-1234-1234-1234-123456789abc'
source='b'*64
digest='c'*64
parent={'report_id':rid,'commit_sha':head,'perf_publication_v103':{'run_id':loser,'attempt':1,'head_sha':head,'request_id':None},'production_diagnostics':{'source_fingerprint':source},'financial_econometrics':{'report_id':rid,'detail_sha256':digest}}
db.run("INSERT INTO public.portfolio_db VALUES(1,'"+json.dumps(parent)+"'::jsonb);")
db.run((Path(__file__).resolve().parents[1]/'sql/perf_report_control_v102.sql').read_text())
db.run((Path(__file__).resolve().parents[1]/'sql/perf_publication_receipt_v103.sql').read_text())
def receipt(run=loser,attempt=1,sha=head,request=None,report=rid,fp=source,detail=digest,role='service_role',denied=None):
 vals=[str(run),str(attempt),"'"+sha+"'",'NULL' if request is None else "'"+request+"'","'"+report+"'","'"+fp+"'","'"+detail+"'"]
 return db.run("SELECT public.perf_record_publication_v103("+",".join(vals)+");",role=role,denied=denied)=='t'
for role in ('anon','authenticated'):
 receipt(role=role,denied='42501')
 db.run('SELECT * FROM public.perf_publication_receipt_v103;',role=role,denied='42501')
require(not receipt(run=winner),'foreign claim')
require(not receipt(attempt=2),'wrong attempt')
require(not receipt(sha='d'*40),'wrong head')
require(not receipt(request=rid),'unadmitted request')
require(not receipt(fp='d'*64),'source mismatch')
require(not receipt(detail='d'*64),'detail mismatch')
db.run("UPDATE public.portfolio_db SET performance_attribution=jsonb_set(performance_attribution,'{report_id}',to_jsonb('wrong'::text));")
require(not receipt(),'active report replacement')
db.run("UPDATE public.portfolio_db SET performance_attribution='"+json.dumps(parent)+"'::jsonb;")
require(receipt(),'exact active receipt')
receipt(denied='23505')
db.run('DELETE FROM public.perf_publication_receipt_v103;',role='service_role',denied='42501')
require(db.run('SELECT count(*) FROM public.perf_publication_receipt_v103;')=='1','append-only evidence')
print('PERF_V103_PUBLICATION_RECEIPT_PRIMITIVE_PASS')

# Real durable request binding in the disposable database.
require(call('release',loser),'release ordinary publication')
req='12345678-1234-1234-1234-123456789abd'
rid2='12345678-1234-1234-1234-123456789abe'
db.run(f"SELECT public.perf_report_transition_v102('reserve','{req}');",role='service_role')
db.run(f"SELECT public.perf_report_transition_v102('observe','{req}',3,1,'{head}',clock_timestamp(),NULL,NULL);",role='service_role')
def controller_claim(request=req,run=3,attempt=1,role='service_role',denied=None):
 return db.run(f"SELECT public.perf_claim_controller_v103('{request}',{run},{attempt},'{head}');",role=role,denied=denied)=='t'
for role in ('anon','authenticated'):controller_claim(role=role,denied='42501')
require(not controller_claim(request=rid),'wrong request cannot acquire')
require(not controller_claim(attempt=2),'wrong attempt cannot acquire')
require(controller_claim(),'atomic exact controller claim')
require(not controller_claim(),'duplicate controller claim')

parent['report_id']=rid2
parent['financial_econometrics']['report_id']=rid2
parent['perf_publication_v103']={'run_id':3,'attempt':1,'head_sha':head,'request_id':req}
db.run("UPDATE public.portfolio_db SET performance_attribution='"+json.dumps(parent)+"'::jsonb;")
def verified(request=req,run=3,attempt=1,role='service_role',denied=None):
 return db.run(f"SELECT public.perf_verify_publication_v103('{request}',{run},{attempt},'{head}');",role=role,denied=denied)=='t'
require(not verified(),'no receipt yet')
require(not receipt(run=3,request=rid,report=rid2),'wrong request')
require(receipt(run=3,request=req,report=rid2),'tracked request receipt')
require(verified(),'current exact request report')
require(not verified(request=rid),'other request')
require(not verified(attempt=2),'other attempt')
for role in ('anon','authenticated'):verified(role=role,denied='42501')
db.run("UPDATE public.portfolio_db SET performance_attribution=jsonb_set(performance_attribution,'{financial_econometrics,detail_sha256}',to_jsonb('wrong'::text));")
require(not verified(),'replacement or tampering invalidates readback')
print('PERF_V103_REQUEST_BOUND_READBACK_PASS')
def complete(request=req,run=3,attempt=1,role='service_role',denied=None):
 return db.run(f"SELECT public.perf_complete_publication_v103('{request}',{run},{attempt},'{head}',clock_timestamp());",role=role,denied=denied)
for role in ('anon','authenticated'):complete(role=role,denied='42501')
complete(denied='P0001')
require(db.run("SELECT state FROM public.perf_report_control_v102;")=='TRACKED','failed completion preserves reservation')
db.run("UPDATE public.portfolio_db SET performance_attribution='"+json.dumps(parent)+"'::jsonb;")
complete(request=rid,denied='P0001')
complete(attempt=2,denied='P0001')
result=json.loads(complete())
require(result['state']=='COMPLETED' and result['outcome']=='success','atomic exact completion')
db.run("UPDATE public.portfolio_db SET performance_attribution=NULL;")
complete(denied='P0001')
print('PERF_V103_ATOMIC_COMPLETION_PASS')


# Strict migration is tested against actual V133/V135 functions, not mocks.
require(call('release',3),'release previous test claim')
db.run("ALTER TABLE public.portfolio_db ADD COLUMN ledger_data jsonb, ADD COLUMN history_data jsonb, ADD COLUMN attribution_benchmark_policy jsonb; CREATE SCHEMA attribution_detail_private; GRANT USAGE ON SCHEMA attribution_detail_private TO service_role,authenticated; CREATE TABLE attribution_detail_private.econometrics_latest(row_id bigint,report_id uuid,detail jsonb);")
root=Path(__file__).resolve().parents[1]
for name in ('attribution_report_chunked_v133.sql','attribution_report_sealed_v135.sql'):
 db.run((root/'sql'/name).read_text())
# Age terminal record before installing strict success guard; disposable fixture only.
db.run("UPDATE public.perf_report_control_v102 SET finished_at=clock_timestamp()-interval '11 minutes';")
db.run((root/'sql/perf_publisher_enforcement_v103.sql').read_text())
legacy="SELECT public.finalize_econometrics_report_v133(1,NULL,NULL,NULL,NULL,'{}'::jsonb);"
db.run(legacy,role='service_role',denied='42501')
db.run("UPDATE public.portfolio_db SET performance_attribution='{}'::jsonb;",role='service_role',denied='P0001')
# Existing null invalidation and ordinary field writes are unaffected.
db.run("UPDATE public.portfolio_db SET performance_attribution=NULL,ledger_data='[]'::jsonb;",role='service_role')
req3='12345678-1234-1234-1234-123456789abf'
rid3='12345678-1234-1234-1234-123456789ac0'
db.run(f"SELECT public.perf_report_transition_v102('reserve','{req3}');",role='service_role')
db.run(f"SELECT public.perf_report_transition_v102('observe','{req3}',4,1,'{head}',clock_timestamp(),NULL,NULL);",role='service_role')
old_success=f"SELECT public.perf_report_transition_v102('observe','{req3}',4,1,'{head}',clock_timestamp(),'success',NULL);"
db.run(old_success,role='service_role',denied='P0001')
require(controller_claim(request=req3,run=4),'strict controller claim')
raw=json.dumps({'version':'synthetic','status':'RESEARCH_ONLY','research_only':True,'execution_permission':False},separators=(',',':'))
digest3=hashlib.sha256(raw.encode()).hexdigest()
manifest={'storage':'SPLIT_V1','detail_format':'CHUNKED_JSON_V1','report_id':rid3,'part_count':1,'detail_bytes':len(raw.encode()),'detail_sha256':digest3,'version':'synthetic','status':'RESEARCH_ONLY','research_only':True,'execution_permission':False}
p3={'generated_at':'synthetic-1','report_id':rid3,'commit_sha':head,'production_diagnostics':{'source_fingerprint':source},'financial_econometrics':manifest,'perf_publication_v103':{'run_id':4,'attempt':1,'head_sha':head,'request_id':req3}}
def direct(parent,denied=None):
 return db.run("UPDATE public.portfolio_db SET performance_attribution='"+json.dumps(parent)+"'::jsonb;",role='service_role',denied=denied)
direct(p3,denied='P0001') # No seal.
require(db.run(f"SELECT public.stage_econometrics_chunk_v133(1,'{rid3}',0,'{raw}','{digest3}');",role='service_role')=='t','actual stage')
require(db.run("SELECT public.seal_econometrics_report_v135(1,'"+json.dumps(manifest)+"'::jsonb);",role='service_role')=='t','actual seal')
wrong={**p3,'perf_publication_v103':{**p3['perf_publication_v103'],'attempt':2}}
direct(wrong,denied='P0001')
require(db.run("SELECT public.finalize_econometrics_report_v135(1,'[]'::jsonb,NULL,NULL,NULL,'"+json.dumps(p3)+"'::jsonb);",role='service_role')=='t','actual sealed publisher allowed')
db.run(old_success,role='service_role',denied='P0001')
require(receipt(run=4,request=req3,report=rid3,detail=digest3),'strict receipt')
require(json.loads(db.run(old_success,role='service_role'))['outcome']=='success','legacy status cannot skip active receipt')
# V110 returns the same receipt in the transaction that verifies the active parent.
db.run((root/'sql/perf_publication_proof_v110.sql').read_text())
def proof(request=req3,run=4,attempt=1,sha=head,role='service_role',denied=None):
 return db.run(f"SELECT public.perf_complete_publication_v110('{request}',{run},{attempt},'{sha}',clock_timestamp());",role=role,denied=denied)
for role in ('anon','authenticated'):proof(role=role,denied='42501')
proof(request=req,denied='P0001')
proof(attempt=2,denied='P0001')
proof(sha='d'*40,denied='P0001')
v110=json.loads(proof())
require(v110['state']=='COMPLETED' and v110['publication_proof']=={'request_id':req3,'run_id':4,'attempt':1,'head_sha':head,'report_id':rid3,'source_fingerprint':source,'detail_sha256':digest3},'exact owner readback projection')
print('PERF_V110_ATOMIC_PROOF_PASS')
require(call('release',4),'normal claim release')
direct({**p3,'generated_at':'stale-after-release'},denied='P0001')
db.run("UPDATE public.portfolio_db SET performance_attribution=NULL;",role='service_role')
proof(denied='P0001')
# Recovery is a distinct, restricted observer permission; no timeout unlock.
db.run('CREATE ROLE perf_recovery_observer_v103 NOLOGIN NOSUPERUSER NOBYPASSRLS;')
db.run((root/'sql/perf_publisher_recovery_v103.sql').read_text())
# F03: historical success remains immutable after legitimate parent invalidation.
db.run((root/'sql/perf_completed_history_v111.sql').read_text())
def historical(request=req3,run=4,attempt=1,sha=head,role='service_role',denied=None):
 return db.run(f"SELECT public.perf_read_completed_v111('{request}',{run},{attempt},'{sha}',clock_timestamp());",role=role,denied=denied)
for role in ('anon','authenticated'):historical(role=role,denied='42501')
historical(request=req,denied='P0001')
historical(attempt=2,denied='P0001')
v111=json.loads(historical())
require(v111['state']=='COMPLETED' and v111['outcome']=='success' and v111['publication_state']=='SUPERSEDED_OR_INVALIDATED' and 'publication_proof' not in v111,'historical success without current proof')
require(db.run("SELECT outcome FROM public.perf_report_control_v102;")=='success','historical status does not mutate terminal evidence')
print('PERF_V111_HISTORICAL_PROOF_PASS')

require(call('claim',5),'interrupted publisher fixture')
require(not call('release',5),'legacy release without receipt cannot unlock')
db.run("UPDATE public.perf_publisher_claim_v103 SET owner_run=NULL,owner_attempt=NULL,owner_head=NULL;",role='service_role',denied='42501')
db.run("UPDATE public.perf_report_control_v102 SET state='IDLE';",role='service_role',denied='42501')
db.run("INSERT INTO public.perf_publication_receipt_v103(run_id,attempt,head_sha,report_id,source_fingerprint,detail_sha256) VALUES(5,1,'"+head+"','"+rid+"','"+source+"','"+digest+"');",role='service_role',denied='42501')

def recover(run=5,attempt=1,sha=head,status='failure',stamp='clock_timestamp()',role='perf_recovery_observer_v103',denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_recover_publisher_v103({run},{attempt},'{sha}','{status}',{stamp});",denied=denied)=='t'
for role in ('anon','authenticated','service_role'):recover(role=role,denied='42501')
require(not recover(status='in_progress'),'nonterminal evidence rejected')
require(not recover(attempt=2),'different attempt rejected')
require(not recover(stamp="clock_timestamp()-interval '1 day'"),'stale evidence rejected')
require(not recover(stamp="clock_timestamp()+interval '1 day'"),'future evidence rejected')
require(not call('claim',6),'failed evidence does not unlock')
require(recover(),'exact terminal recovery')
require(not recover(),'no recovery replay')
require(not call('claim',5),'old execution cannot claim again')
require(call('claim',6),'next publisher can acquire')
direct({**p3,'perf_publication_v103':{'run_id':5,'attempt':1,'head_sha':head,'request_id':None}},denied='P0001')
db.run("SET ROLE perf_recovery_observer_v103; DELETE FROM public.perf_publisher_recovery_events_v103;",denied='42501')
require(db.run('SELECT count(*) FROM public.perf_publisher_recovery_events_v103;')=='1','recovery history preserved')
print('PERF_V103_STRICT_FENCE_RECOVERY_PASS')

# V110 strict admission: ordinary publishers and control reservation exclude one another.
db.run((root/'sql/perf_publisher_admission_v110.sql').read_text())
req4='12345678-1234-1234-1234-123456789ac1'
# Synthetic later failed attempt; the prior successful active parent was invalidated.
db.run(f"SELECT public.perf_report_transition_v102('observe','{req3}',4,2,'{head}',clock_timestamp(),'failure',NULL);",role='service_role')
db.run("UPDATE public.perf_report_control_v102 SET finished_at=clock_timestamp()-interval '11 minutes';")
reserve4=f"SELECT public.perf_report_transition_v102('reserve','{req4}');"
db.run(reserve4,role='service_role',denied='P0001') # run 6 owns the publisher lock
require(recover(run=6),'terminal recovery of synthetic run 6')
require(json.loads(db.run(reserve4,role='service_role'))['admitted'] is True,'controller reserves free publisher')
require(not call('claim',7),'ordinary publisher cannot bypass reserved controller')
def claim_v110(request=req4,run=8,attempt=1,sha=head,created='clock_timestamp()',observed='clock_timestamp()',role='service_role',denied=None):
 return db.run(f"SELECT public.perf_claim_controller_v110('{request}',{run},{attempt},'{sha}',{created},{observed});",role=role,denied=denied)=='t'
for role in ('anon','authenticated'):claim_v110(role=role,denied='42501')
controller_claim(request=req4,run=8,denied='42501')
require(not claim_v110(request=req3),'wrong reserved request')
require(not claim_v110(created="clock_timestamp()-interval '1 day'"),'stale GitHub creation')
require(not claim_v110(observed="clock_timestamp()+interval '1 day'"),'future observation')
require(db.run("SELECT state FROM public.perf_report_control_v102;")=='RESERVED','denial leaves reservation unchanged')
require(claim_v110(),'controller claims before gateway tracks')
require(db.run("SELECT state FROM public.perf_report_control_v102;")=='TRACKED','atomic observation and claim')
require(not claim_v110(),'duplicate claim blocked')
require(not call('claim',7),'ordinary claim blocked during tracked controller')
require(not call('release',8),'no receipt cannot release')
require(recover(run=8),'observer can recover terminal worker')
require(not call('claim',7),'tracked reservation remains until terminal observation')
db.run(f"SELECT public.perf_report_transition_v102('observe','{req4}',8,1,'{head}',clock_timestamp(),'failure',NULL);",role='service_role')
require(call('claim',7),'ordinary publisher admitted after terminal observation')
print('PERF_V110_MUTUAL_ADMISSION_PASS')

# V110 normal no-publication exits are distinct from recovery and receipt release.
db.run((root/'sql/perf_publisher_noop_v110.sql').read_text())
def noop(run=7,attempt=1,sha=head,reason='FRESH_SKIP',role='service_role',denied=None):
 return db.run(f"SELECT public.perf_release_noop_v110({run},{attempt},'{sha}','{reason}');",role=role,denied=denied)=='t'
for role in ('anon','authenticated'):noop(role=role,denied='42501')
db.run("SET ROLE perf_recovery_observer_v103; SELECT public.perf_release_noop_v110(7,1,'"+head+"','FRESH_SKIP');",denied='42501')
require(not noop(run=8),'wrong owner')
require(not noop(attempt=2),'wrong attempt')
require(not noop(reason='timeout'),'unknown reason')
require(not call('release',7),'ordinary release still requires receipt')
require(noop(),'explicit fresh skip releases exact claim')
require(not noop(),'replay denied')
require(not call('claim',7),'same execution cannot reacquire')
require(call('claim',9),'next ordinary publisher can acquire')
require(noop(run=9,reason='DIAGNOSTICS_ONLY'),'diagnostics clean exit')
require(db.run("SELECT count(*) FROM public.perf_publisher_noop_events_v110;")=='2','separate noop journal')
db.run("SELECT * FROM public.perf_publisher_noop_events_v110;",role='service_role',denied='42501')
db.run("DELETE FROM public.perf_publisher_noop_events_v110;",role='service_role',denied='42501')
require(call('claim',10),'new publication attempt')
bound={**p3,'perf_publication_v103':{'run_id':10,'attempt':1,'head_sha':head,'request_id':None}}
direct(bound)
require(not noop(run=10),'active parent bound to run cannot claim no publication')
require(recover(run=10),'only separate terminal recovery can clear ambiguous run')
print('PERF_V110_NOOP_RELEASE_PASS')

# Terminal recovery updates a tracked request and its lock atomically.
db.run((root/'sql/perf_publisher_recovery_v110.sql').read_text())
req5='12345678-1234-1234-1234-123456789ac2'
db.run("UPDATE public.perf_report_control_v102 SET finished_at=clock_timestamp()-interval '11 minutes';")
db.run(f"SELECT public.perf_report_transition_v102('reserve','{req5}');",role='service_role')
require(claim_v110(request=req5,run=11),'new tracked controller')
def recover_v110(run=11,attempt=1,sha=head,status='failure',stamp='clock_timestamp()',role='perf_recovery_observer_v103',denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_recover_publisher_v110({run},{attempt},'{sha}','{status}',{stamp});",denied=denied)=='t'
for role in ('anon','authenticated','service_role'):recover_v110(role=role,denied='42501')
recover(run=11,denied='42501')
require(not recover_v110(status='success'),'success without exact receipt remains blocked')
require(not recover_v110(attempt=2),'wrong terminal attempt')
require(not recover_v110(stamp="clock_timestamp()-interval '1 day'"),'stale evidence')
require(db.run("SELECT state FROM public.perf_report_control_v102;")=='TRACKED','unverified evidence preserves request')
require(recover_v110(),'exact failed terminal recovery')
require(db.run("SELECT state||':'||outcome FROM public.perf_report_control_v102;")=='COMPLETED:failure','terminal state synchronized')
require(not recover_v110(),'replay denied')
require(call('claim',12),'subsequent ordinary publisher admitted')
require(recover_v110(run=12),'ordinary recovery remains supported')
print('PERF_V110_ATOMIC_RECOVERY_PASS')

# V111: canonical finalize only, and committed != verified. Roles have no direct table access.
db.run("CREATE ROLE perf_publication_writer_v111 NOLOGIN NOSUPERUSER NOBYPASSRLS; CREATE ROLE perf_publication_verifier_v111 NOLOGIN NOSUPERUSER NOBYPASSRLS;")
db.run((root/'sql/perf_publication_integrity_v111.sql').read_text())
require(call('claim',13),'V111 ordinary claim')
rid13='12345678-1234-1234-1234-123456789ac3'
m13={**manifest,'report_id':rid13}
p13={**p3,'generated_at':'synthetic-13','report_id':rid13,'financial_econometrics':m13,'perf_publication_v103':{'run_id':13,'attempt':1,'head_sha':head,'request_id':None}}
require(db.run(f"SELECT public.stage_econometrics_chunk_v133(1,'{rid13}',0,'{raw}','{digest3}');",role='service_role')=='t','restricted stage still works')
require(db.run("SELECT public.seal_econometrics_report_v135(1,'"+json.dumps(m13)+"'::jsonb);",role='service_role')=='t','restricted seal still works')
direct(p13,denied='P0001')
db.run("SELECT public.finalize_econometrics_report_v135(1,NULL,NULL,NULL,NULL,'{}');",role='service_role',denied='42501')
receipt(run=13,report=rid13,detail=digest3,denied='42501')
def finalize111(report=p13,ledger="'[]'::jsonb",role='perf_publication_writer_v111',denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_finalize_publication_v111(1,{ledger},NULL,NULL,'synthetic-1','{json.dumps(report)}'::jsonb);",denied=denied)=='t'
# The prior report in this fixture was run 10, with generated_at synthetic-1.
for role in ('anon','authenticated','service_role','perf_publication_verifier_v111'):finalize111(role=role,denied='42501')
require(not finalize111(ledger="'[1]'::jsonb"),'stale source CAS refused')
require(db.run("SELECT count(*) FROM public.perf_publication_commits_v111;")=='0','failed CAS no committed journal')
require(finalize111(),'canonical exact CAS')
require(db.run("SELECT count(*) FROM public.perf_publication_commits_v111;")=='1','durable commit evidence')
require(db.run("SELECT count(*) FROM public.perf_publication_readbacks_v111;")=='0','committed is not verified')
def state111(run=13):
 return json.loads(db.run(f"SELECT public.perf_publication_state_v111({run},1,'{head}');",role='service_role'))
require(state111()=={'state':'COMMITTED_UNVERIFIED','current_parent_matches':True},'durable unverified state')
require(state111(12)['state']=='NO_COMMIT','no unrelated evidence')
require(finalize111(),'exact idempotent finalize')
db.run("UPDATE public.portfolio_db SET performance_attribution=NULL;",role='service_role')
require(not finalize111(),'committed report cannot be resurrected')
db.run(f"SELECT public.perf_release_noop_v110(13,1,'{head}','FRESH_SKIP');",role='service_role',denied='P0001')
require(state111()=={'state':'COMMITTED_UNVERIFIED','current_parent_matches':False},'invalidation preserves unverified commit')
require(recover_v110(run=13),'explicit terminal recovery of invalidated commit')
require(call('claim',14),'next publisher can acquire')
rid14='12345678-1234-1234-1234-123456789ac4'
m14={**m13,'report_id':rid14}
p14={**p13,'generated_at':'synthetic-14','report_id':rid14,'financial_econometrics':m14,'perf_publication_v103':{'run_id':14,'attempt':1,'head_sha':head,'request_id':None}}
require(db.run(f"SELECT public.stage_econometrics_chunk_v133(1,'{rid14}',0,'{raw}','{digest3}');",role='service_role')=='t','stage replacement')
require(db.run("SELECT public.seal_econometrics_report_v135(1,'"+json.dumps(m14)+"'::jsonb);",role='service_role')=='t','seal replacement')
require(db.run(f"SET ROLE perf_publication_writer_v111; SELECT public.perf_finalize_publication_v111(1,'[]'::jsonb,NULL,NULL,NULL,'{json.dumps(p14)}'::jsonb);")=='t','replacement canonical CAS')

require(not call('release',14),'no verification cannot release')
def verify111(run=14,role='perf_publication_verifier_v111',denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_verify_committed_v111({run},1,'{head}');",denied=denied)=='t'
for role in ('anon','authenticated','service_role','perf_publication_writer_v111'):verify111(role=role,denied='42501')
require(not verify111(run=12),'foreign run denied')
# Exact source identity also checked after commit; no receipt if data changed.
db.run("UPDATE public.portfolio_db SET ledger_data='[1]'::jsonb;",role='service_role')
require(not verify111(),'changed source blocks readback')
db.run("UPDATE public.portfolio_db SET ledger_data='[]'::jsonb;",role='service_role')
require(verify111(),'separate verifier recomputes actual full detail')
require(verify111(),'idempotent verifier receipt')
require(state111(14)=={'state':'VERIFIED','current_parent_matches':True},'durable verified state')
require(call('release',14),'verified claim release')
db.run("DELETE FROM public.perf_publication_readbacks_v111;",role='service_role',denied='42501')
db.run("UPDATE public.portfolio_db SET performance_attribution=NULL;",role='service_role')
require(db.run("SELECT count(*) FROM public.perf_publication_commits_v111;")=='2','invalidation preserves commit evidence')
require(db.run("SELECT count(*) FROM public.perf_publication_permit_v111;")=='0','no orphan permit')
print('PERF_V111_CANONICAL_PUBLICATION_PASS')

# V112 reconciliation: separately authorized observer and approver; no timeout unlock.
db.run("CREATE ROLE perf_reconcile_approver_v112 NOLOGIN NOSUPERUSER NOBYPASSRLS;")
db.run((root/'sql/perf_reconciliation_v112.sql').read_text())
req6='12345678-1234-1234-1234-123456789ac5'
req7='12345678-1234-1234-1234-123456789ac6'
prop='12345678-1234-1234-1234-123456789ad1'
prop2='12345678-1234-1234-1234-123456789ad2'
prop3='12345678-1234-1234-1234-123456789ad3'
ev='e'*64
db.run("UPDATE public.perf_report_control_v102 SET finished_at=clock_timestamp()-interval '11 minutes';")
def reserve112(request):
 return json.loads(db.run(f"SELECT public.perf_report_transition_v102('reserve','{request}');",role='service_role'))['admitted']
require(reserve112(req6),'reserve orphan')
def propose112(proposal=prop,request=req6,kind='RETIRE_UNOBSERVED',args="NULL,NULL,NULL,NULL,NULL",role='perf_recovery_observer_v103',denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_propose_reconcile_v112('{proposal}','{request}','{kind}','{ev}',{args});",denied=denied)=='t'
def approve112(proposal=prop,request=req6,evidence=ev,role='perf_reconcile_approver_v112',denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_approve_reconcile_v112('{proposal}','{request}','{evidence}');",denied=denied)=='t'
require(not propose112(),'recent orphan not eligible')
db.run("UPDATE public.perf_report_control_v102 SET reserved_at=clock_timestamp()-interval '11 minutes';")
require(not call('claim',15),'age alone cannot unlock')
for role in ('anon','authenticated','service_role','perf_reconcile_approver_v112'):propose112(role=role,denied='42501')
for role in ('anon','authenticated','service_role','perf_recovery_observer_v103'):approve112(role=role,denied='42501')
require(propose112(),'observer submits exact snapshot')
require(not approve112(evidence='d'*64),'wrong evidence')
require(not call('claim',15),'proposal alone cannot unlock')
require(approve112(),'separate approval retires orphan')
require(not approve112(),'replay denied')
require(db.run("SELECT state FROM public.perf_report_control_v102;")=='IDLE','retired without synthetic rejection')
require(not claim_v110(request=req6,run=15),'late worker cannot claim retired request')
db.run(f"SELECT public.perf_report_transition_v102('observe','{req6}',15,1,'{head}',clock_timestamp(),NULL,NULL);",role='service_role',denied='P0001')
require(not reserve112(req6),'retired request cannot be reused')
db.run(f"SELECT public.perf_report_transition_v102('reserve','{req7}');",role='service_role',denied='P0001')
db.run("UPDATE public.perf_reconcile_resolutions_v112 SET resolved_at=clock_timestamp()-interval '11 minutes';")
require(reserve112(req7),'new request after cooldown')
# A late run between proposal and approval must invalidate the snapshot.
db.run("UPDATE public.perf_report_control_v102 SET reserved_at=clock_timestamp()-interval '11 minutes';")
require(propose112(proposal=prop2,request=req7),'orphan proposal before late observation')
db.run(f"SELECT public.perf_report_transition_v102('observe','{req7}',16,1,'{head}',clock_timestamp(),NULL,NULL);",role='service_role')
require(not approve112(proposal=prop2,request=req7),'late run invalidates proposal')
require(not call('claim',17),'tracked orphan still blocks ordinary publisher')
require(propose112(proposal=prop3,request=req7,kind='CLOSE_TERMINAL_NO_CLAIM',args=f"16,1,'{head}','failure',clock_timestamp()"),'exact terminal without claim')
require(approve112(proposal=prop3,request=req7),'close tracked request without claim')
require(db.run("SELECT state||':'||outcome FROM public.perf_report_control_v102;")=='COMPLETED:failure','terminal outcome preserved')
require(db.run("SELECT count(*) FROM public.perf_reconcile_resolutions_v112;")=='2','immutable resolution history')
db.run("DELETE FROM public.perf_reconcile_resolutions_v112;",role='service_role',denied='42501')
require(call('claim',17),'ordinary publisher available after terminal reconciliation')
require(recover_v110(run=17),'ordinary recovery unaffected')
print('PERF_V112_DUAL_RECONCILIATION_PASS')

# GitHub success alone is not publication proof; explicit retirement records uncertainty.
req8='12345678-1234-1234-1234-123456789ac7'
prop4='12345678-1234-1234-1234-123456789ad4'
db.run("UPDATE public.perf_reconcile_resolutions_v112 SET resolved_at=clock_timestamp()-interval '11 minutes'; UPDATE public.perf_report_control_v102 SET finished_at=clock_timestamp()-interval '11 minutes';")
require(reserve112(req8),'reserve next request')
db.run(f"SELECT public.perf_report_transition_v102('observe','{req8}',18,1,'{head}',clock_timestamp(),NULL,NULL);",role='service_role')
require(propose112(proposal=prop4,request=req8,kind='CLOSE_TERMINAL_NO_CLAIM',args=f"18,1,'{head}','success',clock_timestamp()"),'success terminal witness without receipt')
require(approve112(proposal=prop4,request=req8),'explicit unconfirmed retirement')
require(db.run(f"SELECT resolution FROM public.perf_reconcile_resolutions_v112 WHERE request_id='{req8}';")=='TERMINAL_PUBLICATION_UNCONFIRMED','no fabricated success')
require(db.run("SELECT state FROM public.perf_report_control_v102;")=='IDLE','unconfirmed publication not marked completed')
require(not claim_v110(request=req8,run=18),'retired tracked run cannot claim')
print('PERF_V112_UNCONFIRMED_TERMINAL_PASS')

# V113 installation freezes new admissions, but not the completion of existing exact claims.
db.run((root/'sql/perf_deployment_iam_v113.sql').read_text())
require(db.run("SELECT frozen FROM public.perf_deployment_state_v113;")=='t','default frozen')
db.run(f"SELECT public.perf_publisher_transition_v103('claim',19,1,'{head}');",role='service_role',denied='P0001')
db.run("UPDATE public.perf_reconcile_resolutions_v112 SET resolved_at=clock_timestamp()-interval '11 minutes';")
req9='12345678-1234-1234-1234-123456789ac8'
db.run(f"SELECT public.perf_report_transition_v102('reserve','{req9}');",role='service_role',denied='P0001')
db.run("UPDATE public.perf_deployment_state_v113 SET frozen=false;",role='service_role',denied='42501')
db.run("UPDATE public.perf_deployment_state_v113 SET frozen=false;") # disposable fixture only
db.run((root/'sql/perf_verifier_remediation_v115.sql').read_text())
require(call('claim',19),'ordinary claim after reviewed thaw')
rid19='12345678-1234-1234-1234-123456789ac9'
m19={**m13,'report_id':rid19}
p19={**p13,'generated_at':'synthetic-19','report_id':rid19,'financial_econometrics':m19,'perf_publication_v103':{'run_id':19,'attempt':1,'head_sha':head,'request_id':None}}
require(db.run(f"SELECT public.stage_econometrics_chunk_v133(1,'{rid19}',0,'{raw}','{digest3}');",role='service_role')=='t','stage')
require(db.run("SELECT public.seal_econometrics_report_v135(1,'"+json.dumps(m19)+"'::jsonb);",role='service_role')=='t','seal')
require(db.run(f"SET ROLE perf_publication_writer_v111; SELECT public.perf_finalize_publication_v111(1,'[]'::jsonb,NULL,NULL,NULL,'{json.dumps(p19)}'::jsonb);")=='t','restricted writer')
require(not call('release',19),'cannot release unverified commit')
# N01/N03: discover only the exact pending commit, and retain a successful current
# commit until the separated verifier takes it. No observer/forwarding credential.
def pending115(role='perf_publication_verifier_v111',denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_pending_verification_v115();",denied=denied)
for role in ('anon','authenticated','service_role','perf_publication_writer_v111','perf_recovery_observer_v103','perf_reconcile_approver_v112'):
 pending115(role,denied='42501')
require(json.loads(pending115())=={'run_id':19,'attempt':1,'head_sha':head},'exact pending discovery')
require(not recover_v110(run=19,status='success'),'observer cannot discard verifiable commit')
require(not call('claim',21),'unverified commit still blocks subsequent ordinary publication')

db.run("UPDATE public.perf_deployment_state_v113 SET frozen=true;")
def verify113(role='perf_publication_verifier_v111',run=19,stamp="clock_timestamp()",denied=None):
 return db.run(f"SET ROLE {role}; SELECT public.perf_verify_release_v113({run},1,'{head}',{stamp});",denied=denied)=='t'
for role in ('anon','authenticated','service_role','perf_publication_writer_v111','perf_recovery_observer_v103','perf_reconcile_approver_v112'):
 verify113(role=role,denied='42501')
verify111(run=19,denied='42501')
require(not verify113(stamp="clock_timestamp()-interval '1 day'"),'stale terminal witness')
require(verify113(),'independent verify and release while frozen')
require(not verify113(),'replay denied')
require(state111(19)['state']=='VERIFIED','durable verified journal')
require(db.run("SELECT owner_run IS NULL FROM public.perf_publisher_claim_v103;")=='t','released')
print('PERF_V113_FROZEN_IAM_PASS')
require(pending115()=='','no pending commit after independent release')
db.run("UPDATE public.perf_deployment_state_v113 SET frozen=false;")
def publish115(run,prior,request=None):
 rid=f'12345678-1234-1234-1234-12345678b{run:03d}'
 m={**m19,'report_id':rid}
 report={**p19,'generated_at':f'synthetic-{run}','report_id':rid,'financial_econometrics':m,'perf_publication_v103':{'run_id':run,'attempt':1,'head_sha':head,'request_id':request}}
 require(db.run(f"SELECT public.stage_econometrics_chunk_v133(1,'{rid}',0,'{raw}','{digest3}');",role='service_role')=='t','stage next')
 require(db.run("SELECT public.seal_econometrics_report_v135(1,'"+json.dumps(m)+"'::jsonb);",role='service_role')=='t','seal next')
 require(db.run(f"SET ROLE perf_publication_writer_v111; SELECT public.perf_finalize_publication_v111(1,'[]'::jsonb,NULL,NULL,{prior},'{json.dumps(report)}'::jsonb);")=='t','finalize next')
 return report
require(call('claim',21),'next ordinary publisher after independent verifier')
publish115(21,"'synthetic-19'")
require(verify113(run=21),'second independent verification')
require(call('claim',22),'next ordinary publisher after second verification')
publish115(22,"'synthetic-21'")
require(recover_v110(run=22,status='failure'),'real failed terminal can be retired explicitly')
require(state111(22)['state']=='TERMINAL_UNVERIFIED','retired commit is not verified or retryable')
require(not verify113(run=22),'retired commit cannot issue false receipt')
# N02: actual controller proof requires full current source hash, not metadata alone.
req10='12345678-1234-1234-1234-123456789ac9'
db.run("UPDATE public.perf_reconcile_resolutions_v112 SET resolved_at=clock_timestamp()-interval '11 minutes';")
require(reserve112(req10),'reserve V115 controller')
require(claim_v110(request=req10,run=23),'exact controller claim')
publish115(23,"'synthetic-22'",req10)
require(verify113(run=23),'controller verified with new proof path')
require(json.loads(historical(request=req10,run=23))['publication_state']=='ACTIVE','full verified current proof')
db.run("UPDATE public.portfolio_db SET ledger_data='[1]'::jsonb;",role='service_role')
h=json.loads(historical(request=req10,run=23))
require(h['state']=='COMPLETED' and h['outcome']=='success' and h['publication_state']=='SUPERSEDED_OR_INVALIDATED' and 'publication_proof' not in h,'source drift suppresses current proof without rewriting success')
require(state111(23)['state']=='VERIFIED','historical verification survives source drift')
print('PERF_V115_VERIFIER_CONTINUITY_AND_CURRENT_PROOF_PASS')


# Rehearse fresh installation atomically, independent of incremental fixture order.
# Existing roles are cluster-wide disposable fixture roles. No production access.
db.run("CREATE DATABASE perf_v113_rollout_disposable;")
db.cmd[-1]='perf_v113_rollout_disposable'
require(db.run('SELECT current_database();')=='perf_v113_rollout_disposable','wrong rollout database')
db.run("CREATE TABLE public.portfolio_db(id bigint PRIMARY KEY, ledger_data jsonb,history_data jsonb,attribution_benchmark_policy jsonb,performance_attribution jsonb); GRANT SELECT,UPDATE ON public.portfolio_db TO service_role; INSERT INTO public.portfolio_db VALUES(1,'[]',NULL,NULL,'{\"generated_at\":\"legacy\"}'); CREATE SCHEMA attribution_detail_private; GRANT USAGE ON SCHEMA attribution_detail_private TO service_role,authenticated; CREATE TABLE attribution_detail_private.econometrics_latest(row_id bigint,report_id uuid,detail jsonb);")
for name in ('attribution_report_chunked_v133.sql','attribution_report_sealed_v135.sql'):
 db.run((root/'sql'/name).read_text())
import sys
sys.path.insert(0,str(root/'scripts'))
from perf_deployment_plan_v113 import reviewed_stack
plan=reviewed_stack(root)
require(len(plan['manifest'])==14,'exact stack inventory')
baseline_sql="""SELECT jsonb_build_object(
 'perf_relations',(SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace AND relname LIKE 'perf_%'),
 'perf_functions',(SELECT count(*) FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname LIKE 'perf_%'),
 'legacy_finalize',has_function_privilege('service_role','public.finalize_econometrics_report_v135(bigint,jsonb,jsonb,jsonb,text,jsonb)','EXECUTE'),
 'raw_chunks',has_table_privilege('service_role','attribution_detail_private.econometrics_chunks','INSERT'),
 'parent',(SELECT encode(sha256(convert_to(performance_attribution::text,'UTF8')),'hex') FROM public.portfolio_db WHERE id=1));"""
before=db.run(baseline_sql)
db.run("BEGIN;\n"+plan['body']+"\nSELECT 1/0;\nCOMMIT;",denied='22012')
require(db.run(baseline_sql)==before,'late migration fault rolls back schema, ACL and parent')
db.run("BEGIN;\n"+plan['body']+"\nROLLBACK;")
require(db.run(baseline_sql)==before,'explicit rollback restores prior state')
# Real legacy sealed finalize remains functional after rollback.
require(db.run(f"SELECT public.stage_econometrics_chunk_v133(1,'{rid19}',0,'{raw}','{digest3}');",role='service_role')=='t','legacy stage after rollback')
require(db.run("SELECT public.seal_econometrics_report_v135(1,'"+json.dumps(m19)+"'::jsonb);",role='service_role')=='t','legacy seal after rollback')
require(db.run("SELECT public.finalize_econometrics_report_v135(1,'[]',NULL,NULL,'legacy','"+json.dumps(p19)+"'::jsonb);",role='service_role')=='t','legacy finalize after rollback')
parent_before=db.run("SELECT encode(sha256(convert_to(performance_attribution::text,'UTF8')),'hex') FROM public.portfolio_db WHERE id=1;")
db.run("BEGIN;\n"+plan['body']+"\nCOMMIT;")
require(db.run("SELECT frozen FROM public.perf_deployment_state_v113;")=='t','atomic install defaults frozen')
require(db.run("SELECT encode(sha256(convert_to(performance_attribution::text,'UTF8')),'hex') FROM public.portfolio_db WHERE id=1;")==parent_before,'migration preserves existing parent')
db.run(f"SELECT public.perf_publisher_transition_v103('claim',20,1,'{head}');",role='service_role',denied='P0001')
db.run("SELECT public.finalize_econometrics_report_v135(1,NULL,NULL,NULL,NULL,'{}');",role='service_role',denied='42501')
print('PERF_V113_ATOMIC_INSTALL_ROLLBACK_PASS')
