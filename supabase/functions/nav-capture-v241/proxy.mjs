// Owner-scoped fixed workflow dispatcher/status reader. Never expose token or raw logs.
const ORIGIN='https://uptonke.github.io';
const HEADERS={'Content-Type':'application/json','Cache-Control':'no-store','Access-Control-Allow-Origin':ORIGIN,'Access-Control-Allow-Headers':'authorization, apikey, content-type, x-client-info','Access-Control-Allow-Methods':'POST, OPTIONS','Vary':'Origin'};
const reply=(code,status,extra={})=>new Response(JSON.stringify({code,...extra}),{status,headers:HEADERS});
const root='https://api.github.com/repos/uptonke/my-asset/actions';
const workflow=root+'/workflows/capture-private-nav.yml';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const validId=id=>Number.isSafeInteger(id)&&id>0;
const validRun=r=>validId(r?.id)&&r.head_branch==='main'&&r.path?.split('@')[0]==='.github/workflows/capture-private-nav.yml';
const active=r=>['queued','in_progress','waiting','pending','requested'].includes(r.status);
const reasons=new Set('TIMEZONE_REQUIRED BEFORE_COMPLETED_CLOSE_WINDOW DUPLICATE_NAV_DATE UNSUPPORTED_EXISTING_NAV FUTURE_NAV SAME_DAY_OR_FUTURE_LEDGER LEDGER_TYPE_OR_SIGN NEGATIVE_CASH NEGATIVE_INVENTORY UNVERIFIED_CATEGORY BELOW_DISPLAY_QUANTITY_THRESHOLD FUND_IDENTITY UNSUPPORTED_MARKET INVALID_DISPLAY_COST ACTIVE_INVENTORY_OR_SPLIT_BASIS MARKET_IDENTITY_UNAVAILABLE SPLIT_AFTER_CUTOFF RAW_NORMALIZED_QUANTITY_CONFLICT NONPOSITIVE_NAV FX_IDENTITY REQUEST_DATE_EXPIRED DATE_ROLLOVER CAS_REFUSED READBACK_FAILED CALENDAR_UNAVAILABLE BEFORE_FIRST_QUOTE MISSING_SESSION_PRICE MISSING_SESSION_FX CALENDAR_QUOTE_CONFLICT MISSING_PRICE MISSING_FX INVALID_PRICE INVALID_FX DATABASE_READ_ERROR LEDGER_VALIDATION_ERROR MARKET_PROVIDER_ERROR VALUATION_VALIDATION_ERROR DATABASE_WRITE_ERROR DATABASE_READBACK_ERROR CAPTURE_INTERNAL_ERROR'.split(' '));
export function createNavCapture(env,fetcher=fetch,clock=()=>new Date()){
 return async req=>{
  const origin=req.headers.get('origin');
  if(origin&&origin!==ORIGIN)return reply('FORBIDDEN',403);
  if(req.method==='OPTIONS')return new Response(null,{status:204,headers:HEADERS});
  if(req.method!=='POST')return reply('METHOD',405);
  const url=env('SUPABASE_URL'),anon=env('SUPABASE_ANON_KEY'),owner=env('AGENT_OWNER_UID'),token=env('NAV_CAPTURE_GITHUB_TOKEN');
  if(!url||!anon||!owner||!uuid.test(owner)||!token)return reply('SERVER_NOT_CONFIGURED',503);
  const auth=req.headers.get('authorization');
  if(!auth?.startsWith('Bearer '))return reply('NOT_AUTHENTICATED',401);
  const headers={Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2026-03-10','Content-Type':'application/json'};
  const gh=(path,opts={})=>fetcher(path,{...opts,headers,signal:AbortSignal.timeout(15000)});
  try{
   const user=await fetcher(url+'/auth/v1/user',{headers:{apikey:anon,Authorization:auth},signal:AbortSignal.timeout(10000)});
   if(!user.ok)return reply('NOT_AUTHENTICATED',401);
   if((await user.json()).id!==owner)return reply('FORBIDDEN',403);
   const raw=await req.text();if(raw.length>200)return reply('INVALID_REQUEST',400);
   let body;try{body=JSON.parse(raw)}catch{return reply('INVALID_REQUEST',400)}
   const now=clock(),today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).format(now);
   if(!body||body.date!==today)return reply('DATE_NOT_TODAY',400);
   if(body.action==='status'){
    if(Object.keys(body).length!==3||!validId(body.run_id))return reply('INVALID_REQUEST',400);
    const r=await gh(root+'/runs/'+body.run_id);
    if(!r.ok)return reply('STATUS_UNAVAILABLE',502);
    const run=await r.json();if(!validRun(run)||run.id!==body.run_id)return reply('RUN_MISMATCH',409);
    const j=await gh(root+'/runs/'+run.id+'/jobs?per_page=100');
    if(!j.ok)return reply('STATUS_UNAVAILABLE',502);
    const jobs=(await j.json()).jobs;
    if(!Array.isArray(jobs))return reply('STATUS_UNAVAILABLE',502);
    const cap=jobs.find(x=>x.name==='capture');
    let reason=null;
    for(const step of cap?.steps??[]){
     const code=typeof step.name==='string'&&step.name.startsWith('NAV_RESULT: ')?step.name.slice(12):'';
     if(reasons.has(code)&&step.conclusion==='success')reason=code;
    }
    const stage=cap?.conclusion==='success'?'CAPTURE_COMPLETE':cap?.conclusion==='failure'?'CAPTURE_FAILED':cap?.status==='in_progress'?'CAPTURING':'QUEUED';
    return reply('CAPTURE_STATUS',200,{run_id:run.id,stage,status:active(run)?'ACTIVE':run.status==='completed'?'COMPLETED':'UNKNOWN',
       conclusion:['success','failure','cancelled','timed_out','skipped','action_required','neutral','stale'].includes(run.conclusion)?run.conclusion:null,reason});
   }
   if(Object.keys(body).length!==1)return reply('INVALID_REQUEST',400);
   if(Number(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Taipei',hour:'2-digit',hourCycle:'h23'}).format(now))<10)return reply('BEFORE_COMPLETED_CLOSE_WINDOW',409);
   // Reuse active capture where visible. Not an atomic cross-client idempotency lock.
   const list=await gh(workflow+'/runs?branch=main&per_page=30');
   if(!list.ok)return reply('STATUS_UNAVAILABLE',502);
   const runs=(await list.json()).workflow_runs;
   if(!Array.isArray(runs))return reply('STATUS_UNAVAILABLE',502);
   const existing=runs.find(r=>validRun(r)&&active(r));
   if(existing)return reply('CAPTURE_REQUEST_ACCEPTED',202,{run_id:existing.id,reused:true});
   const r=await gh(workflow+'/dispatches',{method:'POST',body:JSON.stringify({ref:'main',inputs:{capture_date:today}})});
   if(!r.ok)return reply('DISPATCH_NOT_CONFIRMED',502);
   // New GitHub API returns the exact run ID. Never guess from a latest-run list.
   if(r.status!==200)return reply('ACCEPTED_NO_RUN_ID',202);
   const result=await r.json();
   return validId(result.workflow_run_id)?reply('CAPTURE_REQUEST_ACCEPTED',202,{run_id:result.workflow_run_id}):reply('ACCEPTED_NO_RUN_ID',202);
  }catch{return reply('REQUEST_UNCONFIRMED',502);}
 };
}
