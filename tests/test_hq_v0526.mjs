import assert from 'node:assert/strict';
import { test } from 'node:test';
import { frameMeter, nextScale, placeSignal, preferences } from '../assets/hq/display.mjs';
import { life } from '../assets/hq/life.mjs';
import { taipeiClock } from '../assets/hq/office.mjs';
import { simulation } from '../assets/hq/workflow.mjs';

test('multi-agent cross-floor rush queues in order, caps elevator riders at 2, and avoids deadlocks or NaN coordinates', () => {
  const sim = simulation();
  const world = life(sim.start);
  const meetingWall = taipeiClock(Date.parse('2026-12-29T01:31:00Z')); // 09:31 Taipei morning meeting (2F -> 1F rush)
  let t = sim.start;
  const initial = sim.read(t, meetingWall);
  // Assign additional cross-floor tasks to stress elevator + crowd separation simultaneously
  for (const id of [1, 2, 4, 6, 8, 13]) {
    sim.act(t, initial.agents[id], 'assign', 2, meetingWall);
  }
  let sawQueue = false;
  let sawRide = false;
  let maxRiders = 0;
  let maxQueue = 0;
  for (let i = 0; i < 2400; i++) {
    t += 1 / 30;
    const frame = sim.read(t, meetingWall);
    const scene = world.advance(t, frame, meetingWall);
    assert.equal(scene.people.length, 16);
    const riders = scene.people.filter((p) => p.ride);
    maxRiders = Math.max(maxRiders, riders.length);
    assert.ok(riders.length <= 2, 'elevator car must hold at most 2 riders');
    for (const [id, p] of scene.people.entries()) {
      assert.ok(Number.isFinite(p.x) && Number.isFinite(p.z), `agent ${id} coordinates must remain finite`);
      assert.ok(p.ride ? p.floorId === null : p.floorId === 1 || p.floorId === 2, `agent ${id} floor/ride invariant`);
      if (p.queue > 0) {
        sawQueue = true;
        maxQueue = Math.max(maxQueue, p.queue);
        assert.equal(p.label, '候梯中 · 第 ' + p.queue + ' 位');
      }
      if (p.ride) {
        sawRide = true;
        assert.equal(p.label, '搭乘中');
      }
      if (frame.agents[id].monitor) {
        assert.ok(!p.queue && !p.ride, 'monitor agent must never queue or ride simulated elevator');
      }
    }
  }
  assert.equal(sawQueue, true, 'cross-floor rush must exercise elevator queue');
  assert.equal(sawRide, true, 'cross-floor rush must exercise elevator rides');
  assert.ok(maxRiders >= 1 && maxRiders <= 2);
  assert.ok(maxQueue >= 1);
});

test('placeSignal keeps all 3D signals non-overlapping with room pins and each other across desktop and mobile bounds', () => {
  for (const view of [
    { width: 1440, top: 111, bottom: 799, half: 54, scale: 42 },
    { width: 390, top: 95, bottom: 708, half: 33, scale: 28 },
  ]) {
    const pins = [
      { x: 160, y: 260 },
      { x: 320, y: 310 },
      { x: 220, y: 460 },
    ];
    const placed = [];
    const hits = [
      { x: 165, y: 285 },
      { x: 168, y: 290 },
      { x: 215, y: 340 },
      { x: 225, y: 344 },
      { x: 315, y: 420 },
      { x: 120, y: 510 },
    ];
    for (const [idx, hit] of hits.entries()) {
      const pos = placeSignal(hit, idx === 0, view, pins, placed);
      if (!pos) continue;
      assert.ok(pos.x >= pos.radius && pos.x <= view.width - pos.radius, 'signal stays inside horizontal viewport');
      assert.ok(pos.y >= view.top && pos.y <= view.bottom, 'signal stays inside vertical safe bounds');
      for (const pin of pins) {
        assert.ok(
          Math.abs(pin.x - pos.x) >= view.half + pos.radius || Math.abs(pin.y - pos.y) >= 42,
          'signal must not collide with any room pin'
        );
      }
      for (const other of placed) {
        assert.ok(
          Math.abs(other.x - pos.x) >= other.radius + pos.radius || Math.abs(other.y - pos.y) >= 30,
          'signal must not collide with another signal'
        );
      }
      placed.push(pos);
    }
    assert.ok(placed.length >= 1 && placed.length <= hits.length);
  }
});

test('display preferences and auto quality meter respect reduced-motion reset and step-down floor', () => {
  const cleaned = preferences({ mode: '3d', quality: 'Auto', reduced: undefined, speed: 4, extra: 'drop' });
  assert.deepEqual(cleaned, { mode: '3d', quality: 'Auto', speed: 4 });
  assert.equal('reduced' in cleaned, false);

  assert.equal(nextScale(1, 20), 1);
  assert.equal(nextScale(1, 35), 0.85);
  assert.equal(nextScale(0.85, 35), 0.7);
  assert.equal(nextScale(0.7, 35), 0.6);
  assert.equal(nextScale(0.6, 80), 0.6);

  const meter = frameMeter();
  assert.equal(meter(0), undefined);
  assert.equal(meter(16), undefined);
  assert.equal(meter(32), undefined);
  assert.equal(meter(500), undefined);
  assert.equal(meter(900), undefined);
  const avg = meter(1100);
  assert.ok(typeof avg === 'number' && avg > 300);
});
