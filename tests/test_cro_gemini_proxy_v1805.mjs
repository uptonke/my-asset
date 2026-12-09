import assert from 'node:assert/strict';
import {createGeminiProxy} from '../supabase/functions/agent-gemini-v1805/proxy.mjs';
const owner='00000000-0000-4000-8000-000000000001';
const config={SUPABASE_URL:'https://synthetic.invalid',SUPABASE_ANON_KEY:'anon',SUPABASE_SERVICE_ROLE_KEY:'service',AGENT_OWNER_UID:owner,GEMINI_API_KEY:'server-only'};
let calls=0,used=0,allow=true,uid=owner,fail=false;
const proxy=createGeminiProxy(k=>config[k],async(url,opt)=>{
 if(url.endsWith('/auth/v1/user'))return Response.json({id:uid});
 if(url.includes('/rpc/')){const b=JSON.parse(opt.body);if(b.p_request&&allow)used++;return Response.json({allowed:allow,day_used:used,month_used:used});}
 if(url.includes('/rest/v1/agent_gemini_usage'))return Response.json({});
 calls++;assert.equal(opt.headers['x-goog-api-key'],'server-only');
 if(fail)throw Error('unknown outcome');
 if(!url.endsWith(':generateContent'))return Response.json({supportedGenerationMethods:['generateContent']});
 const b=JSON.parse(opt.body);assert.equal(b.generationConfig.maxOutputTokens,2048);assert.equal(b.generationConfig.candidateCount,1);assert.ok(b.generationConfig.responseSchema.required.includes('decision_draft'));assert.equal(b.tools,undefined);
 return Response.json({candidates:[{finishReason:'STOP',content:{parts:[{text:'{}'}]}}],usageMetadata:{promptTokenCount:100,candidatesTokenCount:10}});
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
const result=await req(body);assert.equal(result.status,200);assert.equal(calls,1);assert.equal(used,1);assert.ok(!(await result.text()).includes('server-only'));
assert.equal((await req({action:'test',model})).status,200);assert.equal(calls,2);assert.equal(used,2);
fail=true;assert.equal((await req(body)).status,502);assert.equal(calls,3);assert.equal(used,3);
console.log('Authenticated server proxy, allowlist, quota reservation, no client key, uncertain failure and no retry passed');
