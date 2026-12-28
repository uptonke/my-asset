import assert from 'node:assert/strict';
import {strictJSON,validPlan} from '../supabase/functions/aos-gemini-planner-v110b/planner.mjs';
import {fixture,MODEL,OWNER,APPROVAL,URL} from './aos_gemini_planner_fixture_v110b.mjs';
let f=await fixture(),r=await f.invoke({action:'prepare'});
assert.equal(r.status,200);
assert.equal((await r.json()).payload_sha256,f.p.payload_sha256);
assert.equal(f.calls.length,1);assert.equal(f.providerCalls().length,0);
r=await f.invoke();assert.equal(r.status,200);let packet=await r.json();
assert.equal(packet.receipt.status,'PUBLIC_PLAN_VALIDATED');assert.deepEqual(packet.plan,f.plan);
assert.deepEqual(packet.receipt,f.stored());assert.equal(packet.receipt.actual_billed_usd_micros,null);
assert.equal(packet.receipt.reserved_assumed_usd_micros,6144);
assert.equal(packet.receipt.usage.reasoning_tokens,10);
for(const k of ['execution_permission','ledger_write_permission','model_promotion_enabled','billing_settled','source_verified'])assert.equal(packet.receipt[k],false);
assert.equal(f.providerCalls().length,1);
assert.equal(f.providerCalls()[0].opts.body,f.p.wire);
assert.equal(f.providerCalls()[0].opts.headers['x-goog-api-key'],'fixture-gemini-key');
assert.equal(f.providerCalls()[0].opts.redirect,'error');
assert.equal(f.calls.findIndex(c=>c.url.endsWith('/aos_gemini_claim_v110b'))<f.calls.findIndex(c=>c.url.includes('googleapis.com')),true);
assert.equal(JSON.stringify(f.stored()).includes('fixture-gemini-key'),false);
assert.equal(Object.hasOwn(f.stored(),'plan'),false);
assert.equal((await f.invoke()).status,409);assert.equal(f.providerCalls().length,1);
f=await fixture();
let rr=await Promise.all([f.invoke(),f.invoke()]);
assert.deepEqual(rr.map(x=>x.status).sort(),[200,409]);assert.equal(f.providerCalls().length,1);
for(const [options,status] of [[{env:{AOS_GEMINI_ENABLED:'false'}},503],[{env:{GEMINI_API_KEY:''}},503],[{env:{AOS_GEMINI_MODEL:'not-approved'}},503],[{owner:'other'},403],[{role:'service_role'},403],[{is_anonymous:true},403],[{authStatus:401},401],[{denyClaim:true},409],[{approval:{reserved_micros:1}},409],[{approval:{expires_at:'2000-01-01T00:00:00Z'}},409],[{approval:{payload_sha256:'b'.repeat(64)}},409]]){
 f=await fixture(options);assert.equal((await f.invoke()).status,status);assert.equal(f.providerCalls().length,0);
}
f=await fixture();for(const body of [{action:'probe',approval_id:APPROVAL,payload_sha256:f.p.payload_sha256,prompt:'anything'}, {action:'probe',approval_id:APPROVAL,payload_sha256:'a'.repeat(64)},'{"action":"prepare","action":"prepare"}','x'.repeat(2049)]){
 assert.equal((await f.invoke(body)).status,400);
}
assert.equal((await f.invoke(undefined,{origin:'https://fixture.invalid'})).status,403);
assert.equal((await f.invoke(undefined,{authorization:'Bearer fixture-service'})).status,401);
assert.equal(f.providerCalls().length,0);
const base=await fixture();
for(const [mutate,status] of [
 [b=>{b.modelVersion='other';},'MODEL_MISMATCH'],
 [b=>{delete b.usageMetadata.thoughtsTokenCount;},'ACCOUNTING_UNKNOWN'],
 [b=>{b.usageMetadata.thoughtsTokenCount=2000;},'ACCOUNTING_LIMIT_EXCEEDED'],
 [b=>{b.usageMetadata.totalTokenCount=0;},'ACCOUNTING_LIMIT_EXCEEDED'],
 [b=>{b.candidates[0].finishReason='MAX_TOKENS';},'PROVIDER_INCOMPLETE'],
 [b=>{b.candidates[0].content.parts[0].text='{"x":1,"x":2}';},'RESPONSE_BLOCKED'],
 [b=>{let p=JSON.parse(b.candidates[0].content.parts[0].text);p.steps[0].depends_on=['nav'];b.candidates[0].content.parts[0].text=JSON.stringify(p);},'PLAN_REJECTED'],
 [b=>{b.candidates[0].content.parts[0].functionCall={name:'execute_sql'};},'RESPONSE_BLOCKED']
]){
 let b=structuredClone(base.response);mutate(b);f=await fixture({response:b});r=await f.invoke();packet=await r.json();
 assert.equal(packet.receipt.status,status);assert.equal(packet.plan,null);assert.equal(packet.receipt.plan_sha256,null);assert.equal(f.providerCalls().length,1);
}
for(const [options,status] of [[{throwProvider:true},'TRANSPORT_UNCERTAIN'],[{raw:'x'.repeat(262145)},'TRANSPORT_UNCERTAIN'],[{providerStatus:429},'PROVIDER_ERROR']]){
 f=await fixture(options);r=await f.invoke();packet=await r.json();assert.equal(packet.receipt.status,status);assert.equal(packet.plan,null);assert.equal(f.providerCalls().length,1);assert.equal((await f.invoke()).status,409);
}
f=await fixture({finishFail:true});assert.equal((await f.invoke()).status,503);assert.equal((await f.invoke()).status,409);assert.equal(f.providerCalls().length,1);
for(const s of ['{"x":1,"\\u0078":2}','{"x":1,}','[1,]','{"x":1e999}','true false'])assert.throws(()=>strictJSON(s));
console.log('AOS_V110B_GATEWAY_MOCK_PASS');
