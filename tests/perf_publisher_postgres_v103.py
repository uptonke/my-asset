"""Disposable PostgreSQL test for the isolated V103 coordination primitive."""
import argparse, os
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
