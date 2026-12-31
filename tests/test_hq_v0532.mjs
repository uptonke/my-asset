import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { parseLaunchHash } from '../assets/hq/launch.mjs';
import * as hqMonitor from '../assets/hq/monitor.mjs';
import { publicTask } from '../assets/hq/tasks.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const u1 = '11111111-1111-4111-8111-111111111111';
const u2 = '22222222-2222-4222-8222-222222222222';
const u3 = '33333333-3333-4333-8333-333333333333';
const u4 = '44444444-4444-4444-8444-444444444444';
const validPin = 'a'.repeat(64);

test('parseLaunchHash supports 4-channel unified hash including twclose and standalone #twclose-<uuid>', () => {
  assert.deepEqual(parseLaunchHash(`#twclose-${u4}`), {
    morning: null, quant: null, cloudTasks: null, twClose: `twclose-${u4}`, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'monitor',
  });
  assert.deepEqual(parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}`), {
    morning: `morning-${u1}`, quant: `quant-${u2}`, cloudTasks: `cloud-tasks-${u3}`, twClose: `twclose-${u4}`, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'office',
  });
  assert.deepEqual(parseLaunchHash(`#twclose-${u4}&twclose-${u1}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null,
  });
  assert.deepEqual(parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&extra-${u1}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null,
  });
});

test('HQ cloudMonitorState validates strict AOS_TW_CLOSE_STATUS_V1 and rejects heavy/private fields or future timestamps', () => {
  assert.equal(typeof hqMonitor.cloudMonitorState, 'function', 'cloudMonitorState must be exported');
  const now = Date.parse('2026-12-29T10:00:00Z'); // 18:00 Taipei
  const storedAt = Date.parse('2026-12-29T08:31:00Z'); // 16:31 Taipei (1.5h earlier)
  const valid = { version: 'AOS_TW_CLOSE_STATUS_V1', day: '2026-12-29', status: 'PUBLISHED', at: storedAt, pin: validPin };

  const pub = hqMonitor.cloudMonitorState(valid, now);
  assert.equal(pub?.live, true);
  assert.equal(pub?.cloud, true);
  assert.equal(pub?.status, 'PUBLISHED');
  assert.equal(pub?.day, '2026-12-29');
  assert.equal(pub?.pin, validPin);

  // Cloud monitor stays live even hours after stored_at on the same Taipei day
  const taskCard = publicTask(pub, storedAt, now);
  assert.equal(taskCard.source, 'live');
  assert.match(taskCard.stage, /雲端已發布.*2026-12-29/);

  const closed = hqMonitor.cloudMonitorState({ ...valid, status: 'NO_PUBLICATION' }, now);
  assert.equal(closed?.live, true);
  assert.equal(closed?.status, 'NO_PUBLICATION');
  assert.match(publicTask(closed, storedAt, now).stage, /休市/);

  const missing = hqMonitor.cloudMonitorState(null, now);
  assert.equal(missing?.live, false);
  assert.equal(missing?.status, 'MISSING');
  assert.equal(publicTask(missing, undefined, now).source, 'unknown');

  const expired = hqMonitor.cloudMonitorState({ expired: '2026-12-28' }, now);
  assert.equal(expired?.live, false);
  assert.equal(expired?.status, 'EXPIRED');
  assert.match(expired?.label, /已過期 2026-12-28/);

  for (const bad of [
    false,
    { ...valid, version: 'V2' },
    { ...valid, status: 'UNAVAILABLE' },
    { ...valid, at: now + 1 },
    { ...valid, day: '2026-12-28' }, // mismatched day vs at
    { ...valid, pin: 'not-sha256' },
    { ...valid, archive: '78' },
    { ...valid, brief: 'leak' },
    { ...valid, owner_uid: 'secret' },
    { expired: '2026-12-29' }, // today is not expired
    { expired: '2026-12-28', extra: 1 },
  ]) {
    assert.equal(hqMonitor.cloudMonitorState(bad, now), null);
  }
});

test('HQ cloudMonitorState treats yesterday close as PENDING_CLOSE before 16:30 Taipei and EXPIRED from 16:30 or multi-day gap', () => {
  const morning = Date.parse('2026-12-31T02:13:00Z'); // 10:13 Taipei
  const preCutoff = Date.parse('2026-12-31T08:29:00Z'); // 16:29 Taipei
  const atCutoff = Date.parse('2026-12-31T08:30:00Z'); // 16:30 Taipei (schedule start)

  // Yesterday's delivery before 16:30 Taipei is normal pre-close waiting, not expired
  const waiting = hqMonitor.cloudMonitorState({ expired: '2026-12-30' }, morning);
  assert.equal(waiting?.live, false);
  assert.equal(waiting?.cloud, true);
  assert.equal(waiting?.status, 'PENDING_CLOSE');
  assert.equal(waiting?.day, '2026-12-30');
  assert.equal(waiting?.label, '尚未到今日盤後 · 最近 2026-12-30');

  // Full yesterday row before 16:30 also maps to PENDING_CLOSE
  const prevRow = {
    version: 'AOS_TW_CLOSE_STATUS_V1',
    day: '2026-12-30',
    status: 'PUBLISHED',
    at: Date.parse('2026-12-30T08:32:00Z'),
    pin: validPin,
  };
  assert.equal(hqMonitor.cloudMonitorState(prevRow, preCutoff)?.status, 'PENDING_CLOSE');

  // At or after 16:30 Taipei, yesterday's delivery becomes EXPIRED
  const overdue = hqMonitor.cloudMonitorState({ expired: '2026-12-30' }, atCutoff);
  assert.equal(overdue?.live, false);
  assert.equal(overdue?.status, 'EXPIRED');
  assert.equal(overdue?.label, '今日盤後未交付 · 已過期 2026-12-30');

  // Multi-day gap (>1 day old) remains EXPIRED even in the morning (fail-closed)
  const multiDay = hqMonitor.cloudMonitorState({ expired: '2026-12-29' }, morning);
  assert.equal(multiDay?.live, false);
  assert.equal(multiDay?.status, 'EXPIRED');
  assert.equal(multiDay?.label, '今日盤後未交付 · 已過期 2026-12-29');

  // Empty table (null) stays MISSING even in the morning (fail-closed)
  assert.equal(hqMonitor.cloudMonitorState(null, morning)?.status, 'MISSING');
});

test('Terminal twCloseStatus validates RPC payload and enterHQ includes twclose channel alongside morning, quant, and cloud-tasks', async () => {
  const twStart = src.indexOf('async function twCloseStatus(');
  const twEnd = src.indexOf('function cloudTaskRow(');
  assert.ok(twStart > 0 && twEnd > twStart, 'twCloseStatus helper must exist before cloudTaskRow');

  const quantStart = src.indexOf('function quantSnapshot(');
  const quantEnd = src.indexOf('const flattenHoldingRows =');
  const cloudStart = src.indexOf('function cloudTaskRow(');
  const cloudEnd = src.indexOf('const historyIntegrityBadge =');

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
  win.open = (url) => { openedUrl = url; };

  const storedAt = Date.parse('2026-12-29T08:31:00Z');
  const goodRow = { version: 'AOS_TW_CLOSE_STATUS_V1', day: '2026-12-29', status: 'PUBLISHED', at: storedAt, pin: validPin };
  let rpcResult = { data: goodRow, error: null };
  const supabase = {
    auth: { getSession: async () => ({ data: { session: { user: { id: 'owner' } } } }), onAuthStateChange() {} },
    rpc(name) {
      if (name === 'aos_tw_close_status_v1') return Promise.resolve(rpcResult);
      return { abortSignal: async () => ({ data: [], error: null }) };
    },
  };

  const nowIso = new Date(Date.now() - 1000).toISOString();
  const perfAttr = {
    version: 'v1.0', report_id: u1, nav_as_of: '2026-12-29', generated_at: nowIso,
    ops_metadata: {
      research_only: true, execution_permission: false, mode: 'FULL',
      base_generated_at: nowIso, published_at: nowIso,
      modules: { monte_carlo_research: { state: 'UPDATED', nav_as_of: '2026-12-29', generated_at: nowIso } },
    },
    financial_econometrics: {
      version: '1.6.10', storage: 'SPLIT_V1', report_id: u1, status: 'RESEARCH_ONLY',
      research_only: true, execution_permission: false,
    },
    monte_carlo_research: { research_only: true, execution_permission: false, generated_at: nowIso, status: 'RESEARCH_ONLY' },
  };

  const setup = new Function('supabase', 'window', 'BroadcastChannel', 'perfAttr', `
    const ref = value => ({ value }), computed = fn => ({ get value() { return fn(); } });
    const onMounted = () => {}, onUnmounted = () => {};
    const currentTab = ref('summary'), agentSection = ref('review'), isLoggedIn = ref(true),
      cloudHydrated = ref(true), performanceAttribution = ref(perfAttr), cloudWriteBaseline = { uid: 'owner' };
    const econDisplayReport = ref(null), econDetailBusy = ref(false), econDetailError = ref(false),
      labData = ref(null), loadEconometricsDetail = async () => {},
      mcResearchState = ref({ status: 'RESEARCH_ONLY', at: Date.parse(perfAttr.generated_at) });
    const validEconManifest = m => Boolean(m && m.report_id);
    const authWatchers = [];
    const watch = (sources, fn) => {
      const arr = Array.isArray(sources) ? sources : [sources];
      if (arr.includes(isLoggedIn)) authWatchers.push(fn);
    };
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(quantStart, quantEnd)}
    ${src.slice(twStart, twEnd)}
    ${src.slice(cloudStart, cloudEnd)}
    return {
      twCloseStatus, enterHQ, stopMorning, stopQuantShare, stopCloudTaskShare, stopTwClose, stopWeeklyStatus, stopEngStatus, stopMacroStatus, stopOpsStatus, stopCroStatus, stopShadowStatus,
      triggerLogout: () => { isLoggedIn.value = false; authWatchers.forEach(fn => fn()); },
    };
  `);

  const api = setup(supabase, win, FakeChannel, perfAttr);
  try {
    assert.deepEqual(await api.twCloseStatus(supabase), goodRow);
    rpcResult = { data: { ...goodRow, archive: '78' }, error: null };
    assert.equal(await api.twCloseStatus(supabase), false);
    rpcResult = { data: null, error: { code: 'PGRST202' } };
    assert.equal(await api.twCloseStatus(supabase), false);

    rpcResult = { data: goodRow, error: null };
    api.enterHQ({ preventDefault() {} });
    assert.match(
      openedUrl,
      /^\.\/hq\.html#office-morning-[0-9a-f-]{36}&quant-[0-9a-f-]{36}&cloud-tasks-[0-9a-f-]{36}&twclose-[0-9a-f-]{36}&weekly-[0-9a-f-]{36}&eng-[0-9a-f-]{36}&compass-[0-9a-f-]{36}&ops-[0-9a-f-]{36}&cro-[0-9a-f-]{36}&shadow-[0-9a-f-]{36}$/,
    );
    const twCh = channels.find(c => c.name.startsWith('twclose-'));
    assert.ok(twCh);
    await twCh.onmessage({ data: 'READ' });
    assert.deepEqual(twCh.posted.at(-1)?.row, goodRow);

    api.triggerLogout();
    assert.ok(channels.every(c => c.closed));
  } finally {
    api.stopMorning();
    api.stopQuantShare();
    api.stopCloudTaskShare();
    api.stopTwClose();
    api.stopWeeklyStatus();
    api.stopEngStatus();
    api.stopMacroStatus?.();
    api.stopOpsStatus?.();
    api.stopCroStatus?.();
    api.stopShadowStatus?.();
  }
});
