import { boundedText, sha, strictJSON, validPlan } from '../aos-gemini-planner-v110b/planner.mjs';
import { canonical, MODEL, prepareV110B5 } from '../aos-gemini-planner-v110b/review_permit_v110b5.mjs';

export const endpointFor = model => 'https://generativelanguage.googleapis.com/v1beta/models/' + model + ':generateContent';
export const endpoint = endpointFor(MODEL);
const version = 'AOS_GEMINI_LITE_V1';
const mode = 'PUBLIC_SYNTHETIC_ONLY';

export function json(value, status = 200) {
  return Response.json(value, { status, headers: { 'Cache-Control': 'no-store' } });
}

function fail(code, status, provider_attempted = false) {
  return json({ version, code, provider_attempted }, status);
}

export function usage(meta = {}, outputLimit = 512) {
  if (!meta || typeof meta !== 'object' || Array.isArray(meta)) throw Error('INVALID_USAGE');
  const counts = {
    input_tokens: meta.promptTokenCount ?? null,
    output_tokens: meta.candidatesTokenCount ?? null,
    reasoning_tokens: meta.thoughtsTokenCount ?? null,
    cached_input_tokens: meta.cachedContentTokenCount ?? null,
    total_tokens: meta.totalTokenCount ?? null,
  };
  const { input_tokens: input, output_tokens: output, reasoning_tokens: thinking,
    total_tokens: total, cached_input_tokens: cached } = counts;
  if (!Object.values(counts).every(v => v === null || (Number.isSafeInteger(v) && v >= 0 && v <= 2147483647)))
    throw Error('INVALID_USAGE');
  const known = (input ?? 0) + (output ?? 0) + (thinking ?? 0);
  const complete = ![input, output, thinking].includes(null);
  if ((meta.toolUsePromptTokenCount ?? 0) !== 0 || output > outputLimit ||
      (cached !== null && input !== null && cached > input) ||
      (total !== null && (complete ? known !== total : known > total))) {
    throw Error('INVALID_USAGE');
  }
  return counts;
}

export async function candidate(response, expectedModel = MODEL) {
  const body = strictJSON(await boundedText(response));
  if (body.modelVersion !== expectedModel || body.promptFeedback?.blockReason ||
      !Array.isArray(body.candidates) || body.candidates.length !== 1)
    return null;
  const [{ finishReason, content }] = body.candidates;
  const [part] = content?.parts ?? [];
  if (finishReason !== 'STOP' || content?.role !== 'model' || !Array.isArray(content.parts) ||
      content.parts.length !== 1 || typeof part?.text !== 'string' ||
      (part.thought !== undefined && part.thought !== false) ||
      Object.keys(part).some(k => !['text', 'thought', 'thoughtSignature'].includes(k)))
    return null;
  return { text:part.text, meta:body.usageMetadata };
}

async function accept(response, prepared, binding) {
  const part = await candidate(response);
  if (!part) return fail('RESPONSE_REJECTED', 502, true);
  const plan = strictJSON(part.text, 16384);
  if (!validPlan(plan, prepared.args)) return fail('PLAN_REJECTED', 502, true);
  return json({ ...binding, status: 'PUBLIC_PLAN_VALIDATED', provider_attempted: true,
    plan, plan_sha256: await sha(canonical(plan)), usage: usage(part.meta),
    actual_billed_usd_micros: null, execution_permission: false, ledger_write_permission: false });
}

export function ownerGateway(env, fetcher, reject, run, sources = [], validDepth) {
  async function handle(req) {
    if (req.method !== 'POST') return reject('POST_ONLY', 405);
    if (req.headers.get('content-type')?.split(';')[0].trim() !== 'application/json')
      return reject('INVALID_REQUEST', 400);
    const url = env('SUPABASE_URL'), anon = env('SUPABASE_ANON_KEY'), owner = env('AGENT_OWNER_UID');
    if (!/^https:\/\/[a-z0-9-]+\.supabase\.co$/.test(url ?? '') || !anon ||
        !/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(owner ?? ''))
      return reject('NOT_CONFIGURED', 503);
    const token = req.headers.get('authorization');
    if (!/^Bearer [\w-]+\.[\w-]+\.[\w-]+$/.test(token ?? '') || token === 'Bearer ' + anon)
      return reject('NOT_AUTHENTICATED', 401);
    let request;
    try {
      request = strictJSON(await boundedText(req, 512, 5000), 512);
      const source = request && Object.hasOwn(request, 'source');
      const depth = request && Object.hasOwn(request, 'depth');
      if (depth && !validDepth?.(request.depth)) return reject('INVALID_REQUEST', 400);
      const resume = request && Object.hasOwn(request,'resume_id');
      if (resume && (!validDepth || request.action!=='generate' || typeof request.resume_id!=='string' ||
          !/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(request.resume_id))) return reject('INVALID_REQUEST',400);
      const auto = request && Object.hasOwn(request,'auto_forecast');
      if (auto && (!validDepth || request.action!=='generate' || !['US','CROSS'].includes(request.source) ||
          request.auto_forecast!=='SECTOR_SPX_V2')) return reject('INVALID_REQUEST',400);
      const extra = Number(Boolean(auto)) + Number(Boolean(source)) + Number(Boolean(depth)) + Number(Boolean(resume));
      if ((source && !sources.includes(request.source)) || !request || typeof request !== 'object' || Array.isArray(request) ||
          !(request.action === 'prepare' && Object.keys(request).length === 1 + extra ||
            request.action === 'generate' && Object.keys(request).length === 2 + extra && typeof request.payload_sha256 === 'string'))
        return reject('INVALID_REQUEST', 400);
    } catch {
      return reject('INVALID_REQUEST', 400);
    }
    const key = env('GEMINI_API_KEY');
    const enabled = typeof key === 'string' && /^[\x21-\x7e]{1,512}$/.test(key);
    try {
      const auth = await fetcher(url + '/auth/v1/user', {
        headers: { apikey: anon, Authorization: token }, redirect: 'error', signal: AbortSignal.timeout(10000),
      });
      if (auth.status !== 200) return reject('NOT_AUTHENTICATED', 401);
      const user = strictJSON(await boundedText(auth, 16384, 10000), 16384);
      if (user.id !== owner || user.role !== 'authenticated' || user.is_anonymous !== false)
        return reject('NOT_OWNER', 403);
    } catch {
      return reject('AUTH_UNAVAILABLE', 503);
    }
    const active = () => enabled && env('GEMINI_API_KEY') === key && env('AGENT_OWNER_UID') === owner && env('SUPABASE_URL') === url;
    return run(request, key, active, req);
  }

  return async req => {
    if (new URL(req.url).search) return reject('INVALID_REQUEST', 400);
    const origin = req.headers.get('origin');
    if (origin === null) return handle(req);
    if (origin !== 'https://uptonke.github.io') return reject('ORIGIN_DENIED', 403);
    const response = req.method === 'OPTIONS' ? new Response(null, { status: 204 }) : await handle(req);
    response.headers.set('Access-Control-Allow-Origin', origin);
    response.headers.set('Vary', 'Origin');
    if (req.method === 'OPTIONS') {
      response.headers.set('Access-Control-Allow-Methods', 'POST');
      response.headers.set('Access-Control-Allow-Headers', 'authorization, apikey, content-type');
    }
    return response;
  };
}

export function createLiteGateway(env, fetcher = fetch) {
  return ownerGateway(env, fetcher, fail, async (request, key, active) => {
    const prepared = await prepareV110B5(MODEL);
    const binding = { version, mode, model: MODEL, payload_sha256: prepared.payload_sha256,
      request_sha256: prepared.request_sha256 };
    if (request.action === 'prepare') return json({ ...binding, enabled:active(), provider_attempted: false });
    if (request.payload_sha256 !== prepared.payload_sha256) return fail('INVALID_REQUEST', 400);
    if (!active())
      return fail('DISABLED', 503);
    try {
      const response = await fetcher(endpoint, {
        method: 'POST', redirect: 'error', signal: AbortSignal.timeout(30000),
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key }, body: prepared.wire,
      });
      if (response.status !== 200) return fail('PROVIDER_ERROR', 502, true);
      return await accept(response, prepared, binding);
    } catch {
      return fail('PROVIDER_RESULT_UNVERIFIED', 502, true);
    }
  });
}
