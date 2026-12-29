import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createDeptReader } from '../assets/hq/aos-dept-status.mjs';
import { projectTeam, departmentText, departmentConnection, dailyNotice } from '../assets/hq/department.mjs';
import { team } from '../assets/hq/team.mjs';
import { simulation } from '../assets/hq/workflow.mjs';
import { life } from '../assets/hq/life.mjs';
import { projectMonitor, unknown } from '../assets/hq/monitor.mjs';

const t = 1800000000000;
const stream = crypto.randomUUID(), run = crypto.randomUUID();
const file = (phase, seq) => new Blob([JSON.stringify({
  version: 'AOS_DEPT_STATUS_V1', dept: 'research', stream, seq, phase,
  run_id: phase === 'STANDBY' ? null : run, updated_at: t + seq, changed_at: t + seq,
})]);

test('verified department events alone drive the three desks, including on a paused clock', async () => {
  const read = createDeptReader(), sim = simulation(), world = life();
  const sample = sim.read(0);
  assert.equal(projectTeam(sample, null), sample);
  let seq = 0;
  for (const phase of ['STANDBY', 'PREPARING', 'CIO', 'CRO', 'AUDITOR', 'REPORTING', 'COMPLETE', 'STANDBY', null]) {
    const status = await read(phase ? file(phase, ++seq) : null, t + seq);
    const frame = projectMonitor(projectTeam(sample, status), unknown);
    const scene = world.advance(0, frame);
    for (const { actor, member } of team) {
      const a = frame.agents[member.id], p = scene.people[member.id];
      assert.equal(a.state === 'Working', actor === phase);
      assert.equal(p.active, actor === phase);
      assert.equal(p.floorId, 2);
      assert.equal(p.chat, false);
      assert.equal(a.progress, undefined);
      assert.equal(a.recent.length, 0);
      assert.equal(a.monitor.live, status.state !== 'UNKNOWN');
    }
    assert.equal(departmentText(status).includes('最近完成'), phase === 'COMPLETE');
    assert.equal(frame.agents.filter(a => a.monitor).length, 4);
  }
});

test('a blocked run or an invalid snapshot cannot retain a completed status', async () => {
  const read = createDeptReader();
  await read(file('PREPARING', 1), t + 1);
  const blocked = await read(file('BLOCKED', 2), t + 2);
  assert.match(departmentText(blocked), /受阻/);
  assert.equal(blocked.active, null);
  assert.match(departmentText(await read(null)), /狀態未知/);
});

test('disconnect discards in-flight directory reads', async () => {
  const seen = [];
  const connection = departmentConnection(state => seen.push(state));
  let release;
  const wait = new Promise(resolve => { release = resolve; });
  connection.start({ getFileHandle: () => wait });
  connection.stop();
  const count = seen.length;
  release({ getFile: () => file('CIO', 1) });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(seen.length, count);
  assert.equal(seen.at(-1).state, 'UNKNOWN');
});

test('daily notices require the current Taipei date, known stream and exact public fields', async () => {
  const day = new Date(t + 28800000).toISOString().slice(0, 10);
  const frame = { stream, state: 'STANDBY', phase: 'STANDBY' };
  const read = (patch, state = frame) => dailyNotice(new Blob([JSON.stringify({
    version: 'AOS_DAILY_MONITOR_V1', day, stream, status: 'RETRY', ...patch,
  })]), state, t);
  assert.match(departmentText({ ...frame, daily: await read({}) }), /18:35 補試/);
  for (const patch of [{ day: '2020-01-01' }, { stream: run }, { status: 'fake' }, { amount: 1 }]) {
    assert.equal(await read(patch), null);
  }
  assert.equal(await read({}, { stream, state: 'UNKNOWN' }), null);
});
