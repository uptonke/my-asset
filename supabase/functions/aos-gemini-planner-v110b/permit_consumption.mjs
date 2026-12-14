// Candidate-only interface to a separately controlled atomic burn authority.
// No production adapter, URL, credentials, pin or network operation here.
export const PINNED_REGISTRY_GENERATION_SHA256=null;
export const CONSUMPTION_VERSION='AOS_EXTERNAL_CONSUMPTION_V1';
const digest=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s)&&s!=='0'.repeat(64);
const uuid=s=>typeof s==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(s);
const exact=(o,ks)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
// Trusted adapter must atomically consume the independently provisioned grant
// matching the signed permit digest and pinned registry generation. It must
// authenticate the authority and return a fresh success only for this attempt.
// A lost response is terminal uncertainty; never retry or treat it as a grant.
export function createPermitConsumer({consume,generation=PINNED_REGISTRY_GENERATION_SHA256,deadlineMs=2000}={}){
 if(typeof consume!=='function'||!digest(generation)||!Number.isInteger(deadlineMs)||deadlineMs<1||deadlineMs>5000)return null;
 return async ({approval:a,context:c}={})=>{
  const expiry=Date.parse(a?.expires_at);
  if(!uuid(a?.approval_id)||!digest(a?.payload_sha256)||!digest(c?.review_permit_sha256)||!digest(c?.execution_db_sha256)||!Number.isFinite(expiry)||expiry<=Date.now())return false;
  const request=Object.freeze({version:CONSUMPTION_VERSION,approval_id:a.approval_id,permit_sha256:c.review_permit_sha256,payload_sha256:a.payload_sha256,execution_db_sha256:c.execution_db_sha256,generation_sha256:generation,expires_at:new Date(expiry).toISOString(),nonce:crypto.randomUUID()});
  let timer;const controller=new AbortController();
  try{
   const deadline=new Promise(resolve=>{timer=setTimeout(()=>{controller.abort();resolve(null);},deadlineMs);});
   const result=await Promise.race([Promise.resolve().then(()=>consume(request,{signal:controller.signal})),deadline]);
   return !controller.signal.aborted&&Date.now()<expiry&&exact(result,[...Object.keys(request),'status'])&&result.status==='CONSUMED'&&Object.keys(request).every(k=>result[k]===request[k]);
  }catch{return false;}finally{clearTimeout(timer);}
 };
}
