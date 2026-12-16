"""Disposable PostgreSQL test for the isolated V103 coordination primitive."""
import argparse, os, json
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

