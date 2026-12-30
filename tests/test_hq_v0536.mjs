import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { parseLaunchHash } from '../assets/hq/launch.mjs';
import * as display from '../assets/hq/display.mjs';
import { team } from '../assets/hq/team.mjs';
import { readWeeklyStatus } from '../assets/js/aos-weekly-status.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const u1 = '11111111-1111-4111-8111-111111111111';
const u2 = '22222222-2222-4222-8222-222222222222';
const u3 = '33333333-3333-4333-8333-333333333333';
const u4 = '44444444-4444-4444-8444-444444444444';
const u5 = '55555555-5555-4555-8555-555555555555';

const cio = team.find(r => r.actor === 'CIO');
const cro = team.find(r => r.actor === 'CRO');
const auditor = team.find(r => r.actor === 'AUDITOR');

test('parseLaunchHash supports 5-channel unified hash including weekly and standalone #weekly-<uuid>', () => {
  assert.deepEqual(parseLaunchHash(`#weekly-${u5}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: `weekly-${u5}`, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'quant',
  });
  assert.deepEqual(
    parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}`),
    {
      morning: `morning-${u1}`, quant: `quant-${u2}`, cloudTasks: `cloud-tasks-${u3}`,
      twClose: `twclose-${u4}`, weekly: `weekly-${u5}`, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'office',
    },
  );
  assert.deepEqual(
    parseLaunchHash(`#office-morning-${u1}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}`),
    {
      morning: `morning-${u1}`, quant: null, cloudTasks: `cloud-tasks-${u3}`,
      twClose: `twclose-${u4}`, weekly: `weekly-${u5}`, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'office',
    },
  );
  for (const bad of [
    `#weekly-${u5}&weekly-${u1}`,
    `#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&extra-${u1}`,
    '#weekly-not-a-uuid',
  ]) {
    assert.deepEqual(parseLaunchHash(bad), {
      morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null,
    }, bad);
  }
});

test('weeklyStatusState enforces strict AOS_WEEKLY_STATUS_V1 allowlist, 15s freshness, and rejects private/contradictory payloads', async () => {
  const weeklyMod = await import('../assets/hq/weekly-status.mjs');
  const now = Date.now();
  const validPairs = [
    ['DELIVERED', 'NORMAL', true],
    ['DELIVERED', 'ALERT', true],
    ['DELIVERED', 'UNVERIFIED', true],
    ['DELIVERED', 'ALERT_UNVERIFIED', true],
    ['DELIVERED', null, true],
    ['PARTIAL', 'UNVERIFIED', true],
    ['PARTIAL', 'ALERT_UNVERIFIED', true],
    ['PARTIAL', null, true],
    ['BLOCKED', 'UNVERIFIED', true],
    ['STALE', null, false],
  ];
  for (const [weeklyBrief, weeklyAlert, fresh] of validPairs) {
    const res = weeklyMod.weeklyStatusState({
      sent: now,
      status: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief, weeklyAlert },
    }, now);
    assert.deepEqual(res, {
      brief: weeklyBrief,
      alert: weeklyAlert,
      fresh,
      source: 'cloud-weekly',
      sent: now,
    });
  }

  const goodStatus = { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' };
  const badMessages = [
    null,
    undefined,
    {},
    { sent: now, status: null },
    { sent: now + 1, status: goodStatus },
    { sent: now - 15001, status: goodStatus },
    { sent: 0, status: goodStatus },
    { sent: now, status: goodStatus, extra: 1 },
    { sent: now, status: { ...goodStatus, body: 'private' } },
    { sent: now, status: { ...goodStatus, amount: 100 } },
    { sent: now, status: { ...goodStatus, ticker: '2330' } },
    { sent: now, status: { ...goodStatus, threshold: 0.05 } },
    { sent: now, status: { ...goodStatus, evidence: 'private' } },
    { sent: now, status: { ...goodStatus, report_id: u1 } },
    { sent: now, status: { ...goodStatus, nav_as_of: '2026-12-26' } },
    { sent: now, status: { ...goodStatus, version: 'AOS_WEEKLY_STATUS_V2' } },
    { sent: now, status: { ...goodStatus, weeklyBrief: 'STALE', weeklyAlert: 'NORMAL' } },
    { sent: now, status: { ...goodStatus, weeklyBrief: 'PARTIAL', weeklyAlert: 'ALERT' } },
    { sent: now, status: { ...goodStatus, weeklyBrief: 'PARTIAL', weeklyAlert: 'NORMAL' } },
    { sent: now, status: { ...goodStatus, weeklyBrief: 'BLOCKED', weeklyAlert: 'NORMAL' } },
    { sent: now, status: { ...goodStatus, weeklyBrief: 'BLOCKED', weeklyAlert: null } },
  ];
  for (const bad of badMessages) {
    assert.equal(weeklyMod.weeklyStatusState(bad, now), null);
  }
});

test('connectWeeklyStatus clears immediately on null, tamper, non-monotonic sent, pagehide, and ignores post-stop messages', async () => {
  const weeklyMod = await import('../assets/hq/weekly-status.mjs');
  const prevWindow = globalThis.window;
  const prevBC = globalThis.BroadcastChannel;
  const channels = [];
  class FakeBC {
    constructor(name) { this.name = name; this.closed = false; this.posted = []; channels.push(this); }
    postMessage(msg) { this.posted.push(msg); }
    close() { this.closed = true; }
  }
  const win = new EventTarget();
  win.BroadcastChannel = FakeBC;
  globalThis.window = win;
  globalThis.BroadcastChannel = FakeBC;
  try {
    const updates = [];
    const ok = weeklyMod.connectWeeklyStatus(next => updates.push(next), `weekly-${u5}`);
    assert.equal(ok, true);
    assert.equal(channels.length, 1);
    const ch = channels[0];
    assert.equal(ch.name, `weekly-${u5}`);
    assert.deepEqual(ch.posted, ['READ']);

    const t1 = Date.now() - 10;
    ch.onmessage({ data: { sent: t1, status: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'PARTIAL', weeklyAlert: 'ALERT_UNVERIFIED' } } });
    assert.equal(updates.length, 1);
    assert.equal(updates[0]?.brief, 'PARTIAL');
    assert.equal(updates[0]?.alert, 'ALERT_UNVERIFIED');

    // Non-monotonic delayed response must immediately clear and close channel
    ch.onmessage({ data: { sent: t1, status: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' } } });
    assert.equal(updates.at(-1), null);
    assert.equal(ch.closed, true);

    // Late message after stop must be ignored (no new non-null update)
    ch.onmessage({ data: { sent: Date.now(), status: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' } } });
    assert.equal(updates.at(-1), null);

    // Fresh connection clears on explicit null (revoke/logout/read failure)
    const updates2 = [];
    assert.equal(weeklyMod.connectWeeklyStatus(next => updates2.push(next), `weekly-${u4}`), true);
    const ch2 = channels[1];
    ch2.onmessage({ data: { sent: Date.now() - 5, status: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' } } });
    assert.equal(updates2.at(-1)?.brief, 'DELIVERED');
    ch2.onmessage({ data: null });
    assert.equal(updates2.at(-1), null);
    assert.equal(ch2.closed, true);

    // Fresh connection clears on pagehide
    const updates3 = [];
    assert.equal(weeklyMod.connectWeeklyStatus(next => updates3.push(next), `weekly-${u3}`), true);
    const ch3 = channels[2];
    ch3.onmessage({ data: { sent: Date.now() - 5, status: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'BLOCKED', weeklyAlert: 'UNVERIFIED' } } });
    assert.equal(updates3.at(-1)?.brief, 'BLOCKED');
    win.dispatchEvent(new Event('pagehide'));
    assert.equal(updates3.at(-1), null);
    assert.equal(ch3.closed, true);
  } finally {
    globalThis.window = prevWindow;
    globalThis.BroadcastChannel = prevBC;
  }
});

test('quantView and weeklyAlertView project Q-8 cloudWeekly independently without inferring individual Agent completion', () => {
  const cloudAlert = { brief: 'DELIVERED', alert: 'ALERT', fresh: true, source: 'cloud-weekly', sent: Date.now() };
  const qv = display.quantView({ quant: null, expiredQuant: null, cloudWeekly: cloudAlert });
  assert.equal(qv.source, 'live');
  assert.equal(qv.live, true);
  assert.match(qv.label, /LIVE.*雲端週報狀態/);
  assert.ok(qv.lines.some(l => l === '研究週報 · 已交付'));
  assert.ok(qv.lines.some(l => l === '週報提醒 · 有提醒'));

  // Legacy null alert must NOT infer NORMAL
  const cloudLegacy = { brief: 'DELIVERED', alert: null, fresh: true, source: 'cloud-weekly', sent: Date.now() };
  const qvLegacy = display.quantView({ quant: null, expiredQuant: null, cloudWeekly: cloudLegacy });
  assert.equal(qvLegacy.source, 'live');
  assert.ok(qvLegacy.lines.some(l => /未附提醒欄位.*不推斷正常/.test(l)));
  assert.ok(!qvLegacy.lines.some(l => /週報提醒 · 正常/.test(l)));

  // Stale cloudWeekly -> source: 'stale', no alert line
  const cloudStale = { brief: 'STALE', alert: null, fresh: false, source: 'cloud-weekly', sent: Date.now() };
  const qvStale = display.quantView({ quant: null, expiredQuant: null, cloudWeekly: cloudStale });
  assert.equal(qvStale.source, 'stale');
  assert.equal(qvStale.live, false);
  assert.ok(qvStale.lines.some(l => l === '研究週報 · 已過期'));

  // Risk Dept weeklyAlertView works cleanly from cloudWeekly
  const wv = display.weeklyAlertView(cloudAlert, './index.html');
  assert.equal(wv.source, 'live');
  assert.equal(wv.status, 'ALERT');
  assert.equal(wv.briefHref, './index.html#aos-weekly-brief');

  // CRITICAL Q-8 boundary: NEVER infer individual Agent completion from AOS_WEEKLY_STATUS_V1
  for (const role of [cio, cro, auditor]) {
    const mv = display.memberCloudResearchView(role, null, null, './index.html', cloudAlert);
    assert.equal(mv.source, 'unknown');
    assert.equal(mv.weekly, null);
  }
});

test('Terminal startWeeklyStatusChannel uses readWeeklyStatus, wires into enterHQ without performanceAttribution, and discards late/revoked responses', async () => {
  const twStart = src.indexOf('async function twCloseStatus(');
  const cloudStart = src.indexOf('function cloudTaskRow(');
  const quantStart = src.indexOf('function quantSnapshot(');
  const quantEnd = src.indexOf('const flattenHoldingRows =');
  const cloudEnd = src.indexOf('const historyIntegrityBadge =');
  assert.ok(twStart > 0 && cloudStart > twStart, 'twClose/weekly helpers must exist before cloudTaskRow');

  let openedUrl = null;
  const channels = [];
  class FakeChannel {
    constructor(name) { this.name = name; this.closed = false; this.posted = []; channels.push(this); }
    postMessage(msg) { this.posted.push(msg); }
    close() { this.closed = true; }
  }
  const win = new EventTarget();
  win.BroadcastChannel = FakeChannel;
  win.crypto = crypto;
  win.location = { hash: '', pathname: '/index.html', search: '', href: 'https://example.test/index.html', origin: 'https://example.test' };
  win.history = { state: null, replaceState() {} };
  win.open = url => { openedUrl = url; };

  let rpcCalls = 0;
  let pendingResolve = null;
  let rpcStarted = null;
  let rpcResponse = { data: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'ALERT' }, error: null };
  let deferNext = false;
  const supabase = {
    auth: { getSession: async () => ({ data: { session: { user: { id: 'owner-1' } } } }), onAuthStateChange() {} },
    rpc(name) {
      if (name === 'aos_weekly_status_v1') {
        rpcCalls++;
        if (deferNext) {
          deferNext = false;
          return new Promise(resolve => {
            pendingResolve = resolve;
            rpcStarted?.();
          });
        }
        return Promise.resolve(rpcResponse);
      }
      if (name === 'aos_tw_close_status_v1' || name === 'morning_status_v1') return Promise.resolve({ data: null, error: null });
      return { abortSignal: async () => ({ data: [], error: null }) };
    },
  };

  const setup = new Function('supabase', 'window', 'BroadcastChannel', 'crypto', 'weeklyStatusModule', 'cloudWriteBaseline', 'isLoggedIn', 'cloudHydrated', `
    const ref = value => ({ value }), computed = fn => ({ get value() { return fn(); } });
    const onMounted = () => {}, onUnmounted = () => {};
    const currentTab = ref('summary'), agentSection = ref('review'), performanceAttribution = ref(null);
    const econDisplayReport = ref(null), econDetailBusy = ref(false), econDetailError = ref(false),
      labData = ref(null), loadEconometricsDetail = async () => {},
      mcResearchState = ref(null);
    const validEconManifest = () => false;
    const authWatchers = [];
    const watch = (sources, fn) => {
      const arr = Array.isArray(sources) ? sources : [sources];
      if (arr.includes(isLoggedIn)) authWatchers.push(fn);
    };
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(quantStart, quantEnd)}
    ${src.slice(twStart, cloudStart)}
    ${src.slice(cloudStart, cloudEnd)}
    return {
      enterHQ, startWeeklyStatusChannel, stopWeeklyStatus, stopEngStatus, stopMacroStatus, stopOpsStatus, stopCroStatus, stopShadowStatus, stopTwClose, stopMorning, stopCloudTaskShare, stopQuantShare,
      triggerLogout: () => { isLoggedIn.value = false; authWatchers.forEach(fn => fn()); },
    };
  `);

  const isLoggedIn = { value: true };
  const cloudHydrated = { value: true };
  const cloudWriteBaseline = { uid: 'owner-1' };
  const api = setup(supabase, win, FakeChannel, crypto, { readWeeklyStatus }, cloudWriteBaseline, isLoggedIn, cloudHydrated);

  try {
    assert.equal(typeof api.startWeeklyStatusChannel, 'function', 'startWeeklyStatusChannel must exist');
    // enterHQ opens weekly channel even when performanceAttribution is null
    api.enterHQ({ preventDefault() {} });
    assert.ok(openedUrl, 'enterHQ must open HQ tab');
    const parsed = parseLaunchHash(openedUrl.split('#')[1]);
    assert.equal(parsed.quant, null, 'quant channel is skipped when performanceAttribution is not loaded');
    assert.ok(parsed.weekly, 'weekly channel must still be opened without performanceAttribution');
    assert.ok(parsed.morning && parsed.cloudTasks && parsed.twClose);

    const wCh = channels.find(c => c.name === parsed.weekly);
    assert.ok(wCh);
    await wCh.onmessage({ data: 'READ' });
    assert.equal(rpcCalls, 1);
    assert.equal(wCh.posted.length, 1);
    assert.deepEqual(wCh.posted[0].status, { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'ALERT' });
    assert.equal(Object.keys(wCh.posted[0]).sort().join(), 'sent,status');

    // Late response after account switch MUST be discarded and channel stopped
    deferNext = true;
    const started1 = new Promise(r => { rpcStarted = r; });
    const inflight = wCh.onmessage({ data: 'READ' });
    await started1;
    cloudWriteBaseline.uid = 'owner-2';
    pendingResolve({ data: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' }, error: null });
    await inflight;
    assert.equal(wCh.closed, true);
    assert.equal(wCh.posted.at(-1), null);

    // Re-connect under owner-2; late response from replaced connection MUST be discarded
    const key2 = api.startWeeklyStatusChannel();
    assert.ok(key2);
    const wCh2 = channels.find(c => c.name === key2);
    deferNext = true;
    const started2 = new Promise(r => { rpcStarted = r; });
    const inflight2 = wCh2.onmessage({ data: 'READ' });
    await started2;
    const key3 = api.startWeeklyStatusChannel();
    assert.ok(key3 && key3 !== key2);
    assert.equal(wCh2.closed, true);
    const postedBeforeResolve = wCh2.posted.length;
    pendingResolve({ data: { version: 'AOS_WEEKLY_STATUS_V1', weeklyBrief: 'DELIVERED', weeklyAlert: 'NORMAL' }, error: null });
    await inflight2;
    assert.equal(wCh2.posted.length, postedBeforeResolve, 'replaced connection must discard late RPC response');

    // Null RPC response (revoked/offline/missing) immediately clears & closes
    const wCh3 = channels.find(c => c.name === key3);
    rpcResponse = { data: null, error: null };
    await wCh3.onmessage({ data: 'READ' });
    assert.equal(wCh3.closed, true);
    assert.equal(wCh3.posted.at(-1), null);
  } finally {
    api.stopWeeklyStatus?.();
    api.stopEngStatus?.();
    api.stopMacroStatus?.();
    api.stopOpsStatus?.();
    api.stopCroStatus?.();
    api.stopShadowStatus?.();
    api.stopTwClose?.();
    api.stopMorning?.();
    api.stopCloudTaskShare?.();
    api.stopQuantShare?.();
  }
});
