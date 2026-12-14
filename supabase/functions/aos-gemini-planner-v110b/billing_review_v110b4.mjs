// Inert receipt and invoice evidence reconciliation. No writes, keys or HTTP.
// Never infers a per-request charge from a shared-project aggregate.
import {prepare,sha,strictJSON,VERSION as RECEIPT_VERSION} from './planner.mjs';
import {assessCost,strictIntegerEnvelope} from './cost_gate_v110b3.mjs';
import {assessPersonalCost,PROFILE} from './personal_paid_cost.mjs';
export const VERSION='AOS_GEMINI_BILLING_EVIDENCE_V110B7';
const HISTORICAL_B51='AOS_GEMINI_BILLING_EVIDENCE_V110B51';
const HISTORICAL='AOS_GEMINI_BILLING_REVIEW_V110B4';
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const exact=(o,ks)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
const hash=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s)&&s!=='0'.repeat(64);
const uuid=s=>typeof s==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(s);
const uint=(v,max=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(v)&&v>=0&&v<=max;
const instant=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s?Date.parse(s):NaN;
const USAGE=['input_tokens','output_tokens','reasoning_tokens','cached_input_tokens','total_tokens'];
const RECEIPT=['version','mode','approval_id','model','request_sha256','payload_sha256','status','usage','served_model','plan_sha256','network_attempted','http_status','latency_ms','reserved_assumed_usd_micros','actual_billed_usd_micros','billing_settled','source_verified','execution_permission','ledger_write_permission','model_promotion_enabled','receipt_sha256'];
const STATUSES=['TRANSPORT_UNCERTAIN','PRE_SEND_BLOCKED','APPROVAL_EXPIRED','PROVIDER_ERROR','RESPONSE_BLOCKED','MODEL_MISMATCH','ACCOUNTING_UNKNOWN','ACCOUNTING_LIMIT_EXCEEDED','PROVIDER_REFUSAL','PROVIDER_INCOMPLETE','PLAN_REJECTED','PUBLIC_PLAN_VALIDATED'];
const HISTORICAL_FIELDS=['version','scope','approval_id','receipt_sha256','request_sha256','payload_sha256','rate_card_sha256','served_model','currency','billed_usd_micros','usage','usage_source_sha256','billing_source_sha256','attribution_evidence_sha256','observed_at','finality','finality_evidence_sha256'];
const B51_FIELDS=[...HISTORICAL_FIELDS,'gross_usd_micros','credits_usd_micros','adjustments_usd_micros','sku_evidence_sha256','pricing_basis_sha256','zero_reason_evidence_sha256'];
const EVIDENCE=[...B51_FIELDS.filter(k=>k!=='adjustments_usd_micros'),'positive_adjustments_usd_micros','negative_adjustments_usd_micros','adjustment_evidence_sha256'];
const hold=(reason,extras={})=>({version:VERSION,status:'PENDING',reason,estimated_usage_usd_micros:null,reported_billed_usd_micros:null,variance_usd_micros:null,over_reservation:null,usage_compliance:'UNKNOWN',project_window_billed_usd_micros:null,receipt_authenticated:false,billing_settled:false,execution_permission:false,...extras});
const usageShape=u=>exact(u,USAGE)&&USAGE.every(k=>u[k]===null||uint(u[k],2147483647))&&(u.cached_input_tokens===null||(u.input_tokens!==null&&u.cached_input_tokens<=u.input_tokens));
const usageKnown=u=>usageShape(u)&&['input_tokens','output_tokens','reasoning_tokens','total_tokens'].every(k=>u[k]!==null)&&u.total_tokens===u.input_tokens+u.output_tokens+u.reasoning_tokens;
// Validate the original number lexemes before any binary64 conversion or digest.
// Every numeric field in these billing envelopes is an integer (including
// nested usage and historical signed adjustments). Keep string escapes opaque.
// The shared strictJSON parser still enforces grammar, depth and unique keys.
function canonicalBillingNumbers(text){
 if(typeof text!=='string'||text.length>16384)throw Error('BILLING_JSON');
 const tokens=/[ \r\n\t]+|[{}\[\],:]|"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"|true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
 while(tokens.lastIndex<text.length){
  const m=tokens.exec(text);if(!m)throw Error('BILLING_JSON');
  const t=m[0];
  if(/^-?\d/.test(t)&&(!/^(?:0|-?[1-9]\d*)$/.test(t)||t.length>17||!Number.isSafeInteger(Number(t))))return false;
 }
 return true;
}
// Inputs are separately retained private evidence. The caller must verify
// actual provider attribution and independent DB readback. Equality/hashes
// alone cannot establish provenance, so all outputs stay unsettled.
async function reconcileCore({receiptJson,readbackJson,expectedReceiptSha256,approvalJson,
 cardJson,reviewedCardSha256,claimedAt,now,billingJson,reviewedBillingSha256,approvedMaxMicros=100000,prepareRequest=prepare}={},personal=false){
 if(!uint(now,8640000000000000)||!hash(expectedReceiptSha256))return hold('MISSING_READBACK');
 let r,db,a;try{r=strictIntegerEnvelope(receiptJson);db=strictIntegerEnvelope(readbackJson);a=strictIntegerEnvelope(approvalJson);}catch{return hold('EVIDENCE_INVALID');}
 if(!exact(r,RECEIPT)||canonical(r)!==canonical(db)||r.receipt_sha256!==expectedReceiptSha256)return hold('RECEIPT_READBACK_MISMATCH');
 const {receipt_sha256,...body}=r;
 if(await sha(canonical(body))!==receipt_sha256||r.version!==RECEIPT_VERSION||r.mode!=='PUBLIC_SYNTHETIC_ONLY'||
    !uuid(r.approval_id)||!STATUSES.includes(r.status)||typeof r.network_attempted!=='boolean'||
    !(r.http_status===null||(uint(r.http_status,599)&&r.http_status>=100))||
    !(r.latency_ms===null||uint(r.latency_ms,2147483647))||!usageShape(r.usage)||
    !(r.served_model===null||(typeof r.served_model==='string'&&/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$/.test(r.served_model)))||
    (r.status==='PUBLIC_PLAN_VALIDATED'?!hash(r.plan_sha256):r.plan_sha256!==null)||
    r.actual_billed_usd_micros!==null||!['billing_settled','source_verified','execution_permission','ledger_write_permission','model_promotion_enabled'].every(k=>r[k]===false))return hold('RECEIPT_INVALID');
 const noSend=['APPROVAL_EXPIRED','PRE_SEND_BLOCKED'].includes(r.status);
 if(noSend?(r.network_attempted||r.http_status!==null||r.latency_ms!==null||r.served_model!==null||Object.values(r.usage).some(v=>v!==null)):
    (!r.network_attempted||r.latency_ms===null||(r.status==='PROVIDER_ERROR'?(r.http_status===null||r.http_status===200):(r.status!=='TRANSPORT_UNCERTAIN'&&r.http_status!==200))))return hold('RECEIPT_STATE_CONTRADICTION');
 let p;try{p=await prepareRequest(r.model);}catch{return hold('MODEL_INVALID');}
 if(p.request_sha256!==r.request_sha256||p.payload_sha256!==r.payload_sha256)return hold('REQUEST_BINDING_MISMATCH');
 const ct=instant(claimedAt);if(!Number.isFinite(ct)||ct>now)return hold('CLAIM_TIME_INVALID');
 const c=await (personal?assessPersonalCost:assessCost)({model:r.model,cardJson,reviewedCardSha256,now:ct,maxMicros:approvedMaxMicros,prepareRequest});
 if(c.status!==(personal?'ESTIMATE_REVIEW_CANDIDATE_ONLY':'REVIEW_CANDIDATE_ONLY')||!a||typeof a!=='object')return hold('RATE_EVIDENCE_INVALID');
 const expected=c.approval_template;
 if(!exact(a,[...Object.keys(expected),'approval_id','owner_id'])||!uuid(a.owner_id)||a.approval_id!==r.approval_id||
    Object.keys(expected).some(k=>k==='expires_at'?Date.parse(a[k])!==Date.parse(expected[k]):a[k]!==expected[k])||
    r.reserved_assumed_usd_micros!==expected.reserved_micros)return hold('APPROVAL_BINDING_MISMATCH');
 const known=usageKnown(r.usage)&&r.served_model===expected.expected_served_model;
 const inBounds=known&&r.usage.input_tokens<=expected.input_upper&&r.usage.output_tokens<=512&&r.usage.output_tokens+r.usage.reasoning_tokens<=expected.output_upper;
 if(r.status==='PUBLIC_PLAN_VALIDATED'&&!inBounds)return hold('RECEIPT_STATE_CONTRADICTION');
 const estimate=known?Number((BigInt(r.usage.input_tokens)*BigInt(expected.input_rate)+BigInt(r.usage.output_tokens+r.usage.reasoning_tokens)*BigInt(expected.output_rate)+999999n)/1000000n):null;
 const extras={estimated_usage_usd_micros:estimate,usage_compliance:!r.network_attempted?'NO_ATTEMPT':inBounds?'WITHIN_REPORTED_BOUNDS':'UNKNOWN_OR_OUT_OF_BOUNDS'};
 if(!hash(reviewedBillingSha256)||typeof billingJson!=='string')return hold(!r.network_attempted?'NO_NETWORK_ATTEMPT_UNRECONCILED':!inBounds?'USAGE_UNKNOWN_OR_OUT_OF_BOUNDS':'BILLING_UNAVAILABLE',extras);
 let b;try{
  if(!canonicalBillingNumbers(billingJson))return hold('BILLING_BINDING_MISMATCH',extras);
  b=strictJSON(billingJson,16384);
 }catch{return hold('BILLING_INVALID',extras);}
 // Preserve historical envelopes as pending, never reinterpret them as new cost evidence.
 const historical=(b?.version===HISTORICAL&&(exact(b,HISTORICAL_FIELDS)||exact(b,HISTORICAL_FIELDS.slice(0,-2))))||
   (b?.version===HISTORICAL_B51&&exact(b,B51_FIELDS));
 if(historical&&await sha(canonical(b))===reviewedBillingSha256&&b.approval_id===r.approval_id&&b.receipt_sha256===receipt_sha256&&b.request_sha256===r.request_sha256&&b.payload_sha256===r.payload_sha256&&b.rate_card_sha256===reviewedCardSha256)return hold('HISTORICAL_BILLING_EVIDENCE_PENDING',extras);
 if(!exact(b,EVIDENCE)||await sha(canonical(b))!==reviewedBillingSha256||b.version!==VERSION||
    !['INDEPENDENT_REQUEST_ATTRIBUTION','DEDICATED_PROJECT_WINDOW'].includes(b.scope)||b.currency!=='USD'||b.approval_id!==r.approval_id||
    b.receipt_sha256!==receipt_sha256||b.request_sha256!==r.request_sha256||b.payload_sha256!==r.payload_sha256||
    b.rate_card_sha256!==reviewedCardSha256||b.served_model!==r.served_model||
    !uint(b.billed_usd_micros)||!uint(b.gross_usd_micros)||!uint(b.credits_usd_micros)||!uint(b.positive_adjustments_usd_micros)||!uint(b.negative_adjustments_usd_micros)||!hash(b.adjustment_evidence_sha256)||
    BigInt(b.gross_usd_micros)-BigInt(b.credits_usd_micros)+BigInt(b.positive_adjustments_usd_micros)-BigInt(b.negative_adjustments_usd_micros)!==BigInt(b.billed_usd_micros)||
    !hash(b.sku_evidence_sha256)||!hash(b.pricing_basis_sha256)||!(b.zero_reason_evidence_sha256===null||hash(b.zero_reason_evidence_sha256))||!(b.usage===null||usageKnown(b.usage))||
    ![b.usage_source_sha256,b.billing_source_sha256,b.attribution_evidence_sha256].every(hash)||
    !Number.isFinite(instant(b.observed_at))||instant(b.observed_at)<ct||instant(b.observed_at)>now||
    !['PROVISIONAL','PERIOD_CLOSED'].includes(b.finality)||(b.finality==='PERIOD_CLOSED'?!hash(b.finality_evidence_sha256):b.finality_evidence_sha256!==null))return hold('BILLING_BINDING_MISMATCH',extras);
 // Project-window amounts are not request charges. Even a closed window
 // cannot supply request attribution without independent evidence.
 if(b.scope==='DEDICATED_PROJECT_WINDOW')return hold('PROJECT_WINDOW_REVIEW_ONLY',{...extras,project_window_billed_usd_micros:b.billed_usd_micros});
 // Gross-side alert exposure never nets credits or negative adjustments.
 const exposure=BigInt(b.gross_usd_micros)+BigInt(b.positive_adjustments_usd_micros);
 const amounts={...extras,reported_billed_usd_micros:b.billed_usd_micros,gross_usd_micros:b.gross_usd_micros,credits_usd_micros:b.credits_usd_micros,positive_adjustments_usd_micros:b.positive_adjustments_usd_micros,negative_adjustments_usd_micros:b.negative_adjustments_usd_micros,gross_exposure_usd_micros:exposure.toString(),variance_usd_micros:estimate===null?null:b.billed_usd_micros-estimate,over_reservation:exposure>BigInt(expected.reserved_micros)};
 const result=hold(null,amounts);
 // Independent attributed excess is flagged even when usage is missing,
 // mismatched or over the approved bound, and before billing finality.
 if(amounts.over_reservation)return {...result,status:'OVER_RESERVATION_REVIEW'};
 if(estimate!==null&&exposure>BigInt(estimate))return {...result,status:'BILLING_EXCEEDS_USAGE_CEILING'};
 if(!r.network_attempted)return hold('NO_NETWORK_ATTEMPT_UNRECONCILED',amounts);
 if(!inBounds||!usageKnown(b.usage)||canonical(b.usage)!==canonical(r.usage))return hold('USAGE_EVIDENCE_UNRECONCILED',amounts);
 if(b.finality!=='PERIOD_CLOSED'||instant(b.observed_at)<ct+172800000)return hold('BILLING_FINALITY_PENDING',amounts);
 if(estimate!==null&&estimate>0&&b.billed_usd_micros===0&&!hash(b.zero_reason_evidence_sha256))return hold('ZERO_CHARGE_EVIDENCE_PENDING',amounts);
 // 48h is a minimum review lag, not a proof of finality; never auto-settle.
 return {...result,status:'RECONCILIATION_REVIEW_CANDIDATE'};
}

// Separate fixed entrypoints. Callers cannot override the strict assessor.
export function reconcileBilling(args={}){return reconcileCore(args,false);}
export async function reconcilePersonalEstimatedBilling(args={}){
 const r=await reconcileCore(args,true);
 return {...r,version:'AOS_PERSONAL_PAID_ESTIMATE_CLASSIFICATION_V1',profile:PROFILE,provider_hard_cap_verified:false,all_request_charges_covered:false,full_readback_reviewed:false,next_pilot_allowed:false,
  usage_compliance:r.usage_compliance==='WITHIN_REPORTED_BOUNDS'?'WITHIN_REPORTED_ESTIMATE':r.usage_compliance==='UNKNOWN_OR_OUT_OF_BOUNDS'?'UNKNOWN_OR_OUTSIDE_ESTIMATE':r.usage_compliance,
  status:r.status==='RECONCILIATION_REVIEW_CANDIDATE'?'ESTIMATE_CLASSIFICATION_CANDIDATE':r.status==='BILLING_EXCEEDS_USAGE_CEILING'?'BILLING_EXCEEDS_USAGE_ESTIMATE':r.status};
}
