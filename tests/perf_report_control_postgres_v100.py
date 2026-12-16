"""Disposable PostgreSQL admission, ACL and CAS regression (no live DB)."""
import argparse, os, json
from concurrent.futures import ThreadPoolExecutor
from aos_postgres_acceptance_v110b1 import DBTest, require, DB

p=argparse.ArgumentParser();p.add_argument('--port',type=int,required=True);a=p.parse_args()
require(os.getenv('AOS_DISPOSABLE_DB')=='1','disposable CI only')
db=DBTest(a.port)
require(db.run('SELECT current_database();')==DB,'wrong database')
db.file('sql/perf_report_control_v100.sql')
f='public.perf_report_transition_v100'
def call(action,id=None,run=None,outcome=None,role='service_role'):
    vals=[action,id,run,outcome]
    args=','.join('NULL' if v is None else "'"+str(v)+"'" for v in vals)
    return json.loads(db.run(f'SELECT {f}({args});',role=role))
for role in ('anon','authenticated'):
    db.run(f"SELECT {f}('get');",role=role,denied='42501')
    db.run('SELECT * FROM public.perf_report_control_v100;',role=role,denied='42501')
ids=['00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002']
with ThreadPoolExecutor(max_workers=2) as pool:
    out=list(pool.map(lambda i:call('reserve',i),ids))
require(sum(v['admitted'] for v in out)==1,'duplicate admission')
rid=call('get')['request_id'];other=next(i for i in ids if i!=rid)
require(call('reserve',other)['admitted'] is False,'ambiguous reservation must block')
db.run(f"SELECT {f}('track','{other}',123,NULL);",role='service_role',denied='P0001')
require(call('track',rid,123)['state']=='TRACKED','track')
db.run(f"SELECT {f}('finish','{rid}',124,'success');",role='service_role',denied='P0001')
require(call('finish',rid,123,'success')['state']=='COMPLETED','finish')
require(call('reserve',other)['admitted'] is False,'cooldown')
db.run("UPDATE public.perf_report_control_v100 SET finished_at=clock_timestamp()-interval '11 minutes';")
require(call('reserve',other)['admitted'] is True,'later request')
print('PERF_REPORT_CONTROL_POSTGRES_PASS')
