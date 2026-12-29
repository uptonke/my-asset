import assert from 'node:assert/strict';
import test from 'node:test';
import * as display from '../assets/hq/display.mjs';
import { team } from '../assets/hq/team.mjs';

const req1 = '11111111-1111-4111-8111-111111111111';
const req2 = '22222222-2222-4222-8222-222222222222';
const cio = team.find(r => r.actor === 'CIO');
const cro = team.find(r => r.actor === 'CRO');
const auditor = team.find(r => r.actor === 'AUDITOR');

test('memberCloudResearchView returns unknown when cloud tasks are not connected', () => {
  const view = display.memberCloudResearchView(cio, null, null, './index.html');
  assert.equal(view.source, 'unknown');
  assert.equal(view.reportHref, null);
  assert.equal(view.replayTaskId, null);
  assert.equal(view.href, './index.html');
});

test('memberCloudResearchView projects delivered cloud task, review, risk, deep-jump and replay id for CIO/CRO/AUDITOR', () => {
  const cloudTasks = {
    sent: Date.now(),
    tasks: [
      {
        request_id: req1,
        kind: 'HOLDINGS',
        day: '2026-12-29',
        queued_at: '2026-12-29T01:00:00Z',
        started_at: '2026-12-29T01:00:10Z',
        finished_at: '2026-12-29T01:00:40Z',
        status: 'DELIVERED',
        risk_status: 'ALERT',
      },
    ],
  };
  const cloudReviews = {
    sent: Date.now(),
    reviews: [{ task_id: req1, state: 'AWAITING_REVIEW' }],
  };

  for (const role of [cio, cro, auditor]) {
    const view = display.memberCloudResearchView(role, cloudTasks, cloudReviews, 'https://evil.example/');
    assert.equal(view.source, 'live');
    assert.equal(view.active, false);
    assert.equal(view.href, './index.html');
    assert.equal(view.reportHref, './index.html#cloud-task-' + req1);
    assert.equal(view.replayTaskId, req1);
    assert.match(view.head, /LIVE · 最近雲端研究已交付（持倉分析 · 臺北 2026-12-29）/);
    assert.ok(view.detail.includes(role.focus));
    assert.match(view.detail, /審閱 · 待審閱/);
    assert.match(view.detail, /風險提醒 · 有提醒/);
  }
});

test('memberCloudResearchView handles active QUEUED/RUNNING, non-delivered BLOCKED, and empty cloud lists fail-closed', () => {
  const runningView = display.memberCloudResearchView(cio, {
    sent: Date.now(),
    tasks: [
      { request_id: req2, kind: 'DAILY', day: '2026-12-29', queued_at: '2026-12-29T02:00:00Z', started_at: '2026-12-29T02:00:05Z', finished_at: null, status: 'RUNNING', risk_status: null },
      { request_id: req1, kind: 'HOLDINGS', day: '2026-12-29', queued_at: '2026-12-29T01:00:00Z', started_at: '2026-12-29T01:00:05Z', finished_at: '2026-12-29T01:00:30Z', status: 'DELIVERED', risk_status: 'NORMAL' },
    ],
  }, null, './index.html');
  assert.equal(runningView.source, 'live');
  assert.equal(runningView.active, true);
  assert.match(runningView.head, /LIVE · 雲端手動研究進行中（個人研究日報 · 執行中）/);
  assert.equal(runningView.replayTaskId, req1);
  assert.equal(runningView.reportHref, './index.html#cloud-task-' + req1);

  const blockedView = display.memberCloudResearchView(auditor, {
    sent: Date.now(),
    tasks: [
      { request_id: req2, kind: 'HOLDINGS', day: '2026-12-29', queued_at: '2026-12-29T02:00:00Z', started_at: '2026-12-29T02:00:05Z', finished_at: '2026-12-29T02:00:15Z', status: 'BLOCKED', risk_status: null },
    ],
  }, null, './index.html');
  assert.equal(blockedView.source, 'live');
  assert.equal(blockedView.reportHref, null);
  assert.equal(blockedView.replayTaskId, null);
  assert.match(blockedView.head, /未交付/);

  const emptyView = display.memberCloudResearchView(cro, { sent: Date.now(), tasks: [] }, null, './index.html');
  assert.equal(emptyView.source, 'live');
  assert.equal(emptyView.reportHref, null);
  assert.equal(emptyView.replayTaskId, null);
  assert.match(emptyView.head, /尚無紀錄/);
});
