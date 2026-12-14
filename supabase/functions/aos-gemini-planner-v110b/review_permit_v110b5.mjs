// V110B5 independently signed, single-use review permit. No default key,
// prices, account evidence or authority. Pin a real public key only in a
// separately reviewed source change. Private signing key must remain external.
import {prepare,sha} from './planner.mjs';
import {assessCost,strictIntegerEnvelope} from './cost_gate_v110b3.mjs';
export const PINNED_REVIEW_JWK=null;
export const VERSION='AOS_REVIEW_PERMIT_V110B51';
export const MODEL='gemini-3.8-flash';
export const prepareV110B5=model=>prepare(model,{thinkingLow:true});
const exact=(o,ks)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
export const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
export const digestOK=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s)&&s!=='0'.repeat(64);
const uuid=s=>typeof s==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(s);
const instant=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s?Date.parse(s):NaN;
const fields=['version','approval_id','owner_id','model','served_model','tier','rate_card_sha256','request_sha256','payload_sha256','project_ref_sha256','execution_db_sha256','credential_version','key_sha256','deployment_source_sha256','price_effective_from','price_effective_until','valid_until','max_cost_micros'];
const settings=['SUPABASE_URL','SUPABASE_ANON_KEY','SUPABASE_SERVICE_ROLE_KEY','AOS_GEMINI_ENABLED','AOS_GEMINI_MODEL','AGENT_OWNER_UID','AOS_GEMINI_APPROVED_PROBE_ID','AOS_GEMINI_APPROVED_OWNER_UID','AOS_GEMINI_MAX_COST_MICROS','AOS_GEMINI_RATE_CARD_JSON','AOS_GEMINI_REVIEWED_RATE_CARD_SHA256','AOS_GEMINI_REVIEW_PERMIT_JSON','AOS_GEMINI_REVIEW_SIGNATURE_HEX','AOS_GEMINI_PROJECT_REF_SHA256','AOS_GEMINI_CREDENTIAL_VERSION','AOS_GEMINI_DEPLOYMENT_SOURCE_SHA256','AOS_GEMINI_API_KEY'];
export const snapshotReviewConfig=env=>settings.map(k=>env(k)??null);
export async function verifyReviewPermit({permitJson,signatureHex,reviewJwk,cardJson,now,prepared}={}){
 if(!reviewJwk||reviewJwk.kty!=='EC'||reviewJwk.crv!=='P-256'||Object.hasOwn(reviewJwk,'d')||
    typeof reviewJwk.x!=='string'||!(/^[A-Za-z0-9_-]{43}$/).test(reviewJwk.x)||
    typeof reviewJwk.y!=='string'||!(/^[A-Za-z0-9_-]{43}$/).test(reviewJwk.y)||
    (reviewJwk.key_ops!==undefined&&(!Array.isArray(reviewJwk.key_ops)||reviewJwk.key_ops.length!==1||reviewJwk.key_ops[0]!=='verify'))||
    !Number.isSafeInteger(now)||typeof signatureHex!=='string'||!/^[0-9a-f]{128}$/.test(signatureHex))return null;
 try{
  const t=strictIntegerEnvelope(permitJson);
  if(!exact(t,fields)||t.version!==VERSION||t.model!==MODEL||t.tier!=='STANDARD_PAID'||!uuid(t.approval_id)||!uuid(t.owner_id)||
     typeof t.credential_version!=='string'||!/^[A-Za-z0-9._-]{1,64}$/.test(t.credential_version)||
     ![t.rate_card_sha256,t.request_sha256,t.payload_sha256,t.project_ref_sha256,t.execution_db_sha256,t.key_sha256,t.deployment_source_sha256].every(digestOK)||
     !Number.isSafeInteger(t.max_cost_micros)||t.max_cost_micros<1||t.max_cost_micros>100000)return null;
  const start=instant(t.price_effective_from),end=instant(t.price_effective_until),expires=instant(t.valid_until);
  if(![start,end,expires].every(Number.isFinite)||start>now||now>=expires||expires>end||expires-now>86400000)return null;
  const key=await crypto.subtle.importKey('jwk',reviewJwk,{name:'ECDSA',namedCurve:'P-256'},false,['verify']);
  const encoded=canonical(t),sig=Uint8Array.from(signatureHex.match(/../g),x=>parseInt(x,16));
  if(!await crypto.subtle.verify({name:'ECDSA',hash:'SHA-256'},key,sig,new TextEncoder().encode(encoded)))return null;
  const card=strictIntegerEnvelope(cardJson);
  const c=await assessCost({model:t.model,cardJson,reviewedCardSha256:t.rate_card_sha256,now,maxMicros:t.max_cost_micros,prepareRequest:prepareV110B5});
  if(c.status!=='REVIEW_CANDIDATE_ONLY'||card.served_model!==t.served_model||
     instant(card.observed_at)<start||instant(card.expires_at)>expires||instant(card.expires_at)>end||
     prepared?.request_sha256!==t.request_sha256||prepared?.payload_sha256!==t.payload_sha256||
     card.request_sha256!==t.request_sha256||card.payload_sha256!==t.payload_sha256)return null;
  return {permit:t,approval:{...c.approval_template,approval_id:t.approval_id,owner_id:t.owner_id},context:{
   review_permit_sha256:await sha(encoded),project_ref_sha256:t.project_ref_sha256,execution_db_sha256:t.execution_db_sha256,credential_version:t.credential_version,
   deployment_source_sha256:t.deployment_source_sha256,approved_cap_micros:t.max_cost_micros}};
 }catch{return null;}
}
export function createReviewedAdmission(env,{reviewJwk=PINNED_REVIEW_JWK,clock=Date.now}={}){
 return async ({model,owner,id,prepared})=>{
  if(!reviewJwk)return null;
  const s=Object.fromEntries(settings.map(k=>[k,env(k)]));
  if(s.AOS_GEMINI_ENABLED!=='true'||model!==MODEL||s.AOS_GEMINI_MODEL!==model||s.AGENT_OWNER_UID!==owner||
     s.AOS_GEMINI_APPROVED_OWNER_UID!==owner||s.AOS_GEMINI_APPROVED_PROBE_ID!==id||
     typeof s.AOS_GEMINI_API_KEY!=='string'||!s.AOS_GEMINI_API_KEY)return null;
  const v=await verifyReviewPermit({permitJson:s.AOS_GEMINI_REVIEW_PERMIT_JSON,signatureHex:s.AOS_GEMINI_REVIEW_SIGNATURE_HEX,
   reviewJwk,cardJson:s.AOS_GEMINI_RATE_CARD_JSON,now:clock(),prepared});
  if(!v)return null;
  const t=v.permit;
  if(t.approval_id!==id||t.owner_id!==owner||t.rate_card_sha256!==s.AOS_GEMINI_REVIEWED_RATE_CARD_SHA256||
     String(t.max_cost_micros)!==s.AOS_GEMINI_MAX_COST_MICROS||t.project_ref_sha256!==s.AOS_GEMINI_PROJECT_REF_SHA256||
     t.credential_version!==s.AOS_GEMINI_CREDENTIAL_VERSION||t.deployment_source_sha256!==s.AOS_GEMINI_DEPLOYMENT_SOURCE_SHA256||
     typeof s.SUPABASE_URL!=='string'||!/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(s.SUPABASE_URL)||
     t.execution_db_sha256!==await sha(s.SUPABASE_URL)||t.key_sha256!==await sha(s.AOS_GEMINI_API_KEY)||clock()>=Date.parse(v.approval.expires_at)||
     settings.some(k=>env(k)!==s[k]))return null;
  return {approval:v.approval,context:v.context};
 };
}
