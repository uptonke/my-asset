import assert from 'node:assert/strict';
import {createGeminiProxy} from '../supabase/functions/agent-gemini-v1805/proxy.mjs';
const owner='00000000-0000-4000-8000-000000000001',run_id='00000000-0000-4000-8000-000000000002',model='gemini-2.5-flash';
const config={SUPABASE_URL:'https://synthetic.invalid',SUPABASE_ANON_KEY:'anon',SUPABASE_SERVICE_ROLE_KEY:'service',AGENT_OWNER_UID:owner,GEMINI_API_KEY:'key'};
const record={run_id,model,ai_status:'READY',evidence_rows:[['TRADE_CASH_DELTA','REBALANCE','Cash weight change',-2,'pp']]};
let provider=0,audit=null;
const proxy=createGeminiProxy(k=>config[k],async(url,opt)=>{
 if(url.endsWith('/auth/v1/user'))return Response.json({id:owner});
 if(url.includes('/cro_trade_research_v1856')){
  if(opt.method==='PATCH'){if(url.includes('ai_status=eq.READY')&&record.ai_status!=='READY')return Response.json([]);Object.assign(record,JSON.parse(opt.body));}
  return Response.json([record]);
 }
 if(url.includes('/rpc/'))return Response.json({allowed:true,day_used:1,month_used:1});
 if(url.includes('/agent_gemini_usage_v1805'))return Response.json({});
 if(url.includes('/agent_inference_audit_v1812')){
  if(opt.method==='DELETE')return Response.json([]);
  if(opt.method==='POST')audit=JSON.parse(opt.body);
  else if(opt.method==='PATCH')Object.assign(audit,JSON.parse(opt.body));
  return Response.json([audit]);
 }
 provider++;
 const p=JSON.parse(opt.body);assert.ok(p.systemInstruction.parts[0].text.includes('never infer motive'));assert.equal(p.generationConfig.responseSchema.properties.decision_draft,undefined);
 return Response.json({candidates:[{finishReason:'STOP',content:{parts:[{text:JSON.stringify({contract:'CRO_GROUPED_EVIDENCE_V1806',groups:{REBALANCE:{id:'TRADE_CASH_DELTA',priority:'HIGH'}}})}]}}],usageMetadata:{}});
});
const body={action:'trade_generate',owner_id:owner,run_id,model};
const req=(b=body,token='service',origin=null)=>proxy(new Request('https://synthetic.invalid',{method:'POST',headers:{authorization:'Bearer '+token,...(origin?{origin}:{})},body:JSON.stringify(b)}));
assert.equal((await req()).status,403);
config.AGENT_TRADE_GEMINI_ENABLED='true';
assert.equal((await req(body,'browser','https://uptonke.github.io')).status,403);
assert.equal((await req({...body,rows:[]})).status,403);
const res=await req();assert.equal(res.status,200);assert.equal(provider,1);assert.equal(audit.prompt_version,'TRADE_EVIDENCE_PROMPT_V1854');assert.equal(audit.result,'PASS');
assert.deepEqual(JSON.parse((await res.json()).candidates[0].content.parts[0].text),{contract:'CRO_EVIDENCE_SELECTION_V120',focus_ids:['TRADE_CASH_DELTA']});
assert.equal((await req()).status,400);assert.equal(provider,1);
console.log('Trade proxy opt-in, owner, immutable evidence, no free text or retry passed');
