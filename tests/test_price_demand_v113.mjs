import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createPriceDemand} from '../supabase/functions/price-demand-v113/proxy.mjs';
assert.equal(readFileSync(new URL('../supabase/functions/price-demand-v113/sheet.mjs',import.meta.url),'utf8'),
readFileSync(new URL('../supabase/functions/price-sync-v100/sheet.mjs',import.meta.url),'utf8'));
const env={SUPABASE_URL:'https://example.test',SUPABASE_ANON_KEY:'synthetic-anon',SUPABASE_SERVICE_ROLE_KEY:'synthetic-service'};
const owner='00000000-0000-4000-8000-000000000002';
const auth='Bearer synthetic.jwt.token';
let calls=[], valid=true, claim='CLAIMED', csv='QQQ,500', publication='PUBLISHED';
const handler=createPriceDemand(k=>env[k],async(url,opt)=>{
 calls.push(url);
 if(url.endsWith('/auth/v1/user')){
  assert.equal(opt.headers.Authorization,auth);
  assert.equal(opt.headers.apikey,env.SUPABASE_ANON_KEY);
  return valid?Response.json({id:owner,is_anonymous:false}):new Response(null,{status:401});
 }
 if(url.endsWith('/price_demand_claim_v113')){
  assert.equal(opt.headers.apikey,env.SUPABASE_SERVICE_ROLE_KEY);
  assert.deepEqual(JSON.parse(opt.body),{p_verified_uid:owner});
  return Response.json({status:claim,source:{sheet_url:'https://docs.google.com/spreadsheets/d/synthetic/edit',source_sha256:'a'.repeat(64),started_at:'2026-12-13T00:00:00Z'}});
 }
 if(url.endsWith('/price_publish_v100')){
  assert.deepEqual(JSON.parse(opt.body).p_prices,{QQQ:500});
  return Response.json({status:publication,quote_count:1});
 }
 assert(url.startsWith('https://docs.google.com/'));
 assert(!opt.headers.Authorization&&!opt.headers.apikey);
 return new Response(csv,{headers:{'content-type':'text/csv'}});
});
function req(token=auth,method='POST'){return new Request('https://example.test',{method,headers:{authorization:token}});}
const run=async(token=auth)=>{calls=[];const r=await handler(req(token));return [r.status,(await r.json()).status];};
assert.equal((await handler(req('', 'OPTIONS'))).status,204);assert.equal(calls.length,0);
assert.deepEqual(await run(''),[401,'UNAUTHORIZED']);assert.equal(calls.length,0);
valid=false;assert.deepEqual(await run(),[401,'UNAUTHORIZED']);assert.equal(calls.length,1);
valid=true;claim='FORBIDDEN';assert.deepEqual(await run(),[403,'FORBIDDEN']);assert.equal(calls.length,2);
claim='CACHED';assert.deepEqual(await run(),[200,'PRICE_DEMAND_CACHED']);assert.equal(calls.length,2);
claim='THROTTLED';assert.deepEqual(await run(),[200,'PRICE_DEMAND_THROTTLED']);assert.equal(calls.length,2);
claim='CLAIMED';assert.deepEqual(await run(),[200,'PRICE_DEMAND_PUBLISHED']);assert.equal(calls.length,4);
csv='QQQ,#N/A';assert.deepEqual(await run(),[502,'QUOTE_VALIDATION_BLOCKED']);assert.equal(calls.length,3);
csv='QQQ,500';publication='SOURCE_CHANGED';assert.deepEqual(await run(),[409,'PUBLICATION_BLOCKED']);assert.equal(calls.length,4);
console.log('PRICE_V113_DEMAND_REGRESSION_PASS');
