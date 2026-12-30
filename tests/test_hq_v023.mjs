import assert from 'node:assert/strict';
import { test } from 'node:test';
import { characters } from '../assets/hq/people.mjs';
import { group } from '../assets/hq/kit.mjs';
import { assignmentDuration, simulation } from '../assets/hq/workflow.mjs';

// Drive the real joints with transform nodes only. No GPU or texture fixtures.
function stage() {
  const part = (parent, color, x, y, z) => group(parent, x, y, z);
  return characters({
    live: group(),
    box: part,
    pad: part,
    ball: part,
    oval: part,
    pole: part,
    shadow: part,
    update() {},
  });
}
function pose({ head, torso, limbs, eyes, mouth }) {
  return [
    head.rotation.x,
    head.rotation.y,
    head.rotation.z,
    torso.rotation.x,
    ...limbs.map((l) => l.elbow.rotation.x),
    eyes[0].scale.y,
    mouth.scale.y,
  ];
}
test('4x advances work but not the cadence of a held posture', () => {
  const sim = simulation(),
    slow = stage(),
    fast = stage();
  for (let i = 0; i < 31; i++) {
    slow.animate(i / 30, sim.read(i / 30), false, 1 / 30);
    fast.animate((i * 4) / 30, sim.read((i * 4) / 30), false, 1 / 30);
    assert.deepEqual(pose(slow.actors[13]), pose(fast.actors[13]));
  }
});
test('a coordinator plants both feet at the end of the aisle, even with a stale UI sample', () => {
  const sim = simulation(),
    scene = stage();
  scene.animate(11, sim.read(10.9), false, 1 / 30);
  const a = scene.actors[15];
  assert.ok(Math.abs(a.root.position.x - 6.8) < 1e-6);
  for (const leg of a.limbs) assert.ok(Math.abs(leg.thigh.rotation.x) < 1e-6 && Math.abs(leg.shin.rotation.x) < 1e-6);
});
test('reduced motion holds a neutral face and steady hands between task changes', () => {
  const sim = simulation(),
    scene = stage();
  scene.animate(0, sim.read(0), true, 0);
  const first = pose(scene.actors[13]);
  scene.animate(5, sim.read(5), true, 0);
  assert.deepEqual(pose(scene.actors[13]), first);
});
test('restoring an approved task never replays the approval nod', () => {
  const sim = simulation();
  assert.ok(sim.act(0, sim.read(0).agents[13], 'approve'));
  const restored = simulation(sim.save(0.7)),
    scene = stage();
  scene.animate(0.7, restored.read(0.7), false, 0);
  assert.ok(Math.abs(scene.actors[13].head.rotation.x) < 0.15);
});

test('one presenter at a time, listeners turn to the speaker and a solo attendee prepares', async () => {
  const { activity, speaker } = await import('../assets/hq/activity.mjs');
  const sim = simulation(),
    scene = stage();
  let frame = sim.read(110);
  const lead = speaker(frame);
  const { life } = await import('../assets/hq/life.mjs');
  const world = life(90);
  const room = world.advance(110, frame);
  assert.ok(room.lit);
  scene.animate(110, frame, false, 0, room);
  assert.equal(frame.agents.filter((a) => activity(a, lead)[1] === 'talk').length, 1);
  for (const a of frame.agents.filter((a) => a.room === 'meeting' && a !== lead)) {
    assert.equal(activity(a, lead)[1], 'listen');
    const actor = scene.actors[a.id];
    const listener = room.people[a.id];
    assert.ok(actor.head.rotation.y * (room.people[lead.id].x - listener.x) * Math.cos(listener.yaw) > 0);
    assert.equal(actor.mouth.scale.y, 0.018);
  }
  assert.ok(sim.act(110, lead, 'assign', 1));
  frame = sim.read(110);
  assert.notEqual(speaker(frame).id, lead.id);
  assert.ok(sim.act(110, speaker(frame), 'assign', 1));
  frame = sim.read(110);
  assert.equal(speaker(frame), undefined);
  assert.equal(
    activity(
      frame.agents.find((a) => a.state === 'Attending meeting'),
      undefined
    )[1],
    'read'
  );
});

test('each fresh decision starts its own brief response and paused redraws hold the pose', () => {
  for (const [id, kind, choice, check] of [
    [13, 'approve', undefined, (a) => a.head.rotation.x > 0.26],
    [13, 'return', 0, (a) => a.head.rotation.z < -0.15],
    [11, 'resolve', undefined, (a) => a.head.rotation.x > 0.3],
    [15, 'assign', 1, (a) => a.head.rotation.y > 0.24],
    [13, 'submit', undefined, (a) => a.limbs[1].elbow.rotation.x < -1.55],
  ]) {
    const sim = simulation(),
      scene = stage();
    if (kind === 'submit') assert.ok(sim.act(0, sim.read(0).agents[id], 'assign', 1));
    scene.animate(0, sim.read(0), false, 0);
    assert.ok(sim.act(0, sim.read(0).agents[id], kind, choice));
    scene.animate(0, sim.read(0), false, 0);
    const actor = scene.actors[id];
    for (let i = 1; i <= 23; i++) scene.animate(i / 30, sim.read(i / 30), false, 1 / 30);
    assert.ok(check(actor), kind);
    const paused = pose(actor);
    scene.animate(23 / 30, sim.read(23 / 30), false, 0);
    assert.deepEqual(pose(actor), paused);
    for (let i = 24; i <= 64; i++) scene.animate(i / 30, sim.read(i / 30), false, 1 / 30);
    assert.ok(!check(actor), kind);
    if (id === 15) assert.equal(actor.root.position.x, sim.read(0).agents[id].x);
  }
});

test('automatic submission gestures once and then waits for the owner', () => {
  const sim = simulation(),
    scene = stage();
  assert.ok(sim.act(0, sim.read(0).agents[13], 'assign', 1));
  const due = assignmentDuration(13, 1) + 6;
  scene.animate(due - 1, sim.read(due - 1), false, 0);
  for (let i = 0; i <= 24; i++) scene.animate(due + i / 30, sim.read(due + i / 30), false, 1 / 30);
  assert.ok(scene.actors[13].limbs[1].elbow.rotation.x < -1.55);
  for (let i = 25; i <= 90; i++) scene.animate(due + i / 30, sim.read(due + i / 30), false, 1 / 30);
  assert.ok(scene.actors[13].limbs[1].elbow.rotation.x > -1.1);
  assert.equal(sim.read(due + 3).agents[13].state, 'Awaiting approval');
});

test('turns ease across the angle wrap, pause holds and floor changes refresh only visible poses', async () => {
  const { life } = await import('../assets/hq/life.mjs');
  const frame = simulation().read(0);
  const scene = life().advance(0, frame);
  const model = stage();
  const actor = model.actors[13];
  const p = scene.people[13];
  p.yaw = Math.PI - 0.2;
  model.animate(0, frame, false, 0, scene, 0, 1);
  p.yaw = -Math.PI + 0.2;
  model.animate(0, frame, false, 1 / 30, scene, 0, 1);
  const turn = actor.root.rotation.y;
  assert.ok(turn > Math.PI - 0.2 && turn < Math.PI + 0.2);
  model.animate(0, frame, false, 0, scene, 0, 1);
  assert.equal(actor.root.rotation.y, turn);
  p.floorId = 2;
  p.x += 1;
  model.animate(0, frame, false, 1 / 30, scene, 0, 1);
  assert.equal(actor.root.userData.floorId, 2);
  assert.notEqual(actor.root.position.x, p.x);
  model.animate(0, frame, true, 0, scene, 0, 2);
  assert.equal(actor.root.position.x, p.x);
  assert.equal(actor.root.rotation.y, p.yaw);
});
