// B.5 audit regressions; all keys, prices and evidence are synthetic.
import assert from 'node:assert/strict';
import {sha,prepare} from '../supabase/functions/aos-gemini-planner-v110b/planner.mjs';
import {VERSION as COST,assessCost} from '../supabase/functions/aos-gemini-planner-v110b/cost_gate_v110b3.mjs';
import {VERSION,MODEL,prepareV110B5,canonical,verifyReviewPermit,createReviewedAdmission} from '../supabase/functions/aos-gemini-planner-v110b/review_permit_v110b5.mjs';
import {createBoundGateway} from '../supabase/functions/aos-gemini-planner-v110b/bound_gateway_v110b5.mjs';
import {reconcileBillingV110B5} from '../supabase/functions/aos-gemini-planner-v110b/billing_review_v110b5.mjs';
import {VERSION as BILL} from '../supabase/functions/aos-gemini-planner-v110b/billing_review_v110b4.mjs';
const owner='00000000-0000-4000-8000-000000000001',id='00000000-0000-4000-8000-000000000002',url='https://fixture.supabase.co',apiKey='fixture-dedicated-audio-key';
const p=await prepareV110B5(MODEL),old=await prepare(MODEL);
assert.equal(JSON.parse(p.wire).generationConfig.thinkingConfig.thinkingLevel,'LOW');assert.notEqual(p.payload_sha256,old.payload_sha256);
const pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign','verify']),reviewJwk=await crypto.subtle.exportKey('jwk',pair.publicKey);
const sign=async t=>[...new Uint8Array(await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},pair.privateKey,new TextEncoder().encode(canonical(t))))].map(v=>v.toString(16).padStart(2,'0')).join('');
const now=Date.now(),iso=x=>new Date(x).toISOString();
const card={version:COST,model:MODEL,served_model:'fixture-served',endpoint:'https://generativelanguage.googleapis.com/v1beta/models/'+MODEL+':generateContent',currency:'USD',tier:'STANDARD_PAID',pricing_url:'https://ai.google.dev/gemini-api/docs/pricing',pricing_snapshot_sha256:'a'.repeat(64),bounds_evidence_sha256:'b'.repeat(64),account_evidence_sha256:'c'.repeat(64),observed_at:iso(now-2000),expires_at:iso(now+600000),request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,input_upper:4096,output_upper:1024,input_rate:1000000,output_rate:2000000,input_covers_schema_and_overhead:true,output_covers_thinking_and_overhead:true,all_request_charges_covered:true,account_limits_reviewed:true};
const permit={version:VERSION,approval_id:id,owner_id:owner,model:MODEL,served_model:card.served_model,tier:'STANDARD_PAID',rate_card_sha256:await sha(canonical(card)),request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,project_ref_sha256:'d'.repeat(64),execution_db_sha256:await sha(url),credential_version:'fixture-v1',key_sha256:await sha(apiKey),deployment_source_sha256:'e'.repeat(64),price_effective_from:iso(now-3600000),price_effective_until:iso(now+3600000),valid_until:card.expires_at,max_cost_micros:10000};
const sig=await sign(permit),verify=async(t=permit,c=card,s=sig)=>verifyReviewPermit({permitJson:JSON.stringify(t),signatureHex:s,reviewJwk,cardJson:JSON.stringify(c),now,prepared:p});
const admitted=await verify();assert.ok(admitted);assert.equal(admitted.approval.reserved_micros,6144);
for(const t of [{...permit,price_effective_until:iso(now+1)},{...permit,project_ref_sha256:'0'.repeat(64)},{...permit,valid_until:iso(now-1)}])assert.equal(await verify(t,card,await sign(t)),null);
assert.equal(await verify({...permit,max_cost_micros:9000}),null);
const zero={...card,account_evidence_sha256:'0'.repeat(64)};assert.equal((await assessCost({model:MODEL,cardJson:JSON.stringify(zero),reviewedCardSha256:await sha(canonical(zero)),now,maxMicros:10000,prepareRequest:prepareV110B5})).reason,'RATE_CARD_INVALID');
const privateJwk=await crypto.subtle.exportKey('jwk',pair.privateKey);
const otherPair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign','verify']);
const otherJwk=await crypto.subtle.exportKey('jwk',otherPair.publicKey);
const verifyArgs={permitJson:JSON.stringify(permit),signatureHex:sig,reviewJwk,cardJson:JSON.stringify(card),now,prepared:p};
for(const key of [privateJwk,otherJwk,{...reviewJwk,crv:'P-384'},{...reviewJwk,key_ops:['sign','verify']},null])
 assert.equal(await verifyReviewPermit({...verifyArgs,reviewJwk:key}),null);
const roundedPermit=JSON.stringify(permit).replace('"max_cost_micros":10000','"max_cost_micros":10000.0000000000000000001');
assert.equal(await sha(canonical(JSON.parse(roundedPermit))),await sha(canonical(permit)));
assert.equal(await verifyReviewPermit({...verifyArgs,permitJson:roundedPermit}),null);
const roundedCard=JSON.stringify(card).replace('"input_rate":1000000','"input_rate":1e6');
assert.equal(await sha(canonical(JSON.parse(roundedCard))),permit.rate_card_sha256);
assert.equal(await verifyReviewPermit({...verifyArgs,cardJson:roundedCard}),null);
const expected={...admitted.approval,review_permit_sha256:admitted.context.review_permit_sha256,execution_db_sha256:permit.execution_db_sha256};
const plan={version:'AOS_DYNAMIC_PLAN_V030',plan_id:'fixture-public-probe',steps:[{id:'nav',tool:'get_portfolio_snapshot',arguments:p.args,depends_on:[]}],completion:'ALL_STEPS_ALL_METRICS_CANDIDATE'};
// Synthetic authority is independent of each fixture's DB state. No live
// storage, credentials or network. Recreating a DB fixture cannot reset it.
const generation='f'.repeat(64);
function registry({revoked=false}={}){
 const ids=new Set(),digests=new Set();
 const calls=[];
 return {calls,consume:async request=>{
  calls.push(request);
  if(revoked||request.generation_sha256!==generation||request.approval_id!==id||
     request.permit_sha256!==admitted.context.review_permit_sha256||
     request.payload_sha256!==p.payload_sha256||request.execution_db_sha256!==permit.execution_db_sha256||
     request.expires_at!==admitted.approval.expires_at||ids.has(request.approval_id)||digests.has(request.permit_sha256))return null;
  ids.add(request.approval_id);digests.add(request.permit_sha256);
  return {...request,status:'CONSUMED'};
 }};
}
function fixture({enabled='true',key=apiKey,mismatch=false,revoke=false,withTrust=true,tool=0,tier='standard',confirmError=false,finishError=false,dbUrl=url,authority=registry(),withRegistry=true,registryGeneration=generation,consumptionDeadlineMs=2000,alterAfterBurn=false}={}){
 const env={SUPABASE_URL:dbUrl,SUPABASE_ANON_KEY:'fixture-anon',SUPABASE_SERVICE_ROLE_KEY:'fixture-service',AGENT_OWNER_UID:owner,AOS_GEMINI_MODEL:MODEL,AOS_GEMINI_ENABLED:enabled,AOS_GEMINI_APPROVED_PROBE_ID:id,AOS_GEMINI_APPROVED_OWNER_UID:owner,AOS_GEMINI_MAX_COST_MICROS:'10000',AOS_GEMINI_RATE_CARD_JSON:JSON.stringify(card),AOS_GEMINI_REVIEWED_RATE_CARD_SHA256:permit.rate_card_sha256,AOS_GEMINI_REVIEW_PERMIT_JSON:JSON.stringify(permit),AOS_GEMINI_REVIEW_SIGNATURE_HEX:sig,AOS_GEMINI_PROJECT_REF_SHA256:permit.project_ref_sha256,AOS_GEMINI_CREDENTIAL_VERSION:permit.credential_version,AOS_GEMINI_DEPLOYMENT_SOURCE_SHA256:permit.deployment_source_sha256,AOS_GEMINI_API_KEY:key};
 const calls=[];let state='APPROVED',stored=null,claimedAt=null,recordedAt=null;
 const fetcher=async(u,o)=>{
  calls.push(u);assert.equal(o.redirect,'error');
  if(u===dbUrl+'/auth/v1/user')return Response.json({id:owner,role:'authenticated',is_anonymous:false});
  if(u.endsWith('/aos_gemini_claim_v110b5')){const x=JSON.parse(o.body).p_expected;if(x===null)return Response.json(null);assert.deepEqual(x,expected);if(mismatch||state!=='APPROVED')return Response.json(null);state='CLAIMED';claimedAt=new Date().toISOString();return Response.json(admitted.approval);}
  if(u.endsWith('/aos_gemini_confirm_v110b5')){
   if(confirmError==='transport')throw Error('fixture transport');
   if(confirmError==='malformed')return new Response('not json');
   return confirmError?Response.json({error:'fixture'},{status:503}):Response.json(!revoke&&state==='CLAIMED');
  }
  if(u.endsWith('/aos_gemini_finish_v110b5')){const x=JSON.parse(o.body);if(x.p_receipt===null)return Response.json(false);if(finishError)return Response.json(false);assert.equal(state,'CLAIMED');state='RECORDED';stored=x;recordedAt=new Date().toISOString();return Response.json(true);}
  if(u===url+'/rest/v1/aos_gemini_probe_v110b?select=slot&limit=1')return Response.json([]);
  if(u==='https://generativelanguage.googleapis.com/v1beta/models/'+MODEL+':generateContent'){assert.equal(state,'CLAIMED');assert.equal(o.headers['x-goog-api-key'],apiKey);assert.equal(o.body,p.wire);return Response.json({responseId:'fixture-response',modelVersion:card.served_model,candidates:[{finishReason:'STOP',content:{role:'model',parts:[{text:JSON.stringify(plan)}]}}],usageMetadata:{promptTokenCount:100,candidatesTokenCount:50,thoughtsTokenCount:10,totalTokenCount:160,toolUsePromptTokenCount:tool,serviceTier:tier}});}
  throw Error('UNEXPECTED_NETWORK');
 };
 const get=k=>{assert.notEqual(k,'GEMINI_API_KEY');return env[k];};
 const consume=withRegistry?async (request,options)=>{
  calls.push('external-consume');
  const result=await authority.consume(request,options);
  if(alterAfterBurn)env.AOS_GEMINI_ENABLED='false';
  return result;
 }:undefined;
 const handler=createBoundGateway(get,fetcher,{...(withTrust?{reviewJwk}:{}),consume,registryGeneration,consumptionDeadlineMs});
 const invoke=(body={action:'probe',approval_id:id,payload_sha256:p.payload_sha256})=>handler(new Request(url,{method:'POST',headers:{authorization:'Bearer fixture-owner'},body:JSON.stringify(body)}));
 return {invoke,calls,state:()=>state,stored:()=>stored,times:()=>({claimed_at:claimedAt,recorded_at:recordedAt}),providerCalls:()=>calls.filter(x=>x.includes('googleapis.com'))};
}
for(const o of [{withTrust:false},{key:'fixture-wrong-key'},{dbUrl:'https://other-fixture.supabase.co'},{withRegistry:false},{registryGeneration:null}]){const f=fixture(o);assert.equal((await f.invoke()).status,503);assert.equal(f.state(),'APPROVED');assert.equal(f.calls.length,1);}
let f=fixture({mismatch:true});assert.equal((await f.invoke()).status,409);assert.equal(f.state(),'APPROVED');assert.equal(f.providerCalls().length,0);
for(const opts of [{revoke:true},{confirmError:true},{confirmError:'transport'},{confirmError:'malformed'}]){f=fixture(opts);assert.equal((await f.invoke()).status,409);assert.equal(f.state(),'RECORDED');assert.equal(f.stored().p_receipt.status,'PRE_SEND_BLOCKED');assert.equal(f.providerCalls().length,0);}
f=fixture({confirmError:true,finishError:true});assert.equal((await f.invoke()).status,503);assert.equal(f.state(),'CLAIMED');assert.equal(f.providerCalls().length,0);assert.equal(f.calls.filter(u=>u.endsWith('/aos_gemini_finish_v110b5')).length,1);
f=fixture({enabled:'false'});assert.equal((await f.invoke({action:'runtime_acceptance'})).status,200);assert.equal(f.providerCalls().length,0);assert.equal(f.calls.length,5);
for(const opts of [{tier:'priority'},{tier:'flex'},{tier:'unspecified'},{tier:null},{tool:null}]){f=fixture(opts);const out=await (await f.invoke()).json();assert.equal(out.receipt.status,'ACCOUNTING_UNKNOWN');assert.equal(out.plan,null);}
let r;
f=fixture();r=await (await f.invoke()).json();assert.equal(r.receipt.status,'PUBLIC_PLAN_VALIDATED');assert.equal(r.evidence.provider_response_id_sha256,await sha('fixture-response'));assert.equal(r.evidence.service_tier,'STANDARD');assert.equal(f.providerCalls().length,1);assert.equal((await f.invoke()).status,409);assert.equal(f.providerCalls().length,1);
assert.ok(f.calls.indexOf('external-consume')>f.calls.findIndex(u=>u.endsWith('/aos_gemini_claim_v110b5')));
assert.ok(f.calls.indexOf('external-consume')<f.calls.findIndex(u=>u.endsWith('/aos_gemini_confirm_v110b5')));
const shared=registry(),beforeRestore=fixture({authority:shared}),afterRestore=fixture({authority:shared});
assert.equal((await beforeRestore.invoke()).status,200);
assert.equal((await afterRestore.invoke()).status,409);
assert.equal(beforeRestore.providerCalls().length+afterRestore.providerCalls().length,1);
assert.equal(shared.calls.length,2);assert.notEqual(shared.calls[0].nonce,shared.calls[1].nonce);
// Competing isolated DB histories still have one external consume authority.
const concurrent=registry(),left=fixture({authority:concurrent}),right=fixture({authority:concurrent});
const outcomes=await Promise.all([left.invoke(),right.invoke()]);
assert.deepEqual(outcomes.map(x=>x.status).sort(),[200,409]);
assert.equal(left.providerCalls().length+right.providerCalls().length,1);
const saved=registry();const first=fixture({authority:saved,confirmError:true});assert.equal((await first.invoke()).status,409);
const restored=fixture({authority:saved});assert.equal((await restored.invoke()).status,409);assert.equal(restored.providerCalls().length,0);
for(const options of [
 {authority:registry({revoked:true})},
 {registryGeneration:'a'.repeat(64)},
 {authority:{consume:async()=>{throw Error('fixture unavailable');}}},
 {authority:{consume:async()=>new Promise(()=>{})},consumptionDeadlineMs:10},
 {authority:{consume:async q=>({...q,status:'CONSUMED',nonce:id})}},
 {authority:{consume:async q=>({...q,status:'CONSUMED',extra:true})}},
 {alterAfterBurn:true}
]){
 const denied=fixture(options);assert.equal((await denied.invoke()).status,409);assert.equal(denied.providerCalls().length,0);
}
const lost=registry(),ambiguous=fixture({authority:{consume:async q=>{await lost.consume(q);throw Error('lost response');}}});
assert.equal((await ambiguous.invoke()).status,409);assert.equal(ambiguous.providerCalls().length,0);
const afterLoss=fixture({authority:lost});assert.equal((await afterLoss.invoke()).status,409);assert.equal(afterLoss.providerCalls().length,0);
const times=f.times(),row={...expected,state:'RECORDED',...times,receipt:r.receipt},side={approval_id:id,recorded_at:times.recorded_at,evidence:f.stored().p_evidence},later=now+3*86400000;
const args={rowJson:JSON.stringify(row),sidecarJson:JSON.stringify(side),packetJson:JSON.stringify(r),expectedEvidenceSha256:r.evidence.evidence_sha256,permitJson:JSON.stringify(permit),signatureHex:sig,cardJson:JSON.stringify(card),now:later,reviewJwk};
assert.equal((await reconcileBillingV110B5(args)).reason,'BILLING_UNAVAILABLE');
assert.equal((await reconcileBillingV110B5({...args,rowJson:JSON.stringify({...row,state:'CLAIMED'})})).reason,'INDEPENDENT_READBACK_MISMATCH');
const b={version:BILL,scope:'INDEPENDENT_REQUEST_ATTRIBUTION',approval_id:id,receipt_sha256:r.receipt.receipt_sha256,request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,rate_card_sha256:permit.rate_card_sha256,served_model:card.served_model,currency:'USD',billed_usd_micros:6000,gross_usd_micros:6000,credits_usd_micros:0,positive_adjustments_usd_micros:0,negative_adjustments_usd_micros:0,adjustment_evidence_sha256:'d'.repeat(64),sku_evidence_sha256:'a'.repeat(64),pricing_basis_sha256:'b'.repeat(64),zero_reason_evidence_sha256:null,usage:r.receipt.usage,usage_source_sha256:'a'.repeat(64),billing_source_sha256:'b'.repeat(64),attribution_evidence_sha256:'c'.repeat(64),observed_at:iso(later-1000),finality:'PERIOD_CLOSED',finality_evidence_sha256:'d'.repeat(64)};
const billingSha=await sha(canonical(b)),attribution={version:'AOS_BILLING_ATTRIBUTION_V110B51',billing_sha256:billingSha,evidence_sha256:r.evidence.evidence_sha256,approval_id:id,project_ref_sha256:permit.project_ref_sha256,execution_db_sha256:permit.execution_db_sha256,credential_version:permit.credential_version,provider_response_id_sha256:r.evidence.provider_response_id_sha256,service_tier:'STANDARD'};
assert.equal((await reconcileBillingV110B5({...args,billingJson:JSON.stringify(b),reviewedBillingSha256:billingSha})).reason,'ATTRIBUTION_EVIDENCE_PENDING');
assert.equal((await reconcileBillingV110B5({...args,billingJson:JSON.stringify(b),reviewedBillingSha256:billingSha,attributionJson:JSON.stringify(attribution),reviewedAttributionSha256:await sha(canonical(attribution))})).status,'BILLING_EXCEEDS_USAGE_CEILING');
const mixed={...b,positive_adjustments_usd_micros:200,negative_adjustments_usd_micros:200};
const mixedSha=await sha(canonical(mixed)),mixedAttr={...attribution,billing_sha256:mixedSha};
const mixedArgs={...args,billingJson:JSON.stringify(mixed),reviewedBillingSha256:mixedSha,attributionJson:JSON.stringify(mixedAttr),reviewedAttributionSha256:await sha(canonical(mixedAttr))};
const mixedResult=await reconcileBillingV110B5(mixedArgs);assert.equal(mixedResult.status,'OVER_RESERVATION_REVIEW');assert.equal(mixedResult.gross_exposure_usd_micros,'6200');assert.equal(mixedResult.billing_settled,false);
assert.equal((await reconcileBillingV110B5({...mixedArgs,attributionJson:JSON.stringify(attribution),reviewedAttributionSha256:await sha(canonical(attribution))})).reason,'ATTRIBUTION_EVIDENCE_PENDING');
// The same signed permit, sidecar and reviewed attribution digest cannot
// authorize a noncanonical raw numeric lexeme that rounds to the old value.
const rawBound=JSON.stringify(mixed);
for(const [key,original,raw] of [
 ['gross_usd_micros','6000','6000.0000000000000000001'],
 ['positive_adjustments_usd_micros','200','2e2'],
 ['negative_adjustments_usd_micros','200','200.0000000000000000001']
]){
 const altered=rawBound.replace('"'+key+'":'+original,'"'+key+'":'+raw);
 assert.notEqual(altered,rawBound);
 assert.equal(await sha(canonical(JSON.parse(altered))),mixedSha);
 const out=await reconcileBillingV110B5({...mixedArgs,billingJson:altered});
 assert.equal(out.reason,'BILLING_BINDING_MISMATCH');assert.equal(out.billing_settled,false);
}
const stall=new ReadableStream({pull(){return new Promise(()=>{});}}),slow=createBoundGateway(k=>({SUPABASE_URL:url,SUPABASE_SERVICE_ROLE_KEY:'fixture-service',SUPABASE_ANON_KEY:'fixture-anon',AGENT_OWNER_UID:owner,AOS_GEMINI_MODEL:MODEL,AOS_GEMINI_ENABLED:'false'})[k],()=>{throw Error('NO_NETWORK');},{inboundDeadlineMs:10});
const timeout=await slow(new Request(url,{method:'POST',body:stall,duplex:'half'}));assert.equal(timeout.status,400);
if(process.argv[2]==='emit-bound')process.stdout.write(JSON.stringify({prepared:p,packet:r,stored:side.evidence,db_sha256:permit.execution_db_sha256,served_model:card.served_model}));
else console.log('AOS_V110B5_AUDIT_REGRESSIONS_PASS');
