import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { quantSummary } from '../assets/hq/quant.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const project = new Function(src.slice(src.indexOf('function quantSnapshot('), src.indexOf('const quantSharing =')) + 'return quantSnapshot;')();
const now = Date.parse('2026-12-25T05:00:00Z');
const at = '2026-12-25T04:00:00+00:00';
const flags = { research_only: true, execution_permission: false };
const done = { ...flags, status: 'RESEARCH_ONLY' };
const detail = {
  ...done, version: '1.5.20',
  panel_factor_research: { ...flags, fama_macbeth: { status: 'RESEARCH_ONLY' } },
  diagnostics: { ...done, series: [{ series: 'recorded_dietz_simple_return', kind: 'portfolio',
    dependence: { status: 'RESEARCH_ONLY', positive_autocorrelation_lags: [1], negative_autocorrelation_lags: [] } }] },
};
const report = {
  version: 'v1.0', generated_at: at, report_id: 'private', nav_as_of: '2026-12-24',
  financial_econometrics: { ...done, report_id: 'private', version: detail.version },
  ops_metadata: { ...flags, published_at: at, base_generated_at: at, modules: {
    monte_carlo_research: { state: 'UPDATED', generated_at: at, nav_as_of: '2026-12-24' },
  } },
  monte_carlo_research: { ...done, status: 'PARTIAL_RESEARCH', reason: 'private' },
};

test('Terminal sends only model status and times from matching research reports', () => {
  const item = project(report, detail, now, { gmm: { status: 'OK' }, global_alignment: { status: 'CHECK' } });
  assert.deepEqual(item, { version: 'AOS_QUANT_STATUS_V1', sent: now, econ: Date.parse(at),
    gmm: 'OK', alignment: 'CHECK', factor: 'RESEARCH_ONLY', acf: 'FLAG', mc: 'PARTIAL_RESEARCH', mcAt: Date.parse(at) });
  const lines = quantSummary(item, now).join(' ');
  assert.match(lines, /12:00/);
  assert.match(lines, /GMM.*定價檢定/);
  assert.match(lines, /台幣報酬待查/);
  assert.match(lines, /ACF.*待查/);
  assert.match(lines, /Monte Carlo.*部分/);
  assert.doesNotMatch(lines, /private/);
  for (const change of [{ report_id: 'other' }, { generated_at: 'future' },
    { ops_metadata: { ...report.ops_metadata, execution_permission: true } },
    { monte_carlo_research: { ...done, research_only: false } }])
    assert.equal(project({ ...report, ...change }, detail, now), null);
  for (const change of [{ version: 'V2' }, { sent: now + 1 }, { sent: now - 15001 },
    { econ: now + 1 }, { mc: 'APPROVED' }, { id: 'private' }, { factor: '<html>' }])
    assert.equal(quantSummary({ ...item, ...change }, now), null);
});

test('unloaded detail, missing MC and old reports cannot be reported as fresh successes', () => {
  const row = structuredClone(report);
  delete row.monte_carlo_research;
  row.ops_metadata.modules.monte_carlo_research.state = 'STALE_NOT_ACTIVE';
  const item = project(row, null, now);
  assert.equal(item.acf, 'UNKNOWN');
  assert.equal(item.factor, 'UNKNOWN');
  assert.equal(item.mc, 'STALE');
  assert.match(quantSummary(item, now).join(' '), /Monte Carlo.*過期/);
  assert.equal(item.mcAt, null);
  assert.match(quantSummary(item, now).join(' '), /明細.*未載入/);
  assert.equal(quantSummary({ ...item, sent: now + 7 * 86400000 }, now + 7 * 86400000), null);
  const retained = structuredClone(report);
  retained.ops_metadata.modules.monte_carlo_research.state = 'RETAINED_SAME_BASE';
  retained.ops_metadata.modules.monte_carlo_research.generated_at = '2026-12-14T04:00:00Z';
  assert.match(quantSummary(project(retained, detail, now), now).join(' '), /Monte Carlo.*過期/);
  retained.ops_metadata.modules.monte_carlo_research.state = 'STALE_NOT_ACTIVE';
  assert.equal(project(retained, detail, now), null);
  assert.equal(project(report, { ...detail, version: 'old' }, now), null);
});

test('a live connection can show one fresh report without reviving the expired module', () => {
  const item = project(report, detail, now);
  const expired = now - 7 * 86400000 - 1;
  const lines = quantSummary({ ...item, econ: expired }, now);
  assert.match(lines[0], /LIVE/);
  assert.match(lines.join(' '), /ECON.*過期.*Monte Carlo.*部分完成/);
  assert.doesNotMatch(lines.join(' '), /GMM|ACF|Fama/);
  assert.equal(quantSummary({ ...item, econ: expired, mcAt: expired }, now), null);
});

test('manual sharing binds a fresh channel to one authenticated Terminal session', { timeout: 3000 }, async t => {
  const host = new EventTarget();
  let target;
  Object.assign(host, { crypto, BroadcastChannel, open: (...args) => { target = args; } });
  const state = { uid: 'owner' };
  const parent = structuredClone(report);
  Object.assign(parent.financial_econometrics, { storage: 'SPLIT_V1', detail_format: 'CHUNKED_JSON_V1',
    detail_sha256: 'a'.repeat(64), detail_bytes: 500, part_count: 1 });
  t.mock.method(Date, 'now', () => now);
  let requests = 0, resolve;
  const response = new Promise(done => { resolve = done; });
  const supabase = {
    auth: { getSession: async () => ({ data: { session: { user: { id: state.uid } } } }) },
    rpc(name, args) {
      assert.equal(name, 'get_econometrics_detail_v132');
      assert.equal(args.p_report_id, parent.report_id);
      requests++;
      return { abortSignal: () => response };
    },
  };
  const setup = new Function('window', 'cloudWriteBaseline', 'parent', 'supabase', `
    const ref = value => ({ value }), watch = () => {}, onUnmounted = () => {};
    const performanceAttribution = ref(parent), isLoggedIn = ref(true), cloudHydrated = ref(true);
    const computed = fn => ({ get value() { return fn(); } });
    const croBounded = fn => fn(), CroError = Error;
    ${src.slice(src.indexOf('const econDetail = ref('), src.indexOf('const labView = computed('))}
    ${src.slice(src.indexOf('async function loadEconometricsDetail('), src.indexOf('const econResearchDashboard='))}
    ${src.slice(src.indexOf('function quantSnapshot('), src.indexOf('const flattenHoldingRows ='))}
    return { shareQuant, stopQuantShare, quantSharing };
  `);
  const session = setup(host, state, parent, supabase);
  t.after(session.stopQuantShare);
  assert.equal(target, undefined);
  session.shareQuant();
  assert.match(target[0], /^\.\/hq\.html#quant-[a-f0-9-]{36}$/);
  assert.deepEqual(target.slice(1), ['_blank', 'noopener,noreferrer']);
  const channel = new BroadcastChannel(target[0].split('#')[1]);
  t.after(() => channel.close());
  const read = () => new Promise(resolve => {
    channel.onmessage = event => resolve(event.data);
    channel.postMessage('READ');
  });
  assert.equal(requests, 0);
  assert.match(quantSummary(await read(), now).join(' '), /載入中/);
  await read();
  assert.equal(requests, 1);
  resolve({ data: detail });
  await new Promise(done => setImmediate(done));
  assert.deepEqual(await read(), project(report, detail, now));
  assert.equal(requests, 1);
  state.uid = 'another';
  assert.equal(await read(), null);
  assert.equal(session.quantSharing.value, false);
});

test('HQ distinguishes unavailable, failed and uncomputed results without reporting stale success', () => {
  const row = structuredClone(report);
  delete row.monte_carlo_research;
  row.ops_metadata.modules = {};
  row.ops_metadata.mode = 'BASE';
  const failure = project(row, null, now, null, 'FAILED');
  const summary = quantSummary(failure, now).join(' ');
  assert.match(summary, /載入失敗/);
  assert.match(summary, /Monte Carlo.*尚未計算/);
  assert.doesNotMatch(summary, /已有研究結果|未標記/);
  assert.equal(quantSummary({ ...failure, acf: 'CLEAR' }, now), null);
  const stale = now + 8 * 86400000;
  const expired = quantSummary({ ...failure, sent: stale }, stale, true);
  assert.match(expired.join(' '), /過期/);
  assert.doesNotMatch(expired.join(' '), /LIVE|GMM|ACF/);
});

test('HQ separates last successful MC from the current blocked attempt', () => {
  const row = structuredClone(report);
  row.monte_carlo_research.status = 'BLOCKED';
  row.ops_metadata.mc_last_success_at = '2026-12-18T03:00:00Z';
  const item = project(row, detail, now);
  assert.match(quantSummary(item, now).at(-1), /受阻.*上次成功.*12\/18.*11:00/);
  assert.equal(quantSummary({ ...item, mcLastSuccess: now + 1 }, now), null);
  assert.equal(quantSummary({ ...item, mc: 'RESEARCH_ONLY' }, now), null);
});

test('weekly private brief shares only a validated delivery state', () => {
  for (const [status, label] of [['DELIVERED', '已交付'], ['PARTIAL', '部分交付'], ['BLOCKED', '受阻']]) {
    const brief = { ...flags, version: 'AOS_WEEKLY_BRIEF_V1', status, body: 'secret', nav_as_of: report.nav_as_of };
    const item = project({ ...report, aos_weekly_brief: brief }, detail, now);
    assert.equal(item.weeklyBrief, status);
    assert.ok(!JSON.stringify(item).includes('secret'));
    assert.ok(quantSummary(item, now).includes('研究週報 · ' + label));
    assert.equal(quantSummary({ ...item, weeklyBrief: 'secret' }, now), null);
    assert.equal(quantSummary({ ...item, body: 'secret' }, now), null);
    brief.nav_as_of = '2026-12-17';
    assert.equal(project({ ...report, aos_weekly_brief: brief }, detail, now).weeklyBrief, undefined);
  }
});

test('weekly alerts expose only a closed status and expire with the brief', () => {
  const brief = { ...flags, version: 'AOS_WEEKLY_BRIEF_V1', status: 'PARTIAL', body: 'secret',
    nav_as_of: report.nav_as_of, alerts: { status: 'ALERT_UNVERIFIED', evidence: 'private ticker' } };
  const item = project({ ...report, aos_weekly_brief: brief }, detail, now);
  assert.equal(item.weeklyAlert, 'ALERT_UNVERIFIED');
  assert.doesNotMatch(JSON.stringify(item), /secret|private/);
  assert.match(quantSummary(item, now).join(' '), /有提醒.*部分未核對/);
  assert.equal(quantSummary({ ...item, weeklyAlert: 'private' }, now), null);
  assert.equal(quantSummary({ ...item, evidence: 'private' }, now), null);
  const { weeklyBrief, ...orphan } = item;
  assert.equal(quantSummary(orphan, now), null);
  const later = now + 8 * 86400000;
  const expired = project({ ...report, aos_weekly_brief: brief }, detail, later);
  assert.equal(expired.weeklyAlert, undefined);
  assert.doesNotMatch(quantSummary(expired, later, true).join(' '), /有提醒/);
});
