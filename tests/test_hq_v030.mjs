import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { projectMonitor, readMonitor, unknown } from '../assets/hq/monitor.mjs';
import { publicTask, simulationTasks } from '../assets/hq/tasks.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

const [idle, running, done] = JSON.parse(execFileSync('python3', ['-c',
  "import runpy; runpy.run_path('tests/hq_monitor_cases.py')"], { encoding: 'utf8' }));
const read = (data, live = true) => readMonitor(new Blob([JSON.stringify(data)]), live, data.at);

test('the public task reports executor events, never simulated percentages', async () => {
  assert.equal(publicTask(unknown).source, 'unknown');
  const ready = await read(idle);
  assert.equal(publicTask(ready, null, idle.at).stage, '尚無執行紀錄');
  const active = await read(running);
  const current = publicTask(active, null, running.at);
  assert.equal(current.source, 'live');
  assert.equal(current.stage, '開始執行');
  assert.equal(current.runId, running.runId);
  assert.ok(!('progress' in current));
  const complete = await read(done);
  assert.equal(publicTask(complete, null, done.at).stage, '已發布');
  const replay = publicTask(await read(done, false));
  assert.equal(replay.source, 'stale');
  assert.equal(replay.label, '紀錄回放');
  for (const monitor of [active, unknown]) {
    const expired = publicTask(monitor, running.at, running.at + 15001);
    assert.equal(expired.source, 'stale');
    assert.ok(!expired.runId && !expired.stage);
  }
  assert.equal(publicTask(unknown, running.at, running.at + 10).source, 'unknown');
  assert.equal(publicTask({ ...unknown, label: '資料不可驗證' }, running.at, running.at + 16000).source, 'unknown');
});

test('the simulation list excludes the monitor and follows manual assignments', async () => {
  const sim = simulation();
  const monitor = await read(running);
  const frame = () => projectMonitor(sim.read(0), monitor).agents;
  assert.equal(simulationTasks(frame()).length, 15);
  assert.equal(simulationTasks(frame(), 'assigned').length, 0);
  assert.ok(sim.act(0, frame()[13], 'assign', 1));
  assert.deepEqual(simulationTasks(frame(), 'assigned').map(a => a.id), [13]);
  assert.ok(sim.act(0, frame()[13], 'submit'));
  assert.equal(simulationTasks(frame(), 'Awaiting approval').find(a => a.id === 13).progress, 98);
  assert.ok(simulationTasks(frame()).every(a => !a.monitor));
});
