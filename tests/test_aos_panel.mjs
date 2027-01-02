import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createPanel } from '../supabase/functions/aos-panel/gateway.mjs';
import { token, key, url } from './aos_gemini_lite_fixture.mjs';

const owner = '00000000-0000-4000-8000-000000000001';
const budget = { rounds:1, input_rate:1000000, output_rate:2000000, max_usd_micros:50000, expires_at:'2099-01-01T00:00:00Z' };
const rates = { openai:[125000,500000], anthropic:[125000,500000] };

function setup(change = () => {}, mutate = () => {}, status, google = () => {}, claude = () => {}, openai = () => {}) {
  const env = { SUPABASE_SERVICE_ROLE_KEY:'fixture-service', SUPABASE_URL:url, SUPABASE_ANON_KEY:'anon', AGENT_OWNER_UID:owner, GEMINI_API_KEY:key,
    AOS_OPENAI_API_KEY:'fake-openai', AOS_ANTHROPIC_API_KEY:'fake-claude',
    AOS_PANEL_RATES:JSON.stringify(rates), AOS_DEBATE_BUDGET:JSON.stringify(budget) };
  const calls = [], tickets=new Map();
  const gateway = createPanel(k => env[k], async (endpoint, init) => {
    if (endpoint.endsWith('/rpc/aos_debate_progress_v1')) {
      (env.events??=[]).push({...JSON.parse(init.body),calls:calls.length});
      return Response.json(!env.rejectProgress);
    }
    if (endpoint.endsWith('/rpc/aos_debate_inputs_v2')) return Response.json({...env.inputs,fred:env.fred??{}});
    if (endpoint.endsWith('/rpc/aos_panel_fred_v1')) return Response.json(env.fred??{});
    if (endpoint.endsWith('/rpc/aos_debate_reserve_v1')) {
      const args=JSON.parse(init.body);
      if (args.p_ticket && env.receipt?.p_ticket===args.p_ticket) return Response.json('DUPLICATE');
      env.receipt=args;
      return Response.json('1');
    }
    if (endpoint.endsWith('/rpc/aos_debate_finish_v1')) {
      env.finished=JSON.parse(init.body);
      env.archive=env.finished.p_archive;
      return Response.json(true);
    }
    if (endpoint === url + '/auth/v1/user') return Response.json({ id:owner, role:'authenticated', is_anonymous:false });
    if (endpoint === url + '/rest/v1/rpc/aos_latest_morning_v1') {
      if (env.morning) return Response.json(env.morning);
      const at = Date.now()-1000;
      return Response.json({version:'AOS_MACRO_BRIEF_V2',date:new Date(at+28800000).toISOString().slice(0,10),
        at,count:1,limited:false,headline:'合成新聞',items:[{title:'合成新聞',source:'測試',summary:'合成摘要',published_at:at}]});
    }
    if (endpoint === url + '/rest/v1/rpc/aos_us_snapshot_v2') return Response.json(env.us);
    if (endpoint === url + '/rest/v1/rpc/aos_debate_close_v4') return Response.json(env.fixture);
    const body = JSON.parse(init.body);
    if (endpoint===url+'/rest/v1/rpc/aos_panel_forecasts_v2') {
      assert.equal(init.headers.apikey,'fixture-service');
      return env.register(body);
    }
    if (endpoint===url+'/rest/v1/rpc/aos_panel_resume_v1') {
      assert.equal(init.headers.apikey,'fixture-service');
      if (body.save_state) {
        const id=crypto.randomUUID();
        tickets.set(id,body);
        return Response.json({id,expires_at:new Date(Date.now()+900000).toISOString()});
      }
      const old=tickets.get(body.take_id);
      if (!old || old.quote_hash!==body.quote_hash || old.holder_id!==body.holder_id) return Response.json(null);
      tickets.delete(body.take_id);
      return Response.json(old.save_state);
    }
    const input = JSON.parse(body.input ?? body.messages?.[0].content ?? body.contents[0].parts[0].text);
    const n = input.turns.length;
    calls.push({ endpoint, headers:init.headers, input, body });
    if (n===1 && status) return new Response('私人資料',{status});
    const turn = { stance:'OPEN', refs:['A'], text:'尚需核對' };
    for (const seq of input.reply_to) turn['reply_' + seq] = '核對時間' + seq + '？';
    if (input.evidence.N1) Object.assign(turn,{refs:['N1'],reviews:'E'.repeat(env.morning?.count ?? 1),future:'等待驗證'});
    if (n===3 && input.evidence.USA) turn.forecasts=[];
    if (input.turns.length>=3) Object.assign(turn,{
      challenge:'COUNTER',
      basis:['匯率在事件前大幅波動','兩市資金流量方向相反','公布時間晚於市場收盤'][input.turns.length-3],
      effect:['價格可能已提前反應','共同資金流假說受到質疑','當日上漲不能歸因於公布'][input.turns.length-3],
    });
    change(n,turn,env);
    const text = JSON.stringify(turn);
    if (n%3 === 0) {
      const data = { modelVersion:'gemini-helium', usageMetadata:{ promptTokenCount:100,
      candidatesTokenCount:40,thoughtsTokenCount:body.generationConfig.maxOutputTokens > 1024 ? 2000 : 800,
      totalTokenCount:body.generationConfig.maxOutputTokens > 1024 ? 2140 : 940 }, candidates:[{ finishReason:'STOP',content:{ role:'model',parts:[{ text }] } }] };
      google(data);
      return Response.json(data);
    }
    const usage = { input_tokens:100, output_tokens:40 };
    const reasoning = body.input && body.reasoning.effort !== 'none';
    const adaptive = body.thinking?.type === 'adaptive';
    if (reasoning || adaptive) usage.output_tokens = 800;
    mutate(n,usage,body);
    if (n%3 === 1) {
      const data = { model:body.model,status:'completed',usage:{ ...usage,total_tokens:100+usage.output_tokens },
        output:[...(reasoning?[{type:'reasoning',summary:'hidden reasoning'}]:[]),{ type:'message',role:'assistant',status:'completed',content:[{ type:'output_text',text }] }] };
      const response = openai(data,n);
      return response instanceof Response ? response : Response.json(data);
    }
    const message = { model:body.model,role:'assistant',stop_reason:'end_turn',content:[{ type:'text',text }],usage };
    claude(message,n);
    return Response.json(message);
  });
  async function send(input = { action:'prepare' }) {
    const response = await gateway(new Request(url + '/functions/v1/aos-panel', { method:'POST',
      headers:{ Authorization:token,'content-type':'application/json' },body:JSON.stringify(input) }));
    const data = await response.json();
    for (const secret of [key,token,'fake-openai','fake-claude']) assert.ok(!JSON.stringify(data).includes(secret));
    return data;
  }
  return { gateway,calls,env,send,generate:p=>send({ action:'generate',payload_sha256:p.payload_sha256 }) };
}

test('free preview binds six role calls and exact rounded costs',async () => {
  const {send,calls,generate} = setup();
  const p = await send();
  assert.equal(calls.length,0);
  assert.equal(p.reserved_usd_micros,2*(8192+2048)+2*(1536+256)+2*(1536+512));
  const result = await generate(p);
  assert.equal(result.attempts,6);
  assert.equal(result.estimated_usd_micros,2*1780+4*33);
  assert.deepEqual(result.case.turns.map(t=>t.reply_to),[[],[1],[1,2],[2,3],[4],[4,5]]);
  assert.ok(calls[3].input.turns[1].text.includes('核對時間1？'));
  assert.equal(calls[1].endpoint,'https://api.openai.com/v1/responses');
  assert.equal(calls[2].endpoint,'https://api.anthropic.com/v1/messages');
  assert.equal(calls[1].headers.Authorization,'Bearer fake-openai');
  assert.equal(calls[2].headers['x-api-key'],'fake-claude');
  assert.equal(calls[2].headers.Authorization,undefined);
});

test('no paid attempt with extra inputs, absent key, changed rates or excessive budget reservation',async () => {
  const s = setup();
  const p = await s.send();
  assert.equal((await s.send({action:'prepare',text:'private'})).code,'INVALID_REQUEST');
  s.env.AOS_PANEL_RATES = JSON.stringify({ ...rates,openai:[130000,500000] });
  assert.equal((await s.generate(p)).attempts,0);
  s.env.AOS_DEBATE_BUDGET = JSON.stringify({ ...budget,max_usd_micros:1 });
  const blocked = await s.send();
  assert.equal(blocked.enabled,false);
  assert.equal((await s.generate(blocked)).attempts,0);
  delete s.env.AOS_OPENAI_API_KEY;
  assert.equal((await s.send()).code,'DISABLED');
  assert.equal(s.calls.length,0);
});

test('stop without fallback on missing challenge, reply or revocation',async () => {
  for (const [count,change] of [[2,(n,t)=>{if(n===1)t.reply_1='同意'}],
    [4,(n,t)=>{if(n===3)delete t.reply_2}], [1,(n,t,e)=>delete e.AOS_ANTHROPIC_API_KEY]]) {
    const s = setup(change);
    const result = await s.generate(await s.send());
    assert.equal(result.attempts,count);
    assert.equal(s.calls.length,count);
    assert.equal(result.case,undefined);
  }
});

test('owner public evidence is bound to confirmation',async () => {
  const now = Date.now;
  Date.now = () => Date.parse('2026-12-31T02:00:00Z');
  try {
    const s = setup();
    const p = await s.send({action:'prepare',source:'MORNING'});
    assert.equal((await s.generate(p)).attempts,0);
    const result = await s.send({action:'generate',source:'MORNING',payload_sha256:p.payload_sha256});
    assert.equal(result.case.turns.length,6);
    assert.ok(result.case.turns.every(t=>t.text.includes('N1 保留，證據不足')));
  } finally { Date.now = now; }
});

test('reject wrong provider identity, missing counts and unverified cache charges',async () => {
  for (const [count,mutate] of [[2,(n,u,b)=>{b.model='unexpected'}],
    [2,(n,u)=>{delete u.output_tokens}], [3,(n,u)=>{if(n===2)u.cache_creation_input_tokens=1}],
    [3,(n,u,b)=>{if(n===2)b.model='unexpected'}]]) {
    const s = setup(undefined,mutate);
    const failed = await s.generate(await s.send());
    assert.equal(failed.attempts,count);
    assert.equal(failed.code,'PANEL_UNVERIFIED');
    assert.equal(failed.case,undefined);
  }
});

test('HQ verifies model assignment, cost, question links and usage against the live gateway contract',async () => {
  const { validatePreview, validateResult } = await import('../assets/js/hq-debate.mjs');
  const s = setup();
  const preview = await s.send();
  validatePreview(preview,true);
  assert.throws(()=>validatePreview(preview));
  for (const mutate of [
    p=>p.steps[2].model='other', p=>p.steps[1].reserved++, p=>p.steps[3].reply_to=[],
    p=>p.steps[4].rates[1]++, p=>p.max_usd_micros=100001, p=>p.enabled=false,
    p=>p.reserved_usd_micros++, p=>p.expires_at='2020-01-01',
  ]) {
    const copy = structuredClone(preview);
    mutate(copy);
    assert.throws(()=>validatePreview(copy,true));
  }
  const result = await s.generate(preview);
  assert.equal((await validateResult(preview,result)).length,6);
  for (const mutate of [r=>r.usage[2].provider='other',r=>r.usage[1].input=0,
    r=>r.usage[0].estimated_usd_micros++,r=>r.case.turns[1].text='edited',r=>r.attempts=5]) {
    const copy = structuredClone(result);
    mutate(copy);
    await assert.rejects(validateResult(preview,copy));
  }
});

test('panel diagnostics identify failed boundary without echoing provider data or retrying',async () => {
  const { panelFailure } = await import('../assets/js/hq-debate.mjs');
  for (const [stage,s] of [
    ['HTTP_429',setup(undefined,undefined,429)],
    ['RESPONSE',setup(undefined,(n,u)=>{if(n===1)delete u.input_tokens})],
    ['TURN',setup((n,t)=>{if(n===1)t.reply_1='私人資料'})],
  ]) {
    const result = await s.generate(await s.send());
    assert.equal(result.stage,stage);
    assert.equal(result.step,2);
    assert.equal(s.calls.length,2);
    assert.match(panelFailure(result),/第 2 次.*OpenAI/);
    assert.doesNotMatch(JSON.stringify(result),/私人資料/);
    assert.equal(result.actual_billed_usd_micros,null);
    const legacy = {...result,step:undefined,stage:undefined};
    assert.match(panelFailure(legacy),/已嘗試 2 次/);
    assert.equal(panelFailure({...result,stage:'私人資料'}),'');
    assert.equal(panelFailure({...result,attempts:7}),'');
  }
});

test('OpenAI constrains each CRO question, citations and per-news codes at generation',async () => {
  const now = Date.now;
  Date.now = () => Date.parse('2026-12-31T02:00:00Z');
  try {
    const schemas = [];
    const s = setup(undefined,(n,u,body)=>{ if (body.input) schemas.push(body.text.format.schema.properties); });
    const source = 'MORNING';
    const p = await s.send({action:'prepare',source});
    const result = await s.send({action:'generate',source,payload_sha256:p.payload_sha256});
    assert.equal(result.attempts,6);
    assert.equal(schemas.length,2);
    for (const [i,id] of [1,4].entries()) {
      const fields = schemas[i];
      assert.equal(fields.refs.minItems,1);
      assert.equal(fields.reviews.pattern,'^[DIUTEC]{1}$');
      const question = new RegExp(fields['reply_'+id].pattern);
      assert.match('如何核對？',question);
      assert.match('如何核對?',question);
      assert.doesNotMatch('待核對。',question);
      assert.doesNotMatch('時間\n如何核對？',question);
    }
  } finally { Date.now = now; }
});

test('CRO validation stops before the auditor and identifies only the rejected field',async () => {
  for (const [reason,patch] of [['QUESTION',{reply_1:'時間不符。'}],['REFS',{refs:[]}],['REPLY',{reply_1:''}]]) {
    const s = setup((n,t)=>{ if(n===1) Object.assign(t,patch); });
    const result = await s.generate(await s.send());
    assert.equal(result.reason,reason);
    const {panelFailure} = await import('../assets/js/hq-debate.mjs');
    assert.ok(panelFailure(result).includes(({QUESTION:'問號',REFS:'證據編號',REPLY:'回應欄位'})[reason]));
    assert.doesNotMatch(panelFailure({...result,reason:'私人資料'}),/私人資料/);
    assert.equal(result.stage,'TURN');
    assert.equal(s.calls.length,2);
    assert.equal(result.case,undefined);
    assert.doesNotMatch(JSON.stringify(result),/時間不符/);
  }
});

test('HQ audits linked replies separately from votes and traces gaps to the speaker', async () => {
  const { auditPanel } = await import('../assets/hq/panel-audit.mjs');
  const turns = Array.from({length:6},(_,i)=>({
    role:['CIO','CRO','AUDITOR'][i%3],stance:'AGAINST',refs:['N1','N2'],
    text:'仍無法歸因。｜逐則：N1 採用，間接傳導；N2 採用，間接傳導'
  }));
  turns[1].text = '時序不明。｜回應#1 如何排除資金輪動與盤中時序影響？';
  turns[2].text = 'N1、N2為間接傳導。｜逐則：N1 採用，間接傳導；N2 排除，關聯不足';
  turns[4].text = '保留。｜回應#4 N1、N2仍未排除資金輪動，如何核對盤中時序？｜逐則：N1 採用，間接傳導；N2 採用，間接傳導';
  turns[4].refs = ['N1'];
  turns[5].text = '需補外資期貨。｜逐則：N1 採用，間接傳導；N2 保留，證據不足';
  const a = auditPanel(turns);
  assert.match(a.flags[2].join(),/N2.*間接傳導.*排除/);
  assert.match(a.flags[4].join(),/N2.*未引用/);
  assert.match(a.flags[4].join(),/#2.*資金輪動/);
  assert.deepEqual(a.gaps,['#6 需補外資期貨。']);
  assert.deepEqual(a.agree,['N1 · 採用，間接傳導']);
  assert.match(a.differ[0],/N2.*#4.*#5.*#6/);
  assert.deepEqual(a.votes,[0,3,0]);
});

test('HQ keeps mixed stances, negation, exact IDs and absent evidence distinct',async () => {
  const { auditPanel } = await import('../assets/hq/panel-audit.mjs');
  const turns = Array.from({length:6},()=>({stance:'OPEN',refs:['N10'],text:'N10 並非間接傳導。｜逐則：N1 排除，關聯不足；N10 排除，關聯不足'}));
  turns[3].stance = 'FOR';
  turns[4].stance = 'AGAINST';
  const a = auditPanel(turns);
  assert.deepEqual(a.votes,[1,1,1]);
  assert.deepEqual(a.flags.flat(),[]);
  assert.deepEqual(a.gaps,[]);
  turns[0].text = 'TWSE 與 TPEX。';
  turns[0].refs = ['TWSE'];
  assert.match(auditPanel(turns).flags[0].join(),/TPEX.*未引用/);
});

test('thinking profiles bind wire settings, metered reasoning, reservations and consent',async () => {
  const {validatePreview,validateResult} = await import('../assets/js/hq-debate.mjs');
  const s = setup();
  s.env.AOS_DEBATE_BUDGET = JSON.stringify({...budget,input_rate:1500000,output_rate:7500000});
  s.env.AOS_PANEL_MAX_USD_MICROS = '100000';
  for (const [depth,limits,total] of [['low-none-off',[1024,512,1024],47616],
    ['medium-medium-low',[3584,1536,1664],87680],['high-high-high',[4352,2048,1920],99968],
    ['low-low-medium',[1024,1024,1792],48896]]) {
    const p = await s.send({action:'prepare',depth});
    assert.equal(p.depth,depth);
    assert.equal(p.reserved_usd_micros,total);
    validatePreview(p,true);
    const changed = structuredClone(p);
    changed.steps[4].output++;
    assert.throws(()=>validatePreview(changed,true));
    const generate = {action:'generate',payload_sha256:p.payload_sha256};
    const before = s.calls.length;
    await s.send({...generate,depth:depth==='low-none-off'?'high-high-high':'low-none-off'});
    assert.equal(s.calls.length,before);
    const result = await s.send({...generate,depth});
    await validateResult(p,result);
    assert.equal(s.calls.length,before+6);
    const [google,openai,claude] = s.calls.slice(before).map(c=>c.body);
    const [g,o,a] = depth.split('-');
    assert.equal(google.generationConfig.thinkingConfig.thinkingLevel,g.toUpperCase());
    assert.equal(openai.reasoning.effort,o);
    assert.equal(claude.thinking.type,a==='off'?'disabled':'adaptive');
    assert.equal(claude.output_config.effort,a==='off'?undefined:a);
    assert.deepEqual([google.generationConfig.maxOutputTokens,openai.max_output_tokens,claude.max_tokens],limits);
    assert.ok(!JSON.stringify(result).includes('hidden reasoning'));
    assert.equal(result.usage[0].output,g==='low'?840:2040);
    assert.equal(result.usage[1].output,o==='none'?40:800);
    assert.equal(result.usage[2].output,a==='off'?40:800);
  }
});

test('invalid or over-budget depth cannot reach providers',async () => {
  const s = setup();
  for(const depth of ['max-high-high','low-high-high-extra',null,['low-none-off'],123]) {
    assert.equal((await s.send({action:'prepare',depth})).code,'INVALID_REQUEST');
  }
  s.env.AOS_DEBATE_BUDGET = JSON.stringify({...budget,max_usd_micros:30000});
  const depth = 'high-high-high';
  const p = await s.send({action:'prepare',depth});
  assert.equal(p.enabled,false);
  assert.equal((await s.send({action:'generate',depth,payload_sha256:p.payload_sha256})).attempts,0);
  assert.equal(s.calls.length,0);
});

test('all 48 profiles reconcile with the six-call budget, including the exact cap',async () => {
  const { validatePreview } = await import('../assets/js/hq-debate.mjs');
  const s = setup();
  const rates = {...budget,input_rate:1500000,output_rate:7500000,max_usd_micros:50000};
  s.env.AOS_DEBATE_BUDGET = JSON.stringify(rates);
  s.env.AOS_PANEL_MAX_USD_MICROS = '99968';
  for (const [g,google] of Object.entries({low:39936,medium:78336,high:89856})) {
    for (const [o,openai] of Object.entries({none:3584,low:4096,medium:4608,high:5120})) {
      for (const [a,claude] of Object.entries({off:4096,low:4736,medium:4864,high:4992})) {
        const p = await s.send({action:'prepare',depth:[g,o,a].join('-')});
        assert.equal(p.reserved_usd_micros,google+openai+claude);
        validatePreview(p,true);
      }
    }
  }
  s.env.AOS_PANEL_MAX_USD_MICROS = '99967';
  const blocked = await s.send({action:'prepare',depth:'high-high-high'});
  assert.equal(blocked.enabled,false);
  assert.throws(()=>validatePreview(blocked,true));
  assert.equal(s.calls.length,0);
});

test('generation stops on excess reasoning usage with no fallback',async () => {
  for (const index of [1,2]) {
    const s = setup(undefined,(n,u,b)=>{if (n===index) u.output_tokens = (b.max_output_tokens ?? b.max_tokens)+1;});
    const depth = 'high-high-high';
    const p = await s.send({action:'prepare',depth});
    const r = await s.send({action:'generate',depth,payload_sha256:p.payload_sha256});
    assert.equal(r.stage,'RESPONSE');
    assert.equal(s.calls.length,index+1);
  }
});

test('Google panel drops thought and signature segments without forwarding or discounting them',async () => {
  for (const depth of ['low-none-off','medium-medium-low','high-high-high']) {
    const s = setup(undefined,undefined,undefined,data=>{
      const parts = data.candidates[0].content.parts;
      parts.unshift({thought:true,text:'hidden reasoning'});
      parts.push({thoughtSignature:'hidden signature'});
      Object.assign(data.usageMetadata,{thoughtsTokenCount:200,totalTokenCount:340});
    });
    const p = await s.send({action:'prepare',depth});
    const result = await s.send({action:'generate',depth,payload_sha256:p.payload_sha256});
    assert.equal(result.attempts,6);
    assert.equal(s.calls[0].body.generationConfig.thinkingConfig.includeThoughts,false);
    assert.equal(result.usage[0].output,240);
    assert.equal(result.usage[3].estimated_usd_micros,580);
    assert.doesNotMatch(JSON.stringify([result,s.calls]),/hidden reasoning|hidden signature/);
  }
});

test('Google rejection reports a bounded cause and never continues or retries',async ()=>{
  const {panelFailure} = await import('../assets/js/hq-debate.mjs');
  for (const [reason,change] of [
    ['MAX_TOKENS',d=>d.candidates[0].finishReason='MAX_TOKENS'],
    ['BLOCKED',d=>d.promptFeedback={blockReason:'private'}],
    ['MODEL',d=>d.modelVersion='private'],
    ['FINISH',d=>d.candidates[0].finishReason='private'],
    ['PARTS',d=>d.candidates[0].content.parts.push({functionCall:{name:'private'}})],
    ['PARTS',d=>d.candidates[0].content.parts.push({text:'private'})],
    ['PARTS',d=>d.candidates[0].content.parts[0].thought=true],
    ['USAGE',d=>delete d.usageMetadata.totalTokenCount],
    ['USAGE',d=>d.usageMetadata.totalTokenCount++],
    ['INPUT_LIMIT',d=>Object.assign(d.usageMetadata,{promptTokenCount:8193,totalTokenCount:9033})],
    ['CANDIDATES',d=>d.candidates=[]],
    ['OUTPUT_LIMIT',d=>Object.assign(d.usageMetadata,{thoughtsTokenCount:985,totalTokenCount:1125})],
  ]) {
    const s = setup(undefined,undefined,undefined,change);
    const result = await s.generate(await s.send());
    assert.equal(result.reason,reason);
    assert.equal(result.stage,'RESPONSE');
    assert.equal(result.attempts,1);
    assert.equal(s.calls.length,1);
    assert.equal(result.case,undefined);
    assert.doesNotMatch(JSON.stringify(result),/private/);
    assert.doesNotMatch(panelFailure(result),/回覆格式或用量無法核對/);
    assert.doesNotMatch(panelFailure({...result,reason:'private'}),/private/);
  }
});

test('panel budget is server-only, bounded and revocable between calls',async ()=>{
  const s = setup((n,t,env)=>{if (!n) delete env.AOS_PANEL_MAX_USD_MICROS;});
  const original = await s.send();
  assert.equal(original.max_usd_micros,50000);
  for (const cap of ['200001','0','1e5','', '-1']) {
    s.env.AOS_PANEL_MAX_USD_MICROS = cap;
    assert.equal((await s.send()).code,'DISABLED');
  }
  s.env.AOS_PANEL_MAX_USD_MICROS = '100000';
  assert.equal((await s.send({action:'prepare',max_usd_micros:100000})).code,'INVALID_REQUEST');
  assert.equal((await s.generate(original)).attempts,0);
  const updated = await s.send();
  assert.equal(updated.max_usd_micros,100000);
  assert.equal((await s.generate(updated)).code,'STOPPED');
  assert.equal(s.calls.length,1);
});

test('standard Claude accepts bounded signed thinking and exposes only the final answer',async ()=>{
  const depth='medium-medium-low';
  const s=setup(undefined,undefined,undefined,undefined,d=>d.content.unshift(
    {type:'thinking',thinking:'private',signature:'x'.repeat(33000)},{type:'redacted_thinking',data:'private'}));
  const p=await s.send({action:'prepare',depth});
  const result=await s.send({action:'generate',depth,payload_sha256:p.payload_sha256});
  assert.equal(result.case?.turns.length,6);
  assert.doesNotMatch(JSON.stringify([result,s.calls[3].input]),/private|xxxxx/);
});

test('Claude rejects incomplete or unmetered responses with safe diagnostics at both turns',async ()=>{
  const {panelFailure}=await import('../assets/js/hq-debate.mjs');
  const depth='medium-medium-low';
  for (const [reason,change] of [
    ['MAX_TOKENS',d=>{d.stop_reason='max_tokens';d.content=[];}],
    ['REFUSAL',d=>d.stop_reason='refusal'],
    ['FINISH',d=>d.stop_reason='private'],
    ['MODEL',d=>d.model='private'],
    ['PARTS',d=>d.content.unshift({type:'text',text:'private'})],
    ['CACHE',d=>d.usage.cache_read_input_tokens=5],
    ['USAGE',d=>delete d.usage],
    ['INPUT_LIMIT',d=>d.usage.input_tokens=12289],
    ['OUTPUT_LIMIT',d=>d.usage.output_tokens=1665],
    ['ENVELOPE',d=>d.content.unshift({type:'thinking',signature:'x'.repeat(65536)})],
  ]) for (const step of [3,6]) {
    const s=setup(undefined,undefined,undefined,undefined,(d,n)=>{if(n+1===step)change(d);});
    const p=await s.send({action:'prepare',depth});
    const failure=await s.send({action:'generate',depth,payload_sha256:p.payload_sha256});
    assert.equal(failure.reason,reason);
    assert.equal(failure.case,undefined);
    assert.equal(s.calls.length,step);
    assert.match(panelFailure(failure),/Anthropic/);
    assert.doesNotMatch(panelFailure(failure),/回覆格式或用量無法核對/);
    assert.doesNotMatch(JSON.stringify(failure),/private|xxxxx/);
  }
});

test('panel historical evidence is validated, dated and bound to both market previews',async ()=>{
  const {validatePreview}=await import('../assets/js/hq-debate.mjs');
  const now=Date.now;
  Date.now=()=>Date.parse('2027-01-01T02:00:00Z');
  try {
    for (const source of ['EVENT','CLOSE']) {
      const s=setup();
      const last='2026-12-31';
      const stats={CBC:{n:30,last,beta:0},DGS2:{n:29,last,beta:null},
        DGS10:{n:31,last,beta:-0.2345},DCOILWTICO:{n:0,last:null,beta:null}};
      s.env.fixture={day:last,as_of:'2027-01-01',closed:false,twse:'加權指數收盤 12345.67 點',
        tpex:'上櫃三大法人買賣超 +1,234 元',context:{},sensitivity:stats};
      const p=await s.send({action:'prepare',source});
      validatePreview(p,true);
      const key=source==='EVENT'?'TWSE':'A';
      const line=p.topic.evidence[key];
      assert.match(line,/DGS10.*-0.2345/);
      assert.match(line,/USD\/TWD.*0.0000/);
      assert.match(line,/DGS2.*樣本不足/);
      assert.match(line,/WTI.*樣本不足/);
      s.env.fixture.recovered={CBC:{n:30,last,beta:-1},DGS2:{n:30,last,beta:null},DGS10:{n:0,last:null,beta:null},DCOILWTICO:{n:0,last:null,beta:null}};
      const recovered=await s.send({action:'prepare',source});
      validatePreview(recovered,true);
      assert.match(recovered.topic.evidence[key],/事後回補.*USD\/TWD -1\.0000/);
      assert.match(recovered.topic.evidence[key],/USD\/TWD 0\.0000/);
      assert.notEqual(recovered.payload_sha256,p.payload_sha256);
      s.env.fixture.recovered.CBC.n=29;
      assert.equal((await s.send({action:'prepare',source})).code,'SOURCE_UNAVAILABLE');
      delete s.env.fixture.recovered;
      const send=()=>s.send({action:'generate',source,payload_sha256:p.payload_sha256});
      stats.CBC={n:30,last:'2026-12-01',beta:1.2345};
      const stale=await s.send({action:'prepare',source});
      assert.match(stale.topic.evidence[key],/USD\/TWD 已過期/);
      assert.doesNotMatch(stale.topic.evidence[key],/1\.2345/);
      stats.CBC={n:30,last,beta:null};
      const flat=await s.send({action:'prepare',source});
      assert.match(flat.topic.evidence[key],/USD\/TWD 因子無變異/);
      stats.CBC.beta=0.5;
      assert.equal((await send()).attempts,0);
      for(const bad of [{n:29,last,beta:1},{n:31,last:'2027-01-01',beta:0},{n:0,last:null,beta:'private'}]){
        stats.CBC=bad;
        assert.equal((await send()).code,'SOURCE_UNAVAILABLE');
      }
      assert.equal(s.calls.length,0);
      stats.CBC={n:30,last,beta:0};
      const result=await send();
      assert.equal(result.case?.turns.length,6);
      assert.ok(s.calls.every(c=>c.input.evidence[key]===line));
    }
  } finally {Date.now=now;}
});

test('round two binds a fresh exact quotation or a distinct hypothetical counterexample to each turn',async ()=>{
  const {validatePreview,validateResult}=await import('../assets/js/hq-debate.mjs');
  const s=setup((n,t)=>{
    if(n===3) Object.assign(t,{challenge:'B',refs:['B'],basis:'新聞發布前甲市場已收盤',effect:'甲市場收盤已早於事件'});
  });
  const p=await s.send();
  validatePreview(p,true);
  assert.equal(s.calls.length,0);
  assert.equal(p.challenge_policy,'NEW_OR_COUNTER_V1');
  assert.throws(()=>validatePreview({...p,challenge_policy:'skip'},true));
  assert.ok(p.steps.slice(3).every(step=>step.task.includes('假設反例')));
  const r=await s.generate(p);
  const turns=await validateResult(p,r);
  assert.equal(s.calls.length,6);
  assert.match(turns[3].text,/新引證 B「新聞發布前甲市場已收盤」/);
  assert.match(turns[4].text,/假設反例 A 若兩市資金流量方向相反，則共同資金流假說受到質疑/);
  assert.equal(s.calls[5].input.turns[4].text,turns[4].text);
  assert.ok(turns.slice(0,3).every(t=>!t.text.includes('｜檢驗：')));
  const props=s.calls.map(({body:b})=>(b.generationConfig?.responseJsonSchema??b.text?.format.schema??b.output_config.format.schema));
  assert.ok(props.slice(0,3).every(x=>!x.properties.challenge));
  for(const schema of props.slice(3)) for(const key of ['challenge','basis','effect']) assert.ok(schema.required.includes(key));
  assert.deepEqual(props[3].properties.challenge.enum,['COUNTER','B','C']);
  assert.deepEqual(props[4].properties.challenge.enum,['COUNTER','C']);
  assert.deepEqual(props[5].properties.challenge.enum,['COUNTER','C']);
  const {canonical}=await import('../supabase/functions/aos-gemini-planner-v110b/review_permit_v110b5.mjs');
  const {sha}=await import('../supabase/functions/aos-gemini-planner-v110b/planner.mjs');
  for (const change of [v=>v.replace('新聞發布前甲市場已收盤','假造新聞發生時間'),v=>v.replace(/｜檢驗：.*?｜回應/,'｜回應')]) {
    const altered=structuredClone(r);
    altered.case.turns[3].text=change(turns[3].text);
    altered.case_sha256=await sha(canonical(altered.case));
    await assert.rejects(validateResult(p,altered));
  }
});

test('reject recycled, ungrounded or missing round-two challenges before any further charge',async ()=>{
  const {panelFailure}=await import('../assets/js/hq-debate.mjs');
  for(const [index,reason,patch] of [
    [3,'CHALLENGE',t=>delete t.challenge],
    [4,'CHALLENGE',t=>t.basis='？'],
    [5,'CHALLENGE',t=>t.effect=t.basis],
    [3,'CHALLENGE',t=>t.effect='｜回應#1 任意內容'],
    [3,'CITATION',t=>Object.assign(t,{challenge:'A',basis:'兩個市場同日收漲'})],
    [3,'CITATION',t=>Object.assign(t,{challenge:'B',basis:'新聞發布前甲市場已收盤'})],
    [3,'CITATION',t=>Object.assign(t,{challenge:'B',refs:['B'],basis:'不存在的假引文'})],
    [4,'REPEAT',t=>t.reply_4='核對 時間１?'],
    [5,'REPEAT',t=>t.basis='匯率在事件前，大幅波動。'],
  ]) {
    const s=setup((n,t)=>{if(n===index)patch(t);});
    const r=await s.generate(await s.send());
    assert.equal(r.reason,reason);
    assert.equal(r.stage,'TURN');
    assert.equal(r.step,index+1);
    assert.equal(s.calls.length,index+1);
    assert.equal(r.case,undefined);
    assert.doesNotMatch(panelFailure(r),/未通過核對|不存在的假引文/);
  }
});

test('market modes bind public observations, reject missing or injected data and disambiguate review C',async ()=>{
  const {auditPanel}=await import('../assets/hq/panel-audit.mjs');
  const {validatePreview}=await import('../assets/js/hq-debate.mjs');
  const rows=Array.from({length:6},()=>({refs:['N1'],stance:'OPEN',text:'N1改列C，目前缺產業曝險資料。｜逐則：N1 保留，存在共同因素'}));
  assert.deepEqual(auditPanel(rows).flags.flat(),[]);
  assert.equal(auditPanel(rows).gaps.length,1);
  rows[1].text='需哪些產業曝險證據？';
  assert.equal(auditPanel(rows).gaps.length,2);
  const s=setup();
  const day=new Date(Date.now()-86400000).toISOString().slice(0,10);
  s.env.us={day,close_utc:'21:00',horizons:{},quotes:{SPX:'5123.45',IXIC:'15001',VIX:'18',XLK:'123.5'},macro:{DGS10:[day,'4.2']}};
  s.env.fixture={day,as_of:new Date(Date.now()+28800000).toISOString().slice(0,10),closed:false,twse:'加權指數收盤 12345.67 點',
    tpex:'上櫃三大法人買賣超 +1,234 元',context:{},sensitivity:Object.fromEntries(['CBC','DGS2','DGS10','DCOILWTICO'].map(k=>[k,{n:0,last:null,beta:null}]))};
  for(const source of ['US','CROSS']){
    const p=await s.send({action:'prepare',source});
    validatePreview(p,true);
    assert.match(p.topic.evidence.USA,/5123.45.*XLK.*123.5/);
    assert.match(p.topic.question,/20/);
    assert.equal(Boolean(p.topic.evidence.TWSE),source==='CROSS');
    assert.match(p.steps[1].task,/替代/);
  }
  s.env.us.quotes.PRIVATE='1';
  assert.equal((await s.send({action:'prepare',source:'US'})).code,'SOURCE_UNAVAILABLE');
  delete s.env.us.quotes.PRIVATE;
  s.env.us.day='2001-01-01';
  assert.equal((await s.send({action:'prepare',source:'US'})).code,'SOURCE_UNAVAILABLE');
  assert.equal(s.calls.length,0);
});

test('US and cross-market panels complete both rounds on the confirmed snapshot',async ()=>{
  const {validateResult}=await import('../assets/js/hq-debate.mjs');
  const now=Date.now;
  Date.now=()=>Date.parse('2027-01-01T02:00:00Z');
  try {
    for (const source of ['US','CROSS']) {
      const s=setup((i,t)=>{ if(i===2) t.reply_1='回應#1：待補產業資料。'; });
      const day='2026-12-31';
      s.env.us={day,close_utc:'21:00',horizons:{},quotes:{SPX:'5123.45',IXIC:'15001',VIX:'18',XLK:'123.5'},macro:{DGS10:[day,'4.2']}};
      s.env.fixture={day,as_of:'2027-01-01',closed:false,twse:'加權指數收盤 12345.67 點',
        tpex:'上櫃三大法人買賣超 +1,234 元',context:{},sensitivity:Object.fromEntries(['CBC','DGS2','DGS10','DCOILWTICO'].map(k=>[k,{n:0,last:null,beta:null}]))};
      const p=await s.send({action:'prepare',source});
      const request={action:'generate',source,auto_forecast:p.auto_forecast,payload_sha256:p.payload_sha256};
      s.env.us.quotes.XLK='124';
      assert.equal((await s.send(request)).attempts,0);
      s.env.us.quotes.XLK='123.5';
      const result=await s.send(request);
      assert.equal(result.attempts,6);
      const turns=await validateResult(p,result);
      assert.match(turns[2].text,/回應#1 待補產業資料/);
      assert.ok(s.calls.every(c=>c.input.evidence.USA.includes('SPX 5123.45')));
    }
  } finally { Date.now=now; }
});

test('standard audit can finish above 1024 metered tokens at steps 3 and 6 without resending',async ()=>{
  const depth='medium-medium-low';
  const s=setup(undefined,(n,usage)=>{
    if (n===2 || n===5) usage.output_tokens=1664;
  },undefined,undefined,d=>{
    if (d.usage.output_tokens>1024 && s.calls.at(-1).body.max_tokens<1664) d.stop_reason='max_tokens';
  });
  const p=await s.send({action:'prepare',depth});
  const result=await s.send({action:'generate',depth,payload_sha256:p.payload_sha256});
  assert.equal(result.case?.turns.length,6);
  assert.equal(s.calls.length,6);
  assert.deepEqual([result.usage[2].output,result.usage[5].output],[1664,1664]);
  const {validateResult}=await import('../assets/js/hq-debate.mjs');
  await validateResult(p,result);
});

test('expanded quote binds both rounds and reserves failed calls across one-use continuation',async ()=>{
  let googleCalls=0;
  const s=setup(undefined,undefined,undefined,d=>{
    if (++googleCalls===2) d.candidates[0].finishReason='MAX_TOKENS';
  });
  s.env.AOS_PANEL_MAX_USD_MICROS='200000';
  s.env.SUPABASE_SERVICE_ROLE_KEY='fixture-service';
  s.env.AOS_DEBATE_BUDGET=JSON.stringify({...budget,input_rate:1500000,output_rate:7500000});
  const depth='medium-medium-low';
  const p=await s.send({action:'prepare',depth});
  assert.deepEqual(p.steps.map(s=>s.output),[6144,2048,3072,8192,3072,4096]);
  assert.equal(p.reserved_usd_micros,144384);
  const {validatePreview,validateResult,validateResume}=await import('../assets/js/hq-debate.mjs');
  validatePreview(p,true);
  const request={action:'generate',depth,payload_sha256:p.payload_sha256};
  const f=await s.send(request);
  assert.equal(f.reason,'MAX_TOKENS');
  assert.equal(f.step,4);
  assert.equal(s.calls.length,4);
  assert.equal(f.resume.failed_reserve,73728);
  assert.equal(f.resume.remaining,80384);
  assert.equal(s.env.receipt.p_amount,144384);
  assert.equal(s.env.finished.p_charge,f.resume.completed_cost+73728);
  assert.equal(s.env.archive,null);
  const resume=validateResume(p,f);
  assert.throws(()=>validateResume(p,{...f,resume:{...f.resume,remaining:1}}));
  const retry={...request,resume_id:f.resume.id};
  assert.equal((await s.send({...retry,depth:'high-high-high'})).attempts,0);
  const r=await s.send(retry);
  assert.equal(s.calls.length,7);
  assert.equal(s.calls[4].input.turns.length,3);
  assert.equal(r.failed_reserve,73728);
  assert.equal(s.env.receipt.p_amount,80384);
  assert.equal(s.env.finished.p_charge,r.estimated_usd_micros-f.resume.completed_cost);
  assert.equal(s.env.archive.result.case_sha256,r.case_sha256);
  assert.equal(r.attempts,7);
  await validateResult(p,r,resume);
  await assert.rejects(validateResult(p,{...r,attempts:8},resume));
  assert.equal((await s.send(retry)).attempts,0);
  assert.equal(s.calls.length,7);
});

test('expanded 48 profiles reconcile with the six-call budget, including the exact cap',async () => {
  const { validatePreview } = await import('../assets/js/hq-debate.mjs');
  const s = setup();
  const rates = {...budget,input_rate:1500000,output_rate:7500000,max_usd_micros:50000};
  s.env.AOS_DEBATE_BUDGET = JSON.stringify(rates);
  s.env.AOS_PANEL_MAX_USD_MICROS = '177152';
  for (const [g,google] of Object.entries({low:47616,medium:132096,high:162816})) {
    for (const [o,openai] of Object.entries({none:3840,low:4352,medium:5632,high:6656})) {
      for (const [a,claude] of Object.entries({off:4352,low:6656,medium:7168,high:7680})) {
        const p = await s.send({action:'prepare',depth:[g,o,a].join('-')});
        assert.equal(p.reserved_usd_micros,google+openai+claude);
        validatePreview(p,true);
      }
    }
  }
  s.env.AOS_PANEL_MAX_USD_MICROS = '177151';
  const blocked = await s.send({action:'prepare',depth:'high-high-high'});
  assert.equal(blocked.enabled,false);
  assert.throws(()=>validatePreview(blocked,true));
  assert.equal(s.calls.length,0);
});

test('a second truncated Google reply stops before another continuation exceeds the cap',async ()=>{
  let googleCalls=0;
  const s=setup(undefined,undefined,undefined,d=>{
    if (++googleCalls>=2) d.candidates[0].finishReason='MAX_TOKENS';
  });
  s.env.AOS_PANEL_MAX_USD_MICROS='200000';
  s.env.SUPABASE_SERVICE_ROLE_KEY='fixture-service';
  s.env.AOS_DEBATE_BUDGET=JSON.stringify({...budget,input_rate:1500000,output_rate:7500000});
  const depth='medium-medium-low';
  const p=await s.send({action:'prepare',depth});
  const request={action:'generate',depth,payload_sha256:p.payload_sha256};
  const f=await s.send(request);
  const blocked=await s.send({...request,resume_id:f.resume.id});
  assert.equal(blocked.resume,undefined);
  assert.equal(blocked.resume_blocked,'BUDGET');
  const {panelFailure}=await import('../assets/js/hq-debate.mjs');
  assert.match(panelFailure(blocked),/已嘗試 5 次。續跑預留將超出單場預算/);
  assert.equal(s.calls.length,5);
});

test('OpenAI response failures at both CRO steps expose fixed diagnostics and stop',async ()=>{
  const {panelFailure}=await import('../assets/js/hq-debate.mjs');
  for (const step of [2,5]) for (const [reason,patch] of [
    ['MAX_TOKENS',{status:'incomplete',incomplete_details:{reason:'max_output_tokens'},output:[]}],
    ['BLOCKED',{status:'incomplete',incomplete_details:{reason:'content_filter'}}],
    ['FINISH',{status:'incomplete',incomplete_details:{reason:'private'}}],
    ['REFUSAL',{output:[{type:'message',content:[{type:'refusal',refusal:'private'}]}]}],
    ['MODEL',{model:'private'}],
    ['PARTS',{output:[]}],
    ['USAGE',{usage:{input_tokens:10,output_tokens:10,total_tokens:15}}],
    ['INPUT_LIMIT',{usage:{input_tokens:12289,output_tokens:1,total_tokens:12290}}],
    ['OUTPUT_LIMIT',{usage:{input_tokens:1,output_tokens:4097,total_tokens:4098}}],
    ['BODY_LIMIT',{extra:'private'.repeat(19000)}],
    ['USAGE',{extra:'private'.repeat(5000),usage:{input_tokens:1,output_tokens:2,total_tokens:4}}],
  ]) {
    const s=setup(undefined,undefined,undefined,undefined,undefined,(data,n)=>{
      if (n+1===step) Object.assign(data,patch);
    });
    s.env.AOS_PANEL_MAX_USD_MICROS='200000';
    s.env.SUPABASE_SERVICE_ROLE_KEY='fixture-service';
    const depth='medium-medium-low';
    const p=await s.send({action:'prepare',depth});
    const f=await s.send({action:'generate',depth,payload_sha256:p.payload_sha256});
    assert.equal(f.reason,reason);
    assert.equal(f.step,step);
    assert.equal(s.calls.length,step);
    assert.match(panelFailure(f),/OpenAI/);
    assert.doesNotMatch(panelFailure(f),/回覆格式或用量無法核對/);
    assert.doesNotMatch(JSON.stringify(f),/private|hidden reasoning/);
    if (['BLOCKED','REFUSAL','MODEL','INPUT_LIMIT','OUTPUT_LIMIT'].includes(reason)) assert.equal(f.resume,undefined);
    if (reason==='MAX_TOKENS') assert.ok(f.resume);
  }
});

test('OpenAI accepts bounded large UTF-8 envelopes at both steps without forwarding metadata',async ()=>{
  const s=setup(undefined,undefined,undefined,undefined,undefined,(data,n)=>{
    data.metadata='不公開'.repeat(4000);
    const body=JSON.stringify(data);
    const size=new TextEncoder().encode(body).length;
    assert.ok(size>32768);
    return new Response(body.padEnd(body.length+(n===1 ? 65536 : 131072)-size));
  });
  s.env.AOS_PANEL_MAX_USD_MICROS='200000';
  const depth='medium-medium-low';
  const p=await s.send({action:'prepare',depth});
  const result=await s.send({action:'generate',depth,payload_sha256:p.payload_sha256});
  assert.equal(result.case?.turns.length,6);
  assert.equal(s.calls.length,6);
  assert.doesNotMatch(JSON.stringify([result,s.calls]),/不公開|hidden reasoning/);
  const {validateResult}=await import('../assets/js/hq-debate.mjs');
  await validateResult(p,result);
});

test('OpenAI distinguishes size, stream, deadline and strict JSON failures without exposing content',async ()=>{
  const {panelFailure}=await import('../assets/js/hq-debate.mjs');
  for (const [reason,body] of [
    ['BODY_LIMIT','私'.repeat(43691)],
    ['BODY_READ',null],
    ['BODY_READ',new Uint8Array([255])],
    ['BODY_TIMEOUT',new ReadableStream({start(c){c.error(new DOMException('private','TimeoutError'));}})],
    ['BODY_JSON','{"private":true,"private":false}'],
    ['BODY_JSON','{"private":'],
    ['BODY_JSON','['.repeat(18)+'0'+']'.repeat(18)],
  ]) {
    const s=setup(undefined,undefined,undefined,undefined,undefined,()=>new Response(body));
    const p=await s.send();
    const f=await s.send({action:'generate',payload_sha256:p.payload_sha256});
    assert.equal(f.reason,reason);
    assert.equal(s.calls.length,2);
    assert.doesNotMatch(panelFailure(f),/回覆格式或用量無法核對|回覆過大或無法解析/);
    assert.doesNotMatch(JSON.stringify(f),/private|私/);
  }
});
test('US historical timing is separate from prospective sector tasks, with abstention and safe failures',async ()=>{
  const {validateResult,validatePreview}=await import('../assets/js/hq-debate.mjs');
  const now=Date.now;
  Date.now=()=>Date.parse('2027-01-01T02:00:00Z');
  try {
    for (const mode of ['saved','missing','closed','none','bad','uncited','unknown','duplicate','unfinished']) {
      const s=setup((i,t)=>{
        t.reviews='D';
        t.refs=['N1','USA'];
        if(i===3) {
          t.forecasts=mode==='none'?[]:[{news:'N1',sector:mode==='bad'?'XLE':'XLK',direction:'UP'}];
          if(mode==='duplicate') t.forecasts.push({...t.forecasts[0],direction:'DOWN'});
          if(mode==='uncited') t.refs=['USA'];
        }
        if(i===4 && mode==='unknown') t.reply_4='N99為何未核對？';
        if(i===5 && mode==='unfinished') t.reply_4='';
      });
      Object.assign(s.env,{SUPABASE_SERVICE_ROLE_KEY:'fixture-service',us:{day:'2026-12-31',close_utc:'21:00',
        quotes:{SPX:'5000',IXIC:'15000',XLK:'100'},macro:{},horizons:mode==='closed'?{}:{1:'2027-01-04',5:'2027-01-08',20:'2027-02-01'}}});
      const writes=[];
      s.env.register=body=>{writes.push(body);return Response.json(mode==='missing'?null:3);};
      const source='US';
      const p=await s.send({action:'prepare',source});
      validatePreview(p,true);
      assert.equal(writes.length,0);
      assert.equal(p.auto_forecast,'SECTOR_SPX_V2');
      assert.equal((await s.send({action:'generate',source,auto_forecast:'SECTOR_SPX_V1',payload_sha256:p.payload_sha256})).attempts,0);
      assert.equal((await s.send({action:'generate',source,payload_sha256:p.payload_sha256})).attempts,0);
      const r=await s.send({action:'generate',source,auto_forecast:p.auto_forecast,payload_sha256:p.payload_sha256});
      assert.equal(writes.length,['saved','missing'].includes(mode)?1:0);
      if(['bad','duplicate','unknown','uncited','unfinished'].includes(mode)){
        assert.equal(r.code,'PANEL_UNVERIFIED');
        continue;
      }
      const turns=await validateResult(p,r);
      assert.ok(turns.every(t=>t.text.includes('N1 排除，時間不符')));
      assert.equal(r.registration,({saved:'SAVED',missing:'UNKNOWN',closed:'CLOSED',none:'NONE'})[mode]);
      if(writes.length){
        assert.equal(writes[0].p_case,r.case_sha256);
        assert.equal(writes[0].p_plans[0].sector,'XLK');
        assert.deepEqual(writes[0].p_votes,turns.slice(3).map((t,i)=>({model:r.usage[i+3].model,stance:t.stance})));
        assert.ok(!JSON.stringify(writes).includes('hidden reasoning'));
      }
    }
  } finally {Date.now=now;}
});

test('early close cutoffs, explicit citations, and one registration after interrupted CRO',async ()=>{
  const now=Date.now;
  Date.now=()=>Date.parse('2026-11-28T01:00:00Z');
  try {
    let first=true,writes=0;
    const s=setup((i,t)=>{
      t.refs=['N1','N2','N3','N4','USA'];
      t.reviews='DIID';
      if(i===3) t.forecasts=[{news:'N3',sector:'XLE',direction:'DOWN'},{news:'N2',sector:'XLI',direction:'UP'}];
      if(i===4 && first) {
        t.future='N9 缺資料';
        first=false;
      }
    });
    const close=Date.parse('2026-11-27T18:00:00Z');
    const items=[-1,0,1,60000].map((ms,i)=>({published_at:close+ms,title:'合成事件'+i,source:'測試',summary:'合成摘要'.repeat(10)}));
    const day='2026-11-27';
    Object.assign(s.env,{SUPABASE_SERVICE_ROLE_KEY:'fixture-service',AOS_PANEL_MAX_USD_MICROS:'200000',
      morning:{version:'AOS_MACRO_BRIEF_V2',date:'2026-11-28',at:Date.now()-1000,count:4,limited:false,headline:items[0].title,items},
      us:{day,close_utc:'18:00',quotes:{SPX:'5000',IXIC:'15000',XLE:'100',XLI:'200'},macro:{},horizons:{1:'2026-11-30',5:'2026-12-04',20:'2026-12-28'}},
      register:args=>{writes++;assert.equal(args.p_plans[0].title,items[2].title);return Response.json(6);}});
    const source='US',depth='medium-medium-low';
    const p=await s.send({action:'prepare',source,depth});
    assert.deepEqual(p.market.late,['N2','N3','N4']);
    const request={action:'generate',source,depth,auto_forecast:p.auto_forecast,payload_sha256:p.payload_sha256};
    const f=await s.send(request);
    assert.equal(f.reason,'REFS');
    assert.equal(writes,0);
    const {validateResume,validateResult}=await import('../assets/js/hq-debate.mjs');
    const r=await s.send({...request,resume_id:f.resume.id});
    const turns=await validateResult(p,r,validateResume(p,f));
    assert.match(turns[5].text,/N1 採用，直接影響；N2 排除，時間不符；N3 排除，時間不符；N4 排除，時間不符/);
    assert.equal(r.registration,'SAVED');
    assert.equal(writes,1);
    assert.equal(s.calls.length,7);
  } finally {Date.now=now;}
});

test('paid panel fails closed without the shared reservation service',async()=>{
  const s=setup();
  delete s.env.SUPABASE_SERVICE_ROLE_KEY;
  const p=await s.send();
  const result=await s.generate(p);
  assert.equal(result.code,'SPEND_UNAVAILABLE');
  assert.equal(s.calls.length,0);
});

test('scheduled panel binds a fresh US brief to standard settings and never regenerates on redelivery',async()=>{
  const s=setup((i,t)=>{
    t.refs=['N1','USA'];
    t.reviews='E';
    if(i===3) t.forecasts=[];
    if(reject && i===1) t.reply_1='無問句';
  });
  let reject=false;
  const at=Date.now()-1000;
  const date=new Date(at+28800000).toISOString().slice(0,10);
  const ticket=crypto.randomUUID();
  const inputs={morning:{date,at,version:'AOS_MACRO_BRIEF_V2',limited:false,count:1,headline:'合成新聞',
    items:[{title:'合成新聞',source:'測試',published_at:at,summary:'合成摘要'}]},
    american:{day:new Date(at-172800000).toISOString().slice(0,10),close_utc:'21:00',quotes:{SPX:'5000',IXIC:'15000',XLE:'100'},
      macro:{},horizons:{1:date,5:new Date(at+604800000).toISOString().slice(0,10),20:new Date(at+2592000000).toISOString().slice(0,10)}}};
  Object.assign(s.env,{AOS_PANEL_MAX_USD_MICROS:'200000',inputs,AOS_DEBATE_BUDGET:JSON.stringify({...budget,input_rate:1500000,output_rate:7500000})});
  s.env.fred={DGS2:[inputs.american.day,'4.85']};
  const run=()=>s.gateway(new Request(url+'/functions/v1/aos-panel',{method:'POST',headers:{'x-aos-ticket':ticket},body:'{}'}));
  inputs.morning.date='2000-01-01';
  assert.equal((await run()).status,409);
  inputs.morning.date=date;
  assert.equal((await run()).status,200);
  assert.equal(s.env.receipt.p_kind,'AUTO');
  assert.equal(s.env.receipt.p_ticket,ticket);
  assert.equal(s.env.archive.preview.depth,'medium-medium-low');
  assert.equal(s.env.archive.preview.source,'US');
  assert.match(s.env.archive.preview.topic.evidence.USA,/DGS2 4\.85%/);
  const {validateResult}=await import('../assets/js/hq-debate.mjs');
  assert.equal((await validateResult(s.env.archive.preview,s.env.archive.result)).length,6);
  assert.equal((await run()).status,429);
  assert.equal(s.calls.length,6);
  assert.deepEqual(s.env.events.map(e=>[e.p_step,e.calls]),[1,2,3,4,5,6].map(n=>[n,n-1]));
  assert.equal(s.env.receipt.p_amount,144384);
  reject=true;
  s.env.receipt=null;
  assert.equal((await run()).status,502);
  assert.equal(s.env.events.at(-1).p_stage,'TURN');
  assert.equal(s.env.events.at(-1).p_reason,'QUESTION');
  assert.equal(s.env.events.at(-1).p_step,2);
  assert.ok(s.env.events.at(-1).p_charge>0);
  s.env.receipt=null;
  s.env.rejectProgress=true;
  assert.equal((await run()).status,503);
  assert.equal(s.calls.length,8);
});

test('freshness binds the latest dated FRED observations, not a news quote or an older capture',async()=>{
  const {validatePreview}=await import('../assets/js/hq-debate.mjs');
  const now=Date.now;
  Date.now=()=>Date.parse('2027-01-04T02:00:00Z');
  try {
    const s=setup();
    const day='2026-12-31';
    s.env.us={day,close_utc:'21:00',horizons:{},quotes:{SPX:'5123.45',IXIC:'15001'},macro:{DGS10:['2026-12-29','4.2']}};
    s.env.fixture={day,as_of:'2027-01-04',closed:false,twse:'加權指數收盤 12345.67 點',
      tpex:'上櫃三大法人買賣超 +1,234 元',context:{DGS10:{day,values:['2026-12-29','4.2']}},
      sensitivity:Object.fromEntries(['CBC','DGS2','DGS10','DCOILWTICO'].map(k=>[k,{n:0,last:null,beta:null}]))};
    s.env.fred={DGS10:[day,'5.06'],DGS2:[day,null],DCOILWTICO:['2026-12-21','80.90']};
    const at=Date.now()-1000;
    s.env.morning={version:'AOS_MACRO_BRIEF_V2',date:'2027-01-04',at,count:1,limited:false,headline:'合成晨報',
      items:[{title:'合成晨報',source:'合成',summary:'十年美債殖利率5.21%，布蘭特上漲',published_at:at}]};
    for (const source of ['US','CROSS','EVENT','CLOSE']) {
      const p=await s.send({action:'prepare',source});
      validatePreview(p,true);
      const evidence=Object.values(p.topic.evidence).join(' ');
      assert.match(evidence,/2026-12-31 DGS10 5\.06%.*距今4日/);
      assert.match(evidence,/DGS2 同日數值衝突/);
      assert.match(evidence,/DTWEXBGS 缺/);
      assert.match(evidence,/WTI現貨 80\.90.*距今14日/);
      assert.doesNotMatch(evidence,/4\.2%/);
      assert.match(p.topic.question,/非即時.*布蘭特/);
      if(source!=='CLOSE') {
        assert.match(evidence,/5\.21%/);
        assert.match(p.topic.question,/N1.*殖利率數值不同/);
      }
    }
    const prepare=()=>s.send({action:'prepare',source:'US'});
    const first=await prepare();
    s.env.morning.items[0].summary='10年期美債殖利率升至5.060%';
    assert.doesNotMatch((await prepare()).topic.question,/殖利率數值不同/);
    s.env.morning.items[0].summary='十年美債殖利率5.21%，布蘭特上漲';
    s.env.fred.DGS10[1]='5.07';
    assert.notEqual((await prepare()).payload_sha256,first.payload_sha256);
    for (const bad of [['2027-01-05','4'],['2026-12-20','4'],[day,'NaN']]) {
      s.env.fred.DGS10=bad;
      assert.equal((await prepare()).code,'SOURCE_UNAVAILABLE');
    }
    assert.equal(s.calls.length,0);
  } finally {Date.now=now;}
});
