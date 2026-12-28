// Synthetic evidence only, no real credentials, network or DB.
import assert from 'node:assert/strict';
import {prepare,sha} from '../supabase/functions/aos-gemini-planner-v110b/planner.mjs';
import {VERSION,assessCost,estimateMicros} from '../supabase/functions/aos-gemini-planner-v110b/cost_gate_v110b3.mjs';
import {createRuntimeAcceptanceGateway} from '../supabase/functions/aos-gemini-planner-v110b/runtime_acceptance_v110b3.mjs';
import {createBoundDiagnosticGateway} from '../supabase/functions/aos-gemini-planner-v110b/diagnostic_gateway_v110b7.mjs';
const model='gemini-3.8-flash',p=await prepare(model),now=Date.parse('2026-12-14T10:00:00.000Z');
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const card={version:VERSION,model,served_model:'fixture-version',endpoint:'https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',currency:'USD',tier:'STANDARD_PAID',pricing_url:'https://ai.google.dev/gemini-api/docs/pricing',pricing_snapshot_sha256:'a'.repeat(64),bounds_evidence_sha256:'b'.repeat(64),account_evidence_sha256:'c'.repeat(64),observed_at:'2026-12-14T09:00:00.000Z',expires_at:'2026-12-14T11:00:00.000Z',request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,input_upper:4096,output_upper:1024,input_rate:1000000,output_rate:2000000,input_covers_schema_and_overhead:true,output_covers_thinking_and_overhead:true,all_request_charges_covered:true,account_limits_reviewed:true};
const check=async(c=card,overrides={})=>assessCost({model,cardJson:JSON.stringify(c),reviewedCardSha256:await sha(canonical(c)),now,maxMicros:100000,...overrides});
const ok=await check();assert.equal(ok.status,'REVIEW_CANDIDATE_ONLY');assert.equal(ok.reserved_assumed_usd_micros,6144);assert.equal(ok.live_call_allowed,false);assert.equal(ok.provider_hard_cap_verified,false);
assert.equal(estimateMicros(1,512,1,1),1);
assert.equal(estimateMicros(32768,32768,10000000000,10000000000),655360000);
assert.throws(()=>estimateMicros(1,511,1,1));assert.throws(()=>estimateMicros(1,512,0,1));assert.throws(()=>estimateMicros(true,512,1,1));
for(const [patch,reason] of [[{currency:'TWD'},'RATE_CARD_INVALID'],[{tier:'BATCH'},'RATE_CARD_INVALID'],[{model:'gemini-2.5-flash'},'RATE_CARD_INVALID'],[{expires_at:'2026-12-14T10:00:00.000Z'},'RATE_CARD_STALE_OR_FUTURE'],[{observed_at:'2026-12-14T10:01:00.000Z'},'RATE_CARD_STALE_OR_FUTURE'],[{expires_at:'2026-12-16T11:00:00.000Z'},'RATE_CARD_STALE_OR_FUTURE'],[{payload_sha256:'d'.repeat(64)},'REQUEST_BINDING_MISMATCH'],[{output_covers_thinking_and_overhead:false},'PROVIDER_EXPOSURE_UNVERIFIED'],[{input_covers_schema_and_overhead:false},'PROVIDER_EXPOSURE_UNVERIFIED'],[{all_request_charges_covered:false},'PROVIDER_EXPOSURE_UNVERIFIED'],[{account_limits_reviewed:false},'PROVIDER_EXPOSURE_UNVERIFIED'],[{output_upper:32769},'COST_BOUNDS']]){
 const r=await check({...card,...patch});assert.equal(r.reason,reason);assert.equal(r.live_call_allowed,false);assert.equal(r.approval_template,null);
}
assert.equal((await check(card,{maxMicros:6143})).reason,'BUDGET_EXCEEDED');
assert.equal((await check(card,{maxMicros:6144})).status,'REVIEW_CANDIDATE_ONLY');
assert.equal((await check({...card,input_rate:1},{reviewedCardSha256:await sha(canonical(card))})).reason,'RATE_CARD_DIGEST_MISMATCH');
assert.equal((await check(card,{reviewedCardSha256:null})).reason,'MISSING_REVIEW_OR_BUDGET');
assert.equal((await check(card,{cardJson:'{"version":"x","version":"y"}'})).reason,'RATE_CARD_INVALID');
assert.equal((await check({...card,unexpected:'x'})).reason,'RATE_CARD_INVALID');
const url='https://fixture.supabase.co',owner='00000000-0000-4000-8000-000000000001';
const fixture=({enabled='false',user=owner,slot=[],claim=null,finish=false,restStatus=200,bound=false}={})=>{
 const calls=[],env={SUPABASE_URL:url,SUPABASE_ANON_KEY:'fixture-anon',SUPABASE_SERVICE_ROLE_KEY:'fixture-service',AGENT_OWNER_UID:owner,AOS_GEMINI_MODEL:model,AOS_GEMINI_ENABLED:enabled};
 const handler=(bound?createBoundDiagnosticGateway:createRuntimeAcceptanceGateway)(k=>{assert.ok(!['GEMINI_API_KEY','AOS_GEMINI_API_KEY'].includes(k));return env[k];},async(u,o)=>{
  calls.push([u,o.method??'GET',o.body??null]);assert.equal(o.redirect,'error');assert.ok(o.signal);
  if(u===url+'/auth/v1/user')return Response.json({id:user,role:'authenticated',is_anonymous:false});
  assert.equal(o.headers.Authorization,'Bearer fixture-service');
  assert.equal(o.headers.apikey,'fixture-service');
  if(restStatus!==200)return Response.json({code:'FAIL'},{status:restStatus});
  if(u===url+'/rest/v1/aos_gemini_probe_v110b?select=slot&limit=1')return Response.json(slot);
  if(bound&&u===url+'/rest/v1/rpc/aos_gemini_claim_v110b5'){assert.deepEqual(JSON.parse(o.body),{p_expected:null});return Response.json(claim);}
  if(bound&&u===url+'/rest/v1/rpc/aos_gemini_finish_v110b5'){assert.deepEqual(JSON.parse(o.body),{p_owner:null,p_approval:null,p_receipt:null,p_evidence:null});return Response.json(finish);}
  if(!bound&&u===url+'/rest/v1/rpc/aos_gemini_claim_v110b'){assert.deepEqual(JSON.parse(o.body),{p_owner:null,p_approval:null,p_model:'__aos_diagnostic_never_allowed__',p_payload:'invalid'});return Response.json(claim);}
  if(!bound&&u===url+'/rest/v1/rpc/aos_gemini_finish_v110b'){assert.deepEqual(JSON.parse(o.body),{p_owner:null,p_approval:null,p_receipt:null});return Response.json(finish);}
  throw Error('UNEXPECTED_NETWORK');
 });
 const invoke=(body={action:'runtime_acceptance'},headers={})=>handler(new Request(url,{method:'POST',headers:{authorization:'Bearer fixture-owner',...headers},body:JSON.stringify(body)}));
 return {invoke,calls};
};
let f=fixture(),r=await f.invoke();assert.equal(r.status,200);assert.deepEqual(await r.json(),{version:'AOS_RUNTIME_ACCEPTANCE_V110B3',owner_authenticated:true,enabled:false,service_table_read:true,claim_rpc_no_match:true,finish_rpc_no_match:true,empty_slot:true,provider_call_allowed:false});assert.equal(f.calls.length,5);
f=fixture();r=await f.invoke({action:'prepare'});assert.equal(r.status,200);assert.equal((await r.json()).payload_sha256,p.payload_sha256);assert.equal(f.calls.length,1);
f=fixture({enabled:'true'});r=await f.invoke({action:'prepare'});const prepared=await r.json();assert.equal(prepared.enabled,false);assert.equal(prepared.configured_enabled,true);assert.equal(prepared.mode_detail,'DIAGNOSTIC_ONLY');assert.equal(prepared.live_call_allowed,false);
f=fixture();r=await f.invoke({action:'probe',approval_id:owner,payload_sha256:p.payload_sha256});assert.equal(r.status,503);assert.equal((await r.json()).code,'DISABLED');assert.equal(f.calls.length,1);
for(const [opts,status,count] of [[{enabled:'true'},503,1],[{enabled:''},503,1],[{user:'other-user'},403,1],[{slot:[{slot:true}]},409,2],[{claim:{}},503,3],[{finish:true},503,4],[{restStatus:403},503,2]]){
 f=fixture(opts);r=await f.invoke();assert.equal(r.status,status);assert.equal(f.calls.length,count);
}
f=fixture();r=await f.invoke({action:'runtime_acceptance'},{origin:'https://fixture.invalid'});assert.equal(r.status,403);assert.equal(f.calls.length,0);
f=fixture();r=await f.invoke({action:'runtime_acceptance'},{authorization:'Bearer fixture-service'});assert.equal(r.status,401);assert.equal(f.calls.length,0);
f=fixture();r=await f.invoke({action:'runtime_acceptance',url:'https://evil.invalid'});assert.equal(r.status,400);assert.equal(f.calls.length,1);
f=fixture({bound:true});r=await f.invoke();assert.equal(r.status,200);assert.equal((await r.json()).provider_call_allowed,false);assert.equal(f.calls.length,5);
for(const flag of ['true','', 'FALSE',undefined]){
 f=fixture({bound:true,enabled:flag===undefined?null:flag});r=await f.invoke({action:'prepare'});assert.equal(r.status,200);assert.equal((await r.json()).live_call_allowed,false);
 r=await f.invoke();assert.equal(r.status,503);assert.equal((await r.json()).code,'DIAGNOSTIC_REQUIRES_DISABLED');assert.equal(f.calls.length,2);
}
f=fixture({bound:true});r=await f.invoke({action:'probe',approval_id:owner,payload_sha256:p.payload_sha256});assert.equal(r.status,503);assert.equal((await r.json()).code,'DISABLED');assert.equal(f.calls.length,1);
f=fixture({bound:true,slot:[{slot:true}]});r=await f.invoke();assert.equal(r.status,409);assert.equal(f.calls.length,2);
f=fixture({bound:true,restStatus:403});r=await f.invoke();assert.equal(r.status,503);assert.equal(f.calls.length,2);
console.log('AOS_V110B3_COST_AND_RUNTIME_MOCK_PASS');
console.log('AOS_V110B7_BOUND_DIAGNOSTIC_MOCK_PASS');
