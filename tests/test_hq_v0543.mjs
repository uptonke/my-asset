import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { staff } from '../assets/hq/office.mjs';
import * as display from '../assets/hq/display.mjs';

function mockAgents() {
  return staff.map(s => ({
    ...s,
    state: 'Working',
    progress: 50,
    task: '合成模擬任務',
    monitor: s.id === 14 ? { live: true, cloud: true, status: 'PUBLISHED', label: '雲端已發布', day: '2026-12-30', at: Date.now() - 1000 } : null,
    department: null,
  }));
}

test('memberMatchesStatus treats ALL, 全部狀態, and empty string as match-all in both Real-First and offline modes', () => {
  const agents = mockAgents();
  const frame = {
    agents,
    cloudTasks: {
      sent: Date.now(),
      tasks: [{ request_id: '22222222-2222-4222-8222-222222222222', kind: 'HOLDINGS', day: '2026-12-30', status: 'RUNNING', phase: 'CRO', risk_status: null }],
    },
    cloudReviews: { sent: Date.now(), reviews: [] },
    cloudWeekly: { brief: 'DELIVERED', alert: 'NORMAL', fresh: true },
    engStatus: null,
    quant: null,
    quantWeekly: null,
    morningLive: true,
    department: null,
  };

  for (const allToken of ['', 'ALL', '全部狀態', null, undefined]) {
    assert.equal(agents.filter(a => display.memberMatchesStatus(a, frame, true, allToken)).length, 16, `Real-First should match all 16 for ${String(allToken)}`);
    assert.equal(agents.filter(a => display.memberMatchesStatus(a, frame, false, allToken)).length, 16, `Offline should match all 16 for ${String(allToken)}`);
  }
});

test('inspector.mjs uses non-empty ALL option value for 全部狀態 and syncs live DOM select inside refresh()', () => {
  const src = fs.readFileSync('assets/hq/inspector.mjs', 'utf8');
  assert.match(src, /new Option\('全部狀態',\s*'ALL'\)/, '全部狀態 option must use non-empty value ALL so empty-value checks never drop reset');
  assert.match(src, /detail\.querySelector\('\.filters select'\)/, 'refresh() must sync live DOM status select value fail-safely');
});

test('HQ 0.5.43 cache-busts all JS/CSS subresources consistently and shows inline desktop city-lock tip', () => {
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');
  const weeklyJs = fs.readFileSync('assets/js/weekly-hq.mjs', 'utf8');
  const mainJs = fs.readFileSync('assets/hq/main.mjs', 'utf8');
  const inspectorJs = fs.readFileSync('assets/hq/inspector.mjs', 'utf8');
  const hqCss = fs.readFileSync('assets/hq/hq.css', 'utf8');

  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /v0\.5\.4\d/);
  assert.match(hqHtml, /assets\/hq\/hq\.css\?v=054\d/);
  assert.match(hqHtml, /assets\/hq\/main\.mjs\?v=054\d/);
  assert.match(hqHtml, /class="city-lock-tip"/);
  assert.match(hqCss, /\.city-lock-tip/);
  assert.match(weeklyHtml, /v0\.5\.4\d/);
  assert.match(weeklyHtml, /assets\/css\/weekly-hq\.css\?v=054\d/);
  assert.match(weeklyHtml, /assets\/js\/weekly-hq\.mjs\?v=054\d/);
  const panelVersion = weeklyJs.match(/hq\.html\?v=(054\d\.\d+)#/)[1];
  assert.ok(hqHtml.includes('assets/hq/main.mjs?v=' + panelVersion + '"'));
  for (const src of [mainJs,inspectorJs]) assert.ok(src.includes('./debate.mjs?v=' + panelVersion + "'"));
  assert.match(mainJs, /\.\/inspector\.mjs\?v=054\d/);
  assert.match(mainJs, /\.\/display\.mjs\?v=054\d/);
  assert.match(inspectorJs, /\.\/display\.mjs\?v=054\d/);
});
