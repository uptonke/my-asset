import assert from 'node:assert/strict';
import { test } from 'node:test';
import { liftLanding } from '../assets/hq/office.mjs';
import { elevator, point, separate, travel } from '../assets/hq/routes.mjs';

test('one shared car boards two at most, clears the exit and serves both floors in order', () => {
  const lift = elevator();
  const { x, z } = liftLanding;
  const people = [point(1, x + 0.5, z), point(1, x + 0.5, z - 0.5), point(1, x + 0.9, z), point(2, x + 0.4, z)];
  const goals = people.map((p, i) => point(3 - p.floorId, x + 1.5, z - 0.5 + i * 0.4));
  const entered = new Set();
  const finished = new Set();
  let peak = 0;
  for (let tick = 0; tick < 1200; tick++) {
    lift.advance(1 / 30);
    for (const [i, p] of people.entries()) {
      if (travel(p, goals[i], 1 / 30, lift)) finished.add(i);
      if (p.ride) entered.add(i);
    }
    const riders = people.filter((p) => p.ride);
    peak = Math.max(peak, riders.length);
    assert.ok(riders.every((p) => p.floorId === null && p.ride.to === riders[0].ride.to));
  }
  assert.equal(peak, 2);
  assert.deepEqual([...entered], [0, 1, 2, 3]);
  assert.equal(finished.size, 4);
});

test('a change of destination releases a waiting place', () => {
  const lift = elevator();
  const { x, z } = liftLanding;
  const p = point(2, x + 0.5, z);
  travel(p, point(1, x + 1, z), 1 / 30, lift);
  assert.equal(p.queue, 1);
  travel(p, point(2, x + 1.5, z), 1 / 30, lift);
  assert.equal(p.queue, 0);
  assert.ok(!p.ride);
});

test('approaching walkers pass each other without displacing stationary or other-floor actors', () => {
  const a = point(1, -3, -1), b = point(1, 3, -1);
  const seat = point(1, 1, -1), upstairs = point(2, -2, -1);
  const people = [a, b, seat, upstairs];
  for (let i = 0; i <= 150; i++) {
    a.x = i / 25 - 3;
    b.x = -a.x;
    a.z = b.z = -1;
    a.walking = b.walking = true;
    separate(people, 1 / 30);
    for (const [p, q] of [[a, b], [a, seat], [b, seat]]) {
      assert.ok(Math.hypot(p.x - q.x, p.z - q.z) >= 0.6);
    }
  }
  assert.ok(Math.abs(a.x - 3) < 0.01);
  assert.ok(Math.abs(b.x + 3) < 0.01);
  assert.deepEqual(seat, point(1, 1, -1));
  assert.deepEqual(upstairs, point(2, -2, -1));
});
