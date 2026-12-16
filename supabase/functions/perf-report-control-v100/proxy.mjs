// Fixed owner-only dispatch and exact run status. Unknown dispatch never releases admission.
const origin='https://uptonke.github.io';
const headers={'content-type':'application/json','cache-control':'no-store','access-control-allow-origin':origin,'access-control-allow-headers':'authorization, apikey, content-type, x-client-info','access-control-allow-methods':'POST, OPTIONS','vary':'Origin'};
const reply=(state,status=200,extra={})=>new Response(JSON.stringify({state,...extra}),{status,headers});
const root='https://api.github.com/repos/uptonke/my-asset/actions';
const path='.github/workflows/update-private-performance-attribution.yml';
const workflow=root+'/workflows/update-private-performance-attribution.yml';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const validId=x=>Number.isSafeInteger(x)&&x>0;
const outcomes=new Set(['success','failure','cancelled','timed_out','skipped','neutral','stale','action_required','startup_failure']);
const active=new Set(['queued','in_progress','waiting','pending','requested']);
const validRun=r=>validId(r?.id)&&r.head_branch==='main'&&r.path?.split('@')[0]===path;
export function createPerfControl(env,fetcher=fetch,makeId=()=>crypto.randomUUID()){
 return async req=>{
  if(req.headers.get('origin')&&req.headers.get('origin')!==origin)return reply('FORBIDDEN',403);
  if(req.method==='OPTIONS')return new Response(null,{status:204,headers});
  if(req.method!=='POST')return reply('METHOD',405);
  const auth=req.headers.get('authorization')||'';
  if(!/^Bearer [A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(auth)||auth.length>8192)return reply('UNAUTHORIZED',401);
  const url=env('SUPABASE_URL'),anon=env('SUPABASE_ANON_KEY'),key=env('SUPABASE_SERVICE_ROLE_KEY'),owner=env('AGENT_OWNER_UID'),token=env('PERF_CONTROL_GITHUB_TOKEN');
  if(env('PERF_REPORT_CONTROL_ENABLED')!=='true'||!url||!anon||!key||!uuid.test(owner||'')||!token)return reply('DISABLED',503);
  const base=url.replace(/\/$/,'');
  const rpc=async(action,id=null,run=null,outcome=null)=>{
   const res=await fetcher(base+'/rest/v1/rpc/perf_report_transition_v100',{method:'POST',redirect:'error',signal:AbortSignal.timeout(10000),headers:{apikey:key,Authorization:'Bearer '+key,'content-type':'application/json'},body:JSON.stringify({p_action:action,p_request:id,p_run:run,p_outcome:outcome})});
   if(!res.ok)throw Error('RPC');
   const v=await res.json();
   if(!['IDLE','RESERVED','TRACKED','COMPLETED'].includes(v?.state)||(v.state!=='IDLE'&&!uuid.test(v.request_id||''))||(['TRACKED','COMPLETED'].includes(v.state)&&!validId(v.run_id)))throw Error('RPC_SHAPE');
   return v;
  };
  const gh=(url,opts={})=>fetcher(url,{...opts,redirect:'error',signal:AbortSignal.timeout(15000),headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2026-03-10','Content-Type':'application/json'}});
  const snapshot=v=>reply(v.state,200,{run_id:validId(v.run_id)?v.run_id:null,outcome:outcomes.has(v.outcome)?v.outcome:null});
  async function status(v){
   if(v.state!=='TRACKED')return snapshot(v);
   const res=await gh(root+'/runs/'+v.run_id);
   if(!res.ok)throw Error('STATUS');
   const run=await res.json();
   if(!validRun(run)||run.id!==v.run_id||run.event!=='workflow_dispatch')throw Error('RUN_MISMATCH');
   if(run.status==='completed'&&outcomes.has(run.conclusion))return snapshot(await rpc('finish',v.request_id,v.run_id,run.conclusion));
   if(!active.has(run.status))throw Error('STATUS');
   return reply(run.status==='in_progress'?'RUNNING':'QUEUED',200,{run_id:v.run_id});
  }
  try{
   const user=await fetcher(base+'/auth/v1/user',{redirect:'error',headers:{apikey:anon,Authorization:auth},signal:AbortSignal.timeout(5000)});
   if(!user.ok)return reply('UNAUTHORIZED',401);
   const u=await user.json();if(u.id!==owner||u.is_anonymous===true)return reply('FORBIDDEN',403);
   const raw=await req.text();if(raw.length>100)return reply('INVALID',400);
   let body;try{body=JSON.parse(raw)}catch{return reply('INVALID',400);}
   if(!body||Object.keys(body).length!==1||!['start','status'].includes(body.action))return reply('INVALID',400);
   const current=await rpc('get');
   if(body.action==='status'||['RESERVED','TRACKED'].includes(current.state))return await status(current);
   // Existing workflow concurrency remains authoritative for external callers.
   const list=await gh(workflow+'/runs?branch=main&per_page=30');
   if(!list.ok)throw Error('STATUS');
   const runs=(await list.json()).workflow_runs;if(!Array.isArray(runs))throw Error('STATUS');
   if(runs.some(x=>validRun(x)&&active.has(x.status)))return reply('EXTERNAL_ACTIVE');
   const id=makeId();if(!uuid.test(id))throw Error('ID');
   const claim=await rpc('reserve',id);
   if(claim.admitted!==true||claim.state!=='RESERVED'||claim.request_id!==id)return snapshot(claim);
   // One POST only. A 204, rejected transport, malformed response or track failure
   // leaves durable RESERVED state. No guessed run, no expiry/retry.
   const dispatch=await gh(workflow+'/dispatches',{method:'POST',body:JSON.stringify({ref:'main'})});
   if(dispatch.status!==200)return snapshot(claim);
   const result=await dispatch.json();
   if(!validId(result.workflow_run_id))return snapshot(claim);
   return snapshot(await rpc('track',id,result.workflow_run_id));
  }catch{return reply('UNCONFIRMED',502);}
 };
}
