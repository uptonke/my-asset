// Fixed AOS preview-only gate. Reuse DEV attestation semantics, no exceptions.
import {evaluateVerification} from './dev_verification_v106.mjs';
export const VERSION='AOS_OFFLINE_RELEASE_GATE_V100';
const gates=Object.freeze([
 {id:'candidate_ci',level:'CI'},
 {id:'offline_security_regression',level:'CI'},
 {id:'static_inventory',level:'CI'},
 {id:'synthetic_e2e',level:'INTEGRATION'},
 {id:'static_report',level:'INTEGRATION'},
 {id:'rollback_rehearsal',level:'INTEGRATION'},
 {id:'independent_review',level:'INTEGRATION'}
].map(Object.freeze));
export function evaluatePreviewRelease(target,observations){
 if(!Array.isArray(observations)||observations.some(o=>o===null||typeof o!=='object'||Object.hasOwn(o,'exception')))throw Error('AOS_NO_EXCEPTION');
 const result=evaluateVerification({target,gates:gates.map(g=>({...g}))},observations);
 return {version:VERSION,scope:'OFFLINE_RESEARCH_PREVIEW',...result,
  ready_for_owner_review:result.strict_status==='PASS',
  live_research_status:'NOT_ADMITTED',production_status:'NOT_ADMITTED',
  provider_permission:false,ledger_write_permission:false,
  model_promotion_enabled:false,multi_agent_authorized:false,
  release_authorized:false,execution_permission:false};
}
export function previewRequiredGates(){return gates.map(g=>({...g}));}
