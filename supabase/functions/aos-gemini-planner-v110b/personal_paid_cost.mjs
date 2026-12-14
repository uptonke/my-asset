// Estimate-only contract. Never attest an absolute provider charge bound.
import {sha} from './planner.mjs';
import {estimateMicros,strictIntegerEnvelope} from './cost_gate_v110b3.mjs';
import {canonical,digestOK,MODEL,prepareV110B5} from './review_permit_v110b5.mjs';
export const COST_VERSION='AOS_PERSONAL_PAID_ESTIMATE_V1';
export const PROFILE='PERSONAL_PAID_MANUAL_PROBE';
export const exact=(o,ks)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
export const int=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
export const instant=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s?Date.parse(s):NaN;
const keys=['version','profile','model','served_model','endpoint','currency','tier','pricing_url','pricing_snapshot_sha256','estimate_evidence_sha256','account_evidence_sha256','observed_at','expires_at','price_effective_from','price_effective_until','request_sha256','payload_sha256','input_tokens_estimate','input_allowance','output_tokens_estimate','thinking_tokens_estimate','output_allowance','input_rate','output_rate','estimate_basis_reviewed','account_limits_reviewed','provider_hard_cap_verified','all_request_charges_covered'];
const off=reason=>({version:COST_VERSION,status:'BLOCKED',reason,reserved_assumed_usd_micros:null,approval_template:null,live_call_allowed:false,billing_settled:false,provider_hard_cap_verified:false,all_request_charges_covered:false});
export async function assessPersonalCost({model,cardJson,reviewedCardSha256,now,maxMicros}={}){
 try{
  if(model!==MODEL||!int(now,0,8640000000000000)||!int(maxMicros,1,100000)||!digestOK(reviewedCardSha256))return off('MISSING_REVIEW_OR_BUDGET');
  const c=strictIntegerEnvelope(cardJson);
  if(!exact(c,keys)||c.version!==COST_VERSION||c.profile!==PROFILE||c.model!==MODEL||typeof c.served_model!=='string'||!/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$/.test(c.served_model)||
   c.endpoint!=='https://generativelanguage.googleapis.com/v1beta/models/'+MODEL+':generateContent'||c.currency!=='USD'||c.tier!=='STANDARD_PAID'||c.pricing_url!=='https://ai.google.dev/gemini-api/docs/pricing'||
   ![c.pricing_snapshot_sha256,c.estimate_evidence_sha256,c.account_evidence_sha256,c.request_sha256,c.payload_sha256].every(digestOK)||
   c.estimate_basis_reviewed!==true||c.account_limits_reviewed!==true||c.provider_hard_cap_verified!==false||c.all_request_charges_covered!==false)return off('ESTIMATE_EVIDENCE_INVALID');
  if(await sha(canonical(c))!==reviewedCardSha256)return off('ESTIMATE_DIGEST_MISMATCH');
  const obs=instant(c.observed_at),exp=instant(c.expires_at),start=instant(c.price_effective_from),end=instant(c.price_effective_until);
  if(![obs,exp,start,end].every(Number.isFinite)||start>obs||obs>now||now>=exp||exp>end||exp-obs>86400000)return off('ESTIMATE_STALE_OR_PRICE_WINDOW');
  const p=await prepareV110B5(MODEL);
  if(c.request_sha256!==p.request_sha256||c.payload_sha256!==p.payload_sha256)return off('REQUEST_BINDING_MISMATCH');
  if(!int(c.input_tokens_estimate,1,32768)||!int(c.input_allowance,1,32768)||!int(c.output_tokens_estimate,512,32768)||!int(c.thinking_tokens_estimate,0,32768)||!int(c.output_allowance,1,32768))return off('ESTIMATE_RANGE');
  const i=c.input_tokens_estimate+c.input_allowance,o=c.output_tokens_estimate+c.thinking_tokens_estimate+c.output_allowance;
  const micros=estimateMicros(i,o,c.input_rate,c.output_rate);
  if(micros>maxMicros)return off('BUDGET_EXCEEDED');
  return {...off(null),status:'ESTIMATE_REVIEW_CANDIDATE_ONLY',reserved_assumed_usd_micros:micros,approval_template:{model,expected_served_model:c.served_model,payload_sha256:p.payload_sha256,rate_card_sha256:reviewedCardSha256,expires_at:c.expires_at,input_upper:i,output_upper:o,input_rate:c.input_rate,output_rate:c.output_rate,reserved_micros:micros}};
 }catch{return off('ESTIMATE_EVIDENCE_INVALID');}
}
