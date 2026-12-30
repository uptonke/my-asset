import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { staff } from '../assets/hq/office.mjs';
import * as display from '../assets/hq/display.mjs';

function mockAgents() {
  return staff.map(s => ({
    ...s,
    state: 'Awaiting approval',
    progress: 98,
    task: '合成模擬任務',
    monitor: s.id === 14 ? { live: true, cloud: true, status: 'PUBLISHED', label: '雲端已發布', day: '2026-12-30', at: Date.now() - 1000 } : null,
    department: null,
  }));
}

test('isRealFirstMode activates on live data, exits cleanly on disconnect or UNKNOWN department, and honors showSimTasks override', () => {
  assert.equal(typeof display.isRealFirstMode, 'function');
  const offline = {
    cloudTasks: null,
    cloudReviews: null,
    cloudWeekly: null,
    engStatus: null,
    quant: null,
    quantWeekly: null,
    cloudMonitor: null,
    morningLive: false,
    department: null,
  };
  assert.equal(display.isRealFirstMode(offline, false), false);
  assert.equal(display.isRealFirstMode({ ...offline, department: { state: 'UNKNOWN' } }, false), false);
  assert.equal(display.isRealFirstMode({ ...offline, cloudTasks: { tasks: [] } }, false), true);
  assert.equal(display.isRealFirstMode({ ...offline, cloudTasks: { tasks: [] } }, true), false);
  assert.equal(display.isRealFirstMode({ ...offline, cloudWeekly: { brief: 'DELIVERED', alert: 'NORMAL', fresh: true } }, false), true);
  assert.equal(display.isRealFirstMode({ ...offline, engStatus: { ciState: 'PASS' } }, false), true);
  assert.equal(display.isRealFirstMode({ ...offline, quant: ['GMM: OK'] }, false), true);
  assert.equal(display.isRealFirstMode({ ...offline, cloudMonitor: { live: true } }, false), true);
  assert.equal(display.isRealFirstMode({ ...offline, morningLive: true }, false), true);
  assert.equal(display.isRealFirstMode({ ...offline, department: { state: 'IDLE' } }, false), true);
});

test('realMemberStatus never fabricates AOS work from simulated states and projects truthful live status', () => {
  assert.equal(typeof display.realMemberStatus, 'function');
  const agents = mockAgents();
  const baseFrame = {
    realMode: true,
    agents,
    cloudTasks: { tasks: [], sent: Date.now() },
    cloudReviews: { reviews: [], sent: Date.now() },
    cloudWeekly: null,
    engStatus: null,
    quant: null,
    quantWeekly: null,
    morningLive: false,
    department: null,
  };

  // Even when simulated agent.state is 'Awaiting approval', standby members show 待命中
  assert.deepEqual(display.realMemberStatus(agents[5], baseFrame), { text: '待命中', live: false, tone: 'idle' }); // Jules King
  assert.deepEqual(display.realMemberStatus(agents[7], baseFrame), { text: '待命中', live: false, tone: 'idle' }); // Leo Scott
  assert.deepEqual(display.realMemberStatus(agents[15], baseFrame), { text: '待命中', live: false, tone: 'idle' }); // Max Cole
  assert.deepEqual(display.realMemberStatus(agents[0], baseFrame), { text: '待命中', live: false, tone: 'idle' }); // Ada Chen (no awaiting reviews)
  assert.deepEqual(display.realMemberStatus(agents[4], baseFrame), { text: '待命中', live: false, tone: 'idle' }); // Noah Kim (no tasks)

  // Sofia Diaz (14) shows live monitor label
  assert.equal(display.realMemberStatus(agents[14], baseFrame).text, '雲端已發布');
  assert.equal(display.realMemberStatus(agents[14], baseFrame).live, true);

  // Ada Chen shows awaiting review ONLY when real cloud review is awaiting
  const awaitingFrame = {
    ...baseFrame,
    cloudTasks: {
      sent: Date.now(),
      tasks: [{ request_id: '11111111-1111-4111-8111-111111111111', kind: 'HOLDINGS', day: '2026-12-30', status: 'DELIVERED', risk_status: 'NORMAL' }],
    },
    cloudReviews: {
      sent: Date.now(),
      reviews: [{ task_id: '11111111-1111-4111-8111-111111111111', state: 'AWAITING_REVIEW' }],
    },
  };
  assert.equal(display.realMemberStatus(agents[0], awaitingFrame).text, '有待審閱研究');
  assert.equal(display.realMemberStatus(agents[0], awaitingFrame).live, true);
  assert.match(display.realMemberStatus(agents[4], awaitingFrame).text, /雲端已交付|待審閱/);

  // Active Q-12 cloud role (CRO = Aria Roy, id=6)
  const runningFrame = {
    ...baseFrame,
    cloudTasks: {
      sent: Date.now(),
      tasks: [{ request_id: '22222222-2222-4222-8222-222222222222', kind: 'HOLDINGS', day: '2026-12-30', status: 'RUNNING', phase: 'CRO', risk_status: null }],
    },
  };
  const ariaLive = display.realMemberStatus(agents[6], runningFrame);
  assert.equal(ariaLive.live, true);
  assert.equal(ariaLive.tone, 'running');
  assert.match(ariaLive.text, /CRO|風險檢查中/);

  // Kai Wong (13) and Elle Reed (11) with live GitHub CI & audit gate
  const engFrame = {
    ...baseFrame,
    engStatus: {
      sent: Date.now(),
      ciState: 'RUNNING',
      auditState: 'FAILED',
      openPrCount: 1,
      prs: [{ number: 547, state: 'open', title: 'Real-first mode', at: Date.now(), href: 'https://github.com/uptonke/my-asset/pull/547' }],
      runs: [{ id: 1, name: 'Validation Gate', branch: 'main', status: 'completed', conclusion: 'failure', audit: true, at: Date.now(), href: 'https://github.com/uptonke/my-asset/actions/runs/1' }],
      auditRuns: [{ id: 1, name: 'Validation Gate', branch: 'main', status: 'completed', conclusion: 'failure', audit: true, at: Date.now(), href: 'https://github.com/uptonke/my-asset/actions/runs/1' }],
      repoHref: 'https://github.com/uptonke/my-asset',
      actionsHref: 'https://github.com/uptonke/my-asset/actions',
      pullsHref: 'https://github.com/uptonke/my-asset/pulls',
    },
  };
  assert.equal(display.realMemberStatus(agents[13], engFrame).text, 'CI 執行中');
  assert.equal(display.realMemberStatus(agents[13], engFrame).tone, 'running');
  assert.equal(display.realMemberStatus(agents[11], engFrame).text, '驗證異常');
  assert.equal(display.realMemberStatus(agents[11], engFrame).tone, 'alert');

  // Quant (Ivy Lin = 8) and Macro (Zoe Tan = 10)
  const quantMacroFrame = { ...baseFrame, cloudWeekly: { brief: 'DELIVERED', alert: 'NORMAL', fresh: true }, morningLive: true };
  assert.equal(display.realMemberStatus(agents[8], quantMacroFrame).text, '量化連線中');
  assert.equal(display.realMemberStatus(agents[10], quantMacroFrame).text, '晨報已連線');
});

test('realPendingCounts counts only real AOS reviews, local inbox, and failed CI — never simulated agents', () => {
  assert.equal(typeof display.realPendingCounts, 'function');
  const agents = mockAgents(); // all simulated agents are Awaiting approval
  const empty = display.realPendingCounts({ agents, cloudTasks: { tasks: [] }, cloudReviews: { reviews: [] }, department: null, engStatus: null });
  assert.deepEqual(empty, { pending: 0, blocked: 0 });

  const withAlerts = display.realPendingCounts({
    agents,
    cloudTasks: {
      tasks: [
        { request_id: '11111111-1111-4111-8111-111111111111', kind: 'HOLDINGS', day: '2026-12-30', status: 'DELIVERED', risk_status: 'NORMAL' },
        { request_id: '22222222-2222-4222-8222-222222222222', kind: 'DAILY', day: '2026-12-30', status: 'DELIVERED', risk_status: 'NORMAL' },
      ],
    },
    cloudReviews: {
      reviews: [
        { task_id: '11111111-1111-4111-8111-111111111111', state: 'AWAITING_REVIEW' },
        { task_id: '22222222-2222-4222-8222-222222222222', state: 'AWAITING_REVIEW' },
      ],
    },
    department: { inbox: 'BLOCKED' },
    engStatus: { ciState: 'FAILED' },
  });
  assert.deepEqual(withAlerts, { pending: 2, blocked: 2 });
});

test('hq.html keeps connect-src none, bumps to 0.5.40, and provides #showSimTasks toggle', () => {
  const html = fs.readFileSync('hq.html', 'utf8');
  assert.match(html, /connect-src 'none'/);
  assert.match(html, /id="showSimTasks"/);
  assert.match(html, /v0\.5\.40/);
});
