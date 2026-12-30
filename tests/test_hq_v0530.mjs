import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const u1 = '11111111-1111-4111-8111-111111111111';
const u2 = '22222222-2222-4222-8222-222222222222';
const u3 = '33333333-3333-4333-8333-333333333333';

test('parseLaunchHash parses single and compound HQ channel hashes and fails closed on duplicates or invalid tokens', async () => {
  const { parseLaunchHash } = await import('../assets/hq/launch.mjs');
  assert.deepEqual(parseLaunchHash(''), { morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null });
  assert.deepEqual(parseLaunchHash('#office-morning-' + u1), {
    morning: 'morning-' + u1, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'office',
  });
  assert.deepEqual(parseLaunchHash('#morning-' + u1), {
    morning: 'morning-' + u1, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'macro',
  });
  assert.deepEqual(parseLaunchHash('#quant-' + u2), {
    morning: null, quant: 'quant-' + u2, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'quant',
  });
  assert.deepEqual(parseLaunchHash('#cloud-tasks-' + u3), {
    morning: null, quant: null, cloudTasks: 'cloud-tasks-' + u3, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'tasks',
  });
  assert.deepEqual(parseLaunchHash(`#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}`), {
    morning: 'morning-' + u1, quant: 'quant-' + u2, cloudTasks: 'cloud-tasks-' + u3, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'office',
  });
  assert.deepEqual(parseLaunchHash(`#office-morning-${u1}&cloud-tasks-${u3}`), {
    morning: 'morning-' + u1, quant: null, cloudTasks: 'cloud-tasks-' + u3, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: 'office',
  });

  // Fail closed on duplicates, malformed UUIDs, unknown tokens, or >6 segments
  for (const bad of [
    `#quant-${u1}&quant-${u2}`,
    `#morning-${u1}&office-morning-${u2}`,
    `#office-morning-${u1}&evil=1`,
    `#office-morning-not-a-uuid`,
    `#office-morning-${u1}&quant-${u2}&cloud-tasks-${u3}&extra-${u1}`,
  ]) {
    assert.deepEqual(parseLaunchHash(bad), { morning: null, quant: null, cloudTasks: null, twClose: null, weekly: null, eng: null, compass: null, ops: null, cro: null, shadow: null, initialView: null }, bad);
  }
});

test('Terminal enterHQ starts morning, quant, and cloud-tasks channels together in one compound hash and keeps cloud-tasks sharing alive across tab switches while clearing plaintext report', () => {
  const quantStart = src.indexOf('function quantSnapshot(');
  const quantEnd = src.indexOf('const flattenHoldingRows =');
  const cloudStart = src.indexOf('function cloudTaskRow(');
  const cloudEnd = src.indexOf('const historyIntegrityBadge =');
  assert.ok(quantStart > 0 && quantEnd > quantStart && cloudStart > quantEnd && cloudEnd > cloudStart);

  let openedUrl = null;
  const tabWatchers = [];
  const authWatchers = [];
  const channels = [];
  class FakeChannel {
    constructor(name) {
      this.name = name;
      this.closed = false;
      this.posted = [];
      channels.push(this);
    }
    postMessage(msg) { this.posted.push(msg); }
    close() { this.closed = true; }
  }
  const win = new EventTarget();
  win.BroadcastChannel = FakeChannel;
  win.crypto = crypto;
  win.location = { hash: '', pathname: '/index.html', search: '', href: 'https://example.test/index.html', origin: 'https://example.test' };
  win.history = { state: null, replaceState() {} };
  win.open = (url) => { openedUrl = url; };

  const nowIso = new Date(Date.now() - 1000).toISOString();
  const perfAttr = {
    version: 'v1.0',
    report_id: u1,
    nav_as_of: '2026-12-29',
    generated_at: nowIso,
    ops_metadata: {
      research_only: true,
      execution_permission: false,
      mode: 'FULL',
      base_generated_at: nowIso,
      published_at: nowIso,
      modules: {
        monte_carlo_research: { state: 'UPDATED', nav_as_of: '2026-12-29', generated_at: nowIso },
      },
    },
    financial_econometrics: {
      version: '1.6.10', storage: 'SPLIT_V1', report_id: u1, status: 'RESEARCH_ONLY',
      research_only: true, execution_permission: false,
    },
    monte_carlo_research: {
      research_only: true, execution_permission: false, generated_at: nowIso, status: 'RESEARCH_ONLY',
    },
  };
  const supabase = {
    auth: { getSession: async () => ({ data: { session: { user: { id: 'owner' } } } }), onAuthStateChange() {} },
    rpc: () => ({ abortSignal: async () => ({ data: [], error: null }) }),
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
    const watch = (sources, fn) => {
      const arr = Array.isArray(sources) ? sources : [sources];
      if (arr.includes(currentTab)) tabWatchers.push(fn);
      if (arr.includes(isLoggedIn)) authWatchers.push(fn);
    };
    const tabWatchers = [], authWatchers = [];
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(quantStart, quantEnd)}
    ${src.slice(cloudStart, cloudEnd)}
    return {
      enterHQ, stopMorning, stopQuantShare, stopCloudTaskShare,
      cloudTaskReport, cloudTaskSharing, quantSharing, morningOpen, performanceAttribution,
      triggerTabSwitch: () => tabWatchers.forEach(fn => fn()),
      triggerLogout: () => { isLoggedIn.value = false; authWatchers.forEach(fn => fn()); },
    };
  `);

  const api = setup(supabase, win, FakeChannel, perfAttr);
  try {
    api.enterHQ({ preventDefault() {} });
    assert.ok(openedUrl, 'enterHQ must open HQ window');
    assert.match(
      openedUrl,
      /^\.\/hq\.html#office-morning-[0-9a-f-]{36}&quant-[0-9a-f-]{36}&cloud-tasks-[0-9a-f-]{36}$/,
    );
    assert.equal(api.morningOpen.value, true);
    assert.equal(api.quantSharing.value, true);
    assert.equal(api.cloudTaskSharing.value, true);

    // Switching tabs clears open plaintext report but keeps HQ sharing alive
    api.cloudTaskReport.value = { request_id: u1, body: 'PRIVATE' };
    api.triggerTabSwitch();
    assert.equal(api.cloudTaskReport.value, null);
    assert.equal(api.cloudTaskSharing.value, true);

    // When quant report is missing, enterHQ still connects morning + cloud-tasks gracefully
    api.performanceAttribution.value = null;
    api.enterHQ({ preventDefault() {} });
    assert.match(
      openedUrl,
      /^\.\/hq\.html#office-morning-[0-9a-f-]{36}&cloud-tasks-[0-9a-f-]{36}$/,
    );

    // Logging out stops all channels immediately
    api.triggerLogout();
    assert.equal(api.morningOpen.value, false);
    assert.equal(api.quantSharing.value, false);
    assert.equal(api.cloudTaskSharing.value, false);
    assert.ok(channels.every(c => c.closed));
  } finally {
    api.stopMorning();
    api.stopQuantShare();
    api.stopCloudTaskShare();
  }
});
