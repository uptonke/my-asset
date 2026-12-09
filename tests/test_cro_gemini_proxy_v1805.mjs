import assert from 'node:assert/strict';
import {createGeminiProxy,groupedSchema,decodeGrouped,diagnoseGrouped,compareShadowHuman} from '../supabase/functions/agent-gemini-v1805/proxy.mjs';
const owner='00000000-0000-4000-8000-000000000001';
const config={SUPABASE_URL:'https://synthetic.invalid',SUPABASE_ANON_KEY:'anon',SUPABASE_SERVICE_ROLE_KEY:'service',AGENT_OWNER_UID:owner,GEMINI_API_KEY:'server-only'};
let calls=0,used=0,allow=true,uid=owner,fail=false,invalid=false,auditFail=false;const audits=new Map();let shadow=null;
const proxy=createGeminiProxy(k=>config[k],async(url,opt)=>{
 if(url.endsWith('/auth/v1/user'))return Response.json({id:uid});
 if(url.includes('/rpc/agent_shadow_claim_v183')){
  const b=JSON.parse(opt.body);if(!shadow||shadow.status!=='READY'||b.p_run!==shadow.run_id||b.p_owner!==owner||b.p_model!==shadow.model)return Response.json(false);
  shadow.status='CALLING';return Response.json(true);
 }
 if(url.includes('/rest/v1/agent_shadow_run_v183')){
  if(opt.method==='PATCH'){Object.assign(shadow,JSON.parse(opt.body));return Response.json([shadow]);}
  return Response.json(shadow?[shadow]:[]);
 }
 if(url.includes('/rpc/')){const b=JSON.parse(opt.body);if(b.p_request&&allow)used++;return Response.json({allowed:allow,day_used:used,month_used:used});}
 if(url.includes('/rest/v1/agent_gemini_usage'))return Response.json({});
 if(url.includes('/rest/v1/agent_inference_audit')){
  if(opt.method==='DELETE')return Response.json([]);
  if(opt.method==='POST'){if(auditFail)return Response.json({}, {status:500});const r=JSON.parse(opt.body);audits.set(r.request_id,r);return Response.json([r]);}
  const id=new URL(url).searchParams.get('request_id')?.slice(3);
  if(opt.method==='PATCH'){const r={...audits.get(id),...JSON.parse(opt.body)};audits.set(id,r);return Response.json([r]);}
  return Response.json(id?[audits.get(id)].filter(Boolean):[...audits.values()]);
 }
 calls++;assert.equal(opt.headers['x-goog-api-key'],'server-only');
 if(fail)throw Error('unknown outcome');
 if(!url.endsWith(':generateContent'))return Response.json({supportedGenerationMethods:['generateContent']});
 const b=JSON.parse(opt.body);assert.equal(b.generationConfig.maxOutputTokens,2048);assert.equal(b.generationConfig.candidateCount,1);assert.ok(b.generationConfig.responseSchema.required.includes('decision_draft'));assert.equal(b.tools,undefined);
 const schema=b.generationConfig.responseSchema;
 const groups=Object.fromEntries(Object.entries(schema.properties.groups.properties).map(([g,v])=>[g,{id:v.properties.id.enum[0],priority:'HIGH'}]));
 const answer={contract:'CRO_GROUPED_EVIDENCE_V1806',groups,decision_draft:invalid?'EXECUTION_REPORTED':'DEFER',scenario_draft:'FIXED_TARGET'};
 return Response.json({candidates:[{finishReason:'STOP',content:{parts:[{text:JSON.stringify(answer)}]}}],usageMetadata:{promptTokenCount:100,candidatesTokenCount:10}});
});
const req=(body,origin='https://uptonke.github.io')=>proxy(new Request('https://synthetic.invalid',{method:'POST',headers:{origin,authorization:'Bearer synthetic'},body:JSON.stringify(body)}));
const model='gemini-2.5-flash',body={action:'generate',model,unified:true,rows:[['RET_DIETZ','RETURN','Return',-3,'%']]};
assert.equal((await req({action:'status',model})).status,200);assert.equal(calls,0);
assert.equal((await req(body,'https://evil.invalid')).status,403);assert.equal(calls,0);
uid='other';assert.equal((await req(body)).status,403);uid=owner;
assert.equal((await req({...body,prompt:'arbitrary'})).status,400);assert.equal(calls,0);
assert.equal((await req({...body,model:'arbitrary'})).status,404);
delete config.GEMINI_API_KEY;assert.equal((await req(body)).status,503);config.GEMINI_API_KEY='server-only';
allow=false;assert.equal((await req(body)).status,429);assert.equal(calls,0);allow=true;
const result=await req(body);assert.equal(result.status,200);assert.equal(calls,1);assert.equal(used,1);const returned=await result.json();assert.deepEqual(JSON.parse(returned.candidates[0].content.parts[0].text),{contract:'CRO_EVIDENCE_SELECTION_V120',focus_ids:['RET_DIETZ'],decision_draft:'DEFER',scenario_draft:'FIXED_TARGET'});assert.ok(!JSON.stringify(returned).includes('server-only'));
assert.equal((await req({action:'test',model})).status,200);assert.equal(calls,2);assert.equal(used,2);
fail=true;assert.equal((await req(body)).status,502);assert.equal(calls,3);assert.equal(used,3);
console.log('Authenticated server proxy, allowlist, quota reservation, no client key, uncertain failure and no retry passed');

const multi=[['RET_DIETZ','RETURN','Return',-3,'%'],['RET_MWR','RETURN','MWR',-4,'%'],['EFF_PSR','EFFICIENCY','PSR',33,'%'],['TAIL_JES','TAIL','ES',-22,'%'],['EVT_XI','EVT','Xi',0.2,'']];
const contract='CRO_GROUPED_EVIDENCE_V1806';
const good={contract,groups:{RETURN:{id:'RET_MWR',priority:'HIGH'},EFFICIENCY:{id:'EFF_PSR',priority:'LOW'},TAIL:{id:'TAIL_JES',priority:'HIGH'},EVT:{id:'EVT_XI',priority:'MEDIUM'}},decision_draft:'REVIEW_ONLY',scenario_draft:'NONE'};
assert.deepEqual(decodeGrouped(JSON.stringify(good),multi,true),{contract:'CRO_EVIDENCE_SELECTION_V120',focus_ids:['RET_MWR','TAIL_JES','EVT_XI'],decision_draft:'REVIEW_ONLY',scenario_draft:'NONE'});
assert.deepEqual(groupedSchema(multi,true).properties.groups.properties.RETURN.properties.id.enum,['RET_DIETZ','RET_MWR']);
for(const mutate of [
 x=>{x.groups.RETURN.id='TAIL_JES';},
 x=>{delete x.groups.TAIL;},
 x=>{x.groups.TAIL.priority='URGENT';},
 x=>{x.decision_draft='EXECUTION_REPORTED';},
 x=>{x.groups.UNKNOWN={id:'X',priority:'HIGH'};},
 x=>{x.contract='wrong';},
 x=>{x.free_text='trade';}
]){const x=structuredClone(good);mutate(x);assert.equal(decodeGrouped(JSON.stringify(x),multi,true),null);}
const regular={contract,groups:good.groups};
assert.deepEqual(decodeGrouped(JSON.stringify(regular),multi,false).focus_ids,['RET_MWR','TAIL_JES','EVT_XI']);
assert.equal(decodeGrouped(JSON.stringify(good),multi,false),null);
fail=false;invalid=true;const rejected=await req(body);assert.equal(rejected.status,422);assert.deepEqual(await rejected.json(),{code:'FACT_VALIDATION'});assert.equal(calls,4);assert.equal(used,4);
console.log('Grouped evidence contract: distinct groups by construction, deterministic tie order, strict rejection, no retry');
const last=[...audits.values()].at(-1);assert.equal(last.reason,'DECISION_ENUM');assert.equal(last.result,'FAIL');assert.equal(last.raw_state,'RETAINED');assert.ok(last.prompt_sha256.length===64);assert.deepEqual(last.candidate_ids,[['RET_DIETZ','RETURN']]);
assert.equal(diagnoseGrouped('bad json',multi,true).reason,'INVALID_JSON');
const beforeCalls=calls,beforeUsed=used;
const list=await req({action:'audit_list'});assert.equal(list.status,200);
const replay=await req({action:'audit_replay',request_id:last.request_id});assert.equal(replay.status,200);assert.equal((await replay.json()).reason,'DECISION_ENUM');
assert.equal(calls,beforeCalls);assert.equal(used,beforeUsed);
uid='other';assert.equal((await req({action:'audit_list'})).status,403);uid=owner;
auditFail=true;invalid=false;assert.equal((await req(body)).status,503);assert.equal(calls,beforeCalls);


auditFail=false;fail=false;invalid=false;allow=true;uid=owner;
const shadowId='00000000-0000-4000-8000-000000000002';
shadow={run_id:shadowId,status:'READY',model,context:{rows:body.rows}};
const sb={...body,action:'shadow_generate',owner_id:owner,run_id:shadowId};
const workerReq=(b,origin)=>proxy(new Request('https://synthetic.invalid',{method:'POST',headers:{authorization:'Bearer service',...(origin?{origin}:{})},body:JSON.stringify(b)}));
const beforeShadow=calls;
assert.equal((await req(sb)).status,403);
assert.equal((await workerReq(sb,'https://uptonke.github.io')).status,403);
assert.equal((await workerReq({...sb,owner_id:'00000000-0000-4000-8000-000000000003'})).status,403);
assert.equal((await workerReq({...sb,rows:[['RET_DIETZ','RETURN','Return',9,'%']]})).status,400);
assert.equal(calls,beforeShadow);
const shadowResponse=await workerReq(sb);assert.equal(shadowResponse.status,200);
const shadowAnswer=await shadowResponse.json();assert.equal(shadow.audit_request_id,shadowAnswer.audit_request_id);
assert.equal(calls,beforeShadow+1);assert.equal(shadow.status,'CALLING');
assert.equal((await workerReq(sb)).status,400);assert.equal(calls,beforeShadow+1);
console.log('Shadow service-only request, source binding and duplicate claim passed');

const ss={anchor_policy:'RECORDED_ANCHOR_REBASE_V2',cost_bps:28,cash_annual_bps:0,assets:[{id:'AAA',currency:'TWD',baseline_bps:10000}]};
const resultPair={status:'ARCHIVED_PROXY_RESEARCH_ONLY',protocol:'FIRST_WEEK_VINTAGE_V1',baseline_return_pct:2,incremental_return_pp:1,anchor_date:'2026-04-18',end_date:'2026-05-16',receipts:[{end:'2026-04-25',payload_sha256:'synthetic'}],anchor:{captured_at:'2026-04-18T04:00:00Z'}};
const aiOut=[{run_id:shadowId,horizon_weeks:4,result:resultPair}],aiSpecs=[{run_id:shadowId,spec:ss}];
const hm={review_client_generated_at:'a',decision_recorded_at:'b'},hmOut=[{...hm,horizon_weeks:4,result:{...resultPair,incremental_return_pp:2}}];
assert.equal(compareShadowHuman(aiOut,aiSpecs,hmOut,[{...hm,spec:ss}]).length,1);
assert.equal(compareShadowHuman(aiOut,aiSpecs,hmOut,[{...hm,spec:{...ss,cost_bps:30}}]).length,0);
assert.equal(compareShadowHuman(aiOut,aiSpecs,[{...hmOut[0],result:{...resultPair,baseline_return_pct:3}}],[{...hm,spec:ss}]).length,0);
