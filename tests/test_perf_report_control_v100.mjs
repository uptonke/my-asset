import assert from 'node:assert/strict';
import {createPerfControl} from '../supabase/functions/perf-report-control-v100/proxy.mjs';
const owner='00000000-0000-4000-8000-000000000001',id='00000000-0000-4000-8000-000000000002';
const env={PERF_REPORT_CONTROL_ENABLED:'true',SUPABASE_URL:'https://synthetic.invalid',SUPABASE_ANON_KEY:'synthetic',SUPABASE_SERVICE_ROLE_KEY:'synthetic',AGENT_OWNER_UID:owner,PERF_CONTROL_GITHUB_TOKEN:'synthetic'};
let state={state:'IDLE',request_id:null,run_id:null,outcome:null},dispatches=0,uid=owner,ambiguous=false,foreign=false,external=false;
const res=(data,status=200)=>new Response(JSON.stringify(data),{status});
const handler=createPerfControl(k=>env[k],async(url,opts)=>{
 if(url.endsWith('/auth/v1/user'))return res({id:uid});
 if(url.endsWith('/perf_report_transition_v100')){
  const p=JSON.parse(opts.body);let admitted=false;
  if(p.p_action==='reserve'&&state.state==='IDLE'){state={state:'RESERVED',request_id:p.p_request,run_id:null,outcome:null};admitted=true;}
  if(p.p_action==='track'){assert.equal(state.request_id,p.p_request);state={...state,state:'TRACKED',run_id:p.p_run};}
  if(p.p_action==='finish'){assert.equal(state.run_id,p.p_run);state={...state,state:'COMPLETED',outcome:p.p_outcome};}
  return res({...state,admitted});
 }
 if(url.endsWith('/dispatches')){dispatches++;assert.deepEqual(JSON.parse(opts.body),{ref:'main'});return ambiguous?new Response(null,{status:204}):res({workflow_run_id:123});}
 const run={id:123,head_branch:foreign?'other':'main',path:'.github/workflows/update-private-performance-attribution.yml',event:'workflow_dispatch',status:'completed',conclusion:'success'};
 if(url.includes('/runs?'))return res({workflow_runs:external?[{...run,status:'queued'}]:[]});
 if(url.endsWith('/runs/123'))return res(run);
 throw Error('unexpected route');
},()=>id);
const call=(action,extra={})=>handler(new Request('https://synthetic.invalid',{method:'POST',headers:{authorization:'Bearer a.b.c',origin:'https://uptonke.github.io'},body:JSON.stringify({action,...extra})}));
assert.equal((await call('start',{ref:'other'})).status,400);
uid=id;assert.equal((await call('start')).status,403);uid=owner;
env.PERF_REPORT_CONTROL_ENABLED='false';assert.equal((await call('start')).status,503);env.PERF_REPORT_CONTROL_ENABLED='true';
external=true;assert.equal((await (await call('start')).json()).state,'EXTERNAL_ACTIVE');external=false;
const both=await Promise.all([call('start'),call('start')]);assert.equal(dispatches,1);assert.ok(both.every(r=>r.ok));
foreign=true;assert.equal((await call('status')).status,502);foreign=false;
assert.deepEqual(await (await call('status')).json(),{state:'COMPLETED',run_id:123,outcome:'success'});
state={state:'IDLE',request_id:null,run_id:null,outcome:null};ambiguous=true;
assert.equal((await (await call('start')).json()).state,'RESERVED');
assert.equal((await (await call('start')).json()).state,'RESERVED');assert.equal(dispatches,2);
console.log('PERF_REPORT_CONTROL_SYNTHETIC_PASS');
