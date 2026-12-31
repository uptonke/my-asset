import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';
import { floors, floorOf, floorQueues, liftLanding, rooms, staff, position, snapshot } from '../assets/hq/office.mjs';
import { point, route } from '../assets/hq/routes.mjs';
import { life } from '../assets/hq/life.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

test('single-floor Office layout consolidates all 10 rooms and 16 staff onto 1F', () => {
  assert.equal(floors.length, 1);
  assert.equal(floors[0].id, 1);
  assert.equal(floors[0].rooms.length, 10);
  assert.equal(new Set(floors[0].rooms).size, 10);
  assert.equal(rooms.length, 10);
  assert.equal(staff.length, 16);

  for (const r of rooms) {
    assert.equal(floorOf(r.id)?.id, 1, `room ${r.id} must be on 1F`);
  }
  const snap = snapshot(0);
  for (const a of snap.agents) {
    const r = rooms.find((room) => room.id === a.room);
    assert.ok(r, a.room);
    assert.ok(a.x > r.x0 && a.x < r.x1 && a.z > r.z0 && a.z < r.z1, `${a.name} (${a.x},${a.z}) inside ${r.id}`);
  }
  const queues = floorQueues(snap.agents.map((a) => ({ ...a, state: 'Awaiting approval' })));
  assert.equal(queues.get(floors[0]).pending.length, 16);
});

test('every staff member connects via 1F A* route to Reception/Lift, Conference Room, Chairman Office, and Annex', () => {
  const waypoints = [
    point(1, liftLanding.x, liftLanding.z),
    point(1, -11.1, -3.8), // Chairman office visitor spot
    point(1, -3.3, -3.5),  // Conference room
    point(1, 5.0, -1.0),   // Kitchen corridor
    point(1, 8.5, -1.0),   // Annex entrance
    point(1, 9.0, 5.5),    // Audit corner aisle
  ];
  for (const a of staff) {
    const start = point(1, a.x, a.z);
    for (const goal of waypoints) {
      const path = route(start, goal);
      assert.ok(Array.isArray(path) && path.length >= 2, `${a.name} must reach (${goal.x},${goal.z})`);
    }
  }
});

test('1F life simulation keeps all 16 staff and 4 ambient actors on floor 1 with finite coordinates and working Q-12 handoffs', () => {
  const sim = simulation();
  const world = life(0);
  const cioId = 4;
  const croId = 6;
  const croHome = staff[croId];
  let walked = false;
  let reachedCro = false;

  for (let i = 0; i <= 120; i++) {
    const t = i * 0.25;
    const frame = sim.read(t);
    const scene = world.advance(t, frame, null, croId, { from: cioId, to: croId });
    for (const p of [...scene.people, ...scene.extras]) {
      assert.equal(p.floorId, 1, 'all actors stay strictly on 1F');
      assert.ok(!p.ride && !p.queue, 'no elevator ride or queue on single-floor HQ');
      assert.ok(Number.isFinite(p.x) && Number.isFinite(p.z), 'finite coordinates');
    }
    const cio = scene.people[cioId];
    if (cio.walking) walked = true;
    if (Math.hypot(cio.x - croHome.x, cio.z - croHome.z) < 2.6 && cio.chat) reachedCro = true;
  }
  assert.equal(walked, true, 'CIO walks across 1F bullpen to CRO');
  assert.equal(reachedCro, true, 'CIO reaches CRO for 1F baton handoff');
});

test('1F ops corridor walkers stay smoothly separated without teleporting', () => {
  const walkers = staff.filter((a) => a.route);
  assert.equal(walkers.length, 2);
  for (let i = 0; i < 600; i++) {
    const [a, b] = walkers.map((w) => {
      const p = position(w, i / 10);
      const prev = position(w, Math.max(0, i - 1) / 10);
      assert.ok(Math.hypot(p.x - prev.x, p.z - prev.z) <= 0.19);
      return p;
    });
    assert.ok(Math.hypot(a.x - b.x, a.z - b.z) > 0.95);
  }
});

test('HQ v0.5.47 preserves offline CSP and updates version tags consistently', () => {
  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');
  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /v0\.5\.4\d/);
  assert.match(weeklyHtml, /v0\.5\.4\d/);
});
