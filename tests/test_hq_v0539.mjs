import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { parseLaunchHash } from '../assets/hq/launch.mjs';
import * as display from '../assets/hq/display.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const u1 = '11111111-1111-4111-8111-111111111111';
const u2 = '22222222-2222-4222-8222-222222222222';
const u3 = '33333333-3333-4333-8333-333333333333';
const u4 = '44444444-4444-4444-8444-444444444444';
const u5 = '55555555-5555-4555-8555-555555555555';
const u6 = '66666666-6666-4666-8666-666666666666';

const samplePRs = [
  { number: 545, state: 'closed', merged_at: '2026-12-30T00:55:48Z', title: 'feat(hq): 2F ambient movement', updated_at: '2026-12-30T00:55:48Z', body: 'PRIVATE_STRIP', html_url: 'https://evil.example/x' },
  { number: 546, state: 'open', merged_at: null, title: 'feat(hq): connect 1F eng to GitHub CI', updated_at: '2026-12-30T01:05:00Z' },
];
const sampleRuns = [
  { id: 52650088139, name: 'UI Acceptance', status: 'in_progress', conclusion: null, head_branch: 'main', updated_at: '2026-12-30T00:55:54Z', html_url: 'https://evil.example/y' },
  { id: 52645012024, name: 'Validation Gate', status: 'completed', conclusion: 'success', head_branch: 'main', updated_at: '2026-12-30T00:24:47Z' },
  { id: 52645011983, name: 'Repo Architecture Audit', status: 'completed', conclusion: 'success', head_branch: 'main', updated_at: '2026-12-30T00:23:54Z' },
];

test('parseLaunchHash supports 6th eng-<uuid> channel and fails closed on duplicates or >6 segments', () => {
  assert.deepEqual(parseLaunchHash(`#eng-${u6}`), {
    morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: `eng-${u6}`, compass: null, ops: null, cro: null, shadow: null, initialView: 'eng',
  });
  assert.deepEqual(
    parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}`),
    {
      morning: `morning-${u1}`, quant: `quant-${u2}`, cloudTasks: `cloud-tasks-${u3}`,
      twClose: `twclose-${u4}`, weekly: `weekly-${u5}`, eng: `eng-${u6}`, compass: null, ops: null, cro: null, shadow: null, initialView: 'office',
    },
  );
  for (const bad of [
    `#eng-${u6}&eng-${u1}`,
    `#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&twclose-${u4}&weekly-${u5}&eng-${u6}&extra-${u1}`,
    '#eng-not-a-uuid',
  ]) {
    assert.deepEqual(parseLaunchHash(bad), {
      morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null,
    }, bad);
  }
});

test('readEngStatus fetches only the two public uptonke/my-asset GitHub endpoints, strips private/URL fields, and fails closed', async () => {
  const { readEngStatus } = await import('../assets/js/eng-status.mjs');
  const seenUrls = [];
  const fakeFetch = async url => {
    seenUrls.push(url);
    if (url.includes('/pulls?')) return { ok: true, status: 200, json: async () => samplePRs };
    if (url.includes('/actions/runs?')) return { ok: true, status: 200, json: async () => ({ workflow_runs: sampleRuns }) };
    throw new Error('Unexpected URL: ' + url);
  };
  const snap = await readEngStatus(fakeFetch);
  assert.ok(snap);
  assert.equal(snap.version, 'AOS_ENG_STATUS_V1');
  assert.equal(Object.keys(snap).sort().join(), 'prs,runs,sent,version');
  assert.equal(seenUrls.length, 2);
  assert.ok(seenUrls.every(u => u.startsWith('https://api.github.com/repos/uptonke/my-asset/')));
  assert.equal(snap.prs.length, 2);
  assert.equal(snap.prs[0].state, 'merged');
  assert.equal(snap.prs[1].state, 'open');
  assert.equal('body' in snap.prs[0], false);
  assert.equal('html_url' in snap.prs[0], false);
  assert.equal(snap.runs.length, 3);
  assert.equal('html_url' in snap.runs[0], false);

  // Fails closed on HTTP 403 rate limit or network throw
  assert.equal(await readEngStatus(async () => ({ ok: false, status: 403, json: async () => ({}) })), null);
  assert.equal(await readEngStatus(async () => { throw new Error('offline'); }), null);
});

test('engStatusSummary validates strict AOS_ENG_STATUS_V1 allowlist, builds canonical GitHub links, and connectEngStatus clears on null/tamper', async () => {
  const engMod = await import('../assets/hq/eng-status.mjs');
  const now = Date.now();
  const valid = {
    version: 'AOS_ENG_STATUS_V1',
    sent: now - 1000,
    prs: [
      { number: 546, state: 'open', title: 'feat(hq): connect 1F eng', at: now - 2000 },
      { number: 545, state: 'merged', title: 'feat(hq): 2F ambient', at: now - 5000 },
    ],
    runs: [
      { id: 52650088139, name: 'UI Acceptance', status: 'in_progress', conclusion: null, branch: 'main', at: now - 1500 },
      { id: 52645012024, name: 'Validation Gate', status: 'completed', conclusion: 'success', branch: 'main', at: now - 4000 },
      { id: 52645011983, name: 'Repo Architecture Audit', status: 'completed', conclusion: 'failure', branch: 'feat/x', at: now - 6000 },
    ],
  };

  const sum = engMod.engStatusSummary(valid, now);
  assert.ok(sum);
  assert.equal(sum.ciState, 'RUNNING');
  assert.equal(sum.openPrCount, 1);
  assert.equal(sum.prs[0].href, 'https://github.com/uptonke/my-asset/pull/546');
  assert.equal(sum.runs[0].href, 'https://github.com/uptonke/my-asset/actions/runs/52650088139');
  assert.ok(sum.auditRuns.some(r => r.name === 'Validation Gate'));
  assert.ok(sum.auditRuns.some(r => r.name === 'Repo Architecture Audit'));

  // Reject extra/private fields, stale >300s, future sent, bad enums
  for (const bad of [
    null,
    { ...valid, extra: 1 },
    { ...valid, version: 'V2' },
    { ...valid, sent: now + 1 },
    { ...valid, sent: now - 300001 },
    { ...valid, prs: [{ ...valid.prs[0], html_url: 'https://evil.example' }] },
    { ...valid, prs: [{ ...valid.prs[0], number: 0 }] },
    { ...valid, runs: [{ ...valid.runs[0], token: 'secret' }] },
    { ...valid, runs: [{ ...valid.runs[0], status: 'weird' }] },
  ]) {
    assert.equal(engMod.engStatusSummary(bad, now), null);
  }

  // connectEngStatus lifecycle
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
    assert.equal(engMod.connectEngStatus(next => updates.push(next), `eng-${u6}`), true);
    const ch = channels[0];
    assert.deepEqual(ch.posted, ['READ']);
    ch.onmessage({ data: valid });
    assert.equal(updates.at(-1)?.ciState, 'RUNNING');
    ch.onmessage({ data: null });
    assert.equal(updates.at(-1), null);
    assert.equal(ch.closed, true);
  } finally {
    globalThis.window = prevWindow;
    globalThis.BroadcastChannel = prevBC;
  }
});

test('engRoomView, engMemberView, and applyEngPhaseCues project GitHub PR/CI/Audit status to 1F Eng, Kai Wong, and Elle Reed', async () => {
  const { engStatusSummary } = await import('../assets/hq/eng-status.mjs');
  const now = Date.now();
  const running = engStatusSummary({
    version: 'AOS_ENG_STATUS_V1',
    sent: now - 500,
    prs: [{ number: 546, state: 'open', title: 'feat(hq): 1F eng', at: now - 1000 }],
    runs: [
      { id: 101, name: 'Validation Gate', status: 'in_progress', conclusion: null, branch: 'main', at: now - 800 },
      { id: 102, name: 'pages build and deployment', status: 'completed', conclusion: 'success', branch: 'main', at: now - 2000 },
    ],
  }, now);

  const offline = display.engRoomView(null);
  assert.equal(offline.source, 'unknown');
  assert.equal(offline.badge, '');

  const live = display.engRoomView(running);
  assert.equal(live.source, 'live');
  assert.equal(live.tone, 'running');
  assert.equal(live.badge, 'CI 執行中');
  assert.equal(live.prs.length, 1);
  assert.equal(live.runs.length, 2);

  const kai = display.engMemberView(13, running);
  assert.equal(kai?.source, 'live');
  assert.match(kai?.head ?? '', /CI 執行中/);

  const elle = display.engMemberView(11, running);
  assert.equal(elle?.source, 'live');
  assert.match(elle?.head ?? '', /資安與驗證閘門/);

  assert.equal(display.engMemberView(4, running), null);

  // 3D cues highlight Kai (13) and Elle (11) when an audit/gate run is in progress
  const sample = { agents: { 11: { state: 'Idle', department: false }, 13: { state: 'Idle', department: false } } };
  const scene = { people: { 11: { active: false, marker: false, discussion: null, label: '' }, 13: { active: false, marker: false, discussion: null, label: '' } } };
  display.applyEngPhaseCues(sample, scene, running);
  assert.equal(scene.people[13].active, true);
  assert.equal(scene.people[13].marker, true);
  assert.equal(scene.people[11].active, true);
  assert.equal(sample.agents[13].state, 'Idle', 'must not mutate simulated state');
});

test('Terminal enterHQ includes eng channel and startEngStatusChannel responds via readEngStatus', async () => {
  const twStart = src.indexOf('async function twCloseStatus(');
  const cloudStart = src.indexOf('function cloudTaskRow(');
  const quantStart = src.indexOf('function quantSnapshot(');
  const quantEnd = src.indexOf('const flattenHoldingRows =');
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
  win.open = url => { openedUrl = url; };

  const fakeSnap = {
    version: 'AOS_ENG_STATUS_V1',
    sent: Date.now(),
    prs: [{ number: 545, state: 'merged', title: '2F ambient', at: Date.now() - 1000 }],
    runs: [{ id: 101, name: 'Validation Gate', status: 'completed', conclusion: 'success', branch: 'main', at: Date.now() - 1000 }],
  };
  const supabase = {
    auth: { getSession: async () => ({ data: { session: { user: { id: 'owner-1' } } } }), onAuthStateChange() {} },
    rpc() { return Promise.resolve({ data: null, error: null }); },
  };
  const setup = new Function('supabase', 'window', 'BroadcastChannel', 'crypto', 'engStatusModule', 'cloudWriteBaseline', 'isLoggedIn', 'cloudHydrated', `
    const ref = value => ({ value }), computed = fn => ({ get value() { return fn(); } });
    const onMounted = () => {}, onUnmounted = () => {};
    const currentTab = ref('summary'), agentSection = ref('review'), performanceAttribution = ref(null);
    const econDisplayReport = ref(null), econDetailBusy = ref(false), econDetailError = ref(false),
      labData = ref(null), loadEconometricsDetail = async () => {}, mcResearchState = ref(null);
    const validEconManifest = () => false;
    const watch = () => {};
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(quantStart, quantEnd)}
    ${src.slice(twStart, cloudStart)}
    ${src.slice(cloudStart, cloudEnd)}
    return { enterHQ, startEngStatusChannel, stopEngStatus, stopMacroStatus, stopOpsStatus, stopCroStatus, stopShadowStatus, stopWeeklyStatus, stopTwClose, stopMorning, stopCloudTaskShare, stopQuantShare };
  `);
  const api = setup(supabase, win, FakeChannel, crypto, { readEngStatus: async () => fakeSnap }, { uid: 'owner-1' }, { value: true }, { value: true });
  try {
    assert.equal(typeof api.startEngStatusChannel, 'function', 'startEngStatusChannel must exist');
    api.enterHQ({ preventDefault() {} });
    const parsed = parseLaunchHash(openedUrl.split('#')[1]);
    assert.ok(parsed.eng, 'enterHQ must include eng channel');
    const eCh = channels.find(c => c.name === parsed.eng);
    assert.ok(eCh);
    await eCh.onmessage({ data: 'READ' });
    assert.equal(eCh.posted[0]?.version, 'AOS_ENG_STATUS_V1');
  } finally {
    api.stopEngStatus?.();
    api.stopMacroStatus?.();
    api.stopOpsStatus?.();
    api.stopCroStatus?.();
    api.stopShadowStatus?.();
    api.stopWeeklyStatus?.();
    api.stopTwClose?.();
    api.stopMorning?.();
    api.stopCloudTaskShare?.();
    api.stopQuantShare?.();
  }
});
