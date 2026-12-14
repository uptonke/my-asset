import assert from 'node:assert/strict';
import {fixture,APPROVAL} from './aos_gemini_planner_fixture_v110b.mjs';
import {sha} from '../supabase/functions/aos-gemini-planner-v110b/planner.mjs';
import {reconcileBilling,VERSION} from '../supabase/functions/aos-gemini-planner-v110b/billing_review_v110b4.mjs';
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
for(const options of [{noAdmission:true},{env:{AOS_GEMINI_APPROVED_PROBE_ID:'00000000-0000-4000-8000-000000000099'}},{env:{AOS_GEMINI_APPROVED_OWNER_UID:''}},{env:{AOS_GEMINI_REVIEWED_RATE_CARD_SHA256:''}},{env:{AOS_GEMINI_MAX_COST_MICROS:'6143'}},{env:{AOS_GEMINI_MAX_COST_MICROS:'1e5'}},{env:{AOS_GEMINI_RATE_CARD_JSON:'{}'}}]){
 const f=await fixture(options),r=await f.invoke();assert.equal(r.status,503);assert.equal((await r.json()).code,'COST_GATE_BLOCKED');assert.equal(f.calls.length,1);assert.equal(f.providerCalls().length,0);
}
// Valid-but-different arithmetic/rates/model/digest/expiry, and configuration drift after claim.
for(const options of [{approval:{input_rate:2000000,reserved_micros:10240}},{approval:{rate_card_sha256:'d'.repeat(64)}},{approval:{expected_served_model:'other'}},{approval:{expires_at:new Date(Date.now()+300000).toISOString()}},{afterClaimEnv:{AOS_GEMINI_ENABLED:'false'}},{afterClaimEnv:{AOS_GEMINI_MODEL:'gemini-3.8-flash'}},{afterClaimEnv:{AOS_GEMINI_APPROVED_PROBE_ID:''}},{afterClaimEnv:{GEMINI_API_KEY:'new-key'}}]){
 const f=await fixture(options),r=await f.invoke();assert.equal(r.status,409);assert.equal((await r.json()).code,'CLAIM_BINDING_BLOCKED');assert.equal(f.providerCalls().length,0);assert.equal(f.stored(),null);
}
const f=await fixture(),res=await f.invoke();assert.equal(res.status,200);const {receipt:r}=await res.json();
const claimedAt=new Date().toISOString(),now=Date.now()+3*86400000;
const args={receiptJson:JSON.stringify(r),readbackJson:JSON.stringify(f.stored()),expectedReceiptSha256:r.receipt_sha256,approvalJson:JSON.stringify(f.approval),cardJson:JSON.stringify(f.card),reviewedCardSha256:f.approval.rate_card_sha256,claimedAt,now};
const pending=await reconcileBilling(args);assert.equal(pending.reason,'BILLING_UNAVAILABLE');assert.equal(pending.estimated_usage_usd_micros,220);assert.equal(pending.reported_billed_usd_micros,null);assert.equal(pending.billing_settled,false);
assert.equal((await reconcileBilling({...args,readbackJson:'{}'})).reason,'RECEIPT_READBACK_MISMATCH');
assert.equal((await reconcileBilling({...args,expectedReceiptSha256:'d'.repeat(64)})).reason,'RECEIPT_READBACK_MISMATCH');
assert.equal((await reconcileBilling({...args,approvalJson:JSON.stringify({...f.approval,input_rate:1})})).reason,'APPROVAL_BINDING_MISMATCH');
const b={version:VERSION,scope:'INDEPENDENT_REQUEST_ATTRIBUTION',approval_id:APPROVAL,receipt_sha256:r.receipt_sha256,request_sha256:r.request_sha256,payload_sha256:r.payload_sha256,rate_card_sha256:f.approval.rate_card_sha256,served_model:r.served_model,currency:'USD',billed_usd_micros:200,gross_usd_micros:220,credits_usd_micros:20,positive_adjustments_usd_micros:0,negative_adjustments_usd_micros:0,adjustment_evidence_sha256:'d'.repeat(64),sku_evidence_sha256:'a'.repeat(64),pricing_basis_sha256:'b'.repeat(64),zero_reason_evidence_sha256:null,usage:r.usage,usage_source_sha256:'a'.repeat(64),billing_source_sha256:'b'.repeat(64),attribution_evidence_sha256:'c'.repeat(64),observed_at:new Date(now-1000).toISOString(),finality:'PERIOD_CLOSED',finality_evidence_sha256:'e'.repeat(64)};
const check=async(x=b,overrides={})=>reconcileBilling({...args,billingJson:JSON.stringify(x),reviewedBillingSha256:await sha(canonical(x)),...overrides});
let result=await check();assert.equal(result.status,'RECONCILIATION_REVIEW_CANDIDATE');assert.equal(result.variance_usd_micros,-20);assert.equal(result.reported_billed_usd_micros,200);assert.equal(result.billing_settled,false);assert.equal(result.receipt_authenticated,false);
// B7-M01: the old parser normalized these raw tokens to the already reviewed
// integers. Do not compute a new digest from the rounded values.
const validRaw=JSON.stringify(b);
for(const [key,original,raw] of [
 ['positive_adjustments_usd_micros','0','1e-400'],
 ['negative_adjustments_usd_micros','0','-1e-400'],
 ['gross_usd_micros','220','220.0000000000000000001'],
 ['billed_usd_micros','200','2e2'],
 ['credits_usd_micros','20','20.0'],
 ['input_tokens',String(b.usage.input_tokens),String(b.usage.input_tokens)+'.0000000000000000001'],
 ['positive_adjustments_usd_micros','0','-0']
]){
 const source='"'+key+'":'+original;
 assert.ok(validRaw.includes(source));
 const altered=validRaw.replace(source,'"'+key+'":'+raw);
 assert.equal(await sha(canonical(JSON.parse(altered))),await sha(canonical(b)));
 const rejected=await check(b,{billingJson:altered});
 assert.equal(rejected.reason,'BILLING_BINDING_MISMATCH');assert.equal(rejected.billing_settled,false);
}
const escapedNumericKey=validRaw.replace('"gross_usd_micros":220','"\\u0067ross_usd_micros":220.0000000000000000001');
assert.equal(await sha(canonical(JSON.parse(escapedNumericKey))),await sha(canonical(b)));
assert.equal((await check(b,{billingJson:escapedNumericKey})).reason,'BILLING_BINDING_MISMATCH');
assert.equal((await check(b,{billingJson:validRaw.replace('"gross_usd_micros":220','"\\u0067ross_usd_micros":220')})).status,'RECONCILIATION_REVIEW_CANDIDATE');
assert.equal((await check(b,{billingJson:validRaw.replace('"gross_usd_micros":220','"gross_usd_micros":220,"\\u0067ross_usd_micros":220')})).reason,'BILLING_INVALID');
assert.equal((await check(b,{billingJson:'  '+validRaw+'  '})).status,'RECONCILIATION_REVIEW_CANDIDATE');
result=await check({...b,billed_usd_micros:6000,gross_usd_micros:6000,credits_usd_micros:0});assert.equal(result.status,'BILLING_EXCEEDS_USAGE_CEILING');
result=await check({...b,billed_usd_micros:0,credits_usd_micros:220,finality:'PROVISIONAL',finality_evidence_sha256:null,observed_at:claimedAt});assert.equal(result.reason,'BILLING_FINALITY_PENDING');
result=await check({...b,billed_usd_micros:0,credits_usd_micros:220});assert.equal(result.reason,'ZERO_CHARGE_EVIDENCE_PENDING');
result=await check({...b,billed_usd_micros:0,credits_usd_micros:220,zero_reason_evidence_sha256:'c'.repeat(64)});assert.equal(result.status,'RECONCILIATION_REVIEW_CANDIDATE');assert.equal(result.billing_settled,false);
result=await check({...b,billed_usd_micros:0,gross_usd_micros:7000,credits_usd_micros:7000});assert.equal(result.status,'OVER_RESERVATION_REVIEW');
assert.equal((await check({...b,positive_adjustments_usd_micros:1})).reason,'BILLING_BINDING_MISMATCH');
// R-02: mixed charge/reversal cannot hide gross-side exposure. Net remains 6000.
const mixed={...b,billed_usd_micros:6000,gross_usd_micros:6000,credits_usd_micros:0,positive_adjustments_usd_micros:200,negative_adjustments_usd_micros:200};
result=await check(mixed);assert.equal(result.status,'OVER_RESERVATION_REVIEW');assert.equal(result.gross_exposure_usd_micros,'6200');assert.equal(result.reported_billed_usd_micros,6000);assert.equal(result.variance_usd_micros,5780);assert.equal(result.billing_settled,false);
result=await check({...b,billed_usd_micros:190,gross_usd_micros:200,credits_usd_micros:20,positive_adjustments_usd_micros:60,negative_adjustments_usd_micros:50});assert.equal(result.status,'BILLING_EXCEEDS_USAGE_CEILING');assert.equal(result.gross_exposure_usd_micros,'260');
result=await check({...b,billed_usd_micros:180,negative_adjustments_usd_micros:20});assert.equal(result.status,'RECONCILIATION_REVIEW_CANDIDATE');assert.equal(result.gross_exposure_usd_micros,'220');
result=await check({...b,billed_usd_micros:6144,gross_usd_micros:6000,credits_usd_micros:0,positive_adjustments_usd_micros:144});assert.equal(result.over_reservation,false);assert.equal(result.gross_exposure_usd_micros,'6144');
const max=Number.MAX_SAFE_INTEGER;
result=await check({...b,billed_usd_micros:max,gross_usd_micros:max,credits_usd_micros:0,positive_adjustments_usd_micros:max,negative_adjustments_usd_micros:max});assert.equal(result.status,'OVER_RESERVATION_REVIEW');assert.equal(result.gross_exposure_usd_micros,'18014398509481982');
const maxEvidence={...b,billed_usd_micros:max,gross_usd_micros:max,credits_usd_micros:0,positive_adjustments_usd_micros:max,negative_adjustments_usd_micros:max};
const maxRaw=JSON.stringify(maxEvidence);
for(const raw of ['9007199254740991.1','9007199254740992']){
 const altered=maxRaw.replace('"gross_usd_micros":'+max,'"gross_usd_micros":'+raw);
 assert.equal((await check(maxEvidence,{billingJson:altered})).reason,'BILLING_BINDING_MISMATCH');
}
for(const patch of [{positive_adjustments_usd_micros:-1},{negative_adjustments_usd_micros:-1},{positive_adjustments_usd_micros:null},{negative_adjustments_usd_micros:0.5},{adjustment_evidence_sha256:'0'.repeat(64)},{adjustment_evidence_sha256:undefined},{positive_adjustments_usd_micros:max+1}])assert.equal((await check({...b,...patch})).reason,'BILLING_BINDING_MISMATCH');
const {positive_adjustments_usd_micros,negative_adjustments_usd_micros,adjustment_evidence_sha256,...oldEvidence}=mixed;
const b51={...oldEvidence,version:'AOS_GEMINI_BILLING_EVIDENCE_V110B51',adjustments_usd_micros:0};
result=await check(b51);assert.equal(result.reason,'HISTORICAL_BILLING_EVIDENCE_PENDING');assert.equal(result.over_reservation,null);
const signedHistorical={...b51,adjustments_usd_micros:-1};
assert.equal((await check(signedHistorical)).reason,'HISTORICAL_BILLING_EVIDENCE_PENDING');
assert.equal((await check(b51,{billingJson:JSON.stringify(b51).replace('"adjustments_usd_micros":0','"adjustments_usd_micros":1e-400')})).reason,'BILLING_BINDING_MISMATCH');
assert.equal((await check({...b51,version:VERSION})).reason,'BILLING_BINDING_MISMATCH');
const historical=Object.fromEntries(Object.entries(b).filter(([k])=>!['gross_usd_micros','credits_usd_micros','positive_adjustments_usd_micros','negative_adjustments_usd_micros','adjustment_evidence_sha256','sku_evidence_sha256','pricing_basis_sha256','zero_reason_evidence_sha256'].includes(k)));
historical.version='AOS_GEMINI_BILLING_REVIEW_V110B4';assert.equal((await check(historical)).reason,'HISTORICAL_BILLING_EVIDENCE_PENDING');
delete historical.finality;delete historical.finality_evidence_sha256;assert.equal((await check(historical)).reason,'HISTORICAL_BILLING_EVIDENCE_PENDING');
result=await check({...b,scope:'DEDICATED_PROJECT_WINDOW'});assert.equal(result.reason,'PROJECT_WINDOW_REVIEW_ONLY');assert.equal(result.reported_billed_usd_micros,null);
result=await check({...b,billed_usd_micros:7000,gross_usd_micros:7000,credits_usd_micros:0});assert.equal(result.status,'OVER_RESERVATION_REVIEW');assert.equal(result.over_reservation,true);
for(const x of [{...b,scope:'PROJECT_AGGREGATE'},{...b,currency:'TWD'},{...b,usage:{...b.usage,total_tokens:0}},{...b,billed_usd_micros:-1},{...b,observed_at:new Date(now+1000).toISOString()}])assert.equal((await check(x)).reason,'BILLING_BINDING_MISMATCH');
assert.equal((await check(b,{reviewedBillingSha256:'d'.repeat(64)})).reason,'BILLING_BINDING_MISMATCH');
const missing=await fixture({response:{...f.response,usageMetadata:{promptTokenCount:100,candidatesTokenCount:50,totalTokenCount:150}}});const mr=await (await missing.invoke()).json();
assert.equal((await reconcileBilling({...args,receiptJson:JSON.stringify(mr.receipt),readbackJson:JSON.stringify(missing.stored()),expectedReceiptSha256:mr.receipt.receipt_sha256,approvalJson:JSON.stringify(missing.approval),cardJson:JSON.stringify(missing.card),reviewedCardSha256:missing.approval.rate_card_sha256,claimedAt:new Date().toISOString(),now:Date.now()+1000})).reason,'USAGE_UNKNOWN_OR_OUT_OF_BOUNDS');
console.log('AOS_V110B3_B4_PRESEND_BILLING_MOCK_PASS');
