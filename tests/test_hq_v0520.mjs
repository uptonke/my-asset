import assert from 'node:assert/strict';
import { test } from 'node:test';
import { dailyNotice, departmentText } from '../assets/hq/department.mjs';
import { dailyTaskView } from '../assets/hq/display.mjs';

const now = Date.parse('2026-12-28T15:59:59Z'); // 2026-12-28 23:59:59+08:00 (Taipei)
const nextDay = Date.parse('2026-12-28T16:00:01Z'); // 2026-12-29 00:00:01+08:00 (Taipei)
const day = '2026-12-28';
const stream = crypto.randomUUID();
const otherStream = crypto.randomUUID();
const complete = {
  stream,
  state: 'STANDBY',
  phase: 'COMPLETE',
  changed_at: now - 60000,
};

function noticeBlob(status, patch = {}) {
  return new Blob([JSON.stringify({ version: 'AOS_DAILY_MONITOR_V1', day, stream, status, ...patch })]);
}

test('dailyTaskView splits team and local daily status without duplication and distinguishes disabled, unverified, retry and ok', async () => {
  const disabled = dailyTaskView(complete, departmentText(complete));
  assert.equal(disabled.kind, 'disabled');
  assert.doesNotMatch(disabled.team, /自動日報/);
  assert.match(disabled.daily, /本機自動日報.*未啟用.*非雲端/);
  assert.equal(disabled.compact, disabled.team);

  const unverifiedDept = { ...complete, daily: null };
  const unverified = dailyTaskView(unverifiedDept, departmentText(unverifiedDept));
  assert.equal(unverified.kind, 'unverified');
  assert.doesNotMatch(unverified.team, /自動日報/);
  assert.match(unverified.daily, /本機自動日報.*無法核對.*非雲端/);
  assert.ok(unverified.compact.startsWith('本機日報無法核對'));

  const retryNotice = await dailyNotice(noticeBlob('RETRY'), complete, now);
  const retryDept = { ...complete, daily: retryNotice };
  const retry = dailyTaskView(retryDept, departmentText(retryDept));
  assert.equal(retry.kind, 'retry');
  assert.doesNotMatch(retry.team, /自動日報/);
  assert.match(retry.daily, /本機自動日報.*等待重試.*18:35 補試/);
  assert.ok(retry.compact.startsWith('本機日報等待重試'));

  const deliveredNotice = await dailyNotice(noticeBlob('DELIVERED'), complete, now);
  const deliveredDept = { ...complete, daily: deliveredNotice };
  const delivered = dailyTaskView(deliveredDept, departmentText(deliveredDept));
  assert.equal(delivered.kind, 'ok');
  assert.doesNotMatch(delivered.team, /自動日報/);
  assert.match(delivered.daily, /本機自動日報.*已送至私人終端機.*僅本機通知.*非雲端回執/);
  assert.ok(delivered.compact.startsWith('本機日報 · 已送至私人終端機'));
});

test('dailyTaskView highlights all anomaly statuses upfront for mobile readability without leaking private fields', async () => {
  for (const status of ['PARTIAL', 'DENIED', 'BUSY', 'BLOCKED', 'UNAVAILABLE', 'INTERRUPTED']) {
    const notice = await dailyNotice(noticeBlob(status), complete, now);
    const dept = { ...complete, daily: notice };
    const view = dailyTaskView(dept, departmentText(dept));
    assert.equal(view.kind, 'alert', status);
    assert.doesNotMatch(view.team, /自動日報/);
    assert.match(view.daily, /本機自動日報 · 異常 · /);
    assert.ok(view.compact.startsWith('本機日報異常 · '), status);
    assert.doesNotMatch(view.compact, /最近完成/);
  }
  const leaky = await dailyNotice(noticeBlob('DELIVERED', { amount: 99999, symbol: '2330', threshold: 20, body: 'secret' }), complete, now);
  assert.equal(leaky, null);
  const rejected = dailyTaskView({ ...complete, daily: leaky }, departmentText({ ...complete, daily: leaky }));
  assert.equal(rejected.kind, 'unverified');
  assert.doesNotMatch(rejected.daily + ' ' + rejected.compact, /99999|2330|secret/);
});

test('crossing Taipei date, switching connections and disconnecting clear previous daily notices', async () => {
  const beforeMidnight = await dailyNotice(noticeBlob('DELIVERED'), complete, now);
  assert.equal(dailyTaskView({ ...complete, daily: beforeMidnight }, departmentText({ ...complete, daily: beforeMidnight })).kind, 'ok');

  const afterMidnight = await dailyNotice(noticeBlob('DELIVERED'), complete, nextDay);
  assert.equal(afterMidnight, null);
  const crossed = dailyTaskView({ ...complete, daily: afterMidnight }, departmentText({ ...complete, daily: afterMidnight }));
  assert.equal(crossed.kind, 'unverified');
  assert.doesNotMatch(crossed.daily + ' ' + crossed.compact, /已送至私人終端機/);

  const switched = await dailyNotice(noticeBlob('RETRY'), { ...complete, stream: otherStream }, now);
  assert.equal(switched, null);
  const switchedView = dailyTaskView({ ...complete, stream: otherStream, daily: switched }, departmentText({ ...complete, stream: otherStream, daily: switched }));
  assert.equal(switchedView.kind, 'unverified');
  assert.doesNotMatch(switchedView.daily + ' ' + switchedView.compact, /18:35 補試/);

  const disconnected = { state: 'UNKNOWN', active: null };
  const unknownView = dailyTaskView(disconnected, departmentText(disconnected));
  assert.equal(unknownView.kind, 'none');
  assert.equal(unknownView.daily, null);
  assert.doesNotMatch(unknownView.team + ' ' + unknownView.compact, /自動日報|補試|已送至/);

  const initial = dailyTaskView(null, departmentText(null));
  assert.equal(initial.kind, 'none');
  assert.equal(initial.daily, null);
});
