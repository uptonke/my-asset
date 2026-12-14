// Offline cost preflight only. Never authorizes or sends a provider request.
import {prepare,sha,strictJSON,MODELS} from './planner.mjs';
export const VERSION='AOS_GEMINI_COST_GATE_V110B3';
const SHA=/^[0-9a-f]{64}$/;
const ID=/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$/;
const exact=(o,keys)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const boundedInt=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
const time=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s?Date.parse(s):NaN;
const hash=s=>typeof s==='string'&&SHA.test(s)&&s!=='0'.repeat(64);
const CARD_KEYS=['version','model','served_model','endpoint','currency','tier','pricing_url','pricing_snapshot_sha256','bounds_evidence_sha256','account_evidence_sha256','observed_at','expires_at','request_sha256','payload_sha256','input_upper','output_upper','input_rate','output_rate','input_covers_schema_and_overhead','output_covers_thinking_and_overhead','all_request_charges_covered','account_limits_reviewed'];
const off=reason=>({version:VERSION,status:'BLOCKED',reason,reserved_assumed_usd_micros:null,approval_template:null,live_call_allowed:false,billing_settled:false,provider_hard_cap_verified:false});
export function estimateMicros(input,output,inputRate,outputRate){
 if(!boundedInt(input,1,32768)||!boundedInt(output,512,32768)||!boundedInt(inputRate,1,10000000000)||!boundedInt(outputRate,1,10000000000))throw Error('COST_BOUNDS');
 return Number((BigInt(input)*BigInt(inputRate)+BigInt(output)*BigInt(outputRate)+999999n)/1000000n);
}
// All numbers in the rate card and signed permit are exact safe integers.
// Reject raw rounding aliases before the shared parser converts to binary64.
export function strictIntegerEnvelope(text,max=16384){
 if(!Number.isSafeInteger(max)||max<1||max>32768||typeof text!=='string'||text.length>max)throw Error('INTEGER_ENVELOPE');
 const tokens=/[ \r\n\t]+|[{}\[\],:]|"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"|true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
 while(tokens.lastIndex<text.length){
  const m=tokens.exec(text);if(!m)throw Error('INTEGER_ENVELOPE');
  const t=m[0];
  if(/^-?\d/.test(t)&&(!/^(?:0|-?[1-9]\d*)$/.test(t)||t.length>17||!Number.isSafeInteger(Number(t))))throw Error('INTEGER_ENVELOPE');
 }
 return strictJSON(text,max);
}
// Trusted operator supplies an independently reviewed digest, not a value from
// the untrusted card itself. Hash proves binding, not provider attestation.
// The evidence hashes reference separately retained, reviewed source material.
export async function assessCost({model,cardJson,reviewedCardSha256,now,maxMicros,prepareRequest=prepare}={}){
 if(!MODELS.includes(model)||!boundedInt(now,0,8640000000000000)||!boundedInt(maxMicros,1,100000)||!hash(reviewedCardSha256))return off('MISSING_REVIEW_OR_BUDGET');
 let c;try{c=strictIntegerEnvelope(cardJson);}catch{return off('RATE_CARD_INVALID');}
 if(!exact(c,CARD_KEYS)||c.version!==VERSION||c.model!==model||typeof c.served_model!=='string'||!ID.test(c.served_model)||
    c.endpoint!=='https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent'||
    c.currency!=='USD'||c.tier!=='STANDARD_PAID'||c.pricing_url!=='https://ai.google.dev/gemini-api/docs/pricing'||
    ![c.pricing_snapshot_sha256,c.bounds_evidence_sha256,c.account_evidence_sha256,c.request_sha256,c.payload_sha256].every(hash))return off('RATE_CARD_INVALID');
 if(await sha(canonical(c))!==reviewedCardSha256)return off('RATE_CARD_DIGEST_MISMATCH');
 const observed=time(c.observed_at),expiry=time(c.expires_at);
 if(!Number.isFinite(observed)||!Number.isFinite(expiry)||observed>now||expiry<=now||expiry-observed>86400000)return off('RATE_CARD_STALE_OR_FUTURE');
 const p=await prepareRequest(model);
 if(c.request_sha256!==p.request_sha256||c.payload_sha256!==p.payload_sha256)return off('REQUEST_BINDING_MISMATCH');
 if(c.input_covers_schema_and_overhead!==true||c.output_covers_thinking_and_overhead!==true||c.all_request_charges_covered!==true||c.account_limits_reviewed!==true)return off('PROVIDER_EXPOSURE_UNVERIFIED');
 let micros;try{micros=estimateMicros(c.input_upper,c.output_upper,c.input_rate,c.output_rate);}catch{return off('COST_BOUNDS');}
 if(micros>maxMicros)return off('BUDGET_EXCEEDED');
 return {version:VERSION,status:'REVIEW_CANDIDATE_ONLY',reason:null,reserved_assumed_usd_micros:micros,
  approval_template:{model,expected_served_model:c.served_model,payload_sha256:p.payload_sha256,rate_card_sha256:reviewedCardSha256,
    expires_at:c.expires_at,input_upper:c.input_upper,output_upper:c.output_upper,input_rate:c.input_rate,output_rate:c.output_rate,reserved_micros:micros},
  live_call_allowed:false,billing_settled:false,provider_hard_cap_verified:false};
}
