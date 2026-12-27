import assert from 'node:assert/strict';
import { test } from 'node:test';
import { simulation } from '../assets/hq/workflow.mjs';
import { life } from '../assets/hq/life.mjs';
import { speaker } from '../assets/hq/activity.mjs';

test('simulated discussion starts after arrival and removes reassigned participants', () => {
  const sim = simulation(), world = life(90);
  const read = t => world.advance(t, sim.read(t));
  const [start] = read(90).discussions;
  assert.deepEqual(start.members, [1, 2, 3]);
  assert.equal(start.present.length, 0);
  assert.equal(start.lead, undefined);
  const scene = read(110);
  const [session] = scene.discussions;
  assert.equal(session.name, '總經晨會');
  assert.deepEqual(session.present, start.members);
  assert.equal(session.lead, speaker(sim.read(110)).id);
  assert.deepEqual(session.members.filter(id => scene.people[id].chat), [session.lead]);
  for (let n = 0; n < 2; n++) {
    const lead = read(110).discussions[0].lead;
    assert.ok(sim.act(110, sim.read(110).agents[lead], 'assign', 1));
    assert.ok(!read(110).discussions[0].members.includes(lead));
  }
  const [solo] = read(110).discussions;
  assert.equal(solo.lead, undefined);
  assert.equal(scene.people[solo.present[0]].chat, false);
  assert.deepEqual(read(180).discussions, []);
});
