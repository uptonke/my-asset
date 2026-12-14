// Proposed disabled-only diagnostic entrypoint. Not deployed. No Gemini
// transport path, no key read, no new permission, no arbitrary SQL/REST paths.
import {createPlannerGateway,strictJSON} from './planner.mjs';
const json=(v,status=200)=>new Response(JSON.stringify(v),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});
const err=(code,status)=>json({code},status);
async function bounded(r,max){
 const reader=r.body?.getReader();if(!reader)throw Error('BODY');
 const decoder=new TextDecoder('utf-8',{fatal:true});let n=0,s='';
 try{while(true){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;if(n>max)throw Error('BOUND');s+=decoder.decode(value,{stream:true});}return s+decoder.decode();}
 finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
const exact=(o,keys)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
export function createRuntimeAcceptanceGateway(env,fetcher=fetch){
 return async req=>{
  if(req.method!=='POST')return err('METHOD',405);
  if(req.headers.has('origin'))return err('SERVER_ONLY',403);
  const url=env('SUPABASE_URL'),service=env('SUPABASE_SERVICE_ROLE_KEY');
  if(typeof url!=='string'||!/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(url)||!service)return err('NOT_CONFIGURED',503);
  let b;try{b=strictJSON(await bounded(req,2048),2048);}catch{return err('REQUEST_REJECTED',400);}
  // Reuse exact reviewed owner-authenticated prepare path; restrict its fetch
  // capability to Auth user lookup and make provider secret inaccessible.
  const authOnly=(u,o)=>{if(u!==url+'/auth/v1/user')throw Error('EGRESS_DENIED');return fetcher(u,o);};
  const handler=createPlannerGateway(k=>k==='GEMINI_API_KEY'?undefined:env(k),authOnly);
  try{
   const auth=await handler(new Request(url,{method:'POST',headers:{authorization:req.headers.get('authorization')??''},body:'{"action":"prepare"}'}));
   if(!auth.ok)return auth;
   if(exact(b,['action'])&&b.action==='prepare')return auth;
   const p=strictJSON(await bounded(auth,16384),16384);
   if(env('AOS_GEMINI_ENABLED')!=='false'||p.enabled!==false)return err('DIAGNOSTIC_REQUIRES_DISABLED',503);
   if(exact(b,['action','approval_id','payload_sha256'])&&b.action==='probe'&&b.payload_sha256===p.payload_sha256&&typeof b.approval_id==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(b.approval_id))return err('DISABLED',503);
   if(!exact(b,['action'])||b.action!=='runtime_acceptance')return err('REQUEST_REJECTED',400);
   const headers={apikey:service,Authorization:'Bearer '+service,'Content-Type':'application/json'};
   const call=async(path,method,body)=>{
    const r=await fetcher(url+path,{method,headers,...(body===undefined?{}:{body:JSON.stringify(body)}),redirect:'error',signal:AbortSignal.timeout(15000)});
    if(!r.ok)throw Error('REST_DENIED');return strictJSON(await bounded(r,16384),16384);
   };
   const readSlot=()=>call('/rest/v1/aos_gemini_probe_v110b?select=slot&limit=1','GET');
   const empty=async()=>{const v=await readSlot();return Array.isArray(v)&&v.length===0;};
   if(!await empty())return err('SLOT_NOT_EMPTY',409);
   // SQL NULL owner/approval never match NOT NULL columns; impossible model
   // and payload also violate the table constraints. Finish NULL receipt
   // returns false before UPDATE. These are zero-row RPC reachability probes,
   // not claims, and require separate authorization before live deployment.
   const claim=await call('/rest/v1/rpc/aos_gemini_claim_v110b','POST',{p_owner:null,p_approval:null,p_model:'__aos_diagnostic_never_allowed__',p_payload:'invalid'});
   if(claim!==null)return err('UNEXPECTED_CLAIM_RESULT',503);
   const finish=await call('/rest/v1/rpc/aos_gemini_finish_v110b','POST',{p_owner:null,p_approval:null,p_receipt:null});
   if(finish!==false)return err('UNEXPECTED_FINISH_RESULT',503);
   if(!await empty())return err('SLOT_NOT_EMPTY',409);
   return json({version:'AOS_RUNTIME_ACCEPTANCE_V110B3',owner_authenticated:true,enabled:false,service_table_read:true,
    claim_rpc_no_match:true,finish_rpc_no_match:true,empty_slot:true,provider_call_allowed:false});
  }catch{return err('RUNTIME_ACCEPTANCE_BLOCKED',503);}
 };
}
