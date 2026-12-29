import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { cloudTasksSummary } from '../assets/hq/cloud-tasks.mjs';
import { cloudTasksView } from '../assets/hq/display.mjs';

const src = readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const req1 = '11111111-1111-4111-8111-111111111111';
const req2 = '22222222-2222-4222-8222-222222222222';
const day = '2026-12-29';
const summaryRow = {
  request_id: req1,
  kind: 'HOLDINGS',
  day,
  queued_at: '2026-12-29T01:00:00Z',
  started_at: '2026-12-29T01:00:10Z',
  finished_at: '2026-12-29T01:01:00Z',
  status: 'DELIVERED',
};
const fullRow = { ...summaryRow, report: '個人持倉研究報告\n合成測試內容' };

test('HQ cloudTasksSummary validates AOS_CLOUD_TASKS_V1 and rejects reports, private fields, or stale snapshots', () => {
  const now = Date.parse('2026-12-29T02:00:00Z');
  const valid = { version: 'AOS_CLOUD_TASKS_V1', sent: now - 1000, tasks: [summaryRow] };
  const parsed = cloudTasksSummary(valid, now);
  assert.equal(parsed?.tasks.length, 1);
  assert.equal(parsed.tasks[0].request_id, req1);
  assert.equal(parsed.tasks[0].status, 'DELIVERED');

  const empty = cloudTasksSummary({ version: 'AOS_CLOUD_TASKS_V1', sent: now, tasks: [] }, now);
  assert.deepEqual(empty?.tasks, []);

  for (const bad of [
    null,
    { ...valid, version: 'V2' },
    { ...valid, sent: now + 1 },
    { ...valid, sent: now - 15001 },
    { ...valid, extra: true },
    { ...valid, tasks: [fullRow] },
    { ...valid, tasks: [{ ...summaryRow, owner_uid: 'secret' }] },
    { ...valid, tasks: [{ ...summaryRow, ticket: req2 }] },
    { ...valid, tasks: [{ ...summaryRow, amount: 100 }] },
    { ...valid, tasks: [{ ...summaryRow, status: 'PARTIAL' }] }, // PARTIAL only allowed for DAILY
    { ...valid, tasks: [{ ...summaryRow, status: 'INTERRUPTED', finished_at: '2026-12-29T01:01:00Z' }] },
    { ...valid, tasks: [summaryRow, summaryRow] },
  ]) {
    assert.equal(cloudTasksSummary(bad, now), null);
  }
});

test('cloudTasksView distinguishes unknown vs live, labels all statuses, and enforces plain Terminal href', () => {
  const unknown = cloudTasksView(null, 'https://evil.example/?x=1');
  assert.equal(unknown.source, 'unknown');
  assert.equal(unknown.href, './index.html');
  assert.deepEqual(unknown.items, []);
  assert.match(unknown.head, /未連線/);
  assert.doesNotMatch(unknown.head, /已交付|正常/);

  const now = Date.parse('2026-12-29T02:00:00Z');
  const live = cloudTasksView({
    sent: now,
    tasks: [
      { ...summaryRow, request_id: req2, kind: 'DAILY', status: 'PARTIAL' },
      { ...summaryRow, status: 'INTERRUPTED', finished_at: null },
    ],
  }, './index.html');
  assert.equal(live.source, 'live');
  assert.equal(live.items.length, 2);
  assert.equal(live.items[0].kindLabel, '個人研究日報');
  assert.match(live.items[0].stateLabel, /晨報/);
  assert.equal(live.items[1].tone, 'blocked');
  assert.match(live.items[1].stateLabel, /已中斷/);
  assert.match(live.scope, /正文.*私人終端機/);
});

test('Terminal cloudTaskRow, submitCloudTask, readCloudTaskById enforce confirmation, timeout ID retention, and logout clearing', async () => {
  const sliceStart = src.indexOf('function cloudTaskRow(');
  const sliceEnd = src.indexOf('async function morningStatus(');
  assert.ok(sliceStart > 0 && sliceEnd > sliceStart, 'Terminal cloud task helpers must exist in app.bundle.source.js');

  let authChange, pendingResolve;
  const session = { user: { id: 'owner' } };
  const rpcCalls = [];
  const supabase = {
    auth: {
      getSession: async () => ({ data: { session } }),
      onAuthStateChange(fn) { authChange = fn; },
    },
    rpc(name, args) {
      rpcCalls.push([name, args]);
      if (name === 'aos_task_submit_v1') {
        return {
          abortSignal: async () => ({
            data: { ...summaryRow, request_id: args.request_id, kind: args.kind, started_at: null, finished_at: null, status: 'QUEUED' },
            error: null,
          }),
        };
      }
      if (name === 'aos_task_read_v1' && args?.request_id) {
        return { abortSignal: async () => ({ data: { ...fullRow, request_id: args.request_id }, error: null }) };
      }
      return { abortSignal: async () => ({ data: [summaryRow], error: null }) };
    },
  };

  const setup = new Function('supabase', 'window', `
    const ref = value => ({ value }), onMounted = fn => fn(), watch = () => {}, onUnmounted = () => {};
    const currentTab = ref('agent'), agentSection = ref('review'), isLoggedIn = ref(true),
      cloudHydrated = ref(true), performanceAttribution = ref(null), cloudWriteBaseline = { uid: 'owner' };
    ${src.slice(src.indexOf('class CroError'), src.indexOf('async function croBounded('))}
    ${src.slice(src.indexOf('async function croBounded('), src.indexOf('\n}', src.indexOf('async function croBounded(')) + 2)}
    ${src.slice(sliceStart, sliceEnd)}
    return { cloudTaskRow, cloudTaskListView, cloudTaskSnapshot, cloudTaskKind, cloudTaskRows, cloudTaskReport, cloudTaskStatus, cloudTaskPendingId, submitCloudTask, readCloudTasks, readCloudTaskById, closeCloudTasks };
  `);

  const win = new EventTarget();
  win.confirm = () => true;
  const api = setup(supabase, win);

  // Strict row validation
  assert.equal(api.cloudTaskRow(fullRow, day, true).body, fullRow.report);
  assert.throws(() => api.cloudTaskRow({ ...fullRow, owner_uid: 'x' }, day, true));
  assert.throws(() => api.cloudTaskRow({ ...summaryRow, report: 'leak' }, day, false));
  assert.throws(() => api.cloudTaskRow({ ...fullRow, status: 'BLOCKED' }, day, true));
  assert.throws(() => api.cloudTaskRow({ ...summaryRow, status: 'PARTIAL', report: 'x' }, day, true));

  assert.throws(() => api.cloudTaskRow({ ...fullRow, day: '2026-12-28' }, day, true));
  assert.throws(() => api.cloudTaskRow({ ...fullRow, started_at: null }, day, true));
  assert.throws(() => api.cloudTaskRow({ ...fullRow, kind: 'DAILY' }, day, true));

  // Snapshot never leaks report
  const snap = api.cloudTaskSnapshot([api.cloudTaskRow(summaryRow, day, false)], Date.now());
  assert.equal(snap.version, 'AOS_CLOUD_TASKS_V1');
  assert.equal('report' in snap.tasks[0], false);
  assert.equal(snap.tasks[0].risk_status, null);
  const sent = Date.parse('2026-12-29T02:00:00Z');
  for (const risk_status of ['ALERT', 'NORMAL', 'DISABLED', 'UNVERIFIED', null]) {
    for (const row of [summaryRow, { ...summaryRow, kind: 'DAILY', status: 'PARTIAL' }]) {
      const item = api.cloudTaskRow({ ...row, risk_status }, day);
      const snapshot = api.cloudTaskSnapshot([item], sent);
      assert.equal(cloudTasksSummary(snapshot, sent).tasks[0].risk_status, risk_status);
    }
  }
  for (const extra of [{ kind: 'TW_CLOSE' }, { status: 'BLOCKED' }, { risk_status: 'PRIVATE' },
    { risk_status: { amount: 1 } }, { rules: {} }, { ticker: 'TEST' }, { triggers: [] }, { report: 'private' }]) {
    const invalid = { ...summaryRow, risk_status: 'ALERT', ...extra };
    assert.throws(() => api.cloudTaskRow(invalid, day));
    assert.equal(cloudTasksSummary({ ...snap, sent, tasks: [invalid] }, sent), null);
  }

  // Submit sends ONLY request_id (UUID v4), kind, expires_at within 60s
  api.cloudTaskKind.value = 'HOLDINGS';
  await api.submitCloudTask();
  const [submitName, submitArgs] = rpcCalls.find(([n]) => n === 'aos_task_submit_v1');
  assert.equal(submitName, 'aos_task_submit_v1');
  assert.deepEqual(Object.keys(submitArgs).sort(), ['expires_at', 'kind', 'request_id']);
  assert.equal(submitArgs.kind, 'HOLDINGS');
  assert.match(submitArgs.request_id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.equal(api.cloudTaskPendingId.value, null);

  // Timeout preserves original request_id for lookup without auto-resending
  supabase.rpc = (name, args) => {
    if (name === 'aos_task_submit_v1') return { abortSignal: async () => { throw new Error('TIMEOUT'); } };
    if (name === 'aos_task_read_v1' && args?.request_id) return { abortSignal: async () => ({ data: { ...fullRow, request_id: args.request_id }, error: null }) };
    return { abortSignal: async () => ({ data: [], error: null }) };
  };
  await api.submitCloudTask();
  const retainedId = api.cloudTaskPendingId.value;
  assert.match(retainedId, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.match(api.cloudTaskStatus.value, /原 ID|未收到確認/);

  await api.submitCloudTask();
  assert.equal(api.cloudTaskPendingId.value, retainedId);
  const originalRpc = supabase.rpc;
  supabase.rpc = () => ({ abortSignal: async () => ({ data: fullRow }) });
  await api.readCloudTaskById(retainedId);
  assert.equal(api.cloudTaskReport.value, null);
  assert.equal(api.cloudTaskPendingId.value, retainedId);
  supabase.rpc = originalRpc;

  // Lookup by original ID loads plaintext report and clears pending ID
  await api.readCloudTaskById(retainedId);
  assert.equal(api.cloudTaskReport.value?.body, fullRow.report);
  assert.equal(api.cloudTaskPendingId.value, null);

  // Logout immediately clears report, rows, and pending state
  authChange('SIGNED_OUT', null);
  assert.equal(api.cloudTaskReport.value, null);
  assert.deepEqual(api.cloudTaskRows.value, []);

  // In-flight response after account switch is discarded
  let started;
  const ready = new Promise(done => { started = done; });
  supabase.rpc = () => ({ abortSignal: () => new Promise(done => { pendingResolve = done; started(); }) });
  const inflight = api.readCloudTaskById(req1);
  await ready;
  authChange('SIGNED_IN', { user: { id: 'other' } });
  pendingResolve({ data: fullRow, error: null });
  await inflight;
  assert.equal(api.cloudTaskReport.value, null);
});
