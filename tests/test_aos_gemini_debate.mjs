import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { createDebateGateway } from '../supabase/functions/aos-gemini-debate/gateway.mjs';
import { token, key, url } from './aos_gemini_lite_fixture.mjs';

const MODEL = 'gemini-helium';
const owner = '00000000-0000-4000-8000-000000000001';
const budget = { rounds: 3, input_rate: 1000000, output_rate: 2000000, max_usd_micros: 200000,
  expires_at: '2099-01-01T00:00:00Z' };

function setup(options = {}) {
  const calls = [];
  const env = { SUPABASE_SERVICE_ROLE_KEY:'fixture-service', SUPABASE_URL: url, SUPABASE_ANON_KEY: 'anon', AGENT_OWNER_UID: owner, GEMINI_API_KEY: key,
    AOS_DEBATE_BUDGET: JSON.stringify({ ...budget, ...options.policy }), ...options.env };
  const gateway = createDebateGateway(name => env[name], async (endpoint, init) => {
    if (endpoint.endsWith('/rpc/aos_debate_reserve_v1')) {
      assert.equal(JSON.parse(init.body).p_kind,'GEMINI');
      return Response.json(options.block??'1');
    }
    if (endpoint.endsWith('/rpc/aos_debate_finish_v1')) return Response.json(true);
    if (endpoint === url + '/auth/v1/user') {
      assert.equal(init.headers.Authorization, token);
      return Response.json({ id: options.user ?? owner, role:'authenticated', is_anonymous:false });
    }
    if (endpoint.startsWith(url + '/rest/v1/rpc/')) {
      assert.equal(init.headers.Authorization, token);
      assert.equal(init.headers.apikey, 'anon');
      return Response.json(options.sources[endpoint.split('/').pop()]);
    }
    assert.equal(endpoint, 'https://generativelanguage.googleapis.com/v1beta/models/' + MODEL + ':generateContent');
    assert.equal(init.headers['x-goog-api-key'], key);
    assert.equal(init.redirect, 'error');
    const wire = JSON.parse(init.body);
    assert.equal(wire.generationConfig.maxOutputTokens, 512);
    const context = JSON.parse(wire.contents[0].parts[0].text);
    assert.equal(context.turns.length, calls.length);
    calls.push(context);
    if (options.timeout) throw Error(key);
    if (options.disable) delete env.GEMINI_API_KEY;
    const turn = { text:'合成意見' + calls.length, stance: calls.length % 3 === 1 ? 'FOR' : 'AGAINST', ...(context.evidence.N1 ? { refs:['N2'], reviews:'UD' } : { refs:['A'] }), ...options.turn };
    return Response.json({ modelVersion:options.model ?? MODEL, candidates:[{ finishReason:'STOP',
      content:{ role:'model', parts:[{ text:JSON.stringify(turn) }] } }],
      usageMetadata:{ promptTokenCount:100, thoughtsTokenCount:10, candidatesTokenCount:40, totalTokenCount:150, ...options.usage } });
  });
  async function send(input, stream = false) {
    const res = await gateway(new Request(url + '/functions/v1/aos-gemini-debate', { method:'POST',
      headers:{ Accept:stream ? 'application/x-ndjson' : 'application/json', Authorization:token, 'content-type':'application/json' }, body:JSON.stringify(input) }));
    if (stream) return (await res.text()).trim().split('\n').map(line => JSON.parse(line));
    const data = await res.json();
    for (const secret of [owner, token, key]) assert.ok(!JSON.stringify(data).includes(secret));
    return { status:res.status, ...data };
  }
  return { send, calls, env };
}

test('owner preview reserves all turns, real gateway output replays in R-1', async () => {
  const { send, calls } = setup();
  const preview = await send({ action:'prepare' });
  assert.equal(preview.max_calls, 9);
  assert.equal(preview.reserved_usd_micros, 9 * (preview.input_upper + 1024));
  assert.equal(calls.length, 0);
  const result = await send({ action:'generate', payload_sha256:preview.payload_sha256 });
  assert.equal(result.status, 200);
  assert.equal(calls.length, 9);
  assert.equal(calls[1].turns[0].text, '合成意見1');
  assert.equal(result.estimated_usd_micros, 1800);
  assert.equal(result.actual_billed_usd_micros, null);
  assert.equal(result.execution_permission, false);
  const run = spawnSync('python3', ['-m','aos.debate'], { input:JSON.stringify(result.case), encoding:'utf8' });
  assert.equal(run.status, 0, run.stderr);
  assert.equal(JSON.parse(run.stdout).chair.status, 'DISAGREEMENT');
});

test('no provider on owner, configuration, cap, binding or private input failure', async () => {
  for (const options of [{ user:'other' }, { env:{ AOS_DEBATE_BUDGET:'' } }, { policy:{ max_usd_micros:1 } },
    { policy:{ rounds:4 } }, { policy:{ expires_at:'2020-01-01T00:00:00Z' } }, { policy:{ input_rate:0 } }]) {
    const { send, calls } = setup(options);
    const preview = await send({ action:'prepare' });
    assert.notEqual(preview.enabled, true);
    assert.ok((await send({ action:'generate', payload_sha256:preview.payload_sha256 ?? '' })).status >= 400);
    assert.equal(calls.length, 0);
  }
  const { send, calls, env } = setup();
  const preview = await send({ action:'prepare' });
  const input = { action:'generate', payload_sha256:preview.payload_sha256 };
  assert.equal((await send({ ...input, question:'private' })).status, 400);
  env.AOS_DEBATE_BUDGET = JSON.stringify({ ...budget, rounds:1 });
  assert.equal((await send(input)).status, 400);
  assert.equal(calls.length, 0);
});

test('stop after one attempt on unverified usage, revocation, invalid opinion or timeout', async () => {
  for (const options of [{ model:'gemini-3.8-flash' }, { timeout:true }, { disable:true }, { usage:{ totalTokenCount:null } },
    { turn:{ refs:['Z'] } }, { turn:{ refs:[] } }, { turn:{ execute:true } }, { turn:{ role:'CRO' } }]) {
    const { send, calls } = setup(options);
    const preview = await send({ action:'prepare' });
    const result = await send({ action:'generate', payload_sha256:preview.payload_sha256 });
    assert.ok(result.status >= 400);
    assert.equal(result.attempts, 1);
    assert.equal(calls.length, 1);
    assert.equal(result.case, undefined);
  }
});

test('one round at the exact cap, per-request fractional microdollars round up', async () => {
  const policy = { rounds:1, input_rate:1, output_rate:1, max_usd_micros:3 };
  const { send, calls } = setup({ policy });
  const preview = await send({ action:'prepare' });
  assert.equal(preview.reserved_usd_micros, 3);
  const result = await send({ action:'generate', payload_sha256:preview.payload_sha256 });
  assert.equal(result.estimated_usd_micros, 3);
  assert.equal(calls.length, 3);
  const below = setup({ policy:{ ...policy, max_usd_micros:2 } });
  const denied = await below.send({ action:'prepare' });
  assert.equal(denied.enabled, false);
  assert.equal((await below.send({ action:'generate', payload_sha256:denied.payload_sha256 })).status, 503);
  assert.equal(below.calls.length, 0);
});

test('stream exposes ordered roles only until the complete validated transcript', async () => {
  const { validatePreview, validateResult } = await import('../assets/js/hq-debate.mjs');
  for (const disable of [true, false]) {
    const { send } = setup({ disable, policy:{ rounds:1 } });
    const { status, ...preview } = await send({ action:'prepare' });
    assert.equal(preview.model, MODEL);
    validatePreview(preview);
    assert.throws(() => validatePreview({ ...preview, model:'gemini-3.8-flash' }));
    const rows = await send({ action:'generate', payload_sha256:preview.payload_sha256 }, true);
    const result = rows.pop();
    assert.deepEqual(rows, (disable ? ['CIO'] : ['CIO','CRO','AUDITOR']).map((role, i) => ({ seq:i+1, role })));
    if (disable) {
      assert.equal(result.case, undefined);
      await assert.rejects(validateResult(preview, result));
    } else {
      assert.equal((await validateResult(preview, result)).length, 3);
      await assert.rejects(validateResult(preview, { ...result, execution_permission:true }));
      await assert.rejects(validateResult(preview, { ...result, estimated_usd_micros:0 }));
      result.case.turns[0].text = '替換';
      await assert.rejects(validateResult(preview, result));
    }
  }
});

test('public topics use only current owner RPC evidence and bind it to confirmation', async () => {
  const at = Date.now() - 100;
  const day = new Date(at + 28800000).toISOString().slice(0,10);
  const sources = {
    aos_latest_morning_v1:{ version:'AOS_MACRO_BRIEF_V2', date:day, at, count:2, limited:false, headline:'公開事件',
      items:['公開事件','次則事件'].map(title => ({ title, source:'範例社', summary:'摘要', published_at:at-1000 })) },
    aos_debate_close_v2:{ day, closed:false, context:{ CBC:{ day, values:['33.050'] }, BFI82U:{ day, values:['-10','2','3','-5'] } }, twse:'加權指數收盤 12345.67 點', tpex:'上櫃三大法人買賣超 -1,234 元' },
  };
  for (const source of ['MORNING','CLOSE','EVENT']) {
    const { send, calls } = setup({ sources, policy:{ rounds:1 } });
    const preview = await send({ action:'prepare', source });
    assert.equal(preview.source, source);
    const { validatePreview, validateResult } = await import('../assets/js/hq-debate.mjs');
    validatePreview(preview);
    assert.equal(calls.length, 0);
    const evidence = JSON.stringify(preview.topic.evidence);
    assert.equal(evidence.includes('公開事件'), source !== 'CLOSE');
    assert.equal(evidence.includes('12345.67'), source !== 'MORNING');
    const result = await send({ action:'generate', source, payload_sha256:preview.payload_sha256 });
    assert.equal(result.status, 200);
    assert.equal(calls.length, 3);
    await validateResult(preview, result);
    if (source !== 'CLOSE') {
      assert.match(preview.topic.evidence.N2, /次則事件/);
      for (const t of result.case.turns) assert.match(t.text, /N1 排除.*N2 採用/);
    }
    for (const call of calls) assert.deepEqual(call.evidence, preview.topic.evidence);
  }
  const { send, calls } = setup({ sources, policy:{ rounds:1 } });
  const prepare = { action:'prepare', source:'EVENT' };
  const preview = await send(prepare);
  const m = sources.aos_latest_morning_v1;
  m.items[1].summary = '新事件';
  assert.equal((await send({ action:'generate', source:'EVENT', payload_sha256:preview.payload_sha256 })).status, 400);
  for (const bad of [{ count:3 }, { items:[m.items[0],m.items[0]] }, { version:'AOS_MACRO_BRIEF_V1' }]) {
    sources.aos_latest_morning_v1 = { ...m, ...bad };
    assert.equal((await send(prepare)).status, 409);
  }
  for (const count of [22,23]) {
    const items = Array.from({ length:count }, (_,i) => ({ ...m.items[0], title:'新聞' + i, summary:'測'.repeat(160) }));
    sources.aos_latest_morning_v1 = { ...m, count, headline:items[0].title, items };
    assert.equal((await send(prepare)).status, 413);
  }
  sources.aos_latest_morning_v1 = m;
  const priced = setup({ sources, policy:{ rounds:1, input_rate:1500000, output_rate:7500000, max_usd_micros:50000 } });
  const bill = await priced.send(prepare);
  assert.equal(bill.reserved_usd_micros, bill.input_limits.reduce((sum,n) => sum + Math.ceil(1.5*n + 7.5*512), 0));
  assert.ok(bill.enabled && bill.reserved_usd_micros <= 50000);
  const denied = setup({ sources, policy:{ rounds:1, input_rate:1500000, output_rate:7500000, max_usd_micros:bill.reserved_usd_micros-1 } });
  const blocked = await denied.send(prepare);
  assert.equal(blocked.enabled, false);
  assert.equal((await denied.send({ ...prepare, action:'generate', payload_sha256:blocked.payload_sha256 })).status, 503);
  assert.equal(denied.calls.length, 0);
  const incomplete = setup({ sources, policy:{ rounds:1 }, turn:{ reviews:'U' } });
  const quote = await incomplete.send(prepare);
  assert.equal((await incomplete.send({ ...prepare, action:'generate', payload_sha256:quote.payload_sha256 })).attempts, 1);
  for (const close of [null, { ...sources.aos_debate_close_v2, day:'2000-01-01' },
    { ...sources.aos_debate_close_v2, twse:'私人報告' }]) {
    sources.aos_debate_close_v2 = close;
    assert.equal((await send(prepare)).status, 409);
  }
  assert.equal((await send({ ...prepare, source:'PRIVATE' })).status, 400);
  assert.equal((await send({ ...prepare, headline:'代填' })).status, 400);
  assert.equal(calls.length, 0);
});

test('Taipei sessions distinguish prior evidence, current delivery, holidays and rollovers', async () => {
  const { publicTopic } = await import('../supabase/functions/aos-gemini-debate/public.mjs');
  const morning = { version:'AOS_MACRO_BRIEF_V2', date:'2026-12-31', count:1, headline:'新聞', limited:false,
    at:Date.parse('2026-12-31T08:30:00+08:00'), items:[{ title:'新聞', summary:'摘要', source:'社', published_at:Date.parse('2026-12-30T18:00:00Z') }] };
  const market = { day:'2026-12-30', twse:'加權指數收盤 12345.67 點', tpex:'上櫃三大法人買賣超 +1 元',
    closed:false, context:{ CBC:{ day:'2026-12-29', values:['33.050'] }, BFI82U:{ day:'2026-12-30', values:['-9','3','2','-4'] } } };
  const read = time => publicTopic('EVENT', () => url, new Request(url),
    name => Response.json(name.endsWith('morning_v1') ? morning : market), Date.parse(time + '+08:00'));
  for (const [time, mode] of [['08:35','盤前'],['09:00','盤中'],['13:30','收盤待確認'],['18:05','收盤待確認']]) {
    const topic = await read('2026-12-31T' + time);
    assert.ok(topic.question.includes(mode));
    assert.match(topic.evidence.TWSE, /2026-12-30.*2026-12-30.*-4/);
    assert.match(topic.evidence.TPEX, /2026-12-29.*33.050/);
    assert.match(topic.proposition, /背景/);
  }
  market.day = '2026-12-31';
  assert.match((await read('2026-12-31T16:32')).question, /盤後研究/);
  market.closed = true;
  assert.match((await read('2027-01-01T10:00')).question, /假日研究/);
  market.closed = false;
  assert.match((await read('2027-01-02T10:00')).question, /假日研究/);
  assert.match((await read('2027-01-04T08:29')).question, /隔夜研究/);
  market.context.DGS10 = { day:'2026-12-30', values:['2026-12-29','4.01'] };
  market.context.EXPORT = { day:'2026-12-30', values:['2026-11-01','2026-12-09','123.4','-2.3'] };
  const context = (await read('2026-12-31T08:40')).evidence;
  assert.match(context.TWSE, /2026-12-29.*10年.*4[.]01%/);
  assert.match(context.TPEX, /2026-11.*出口.*123[.]4億美元.*-2[.]3%.*2026-12-09/);
  market.context.DGS10.values[0] = '2026-12-27';
  assert.doesNotMatch((await read('2027-01-11T08:40')).evidence.TWSE, /4[.]01%/);
  market.context.EXPORT.values[1] = '2026-12-31';
  await assert.rejects(read('2026-12-31T08:40'), /EXPORT/);
  delete market.context.EXPORT;
  market.context.OMO = { day:'2026-12-30', values:['1.00','2.00','-1.00','3.00','3.00','0.00','9.00'] };
  market.context.CNA_FX = { day:'2026-12-29', values:['12.34'] };
  const observed = (await read('2027-01-04T08:29')).evidence.TPEX;
  assert.match(observed, /2026-12-29.*12[.]34 億美元/);
  assert.match(observed, /2026-12-30 央行.*日淨發行 -1[.]00.*月累計淨發行 0[.]00/);
  market.context.OMO.values[2] = '1.00';
  await assert.rejects(read('2027-01-04T08:29'), /OMO/);
  delete market.context.OMO;
  market.context.CNA_FX.day = '2027-01-05';
  await assert.rejects(read('2027-01-04T08:29'), /CNA_FX/);
  delete market.context.CNA_FX;
  market.context.BFI82U.values[3] = '4';
  await assert.rejects(read('2027-01-04T08:29'));
  market.context = {};
  assert.match((await read('2027-01-04T08:29')).evidence.TWSE, /未取得/);
  await assert.rejects(read('2027-01-20T08:29'));
});

test('panel depth remains unavailable on the Gemini-only endpoint',async () => {
  const {send,calls} = setup();
  assert.equal((await send({action:'prepare',depth:'high-high-high'})).status,400);
  assert.equal(calls.length,0);
});

test('shared daily and monthly holds stop Gemini before generation',async()=>{
  for (const block of ['DAY','MONTH']) {
    const {send,calls}=setup({block});
    const p=await send({action:'prepare'});
    const denied=await send({action:'generate',payload_sha256:p.payload_sha256});
    assert.equal(denied.code,'SPEND_'+block);
    assert.equal(calls.length,0);
  }
});
