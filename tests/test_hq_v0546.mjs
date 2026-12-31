import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { parseLaunchHash } from '../assets/hq/launch.mjs';
import { OPS_SCHEDULE_CATALOG, readOpsStatus } from '../assets/js/ops-status.mjs';
import { OPS_CATALOG, opsStatusSummary } from '../assets/hq/ops-status.mjs';
import { shadowStatusState } from '../assets/hq/shadow-status.mjs';
import { staff } from '../assets/hq/office.mjs';
import * as display from '../assets/hq/display.mjs';

const u1 = '11111111-1111-4111-8111-111111111111';
const u2 = '22222222-2222-4222-8222-222222222222';
const u3 = '33333333-3333-4333-8333-333333333333';
const u4 = '44444444-4444-4444-8444-444444444444';
const u5 = '55555555-5555-4555-8555-555555555555';
const u6 = '66666666-6666-4666-8666-666666666666';
const u7 = '77777777-7777-4777-8777-777777777777';
const u8 = '88888888-8888-4888-8888-888888888888';
const u9 = '99999999-9999-4999-8999-999999999999';
const u10 = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';

const sampleShadow = {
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

test('1F Ops schedule catalog includes 13th Daily Quant Pipeline (daily_update.yml Tue-Sat 08:30)', async () => {
  assert.equal(OPS_SCHEDULE_CATALOG.length, 13);
  assert.equal(OPS_CATALOG.length, 13);
  const entry = OPS_CATALOG.find(item => item.name === 'Daily Quant Pipeline');
  assert.ok(entry);
  assert.equal(entry.file, 'daily_update.yml');
  assert.equal(entry.cadence, 'daily');
  assert.match(entry.schedule, /08:30/);

  const now = Date.now();
  const stamp = new Date(now - 3600000).toISOString();
  const payload = await readOpsStatus(async () => ({
    ok: true,
    async json() {
      return {
        workflow_runs: [
          { id: 8801, name: 'Daily Quant Pipeline', status: 'completed', conclusion: 'success', event: 'schedule', head_branch: 'main', updated_at: stamp },
        ],
      };
    },
  }));
  assert.equal(payload?.schedules.length, 1);
  assert.equal(payload.schedules[0].name, 'Daily Quant Pipeline');
  const summary = opsStatusSummary(payload, Math.max(Date.now(), payload.sent));
  assert.equal(summary.counts.total, 13);
  assert.equal(summary.counts.ok, 1);
  assert.equal(summary.counts.missing, 12);
  const item = summary.items.find(i => i.name === 'Daily Quant Pipeline');
  assert.equal(item.health, 'OK');
  assert.equal(item.href, 'https://github.com/uptonke/my-asset/actions/runs/8801');
});

test('parseLaunchHash supports 10th shadow-<uuid> channel and fails closed on duplicates or >10 segments', () => {
  assert.deepEqual(parseLaunchHash(`#shadow-${u10}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null,
    ops: null, cro: null, shadow: `shadow-${u10}`, initialView: 'audit',
  });
  assert.deepEqual(
    parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}&compass-${u7}&ops-${u8}&cro-${u9}&shadow-${u10}`),
    {
      morning: `morning-${u1}`, quant: `quant-${u2}`, cloudTasks: `cloud-tasks-${u3}`,
      twClose: `twclose-${u4}`, weekly: `weekly-${u5}`, eng: `eng-${u6}`, compass: `compass-${u7}`,
      ops: `ops-${u8}`, cro: `cro-${u9}`, shadow: `shadow-${u10}`, initialView: 'office',
    },
  );
  for (const bad of [
    `#shadow-${u10}&shadow-${u1}`,
    `#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}&compass-${u7}&ops-${u8}&cro-${u9}&shadow-${u10}&extra-${u1}`,
    '#shadow-not-a-uuid',
  ]) {
    assert.deepEqual(parseLaunchHash(bad), {
      morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null,
      ops: null, cro: null, shadow: null, initialView: null,
    }, bad);
  }
});

test('shadowStatusState validates strict AOS_SHADOW_RESEARCH_STATUS_V1 BroadcastChannel envelope and TTL', () => {
  const now = Date.now();
  const state = shadowStatusState({ sent: now - 1000, status: sampleShadow }, now);
  assert.equal(state.status, 'LIVE');
  assert.equal(state.telemetryStatus, 'PASS');
  assert.equal(state.runStatus, 'PASS');
  assert.equal(state.runNavDate, '2026-12-26');
  assert.equal(state.fresh, true);

  const stale = shadowStatusState({ sent: now - 1000, status: { ...sampleShadow, status: 'STALE' } }, now);
  assert.equal(stale.status, 'STALE');
  assert.equal(stale.fresh, false);

  assert.equal(shadowStatusState({ sent: now - 301000, status: sampleShadow }, now), null);
  assert.equal(shadowStatusState({ sent: now + 5000, status: sampleShadow }, now), null);
  assert.equal(shadowStatusState({ sent: now - 1000, status: { ...sampleShadow, selection: {} } }, now), null);
  assert.equal(shadowStatusState({ sent: now - 1000, status: sampleShadow, extra: true }, now), null);
});

test('shadowResearchView and realMemberStatus project live Shadow Research to 2F Audit Room and Ravi Sen (12)', () => {
  const now = Date.now();
  const unknown = display.shadowResearchView(null, './index.html');
  assert.equal(unknown.source, 'unknown');
  assert.equal(unknown.tone, 'idle');

  const live = display.shadowResearchView({ ...sampleShadow, fresh: true, sent: now }, './index.html');
  assert.equal(live.source, 'live');
  assert.equal(live.tone, 'ok');
  assert.equal(live.metrics.length, 3);
  assert.match(live.href, /index\.html#agent/);

  const attn = display.shadowResearchView({ ...sampleShadow, status: 'ATTENTION', runStatus: 'FAIL', fresh: true }, './index.html');
  assert.equal(attn.tone, 'alert');

  const ravi = { ...staff[12], id: 12, state: 'Working', monitor: null, department: null };
  assert.equal(display.isRealFirstMode({ shadowStatus: { ...sampleShadow, fresh: true } }, false), true);
  assert.equal(display.realMemberStatus(ravi, { shadowStatus: { ...sampleShadow, fresh: true } }).tone, 'ok');
  assert.match(display.realMemberStatus(ravi, { shadowStatus: { ...sampleShadow, fresh: true } }).text, /影子/);
  assert.equal(display.realMemberStatus(ravi, { shadowStatus: { ...sampleShadow, status: 'ATTENTION', fresh: true } }).tone, 'alert');
  assert.equal(display.realMemberStatus(ravi, { shadowStatus: { ...sampleShadow, status: 'STALE', fresh: false } }).tone, 'warn');
  assert.equal(display.realPendingCounts({ shadowStatus: { ...sampleShadow, status: 'ATTENTION' } }).blocked, 1);
});

test('SQL RPC contract, CSP allowlist, and HQ v0.5.46 privacy boundary stay fail-closed', () => {
  const sql = fs.readFileSync('sql/aos_shadow_research_status_v1.sql', 'utf8');
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');

  assert.match(sql, /price_reader_owner_v105/);
  assert.match(sql, /set search_path = ''/);
  assert.match(sql, /grant execute on function public\.aos_shadow_research_status_v1\(\) to authenticated/);
  assert.doesNotMatch(sql, /\bcontext\b|\bselection\b|\bsource_hash\b|\bspec\b|\bresult\b|\breason\b|audit_request_id|ledger_data|stock_meta/);

  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /v0\.5\.4\d/);
  assert.match(weeklyHtml, /rpc\/aos_shadow_research_status_v1/);
  assert.match(weeklyHtml, /v0\.5\.4\d/);
});
