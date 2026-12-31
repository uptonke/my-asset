import { timingSafeEqual } from 'node:crypto';

const encoder = new TextEncoder();
const routePattern = /^(?:\/(?:functions\/v1\/)?muse-brief)?\/(publish|check|repair)$/;

async function readBounded(req, maxBytes) {
  if (!req.body) return '';
  const reader = req.body.getReader();
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let total = 0, text = '';
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) throw Error('TOO_LARGE');
      text += decoder.decode(value, { stream: true });
    }
    return text + decoder.decode();
  } finally {
    void reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

function parseStrictJSON(text) {
  let i = 0;
  const ws = () => { while (i < text.length && /[ \r\n\t]/.test(text[i])) i++; };
  function str() {
    const m = /"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"/y;
    m.lastIndex = i;
    const r = m.exec(text);
    if (!r) throw Error('INVALID');
    i = m.lastIndex;
    return JSON.parse(r[0]);
  }
  function val(depth) {
    ws();
    if (depth > 8) throw Error('INVALID');
    if (text[i] === '"') return str();
    if (text[i] === '{') {
      i++; ws();
      const obj = Object.create(null);
      if (text[i] === '}') { i++; return obj; }
      while (true) {
        ws();
        const k = str();
        if (Object.hasOwn(obj, k)) throw Error('DUPLICATE_KEY');
        ws();
        if (text[i++] !== ':') throw Error('INVALID');
        obj[k] = val(depth + 1);
        ws();
        const c = text[i++];
        if (c === '}') return obj;
        if (c !== ',') throw Error('INVALID');
      }
    }
    if (text[i] === '[') {
      i++; ws();
      const arr = [];
      if (text[i] === ']') { i++; return arr; }
      while (true) {
        arr.push(val(depth + 1));
        ws();
        const c = text[i++];
        if (c === ']') return arr;
        if (c !== ',') throw Error('INVALID');
      }
    }
    const m = /(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/y;
    m.lastIndex = i;
    const r = m.exec(text);
    if (!r) throw Error('INVALID');
    i = m.lastIndex;
    const v = JSON.parse(r[0]);
    if (typeof v === 'number' && !Number.isFinite(v)) throw Error('INVALID');
    return v;
  }
  const value = val(0);
  ws();
  if (i !== text.length) throw Error('INVALID');
  return value;
}

export function createHandler(env, deliver, audit) {
  return async req => {
    const id = crypto.randomUUID();
    const url = new URL(req.url);
    const match = !url.search && !url.hash ? routePattern.exec(url.pathname) : null;
    const op = match ? match[1] : 'invalid';
    function reply(status, outcome) {
      audit({ id, op, outcome, at: new Date().toISOString() });
      return Response.json({ id, outcome }, { status, headers: { 'Cache-Control': 'no-store' } });
    }
    if (req.method !== 'POST' || op === 'invalid') return reply(405, 'DENIED');
    const publish = env('MUSE_PUBLISH_TOKEN'), repair = env('MUSE_REPAIR_TOKEN');
    const expected = op === 'publish' ? publish : repair;
    if (!/^[0-9a-f]{64}$/.test(expected) || publish === repair) return reply(503, 'DISABLED');
    const supplied = req.headers.get('x-muse-token') ?? '';
    if (!/^[0-9a-f]{64}$/.test(supplied) ||
        !timingSafeEqual(encoder.encode(supplied), encoder.encode(expected))) return reply(403, 'DENIED');
    if (op !== 'publish' && new Date(Date.now() + 28800000).toISOString().slice(11, 16) < '09:15')
      return reply(409, 'TOO_EARLY');
    let payload;
    try {
      if (req.headers.get('content-type')?.split(';')[0].trim().toLowerCase() !== 'application/json')
        return reply(400, 'INVALID');
      const text = await readBounded(req, 32768);
      payload = parseStrictJSON(text);
      const full = payload?.version === 'AOS_MACRO_BRIEF_V2';
      if (full && (!Array.isArray(payload.items) || payload.count !== payload.items.length ||
          payload.items.some(item => !item || Object.keys(item).sort().join() !== 'published_at,source,summary,title')))
        return reply(400, 'INVALID');
      if (!full && encoder.encode(text).length > 2048) return reply(400, 'INVALID');
      if (op === 'check' ? payload !== null : !payload || typeof payload !== 'object' || Array.isArray(payload) ||
          Object.keys(payload).sort().join() !== (full ? 'at,count,date,headline,items,limited,version' : 'at,count,date,headline,limited,version')) return reply(400, 'INVALID');
    } catch {
      return reply(400, 'INVALID');
    }
    try {
      const outcome = await deliver(op, payload, id);
      if (['STORED', 'PRESENT', 'MISSING'].includes(outcome)) return reply(200, outcome);
      if (['INVALID', 'STALE'].includes(outcome)) return reply(422, outcome);
    } catch {
      return reply(503, 'UNCONFIRMED');
    }
    return reply(503, 'FAILED');
  };
}
