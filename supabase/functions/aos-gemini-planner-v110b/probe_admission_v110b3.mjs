// Server-side, fail-closed pre-send admission. No network or secret access here.
// A reviewed card and a separate exact owner/approval authorization are required.
// A local reservation is NOT a provider invoice cap.
import {assessCost} from './cost_gate_v110b3.mjs';
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
export function createProbeAdmission(env,clock=Date.now){
 return async ({model,owner,id,prepared})=>{
  if(env('AOS_GEMINI_ENABLED')!=='true'||env('AOS_GEMINI_MODEL')!==model||
     !UUID.test(owner??'')||env('AGENT_OWNER_UID')!==owner||
     !UUID.test(id??'')||env('AOS_GEMINI_APPROVED_PROBE_ID')!==id||
     env('AOS_GEMINI_APPROVED_OWNER_UID')!==owner)return null;
  const cap=env('AOS_GEMINI_MAX_COST_MICROS');
  if(typeof cap!=='string'||!/^[1-9][0-9]{0,5}$/.test(cap))return null;
  const result=await assessCost({model,cardJson:env('AOS_GEMINI_RATE_CARD_JSON'),
   reviewedCardSha256:env('AOS_GEMINI_REVIEWED_RATE_CARD_SHA256'),now:clock(),maxMicros:Number(cap)});
  if(result.status!=='REVIEW_CANDIDATE_ONLY'||result.approval_template?.payload_sha256!==prepared?.payload_sha256)return null;
  // assessCost independently reconstructs request + payload. The caller is
  // the fixed planner, never caller-supplied prompts or prepared content.
  return Object.freeze({...result.approval_template,approval_id:id,owner_id:owner});
 };
}
