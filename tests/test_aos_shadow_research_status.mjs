import test from 'node:test';
import assert from 'node:assert/strict';
import { shadowResearchStatus, readShadowResearchStatus } from '../assets/js/aos-shadow-research-status.mjs';

const validPayload = {
  version: 'AOS_SHADOW_RESEARCH_STATUS_V1',
  status: 'LIVE',
  telemetryStatus: 'PASS',
  telemetryAt: '2026-12-26T08:50:18Z',
  runStatus: 'PASS',
  runNavDate: '2026-12-26',
  runCount: 1,
  registeredCount: 0,
  outcomeCount: 0,
  outcomeLatestAt: null,
};

test('readShadowResearchStatus calls aos_shadow_research_status_v1 RPC and accepts valid LIVE/ATTENTION/STALE/EMPTY payloads', async () => {
  const seen = [];
  const client = {
    async rpc(...args) {
      seen.push(args);
      return { data: validPayload, error: null };
    },
  };
  const got = await readShadowResearchStatus(client);
  assert.deepEqual(seen, [['aos_shadow_research_status_v1']]);
  assert.deepEqual(got, validPayload);

  for (const status of ['LIVE', 'ATTENTION', 'STALE', 'EMPTY']) {
    const out = shadowResearchStatus({ data: { ...validPayload, status }, error: null });
    assert.equal(out?.status, status);
  }
  const empty = shadowResearchStatus({
    data: {
      version: 'AOS_SHADOW_RESEARCH_STATUS_V1',
      status: 'EMPTY',
      telemetryStatus: null,
      telemetryAt: null,
      runStatus: null,
      runNavDate: null,
      runCount: 0,
      registeredCount: 0,
      outcomeCount: 0,
      outcomeLatestAt: null,
    },
    error: null,
  });
  assert.equal(empty?.status, 'EMPTY');
  assert.equal(empty?.runNavDate, null);
});

test('shadowResearchStatus fails closed on RPC error, invalid enums/dates, negative counts, or private fields', async () => {
  assert.equal(shadowResearchStatus({ data: validPayload, error: { message: 'denied' } }), null);
  assert.equal(shadowResearchStatus({ data: null, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, version: 'OTHER' }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, status: 'UNKNOWN' }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, telemetryStatus: 'PRIVATE' }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, runStatus: 'PRIVATE' }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, telemetryAt: 'invalid' }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, runNavDate: '2026-02-31' }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, runCount: -1 }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, registeredCount: 1.5 }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, outcomeCount: -1 }, error: null }), null);
  // Reject any private payload leakage
  assert.equal(shadowResearchStatus({ data: { ...validPayload, context: {} }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, selection: {} }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, spec: {} }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, result: {} }, error: null }), null);
  assert.equal(shadowResearchStatus({ data: { ...validPayload, reason: 'secret' }, error: null }), null);

  const throwing = { async rpc() { throw new Error('network'); } };
  assert.equal(await readShadowResearchStatus(throwing), null);
});
