import test from 'node:test';
import assert from 'node:assert/strict';
import { macroStatus, readMacroStatus } from '../assets/js/aos-macro-status.mjs';

const validRow = {
  version: 'AOS_MACRO_STATUS_V1',
  status: 'LIVE',
  asOf: '2026-12-28',
  updatedAt: '2026-12-28T04:54:52+08:00',
  score: 56.07,
  regime: '觀望偏多',
  label: '脆弱偏多',
  fredStatus: 'ON',
};

test('readMacroStatus calls aos_macro_status_v1 RPC and accepts valid LIVE/DEGRADED/STALE payloads', async () => {
  const seen = [];
  const client = {
    rpc: async (...args) => {
      seen.push(args);
      return { data: validRow, error: null };
    },
  };
  const got = await readMacroStatus(client);
  assert.deepEqual(seen, [['aos_macro_status_v1']]);
  assert.deepEqual(got, validRow);

  for (const status of ['LIVE', 'DEGRADED', 'STALE']) {
    for (const fredStatus of ['ON', 'PARTIAL', 'OFF']) {
      const row = { ...validRow, status, fredStatus };
      assert.deepEqual(macroStatus({ data: row, error: null }), row);
    }
  }
});

test('macroStatus fails closed on extra/private fields, bad enums, out-of-range scores, or RPC errors', () => {
  assert.equal(macroStatus({ data: null, error: null }), null);
  assert.equal(macroStatus({ data: validRow, error: { message: '404' } }), null);
  assert.equal(macroStatus({ data: { ...validRow, fama_french: { alpha: 0.1 } }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, ai_data_deep_analysis: 'private' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, version: 'OTHER' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, status: 'UNKNOWN' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, regime: 'private-text' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, label: 'private-text' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, fredStatus: 'BROKEN' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, score: 105 }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, score: -1 }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, score: '56.07' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, asOf: '2026-02-30' }, error: null }), null);
  assert.equal(macroStatus({ data: { ...validRow, updatedAt: 'not-a-timestamp' }, error: null }), null);
});
