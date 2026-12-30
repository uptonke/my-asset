import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { parseLaunchHash } from '../assets/hq/launch.mjs';
import { macroStatusState } from '../assets/hq/macro-status.mjs';
import { staff } from '../assets/hq/office.mjs';
import * as display from '../assets/hq/display.mjs';

const u1 = '11111111-1111-4111-8111-111111111111';
const u2 = '22222222-2222-4222-8222-222222222222';
const u3 = '33333333-3333-4333-8333-333333333333';
const u4 = '44444444-4444-4444-8444-444444444444';
const u5 = '55555555-5555-4555-8555-555555555555';
const u6 = '66666666-6666-4666-8666-666666666666';
const u7 = '77777777-7777-4777-8777-777777777777';

const sampleStatus = {
  version: 'AOS_MACRO_STATUS_V1',
  status: 'LIVE',
  asOf: '2026-12-28',
  updatedAt: '2026-12-28T04:54:52+08:00',
  score: 56.07,
  regime: '觀望偏多',
  label: '脆弱偏多',
  fredStatus: 'ON',
};

test('parseLaunchHash supports 7th compass-<uuid> channel and fails closed on duplicates or >7 segments', () => {
  assert.deepEqual(parseLaunchHash(`#compass-${u7}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: `compass-${u7}`, ops: null, cro: null, shadow: null, initialView: 'macro',
  });
  assert.deepEqual(
    parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}&compass-${u7}`),
    {
      morning: `morning-${u1}`, quant: `quant-${u2}`, cloudTasks: `cloud-tasks-${u3}`,
      twClose: `twclose-${u4}`, weekly: `weekly-${u5}`, eng: `eng-${u6}`, compass: `compass-${u7}`, ops: null, cro: null, shadow: null, initialView: 'office',
    },
  );
  for (const bad of [
    `#compass-${u7}&compass-${u1}`,
    `#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}&compass-${u7}&extra-${u1}`,
    '#compass-not-a-uuid',
  ]) {
    assert.deepEqual(parseLaunchHash(bad), {
      morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null,
    }, bad);
  }
});

test('macroStatusState validates strict AOS_MACRO_STATUS_V1 BroadcastChannel envelope and TTL', () => {
  const now = Date.now();
  const state = macroStatusState({ sent: now - 1000, status: sampleStatus }, now);
  assert.equal(state.status, 'LIVE');
  assert.equal(state.regime, '觀望偏多');
  assert.equal(state.score, 56.07);
  assert.equal(state.fresh, true);

  const stale = macroStatusState({ sent: now - 1000, status: { ...sampleStatus, status: 'STALE' } }, now);
  assert.equal(stale.status, 'STALE');
  assert.equal(stale.fresh, false);

  // Rejects expired sent, future sent, extra keys, or private payload injection
  assert.equal(macroStatusState({ sent: now - 301000, status: sampleStatus }, now), null);
  assert.equal(macroStatusState({ sent: now + 5000, status: sampleStatus }, now), null);
  assert.equal(macroStatusState({ sent: now - 1000, status: { ...sampleStatus, private: 1 } }, now), null);
  assert.equal(macroStatusState({ sent: now - 1000, status: sampleStatus, extra: true }, now), null);
});

test('macroCompassView and realMemberStatus project live Market Compass to 2F Macro Room and Zoe Tan', () => {
  assert.equal(typeof display.macroCompassView, 'function');
  const unknown = display.macroCompassView(null, './index.html');
  assert.equal(unknown.source, 'unknown');
  assert.equal(unknown.tone, 'idle');

  const live = display.macroCompassView({ ...sampleStatus, fresh: true, sent: Date.now() }, './index.html');
  assert.equal(live.source, 'live');
  assert.equal(live.tone, 'ok');
  assert.match(live.head, /觀望偏多/);
  assert.match(live.summary, /56\.07/);
  assert.match(live.href, /index\.html/);

  const alert = display.macroCompassView({ ...sampleStatus, regime: '系統性警戒', label: '系統性危機', score: 18.5, fresh: true }, './index.html');
  assert.equal(alert.tone, 'alert');

  const stale = display.macroCompassView({ ...sampleStatus, status: 'STALE', fresh: false }, './index.html');
  assert.equal(stale.source, 'stale');
  assert.equal(stale.tone, 'warn');

  const zoe = { ...staff[10], state: 'Working', monitor: null, department: null };
  const frameBoth = { agents: staff, morningLive: true, macroCompass: { ...sampleStatus, fresh: true } };
  assert.equal(display.isRealFirstMode(frameBoth, false), true);
  assert.equal(display.realMemberStatus(zoe, frameBoth).tone, 'ok');
  assert.match(display.realMemberStatus(zoe, frameBoth).text, /晨報.*景氣|景氣/);

  const frameAlert = { agents: staff, morningLive: true, macroCompass: { ...sampleStatus, regime: '系統性警戒', fresh: true } };
  assert.equal(display.realMemberStatus(zoe, frameAlert).tone, 'alert');

  const frameStale = { agents: staff, morningLive: false, macroCompass: { ...sampleStatus, status: 'STALE', fresh: false } };
  assert.equal(display.realMemberStatus(zoe, frameStale).tone, 'warn');
});

test('SQL RPC contract, CSP allowlist, and HQ v0.5.44 privacy boundary stay fail-closed', () => {
  const sql = fs.readFileSync('sql/aos_macro_status_v1.sql', 'utf8');
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');

  assert.match(sql, /price_reader_owner_v105/);
  assert.match(sql, /set search_path = ''/);
  assert.match(sql, /grant execute on function public\.aos_macro_status_v1\(\) to authenticated/);
  assert.doesNotMatch(sql, /fama_french|ai_data_deep_analysis|corr_matrix|ledger_data|stock_meta/);

  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /v0\.5\.4\d/);
  assert.match(weeklyHtml, /rpc\/aos_macro_status_v1/);
  assert.match(weeklyHtml, /v0\.5\.4\d/);
});
