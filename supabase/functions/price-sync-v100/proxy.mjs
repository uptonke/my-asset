import {sheetCsvUrl,downloadCsv,parsePrices} from './sheet.mjs';
const answer=(status,code)=>new Response(JSON.stringify({status:code}),{status,headers:{'content-type':'application/json','cache-control':'no-store'}});
async function sameSecret(a,b){
  if(typeof a!=='string'||typeof b!=='string'||a.length>256||b.length<32||b.length>256)return false;
  const enc=new TextEncoder();
  const x=new Uint8Array(await crypto.subtle.digest('SHA-256',enc.encode(a)));
  const y=new Uint8Array(await crypto.subtle.digest('SHA-256',enc.encode(b)));
  let delta=0;for(let i=0;i<x.length;i++)delta|=x[i]^y[i];return delta===0;
}
export function createPriceSync(env,fetcher=fetch){
  return async function(req){
    if(req.method!=='POST')return answer(405,'METHOD_NOT_ALLOWED');
    if(!await sameSecret(req.headers.get('x-price-sync-token'),env('PRICE_SYNC_TOKEN')))return answer(401,'UNAUTHORIZED');
    const url=env('SUPABASE_URL'),key=env('SUPABASE_SERVICE_ROLE_KEY');
    if(!url||!key)return answer(503,'CONFIG_UNAVAILABLE');
    const rpc=async(name,params)=>{
      const r=await fetcher(url.replace(/\/$/,'')+'/rest/v1/rpc/'+name,{
        method:'POST',signal:AbortSignal.timeout(10000),
        headers:{apikey:key,Authorization:'Bearer '+key,'content-type':'application/json'},
        body:JSON.stringify(params)});
      if(!r.ok){await r.body?.cancel();throw Error('RPC_FAILED');}
      return await r.json();
    };
    let stage='SOURCE_UNAVAILABLE';
    try{
      const source=await rpc('price_sync_source_v100',{});
      if(!source||!source.sheet_url||!source.started_at||!/^[a-f0-9]{64}$/.test(source.source_sha256))throw Error('SOURCE_INVALID');
      stage='SHEET_FETCH_BLOCKED';
      const csv=await downloadCsv(sheetCsvUrl(source.sheet_url),fetcher);
      stage='QUOTE_VALIDATION_BLOCKED';
      const prices=parsePrices(csv);
      stage='PUBLICATION_BLOCKED';
      const result=await rpc('price_publish_v100',{p_source_sha256:source.source_sha256,p_started_at:source.started_at,p_prices:prices});
      if(result?.status!=='PUBLISHED'||result.quote_count!==Object.keys(prices).length)return answer(409,'PUBLICATION_BLOCKED');
      return answer(200,'PRICE_SYNC_PUBLISHED');
    }catch{
      return answer(502,stage);
    }
  };
}
