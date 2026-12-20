import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ambient, life, onDuty, partners, signals } from '../assets/hq/life.mjs';
import { floorOf, liftLanding, staff } from '../assets/hq/office.mjs';
import { point, route, travel } from '../assets/hq/routes.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

test('all employee bases connect to the lift and every task has another employee as partner', () => {
  assert.deepEqual(
    ambient.map((a) => a.kind),
    ['reception', 'guard', 'cleaner', 'cat']
  );
  assert.ok(!staff.some((a) => ambient.some((n) => n.name === a.name)));
  for (const a of staff) {
    const id = floorOf(a.room).id;
    assert.ok(route(point(id, a.x, a.z), { ...liftLanding, floorId: id }).length);
    assert.equal(partners[a.id].length, a.jobs.length);
    for (const other of partners[a.id]) assert.ok(staff[other] && other !== a.id);
  }
});

test('changing destination during a ride preserves the trip and exits before returning', () => {
  const p = { ...liftLanding, floorId: 1 };
  const home = point(1, -8, 1);
  let trips = 0;
  for (let i = 0; i < 600; i++) {
    const before = { ...p };
    const arrived = travel(p, trips ? home : point(2, 3, 0), 1 / 30);
    if (!before.ride && p.ride) trips++;
    if (p.ride) assert.equal(p.floorId, null);
    assert.ok(Math.hypot(p.x - before.x, p.z - before.z) < 0.081);
    if (arrived) break;
  }
  assert.equal(trips, 2);
  assert.equal(p.floorId, 1);
  assert.equal(p.x, home.x);
  assert.equal(p.z, home.z);
});

test('only explicit assignments affect guard duty, including the wait-time override', () => {
  const sim = simulation();
  assert.equal(signals(sim.read(200).agents, 200).pendingCount, 0);
  for (const id of [0, 1, 2, 3, 4]) {
    assert.ok(sim.act(0, sim.read(0).agents[id], 'assign', 1));
    assert.ok(sim.act(0, sim.read(0).agents[id], 'submit'));
  }
  const demand = (t) => signals(sim.read(t).agents, t);
  assert.equal(demand(0).pendingCount, 5);
  assert.ok(onDuty(false, demand(0)));
  assert.ok(sim.act(1, sim.read(1).agents[0], 'approve'));
  assert.ok(onDuty(true, demand(1)));
  assert.ok(!onDuty(false, demand(1)));
  assert.ok(sim.act(1, sim.read(1).agents[1], 'approve'));
  assert.ok(!onDuty(true, demand(1)));
  assert.ok(onDuty(false, demand(180)));
});

test('manual discussion, desk work, approval and return use the same simulation clock', () => {
  const sim = simulation(),
    world = life();
  const read = (t) => world.advance(t, sim.read(t));
  assert.equal(read(0).lit, false);
  assert.ok(sim.act(0, sim.read(0).agents[13], 'assign', 1));
  const seen = new Set();
  for (let i = 0; i <= 320; i++) {
    const t = i / 4;
    const s = read(t);
    const p = s.people[13];
    if (p.ride) seen.add('lift');
    if (p.chat && p.floorId === 2) seen.add('talk');
    if (p.active && p.floorId === 1) seen.add('work');
    if (t === 70) {
      assert.equal(p.floorId, 2);
      assert.equal(p.walking, false);
      assert.ok(sim.act(t, sim.read(t).agents[13], 'approve'));
    }
  }
  assert.deepEqual([...seen], ['lift', 'talk', 'work']);
  assert.equal(read(89).people[13].floorId, 1);
  assert.equal(read(89).people[13].marker, false);
  assert.equal(read(110).meeting, '總經晨會');
  assert.equal(read(180).lit, false);
});

test('ambient schedules are deterministic, pause-safe and use simulation night', () => {
  const sim = simulation();
  const walk = () => {
    const world = life();
    for (let t = 0; t <= 210; t += 2) world.advance(t, sim.read(t));
    const prior = structuredClone(world.scene.extras);
    const frozen = world.advance(210, sim.read(210));
    assert.deepEqual(
      frozen.extras.map((a) => [a.x, a.z, a.floorId]),
      prior.map((a) => [a.x, a.z, a.floorId])
    );
    assert.equal(frozen.extras[2].floorId, 2);
    return prior;
  };
  assert.deepEqual(walk(), walk());
  assert.equal(life(3150).scene.night, true);
  assert.equal(life(8640).scene.night, false);
});

test('legacy checkpoint remaps Elle and Sofia without assigning Liv tasks to them', () => {
  const records = [11, 14, 16].map((id, i) => ({
    id,
    stopped: 0,
    history: [{ kind: 'assign', at: 0, serial: i + 1, job: 1 }],
  }));
  const sim = simulation(JSON.stringify({ seconds: 23, records }));
  const { agents } = sim.read(23);
  assert.deepEqual(
    agents.filter((a) => a.revision).map((a) => a.name),
    ['Elle Reed', 'Sofia Diaz']
  );
  assert.equal(agents[11].state, 'Awaiting approval');
  assert.deepEqual(simulation(sim.save(23)).read(23), sim.read(23));
});
