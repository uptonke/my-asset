// Synthetic characterization of actual existing proxy; all fetches are mocked.
import assert from 'node:assert/strict';
import {createGeminiProxy} from '../supabase/functions/agent-gemini-v1805/proxy.mjs';
const owner='00000000-0000-4000-8000-000000000001';
const config={SUPABASE_URL:'https://synthetic.invalid',SUPABASE_ANON_KEY:'anon',SUPABASE_SERVICE_ROLE_KEY:'service',AGENT_OWNER_UID:owner,GEMINI_API_KEY:'fixture-only'};
const rows=[['RET_X','RETURN','Synthetic return',0,'%'],['TAIL_X','TAIL','Synthetic tail',-1,'%']];
const model='gemini-2.5-flash';
let calls=0, audit=null;
const proxy=createGeminiProxy(k=>config[k],async(url,opt)=>{
  if(url.endsWith('/auth/v1/user')) return Response.json({id:owner});
  if(url.includes('/rpc/agent_gemini_reserve')) return Response.json({allowed:true,day_used:1,month_used:1});
  if(url.includes('/rest/v1/agent_gemini_usage')) return Response.json({});
  if(url.includes('/rest/v1/agent_inference_audit')){
    if(opt.method==='DELETE') return Response.json([]);
    if(opt.method==='POST'){audit=JSON.parse(opt.body);return Response.json([audit]);}
    if(opt.method==='PATCH'){Object.assign(audit,JSON.parse(opt.body));return Response.json([audit]);}
  }
  assert.ok(url.endsWith(':generateContent'));
  assert.equal(opt.headers['x-goog-api-key'],'fixture-only');
  const b=JSON.parse(opt.body);
  assert.equal(b.generationConfig.maxOutputTokens,2048);
  assert.equal(b.tools,undefined);
  calls++;
  return Response.json({modelVersion:'gemini-fixture-version',usageMetadata:{promptTokenCount:10,candidatesTokenCount:3,thoughtsTokenCount:2,totalTokenCount:15},candidates:[{finishReason:'STOP',content:{parts:[{thought:true,text:'discarded-thought'},{text:JSON.stringify({contract:'CRO_GROUPED_EVIDENCE_V1806',groups:{RETURN:{id:'RET_X',priority:'HIGH'},TAIL:{id:'TAIL_X',priority:'LOW'}},decision_draft:'DEFER',scenario_draft:'NONE'})}]}}]});
});
const response=await proxy(new Request('https://synthetic.invalid',{method:'POST',headers:{origin:'https://uptonke.github.io',authorization:'Bearer synthetic'},body:JSON.stringify({action:'generate',model,unified:true,rows})}));
assert.equal(response.status,200);
assert.equal(calls,1);
assert.equal(audit.result,'PASS');
assert.equal(audit.reason,'VALID');
const raw=await response.text();
assert.ok(!raw.includes('discarded-thought'));
assert.ok(!raw.includes('modelVersion'));
assert.equal(JSON.parse(raw).audit_request_id,audit.request_id);
const fields=['request_id','model','model_version','unified','candidate_ids','contract_version','prompt_version','result','reason','raw_state','input_tokens','output_tokens','thought_tokens','total_tokens','validator_version','raw_text'];
// Synthetic test process only. The archive below is generated from synthetic rows; no real audit or credentials.
console.log(JSON.stringify({rows,model,unified:true,status:response.status,raw,audit_id:audit.request_id,audit:Object.fromEntries(fields.map(k=>[k,audit[k]]))}));
