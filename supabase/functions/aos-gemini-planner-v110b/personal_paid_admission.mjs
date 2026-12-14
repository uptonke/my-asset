// Separate manual pilot, not a fallback or relaxation of V110B51.
import {sha} from './planner.mjs';
import {strictIntegerEnvelope} from './cost_gate_v110b3.mjs';
import {canonical,digestOK,MODEL,prepareV110B5,snapshotReviewConfig} from './review_permit_v110b5.mjs';
import {assessPersonalCost,PROFILE,exact,int,instant} from './personal_paid_cost.mjs';
export const PERMIT_VERSION='AOS_PERSONAL_PAID_PERMIT_V1';
export const RISK=Object.freeze({version:'AOS_PERSONAL_PAID_RISK_V1',provider_invoice_ceiling:'UNVERIFIED',registry_self_restore:'KNOWN_RESIDUAL',spend_cap:'SOFT_DELAYED',scope:'ONE_MANUAL_PUBLIC_SYNTHETIC_ATTEMPT',no_retry:true,disable_revoke_reconcile:true});
export const riskDigest=()=>sha(canonical(RISK));
export const registryIdentity=endpoint=>sha(canonical({endpoint,object_name:'aos-permit-registry-v1',protocol:'AOS_EXTERNAL_CONSUMPTION_V1'}));
const uuid=x=>typeof x==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(x);
const ver=x=>typeof x==='string'&&/^[A-Za-z0-9._-]{1,64}$/.test(x);
const publicJwk=k=>k&&k.kty==='EC'&&k.crv==='P-256'&&!Object.hasOwn(k,'d')&&typeof k.x==='string'&&typeof k.y==='string'&&/^[A-Za-z0-9_-]{43}$/.test(k.x)&&/^[A-Za-z0-9_-]{43}$/.test(k.y)&&
 Object.keys(k).every(x=>['kty','crv','x','y','ext','key_ops','alg','use'].includes(x))&&(k.key_ops===undefined||Array.isArray(k.key_ops)&&k.key_ops.length===1&&k.key_ops[0]==='verify')&&(k.alg===undefined||k.alg==='ES256')&&(k.use===undefined||k.use==='sig');
export const reviewFingerprint=k=>sha(canonical({kty:k.kty,crv:k.crv,x:k.x,y:k.y}));
export const validPins=p=>p&&publicJwk(p.reviewJwk)&&typeof p.endpoint==='string'&&/^https:\/\/[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev\/v1\/consume$/.test(p.endpoint)&&digestOK(p.generation);
const fields=['version','profile','approval_id','owner_id','model','served_model','tier','rate_card_sha256','request_sha256','payload_sha256','project_ref_sha256','execution_db_sha256','credential_version','key_sha256','deployment_source_sha256','review_key_sha256','registry_identity_sha256','registry_generation_sha256','registry_consumer_key_sha256','registry_credential_version','risk_disclosure_sha256','owner_risk_accepted','budget_evidence_sha256','first_pilot_only','prior_attempt_state','remaining_budget_micros','max_cost_micros','issued_at','valid_until'];
const hashes=fields.filter(k=>k.endsWith('_sha256'));
export async function verifyPersonalPermit({permitJson,signatureHex,cardJson,pins,now,prepared}={}){
 try{
  if(!validPins(pins)||!int(now,0,8640000000000000)||typeof signatureHex!=='string'||!/^[0-9a-f]{128}$/.test(signatureHex))return null;
  const t=strictIntegerEnvelope(permitJson);
  if(!exact(t,fields)||t.version!==PERMIT_VERSION||t.profile!==PROFILE||t.model!==MODEL||t.tier!=='STANDARD_PAID'||!uuid(t.approval_id)||!uuid(t.owner_id)||!ver(t.credential_version)||!ver(t.registry_credential_version)||
   !hashes.every(k=>digestOK(t[k]))||t.owner_risk_accepted!==true||t.first_pilot_only!==true||t.prior_attempt_state!=='NO_PRIOR_ATTEMPT'||!int(t.max_cost_micros,1,100000)||!int(t.remaining_budget_micros,1,Number.MAX_SAFE_INTEGER)||t.max_cost_micros>t.remaining_budget_micros)return null;
  const start=instant(t.issued_at),end=instant(t.valid_until);
  if(!Number.isFinite(start)||!Number.isFinite(end)||start>now||now>=end||end-start>900000)return null;
  if(t.risk_disclosure_sha256!==await riskDigest()||t.review_key_sha256!==await reviewFingerprint(pins.reviewJwk)||t.registry_identity_sha256!==await registryIdentity(pins.endpoint)||t.registry_generation_sha256!==pins.generation)return null;
  const encoded=canonical(t),key=await crypto.subtle.importKey('jwk',pins.reviewJwk,{name:'ECDSA',namedCurve:'P-256'},false,['verify']);
  if(!await crypto.subtle.verify({name:'ECDSA',hash:'SHA-256'},key,Uint8Array.from(signatureHex.match(/../g),x=>parseInt(x,16)),new TextEncoder().encode(encoded)))return null;
  const c=await assessPersonalCost({model:t.model,cardJson,reviewedCardSha256:t.rate_card_sha256,now,maxMicros:t.max_cost_micros});
  const evidence=strictIntegerEnvelope(cardJson);
  // Full signed validity must lie within already observed price evidence.
  if(!(start>=instant(evidence.observed_at)&&start>=instant(evidence.price_effective_from)&&end<=instant(evidence.price_effective_until)))return null;
  if(c.status!=='ESTIMATE_REVIEW_CANDIDATE_ONLY'||c.approval_template.expected_served_model!==t.served_model||c.approval_template.expires_at!==t.valid_until||prepared?.request_sha256!==t.request_sha256||prepared?.payload_sha256!==t.payload_sha256||c.approval_template.payload_sha256!==t.payload_sha256)return null;
  // Existing SQL exact context remains unchanged. The signed digest binds
  // the entire new version, risk, budget and registry fields to that record.
  return {permit:t,approval:{...c.approval_template,approval_id:t.approval_id,owner_id:t.owner_id},context:{review_permit_sha256:await sha(encoded),project_ref_sha256:t.project_ref_sha256,execution_db_sha256:t.execution_db_sha256,credential_version:t.credential_version,deployment_source_sha256:t.deployment_source_sha256,approved_cap_micros:t.max_cost_micros}};
 }catch{return null;}
}
const extras=['AOS_GEMINI_PROFILE','AOS_REGISTRY_CONSUMER_KEY','AOS_REGISTRY_CREDENTIAL_VERSION','AOS_GEMINI_PILOT_APPROVAL_STATE'];
export const personalSnapshot=env=>[...snapshotReviewConfig(env),...extras.map(k=>env(k)??null)];
export function createPersonalAdmission(env,pins,{consumerKey}={}){
 return async ({model,owner,id,prepared})=>{
  try{
   if(!validPins(pins)||!digestOK(consumerKey)||env('AOS_GEMINI_PROFILE')!==PROFILE||env('AOS_GEMINI_ENABLED')!=='true'||env('AOS_GEMINI_PILOT_APPROVAL_STATE')!=='FIRST_PILOT_APPROVED'||env('AOS_REGISTRY_CONSUMER_KEY')!==consumerKey||
    model!==MODEL||env('AOS_GEMINI_MODEL')!==model||env('AGENT_OWNER_UID')!==owner||env('AOS_GEMINI_APPROVED_OWNER_UID')!==owner||env('AOS_GEMINI_APPROVED_PROBE_ID')!==id)return null;
   const config=personalSnapshot(env),apiKey=env('AOS_GEMINI_API_KEY'),url=env('SUPABASE_URL');
   if(typeof apiKey!=='string'||!apiKey||typeof url!=='string'||!/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(url))return null;
   const v=await verifyPersonalPermit({permitJson:env('AOS_GEMINI_REVIEW_PERMIT_JSON'),signatureHex:env('AOS_GEMINI_REVIEW_SIGNATURE_HEX'),cardJson:env('AOS_GEMINI_RATE_CARD_JSON'),pins,now:Date.now(),prepared});
   if(!v)return null;const t=v.permit;
   if(t.approval_id!==id||t.owner_id!==owner||t.rate_card_sha256!==env('AOS_GEMINI_REVIEWED_RATE_CARD_SHA256')||String(t.max_cost_micros)!==env('AOS_GEMINI_MAX_COST_MICROS')||
    t.project_ref_sha256!==env('AOS_GEMINI_PROJECT_REF_SHA256')||t.credential_version!==env('AOS_GEMINI_CREDENTIAL_VERSION')||t.deployment_source_sha256!==env('AOS_GEMINI_DEPLOYMENT_SOURCE_SHA256')||t.registry_credential_version!==env('AOS_REGISTRY_CREDENTIAL_VERSION')||
    t.execution_db_sha256!==await sha(url)||t.key_sha256!==await sha(apiKey)||t.registry_consumer_key_sha256!==await sha(consumerKey)||Date.now()>=Date.parse(t.valid_until)||canonical(config)!==canonical(personalSnapshot(env)))return null;
   return {approval:v.approval,context:v.context};
  }catch{return null;}
 };
}
