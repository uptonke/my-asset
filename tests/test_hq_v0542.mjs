import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { staff } from '../assets/hq/office.mjs';
import * as display from '../assets/hq/display.mjs';

function mockAgents() {
  return staff.map(s => ({
    ...s,
    state: 'Working', // hidden simulated state is Working (NOT Idle!)
    progress: 50,
    task: '合成模擬任務',
    monitor: s.id === 14 ? { live: true, cloud: true, status: 'PUBLISHED', label: '雲端已發布', day: '2026-12-30', at: Date.now() - 1000 } : null,
    department: null,
  }));
}

test('memberMatchesStatus filters truthfully by Real-First visible status and restores all on empty filter', () => {
  assert.equal(typeof display.memberMatchesStatus, 'function');
  const agents = mockAgents();
  const frame = {
    agents,
    cloudTasks: {
      sent: Date.now(),
      tasks: [{ request_id: '22222222-2222-4222-8222-222222222222', kind: 'HOLDINGS', day: '2026-12-30', status: 'RUNNING', phase: 'CRO', risk_status: null }],
    },
    cloudReviews: { sent: Date.now(), reviews: [] },
    cloudWeekly: { brief: 'DELIVERED', alert: 'NORMAL', fresh: true },
    engStatus: {
      sent: Date.now(),
      ciState: 'RUNNING',
      auditState: 'FAILED',
      openPrCount: 1,
      prs: [],
      runs: [],
      auditRuns: [],
      repoHref: 'https://github.com/uptonke/my-asset',
      actionsHref: 'https://github.com/uptonke/my-asset/actions',
      pullsHref: 'https://github.com/uptonke/my-asset/pulls',
    },
    quant: null,
    quantWeekly: null,
    morningLive: true,
    department: null,
  };

  // Empty filter matches all 16 members
  assert.equal(agents.filter(a => display.memberMatchesStatus(a, frame, true, '')).length, 16);

  // 'Idle' (待命/待命中) matches standby members like Jules King (5) & Ada Chen (0), even though hidden sim state is Working!
  assert.equal(display.memberMatchesStatus(agents[5], frame, true, 'Idle'), true);
  assert.equal(display.memberMatchesStatus(agents[0], frame, true, 'Idle'), true);
  assert.equal(display.memberMatchesStatus(agents[5], frame, true, '待命中'), true);
  // Active/live members are NOT matched by Idle
  assert.equal(display.memberMatchesStatus(agents[6], frame, true, 'Idle'), false); // Aria Roy (CRO running)
  assert.equal(display.memberMatchesStatus(agents[13], frame, true, 'Idle'), false); // Kai Wong (CI running)
  assert.equal(display.memberMatchesStatus(agents[11], frame, true, 'Idle'), false); // Elle Reed (audit failed)
  assert.equal(display.memberMatchesStatus(agents[14], frame, true, 'Idle'), false); // Sofia Diaz (雲端已發布)
  const unknownMonitor = { ...agents[14], monitor: { live: false, label: '狀態未知' } };
  assert.equal(display.memberMatchesStatus(unknownMonitor, frame, true, 'Idle'), false);
  assert.equal(display.memberMatchesStatus(unknownMonitor, frame, true, '狀態未知'), true);

  // 'Working' matches live running roles (Aria Roy CRO, Kai Wong CI)
  assert.equal(display.memberMatchesStatus(agents[6], frame, true, 'Working'), true);
  assert.equal(display.memberMatchesStatus(agents[13], frame, true, 'Working'), true);
  assert.equal(display.memberMatchesStatus(agents[5], frame, true, 'Working'), false);

  // 'Blocked' matches live alert roles (Elle Reed audit FAILED)
  assert.equal(display.memberMatchesStatus(agents[11], frame, true, 'Blocked'), true);
  assert.equal(display.memberMatchesStatus(agents[5], frame, true, 'Blocked'), false);

  // 'Completed' matches live ok roles (Sofia Diaz, Ivy Lin quant, Zoe Tan macro)
  assert.equal(display.memberMatchesStatus(agents[14], frame, true, 'Completed'), true);
  assert.equal(display.memberMatchesStatus(agents[8], frame, true, 'Completed'), true);
  assert.equal(display.memberMatchesStatus(agents[10], frame, true, 'Completed'), true);

  // Offline mode (realFirst = false) preserves exact simulated state matching
  assert.equal(display.memberMatchesStatus(agents[5], frame, false, 'Working'), true);
  assert.equal(display.memberMatchesStatus(agents[5], frame, false, 'Idle'), false);
  assert.equal(display.memberMatchesStatus(agents[14], frame, false, '雲端已發布'), true);
});

test('hq.css couples dark ink atomically to light-dark() and themes panel-head, task-switch, and cards', () => {
  const css = fs.readFileSync('assets/hq/hq.css', 'utf8');
  // Must NOT have a standalone @media (prefers-color-scheme: dark) mutating --ink without surfaces
  assert.doesNotMatch(css, /@media\s*\(prefers-color-scheme:\s*dark\)/);
  const darkBlock = css.slice(css.indexOf('@supports (color: light-dark(white, black))', 100));
  for (const selector of ['.panel-head', '.task-switch', '.daily-route', '.research-team', '.report-entries', '#directory .room', '.replay-event', '.replay-btn', '.assignment', '.review-item']) {
    assert.ok(darkBlock.includes(selector), `Expected ${selector} inside light-dark() dark theme block`);
  }
});

test('P2 polish: version v0.5.42, cache-busted CSS, focus-visible on weekly-hq, dynamic title, and rotate lock tooltip', () => {
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');
  const weeklyCss = fs.readFileSync('assets/css/weekly-hq.css', 'utf8');
  const weeklyJs = fs.readFileSync('assets/js/weekly-hq.mjs', 'utf8');
  const viewJs = fs.readFileSync('assets/hq/view.mjs', 'utf8');

  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /v0\.5\.4\d/);
  assert.match(hqHtml, /assets\/hq\/hq\.css\?v=054\d/);
  assert.match(weeklyHtml, /v0\.5\.4\d/);
  assert.match(weeklyHtml, /assets\/css\/weekly-hq\.css\?v=054\d/);
  assert.match(weeklyCss, /:focus-visible/);
  assert.match(weeklyJs, /document\.title\s*=/);
  assert.match(viewJs, /城市背景/);
});
