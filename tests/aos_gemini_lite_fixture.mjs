import assert from 'node:assert/strict';
import { createLiteGateway } from '../supabase/functions/aos-gemini-lite/gateway.mjs';
import { MODEL, prepareV110B5 } from '../supabase/functions/aos-gemini-planner-v110b/review_permit_v110b5.mjs';

const prepared = await prepareV110B5(MODEL);
const key = 'fixture-lite-key';
const token = 'Bearer fixture.owner.jwt';
const owner = '00000000-0000-4000-8000-000000000001';
const url = 'https://example.supabase.co';
const generate = { action: 'generate', payload_sha256: prepared.payload_sha256 };

async function invoke(options = {}) {
  const env = { SUPABASE_URL: url, SUPABASE_ANON_KEY: 'fixture-anon', AGENT_OWNER_UID: owner,
    AOS_LITE_GEMINI_KEY: key, ...options.env };
  const plan = { version: 'AOS_DYNAMIC_PLAN_V030', plan_id: 'fixture-public-probe',
    steps: [{ id: 'nav', tool: 'get_portfolio_snapshot', arguments: prepared.args, depends_on: [] }],
    completion: 'ALL_STEPS_ALL_METRICS_CANDIDATE' };
  const body = { modelVersion: MODEL, candidates: [{ finishReason: 'STOP',
    content: { role: 'model', parts: [{ text: JSON.stringify(plan) }] } }],
    usageMetadata: { promptTokenCount: 90, candidatesTokenCount: 60, thoughtsTokenCount: 10, totalTokenCount: 160 },
    responseId: 'private-provider-id' };
  options.change?.(body);
  const calls = [];
  const gateway = createLiteGateway(name => env[name], async (endpoint, init) => {
    calls.push({ endpoint, init });
    if (endpoint === url + '/auth/v1/user') {
      if (options.disable) delete env.AOS_LITE_GEMINI_KEY;
      return Response.json({ id: owner, role: 'authenticated', is_anonymous: false, ...options.user },
        { status: options.authStatus ?? 200 });
    }
    if (options.timeout) throw new DOMException(key, 'TimeoutError');
    return new Response(options.raw ?? JSON.stringify(body), { status: options.providerStatus ?? 200 });
  });
  const req = new Request(url + '/functions/v1/aos-gemini-lite', {
    method: options.method ?? 'POST',
    headers: { Authorization: token, 'Content-Type': 'application/json', ...options.headers },
    body: options.method === 'GET' ? undefined : options.input ?? JSON.stringify(generate),
  });
  const response = await gateway(req);
  const packet = await response.json();
  assert.equal(response.headers.get('cache-control'), 'no-store');
  for (const secret of [token, key, owner, 'private-provider-id'])
    assert.ok(!JSON.stringify(packet).includes(secret));
  return { packet, calls, status: response.status };
}

export { invoke, generate, token, key, url, prepared, MODEL };

if (process.argv[2] === 'emit') {
  const check = await invoke({ input: '{"action":"prepare"}' });
  const result = await invoke();
  console.log(JSON.stringify([check.packet, result.packet]));
}
