import { timingSafeEqual } from 'node:crypto';

const encoder = new TextEncoder();

export function createHandler(env, deliver, audit) {
  return async req => {
    const id = crypto.randomUUID();
    const path = new URL(req.url).pathname.split('/').at(-1);
    const op = ['publish', 'check', 'repair'].includes(path) ? path : 'invalid';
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
      if (req.headers.get('content-type') !== 'application/json') return reply(400, 'INVALID');
      const text = await req.text();
      if (text.length > 2048) return reply(400, 'INVALID');
      payload = JSON.parse(text);
      if (op === 'check' ? payload !== null : !payload || Object.keys(payload).sort().join() !==
          'at,count,date,headline,limited,version') return reply(400, 'INVALID');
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
