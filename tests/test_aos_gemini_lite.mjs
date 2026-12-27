import assert from 'node:assert/strict';
import { test } from 'node:test';
import { invoke, generate, token, key, url, prepared, MODEL } from './aos_gemini_lite_fixture.mjs';

test('owner prepare never contacts Gemini, including when disabled', async () => {
  for (const enabled of [true, false]) {
    const { status, packet, calls } = await invoke({ input: '{"action":"prepare"}',
      env: { GEMINI_API_KEY: enabled ? key : undefined, AOS_LITE_GEMINI_KEY: 'unused' } });
    assert.equal(status, 200);
    assert.equal(packet.enabled, enabled);
    assert.equal(packet.payload_sha256, prepared.payload_sha256);
    assert.equal(calls.length, 1);
  }
});

test('only the verified non-anonymous owner may submit the fixed request', async () => {
  for (const [options, status] of [
    [{ method: 'GET' }, 405], [{ headers: { origin: url } }, 403], [{ headers: { Authorization: '' } }, 401],
    [{ authStatus: 401 }, 401], [{ user: { id: 'other' } }, 403], [{ user: { role: 'service_role' } }, 403],
    [{ user: { is_anonymous: true } }, 403], [{ user: { is_anonymous: undefined } }, 403],
    [{ env: { AGENT_OWNER_UID: '' } }, 503], [{ env: { GEMINI_API_KEY: '', AOS_LITE_GEMINI_KEY: 'unused', AOS_GEMINI_API_KEY: 'unused' } }, 503],
    [{ disable: true }, 503], [{ env: { SUPABASE_URL: 'https://other.invalid' } }, 503],
    [{ input: '{}' }, 400], [{ input: '{"action":"prepare","action":"generate"}' }, 400],
    [{ input: JSON.stringify({ ...generate, prompt: 'private' }) }, 400],
    [{ input: JSON.stringify({ ...generate, payload_sha256: 'a'.repeat(64) }) }, 400],
  ]) {
    const result = await invoke(options);
    assert.equal(result.status, status);
    assert.equal(result.calls.filter(c => c.endpoint.includes('googleapis.com')).length, 0);
  }
});

test('one fixed wire request with separate owner and provider credentials and no raw provider output', async () => {
  const { packet, calls, status } = await invoke();
  assert.equal(status, 200);
  assert.equal(calls.length, 2);
  const [auth, provider] = calls;
  assert.equal(auth.init.headers.Authorization, token);
  assert.ok(!JSON.stringify(auth).includes(key));
  assert.ok(!JSON.stringify(provider).includes(token));
  assert.equal(provider.endpoint, 'https://generativelanguage.googleapis.com/v1beta/models/' + MODEL + ':generateContent');
  assert.equal(provider.init.body, prepared.wire);
  assert.equal(provider.init.headers['x-goog-api-key'], key);
  assert.equal(provider.init.method, 'POST');
  for (const call of calls) {
    assert.equal(call.init.redirect, 'error');
    assert.ok(call.init.signal instanceof AbortSignal);
  }
  assert.equal(packet.execution_permission, false);
  assert.equal(packet.usage.total_tokens, 160);
  assert.equal(packet.usage.cached_input_tokens, null);
  assert.equal(packet.actual_billed_usd_micros, null);
  assert.equal(packet.plan.steps[0].tool, 'get_portfolio_snapshot');
  const missing = await invoke({ change: b => { delete b.usageMetadata; } });
  assert.equal(missing.packet.usage.total_tokens, null);
});

test('no retries or plan on errors, model mismatch, tool calls or malformed responses', async () => {
  for (const options of [
    { timeout: true }, { providerStatus: 429 }, { raw: 'x'.repeat(262145) },
    { change: b => { b.modelVersion = 'other'; } },
    { change: b => { b.candidates[0].finishReason = 'MAX_TOKENS'; } },
    { change: b => { b.candidates[0].content.parts[0].functionCall = {}; } },
    { change: b => { b.usageMetadata.toolUsePromptTokenCount = 1; } },
    { change: b => { b.usageMetadata.totalTokenCount = 100; } },
    { change: b => { b.candidates[0].content.parts[0].text = '{"steps":[]}'; } },
  ]) {
    const { calls, packet, status } = await invoke(options);
    assert.equal(calls.length, 2);
    assert.ok(status >= 400);
    assert.equal(packet.plan, undefined);
    assert.equal(packet.provider_attempted, true);
  }
});

const site = 'https://uptonke.github.io';

test('only the Terminal origin can preflight and it still needs owner authorization', async () => {
  const { createLiteGateway } = await import('../supabase/functions/aos-gemini-lite/gateway.mjs');
  const handle = createLiteGateway(() => assert.fail('unexpected access'));
  for (const origin of [site, site + '.example.org', 'null']) {
    const response = await handle(new Request(url, { method: 'OPTIONS',
      headers: { origin, 'Access-Control-Request-Method': 'POST' } }));
    assert.equal(response.status, origin === site ? 204 : 403);
    assert.equal(response.headers.get('access-control-allow-origin'), origin === site ? site : null);
    if (origin === site) assert.match(response.headers.get('access-control-allow-headers'), /authorization/);
  }
  const denied = await invoke({ headers: { origin: site }, user: { id: 'other' } });
  assert.equal(denied.status, 403);
  assert.equal(denied.calls.length, 1);
});

test('Terminal uses fixed public input, checks binding, and never retries', async t => {
  const { testGeminiLite } = await import('../assets/js/aos-lite.mjs');
  const bodies = [];
  let mode = 'ok';
  t.mock.method(globalThis, 'fetch', async (endpoint, init) => {
    assert.equal(endpoint, url + '/functions/v1/aos-gemini-lite');
    assert.equal(init.headers.Authorization, token);
    assert.equal(init.redirect, 'error');
    const body = JSON.parse(init.body);
    bodies.push(body);
    if (mode === 'timeout' && body.action === 'generate') throw Error('sensitive');
    const { packet, status } = await invoke({ headers: { origin: site }, input: init.body });
    if (mode === 'binding') packet.payload_sha256 = '0'.repeat(64);
    if (mode === 'forged' && packet.plan) packet.plan.steps[0].tool = 'other';
    return Response.json(packet, { status });
  });
  const run = accept => testGeminiLite(url, 'public', token.slice(7), () => accept, () => {}, new AbortController().signal);
  assert.match(await run(false), /取消/);
  assert.deepEqual(bodies.splice(0), [{ action: 'prepare' }]);
  assert.match(await run(true), /160/);
  assert.deepEqual(bodies.splice(0), [{ action: 'prepare' }, generate]);
  mode = 'binding';
  assert.match(await run(true), /未送出/);
  assert.equal(bodies.splice(0).length, 1);
  for (mode of ['timeout', 'forged']) {
    assert.match(await run(true), /用量/);
    assert.deepEqual(bodies.splice(0), [{ action: 'prepare' }, generate]);
  }
});
