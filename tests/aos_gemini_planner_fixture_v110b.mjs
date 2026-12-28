// Fixed mock fixture, never network or real credentials.
import {prepare,createPlannerGateway,VERSION,sha} from '../supabase/functions/aos-gemini-planner-v110b/planner.mjs';
import {createProbeAdmission} from '../supabase/functions/aos-gemini-planner-v110b/probe_admission_v110b3.mjs';
import {VERSION as COST_VERSION} from '../supabase/functions/aos-gemini-planner-v110b/cost_gate_v110b3.mjs';
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
export const MODEL='gemini-2.5-flash',OWNER='00000000-0000-4000-8000-000000000001',APPROVAL='00000000-0000-4000-8000-000000000002';
export const URL='https://fixture.supabase.co';
export async function fixture(overrides={}){
 const p=await prepare(MODEL);
 const plan={version:'AOS_DYNAMIC_PLAN_V030',plan_id:'fixture-public-probe',steps:[{id:'nav',tool:'get_portfolio_snapshot',arguments:p.args,depends_on:[]}],completion:'ALL_STEPS_ALL_METRICS_CANDIDATE'};
 const approval={approval_id:APPROVAL,owner_id:OWNER,model:MODEL,expected_served_model:MODEL,payload_sha256:p.payload_sha256,rate_card_sha256:'a'.repeat(64),expires_at:new Date(Date.now()+600000).toISOString(),input_upper:4096,output_upper:1024,input_rate:1000000,output_rate:2000000,reserved_micros:6144};
 const card={version:COST_VERSION,model:MODEL,served_model:MODEL,endpoint:'https://generativelanguage.googleapis.com/v1beta/models/'+MODEL+':generateContent',currency:'USD',tier:'STANDARD_PAID',pricing_url:'https://ai.google.dev/gemini-api/docs/pricing',pricing_snapshot_sha256:'a'.repeat(64),bounds_evidence_sha256:'b'.repeat(64),account_evidence_sha256:'c'.repeat(64),observed_at:new Date(Date.now()-1000).toISOString(),expires_at:approval.expires_at,request_sha256:p.request_sha256,payload_sha256:p.payload_sha256,input_upper:4096,output_upper:1024,input_rate:1000000,output_rate:2000000,input_covers_schema_and_overhead:true,output_covers_thinking_and_overhead:true,all_request_charges_covered:true,account_limits_reviewed:true};
 approval.rate_card_sha256=await sha(canonical(card));
 const response={modelVersion:MODEL,candidates:[{finishReason:'STOP',content:{role:'model',parts:[{text:JSON.stringify(plan)}]}}],usageMetadata:{promptTokenCount:100,candidatesTokenCount:50,thoughtsTokenCount:10,totalTokenCount:160}};
 const env={SUPABASE_URL:URL,SUPABASE_ANON_KEY:'fixture-anon',SUPABASE_SERVICE_ROLE_KEY:'fixture-service',AGENT_OWNER_UID:OWNER,AOS_GEMINI_MODEL:MODEL,AOS_GEMINI_ENABLED:'true',GEMINI_API_KEY:'fixture-gemini-key',AOS_GEMINI_APPROVED_PROBE_ID:APPROVAL,AOS_GEMINI_APPROVED_OWNER_UID:OWNER,AOS_GEMINI_MAX_COST_MICROS:'100000',AOS_GEMINI_RATE_CARD_JSON:JSON.stringify(card),AOS_GEMINI_REVIEWED_RATE_CARD_SHA256:approval.rate_card_sha256,...overrides.env};
 const calls=[];let claimed=false,stored=null;
 const fetcher=async(url,opts)=>{
  calls.push({url,opts});
  if(url===URL+'/auth/v1/user')return Response.json({id:overrides.owner??OWNER,role:overrides.role??'authenticated',is_anonymous:overrides.is_anonymous??false},{status:overrides.authStatus??200});
  if(url.endsWith('/aos_gemini_claim_v110b')){
   if(claimed||overrides.denyClaim)return Response.json(null);
   claimed=true;if(overrides.afterClaimEnv)Object.assign(env,overrides.afterClaimEnv);return Response.json({...approval,...overrides.approval});
  }
  if(url.endsWith('/aos_gemini_finish_v110b')){
   if(overrides.finishFail)return Response.json(false);
   stored=JSON.parse(opts.body).p_receipt;return Response.json(true);
  }
  if(url==='https://generativelanguage.googleapis.com/v1beta/models/'+MODEL+':generateContent'){
   if(!claimed)throw Error('UNCLAIMED');
   if(overrides.throwProvider)throw Error('fixture private error');
   return new Response(overrides.raw??JSON.stringify(overrides.response??response),{status:overrides.providerStatus??200});
  }
  throw Error('unexpected endpoint');
 };
 const handler=createPlannerGateway(k=>env[k],fetcher,overrides.noAdmission?undefined:createProbeAdmission(k=>env[k]));
 const invoke=(body={action:'probe',approval_id:APPROVAL,payload_sha256:p.payload_sha256},headers={})=>handler(new Request('https://fixture.invalid',{method:'POST',headers:{authorization:'Bearer fixture-user',...headers},body:typeof body==='string'?body:JSON.stringify(body)}));
 return {p,plan,approval,card,response,calls,invoke,stored:()=>stored,providerCalls:()=>calls.filter(c=>c.url.startsWith('https://generativelanguage.googleapis.com/'))};
}
if(process.argv[2]==='emit'){
 const f=await fixture();const r=await f.invoke();
 process.stdout.write(JSON.stringify({prepared:f.p,packet:await r.json(),stored:f.stored()}));
}
