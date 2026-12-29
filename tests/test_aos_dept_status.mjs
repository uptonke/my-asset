import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readTaskHistory } from '../aos/task_history.mjs';
import { readRiskStatus } from '../aos/risk_status.mjs';
import { createDeptReader } from '../assets/hq/aos-dept-status.mjs';

const time = 1800000000000;
const sample = { version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream: crypto.randomUUID(),
  seq: 1, updated_at: time, run_id: crypto.randomUUID(), phase: 'CIO', changed_at: time };
const file = value => new Blob([JSON.stringify(value)]);

test('requires advancement, projects one active role and expires even after completion', async () => {
  const read = createDeptReader();
  assert.equal((await read(file(sample), time)).state, 'UNKNOWN');
  for (const [i, phase] of ['CIO', 'CRO', 'AUDITOR', 'REPORTING', 'COMPLETE'].entries()) {
    const frame = { ...sample, seq: i + 2, phase, changed_at: time + i, updated_at: time + i + 1 };
    const status = await read(file(frame), frame.updated_at);
    assert.equal(status.active, i < 3 ? phase : null);
    assert.equal(status.state, phase === 'COMPLETE' ? 'STANDBY' : 'RUNNING');
    if (phase === 'COMPLETE') assert.equal((await read(file(frame), time + 16000)).state, 'UNKNOWN');
  }
});

test('drops malformed, missing, future, foreign, regressed and private frames', async () => {
  for (const bad of [null, new Blob(['{']), ...[{ seq: 1 }, { seq: 2, phase: 'CRO' },
    { version: 'other' }, { stream: crypto.randomUUID() }, { portfolio: 'private' },
    { phase: 'fake' }, { updated_at: time + 1000 }, { run_id: null }].map(change =>
    file({ ...sample, seq: 3, updated_at: time + 2, ...change }))]) {
    const read = createDeptReader();
    await read(file(sample), time);
    await read(file({ ...sample, seq: 2, updated_at: time + 1 }), time + 1);
    assert.deepEqual(await read(bad, time + 2), { state: 'UNKNOWN', active: null });
  }
});

test('real local service emits readable standby heartbeats without a portfolio read', async () => {
  const { execFileSync } = await import('node:child_process');
  const raw = execFileSync('python3', ['-c', `
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from aos.terminal_read import TerminalSession
with TemporaryDirectory() as root:
    session = TerminalSession(Path(root), str(uuid4()), 'sb_publishable_fixture', 'a.b.c')
    path = session.channel / 'dept.json'
    print(path.read_text())
    from unittest.mock import patch
    with patch('aos.terminal_read.now', return_value=session.status['updated_at'] + 3000):
        session.process()
    print(path.read_text())
    with patch('aos.terminal_read.now', return_value=session.status['updated_at'] + 3000):
        session._publish("PREPARING", kind="HOLDINGS", request_id=str(uuid4()))
        session._publish("COMPLETE", risk="ALERT")
    print(path.read_text())
    print((session.channel / 'risk.json').read_text())
    print((session.channel / 'tasks.json').read_text())
`], { encoding: 'utf8' });
  const read = createDeptReader();
  const frames = raw.trim().split('\n');
  assert.equal((await read(new Blob([frames[0]]))).state, 'UNKNOWN');
  assert.equal((await read(new Blob([frames[1]]), JSON.parse(frames[1]).updated_at)).state, 'STANDBY');
  const now = JSON.parse(frames[2]).updated_at;
  const dept = await read(new Blob([frames[2]]), now);
  assert.equal(await readRiskStatus(new Blob([frames[3]]), dept, now), 'ALERT');
  const tasks = await readTaskHistory(new Blob([frames[4]]), dept, now);
  assert.equal(tasks[0].run_id, dept.run_id);
  assert.equal(tasks[0].state, 'COMPLETE');
});

test('risk status accepts only a matching confirmed completion on the same Taipei day', async () => {
  const read = createDeptReader();
  const stamp = Date.parse('2026-12-29T15:59:55Z');
  const first = { ...sample, phase: 'COMPLETE', changed_at: stamp, updated_at: stamp };
  const frame = { version: 'AOS_RISK_STATUS_V1', stream: sample.stream, run_id: sample.run_id,
    changed_at: stamp, day: '2026-12-29', status: 'NORMAL' };
  const now = stamp + 3000;
  assert.equal(await readRiskStatus(file(frame), await read(file(first), stamp), stamp), null);
  const dept = await read(file({ ...first, seq: 2, updated_at: now }), now);
  for (const status of ['DISABLED', 'NORMAL', 'ALERT', 'UNVERIFIED'])
    assert.equal(await readRiskStatus(file({ ...frame, status }), dept, now), status);
  for (const change of [{ version: 'V2' }, { stream: crypto.randomUUID() }, { run_id: crypto.randomUUID() },
    { changed_at: stamp - 1 }, { day: '2026-12-28' }, { status: 'private' }, { status: ['NORMAL'] },
    { amount: 100 }, { ticker: 'PRIVATE' }, { threshold: 20 }, { body: 'private' }, { count: 1 }])
    assert.equal(await readRiskStatus(file({ ...frame, ...change }), dept, now), null);
  for (const bad of [null, new Blob(['{']), new Blob([' '.repeat(513)]),
    new Blob([JSON.stringify(frame).replace('{', '{"status":"PRIVATE",')])])
    assert.equal(await readRiskStatus(bad, dept, now), null);
  for (const change of [{ state: 'UNKNOWN' }, { phase: 'STANDBY' }, { phase: 'BLOCKED' },
    { phase: 'PREPARING' }, { updated_at: now + 1 }, { updated_at: stamp - 1 }])
    assert.equal(await readRiskStatus(file(frame), { ...dept, ...change }, now), null);
  assert.equal(await readRiskStatus(file(frame), dept, stamp + 5000), null);
  assert.equal(await readRiskStatus(file(frame), dept, now + 15001), null);
});

test('real task history binds to the live run and rejects foreign, private or inconsistent rows', async () => {
  const now = Date.parse('2026-12-29T15:59:58Z');
  const read = createDeptReader();
  const start = { ...sample, phase: 'PREPARING', changed_at: now - 2000, updated_at: now - 2000 };
  await read(file(start), now);
  const active = await read(file({ ...start, seq: 2, updated_at: now - 1000 }), now);
  const task = { request_id: crypto.randomUUID(), run_id: start.run_id, kind: 'HOLDINGS',
    started_at: start.changed_at, finished_at: null, state: 'RUNNING' };
  const frame = { version: 'AOS_TASK_HISTORY_V1', stream: start.stream, day: '2026-12-29', tasks: [task] };
  assert.deepEqual(await readTaskHistory(file(frame), active, now), [task]);
  const done = await read(file({ ...start, seq: 3, phase: 'COMPLETE', changed_at: now, updated_at: now }), now);
  assert.equal(await readTaskHistory(file(frame), done, now), null);
  const prior = { ...task, request_id: null, run_id: crypto.randomUUID(), kind: 'DAILY',
    started_at: now - 5000, finished_at: now - 3000, state: 'BLOCKED' };
  const last = { ...task, finished_at: now, state: 'COMPLETE' };
  const snap = { ...frame, tasks: [prior, last] };
  assert.deepEqual(await readTaskHistory(file(snap), done, now), snap.tasks);
  for (const change of [{ amount: 100 }, { ticker: 'X' }, { threshold: 5 }, { body: 'private' },
    { state: 'APPROVED' }, { kind: 'TRADE' }, { request_id: null }, { run_id: prior.run_id },
    { started_at: now - 4000 }, { finished_at: now - 1 }])
    assert.equal(await readTaskHistory(file({ ...snap, tasks: [prior, { ...last, ...change }] }), done, now), null);
  for (const change of [{ version: 'SYNTHETIC' }, { stream: crypto.randomUUID() }, { day: '2026-12-28' },
    { tasks: [] }, { tasks: [last, last] }, { tasks: [task, last] }, { grants: [] }])
    assert.equal(await readTaskHistory(file({ ...snap, ...change }), done, now), null);
  assert.equal(await readTaskHistory(file(snap), done, now + 2000), null);
  assert.equal(await readTaskHistory(file(snap), done, now + 16000), null);
  assert.equal(await readTaskHistory(file(snap), { state: 'UNKNOWN' }, now), null);
});
