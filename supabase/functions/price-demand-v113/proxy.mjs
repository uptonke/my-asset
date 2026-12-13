import {sheetCsvUrl,downloadCsv,parsePrices} from './sheet.mjs';
// Bearer-only browser endpoint. No cookies, no service or cron token in client.
const cors={'access-control-allow-origin':'*','access-control-allow-headers':'authorization, apikey, x-client-info, content-type','access-control-allow-methods':'POST, OPTIONS','cache-control':'no-store'};
const answer=(status,code)=>new Response(JSON.stringify({status:code}),{status,headers:{...cors,'content-type':'application/json'}});
export function createPriceDemand(env,fetcher=fetch){
 return async req=>{
  if(req.method==='OPTIONS')return new Response(null,{status:204,headers:cors});
  if(req.method!=='POST')return answer(405,'METHOD_NOT_ALLOWED');
  const auth=req.headers.get('authorization')||'';
  if(!/^Bearer [A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(auth)||auth.length>8192)return answer(401,'UNAUTHORIZED');
  const url=env('SUPABASE_URL'),anon=env('SUPABASE_ANON_KEY'),key=env('SUPABASE_SERVICE_ROLE_KEY');
  if(!url||!anon||!key)return answer(503,'CONFIG_UNAVAILABLE');
  const base=url.replace(/\/$/,'');
  const rpc=async(name,params)=>{
   const res=await fetcher(base+'/rest/v1/rpc/'+name,{method:'POST',signal:AbortSignal.timeout(10000),
    headers:{apikey:key,Authorization:'Bearer '+key,'content-type':'application/json'},body:JSON.stringify(params)});
   if(!res.ok){await res.body?.cancel();throw Error('RPC_FAILED');}
   return await res.json();
  };
  let stage='AUTH_UNAVAILABLE';
  try{
   // GoTrue verifies the actual bearer token, never trust decoded client claims.
   const res=await fetcher(base+'/auth/v1/user',{signal:AbortSignal.timeout(5000),headers:{apikey:anon,Authorization:auth}});
   if(!res.ok){await res.body?.cancel();return answer(401,'UNAUTHORIZED');}
   const user=await res.json();
   if(typeof user.id!=='string'||! /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(user.id)||user.is_anonymous===true)return answer(401,'UNAUTHORIZED');
   stage='CLAIM_BLOCKED';
   const claim=await rpc('price_demand_claim_v113',{p_verified_uid:user.id});
   if(claim?.status==='FORBIDDEN')return answer(403,'FORBIDDEN');
   if(claim?.status==='CACHED')return answer(200,'PRICE_DEMAND_CACHED');
   if(claim?.status==='THROTTLED')return answer(200,'PRICE_DEMAND_THROTTLED');
   const source=claim?.source;
   if(claim?.status!=='CLAIMED'||!source?.sheet_url||!source.started_at||! /^[a-f0-9]{64}$/.test(source.source_sha256))return answer(409,'CLAIM_BLOCKED');
   stage='SHEET_FETCH_BLOCKED';
   const csv=await downloadCsv(sheetCsvUrl(source.sheet_url),fetcher);
   stage='QUOTE_VALIDATION_BLOCKED';
   const prices=parsePrices(csv);
   stage='PUBLICATION_BLOCKED';
   const out=await rpc('price_publish_v100',{p_source_sha256:source.source_sha256,p_started_at:source.started_at,p_prices:prices});
   if(out?.status!=='PUBLISHED'||out.quote_count!==Object.keys(prices).length)return answer(409,'PUBLICATION_BLOCKED');
   return answer(200,'PRICE_DEMAND_PUBLISHED');
  }catch{return answer(502,stage);}
 };
}
