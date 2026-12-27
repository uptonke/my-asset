import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { test } from 'node:test';
import { projectMonitor, readMonitor, unknown } from '../assets/hq/monitor.mjs';
import { publicTask } from '../assets/hq/tasks.mjs';
import { reportView, reviewHistory } from '../assets/hq/review.mjs';
import { reasons, simulation } from '../assets/hq/workflow.mjs';

const [idle, running, done] = JSON.parse(execFileSync('python3', ['-c',
  "import runpy; runpy.run_path('tests/hq_monitor_cases.py')"], { encoding: 'utf8' }));
const read = (data, live) => readMonitor(new Blob([JSON.stringify(data)]), live, data.at);

test('only verified completed briefs appear with evidence from the same run', async () => {
  for (const live of [true, false]) {
    const monitor = await read(done, live);
    const task = publicTask(monitor, null, done.at);
    const view = reportView(monitor, task);
    assert.equal(view.source, live ? 'live' : 'stale');
    assert.equal(view.brief, monitor.run.brief);
    assert.equal(view.pin, done.run.pin);
    assert.deepEqual(view.timeline.map(e => e.type), ['RUN_STARTED', 'SOURCE_CHECKED', 'RUN_COMPLETED']);
    assert.equal(view.marketDate, '2025-01-02');
    assert.equal(reportView(monitor, { ...task, runId: 'different' }), null);
  }
});

test('partial, expired and unknown runs leave no report or evidence', async () => {
  for (const data of [idle, running]) {
    const monitor = await read(data, true);
    assert.equal(reportView(monitor, publicTask(monitor, null, data.at)), null);
  }
  const complete = await read(done, true);
  assert.equal(reportView(complete, publicTask(complete, null, done.at + 15001)), null);
  assert.equal(reportView(unknown, publicTask(unknown)), null);
});

test('simulated review history preserves reasons and decision order, without monitor events', async () => {
  const sim = simulation();
  const monitor = await read(done, false);
  const agents = () => projectMonitor(sim.read(0), monitor).agents;
  assert.deepEqual(reviewHistory(agents()), []);
  for (const [action, choice] of [['return', 1], ['submit'], ['approve']])
    assert.ok(sim.act(0, agents()[13], action, choice));
  const history = reviewHistory(agents());
  assert.deepEqual(history.map(e => e.kind), ['approve', 'return']);
  assert.ok(history[1].note.includes(reasons[1]));
  assert.ok(history.every(e => e.id === 13));
});
