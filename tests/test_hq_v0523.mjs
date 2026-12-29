import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';
import { departmentConnection } from '../assets/hq/department.mjs';
import { taskHistoryView } from '../assets/hq/display.mjs';

const taipeiDay = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });

test('HQ browser task history reader stays byte-for-byte identical to canonical aos/task_history.mjs', () => {
  const canonical = fs.readFileSync(new URL('../aos/task_history.mjs', import.meta.url));
  const mirrored = fs.readFileSync(new URL('../assets/hq/aos-task-history.mjs', import.meta.url));
  assert.equal(Buffer.compare(canonical, mirrored), 0);
});

test('taskHistoryView separates submitted, unconfirmed, accepted running, historical and deduplicates matching request_id', () => {
  const req1 = crypto.randomUUID();
  const req2 = crypto.randomUUID();
  const run1 = crypto.randomUUID();
  const run2 = crypto.randomUUID();
  const now = Date.now();

  const offline = taskHistoryView({ state: 'UNKNOWN', active: null }, { id: req1, kind: 'HOLDINGS', status: 'submitted' });
  assert.equal(offline.source, 'unknown');
  assert.deepEqual(offline.items, []);
  assert.equal(offline.pending, null);

  const standbyDept = { state: 'STANDBY', phase: 'STANDBY', run_id: null, tasks: null };
  const submitted = taskHistoryView(standbyDept, { id: req1, kind: 'HOLDINGS', status: 'submitted' });
  assert.equal(submitted.source, 'live');
  assert.equal(submitted.pending?.status, 'submitted');
  assert.match(submitted.pending.text, /已送出.*等待.*受理/);
  assert.equal(submitted.pending.requestId, req1);
  assert.equal(submitted.items.length, 0);

  const unconfirmed = taskHistoryView(standbyDept, { id: req1, kind: 'TW_CLOSE', status: 'unconfirmed' });
  assert.equal(unconfirmed.pending?.status, 'unconfirmed');
  assert.match(unconfirmed.pending.text, /未確認.*核對.*不自動補送/);
  assert.equal(unconfirmed.pending.requestId, req1);

  const runningDept = {
    state: 'RUNNING',
    phase: 'CRO',
    active: 'CRO',
    run_id: run2,
    changed_at: now,
    tasks: [
      { request_id: null, run_id: run1, kind: 'DAILY', started_at: now - 6000, finished_at: now - 4000, state: 'BLOCKED' },
      { request_id: req1, run_id: run2, kind: 'HOLDINGS', started_at: now - 2000, finished_at: null, state: 'RUNNING' },
    ],
  };
  const runningView = taskHistoryView(runningDept, { id: req1, kind: 'HOLDINGS', status: 'submitted' });
  assert.equal(runningView.pending, null);
  assert.equal(runningView.items.length, 2);
  assert.equal(runningView.items[0].runId, run2);
  assert.equal(runningView.items[0].tone, 'running');
  assert.equal(runningView.items[0].historical, false);
  assert.equal(runningView.items[0].origin, '手動派送');
  assert.match(runningView.items[0].stateLabel, /已受理・執行中.*Aria Roy/);
  assert.equal(runningView.items[1].runId, run1);
  assert.equal(runningView.items[1].tone, 'blocked');
  assert.equal(runningView.items[1].historical, true);
  assert.equal(runningView.items[1].origin, '自動日報');
  assert.match(runningView.scope, /最近 20 筆/);
  assert.match(runningView.scope, /不代表風險正常或獲得批准/);

  const completedDept = {
    state: 'STANDBY',
    phase: 'COMPLETE',
    active: null,
    run_id: run2,
    changed_at: now,
    tasks: [
      { request_id: null, run_id: run1, kind: 'DAILY', started_at: now - 6000, finished_at: now - 4000, state: 'BLOCKED' },
      { request_id: req1, run_id: run2, kind: 'HOLDINGS', started_at: now - 2000, finished_at: now, state: 'COMPLETE' },
    ],
  };
  const completedView = taskHistoryView(completedDept, { id: req1, kind: 'HOLDINGS', status: 'unconfirmed' });
  assert.equal(completedView.pending, null);
  assert.equal(completedView.items[0].tone, 'complete');
  assert.match(completedView.items[0].stateLabel, /本機報告完成/);
  assert.doesNotMatch(completedView.items[0].stateLabel, /已核准|風險正常/);

  const nextSubmitted = taskHistoryView(completedDept, { id: req2, kind: 'DAILY', status: 'submitted' });
  assert.equal(nextSubmitted.pending?.requestId, req2);
  assert.equal(nextSubmitted.items.length, 2);
});

test('departmentConnection reads tasks.json on confirmed runs, clears on private fields, and discards in-flight reads on stop', async () => {
  const stream = crypto.randomUUID();
  const run1 = crypto.randomUUID();
  const req1 = crypto.randomUUID();
  const startedAt = Date.now() - 2000;
  let seq = 0;
  let phase = 'CIO';
  let changedAt = startedAt;
  let tasksOverride = null;
  let releaseTasks;
  let blockTasks = false;

  const dir = {
    getFileHandle: async name => ({
      getFile: async () => {
        const now = Date.now();
        if (name === 'dept.json') {
          return new Blob([JSON.stringify({
            version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream, seq: ++seq,
            updated_at: now, run_id: run1, phase, changed_at: changedAt,
          })]);
        }
        if (name === 'inbox.json') {
          return new Blob([JSON.stringify({
            version: 'AOS_OWNER_INBOX_V1', stream, run_id: run1, changed_at: changedAt,
            status: phase === 'COMPLETE' ? 'AWAITING_REVIEW' : 'EMPTY',
          })]);
        }
        if (name === 'tasks.json') {
          if (blockTasks) await new Promise(resolve => { releaseTasks = resolve; });
          const payload = tasksOverride ?? {
            version: 'AOS_TASK_HISTORY_V1',
            stream,
            day: taipeiDay.format(now),
            tasks: [{
              request_id: req1,
              run_id: run1,
              kind: 'HOLDINGS',
              started_at: startedAt,
              finished_at: phase === 'COMPLETE' ? changedAt : null,
              state: phase === 'COMPLETE' ? 'COMPLETE' : 'RUNNING',
            }],
          };
          return new Blob([JSON.stringify(payload)]);
        }
        throw new Error('ENOENT');
      },
    }),
  };

  const frames = [];
  const conn = departmentConnection(frame => frames.push(frame));
  try {
    conn.start(dir);
    await new Promise(resolve => setTimeout(resolve, 1250));
    const running = frames.at(-1);
    assert.equal(running.state, 'RUNNING');
    assert.equal(running.tasks?.length, 1);
    assert.equal(running.tasks[0].request_id, req1);
    assert.equal(running.tasks[0].state, 'RUNNING');

    tasksOverride = {
      version: 'AOS_TASK_HISTORY_V1',
      stream,
      day: taipeiDay.format(Date.now()),
      tasks: [{
        request_id: req1, run_id: run1, kind: 'HOLDINGS',
        started_at: startedAt, finished_at: null, state: 'RUNNING', amount: 999,
      }],
    };
    await new Promise(resolve => setTimeout(resolve, 1150));
    assert.equal(frames.at(-1).tasks, null);

    tasksOverride = null;
    phase = 'COMPLETE';
    changedAt = Date.now();
    await new Promise(resolve => setTimeout(resolve, 1150));
    assert.equal(frames.at(-1).phase, 'COMPLETE');
    assert.equal(frames.at(-1).tasks?.[0]?.state, 'COMPLETE');

    blockTasks = true;
    await new Promise(resolve => setTimeout(resolve, 1100));
    conn.stop();
    const afterStopCount = frames.length;
    assert.equal(frames.at(-1).state, 'UNKNOWN');
    assert.equal(frames.at(-1).tasks, undefined);
    releaseTasks?.();
    await new Promise(resolve => setTimeout(resolve, 50));
    assert.equal(frames.length, afterStopCount);
  } finally {
    conn.stop();
  }
});
