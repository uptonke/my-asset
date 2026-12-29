import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as canonicalReview from '../aos/cloud_review.mjs';
import { cloudReviewView, cloudTasksView, riskView } from '../assets/hq/display.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const req1 = '11111111-1111-4111-8111-111111111111';
const req2 = '22222222-2222-4222-8222-222222222222';
const req3 = '33333333-3333-4333-8333-333333333333';
const day = '2026-12-29';
const rawReport = '個人持倉研究報告\n合成測試\n';
const rawReportSha = createHash('sha256').update(rawReport, 'utf8').digest('hex');

const deliveredHoldings = {
  request_id: req1,
  kind: 'HOLDINGS',
  day,
  queued_at: '2026-12-29T01:00:00Z',
  started_at: '2026-12-29T01:00:10Z',
  finished_at: '2026-12-29T01:01:00Z',
  status: 'DELIVERED',
  risk_status: 'ALERT',
};
const partialDaily = {
  request_id: req2,
  kind: 'DAILY',
  day,
  queued_at: '2026-12-29T02:00:00Z',
  started_at: '2026-12-29T02:00:10Z',
  finished_at: '2026-12-29T02:01:00Z',
  status: 'PARTIAL',
  risk_status: 'UNVERIFIED',
};
const queuedClose = {
  request_id: req3,
  kind: 'TW_CLOSE',
  day,
  queued_at: '2026-12-29T03:00:00Z',
  started_at: null,
  finished_at: null,
  status: 'QUEUED',
  risk_status: null,
};

test('HQ display views produce validated fragment-only Terminal jump links for delivered reports and risk alert settings', () => {
  const now = Date.parse('2026-12-29T04:00:00Z');
  const tasks = { sent: now, tasks: [deliveredHoldings, partialDaily, queuedClose] };
  const reviews = {
    sent: now,
    reviews: [
      { task_id: req1, state: 'AWAITING_REVIEW' },
      { task_id: req2, state: 'APPROVED' },
    ],
  };

  // riskView (cloud origin): keeps plain ./index.html href AND exposes reportHref + alertsHref
  const risk = riskView(null, 'https://evil.example/?x=1', tasks);
  assert.equal(risk.href, './index.html');
  assert.equal(risk.reportHref, `./index.html#cloud-task-${req1}`);
  assert.equal(risk.alertsHref, './index.html#cloud-alerts-HOLDINGS');

  // riskView (local or unknown): no cloud jump links
  const riskUnknown = riskView(null, './index.html', null);
  assert.equal(riskUnknown.reportHref, null);
  assert.equal(riskUnknown.alertsHref, null);

  // cloudTasksView: reportHref only on delivered rows, null on QUEUED
  const taskView = cloudTasksView(tasks, 'https://evil.example/?x=1', reviews);
  assert.equal(taskView.href, './index.html');
  assert.equal(taskView.items[0].reportHref, `./index.html#cloud-task-${req1}`);
  assert.equal(taskView.items[1].reportHref, `./index.html#cloud-task-${req2}`);
  assert.equal(taskView.items[2].reportHref, null);

  // cloudReviewView: reportHref on each matched delivered item
  const revView = cloudReviewView(tasks, 'https://evil.example/?x=1' ? reviews : null, 'https://evil.example/?x=1');
  assert.equal(revView.href, './index.html');
  assert.equal(revView.items[0].reportHref, `./index.html#cloud-task-${req1}`);
  assert.equal(revView.items[1].reportHref, `./index.html#cloud-task-${req2}`);
});

test('Terminal parseCloudJumpHash and deep-jump consume #cloud-task-<uuid> and #cloud-alerts-<kind> once after login and strip hash', async () => {
  const sliceStart = src.indexOf('function cloudTaskRow(');
  const sliceEnd = src.indexOf('async function morningStatus(');
  assert.ok(sliceStart > 0 && sliceEnd > sliceStart);

  function buildHarness(initialHash) {
    const rpcCalls = [];
    const replaced = [];
    const loginWatchers = [];
    const tabWatchers = [];
    const kindWatchers = [];
    let loggedInVal = false;
    let hydratedVal = false;

    const win = new EventTarget();
    win.location = { hash: initialHash, pathname: '/index.html', search: '' };
    win.history = { state: null, replaceState(_s, _t, url) { replaced.push(url); win.location.hash = ''; } };

    const supabase = {
      auth: {
        getSession: async () => ({ data: { session: loggedInVal ? { user: { id: 'owner' } } : null } }),
        onAuthStateChange() {},
      },
      rpc(name, args) {
        rpcCalls.push([name, args]);
        if (name === 'aos_task_read_v1' && args?.request_id) {
          return {
            abortSignal: async () => ({
              data: {
                request_id: args.request_id, kind: 'HOLDINGS', day,
                queued_at: '2026-12-29T01:00:00Z', started_at: '2026-12-29T01:00:10Z',
                finished_at: '2026-12-29T01:01:00Z', status: 'DELIVERED', report: rawReport,
              },
              error: null,
            }),
          };
        }
        if (name === 'aos_task_review_v1') {
          return {
            abortSignal: async () => ({
              data: {
                schema_version: 'AOS_RESEARCH_REVIEW_V1',
                task_id: args.task_id,
                scope: 'RESEARCH_ONLY',
                state: 'AWAITING_REVIEW',
                report_sha256: rawReportSha,
              },
              error: null,
            }),
          };
        }
        if (name === 'aos_task_alerts_v1') {
          return {
            abortSignal: async () => ({
              data: { revision: req2, limits: { max_single_pct: 20 }, bands: false },
              error: null,
            }),
          };
        }
        return { abortSignal: async () => ({ data: [], error: null }) };
      },
    };

    const setup = new Function('supabase', 'window', 'cloudReviewModule', 'loginWatchers', 'tabWatchers', 'kindWatchers', `
      const ref = value => ({ value }), onMounted = fn => fn(), onUnmounted = () => {};
      const currentTab = ref('summary'), agentSection = ref('overview'), isLoggedIn = ref(false),
        cloudHydrated = ref(false), performanceAttribution = ref(null), cloudWriteBaseline = { uid: 'owner' };
      const watch = (sources, fn) => {
        const arr = Array.isArray(sources) ? sources : [sources];
        if (arr.includes(cloudTaskKind)) kindWatchers.push(fn);
        else if (arr.includes(currentTab)) tabWatchers.push(fn);
        else if (arr.includes(isLoggedIn)) loginWatchers.push(fn);
      };
      ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
      ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
      ${src.slice(sliceStart, sliceEnd)}
      return {
        parseCloudJumpHash, currentTab, agentSection, cloudTaskKind,
        cloudTaskReport, cloudReviewState, alertForm, isLoggedIn, cloudHydrated,
      };
    `);

    const api = setup(supabase, win, canonicalReview, loginWatchers, tabWatchers, kindWatchers);
    return {
      api, rpcCalls, replaced,
      async login() {
        loggedInVal = true;
        hydratedVal = true;
        api.isLoggedIn.value = true;
        api.cloudHydrated.value = true;
        for (const fn of loginWatchers) await fn();
      },
    };
  }

  // 1. Report jump (#cloud-task-<uuid4>)
  const h1 = buildHarness(`#cloud-task-${req1}`);
  assert.deepEqual(h1.api.parseCloudJumpHash(`#cloud-task-${req1}`), { type: 'report', requestId: req1 });
  assert.deepEqual(h1.api.parseCloudJumpHash('#cloud-alerts-HOLDINGS'), { type: 'alerts', kind: 'HOLDINGS' });
  assert.deepEqual(h1.api.parseCloudJumpHash('#cloud-alerts-DAILY'), { type: 'alerts', kind: 'DAILY' });
  for (const bad of ['', '#cloud-task-bad', '#cloud-alerts-TW_CLOSE', '#cloud-task-' + req1 + '&x=1', '#evil']) {
    assert.equal(h1.api.parseCloudJumpHash(bad), null, bad);
  }
  assert.deepEqual(h1.replaced, ['/index.html'], 'hash must be stripped immediately on load');
  assert.equal(h1.rpcCalls.length, 0, 'must not call RPC before login');

  await h1.login();
  assert.equal(h1.api.currentTab.value, 'agent');
  assert.equal(h1.api.agentSection.value, 'review');
  assert.equal(h1.api.cloudTaskReport.value?.request_id, req1);
  assert.equal(h1.api.cloudTaskReport.value?.body, rawReport);
  assert.deepEqual(h1.api.cloudReviewState.value, { task_id: req1, state: 'AWAITING_REVIEW' });

  // 2. Risk alerts jump (#cloud-alerts-DAILY)
  const h2 = buildHarness('#cloud-alerts-DAILY');
  assert.deepEqual(h2.replaced, ['/index.html']);
  await h2.login();
  assert.equal(h2.api.currentTab.value, 'agent');
  assert.equal(h2.api.agentSection.value, 'review');
  assert.equal(h2.api.cloudTaskKind.value, 'DAILY');
  assert.deepEqual(h2.api.alertForm.value, { revision: req2, limits: { max_single_pct: 20 }, bands: false });
  assert.deepEqual(h2.rpcCalls[0], ['aos_task_alerts_v1', { kind: 'DAILY' }]);
});
