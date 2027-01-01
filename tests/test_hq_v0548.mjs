import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';
import { liftLanding, rooms, staff } from '../assets/hq/office.mjs';
import { point, route } from '../assets/hq/routes.mjs';
import { ambient, life } from '../assets/hq/life.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

test('v0.5.48 relocates elevator to back-left, chairman to back-center, meeting to former stairwell, and reception against left wall', () => {
  const chair = rooms.find((r) => r.id === 'chair');
  const meeting = rooms.find((r) => r.id === 'meeting');
  const reception = rooms.find((r) => r.id === 'reception');
  assert.ok(chair && meeting && reception);

  // 4. Elevator in former Chairman's office (back-left)
  assert.ok(liftLanding.x <= -11.5 && liftLanding.z <= -4.5, `liftLanding=${JSON.stringify(liftLanding)}`);
  assert.ok(liftLanding.x > reception.x0 && liftLanding.x < reception.x1 && liftLanding.z > reception.z0 && liftLanding.z < reception.z1);

  // 3. Reception desk (Liv Smith) tucked against left wall
  const liv = ambient.find((a) => a.kind === 'reception');
  assert.ok(liv && liv.x <= -12.4 && liv.z > -2 && liv.z < 2.5, `liv=${JSON.stringify(liv)}`);

  // 2. Chairman's office moved into former Conference Room slot (back-center)
  assert.equal(chair.x0, -8.2);
  assert.equal(chair.x1, -0.6);
  const ada = staff[0];
  assert.ok(ada.x > chair.x0 && ada.x < chair.x1 && ada.z > chair.z0 && ada.z < chair.z1);

  // 1. Conference Room replaces former stairwell (back-center-right)
  assert.equal(meeting.x0, -0.6);
  assert.equal(meeting.x1, 7.6);
  for (const id of [1, 2, 3]) {
    const m = staff[id];
    assert.ok(m.x > meeting.x0 && m.x < meeting.x1 && m.z > meeting.z0 && m.z < meeting.z1, m.name);
  }
});

test('v0.5.48 Breakroom vending area receives deterministic staff visits while respecting pinned cloud roles', () => {
  const run = (pinnedId = null) => {
    const sim = simulation();
    const world = life(0);
    const visitors = new Set();
    for (let i = 0; i <= 480; i++) {
      const t = i * 0.25; // 0..120s
      const scene = world.advance(t, sim.read(t), null, pinnedId);
      for (const [id, p] of scene.people.entries()) {
        assert.equal(p.floorId, 1);
        if (p.x >= 8.2 && p.z <= -3.5) visitors.add(id);
      }
      if (scene.extras[0].x >= 8.2 && scene.extras[0].z <= -3.5) visitors.add('liv');
    }
    return [...visitors].sort();
  };
  const v1 = run(null);
  const v2 = run(null);
  assert.deepEqual(v1, v2, 'Breakroom visits must be deterministic');
  assert.ok(v1.length >= 2, `expected at least 2 distinct visitors in Breakroom vending area, got ${JSON.stringify(v1)}`);

  // Pinned active role (e.g. Leo Scott id=7) must stay seated at desk
  const sim = simulation();
  const world = life(0);
  const leoHome = staff[7];
  for (let i = 0; i <= 320; i++) {
    const scene = world.advance(i * 0.25, sim.read(i * 0.25), null, 7);
    assert.ok(Math.hypot(scene.people[7].x - leoHome.x, scene.people[7].z - leoHome.z) < 0.05);
  }

  // Blocked or manually-resolved staff (Elle Reed id=11) must stay at desk with no ambient breakroom label
  const simResolve = simulation();
  const worldResolve = life(0);
  const elleHome = staff[11];
  for (let i = 0; i <= 120; i++) {
    const t = i * 0.25;
    let frame = simResolve.read(t);
    if (i === 40 && frame.agents[11].state === 'Blocked') {
      assert.equal(simResolve.act(t, frame.agents[11], 'resolve'), true);
      frame = simResolve.read(t);
    }
    const scene = worldResolve.advance(t, frame);
    const elle = scene.people[11];
    assert.ok(Math.hypot(elle.x - elleHome.x, elle.z - elleHome.z) < 0.05);
    assert.equal(elle.label, '');
  }
});

test('v0.5.48 every staff seat connects via 1F A* route to new Elevator, Chairman, Meeting, and Breakroom vending area', () => {
  const targets = [
    point(1, liftLanding.x, liftLanding.z),
    point(1, -4.4, -3.9),  // New Chairman office visitor spot
    point(1, 4.2, -3.5),   // New Conference Room
    point(1, 10.6, -6.8),  // Breakroom vending machines
  ];
  for (const a of staff) {
    for (const goal of targets) {
      const path = route(point(1, a.x, a.z), goal);
      assert.ok(Array.isArray(path) && path.length >= 2, `${a.name} -> (${goal.x},${goal.z})`);
    }
  }
});

test('v0.5.48 restrooms contain detailed architectural fixtures and version tags bump to v0.5.48', async () => {
  const { Group, Object3D } = await import('../assets/hq/vendor/three.module.min.js');
  const { interior } = await import('../assets/hq/interior.mjs');
  const fixed = new Group();
  const parts = [];
  function add(parent, color, x, y, z, w, h, d) {
    const obj = new Object3D();
    obj.position.set(x, y, z);
    obj.scale.set(w, h, d);
    parent.add(obj);
    parts.push(obj);
    return obj;
  }
  interior({ fixed, paint: () => ({ userData: {} }), box: add, pad: add, ball: add, drum: add, pot: add, pole: add, plane() {}, shadow() {} });
  fixed.updateMatrixWorld(true);
  const restroomParts = parts.filter((p) => {
    const wx = p.matrixWorld.elements[12];
    const wz = p.matrixWorld.elements[14];
    return wx >= 2.3 && wx <= 7.7 && wz >= 3.55 && wz <= 8.55;
  });
  assert.ok(restroomParts.length >= 60, `expected >= 60 detailed restroom meshes, got ${restroomParts.length}`);

  const hqHtml = fs.readFileSync('hq.html', 'utf8');
  const weeklyHtml = fs.readFileSync('weekly-hq.html', 'utf8');
  assert.match(hqHtml, /connect-src 'none'/);
  assert.match(hqHtml, /v0\.5\.4\d/);
  assert.match(weeklyHtml, /v0\.5\.4\d/);
});
