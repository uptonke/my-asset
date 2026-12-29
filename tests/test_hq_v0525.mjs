import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { taskSnapshot } from '../assets/hq/cloud-tasks.mjs';

const source = fs.readFileSync('assets/js/src/app.bundle.source.js', 'utf8');
const parse = new Function(source.slice(source.indexOf('function taskRow('), source.indexOf('const taskRows = ref(')) + 'return taskRow;')();
const row = { request_id: '10000000-0000-4000-8000-000000000001', kind: 'DAILY', status: 'DELIVERED',
  day: '2026-12-29', queued_at: '2026-12-28T16:15:00+00:00', started_at: '2026-12-28T16:16:00Z',
  finished_at: '2026-12-28T16:17:00Z' };
const report = '個人研究日報｜2026-12-29（臺北）\n合成';
test('owner task receipts bind the request, date, state and private text', () => {
  assert.equal(parse(row).time, '00:15');
  assert.equal(parse({ ...row, report }, row.request_id).report, report);
  for (const change of [{ ticket: 'secret' }, { day: '2026-12-28' }, { status: 'QUEUED' },
    { finished_at: null }, { kind: 'TRADE' }, { report }]) assert.throws(() => parse({ ...row, ...change }));
  assert.throws(() => parse({ ...row, report }, 'wrong'));
  assert.throws(() => parse({ ...row, report: 'wrong' }, row.request_id));
});
test('HQ accepts only a recent status snapshot without IDs or reports', () => {
  const sent = Date.parse(row.finished_at);
  const item = { day: row.day, kind: row.kind, status: row.status };
  const frame = { version: 'AOS_CLOUD_TASKS_V1', sent, tasks: [item] };
  assert.match(taskSnapshot(frame, sent), /已交付/);
  assert.equal(taskSnapshot(frame, sent + 60001), null);
  for (const change of [{ report }, { request_id: row.request_id }, { kind: 'TRADE' }, { status: 'APPROVED' }])
    assert.equal(taskSnapshot({ ...frame, tasks: [{ ...item, ...change }] }, sent), null);
  assert.equal(taskSnapshot({ ...frame, report }, sent), null);
});

test('uncertain submit checks the original UUID and sign-out discards an in-flight report', async () => {
  let change, release, entered;
  const reading = new Promise(resolve => { entered = resolve; });
  const calls = [];
  const client = {
    auth: {
      getSession: async () => ({ data: { session: { user: { id: 'owner' } } } }),
      onAuthStateChange(fn) { change = fn; }
    },
    rpc(name, args) {
      calls.push([name, args]);
      return { abortSignal: async () => {
        if (name === 'aos_task_submit_v1') throw new Error('lost');
        if (calls.length === 2) return { data: { ...row, report } };
        entered();
        return new Promise(resolve => { release = resolve; });
      } };
    }
  };
  const setup = new Function('supabase', 'window', 'crypto', `
    const ref = value => ({ value }), onMounted = fn => fn(), watch = () => {}, onUnmounted = () => {};
    const currentTab = ref('agent'), agentSection = ref('review'), isLoggedIn = ref(true),
      cloudHydrated = ref(true), performanceAttribution = ref(null), cloudWriteBaseline = { uid: 'owner' };
    ${source.slice(source.indexOf('class CroError'), source.indexOf('function croParseResponse('))}
    ${source.slice(source.indexOf('function taskRow('), source.indexOf('function dailyView('))}
    return { taskKind, cloudTask, taskRows, taskBody, pendingTask };
  `);
  const app = setup(client, Object.assign(new EventTarget(), { confirm: () => true }), { randomUUID: () => row.request_id });
  app.taskKind.value = 'DAILY';
  await app.cloudTask('submit');
  await app.cloudTask('submit');
  assert.equal(calls.length, 1);
  assert.equal(app.pendingTask.value.request_id, row.request_id);
  await app.cloudTask('check');
  assert.deepEqual(calls[1], ['aos_task_read_v1', { request_id: row.request_id }]);
  assert.equal(app.pendingTask.value, null);
  assert.equal(app.taskBody.value, '');
  const pending = app.cloudTask('read', app.taskRows.value[0]);
  await reading;
  change('SIGNED_OUT', null);
  release({ data: { ...row, report } });
  await pending;
  assert.deepEqual(app.taskRows.value, []);
  assert.equal(app.taskBody.value, '');
});
