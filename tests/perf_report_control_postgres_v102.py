"""Disposable PostgreSQL V102 migration, ACL, recovery and attempt CAS."""
import argparse,os,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from aos_postgres_acceptance_v110b1 import DBTest,require,DB
p=argparse.ArgumentParser();p.add_argument('--port',type=int,required=True);a=p.parse_args()
require(os.getenv('AOS_DISPOSABLE_DB')=='1','disposable CI only')
db=DBTest(a.port);require(db.run('SELECT current_database();')==DB,'wrong database')
db.run('CREATE DATABASE perf_v102_disposable;')
db.cmd[-1]='perf_v102_disposable'
require(db.run('SELECT current_database();')=='perf_v102_disposable','wrong database')
sql=(Path(__file__).resolve().parents[1]/'sql/perf_report_control_v102.sql').read_text()
db.run('CREATE TABLE public.perf_report_control_v100(dummy int);')
db.run(sql,denied='P0001')
db.run('DROP TABLE public.perf_report_control_v100;') # disposable fixture only
db.run('CREATE TABLE public.perf_report_control_v102(dummy int);')
db.run(sql,denied='P0001')
db.run('DROP TABLE public.perf_report_control_v102;')
# Default grant to an unapproved role must fail, not be silently inherited.
db.run("CREATE ROLE perf_v102_extra NOLOGIN; ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO perf_v102_extra;")
db.run(sql,denied='P0001')
db.run("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE SELECT ON TABLES FROM perf_v102_extra; DROP ROLE perf_v102_extra;")
db.run('GRANT service_role TO authenticated;')
try:
 db.run(sql,denied='P0001')
finally:
 db.run('REVOKE service_role FROM authenticated;')
db.run(sql)
f='public.perf_report_transition_v102';table='public.perf_report_control_v102';events='public.perf_report_events_v102'
def call(action,request=None,run=None,attempt=None,head=None,observed=None,outcome=None,rejection=None,role='service_role'):
 vals=[action,request,run,attempt,head,observed,outcome,rejection]
 args=','.join('NULL' if x is None else "'"+str(x)+"'" for x in vals)
 return json.loads(db.run(f'SELECT {f}({args});',role=role))
for role in ('anon','authenticated'):
 db.run(f"SELECT {f}('get');",role=role,denied='42501')
 db.run(f'SELECT * FROM {table};',role=role,denied='42501')
 db.run(f'SELECT * FROM {events};',role=role,denied='42501')
ids=['00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002']
with ThreadPoolExecutor(max_workers=2) as pool: out=list(pool.map(lambda i:call('reserve',i),ids))
require(sum(x['admitted'] for x in out)==1,'duplicate reserve')
v=call('get');rid=v['request_id'];other=next(x for x in ids if x!=rid)
require(call('reserve',other)['admitted'] is False,'reserved freeze')
db.run(sql,denied='P0001');require(call('get')['request_id']==rid,'migration must not erase reservation')
head='a'*40;stamp=db.run('SELECT clock_timestamp();')
require(call('observe',rid,123,1,head,stamp,'failure')['state']=='COMPLETED','attempt one')
stamp2=db.run('SELECT clock_timestamp();')
require(call('observe',rid,123,2,head,stamp2)['state']=='TRACKED','attempt two')
stamp3=db.run('SELECT clock_timestamp();')
require(call('observe',rid,123,2,head,stamp3,'success')['outcome']=='success','attempt two terminal')
db.run(f"SELECT {f}('observe','{rid}',123,1,'{head}','{stamp3}','failure',NULL);",role='service_role',denied='P0001')
db.run(f"SELECT {f}('observe','{rid}',124,2,'{head}','{stamp3}','success',NULL);",role='service_role',denied='P0001')
require(int(db.run(f'SELECT count(*) FROM {events};'))==4,'append-only transition history')
db.run(f'DELETE FROM {events};',role='service_role',denied='42501')
require(call('reserve',other)['admitted'] is False,'cooldown')
db.run(f"UPDATE {table} SET finished_at=clock_timestamp()-interval '11 minutes';")
require(call('reserve',rid)['admitted'] is False,'old request replay')
require(call('reserve',other)['admitted'] is True,'new request')
require(call('reject',other,rejection=403)['state']=='REJECTED','explicit rejection')
print('PERF_V102_POSTGRES_PASS')
