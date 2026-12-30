import test from 'node:test';
import assert from 'node:assert/strict';
import { croResearchStatus, readCroResearchStatus } from '../assets/js/aos-cro-research-status.mjs';

const validPayload = {
  version: 'AOS_CRO_RESEARCH_STATUS_V1',
  status: 'LIVE',
  tradeTelemetryStatus: 'PASS',
  tradeTelemetryAt: '2026-12-29T21:52:11Z',
  observationStatus: 'OBSERVED',
  observationAt: '2026-12-21T22:39:59Z',
  researchStatus: 'NOT_REQUESTED',
  researchAt: '2026-12-21T22:41:52Z',
  researchCount: 3,
  counterfactualRegistered: 1,
  counterfactualPublished: 0,
  counterfactualLatestAt: null,
};

test('readCroResearchStatus calls aos_cro_research_status_v1 RPC and accepts valid LIVE/ATTENTION/STALE/EMPTY payloads', async () => {
  const seen = [];
  const client = {
    async rpc(...args) {
      seen.push(args);
      return { data: validPayload, error: null };
    },
  };
  const got = await readCroResearchStatus(client);
  assert.deepEqual(seen, [['aos_cro_research_status_v1']]);
  assert.deepEqual(got, validPayload);

  for (const status of ['LIVE', 'ATTENTION', 'STALE', 'EMPTY']) {
    const out = croResearchStatus({ data: { ...validPayload, status }, error: null });
    assert.equal(out?.status, status);
  }
  const empty = croResearchStatus({
    data: {
      version: 'AOS_CRO_RESEARCH_STATUS_V1',
      status: 'EMPTY',
      tradeTelemetryStatus: null,
      tradeTelemetryAt: null,
      observationStatus: null,
      observationAt: null,
      researchStatus: null,
      researchAt: null,
      researchCount: 0,
      counterfactualRegistered: 0,
      counterfactualPublished: 0,
      counterfactualLatestAt: null,
    },
    error: null,
  });
  assert.equal(empty?.status, 'EMPTY');
  assert.equal(empty?.counterfactualLatestAt, null);
});

test('croResearchStatus fails closed on RPC error, invalid enums, negative counts, or private fields', async () => {
  assert.equal(croResearchStatus({ data: validPayload, error: { message: 'denied' } }), null);
  assert.equal(croResearchStatus({ data: null, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, version: 'OTHER' }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, status: 'UNKNOWN' }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, tradeTelemetryStatus: 'PRIVATE' }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, observationStatus: 'PRIVATE' }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, researchStatus: 'PRIVATE' }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, tradeTelemetryAt: 'not-a-timestamp' }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, researchCount: -1 }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, counterfactualRegistered: 1.5 }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, counterfactualPublished: -2 }, error: null }), null);
  // Reject any private payload leakage
  assert.equal(croResearchStatus({ data: { ...validPayload, candidates: [] }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, evidence_rows: [] }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, scenario: {} }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, spec: {} }, error: null }), null);
  assert.equal(croResearchStatus({ data: { ...validPayload, result: {} }, error: null }), null);

  const throwing = { async rpc() { throw new Error('network'); } };
  assert.equal(await readCroResearchStatus(throwing), null);
});
