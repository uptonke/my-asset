import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { parseLaunchHash } from '../assets/hq/launch.mjs';
import { readOpsStatus, OPS_SCHEDULE_CATALOG } from '../assets/js/ops-status.mjs';
import { opsStatusSummary } from '../assets/hq/ops-status.mjs';
import { croStatusState } from '../assets/hq/cro-status.mjs';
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

const sampleCro = {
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

test('parseLaunchHash supports 8th ops-<uuid> and 9th cro-<uuid> channels and fails closed on duplicates or >9 segments', () => {
  assert.deepEqual(parseLaunchHash(`#ops-${u8}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null,
    ops: `ops-${u8}`, cro: null, shadow: null, initialView: 'ops',
  });
  assert.deepEqual(parseLaunchHash(`#cro-${u9}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null,
    ops: null, cro: `cro-${u9}`, shadow: null, initialView: 'risk',
  });
  assert.deepEqual(
    parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}&compass-${u7}&ops-${u8}&cro-${u9}`),
    {
      morning: `morning-${u1}`, quant: `quant-${u2}`, cloudTasks: `cloud-tasks-${u3}`,
      twClose: `twclose-${u4}`, weekly: `weekly-${u5}`, eng: `eng-${u6}`, compass: `compass-${u7}`,
      ops: `ops-${u8}`, cro: `cro-${u9}`, shadow: null, initialView: 'office',
    },
  );
  for (const bad of [
    `#ops-${u8}&ops-${u1}`,
    `#cro-${u9}&cro-${u1}`,
    `#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}&compass-${u7}&ops-${u8}&cro-${u9}&extra-${u1}`,
    '#ops-not-a-uuid',
    '#cro-not-a-uuid',
  ]) {
    assert.deepEqual(parseLaunchHash(bad), {
      morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null,
      ops: null, cro: null, shadow: null, initialView: null,
    }, bad);
  }
});

test('readOpsStatus fetches only public actions/runs?per_page=100, filters scheduled workflows, prefers non-skipped main runs, and strips extra fields', async () => {
  assert.ok(OPS_SCHEDULE_CATALOG.length >= 12);
  const seen = [];
  const now = Date.now();
  const recent = new Date(now - 3600000).toISOString();
  const older = new Date(now - 7200000).toISOString();
  const fakeFetch = async (url) => {
    seen.push(url);
    return {
      ok: true,
      async json() {
        return {
          workflow_runs: [
            // Skipped GitHub schedule trigger for AOS Taiwan close delivery should not mask earlier real success
            { id: 5002, name: 'AOS Taiwan close delivery', status: 'completed', conclusion: 'skipped', event: 'schedule', head_branch: 'main', updated_at: recent, html_url: 'https://evil.invalid' },
            { id: 5001, name: 'AOS Taiwan close delivery', status: 'completed', conclusion: 'success', event: 'workflow_dispatch', head_branch: 'main', updated_at: older, actor: { login: 'uptonke' } },
            // PR run on non-main branch must be ignored
            { id: 5003, name: 'Weekly Macro Pipeline', status: 'completed', conclusion: 'failure', event: 'pull_request', head_branch: 'feat/test', updated_at: recent },
            // Real main run
            { id: 5004, name: 'Weekly Macro Pipeline', status: 'completed', conclusion: 'success', event: 'schedule', head_branch: 'main', updated_at: recent },
            // Unrelated workflow must be ignored
            { id: 5005, name: 'Validation Gate', status: 'completed', conclusion: 'success', event: 'push', head_branch: 'main', updated_at: recent },
          ],
        };
      },
    };
  };
  const payload = await readOpsStatus(fakeFetch);
  assert.deepEqual(seen, [
    'https://api.github.com/repos/uptonke/my-asset/actions/runs?branch=main&event=schedule&per_page=100',
    'https://api.github.com/repos/uptonke/my-asset/actions/runs?branch=main&event=workflow_dispatch&per_page=50',
    'https://api.github.com/repos/uptonke/my-asset/actions/runs?branch=main&event=workflow_run&per_page=50',
  ]);
  assert.equal(payload?.version, 'AOS_OPS_STATUS_V1');
  assert.deepEqual(Object.keys(payload).sort(), ['schedules', 'sent', 'version']);
  assert.equal(payload.schedules.length, 2);
  const tw = payload.schedules.find(r => r.name === 'AOS Taiwan close delivery');
  assert.equal(tw?.id, 5001);
  assert.equal(tw?.conclusion, 'success');
  assert.deepEqual(Object.keys(tw).sort(), ['at', 'conclusion', 'id', 'name', 'status']);
  const macro = payload.schedules.find(r => r.name === 'Weekly Macro Pipeline');
  assert.equal(macro?.id, 5004);

  // Fail closed on error
  assert.equal(await readOpsStatus(async () => ({ ok: false })), null);
  assert.equal(await readOpsStatus(async () => { throw new Error('offline'); }), null);
});

test('opsStatusSummary validates AOS_OPS_STATUS_V1, computes health states, builds canonical GitHub links, and fails closed', () => {
  const now = Date.now();
  const payload = {
    version: 'AOS_OPS_STATUS_V1',
    sent: now - 1000,
    schedules: [
      { id: 6001, name: 'AOS Taiwan close delivery', status: 'completed', conclusion: 'success', at: now - 3600000 },
      { id: 6002, name: 'AOS private daily research', status: 'in_progress', conclusion: null, at: now - 60000 },
      { id: 6003, name: 'CRO Trade Observation Research', status: 'completed', conclusion: 'failure', at: now - 7200000 },
      { id: 6004, name: 'Weekly Macro Pipeline', status: 'completed', conclusion: 'success', at: now - 220 * 3600000 },
    ],
  };
  const summary = opsStatusSummary(payload, now);
  assert.equal(summary.overallState, 'FAILED');
  assert.equal(summary.items.length, OPS_SCHEDULE_CATALOG.length);
  assert.equal(summary.counts.ok, 1);
  assert.equal(summary.counts.running, 1);
  assert.equal(summary.counts.failed, 1);
  assert.equal(summary.counts.overdue, 1);
  assert.equal(summary.counts.missing, OPS_SCHEDULE_CATALOG.length - 4);
  const tw = summary.items.find(i => i.name === 'AOS Taiwan close delivery');
  assert.equal(tw.health, 'OK');
  assert.equal(tw.href, 'https://github.com/uptonke/my-asset/actions/runs/6001');
  const unseen = summary.items.find(i => i.name === 'Off-site Data Backup');
  assert.equal(unseen.health, 'MISSING');
  assert.equal(unseen.href, 'https://github.com/uptonke/my-asset/actions/workflows/weekly_backup.yml.yml');

  // Reject expired, future, unknown workflow name, duplicate workflow, or extra keys
  assert.equal(opsStatusSummary({ ...payload, sent: now - 901000 }, now), null);
  assert.equal(opsStatusSummary({ ...payload, sent: now + 5000 }, now), null);
  assert.equal(opsStatusSummary({ ...payload, extra: 1 }, now), null);
  assert.equal(opsStatusSummary({
    version: 'AOS_OPS_STATUS_V1',
    sent: now - 1000,
    schedules: [{ id: 1, name: 'Unknown Workflow', status: 'completed', conclusion: 'success', at: now - 1000 }],
  }, now), null);
  assert.equal(opsStatusSummary({
    version: 'AOS_OPS_STATUS_V1',
    sent: now - 1000,
    schedules: [
      { id: 1, name: 'Weekly Macro Pipeline', status: 'completed', conclusion: 'success', at: now - 1000 },
      { id: 2, name: 'Weekly Macro Pipeline', status: 'completed', conclusion: 'success', at: now - 2000 },
    ],
  }, now), null);
});

test('croStatusState validates strict AOS_CRO_RESEARCH_STATUS_V1 BroadcastChannel envelope and TTL', () => {
  const now = Date.now();
  const state = croStatusState({ sent: now - 1000, status: sampleCro }, now);
  assert.equal(state.status, 'LIVE');
  assert.equal(state.tradeTelemetryStatus, 'PASS');
  assert.equal(state.counterfactualRegistered, 1);
  assert.equal(state.fresh, true);

  const stale = croStatusState({ sent: now - 1000, status: { ...sampleCro, status: 'STALE' } }, now);
  assert.equal(stale.status, 'STALE');
  assert.equal(stale.fresh, false);

  assert.equal(croStatusState({ sent: now - 301000, status: sampleCro }, now), null);
  assert.equal(croStatusState({ sent: now + 5000, status: sampleCro }, now), null);
  assert.equal(croStatusState({ sent: now - 1000, status: { ...sampleCro, candidates: [] } }, now), null);
  assert.equal(croStatusState({ sent: now - 1000, status: sampleCro, extra: true }, now), null);
});

test('opsRoomView, opsMemberView, croResearchView, and realMemberStatus project to Max Cole (15) and Leo Scott (7)', () => {
  const now = Date.now();
  const opsOk = opsStatusSummary({
    version: 'AOS_OPS_STATUS_V1',
    sent: now - 1000,
    schedules: [
      { id: 7001, name: 'AOS Taiwan close delivery', status: 'completed', conclusion: 'success', at: now - 3600000 },
    ],
  }, now);
  const opsFailed = opsStatusSummary({
    version: 'AOS_OPS_STATUS_V1',
    sent: now - 1000,
    schedules: [
      { id: 7002, name: 'CRO Trade Observation Research', status: 'completed', conclusion: 'failure', at: now - 3600000 },
    ],
  }, now);

  assert.equal(display.opsRoomView(null).source, 'unknown');
  const roomOk = display.opsRoomView(opsOk);
  assert.equal(roomOk.source, 'live');
  assert.equal(roomOk.tone, 'ok');
  assert.equal(roomOk.items.length, OPS_SCHEDULE_CATALOG.length);
  const roomFail = display.opsRoomView(opsFailed);
  assert.equal(roomFail.tone, 'alert');
  assert.match(roomFail.head, /失敗/);

  const maxCard = display.opsMemberView(opsFailed);
  assert.equal(maxCard.source, 'live');
  assert.equal(maxCard.tone, 'alert');

  const croUnknown = display.croResearchView(null, './index.html');
  assert.equal(croUnknown.source, 'unknown');
  const croLive = display.croResearchView({ ...sampleCro, fresh: true, sent: now }, './index.html');
  assert.equal(croLive.source, 'live');
  assert.equal(croLive.tone, 'ok');
  assert.match(croLive.href, /index\.html#risk/);
  const croAttn = display.croResearchView({ ...sampleCro, status: 'ATTENTION', tradeTelemetryStatus: 'BLOCKED', fresh: true }, './index.html');
  assert.equal(croAttn.tone, 'alert');

  const max = { ...staff[15], id: 15, state: 'Working', monitor: null, department: null };
  const leo = { ...staff[7], id: 7, state: 'Working', monitor: null, department: null };
  assert.equal(display.isRealFirstMode({ opsStatus: opsOk }, false), true);
  assert.equal(display.isRealFirstMode({ croStatus: { ...sampleCro, fresh: true } }, false), true);
  assert.equal(display.realMemberStatus(max, { opsStatus: opsOk }).tone, 'ok');
  assert.equal(display.realMemberStatus(max, { opsStatus: opsFailed }).tone, 'alert');
  assert.equal(display.realMemberStatus(leo, { croStatus: { ...sampleCro, fresh: true } }).tone, 'ok');
  assert.equal(display.realMemberStatus(leo, { croStatus: { ...sampleCro, status: 'ATTENTION', tradeTelemetryStatus: 'BLOCKED', fresh: true } }).tone, 'alert');
  assert.equal(display.realPendingCounts({ opsStatus: opsFailed, croStatus: { ...sampleCro, status: 'ATTENTION' } }).blocked, 2);
});

test('SQL RPC contract, CSP allowlist, and HQ v0.5.45 privacy boundary stay fail-closed', () => {
  const sql = fs.readFileSync('sql/aos_cro_research_status_v1.sql', 'utf8');
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');

  assert.match(sql, /price_reader_owner_v105/);
  assert.match(sql, /set search_path = ''/);
  assert.match(sql, /grant execute on function public\.aos_cro_research_status_v1\(\) to authenticated/);
  assert.doesNotMatch(sql, /\bcandidates\b|\bevidence_rows\b|\bscenario\b|\bfocus_ids\b|\bai_reason\b|\bspec\b|\bresult\b|ledger_data|stock_meta/);

  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /v0\.5\.4\d/);
  assert.match(weeklyHtml, /rpc\/aos_cro_research_status_v1/);
  assert.match(weeklyHtml, /v0\.5\.4\d/);
});
