// All inputs, network and storage are synthetic. No live credentials or I/O.
import assert from 'node:assert/strict';
import {sha} from '../supabase/functions/aos-gemini-planner-v110b/planner.mjs';
import {canonical,MODEL,prepareV110B5} from '../supabase/functions/aos-gemini-planner-v110b/review_permit_v110b5.mjs';
import {assessPersonalCost,COST_VERSION,PROFILE} from '../supabase/functions/aos-gemini-planner-v110b/personal_paid_cost.mjs';
import {verifyPersonalPermit,PERMIT_VERSION,riskDigest,registryIdentity,reviewFingerprint} from '../supabase/functions/aos-gemini-planner-v110b/personal_paid_admission.mjs';
import {createPersonalPaidGateway,PERSONAL_PINS} from '../supabase/functions/aos-gemini-planner-v110b/personal_paid_gateway.mjs';
import {canonical as wire,signMessage,verifyMessage} from '../supabase/functions/aos-gemini-planner-v110b/registry_protocol.mjs';
import {assessCost,strictIntegerEnvelope} from '../supabase/functions/aos-gemini-planner-v110b/cost_gate_v110b3.mjs';
import {reconcilePersonalPaidReadback,reconcileBillingV110B5} from '../supabase/functions/aos-gemini-planner-v110b/billing_review_v110b5.mjs';
import {VERSION as BILL,reconcilePersonalEstimatedBilling} from '../supabase/functions/aos-gemini-planner-v110b/billing_review_v110b4.mjs';
// Owner public verification key only; never use the real private key in CI.
assert.equal(await reviewFingerprint(PERSONAL_PINS.reviewJwk),'00bd970e558ae381ee066bfb9686784dd372457fdf8e49aa59152b6cf8753c00');
assert.equal(Object.hasOwn(PERSONAL_PINS.reviewJwk,'d'),false);
assert.ok(Object.isFrozen(PERSONAL_PINS.reviewJwk)&&Object.isFrozen(PERSONAL_PINS.reviewJwk.key_ops));
const pinnedPublicKey=await crypto.subtle.importKey('jwk',PERSONAL_PINS.reviewJwk,{name:'ECDSA',namedCurve:'P-256'},false,['verify']);
assert.deepEqual(pinnedPublicKey.usages,['verify']);
assert.equal(PERSONAL_PINS.endpoint,null);
assert.equal(PERSONAL_PINS.generation,null);
console.log('AOS_PERSONAL_PUBLIC_TRUST_ROOT_PIN_PASS');
const owner='00000000-0000-4000-8000-000000000001',id='00000000-0000-4000-8000-000000000002',url='https://fixture.supabase.co',key='fixture-provider-key',secret='c'.repeat(64);
const gen='a'.repeat(64),endpoint='https://fixture-registry.fixture.workers.dev/v1/consume',provider='https://generativelanguage.googleapis.com/v1beta/models/'+MODEL+':generateContent';
const p=await prepareV110B5(MODEL),now=Date.now(),iso=n=>new Date(n).toISOString();
const pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign','verify']),reviewJwk=await crypto.subtle.exportKey('jwk',pair.publicKey),pins={reviewJwk,endpoint,generation:gen};
const sign=async o=>[...new Uint8Array(await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},pair.privateKey,new TextEncoder().encode(canonical(o))))].map(v=>v.toString(16).padStart(2,'0')).join('');
const card={version:COST_VERSION,profile:PROFILE,model:MODEL,served_model:'fixture-served',endpoint:provider,currency:'USD',tier:'STANDARD_PAID',pricing_url:'https://ai.google.dev/gemini-api/docs/pricing',pricing_snapshot_sha256:'1'.repeat(64),estimate_evidence_sha256:'2'.repeat(64),account_evidence_sha256:'3'.repeat(64),observed_at:iso(now-2000),expires_at:iso(now+600000),price_effective_from:iso(now-3600000),price_effective_until:iso(now+3600000),request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,input_tokens_estimate:3000,input_allowance:1096,output_tokens_estimate:512,thinking_tokens_estimate:256,output_allowance:256,input_rate:1000000,output_rate:2000000,estimate_basis_reviewed:true,account_limits_reviewed:true,provider_hard_cap_verified:false,all_request_charges_covered:false};
const permit={version:PERMIT_VERSION,profile:PROFILE,approval_id:id,owner_id:owner,model:MODEL,served_model:card.served_model,tier:card.tier,rate_card_sha256:await sha(canonical(card)),request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,project_ref_sha256:'4'.repeat(64),execution_db_sha256:await sha(url),credential_version:'fixture-v1',key_sha256:await sha(key),deployment_source_sha256:'5'.repeat(64),review_key_sha256:await reviewFingerprint(reviewJwk),registry_identity_sha256:await registryIdentity(endpoint),registry_generation_sha256:gen,registry_consumer_key_sha256:await sha(secret),registry_credential_version:'fixture-r1',risk_disclosure_sha256:await riskDigest(),owner_risk_accepted:true,budget_evidence_sha256:'6'.repeat(64),first_pilot_only:true,prior_attempt_state:'NO_PRIOR_ATTEMPT',remaining_budget_micros:10000,max_cost_micros:10000,issued_at:iso(now-1000),valid_until:card.expires_at};
const sig=await sign(permit);
const verify=async(t=permit,c=card,s=sig,pn=pins)=>verifyPersonalPermit({permitJson:JSON.stringify(t),signatureHex:s,cardJson:JSON.stringify(c),pins:pn,now,prepared:p});
const v=await verify();assert.ok(v);assert.equal(v.approval.reserved_micros,6144);
const cost=await assessPersonalCost({model:MODEL,cardJson:JSON.stringify(card),reviewedCardSha256:permit.rate_card_sha256,now,maxMicros:10000});
assert.equal(cost.status,'ESTIMATE_REVIEW_CANDIDATE_ONLY');assert.equal(cost.provider_hard_cap_verified,false);assert.equal(cost.all_request_charges_covered,false);
assert.equal((await assessCost({model:MODEL,cardJson:JSON.stringify(card),reviewedCardSha256:permit.rate_card_sha256,now,maxMicros:10000,prepareRequest:prepareV110B5})).status,'BLOCKED');
for(const patch of [{owner_risk_accepted:false},{prior_attempt_state:'UNSETTLED'},{first_pilot_only:false},{max_cost_micros:6143},{remaining_budget_micros:9999},{registry_generation_sha256:'f'.repeat(64)},{risk_disclosure_sha256:'f'.repeat(64)},{registry_identity_sha256:'f'.repeat(64)},{issued_at:iso(now-900000)},{valid_until:iso(now-1)},{version:'AOS_REVIEW_PERMIT_V110B51'}]){
 const t={...permit,...patch};assert.equal(await verify(t,card,await sign(t)),null);
}
for(const patch of [{provider_hard_cap_verified:true},{all_request_charges_covered:true},{estimate_basis_reviewed:false},{input_allowance:0},{price_effective_until:iso(now+1)},{output_tokens_estimate:511}]){
 const c={...card,...patch},t={...permit,rate_card_sha256:await sha(canonical(c))};assert.equal(await verify(t,c,await sign(t)),null);
}
assert.equal(await verify({...permit,max_cost_micros:9000}),null);
assert.equal(await verify(permit,card,sig,{...pins,reviewJwk:await crypto.subtle.exportKey('jwk',pair.privateKey)}),null);
assert.equal(await verifyPersonalPermit({permitJson:JSON.stringify(permit).replace('"max_cost_micros":10000','"max_cost_micros":1e4'),signatureHex:sig,cardJson:JSON.stringify(card),pins,now,prepared:p}),null);
// Synthetic price transition and exact 15-minute boundaries.
const transition=Date.parse('2027-01-01T00:00:00.000Z');
for(const [offset,observedOffset,issuedOffset,expiryOffset,expectedOK] of [[-1,-900001,-900000,0,true],[-1,-900001,-900000,1,false],[0,0,-1,899999,false],[0,0,0,900000,true],[1,0,0,900000,true],[1,1,0,900000,false],[1,0,0,900001,false]]){
 const newPrice=offset>=0;
 const c={...card,observed_at:iso(transition+observedOffset),expires_at:iso(transition+expiryOffset),price_effective_from:iso(newPrice?transition:transition-86400000),price_effective_until:iso(newPrice?transition+86400000:transition)};
 const t={...permit,rate_card_sha256:await sha(canonical(c)),issued_at:iso(transition+issuedOffset),valid_until:c.expires_at};
 const checked=await verifyPersonalPermit({permitJson:JSON.stringify(t),signatureHex:await sign(t),cardJson:JSON.stringify(c),pins,now:transition+offset,prepared:p});
 assert.equal(!!checked,expectedOK);
}
const plan={version:'AOS_DYNAMIC_PLAN_V030',plan_id:'fixture-public-probe',steps:[{id:'nav',tool:'get_portfolio_snapshot',arguments:p.args,depends_on:[]}],completion:'ALL_STEPS_ALL_METRICS_CANDIDATE'};
const expected={...v.approval,review_permit_sha256:v.context.review_permit_sha256,execution_db_sha256:v.context.execution_db_sha256};
function authority(){return {used:false,calls:0};}
function fixture({a=authority(),pin=pins,overrides={},nonowner=false,loss=false,confirm=false,finish=false,drift=false,revoked=false,usageExcess=false,invalidEcho=false,authDrift=false,confirmDrift=false,revokeAfterBurn=false,quarantineAfterBurn=false,missingTier=false,missingTool=false,missingResponse=false,providerTier='standard'}={}){
 const env={SUPABASE_URL:url,SUPABASE_ANON_KEY:'fixture-anon',SUPABASE_SERVICE_ROLE_KEY:'fixture-service',AGENT_OWNER_UID:owner,AOS_GEMINI_MODEL:MODEL,AOS_GEMINI_ENABLED:'true',AOS_GEMINI_PROFILE:PROFILE,AOS_GEMINI_PILOT_APPROVAL_STATE:'FIRST_PILOT_APPROVED',AOS_GEMINI_APPROVED_PROBE_ID:id,AOS_GEMINI_APPROVED_OWNER_UID:owner,AOS_GEMINI_MAX_COST_MICROS:'10000',AOS_GEMINI_RATE_CARD_JSON:JSON.stringify(card),AOS_GEMINI_REVIEWED_RATE_CARD_SHA256:permit.rate_card_sha256,AOS_GEMINI_REVIEW_PERMIT_JSON:JSON.stringify(permit),AOS_GEMINI_REVIEW_SIGNATURE_HEX:sig,AOS_GEMINI_PROJECT_REF_SHA256:permit.project_ref_sha256,AOS_GEMINI_CREDENTIAL_VERSION:permit.credential_version,AOS_GEMINI_DEPLOYMENT_SOURCE_SHA256:permit.deployment_source_sha256,AOS_GEMINI_API_KEY:key,AOS_REGISTRY_CONSUMER_KEY:secret,AOS_REGISTRY_CREDENTIAL_VERSION:permit.registry_credential_version,...overrides};
 let state='APPROVED',stored=null,pc=0,claims=0,sqlRevoked=false,registryQuarantined=false;const calls=[];
 const fetcher=async(u,o)=>{
  calls.push(u);assert.equal(o.redirect,'error');
  if(u===url+'/auth/v1/user'){if(authDrift)env.SUPABASE_SERVICE_ROLE_KEY='fixture-rotated-service';return Response.json({id:nonowner?id:owner,role:'authenticated',is_anonymous:false});}
  if(u.endsWith('/aos_gemini_claim_v110b5')){claims++;assert.deepEqual(JSON.parse(o.body).p_expected,expected);if(state!=='APPROVED')return Response.json(null);state='CLAIMED';return Response.json(v.approval);}
  if(u===endpoint){
   a.calls++;const q=JSON.parse(o.body);assert.equal(await verifyMessage(secret,'REQUEST','/v1/consume',o.body,o.headers['x-aos-signature']),true);
   assert.equal(q.approval_id,id);assert.equal(q.permit_sha256,v.context.review_permit_sha256);assert.equal(q.payload_sha256,p.payload_sha256);assert.equal(q.execution_db_sha256,permit.execution_db_sha256);assert.equal(q.generation_sha256,gen);assert.equal(q.expires_at,card.expires_at);
   if(a.used||revoked)return Response.json({code:'BLOCKED'},{status:409});
   a.used=true;if(revokeAfterBurn)sqlRevoked=true;if(quarantineAfterBurn)registryQuarantined=true;if(loss)throw Error('synthetic lost acknowledgement');if(drift)env.AOS_REGISTRY_CONSUMER_KEY='d'.repeat(64);
   const raw=wire({...q,nonce:invalidEcho?id:q.nonce,status:'CONSUMED'});
   return new Response(raw,{headers:{'content-type':'application/json','x-aos-signature':await signMessage(secret,'RESPONSE','/v1/consume',raw)}});
  }
  if(u.endsWith('/aos_gemini_confirm_v110b5')){assert.equal(a.used,true);if(confirmDrift)env.AOS_GEMINI_ENABLED='false';return Response.json(!confirm&&!sqlRevoked);}
  if(u.endsWith('/aos_gemini_finish_v110b5')){if(finish)return Response.json(false);stored=JSON.parse(o.body);state='RECORDED';return Response.json(true);}
  if(u===provider){pc++;assert.equal(o.body,p.wire);assert.equal(o.headers['x-goog-api-key'],key);const n=usageExcess?5000:100;return Response.json({...(!missingResponse?{responseId:'fixture-response'}:{}),modelVersion:card.served_model,candidates:[{finishReason:'STOP',content:{role:'model',parts:[{text:JSON.stringify(plan)}]}}],usageMetadata:{promptTokenCount:n,candidatesTokenCount:50,thoughtsTokenCount:10,totalTokenCount:n+60,...(!missingTool?{toolUsePromptTokenCount:0}:{}),...(!missingTier?{serviceTier:providerTier}:{})}});}
  throw Error('UNEXPECTED_NETWORK');
 };
 const handler=createPersonalPaidGateway(k=>env[k],fetcher,pin===null?{}:{pins:pin});
 return {invoke:(token='Bearer fixture-owner')=>handler(new Request(url,{method:'POST',headers:token?{authorization:token}:{},body:JSON.stringify({action:'probe',approval_id:id,payload_sha256:p.payload_sha256})})),counts:()=>({pc,claims}),stored:()=>stored,calls};
}
for(const o of [{pin:null},{overrides:{AOS_GEMINI_PROFILE:'STRICT'}},{overrides:{AOS_GEMINI_ENABLED:'false'}},{overrides:{AOS_GEMINI_PILOT_APPROVAL_STATE:'UNSETTLED'}},{overrides:{AOS_GEMINI_API_KEY:'wrong'}},{overrides:{AOS_REGISTRY_CONSUMER_KEY:'d'.repeat(64)}},{overrides:{AOS_REGISTRY_CREDENTIAL_VERSION:'changed'}},{pin:{...pins,generation:'f'.repeat(64)}},{nonowner:true}]){
 const f=fixture(o);assert.notEqual((await f.invoke()).status,200);assert.deepEqual(f.counts(),{pc:0,claims:0});
}
const anonymous=fixture();assert.equal((await anonymous.invoke(null)).status,401);assert.deepEqual(anonymous.counts(),{pc:0,claims:0});
const f=fixture(),r=await (await f.invoke()).json();assert.equal(r.receipt.status,'PUBLIC_PLAN_VALIDATED');assert.equal(r.receipt.actual_billed_usd_micros,null);assert.equal(r.receipt.billing_settled,false);assert.equal(r.evidence.version,'AOS_RECEIPT_EVIDENCE_V110B51');assert.equal(r.evidence.review_permit_sha256,v.context.review_permit_sha256);assert.equal((await f.invoke()).status,409);assert.equal(f.counts().pc,1);
assert.ok(f.calls.indexOf(endpoint)>f.calls.findIndex(x=>x.endsWith('/aos_gemini_claim_v110b5')));assert.ok(f.calls.indexOf(endpoint)<f.calls.findIndex(x=>x.endsWith('/aos_gemini_confirm_v110b5')));
const shared=authority(),left=fixture({a:shared}),right=fixture({a:shared});assert.deepEqual((await Promise.all([left.invoke(),right.invoke()])).map(x=>x.status).sort(),[200,409]);assert.equal(left.counts().pc+right.counts().pc,1);const restored=fixture({a:shared});assert.equal((await restored.invoke()).status,409);assert.equal(restored.counts().pc,0);
for(const o of [{loss:true},{confirm:true},{drift:true},{revoked:true},{invalidEcho:true},{revokeAfterBurn:true,quarantineAfterBurn:true},{confirmDrift:true}]){const x=fixture(o);assert.equal((await x.invoke()).status,409);assert.equal(x.counts().pc,0);assert.equal(x.stored().p_receipt.status,'PRE_SEND_BLOCKED');}
const early=fixture({authDrift:true});assert.equal((await early.invoke()).status,503);assert.deepEqual(early.counts(),{pc:0,claims:0});
// Registry-only quarantine after a signed burn ACK is insufficient.
const quarantineOnly=fixture({quarantineAfterBurn:true});assert.equal((await quarantineOnly.invoke()).status,200);assert.equal(quarantineOnly.counts().pc,1);
console.log('AOS_PERSONAL_PAID_SQL_REVOCATION_BOUNDARY_WITNESS');
for(const options of [{missingTier:true},{missingTool:true},{missingResponse:true},{providerTier:'priority'},{providerTier:'flex'}]){
 const x=fixture(options),out=await (await x.invoke()).json();
 assert.equal(out.receipt.status,'ACCOUNTING_UNKNOWN');assert.equal(out.plan,null);assert.equal(out.receipt.actual_billed_usd_micros,null);assert.equal(out.receipt.billing_settled,false);assert.equal(x.counts().pc,1);
}
const a=authority(),lost=fixture({a,loss:true});assert.equal((await lost.invoke()).status,409);const after=fixture({a});assert.equal((await after.invoke()).status,409);assert.equal(after.counts().pc,0);
const bad=fixture({finish:true});assert.equal((await bad.invoke()).status,503);assert.equal(bad.counts().pc,1);assert.equal((await bad.invoke()).status,409);assert.equal(bad.counts().pc,1);
const over=fixture({usageExcess:true});const o=await (await over.invoke()).json();assert.equal(o.receipt.status,'ACCOUNTING_LIMIT_EXCEEDED');assert.equal(o.plan,null);
// Deliberately show residual: replacing BOTH synthetic stores permits replay.
const both=fixture({a:authority()});assert.equal((await both.invoke()).status,200);assert.equal(both.counts().pc+f.counts().pc,2);console.log('AOS_PERSONAL_PAID_DUAL_RESTORE_RESIDUAL_WITNESS');

const later=now+3*86400000,row={...expected,state:'RECORDED',claimed_at:iso(now),recorded_at:iso(now+1000),receipt:r.receipt},side={approval_id:id,recorded_at:row.recorded_at,evidence:r.evidence};
const packet={version:'AOS_PERSONAL_PAID_READBACK_V1',profile:PROFILE,review_permit_sha256:v.context.review_permit_sha256,receipt:r.receipt,evidence:r.evidence};
const billingArgs={rowJson:JSON.stringify(row),sidecarJson:JSON.stringify(side),packetJson:JSON.stringify(packet),expectedEvidenceSha256:r.evidence.evidence_sha256,permitJson:JSON.stringify(permit),signatureHex:sig,cardJson:JSON.stringify(card),now:later,pins};
assert.equal((await reconcilePersonalPaidReadback(billingArgs)).reason,'BILLING_UNAVAILABLE');
assert.equal((await reconcilePersonalPaidReadback({...billingArgs,packetJson:JSON.stringify(r)})).reason,'PERSONAL_PACKET_INVALID');
assert.equal((await reconcileBillingV110B5({...billingArgs,reviewJwk})).reason,'PERMIT_READBACK_MISMATCH');
const invoice={version:BILL,scope:'INDEPENDENT_REQUEST_ATTRIBUTION',approval_id:id,receipt_sha256:r.receipt.receipt_sha256,request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,rate_card_sha256:permit.rate_card_sha256,served_model:card.served_model,currency:'USD',billed_usd_micros:220,gross_usd_micros:220,credits_usd_micros:0,positive_adjustments_usd_micros:0,negative_adjustments_usd_micros:0,adjustment_evidence_sha256:'d'.repeat(64),sku_evidence_sha256:'a'.repeat(64),pricing_basis_sha256:'b'.repeat(64),zero_reason_evidence_sha256:null,usage:r.receipt.usage,usage_source_sha256:'a'.repeat(64),billing_source_sha256:'b'.repeat(64),attribution_evidence_sha256:'c'.repeat(64),observed_at:iso(later-1000),finality:'PERIOD_CLOSED',finality_evidence_sha256:'d'.repeat(64)};
async function reviewInvoice(b){
 const billingSha=await sha(canonical(b)),attribution={version:'AOS_BILLING_ATTRIBUTION_V110B51',billing_sha256:billingSha,evidence_sha256:r.evidence.evidence_sha256,approval_id:id,project_ref_sha256:permit.project_ref_sha256,execution_db_sha256:permit.execution_db_sha256,credential_version:permit.credential_version,provider_response_id_sha256:r.evidence.provider_response_id_sha256,service_tier:'STANDARD'};
 return reconcilePersonalPaidReadback({...billingArgs,billingJson:JSON.stringify(b),reviewedBillingSha256:billingSha,attributionJson:JSON.stringify(attribution),reviewedAttributionSha256:await sha(canonical(attribution))});
}
const rawBill=await reconcilePersonalEstimatedBilling({receiptJson:JSON.stringify(r.receipt),readbackJson:JSON.stringify(r.receipt),expectedReceiptSha256:r.receipt.receipt_sha256,approvalJson:JSON.stringify(v.approval),cardJson:JSON.stringify(card),reviewedCardSha256:permit.rate_card_sha256,claimedAt:iso(now),now:later,billingJson:JSON.stringify(invoice),reviewedBillingSha256:await sha(canonical(invoice)),approvedMaxMicros:10000,prepareRequest:prepareV110B5});
assert.equal(rawBill.status,'ESTIMATE_CLASSIFICATION_CANDIDATE');assert.equal(rawBill.version,'AOS_PERSONAL_PAID_ESTIMATE_CLASSIFICATION_V1');assert.equal(rawBill.full_readback_reviewed,false);assert.equal(rawBill.next_pilot_allowed,false);
assert.equal((await reconcilePersonalPaidReadback({...billingArgs,billingJson:JSON.stringify(invoice),reviewedBillingSha256:await sha(canonical(invoice))})).reason,'ATTRIBUTION_EVIDENCE_PENDING');
for(const [field,needle,replacement] of [['rowJson','"reserved_micros":6144','"reserved_micros":6144.00000000000000001'],['sidecarJson','"approved_cap_micros":10000','"approved_cap_micros":1e4'],['packetJson','"input_tokens":100','"input_tokens":100.0']]){
 assert.ok(billingArgs[field].includes(needle));
 const out=await reconcilePersonalPaidReadback({...billingArgs,[field]:billingArgs[field].replace(needle,replacement)});
 assert.equal(out.reason,'EVIDENCE_INVALID');assert.equal(out.billing_settled,false);
}
assert.equal(strictIntegerEnvelope('{"n":9007199254740991}').n,Number.MAX_SAFE_INTEGER);
for(const n of ['9007199254740992','-0','1.0','1e0'])assert.throws(()=>strictIntegerEnvelope('{"n":'+n+'}'));
const utcRow={...row,claimed_at:iso(now).replace('Z','+00:00'),recorded_at:row.recorded_at.replace('Z','+00:00')};
const utcSide={...side,recorded_at:utcRow.recorded_at};
assert.equal((await reconcilePersonalPaidReadback({...billingArgs,rowJson:JSON.stringify(utcRow),sidecarJson:JSON.stringify(utcSide)})).reason,'BILLING_UNAVAILABLE');
let bill=await reviewInvoice(invoice);assert.equal(bill.status,'RECONCILIATION_REVIEW_CANDIDATE');assert.equal(bill.estimated_usage_usd_micros,220);assert.equal(bill.billing_settled,false);assert.equal(bill.next_pilot_allowed,false);assert.equal(bill.provider_hard_cap_verified,false);
bill=await reviewInvoice({...invoice,billed_usd_micros:6000,gross_usd_micros:6000});assert.equal(bill.status,'BILLING_EXCEEDS_USAGE_ESTIMATE');
bill=await reviewInvoice({...invoice,billed_usd_micros:100,gross_usd_micros:7000,credits_usd_micros:6900});assert.equal(bill.status,'OVER_RESERVATION_REVIEW');assert.equal(bill.gross_exposure_usd_micros,'7000');assert.equal(bill.billing_settled,false);
bill=await reviewInvoice({...invoice,scope:'DEDICATED_PROJECT_WINDOW'});assert.equal(bill.reason,'PROJECT_WINDOW_REVIEW_ONLY');assert.equal(bill.reported_billed_usd_micros,null);
console.log('AOS_PERSONAL_PAID_CANDIDATE_PASS');
