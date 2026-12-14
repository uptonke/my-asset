// Offline v5 readback review. No provider fetch, no settlement.
// The caller must independently obtain the real DB row and private sidecar,
// signed permit and provider evidence. Hash equality is not attestation.
import {sha} from './planner.mjs';
import {strictIntegerEnvelope} from './cost_gate_v110b3.mjs';
import {canonical,digestOK,prepareV110B5,verifyReviewPermit,PINNED_REVIEW_JWK} from './review_permit_v110b5.mjs';
import {reconcileBilling,reconcilePersonalEstimatedBilling} from './billing_review_v110b4.mjs';
import {verifyPersonalPermit} from './personal_paid_admission.mjs';
import {PROFILE,exact} from './personal_paid_cost.mjs';
const hold=reason=>({status:'PENDING',reason,billing_settled:false,receipt_authenticated:false,execution_permission:false});
const keys=['version','receipt_sha256','review_permit_sha256','project_ref_sha256','execution_db_sha256','credential_version','deployment_source_sha256','approved_cap_micros','provider_response_id_sha256','service_tier','tool_prompt_tokens','evidence_sha256'];
async function reconcileBoundCore({rowJson,sidecarJson,packetJson,expectedEvidenceSha256,permitJson,signatureHex,cardJson,now,billingJson,reviewedBillingSha256,attributionJson,reviewedAttributionSha256,reviewJwk=PINNED_REVIEW_JWK,pins}={},personal=false){
 try{
  const row=strictIntegerEnvelope(rowJson,32768),side=strictIntegerEnvelope(sidecarJson),packet=strictIntegerEnvelope(packetJson,32768);
  const e=side.evidence,r=row.receipt;
  if(personal&&(!exact(packet,['version','profile','review_permit_sha256','receipt','evidence'])||packet.version!=='AOS_PERSONAL_PAID_READBACK_V1'||packet.profile!==PROFILE||packet.review_permit_sha256!==e?.review_permit_sha256))return hold('PERSONAL_PACKET_INVALID');
  if(row.state!=='RECORDED'||row.approval_id!==side.approval_id||Date.parse(row.recorded_at)!==Date.parse(side.recorded_at)||Date.parse(row.recorded_at)<Date.parse(row.claimed_at)||
     !Number.isFinite(Date.parse(row.recorded_at))||Date.parse(row.recorded_at)>now||!e||Object.keys(e).length!==keys.length||!keys.every(k=>Object.hasOwn(e,k))||
     e.version!=='AOS_RECEIPT_EVIDENCE_V110B51'||!digestOK(expectedEvidenceSha256)||e.evidence_sha256!==expectedEvidenceSha256||
     canonical(e)!==canonical(packet.evidence)||canonical(r)!==canonical(packet.receipt)||e.receipt_sha256!==r.receipt_sha256)return hold('INDEPENDENT_READBACK_MISMATCH');
  if(['PRE_SEND_BLOCKED','APPROVAL_EXPIRED'].includes(r.status)&&[e.provider_response_id_sha256,e.service_tier,e.tool_prompt_tokens].some(v=>v!==null))return hold('RECEIPT_STATE_CONTRADICTION');
  const {evidence_sha256,...body}=e;
  if(await sha(canonical(body))!==evidence_sha256)return hold('EVIDENCE_HASH_MISMATCH');
  const p=await prepareV110B5(row.model);
  const v=await (personal?verifyPersonalPermit:verifyReviewPermit)({permitJson,signatureHex,reviewJwk,pins,cardJson,now:Date.parse(row.claimed_at),prepared:p});
  if(!v||row.review_permit_sha256!==v.context.review_permit_sha256||row.execution_db_sha256!==v.context.execution_db_sha256||Object.keys(v.context).some(k=>v.context[k]!==e[k])||
    Object.keys(v.approval).some(k=>k==='expires_at'?Date.parse(row[k])!==Date.parse(v.approval[k]):row[k]!==v.approval[k]))return hold('PERMIT_READBACK_MISMATCH');
  // A separately reviewed attribution envelope binds the provider evidence
  // to this exact DB sidecar, project, tier and (when available) response ID.
  let attributed=false;
  if(typeof billingJson==='string'&&digestOK(reviewedBillingSha256)&&digestOK(reviewedAttributionSha256)){
   const x=strictIntegerEnvelope(attributionJson);
   const expected={version:'AOS_BILLING_ATTRIBUTION_V110B51',billing_sha256:reviewedBillingSha256,evidence_sha256,approval_id:row.approval_id,
    project_ref_sha256:e.project_ref_sha256,execution_db_sha256:e.execution_db_sha256,credential_version:e.credential_version,provider_response_id_sha256:e.provider_response_id_sha256,service_tier:e.service_tier};
   attributed=canonical(x)===canonical(expected)&&await sha(canonical(x))===reviewedAttributionSha256;
  }
  if(!attributed&&billingJson!==undefined)return hold('ATTRIBUTION_EVIDENCE_PENDING');
  const result=await (personal?reconcilePersonalEstimatedBilling:reconcileBilling)({receiptJson:JSON.stringify(packet.receipt),readbackJson:JSON.stringify(r),expectedReceiptSha256:r.receipt_sha256,
   approvalJson:JSON.stringify(v.approval),cardJson,reviewedCardSha256:v.permit.rate_card_sha256,claimedAt:new Date(row.claimed_at).toISOString(),now,
   billingJson,reviewedBillingSha256,approvedMaxMicros:e.approved_cap_micros,prepareRequest:prepareV110B5});
  // Keep alerts; never upgrade incomplete provider identity/tier/usage to a
  // clean reconciliation candidate, even with a supplied billing label.
  const candidate=result.status===(personal?'ESTIMATE_CLASSIFICATION_CANDIDATE':'RECONCILIATION_REVIEW_CANDIDATE');
  if(candidate&&(!digestOK(e.provider_response_id_sha256)||e.service_tier!=='STANDARD'||e.tool_prompt_tokens!==0))
   return {...result,status:'PENDING',reason:'PROVIDER_EVIDENCE_INCOMPLETE'};
  // Only the complete bound wrapper can emit the personal review candidate.
  if(personal&&candidate){
   if(!attributed)return {...result,status:'PENDING',reason:'ATTRIBUTION_EVIDENCE_PENDING'};
   const {full_readback_reviewed,...classification}=result;
   return {...classification,status:'RECONCILIATION_REVIEW_CANDIDATE'};
  }
  return result;
 }catch{return hold('EVIDENCE_INVALID');}
}

export function reconcileBillingV110B5(args={}){return reconcileBoundCore(args,false);}
// Independent readback uses the separately retained signed V1 packet and
// original source pins; never infer settlement or a subsequent permit.
export async function reconcilePersonalPaidReadback(args={}){
 const r=await reconcileBoundCore(args,true);
 return {...r,version:'AOS_PERSONAL_PAID_BILLING_REVIEW_V1',profile:PROFILE,provider_hard_cap_verified:false,all_request_charges_covered:false,billing_settled:false,execution_permission:false,next_pilot_allowed:false};
}
