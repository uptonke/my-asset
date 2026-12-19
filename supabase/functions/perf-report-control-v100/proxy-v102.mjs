// Historical V102 fixture and V103 isolated transport candidate. Source gate remains closed.
import {createOfflineTransport} from './dispatch-transport-v103.mjs';
const origin='https://uptonke.github.io',root='https://api.github.com/repos/uptonke/my-asset/actions';
const path='.github/workflows/update-private-performance-attribution.yml',workflow=root+'/workflows/update-private-performance-attribution.yml';
const headers={'content-type':'application/json','cache-control':'no-store','access-control-allow-origin':origin,'access-control-allow-headers':'authorization, apikey, content-type, x-client-info','access-control-allow-methods':'POST, OPTIONS','vary':'Origin'};
const reply=(state,status=200,extra={})=>new Response(JSON.stringify({state,...extra}),{status,headers});
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i,sha=/^[0-9a-f]{40}$/;
const id=x=>Number.isSafeInteger(x)&&x>0, stamp=x=>typeof x==='string'&&Number.isFinite(Date.parse(x));
const outcomes=new Set(['success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure']);
const active=new Set(['queued','in_progress','waiting','pending','requested']);
const title=x=>'PERF control '+x;
async function body(req){
 if(!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(req.headers.get('content-type')||''))throw Error('BODY');
 const reader=req.body?.getReader();if(!reader)throw Error('BODY');
 let n=0,parts=[];
 try{for(;;){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;if(n>256){await reader.cancel();throw Error('BODY');}parts.push(value);}}
 finally{reader.releaseLock();}
 const b=new Uint8Array(n);let offset=0;for(const p of parts){b.set(p,offset);offset+=p.byteLength;}
 const v=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(b));
 if(!v||typeof v!=='object'||Array.isArray(v))throw Error('BODY');
 if(['start','status'].includes(v.action)&&Object.keys(v).length===1)return v;
 if(v.action==='reconcile'&&Object.keys(v).length===2&&id(v.run_id))return v;
 throw Error('BODY');
}
export function createPerfControlV102(env,fetcher=fetch,makeId=()=>crypto.randomUUID(),{offlineDispatchFixture=false,now=()=>Date.now(),transportVersion=102,exactReadback=false,historicalReadback=false,repositoryPreflight=false}={}){
 return async req=>{
  if(req.headers.get('origin')&&req.headers.get('origin')!==origin)return reply('FORBIDDEN',403);
  if(req.method==='OPTIONS')return new Response(null,{status:204,headers});
  if(req.method!=='POST')return reply('METHOD',405);
  // Explicit source gate: only isolated test fixtures enable this path.
  if(!offlineDispatchFixture||env('PERF_REPORT_CONTROL_ENABLED')!=='true')return reply('DISABLED',503);
  const auth=req.headers.get('authorization')||'';
  if(!/^Bearer [A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(auth)||auth.length>8192)return reply('UNAUTHORIZED',401);
  const url=env('SUPABASE_URL'),anon=env('SUPABASE_ANON_KEY'),key=env('SUPABASE_SERVICE_ROLE_KEY'),owner=env('AGENT_OWNER_UID'),token=env('PERF_CONTROL_GITHUB_TOKEN'),actor=Number(env('PERF_CONTROL_GITHUB_ACTOR_ID'));
  if(!/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(url||'')||!anon||!key||anon===key||!uuid.test(owner||'')||!id(actor))return reply('DISABLED',503);
  let isolated=null;
  if(transportVersion===103){
   try{isolated=createOfflineTransport({readToken:env('PERF_CONTROL_GITHUB_READ_TOKEN'),dispatchToken:env('PERF_CONTROL_GITHUB_DISPATCH_TOKEN'),dispatchActor:actor,ownerActor:Number(env('PERF_CONTROL_GITHUB_OWNER_ACTOR_ID')),fetcher});}catch{return reply('DISABLED',503);}
  }else if(transportVersion!==102||!token)return reply('DISABLED',503);
  const rpc=async(action,request=null,run=null,attempt=null,head=null,observed=null,outcome=null,rejection=null,historical=false)=>{
   const complete=isolated&&action==='observe'&&outcome==='success';
   const args={p_request:request,p_run:run,p_attempt:attempt,p_head:head,p_observed:observed};
   const res=await fetcher(url+'/rest/v1/rpc/'+(historical?'perf_read_completed_v111':complete?(exactReadback?'perf_complete_publication_v110':'perf_complete_publication_v103'):'perf_report_transition_v102'),{method:'POST',redirect:'error',signal:AbortSignal.timeout(10000),headers:{apikey:key,Authorization:'Bearer '+key,'content-type':'application/json'},body:JSON.stringify(complete?args:{...args,p_action:action,p_outcome:outcome,p_rejection:rejection})});
   if(!res.ok)throw Error('RPC');const v=await res.json();
   if(!['IDLE','RESERVED','TRACKED','COMPLETED','REJECTED'].includes(v?.state)||(v.state!=='IDLE'&&(!uuid.test(v.request_id||'')||!stamp(v.reserved_at)))||(['TRACKED','COMPLETED'].includes(v.state)&&(!id(v.run_id)||!id(v.attempt)||!sha.test(v.head_sha||'')||!stamp(v.observed_at)))||(v.state==='COMPLETED'&&!outcomes.has(v.outcome)))throw Error('RPC_SHAPE');
   if(historical){
     if(v.state!=='COMPLETED'||v.outcome!=='success'||v.request_id!==request||v.run_id!==run||v.attempt!==attempt||v.head_sha!==head||!['ACTIVE','SUPERSEDED_OR_INVALIDATED'].includes(v.publication_state))throw Error('HISTORICAL_IDENTITY');
     if(v.publication_state==='SUPERSEDED_OR_INVALIDATED'){
      if(Object.hasOwn(v,'publication_proof'))throw Error('HISTORICAL_PROOF');
      return v;
     }
    }
    if(exactReadback&&complete){
    const p=v.publication_proof;
    if(v.state!=='COMPLETED'||v.outcome!=='success'||v.request_id!==request||v.run_id!==run||v.attempt!==attempt||v.head_sha!==head||!p||Object.keys(p).length!==7||p.request_id!==request||p.run_id!==run||p.attempt!==attempt||p.head_sha!==head||!uuid.test(p.report_id||'')||!([p.source_fingerprint,p.detail_sha256].every(x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x))))throw Error('PUBLICATION_PROOF');
   }
   return v;
  };
  const gh=(url,opts={})=>fetcher(url,{...opts,redirect:'error',signal:AbortSignal.timeout(15000),headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2026-03-10','Content-Type':'application/json'}});
  const snapshot=(v,state=v.state,admitted=false)=>reply(state,200,{admitted,request_id:v.request_id||null,run_id:v.run_id||null,attempt:v.attempt||null,outcome:v.outcome||null,observed_at:v.observed_at||null,finished_at:v.finished_at||null,...(exactReadback&&state==='COMPLETED'&&v.outcome==='success'?{...(v.publication_proof?{publication_proof:v.publication_proof}:{}),...(v.publication_state?{publication_state:v.publication_state}:{})}:{})});
  async function observe(v,runId){
   const res=await (isolated?isolated.observe(runId):gh(root+'/runs/'+runId));if(!res.ok)throw Error('STATUS');const run=await res.json();
   if(run.id!==runId||run.head_branch!=='main'||run.path?.split('@')[0]!==path||run.event!=='workflow_dispatch'||(isolated?!isolated.matchesActor(run):run.actor?.id!==actor)||run.display_title!==title(v.request_id)||!id(run.run_attempt)||!sha.test(run.head_sha||'')||!stamp(run.created_at)||!stamp(run.updated_at)||Date.parse(run.created_at)<Date.parse(v.reserved_at)-5000||Date.parse(run.updated_at)<Date.parse(run.created_at)||Date.parse(run.updated_at)>now()+5000)throw Error('RUN_MISMATCH');
   if(v.run_id&&v.run_id!==runId)throw Error('RUN_MISMATCH');
   const terminal=run.status==='completed';
   if(terminal?!outcomes.has(run.conclusion):!active.has(run.status)||run.conclusion!=null)throw Error('STATUS');
   // V103 successful observation verifies and completes inside a single DB transaction.
   const historical=historicalReadback&&terminal&&run.conclusion==='success'&&v.state==='COMPLETED'&&v.outcome==='success'&&v.attempt===run.run_attempt&&v.head_sha===run.head_sha;
    const updated=await rpc('observe',v.request_id,runId,run.run_attempt,run.head_sha,run.updated_at,terminal?run.conclusion:null,null,historical);
   return {v:updated,state:terminal?'COMPLETED':run.status==='in_progress'?'RUNNING':'QUEUED'};
  }
  try{
   const user=await fetcher(url+'/auth/v1/user',{redirect:'error',headers:{apikey:anon,Authorization:auth},signal:AbortSignal.timeout(5000)});
   if(!user.ok)return reply('UNAUTHORIZED',401);const u=await user.json();
   if(u?.id!==owner||u.is_anonymous!==false)return reply('FORBIDDEN',403);
   let input;try{input=await body(req)}catch{return reply('INVALID',400);}
   let v=await rpc('get');
   if(input.action==='reconcile'){
    if(v.state!=='RESERVED')return reply('NOT_RESERVED',409);
    // Exact title is a public, non-secret correlation label, not authorization.
    // Refuse incomplete listings and ambiguous matches rather than guessing a run.
    const since=new Date(Date.parse(v.reserved_at)-5000).toISOString().replace(/\.\d{3}Z$/,'Z');
    const listing=await (isolated?isolated.listRuns(since):gh(workflow+'/runs?branch=main&event=workflow_dispatch&per_page=100&created='+encodeURIComponent('>='+since)));
    if(!listing.ok)throw Error('RECONCILE_LIST');
    const l=await listing.json();
    if(!Array.isArray(l.workflow_runs)||!Number.isSafeInteger(l.total_count)||l.total_count!==l.workflow_runs.length||l.total_count>100)throw Error('RECONCILE_INCOMPLETE');
    const matches=l.workflow_runs.filter(x=>x?.display_title===title(v.request_id));
    if(matches.length!==1||matches[0].id!==input.run_id)throw Error('RECONCILE_AMBIGUOUS');
    const found=await observe(v,input.run_id);return snapshot(found.v,found.state);
   }
   if(v.state==='TRACKED'||v.state==='COMPLETED'){
    const found=await observe(v,v.run_id);v=found.v;
    if(input.action==='status'||found.state!=='COMPLETED')return snapshot(v,found.state);
   }
   if(input.action==='status'||v.state==='RESERVED')return snapshot(v);
   if(['COMPLETED','REJECTED'].includes(v.state)&&(!stamp(v.finished_at)||now()-Date.parse(v.finished_at)<600000))return snapshot(v,'COOLDOWN');
   if(repositoryPreflight){
    if(!isolated)throw Error('TRANSPORT');
    if(await isolated.repositoryActive())return snapshot(v,'EXTERNAL_ACTIVE');
   }else{
   const list=await (isolated?isolated.listRuns():gh(workflow+'/runs?branch=main&per_page=30'));if(!list.ok)throw Error('STATUS');
   const runs=(await list.json()).workflow_runs;if(!Array.isArray(runs)||runs.some(x=>!x||typeof x.status!=='string'))throw Error('STATUS');
   if(runs.some(x=>active.has(x.status)))return snapshot(v,'EXTERNAL_ACTIVE');
   }
   const request=makeId();if(!uuid.test(request))throw Error('ID');const claim=await rpc('reserve',request);
   if(claim.admitted!==true||claim.state!=='RESERVED'||claim.request_id!==request)return snapshot(claim,claim.state==='COMPLETED'||claim.state==='REJECTED'?'COOLDOWN':claim.state);
   // One POST, no retry. Correlation is an opaque, non-secret random request UUID.
   const dispatch=await (isolated?isolated.dispatch(request):gh(workflow+'/dispatches',{method:'POST',body:JSON.stringify({ref:'main',inputs:{perf_control_request:request}})}));
   if([401,403,404].includes(dispatch.status))return snapshot(await rpc('reject',request,null,null,null,null,null,dispatch.status),'REJECTED',false);
   if(dispatch.status!==200)return snapshot(claim,'RESERVED',true);
   const result=await dispatch.json();if(!id(result.workflow_run_id))return snapshot(claim,'RESERVED',true);
   const found=await observe(claim,result.workflow_run_id);return snapshot(found.v,found.state,true);
  }catch{return reply('UNCONFIRMED',502);}
 };
}

// Force separate credentials; historical V102 remains only for regression fixtures.
export function createPerfControlV103(env,fetcher=fetch,makeId=()=>crypto.randomUUID(),options={}){
 return createPerfControlV102(env,fetcher,makeId,{...options,transportVersion:103});
}

// V110 exact proof is only consumed by the authenticated owner, never the public or a log.
export function createPerfControlV110(env,fetcher=fetch,makeId=()=>crypto.randomUUID(),options={}){
 return createPerfControlV102(env,fetcher,makeId,{...options,transportVersion:103,exactReadback:true});
}

export function createPerfControlV111(env,fetcher=fetch,makeId=()=>crypto.randomUUID(),options={}){
 return createPerfControlV102(env,fetcher,makeId,{...options,transportVersion:103,exactReadback:true,historicalReadback:true});
}

export function createPerfControlV112(env,fetcher=fetch,makeId=()=>crypto.randomUUID(),options={}){
 return createPerfControlV102(env,fetcher,makeId,{...options,transportVersion:103,exactReadback:true,historicalReadback:true,repositoryPreflight:true});
}
