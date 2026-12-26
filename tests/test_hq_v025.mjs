import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readMonitor, projectMonitor } from '../assets/hq/monitor.mjs';
import { simulation } from '../assets/hq/workflow.mjs';
import { life } from '../assets/hq/life.mjs';

const [idle, running, finished] = JSON.parse(execFileSync('python3', ['-c',
  "import runpy; runpy.run_path('tests/hq_monitor_cases.py')"], { encoding: 'utf8' }));
const read = (data, live = true, now = data.at) => readMonitor(new Blob([JSON.stringify(data)]), live, now);

test('fresh executor signals, expired connection and historical playback are distinct', async () => {
  assert.equal((await read(idle)).label, '真實待命');
  assert.equal((await read(running)).label, '真實執行中');
  assert.equal((await read(running, true, running.at + 16000)).label, '狀態未知');
  assert.equal((await read(running, false)).run.status, 'INTERRUPTED');
  assert.equal((await read(finished, false)).label, '紀錄回放');
  const done = await read(finished);
  assert.equal(done.label, '真實待命');
  assert.equal(done.run.status, 'COMPLETED');
  assert.equal(done.run.runId, running.run.runId);
  await assert.rejects(read({ ...finished, state: 'running' }));
  await assert.rejects(read({ ...running, runId: 'other' }));
  await assert.rejects(read({ ...finished, run: { ...finished.run, brief: 'YmFk' } }));
});

test('only the operations monitor leaves the simulation, without creating meetings', async () => {
  const sample = simulation().read(0);
  const frame = projectMonitor(sample, await read(idle));
  assert.equal(frame.agents.length, 16);
  assert.equal(frame.agents.filter(a => !a.monitor).length, 15);
  const member = frame.agents.find(a => a.monitor);
  assert.equal(member.name, 'Sofia Diaz');
  assert.equal(frame.events.some(event => event.id === member.id), false);
  const world = life(0);
  const scene = world.advance(0, frame);
  assert.equal(scene.people[member.id].walking, false);
  assert.equal(scene.lit, false);
});
