// Owner-only request dispatcher; no portfolio values, credentials or arbitrary target from client.
const ORIGIN='https://uptonke.github.io';
const HEADERS={'Content-Type':'application/json','Cache-Control':'no-store','Access-Control-Allow-Origin':ORIGIN,'Access-Control-Allow-Headers':'authorization, apikey, content-type, x-client-info','Access-Control-Allow-Methods':'POST, OPTIONS','Vary':'Origin'};
const reply=(code,status)=>new Response(JSON.stringify({code}),{status,headers:HEADERS});
const endpoint='https://api.github.com/repos/uptonke/my-asset/actions/workflows/capture-private-nav.yml/dispatches';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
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
  try{
   const user=await fetcher(url+'/auth/v1/user',{headers:{apikey:anon,Authorization:auth},signal:AbortSignal.timeout(10000)});
   if(!user.ok)return reply('NOT_AUTHENTICATED',401);
   if((await user.json()).id!==owner)return reply('FORBIDDEN',403);
   const raw=await req.text();
   if(raw.length>200)return reply('INVALID_REQUEST',400);
   const body=JSON.parse(raw);
   const now=clock(),today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).format(now);
   if(!body||Object.keys(body).length!==1||body.date!==today)return reply('DATE_NOT_TODAY',400);
   if(Number(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Taipei',hour:'2-digit',hourCycle:'h23'}).format(now))<10)return reply('BEFORE_COMPLETED_CLOSE_WINDOW',409);
   const r=await fetcher(endpoint,{method:'POST',headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Content-Type':'application/json'},body:JSON.stringify({ref:'main',inputs:{capture_date:today}}),signal:AbortSignal.timeout(15000)});
   return r.ok?reply('CAPTURE_REQUEST_ACCEPTED',202):reply('DISPATCH_NOT_CONFIRMED',502);
  }catch{return reply('REQUEST_UNCONFIRMED',502);}
 };
}
