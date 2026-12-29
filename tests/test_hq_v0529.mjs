import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as canonicalReview from '../aos/cloud_review.mjs';
import * as hqCloudTasks from '../assets/hq/cloud-tasks.mjs';
import * as hqDisplay from '../assets/hq/display.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const req1 = '11111111-1111-4111-8111-111111111111';
const req2 = '22222222-2222-4222-8222-222222222222';
const req3 = '33333333-3333-4333-8333-333333333333';
const revOther = '99999999-9999-4999-8999-999999999999';
const day = '2026-12-29';
const rawReport = '個人持倉研究報告\n合成測試  保留空白\n尾行\n';
const rawReportSha = createHash('sha256').update(rawReport, 'utf8').digest('hex');

const summaryRow = {
  request_id: req1,
  kind: 'HOLDINGS',
  day,
  queued_at: '2026-12-29T01:00:00Z',
  started_at: '2026-12-29T01:00:10Z',
  finished_at: '2026-12-29T01:01:00Z',
  status: 'DELIVERED',
  risk_status: 'NORMAL',
};
const partialDailyRow = {
  request_id: req2,
  kind: 'DAILY',
  day,
  queued_at: '2026-12-29T02:00:00Z',
  started_at: '2026-12-29T02:00:10Z',
  finished_at: '2026-12-29T02:01:00Z',
  status: 'PARTIAL',
  risk_status: 'UNVERIFIED',
};
const queuedRow = {
  request_id: req3,
  kind: 'TW_CLOSE',
  day,
  queued_at: '2026-12-29T03:00:00Z',
  started_at: null,
  finished_at: null,
  status: 'QUEUED',
  risk_status: null,
};
const fullRow = {
  request_id: req1,
  kind: 'HOLDINGS',
  day,
  queued_at: '2026-12-29T01:00:00Z',
  started_at: '2026-12-29T01:00:10Z',
  finished_at: '2026-12-29T01:01:00Z',
  status: 'DELIVERED',
  report: rawReport,
};
const awaitingEnvelope = {
  schema_version: 'AOS_RESEARCH_REVIEW_V1',
  task_id: req1,
  scope: 'RESEARCH_ONLY',
  state: 'AWAITING_REVIEW',
  report_sha256: rawReportSha,
};

test('browser copy assets/js/aos-cloud-review.mjs is byte-for-byte identical to aos/cloud_review.mjs', () => {
  assert.deepEqual(
    readFileSync('assets/js/aos-cloud-review.mjs'),
    readFileSync('aos/cloud_review.mjs'),
  );
});

test('HQ cloudReviewsSummary validates strict 2-key AOS_CLOUD_REVIEWS_V1 and rejects private fields, unmatched or non-delivered tasks', () => {
  assert.equal(typeof hqCloudTasks.cloudReviewsSummary, 'function', 'cloudReviewsSummary must be exported');
  const now = Date.parse('2026-12-29T04:00:00Z');
  const tasks = { sent: now - 500, tasks: [summaryRow, partialDailyRow, queuedRow] };

  const valid = {
    version: 'AOS_CLOUD_REVIEWS_V1',
    sent: now - 200,
    reviews: [
      { task_id: req1, state: 'AWAITING_REVIEW' },
      { task_id: req2, state: 'RETURNED' },
    ],
  };
  const parsed = hqCloudTasks.cloudReviewsSummary(valid, tasks, now);
  assert.deepEqual(parsed, {
    sent: now - 200,
    reviews: [
      { task_id: req1, state: 'AWAITING_REVIEW' },
      { task_id: req2, state: 'RETURNED' },
    ],
  });

  const empty = hqCloudTasks.cloudReviewsSummary({ version: 'AOS_CLOUD_REVIEWS_V1', sent: now, reviews: [] }, tasks, now);
  assert.deepEqual(empty, { sent: now, reviews: [] });

  for (const bad of [
    null,
    { ...valid, version: 'AOS_CLOUD_TASKS_V1' },
    { ...valid, sent: now + 1 },
    { ...valid, sent: now - 15001 },
    { ...valid, extra: true },
    { ...valid, reviews: [{ task_id: req1, state: 'APPROVED', reason: null }] },
    { ...valid, reviews: [{ task_id: req1, state: 'RETURNED', reason: 'CHECK_SOURCE' }] },
    { ...valid, reviews: [{ task_id: req1, state: 'APPROVED', report_sha256: rawReportSha }] },
    { ...valid, reviews: [{ task_id: req1, state: 'APPROVED', review_id: revOther }] },
    { ...valid, reviews: [{ task_id: req1, state: 'APPROVED', report: 'PRIVATE' }] },
    { ...valid, reviews: [{ task_id: req1, state: 'APPROVED', owner_uid: 'secret' }] },
    { ...valid, reviews: [{ task_id: req3, state: 'AWAITING_REVIEW' }] }, // QUEUED is not delivered
    { ...valid, reviews: [{ task_id: revOther, state: 'APPROVED' }] }, // not in current tasks
    { ...valid, reviews: [{ task_id: req1, state: 'STALE' }] },
    { ...valid, reviews: [{ task_id: req1, state: 'EXPIRED' }] },
    { ...valid, reviews: [{ task_id: req1, state: 'CONFLICT' }] },
    { ...valid, reviews: [{ task_id: req1, state: 'UNAVAILABLE' }] },
    { ...valid, reviews: [{ task_id: req1, state: 'APPROVED' }, { task_id: req1, state: 'APPROVED' }] },
  ]) {
    assert.equal(hqCloudTasks.cloudReviewsSummary(bad, tasks, now), null);
  }
  assert.equal(hqCloudTasks.cloudReviewsSummary(valid, null, now), null);
});

test('HQ cloudTasksView and cloudReviewView project read-only review badges, enforce plain ./index.html, and clear on disconnect', () => {
  assert.equal(typeof hqDisplay.cloudReviewView, 'function', 'cloudReviewView must be exported');
  const now = Date.parse('2026-12-29T04:00:00Z');
  const tasks = { sent: now, tasks: [summaryRow, partialDailyRow, queuedRow] };
  const reviews = {
    sent: now,
    reviews: [
      { task_id: req1, state: 'AWAITING_REVIEW' },
      { task_id: req2, state: 'RETURNED' },
    ],
  };

  const taskView = hqDisplay.cloudTasksView(tasks, 'https://evil.example/?x=1', reviews);
  assert.equal(taskView.href, './index.html');
  assert.equal(taskView.items[0].reviewState, 'AWAITING_REVIEW');
  assert.equal(taskView.items[0].reviewTone, 'awaiting');
  assert.match(taskView.items[0].reviewLabel, /待審閱/);
  assert.equal(taskView.items[1].reviewState, 'RETURNED');
  assert.equal(taskView.items[1].reviewTone, 'returned');
  assert.match(taskView.items[1].reviewLabel, /已退回/);
  assert.equal(taskView.items[2].reviewState, null);
  assert.equal(taskView.items[2].reviewLabel, null);

  const reviewView = hqDisplay.cloudReviewView(tasks, reviews, 'https://evil.example/?x=1');
  assert.equal(reviewView.source, 'live');
  assert.equal(reviewView.href, './index.html');
  assert.deepEqual(reviewView.counts, { awaiting: 1, approved: 0, returned: 1 });
  assert.equal(reviewView.items.length, 2);
  assert.equal(reviewView.items[1].partial, true);
  assert.match(reviewView.scope, /唯讀|私人終端機/);
  assert.doesNotMatch(JSON.stringify(reviewView), /CHECK_SOURCE|CHECK_METHOD|report_sha256/);

  const unknown = hqDisplay.cloudReviewView(null, null, './index.html');
  assert.equal(unknown.source, 'unknown');
  assert.deepEqual(unknown.items, []);
  assert.deepEqual(unknown.counts, { awaiting: 0, approved: 0, returned: 0 });
});

test('Terminal cloud review flow enforces raw SHA-256 prepareReview, closed reasons, confirmation, timeout pending recovery, separate broadcast, and logout clear', async () => {
  const sliceStart = src.indexOf('function cloudTaskRow(');
  const sliceEnd = src.indexOf('async function morningStatus(');
  assert.ok(sliceStart > 0 && sliceEnd > sliceStart);

  let authChange;
  const session = { user: { id: 'owner' } };
  const rpcCalls = [];
  let reviewHandler = () => ({ data: awaitingEnvelope, error: null });

  const supabase = {
    auth: {
      getSession: async () => ({ data: { session } }),
      onAuthStateChange(fn) { authChange = fn; },
    },
    rpc(name, args) {
      rpcCalls.push([name, args]);
      if (name === 'aos_task_read_v1' && args?.request_id) {
        return { abortSignal: async () => ({ data: { ...fullRow, request_id: args.request_id }, error: null }) };
      }
      if (name === 'aos_task_read_v1') {
        return { abortSignal: async () => ({ data: [summaryRow], error: null }) };
      }
      if (name === 'aos_task_review_v1') {
        return { abortSignal: async () => reviewHandler(args) };
      }
      return { abortSignal: async () => ({ data: null, error: { code: 'PGRST202' } }) };
    },
  };

  const setup = new Function('supabase', 'window', 'cloudReviewModule', `
    const ref = value => ({ value }), onMounted = fn => fn(), watch = () => {}, onUnmounted = () => {};
    const currentTab = ref('agent'), agentSection = ref('review'), isLoggedIn = ref(true),
      cloudHydrated = ref(true), performanceAttribution = ref(null), cloudWriteBaseline = { uid: 'owner' };
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(sliceStart, sliceEnd)}
    return {
      cloudTaskRows, cloudTaskReport, cloudTaskSnapshot,
      cloudReviewState, cloudReviewReason, cloudReviewBusy, cloudReviewNotice, cloudReviewPendingId,
      cloudReviewsSnapshot, readCloudTaskById, readCloudReview, submitCloudReview, closeCloudTasks
    };
  `);

  const win = new EventTarget();
  let confirmCalls = [];
  let confirmAnswer = true;
  win.confirm = (msg) => { confirmCalls.push(msg); return confirmAnswer; };
  const api = setup(supabase, win, canonicalReview);

  // 1. Opening a delivered report reads { task_id } only and enters AWAITING_REVIEW
  await api.readCloudTaskById(req1);
  assert.equal(api.cloudTaskReport.value?.body, rawReport);
  assert.deepEqual(api.cloudReviewState.value, { task_id: req1, state: 'AWAITING_REVIEW' });
  const firstReviewCall = rpcCalls.find(([n]) => n === 'aos_task_review_v1');
  assert.deepEqual(firstReviewCall, ['aos_task_review_v1', { task_id: req1 }]);

  // 2. RETURN rejects empty or free-text reason without calling RPC or confirm
  const beforeInvalid = rpcCalls.length;
  api.cloudReviewReason.value = 'FREE_TEXT_NOT_ALLOWED';
  await api.submitCloudReview('RETURN');
  assert.equal(rpcCalls.length, beforeInvalid);
  assert.equal(confirmCalls.length, 0);
  assert.match(api.cloudReviewNotice.value, /查來源|查方法/);

  // 3. Canceling confirm makes zero RPC calls
  api.cloudReviewReason.value = 'CHECK_SOURCE';
  confirmAnswer = false;
  await api.submitCloudReview('RETURN');
  assert.equal(rpcCalls.length, beforeInvalid);
  assert.equal(confirmCalls.length, 1);

  // 4. Timeout on submit retains original frozen request and disables creating a new decision
  confirmAnswer = true;
  let capturedReq = null;
  reviewHandler = (args) => {
    capturedReq = args;
    throw new Error('TIMEOUT');
  };
  await api.submitCloudReview('RETURN');
  assert.ok(capturedReq, 'must POST frozen prepareReview request');
  assert.equal(capturedReq.task_id, req1);
  assert.equal(capturedReq.decision, 'RETURN');
  assert.equal(capturedReq.reason, 'CHECK_SOURCE');
  assert.equal(capturedReq.report_sha256, rawReportSha);
  assert.equal(api.cloudReviewPendingId.value, req1);
  assert.match(api.cloudReviewNotice.value, /原決定|核對回執|記憶體/);

  // Attempt to submit again while pending must be blocked (no second RPC)
  const callsAfterTimeout = rpcCalls.length;
  await api.submitCloudReview('APPROVE');
  assert.equal(rpcCalls.length, callsAfterTimeout);

  // 5. Explicit readback with { task_id } verifies against retained original request via reviewProjection
  const reviewedAt = new Date(Date.parse(capturedReq.expires_at) - 10000).toISOString();
  reviewHandler = (args) => {
    assert.deepEqual(args, { task_id: req1 });
    return {
      data: {
        schema_version: 'AOS_RESEARCH_REVIEW_V1',
        task_id: req1,
        scope: 'RESEARCH_ONLY',
        state: 'RETURNED',
        report_sha256: capturedReq.report_sha256,
        review_id: capturedReq.review_id,
        reason: 'CHECK_SOURCE',
        reviewed_at: reviewedAt,
        expires_at: capturedReq.expires_at,
      },
      error: null,
    };
  };
  await api.readCloudReview(req1);
  assert.equal(api.cloudReviewPendingId.value, null);
  assert.deepEqual(api.cloudReviewState.value, { task_id: req1, state: 'RETURNED' });
  assert.match(api.cloudReviewNotice.value, /已退回.*查來源/);

  // 6. Independent broadcast snapshot contains ONLY { task_id, state } and never modifies AOS_CLOUD_TASKS_V1
  const now = Date.now();
  const revSnap = api.cloudReviewsSnapshot([api.cloudTaskReport.value], now);
  assert.equal(revSnap.version, 'AOS_CLOUD_REVIEWS_V1');
  assert.deepEqual(revSnap.reviews, [{ task_id: req1, state: 'RETURNED' }]);
  assert.equal(Object.keys(revSnap.reviews[0]).sort().join(), 'state,task_id');
  const taskSnap = api.cloudTaskSnapshot([api.cloudTaskReport.value], now);
  assert.equal(taskSnap.version, 'AOS_CLOUD_TASKS_V1');
  assert.equal('review_state' in taskSnap.tasks[0], false);

  // 7. Logout clears review state, pending requests, and review projection map
  authChange('SIGNED_OUT', null);
  assert.equal(api.cloudReviewState.value, null);
  assert.equal(api.cloudReviewPendingId.value, null);
  assert.deepEqual(api.cloudReviewsSnapshot([fullRow], Date.now()).reviews, []);
});

test('Terminal cloud review handles APPROVE, EXPIRED, STALE, CONFLICT, UNAVAILABLE, and PGRST202 fail-closed', async () => {
  const sliceStart = src.indexOf('function cloudTaskRow(');
  const sliceEnd = src.indexOf('async function morningStatus(');
  const session = { user: { id: 'owner' } };
  let reviewHandler = () => ({ data: awaitingEnvelope, error: null });

  const supabase = {
    auth: { getSession: async () => ({ data: { session } }), onAuthStateChange() {} },
    rpc(name, args) {
      if (name === 'aos_task_read_v1' && args?.request_id) {
        return { abortSignal: async () => ({ data: { ...fullRow, request_id: args.request_id }, error: null }) };
      }
      if (name === 'aos_task_review_v1') {
        return { abortSignal: async () => reviewHandler(args) };
      }
      return { abortSignal: async () => ({ data: [summaryRow], error: null }) };
    },
  };
  const setup = new Function('supabase', 'window', 'cloudReviewModule', `
    const ref = value => ({ value }), onMounted = fn => fn(), watch = () => {}, onUnmounted = () => {};
    const currentTab = ref('agent'), agentSection = ref('review'), isLoggedIn = ref(true),
      cloudHydrated = ref(true), performanceAttribution = ref(null), cloudWriteBaseline = { uid: 'owner' };
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(sliceStart, sliceEnd)}
    return { cloudReviewState, cloudReviewNotice, cloudReviewPendingId, readCloudTaskById, submitCloudReview, cloudReviewsSnapshot };
  `);
  const win = new EventTarget();
  win.confirm = () => true;
  const api = setup(supabase, win, canonicalReview);

  // PGRST202 (SQL not installed yet) fails closed without claiming success
  reviewHandler = () => ({ data: null, error: { code: 'PGRST202' } });
  await api.readCloudTaskById(req1);
  assert.equal(api.cloudReviewState.value, null);
  assert.match(api.cloudReviewNotice.value, /尚未安裝/);

  reviewHandler = () => ({ data: awaitingEnvelope, error: null });
  await api.readCloudTaskById(req1);
  delete win.confirm;
  let writes = 0;
  reviewHandler = () => { writes++; return { data: null }; };
  await api.submitCloudReview('APPROVE');
  assert.equal(writes, 0);
  win.confirm = () => true;
  for (const fields of [{}, { state: 'APPROVED', review_id: revOther, reason: null,
    reviewed_at: '2026-12-29T01:00:00Z', expires_at: '2026-12-29T01:00:45Z' }]) {
    reviewHandler = () => ({ data: { ...awaitingEnvelope, ...fields, report_sha256: '0'.repeat(64) } });
    await api.readCloudTaskById(req1);
    assert.equal(api.cloudReviewState.value?.state, 'STALE');
    assert.deepEqual(api.cloudReviewsSnapshot([fullRow], Date.now()).reviews, []);
  }

  // EXPIRED clears pending and does not claim success
  reviewHandler = (args) => args.decision
    ? { data: { schema_version: 'AOS_RESEARCH_REVIEW_V1', task_id: req1, scope: 'RESEARCH_ONLY', state: 'EXPIRED', review_id: args.review_id }, error: null }
    : { data: awaitingEnvelope, error: null };
  await api.readCloudTaskById(req1);
  await api.submitCloudReview('APPROVE');
  assert.equal(api.cloudReviewPendingId.value, null);
  assert.match(api.cloudReviewNotice.value, /EXPIRED|過期/);
  assert.doesNotMatch(api.cloudReviewNotice.value, /已核准/);

  assert.equal(api.cloudReviewState.value?.state, 'EXPIRED');
  assert.deepEqual(api.cloudReviewsSnapshot([fullRow], Date.now()).reviews, []);
  reviewHandler = args => args.decision
    ? { data: { schema_version: 'AOS_RESEARCH_REVIEW_V1', task_id: req1, scope: 'RESEARCH_ONLY', state: 'CONFLICT' } }
    : { data: awaitingEnvelope };
  await api.readCloudTaskById(req1);
  await api.submitCloudReview('APPROVE');
  assert.equal(api.cloudReviewState.value?.state, 'CONFLICT');
  assert.deepEqual(api.cloudReviewsSnapshot([fullRow], Date.now()).reviews, []);

  // STALE clears review projection
  reviewHandler = (args) => args.decision
    ? { data: { schema_version: 'AOS_RESEARCH_REVIEW_V1', task_id: req1, scope: 'RESEARCH_ONLY', state: 'STALE' }, error: null }
    : { data: awaitingEnvelope, error: null };
  await api.readCloudTaskById(req1);
  await api.submitCloudReview('APPROVE');
  assert.equal(api.cloudReviewState.value?.state, 'STALE');
  assert.deepEqual(api.cloudReviewsSnapshot([fullRow], Date.now()).reviews, []);

  // APPROVE happy path sends reason: null and records verified APPROVED receipt
  reviewHandler = (args) => {
    if (!args.decision) return { data: awaitingEnvelope, error: null };
    assert.equal(args.decision, 'APPROVE');
    assert.equal(args.reason, null);
    assert.equal(args.report_sha256, rawReportSha);
    return {
      data: {
        schema_version: 'AOS_RESEARCH_REVIEW_V1',
        task_id: req1,
        scope: 'RESEARCH_ONLY',
        state: 'APPROVED',
        report_sha256: args.report_sha256,
        review_id: args.review_id,
        reason: null,
        reviewed_at: new Date(Date.parse(args.expires_at) - 5000).toISOString(),
        expires_at: args.expires_at,
      },
      error: null,
    };
  };
  await api.readCloudTaskById(req1);
  await api.submitCloudReview('APPROVE');
  assert.equal(api.cloudReviewPendingId.value, null);
  assert.deepEqual(api.cloudReviewState.value, { task_id: req1, state: 'APPROVED' });
  assert.match(api.cloudReviewNotice.value, /已核准（僅限研究）/);
  assert.deepEqual(api.cloudReviewsSnapshot([fullRow], Date.now()).reviews, [{ task_id: req1, state: 'APPROVED' }]);
});

test('HQ connectCloudTasks accepts independent AOS_CLOUD_REVIEWS_V1 and stops+clears on tampered review payload', () => {
  const key = 'cloud-tasks-' + req1;
  let lastChannel;
  class FakeChannel {
    constructor(name) {
      this.name = name;
      this.closed = false;
      this.posted = [];
      lastChannel = this;
    }
    postMessage(msg) { this.posted.push(msg); }
    close() { this.closed = true; }
  }
  const orig = {
    location: globalThis.location,
    history: globalThis.history,
    window: globalThis.window,
    BroadcastChannel: globalThis.BroadcastChannel,
  };
  const win = new EventTarget();
  win.BroadcastChannel = FakeChannel;
  globalThis.window = win;
  globalThis.BroadcastChannel = FakeChannel;
  globalThis.location = { hash: '#' + key, pathname: '/hq.html', search: '' };
  globalThis.history = { state: null, replaceState() {} };

  const updates = [];
  try {
    assert.equal(hqCloudTasks.connectCloudTasks((tasks, reviews) => updates.push([tasks, reviews])), true);
    const now = Date.now();
    const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(now);
    const liveRow = {
      request_id: req1,
      kind: 'HOLDINGS',
      day: today,
      queued_at: new Date(now - 60000).toISOString(),
      started_at: new Date(now - 50000).toISOString(),
      finished_at: new Date(now - 10000).toISOString(),
      status: 'DELIVERED',
      risk_status: 'NORMAL',
    };
    lastChannel.onmessage({ data: { version: 'AOS_CLOUD_TASKS_V1', sent: now - 100, tasks: [liveRow] } });
    assert.equal(updates.at(-1)[0].tasks.length, 1);
    assert.equal(updates.at(-1)[1], null);

    lastChannel.onmessage({ data: { version: 'AOS_CLOUD_REVIEWS_V1', sent: now - 50, reviews: [{ task_id: req1, state: 'AWAITING_REVIEW' }] } });
    assert.deepEqual(updates.at(-1)[1].reviews, [{ task_id: req1, state: 'AWAITING_REVIEW' }]);

    // Tampered payload containing private reason must immediately stop channel and clear both
    lastChannel.onmessage({
      data: {
        version: 'AOS_CLOUD_REVIEWS_V1',
        sent: now,
        reviews: [{ task_id: req1, state: 'RETURNED', reason: 'CHECK_SOURCE' }],
      },
    });
    assert.equal(lastChannel.closed, true);
    assert.deepEqual(updates.at(-1), [null, null]);
  } finally {
    globalThis.location = orig.location;
    globalThis.history = orig.history;
    globalThis.window = orig.window;
    globalThis.BroadcastChannel = orig.BroadcastChannel;
  }
});
