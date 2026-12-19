import assert from 'node:assert/strict';
import {createPerfControlV102,createPerfControlV103,createPerfControlV110,createPerfControlV111,createPerfControlV112} from '../supabase/functions/perf-report-control-v100/proxy-v102.mjs';
const owner='00000000-0000-4000-8000-000000000001',rid='00000000-0000-4000-8000-000000000002',head='a'.repeat(40);
const t=Date.parse('2026-12-16T00:00:00Z'),iso=n=>new Date(n).toISOString();
const response=(v,status=200)=>new Response(JSON.stringify(v),{status});
function fixture(version=102){
 let s={state:'IDLE'},clock=t,run={id:123,head_branch:'main',path:'.github/workflows/update-private-performance-attribution.yml',event:'workflow_dispatch',actor:{id:9},triggering_actor:{id:9},display_title:'PERF control '+rid,run_attempt:1,head_sha:head,created_at:iso(t),updated_at:iso(t),status:'queued',conclusion:null};
 const f={posts:0,calls:0,auth:{id:owner,is_anonymous:false},dispatch:'ambiguous',duplicates:false,incomplete:false,failObserve:false,env:{PERF_REPORT_CONTROL_ENABLED:'true',SUPABASE_URL:'https://synthetic.supabase.co',SUPABASE_ANON_KEY:'anon-fixture',SUPABASE_SERVICE_ROLE_KEY:'service-fixture',AGENT_OWNER_UID:owner,PERF_CONTROL_GITHUB_TOKEN:'token-fixture',PERF_CONTROL_GITHUB_ACTOR_ID:'9'}};
 if(version>=103)Object.assign(f.env,{PERF_CONTROL_GITHUB_READ_TOKEN:'read-fixture',PERF_CONTROL_GITHUB_DISPATCH_TOKEN:'dispatch-fixture',PERF_CONTROL_GITHUB_OWNER_ACTOR_ID:'10'});
 f.clock=n=>{clock=n;};f.run=run;f.state=()=>s;
 const fetcher=async(url,opt)=>{
  f.calls++;
  if(version>=103&&url.startsWith('https://api.github.com/'))assert.equal(opt.headers.Authorization,'Bearer '+(url.endsWith('/dispatches')?'dispatch-fixture':'read-fixture'));
  if(url.endsWith('/auth/v1/user'))return response(f.auth);
  if(url.endsWith('/perf_verify_publication_v103'))throw Error('separate proof RPC prohibited');
  const historical=url.endsWith('/perf_read_completed_v111');
  const complete=url.endsWith('/perf_complete_publication_v103')||url.endsWith('/perf_complete_publication_v110');
  if(historical){
   const p=JSON.parse(opt.body);
   assert.equal(p.p_request,s.request_id);assert.equal(p.p_run,s.run_id);assert.equal(p.p_attempt,s.attempt);
   if(f.historyError)return response({},503);
   return response({...s,publication_state:f.publicationVerified?'ACTIVE':'SUPERSEDED_OR_INVALIDATED',...(f.publicationVerified?{publication_proof:{request_id:rid,run_id:123,attempt:run.run_attempt,head_sha:head,report_id:'00000000-0000-4000-8000-000000000003',source_fingerprint:'b'.repeat(64),detail_sha256:'c'.repeat(64)}}:{})});
  }
  if(complete||url.endsWith('/perf_report_transition_v102')){
   const p=JSON.parse(opt.body);let admitted=false;
   if(complete){
    assert.deepEqual(p,{p_request:rid,p_run:123,p_attempt:run.run_attempt,p_head:head,p_observed:run.updated_at});
    if(f.publicationVerified!==true)return response({},409);
    p.p_action='observe';p.p_outcome='success';
   }else if(version>=103&&p.p_outcome==='success')throw Error('non-atomic success forbidden');
   if(p.p_action==='reserve'&&(s.state==='IDLE'||(version>=111&&s.state==='COMPLETED'&&clock-Date.parse(s.finished_at)>=600000&&p.p_request!==s.request_id))){s={state:'RESERVED',request_id:p.p_request,reserved_at:iso(clock)};admitted=true;}
   if(p.p_action==='observe'){
    if(f.failObserve)return response({},503);
    if(s.request_id!==p.p_request||(s.run_id&&s.run_id!==p.p_run)||(s.attempt&&p.p_attempt<s.attempt))return response({},409);
    s={...s,state:p.p_outcome?'COMPLETED':'TRACKED',run_id:p.p_run,attempt:p.p_attempt,head_sha:p.p_head,observed_at:p.p_observed,outcome:p.p_outcome,finished_at:p.p_outcome?p.p_observed:null};
   }
   if(p.p_action==='reject')s={...s,state:'REJECTED',finished_at:iso(clock),rejection:p.p_rejection};
   return response({...s,admitted,...(complete&&version>=110&&f.proof!==null?{publication_proof:f.proof||{request_id:rid,run_id:123,attempt:run.run_attempt,head_sha:head,report_id:'00000000-0000-4000-8000-000000000003',source_fingerprint:'b'.repeat(64),detail_sha256:'c'.repeat(64)}}:{})});
  }
  if(url.endsWith('/dispatches')){
   f.posts++;assert.deepEqual(JSON.parse(opt.body),{ref:'main',inputs:{perf_control_request:f.nextId||rid}});
   if(f.dispatch==='throw')throw Error('timeout');
   if(f.dispatch==='reject')return response({},403);
   if(f.dispatch==='noid')return response({});
   if(f.dispatch==='badjson')return new Response('not JSON',{status:200});
   return f.dispatch==='ambiguous'?new Response(null,{status:204}):response({workflow_run_id:123});
  }
  if(url.includes('/runs?')){
   if(url.includes('status=')){
    const status=new URL(url).searchParams.get('status');
    assert.ok(url.startsWith('https://api.github.com/repos/uptonke/my-asset/actions/runs?branch=main&'));
    if(f.activeError===status)return response({},429);
    if(f.activeIncomplete===status)return response({total_count:2,workflow_runs:[]});
    return response(f.activeStatus===status?{total_count:31,workflow_runs:[{id:888,status}]}:{total_count:0,workflow_runs:[]});
   }
   if(!url.includes('created='))return response({workflow_runs:[]});
   const runs=f.noRun?[]:f.duplicates?[run,{...run,id:124}]:[run];
   return response({workflow_runs:runs,total_count:f.incomplete?101:runs.length});
  }
  if(url.endsWith('/runs/123'))return response(run);
  throw Error('unexpected route');
 };
 const factory=version===112?createPerfControlV112:version===111?createPerfControlV111:version===110?createPerfControlV110:version===103?createPerfControlV103:createPerfControlV102;
 f.handler=()=>factory(k=>f.env[k],fetcher,()=>f.nextId||rid,{offlineDispatchFixture:true,now:()=>clock});
 f.disabled=factory(k=>f.env[k],fetcher,()=>rid);
 return f;
}
const call=(handler,action,extra={},mime='application/json')=>handler(new Request('https://synthetic.invalid',{method:'POST',headers:{authorization:'Bearer a.b.c',origin:'https://uptonke.github.io','content-type':mime},body:JSON.stringify({action,...extra})}));
let f=fixture();assert.equal((await call(f.disabled,'start')).status,503);assert.equal(f.calls,0);
let h=f.handler();
for(const auth of [{id:owner},{id:owner,is_anonymous:'false'},{id:owner,is_anonymous:true},{id:rid,is_anonymous:false}]){f.auth=auth;assert.equal((await call(h,'start')).status,403);}
f.auth={id:owner,is_anonymous:false};
assert.equal((await call(h,'start',{},'text/plain')).status,400);
assert.equal((await call(h,'start',{x:'z'.repeat(300)})).status,400);
assert.equal((await call(h,'start',{ref:'bad'})).status,400);
assert.equal(f.posts,0);
for(const mode of ['ambiguous','throw','noid','badjson','track503']){
 f=fixture();f.dispatch=mode==='track503'?'ok':mode;f.failObserve=mode==='track503';h=f.handler();
 await call(h,'start');assert.equal(f.state().state,'RESERVED');assert.equal(f.posts,1);
 h=f.handler(); // restart must not release durable reservation.
 assert.equal((await (await call(h,'start')).json()).state,'RESERVED');assert.equal(f.posts,1);
 f.failObserve=false;f.duplicates=true;assert.equal((await call(h,'reconcile',{run_id:123})).status,502);
 f.duplicates=false;f.incomplete=true;assert.equal((await call(h,'reconcile',{run_id:123})).status,502);
 f.incomplete=false;f.run.actor.id=10;assert.equal((await call(h,'reconcile',{run_id:123})).status,502);
 f.run.actor.id=9;f.run.display_title='wrong';assert.equal((await call(h,'reconcile',{run_id:123})).status,502);
 f.run.display_title='PERF control '+rid;
 assert.equal((await (await call(h,'reconcile',{run_id:123})).json()).state,'QUEUED');
 assert.equal(f.posts,1);
}
f=fixture();f.dispatch='ok';h=f.handler();
await Promise.all([call(h,'start'),call(h,'start')]);assert.equal(f.posts,1);
f.run.status='completed';f.run.conclusion='failure';f.run.updated_at=iso(t+1000);f.clock(t+1000);
assert.equal((await (await call(h,'status')).json()).outcome,'failure');
f.run.run_attempt=2;f.run.status='in_progress';f.run.conclusion=null;f.run.updated_at=iso(t+2000);f.clock(t+2000);
assert.equal((await (await call(h,'status')).json()).attempt,2);
f.run.status='completed';f.run.conclusion='success';f.run.updated_at=iso(t+3000);f.clock(t+3000);
assert.equal((await (await call(h,'status')).json()).outcome,'success');
f.run.run_attempt=1;assert.equal((await call(h,'status')).status,502);
f.run.run_attempt=2;assert.equal((await (await call(h,'start')).json()).state,'COOLDOWN');assert.equal(f.posts,1);
f=fixture();f.dispatch='reject';h=f.handler();assert.equal((await (await call(h,'start')).json()).state,'REJECTED');
assert.equal((await (await call(h,'start')).json()).state,'COOLDOWN');assert.equal(f.posts,1);
console.log('PERF_V102_RECOVERY_SYNTHETIC_PASS');

f=fixture(103);h=f.handler();assert.equal((await call(f.disabled,'start')).status,503);assert.equal(f.calls,0);
f.env.PERF_CONTROL_GITHUB_DISPATCH_TOKEN='read-fixture';assert.equal((await call(h,'start')).status,503);assert.equal(f.calls,0);
f.env.PERF_CONTROL_GITHUB_DISPATCH_TOKEN='dispatch-fixture';f.dispatch='ok';f.run.triggering_actor.id=10;
assert.equal((await call(h,'start')).status,502);assert.equal(f.posts,1);assert.equal(f.state().state,'RESERVED');
f.run.triggering_actor.id=9;assert.equal((await (await call(h,'reconcile',{run_id:123})).json()).state,'QUEUED');assert.equal(f.posts,1);
f.run.status='completed';f.run.conclusion='success';f.run.updated_at=iso(t+1000);f.clock(t+1000);
assert.equal((await call(h,'status')).status,502);
assert.equal(f.state().state,'TRACKED');assert.equal(f.posts,1);
f.publicationVerified=true;assert.equal((await (await call(h,'status')).json()).outcome,'success');
f.publicationVerified=false;assert.equal((await call(h,'status')).status,502);
console.log('PERF_V103_GATEWAY_TRANSPORT_INTEGRATION_PASS');

f=fixture(110);h=f.handler();f.dispatch='ok';
assert.equal((await call(f.disabled,'start')).status,503);
await call(h,'start');f.run.status='completed';f.run.conclusion='success';f.run.updated_at=iso(t+1000);f.clock(t+1000);f.publicationVerified=true;
f.proof=null;assert.equal((await call(h,'status')).status,502);
f.proof={request_id:rid,run_id:123,attempt:2,head_sha:head,report_id:owner,source_fingerprint:'b'.repeat(64),detail_sha256:'c'.repeat(64)};
assert.equal((await call(h,'status')).status,502);
delete f.proof;const exact=await (await call(h,'status')).json();
assert.equal(exact.state,'COMPLETED');assert.equal(exact.publication_proof.request_id,rid);assert.equal(exact.publication_proof.attempt,1);
assert.equal(f.posts,1);
console.log('PERF_V110_GATEWAY_PROOF_PASS');

f=fixture(111);h=f.handler();f.dispatch='ok';
await call(h,'start');f.run.status='completed';f.run.conclusion='success';f.run.updated_at=iso(t+1000);f.clock(t+1000);f.publicationVerified=true;
assert.equal((await (await call(h,'status')).json()).publication_proof.request_id,rid);
assert.equal((await (await call(h,'status')).json()).publication_state,'ACTIVE');
f.publicationVerified=false;f.clock(t+660000);
const historical=await (await call(h,'status')).json();
assert.equal(historical.state,'COMPLETED');assert.equal(historical.outcome,'success');assert.equal(historical.publication_state,'SUPERSEDED_OR_INVALIDATED');assert.ok(!Object.hasOwn(historical,'publication_proof'));
f.nextId='00000000-0000-4000-8000-000000000004';
f.historyError=true;assert.equal((await call(h,'start')).status,502);assert.equal(f.posts,1);
f.historyError=false;f.dispatch='ambiguous';
const next=await (await call(h,'start')).json();assert.equal(next.state,'RESERVED');assert.equal(next.request_id,f.nextId);assert.equal(f.posts,2);
await call(h,'start');assert.equal(f.posts,2);
console.log('PERF_V111_HISTORICAL_ADMISSION_PASS');

// F07 repo-wide status-filtered preflight, F02 absent run is NOT proof of no dispatch.
for(const status of ['queued','in_progress','waiting','pending','requested']){
 f=fixture(112);f.activeStatus=status;h=f.handler();
 assert.equal((await (await call(h,'start')).json()).state,'EXTERNAL_ACTIVE');assert.equal(f.posts,0);
}
for(const kind of ['activeError','activeIncomplete']){
 f=fixture(112);f[kind]='pending';h=f.handler();assert.equal((await call(h,'start')).status,502);assert.equal(f.posts,0);
}
f=fixture(112);f.dispatch='throw';f.noRun=true;h=f.handler();assert.equal((await call(h,'start')).status,502);assert.equal(f.state().state,'RESERVED');
assert.equal((await call(h,'reconcile',{run_id:123})).status,502);assert.equal(f.posts,1);
assert.equal((await (await call(h,'start')).json()).state,'RESERVED');assert.equal(f.posts,1);
f.noRun=false;assert.equal((await (await call(h,'reconcile',{run_id:123})).json()).state,'QUEUED');assert.equal(f.posts,1);
console.log('PERF_V112_QUEUE_AND_LATE_RUN_PASS');
