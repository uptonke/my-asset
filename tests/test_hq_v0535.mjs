import assert from 'node:assert/strict';
import test from 'node:test';
import * as quant from '../assets/hq/quant.mjs';
import * as display from '../assets/hq/display.mjs';
import { team } from '../assets/hq/team.mjs';

const cio = team.find(r => r.actor === 'CIO');
const cro = team.find(r => r.actor === 'CRO');
const auditor = team.find(r => r.actor === 'AUDITOR');

function quantPayload(overrides = {}, now = Date.now()) {
  return {
    version: 'AOS_QUANT_STATUS_V1',
    sent: now,
    econ: now - 1000,
    gmm: 'OK',
    alignment: 'OK',
    factor: 'RESEARCH_ONLY',
    acf: 'CLEAR',
    mc: 'RESEARCH_ONLY',
    mcAt: now - 1000,
    ...overrides,
  };
}

test('quantWeeklyState extracts validated weeklyBrief/weeklyAlert enums and fails closed on legacy, stale, or tampered payloads', () => {
  const now = Date.now();
  // Legacy payload without weeklyBrief -> null (no inferred brief or normal alert)
  assert.equal(quant.quantWeeklyState(quantPayload({}, now), now), null);

  // Valid DELIVERED + NORMAL
  assert.deepEqual(
    quant.quantWeeklyState(quantPayload({ weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' }, now), now),
    { brief: 'DELIVERED', alert: 'NORMAL', fresh: true, econAt: now - 1000 },
  );

  // Valid PARTIAL + ALERT_UNVERIFIED
  assert.deepEqual(
    quant.quantWeeklyState(quantPayload({ weeklyBrief: 'PARTIAL', weeklyAlert: 'ALERT_UNVERIFIED' }, now), now),
    { brief: 'PARTIAL', alert: 'ALERT_UNVERIFIED', fresh: true, econAt: now - 1000 },
  );

  // Valid BLOCKED + UNVERIFIED
  assert.deepEqual(
    quant.quantWeeklyState(quantPayload({ weeklyBrief: 'BLOCKED', weeklyAlert: 'UNVERIFIED' }, now), now),
    { brief: 'BLOCKED', alert: 'UNVERIFIED', fresh: true, econAt: now - 1000 },
  );

  // Legacy brief without weeklyAlert -> alert is null (never inferred NORMAL)
  assert.deepEqual(
    quant.quantWeeklyState(quantPayload({ weeklyBrief: 'DELIVERED' }, now), now),
    { brief: 'DELIVERED', alert: null, fresh: true, econAt: now - 1000 },
  );

  // Stale brief or >7d econ -> fresh: false, alert: null
  const staleByFlag = quant.quantWeeklyState(quantPayload({ weeklyBrief: 'STALE' }, now), now);
  assert.deepEqual(staleByFlag, { brief: 'STALE', alert: null, fresh: false, econAt: now - 1000 });

  const oldEcon = now - 8 * 86400000;
  const staleByAge = quant.quantWeeklyState(quantPayload({ econ: oldEcon, weeklyBrief: 'DELIVERED', weeklyAlert: 'ALERT' }, now), now);
  assert.deepEqual(staleByAge, { brief: 'STALE', alert: null, fresh: false, econAt: oldEcon });

  // Invalid/private payloads rejected fail-closed -> null
  assert.equal(quant.quantWeeklyState(quantPayload({ weeklyBrief: 'DELIVERED', weeklyAlert: 'ALERT', ticker: '2330' }, now), now), null);
  assert.equal(quant.quantWeeklyState(quantPayload({ weeklyBrief: 'BLOCKED', weeklyAlert: 'NORMAL' }, now), now), null);
  assert.equal(quant.quantWeeklyState(quantPayload({ weeklyBrief: 'PARTIAL', weeklyAlert: 'ALERT' }, now), now), null);
  assert.equal(quant.quantWeeklyState(quantPayload({ weeklyAlert: 'ALERT' }, now), now), null);
});

test('weeklyAlertView maps all 4 Q-7 states cleanly, fails closed without inferring NORMAL, and links only to #aos-weekly-brief', () => {
  const unknown = display.weeklyAlertView(null, './index.html');
  assert.equal(unknown.source, 'unknown');
  assert.equal(unknown.status, null);
  assert.equal(unknown.briefHref, null);

  const legacy = display.weeklyAlertView({ brief: 'DELIVERED', alert: null, fresh: true }, './index.html');
  assert.equal(legacy.source, 'unknown');
  assert.equal(legacy.status, null);
  assert.match(legacy.body, /不推斷為正常/);
  assert.equal(legacy.briefHref, './index.html#aos-weekly-brief');

  const stale = display.weeklyAlertView({ brief: 'STALE', alert: null, fresh: false }, './index.html');
  assert.equal(stale.source, 'stale');
  assert.equal(stale.status, null);
  assert.equal(stale.briefHref, './index.html#aos-weekly-brief');

  const cases = [
    ['ALERT', 'alert', '有提醒', /每週異常提醒：有提醒/],
    ['ALERT_UNVERIFIED', 'alert', '有提醒', /有提醒，部分未核對/],
    ['UNVERIFIED', 'unverified', '未核對', /每週異常提醒：未核對/],
    ['NORMAL', 'normal', '', /每週異常提醒：正常/],
  ];
  for (const [status, tone, badge, headRe] of cases) {
    const view = display.weeklyAlertView(
      { brief: status === 'UNVERIFIED' ? 'BLOCKED' : 'DELIVERED', alert: status, fresh: true },
      'https://evil.example/',
    );
    assert.equal(view.source, 'live');
    assert.equal(view.status, status);
    assert.equal(view.tone, tone);
    assert.equal(view.badge, badge);
    assert.match(view.head, headRe);
    assert.equal(view.briefHref, './index.html#aos-weekly-brief');
    assert.match(view.scope, /不顯示私人金額、標的、門檻或報告正文/);
  }
});

test('memberCloudResearchView surfaces evidence-backed weekly brief completion/verification states on CIO/CRO/AUDITOR cards', () => {
  const deliveredNormal = { brief: 'DELIVERED', alert: 'NORMAL', fresh: true };
  for (const role of [cio, cro, auditor]) {
    const view = display.memberCloudResearchView(role, null, null, './index.html', deliveredNormal);
    assert.equal(view.source, 'live');
    assert.ok(view.weekly);
    assert.equal(view.weekly.status, 'DELIVERED');
    assert.equal(view.weekly.tone, 'normal');
    assert.match(view.weekly.label, /研究完成（已交付）/);
    assert.equal(view.weekly.briefHref, './index.html#aos-weekly-brief');
    assert.ok(view.detail.includes(role.focus));
  }

  const partial = display.memberCloudResearchView(cro, null, null, './index.html', {
    brief: 'PARTIAL', alert: 'ALERT_UNVERIFIED', fresh: true,
  });
  assert.equal(partial.source, 'live');
  assert.equal(partial.weekly.tone, 'alert');
  assert.match(partial.weekly.label, /部分交付（缺件待核對）/);
  assert.match(partial.weekly.detail, /變化提醒/);

  const blocked = display.memberCloudResearchView(auditor, null, null, './index.html', {
    brief: 'BLOCKED', alert: 'UNVERIFIED', fresh: true,
  });
  assert.equal(blocked.source, 'live');
  assert.equal(blocked.weekly.tone, 'blocked');
  assert.match(blocked.weekly.label, /受阻待核對/);

  // Stale weekly brief must NOT activate cloud-first completion on member card when cloudTasks is absent
  const staleOnly = display.memberCloudResearchView(cio, null, null, './index.html', {
    brief: 'STALE', alert: null, fresh: false,
  });
  assert.equal(staleOnly.source, 'unknown');
  assert.equal(staleOnly.weekly?.status, 'STALE');
});

test('connectQuant forwards structured quantWeeklyState as 3rd callback arg and clears it on stop/tamper', () => {
  const prevWindow = globalThis.window;
  const prevLocation = globalThis.location;
  const prevHistory = globalThis.history;
  const prevBC = globalThis.BroadcastChannel;
  const key = 'quant-11111111-1111-4111-8111-111111111111';
  const channels = [];
  class FakeBC {
    constructor(name) { this.name = name; this.closed = false; channels.push(this); }
    postMessage() {}
    close() { this.closed = true; }
  }
  const win = new EventTarget();
  win.BroadcastChannel = FakeBC;
  globalThis.window = win;
  globalThis.BroadcastChannel = FakeBC;
  globalThis.location = { hash: '#' + key, pathname: '/hq.html', search: '' };
  globalThis.history = { state: null, replaceState() {} };

  try {
    const updates = [];
    assert.equal(quant.connectQuant((lines, expired, weekly) => updates.push({ lines, expired, weekly })), true);
    const ch = channels[0];
    const now = Date.now();
    ch.onmessage({ data: quantPayload({ sent: now - 10, weeklyBrief: 'DELIVERED', weeklyAlert: 'ALERT' }, now - 10) });
    assert.equal(updates.at(-1).weekly?.brief, 'DELIVERED');
    assert.equal(updates.at(-1).weekly?.alert, 'ALERT');

    // Tampered payload stops channel and clears weekly state
    ch.onmessage({ data: quantPayload({ sent: now - 5, weeklyBrief: 'DELIVERED', weeklyAlert: 'ALERT', body: 'leak' }, now - 5) });
    assert.equal(ch.closed, true);
    assert.equal(updates.at(-1).lines, null);
    assert.equal(updates.at(-1).weekly, null);
  } finally {
    win.dispatchEvent(new Event('pagehide'));
    globalThis.window = prevWindow;
    globalThis.location = prevLocation;
    globalThis.history = prevHistory;
    globalThis.BroadcastChannel = prevBC;
  }
});
