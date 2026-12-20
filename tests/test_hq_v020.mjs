import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { staff, rooms, snapshot } from '../assets/hq/office.mjs';

const read = (p) => readFileSync(new URL('../' + p, import.meta.url), 'utf8');
const workflows = () => import('../assets/hq/workflow.mjs');
const kai = staff.find((a) => a.name === 'Kai Wong').id;
const elle = staff.find((a) => a.name === 'Elle Reed').id;

test('HQ and Terminal have relative links in both headers with no session or query forwarding', () => {
  for (const [page, destination] of [
    ['index', 'hq'],
    ['hq', 'index'],
  ]) {
    const header = read(page + '.html').match(/<header[\s\S]*?<\/header>/)[0];
    assert.ok(header.includes('href="./' + destination + '.html"'), page);
  }
  assert.match(read('hq.html'), /<html lang="zh-Hant-TW">/);
});

test('each job offers three distinct role-specific assignments and a review criterion', () => {
  const titles = new Set();
  for (const r of rooms) for (const text of [r.name, r.label]) assert.match(text, /\p{Script=Han}/u);
  for (const a of staff) {
    assert.match(a.role, /\p{Script=Han}/u);
    assert.equal(a.jobs.length, 3);
    for (const job of a.jobs) {
      assert.match(job.title, /\p{Script=Han}/u);
      assert.match(job.check, /\p{Script=Han}/u);
      titles.add(job.title);
    }
  }
  assert.equal(titles.size, 48);
  assert.match(staff[kai].task, /測試/);
  assert.match(staff[elle].task, /權限/);
});

test('pending decisions and blocked work cannot time out into completion', () => {
  for (const t of [0, 15, 3600, 86400]) {
    const { agents } = snapshot(t);
    assert.equal(agents[kai].state, 'Awaiting approval');
    assert.equal(agents[elle].state, 'Blocked');
    assert.match(agents[elle].recent[0].note, /權限/);
    assert.ok(agents[kai].progress < 100);
  }
});

test('return with reason, revise, resubmit, approve and assign leave ordered, bounded history', async () => {
  const { simulation, reasons } = await workflows();
  const sim = simulation();
  const agent = (t) => sim.read(t).agents[kai];
  const decision = agent(0);
  assert.equal(sim.act(0, decision, 'return', 1), true);
  assert.equal(agent(0).state, 'Working');
  assert.match(agent(0).recent[0].note, new RegExp(reasons[1]));
  assert.equal(sim.act(0, decision, 'approve'), false);
  assert.equal(agent(9).state, 'Reviewing');
  assert.equal(agent(15).state, 'Awaiting approval');
  assert.equal(sim.act(15, decision, 'approve'), false);
  assert.equal(sim.act(15, agent(15), 'approve'), true);
  assert.equal(agent(15).progress, 100);
  assert.equal(agent(3600).state, 'Completed');
  assert.equal(sim.act(3600, agent(3600), 'approve'), false);
  assert.equal(sim.act(3600, agent(3600), 'assign', 1), true);
  assert.equal(agent(3600).task, staff[kai].jobs[1].title);
  assert.equal(agent(3600).progress, 0);
  assert.equal(agent(3600).recent[1].task, staff[kai].task);
  assert.equal(agent(3600).recent[1].state, 'Completed');
  assert.equal(sim.read(3600).events[0].id, kai);
  assert.equal(agent(3650).state, 'Awaiting approval');
});

test('all roles accept local assignments, with manual submission while paused', async () => {
  const { simulation } = await workflows();
  const sim = simulation();
  for (const { id } of staff) {
    const get = () => sim.read(10).agents[id];
    assert.ok(sim.act(10, get(), 'assign', 2));
    assert.ok(sim.act(10, get(), 'submit'));
    assert.ok(sim.act(10, get(), 'approve'));
    assert.equal(get().state, 'Completed');
    assert.equal(get().recent[0].kind, 'approve');
    assert.equal(sim.read(10).events[0].id, id);
  }
  assert.equal(sim.read(10).events.length, 40);
  assert.ok(sim.read(15).agents.every((a) => a.recent.length === 4));
});

test('blocked work can resume, invalid commands, stale actors and catalog indices are rejected', async () => {
  const { simulation } = await workflows();
  const sim = simulation();
  const initial = sim.read(0);
  for (const [id, cmd, arg] of [
    [elle, 'approve'],
    [elle, 'return', 0],
    [kai, 'resolve'],
    [kai, 'return', -1],
    [kai, 'return'],
    [kai, 'assign', '1'],
    [kai, 'assign', 3],
    [kai, 'assign', 0],
    [kai, 'publish'],
  ]) {
    assert.equal(sim.act(0, initial.agents[id], cmd, arg), false);
  }
  assert.deepEqual(sim.read(0), initial);
  assert.ok(sim.act(0, initial.agents[elle], 'resolve'));
  assert.equal(sim.read(0).agents[elle].state, 'Working');
  assert.equal(sim.read(30).agents[elle].state, 'Awaiting approval');
});

test('tab resume keeps fixture IDs only and rejects corrupt, unbounded or impossible data', async () => {
  const { simulation } = await workflows();
  const sim = simulation();
  for (let t = 0; t < 200; t++) {
    const current = sim.read(t).agents[kai];
    assert.ok(sim.act(t, current, 'assign', (t + 1) % 3));
  }
  const saved = sim.save(200);
  assert.ok(saved.length < 2048);
  assert.doesNotMatch(saved, /Kai|Wong|[\u4e00-\u9fff]/);
  assert.deepEqual(simulation(saved).read(200), sim.read(200));
  for (const bad of ['{', 'null', '{}', '[]', 'x'.repeat(65537), saved.replace('assign', 'publish')]) {
    assert.deepEqual(simulation(bad).read(0), snapshot(0));
  }
});

test('every original activity has a localized status, note and matching assignment', async () => {
  const { stateName } = await import('../assets/hq/office.mjs');
  for (let t = 0; t < 120; t += 2) {
    for (const a of snapshot(t).agents) {
      for (const event of a.recent) {
        assert.match(stateName[event.state], /\p{Script=Han}/u);
        assert.match(event.note, /\p{Script=Han}/u);
        assert.equal(event.task, a.task);
      }
    }
  }
});

test('checkpoints cannot inject arbitrary content or roll time behind a decision', async () => {
  const { simulation } = await workflows();
  const sim = simulation();
  assert.ok(sim.act(10, sim.read(10).agents[kai], 'return', 1));
  assert.throws(() => sim.read(9), RangeError);
  const saved = JSON.parse(sim.save(10));
  const order = saved.records[0].history[0];
  order.note = '<script>untrusted</script>';
  const restored = simulation(JSON.stringify(saved));
  assert.deepEqual(restored.read(10), sim.read(10));
  assert.doesNotMatch(restored.save(10), /untrusted/);
  for (const bad of [{ job: 50 }, { at: 11 }, { reason: -1 }, { serial: 0 }]) {
    const copy = structuredClone(saved);
    Object.assign(copy.records[0].history[0], bad);
    assert.deepEqual(simulation(JSON.stringify(copy)).read(0), snapshot(0));
  }
});
