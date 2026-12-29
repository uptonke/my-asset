import assert from 'node:assert/strict';
import { test } from 'node:test';
import { cloudTasksSummary } from '../assets/hq/cloud-tasks.mjs';
import { cloudTasksView, riskView } from '../assets/hq/display.mjs';

const now = Date.parse('2026-12-29T06:00:00Z');
const req1 = '11111111-1111-4111-8111-111111111111';
const req2 = '22222222-2222-4222-8222-222222222222';
const req3 = '33333333-3333-4333-8333-333333333333';

function makeTask(overrides = {}) {
  return {
    request_id: req1,
    kind: 'HOLDINGS',
    day: '2026-12-29',
    queued_at: '2026-12-29T05:50:00Z',
    started_at: '2026-12-29T05:50:10Z',
    finished_at: '2026-12-29T05:50:30Z',
    status: 'DELIVERED',
    risk_status: 'ALERT',
    ...overrides,
  };
}

test('cloudTasksView maps valid four-state risk_status per task and leaves null unmapped', () => {
  const summary = cloudTasksSummary({
    version: 'AOS_CLOUD_TASKS_V1',
    sent: now - 1000,
    tasks: [
      makeTask({ request_id: req1, kind: 'HOLDINGS', status: 'DELIVERED', risk_status: 'ALERT' }),
      makeTask({ request_id: req2, kind: 'DAILY', status: 'PARTIAL', risk_status: 'UNVERIFIED' }),
      makeTask({ request_id: req3, kind: 'TW_CLOSE', status: 'DELIVERED', risk_status: null }),
    ],
  }, now);
  assert.ok(summary);
  const view = cloudTasksView(summary, './index.html');
  assert.equal(view.source, 'live');
  assert.equal(view.items[0].riskStatus, 'ALERT');
  assert.equal(view.items[0].riskTone, 'alert');
  assert.match(view.items[0].riskLabel, /風險提醒.*有提醒/);
  assert.equal(view.items[1].riskStatus, 'UNVERIFIED');
  assert.equal(view.items[1].riskTone, 'unverified');
  assert.match(view.items[1].riskLabel, /風險提醒.*無法核對/);
  assert.equal(view.items[2].riskStatus, null);
  assert.equal(view.items[2].riskTone, null);
  assert.equal(view.items[2].riskLabel, null);
});

test('riskView renders all four cloud manual research risk statuses with cloud attribution and plain Terminal href', () => {
  const cases = [
    ['ALERT', 'alert', '有提醒', '有提醒'],
    ['UNVERIFIED', 'unverified', '無法核對', '無法核對'],
    ['NORMAL', 'normal', '正常', ''],
    ['DISABLED', 'disabled', '未啟用', ''],
  ];
  for (const [status, tone, label, badge] of cases) {
    const cloud = cloudTasksSummary({
      version: 'AOS_CLOUD_TASKS_V1',
      sent: now - 1000,
      tasks: [
        makeTask({ request_id: req2, kind: 'TW_CLOSE', status: 'DELIVERED', risk_status: null }),
        makeTask({ request_id: req1, kind: 'DAILY', status: 'PARTIAL', risk_status: status }),
      ],
    }, now);
    const view = riskView(null, './index.html?leak=1', cloud);
    assert.equal(view.origin, 'cloud');
    assert.equal(view.source, 'live');
    assert.equal(view.status, status);
    assert.equal(view.tone, tone);
    assert.equal(view.badge, badge);
    assert.equal(view.href, './index.html');
    assert.match(view.short, new RegExp('雲端手動研究.*' + label));
    assert.match(view.head, new RegExp('雲端手動研究.*個人風險提醒：' + label));
    assert.match(view.body, /個人研究日報.*2026-12-29.*11111111/);
    assert.match(view.scope, /非即時持倉或目前授權狀態/);
    assert.match(view.task, new RegExp('雲端手動研究風險提醒.*' + label));
  }
});

test('riskView never falls back to older cloud alerts when latest HOLDINGS/DAILY task has null risk_status, and preserves local priority', () => {
  // Latest HOLDINGS is BLOCKED (null risk_status), older HOLDINGS was ALERT -> must NOT leak older ALERT
  const blockedLatest = cloudTasksSummary({
    version: 'AOS_CLOUD_TASKS_V1',
    sent: now - 1000,
    tasks: [
      makeTask({ request_id: req2, kind: 'HOLDINGS', status: 'BLOCKED', risk_status: null }),
      makeTask({ request_id: req1, kind: 'HOLDINGS', status: 'DELIVERED', risk_status: 'ALERT' }),
    ],
  }, now);
  const viewBlocked = riskView(null, './index.html', blockedLatest);
  assert.equal(viewBlocked.status, null);
  assert.equal(viewBlocked.source, 'unknown');
  assert.equal(viewBlocked.tone, 'none');
  assert.equal(viewBlocked.badge, '');
  assert.equal(viewBlocked.task, null);
  assert.doesNotMatch(viewBlocked.short + ' ' + viewBlocked.head, /有提醒|正常|未啟用|無法核對/);

  // Only TW_CLOSE delivered (null risk_status) -> unknown/none
  const closeOnly = cloudTasksSummary({
    version: 'AOS_CLOUD_TASKS_V1',
    sent: now - 1000,
    tasks: [makeTask({ request_id: req1, kind: 'TW_CLOSE', status: 'DELIVERED', risk_status: null })],
  }, now);
  assert.equal(riskView(null, './index.html', closeOnly).status, null);

  // Local live COMPLETE risk takes precedence over cloud risk
  const cloudAlert = cloudTasksSummary({
    version: 'AOS_CLOUD_TASKS_V1',
    sent: now - 1000,
    tasks: [makeTask({ request_id: req1, kind: 'HOLDINGS', status: 'DELIVERED', risk_status: 'ALERT' })],
  }, now);
  const localNormal = { state: 'STANDBY', phase: 'COMPLETE', risk: 'NORMAL' };
  const combined = riskView(localNormal, './index.html', cloudAlert);
  assert.equal(combined.origin, 'local');
  assert.equal(combined.status, 'NORMAL');
  assert.match(combined.head, /本次研究 · 個人風險提醒：正常/);
});
