import assert from 'node:assert/strict';
import { test } from 'node:test';
import { floors, floorQueues, floorOf } from '../assets/hq/office.mjs';
import { simulation } from '../assets/hq/workflow.mjs';
import { Scene } from '../assets/hq/vendor/three.module.min.js';
import { kit, group } from '../assets/hq/kit.mjs';

test('switching floors isolates baked furniture and actors without rebuilding meshes', (t) => {
  // Only the contact shadow needs a canvas. No WebGL context is required.
  globalThis.document = {
    createElement: () => ({
      getContext: () => ({ createRadialGradient: () => ({ addColorStop() {} }), fillRect() {} }),
    }),
  };
  t.after(() => delete globalThis.document);
  const scene = new Scene();
  const model = kit(scene);
  t.after(() => model.dispose());
  const travellers = [];
  for (const root of [model.fixed, model.live]) {
    const missing = group(root);
    missing.name = 'unassigned lift';
    assert.throws(() => model.box(missing, 0xffffff, 0, 0, 0, 1, 1, 1), /floorId.*box.*unassigned lift/);
    assert.equal(missing.children.length, 0);
    for (const id of [1, 2]) {
      const parent = group(root, id);
      parent.userData.floorId = id;
      if (root === model.live) travellers.push(parent);
      model.box(group(parent), 0xffffff, 0, 0, 0, 1, 1, 1);
    }
  }
  model.bake();
  const original = scene.children.map((mesh) => mesh.id);
  assert.equal(original.length, 4);
  for (const id of [1, 2, 1]) {
    model.showFloor(id);
    assert.deepEqual(
      scene.children.map((mesh) => mesh.id),
      original
    );
    const visible = scene.children.filter((mesh) => mesh.visible);
    assert.deepEqual(
      visible.map((mesh) => mesh.layers.mask),
      [1, 2]
    );
    for (const mesh of visible) {
      assert.equal(mesh.count, 1);
      assert.equal(mesh.instanceMatrix.array[12], id);
    }
  }
  const visibleActors = () => scene.children.filter((m) => m.visible && m.layers.mask === 2);
  travellers[0].userData.floorId = null;
  model.update();
  assert.equal(visibleActors().length, 0);
  travellers[0].userData.floorId = 2;
  model.showFloor(2);
  model.update();
  assert.equal(visibleActors().length, 2);
});

test('floor queues include all tasks regardless of visible signals and update on decisions', () => {
  const sim = simulation();
  function check(t) {
    const { agents } = sim.read(t);
    const queues = floorQueues(agents);
    for (const [key, state] of [
      ['pending', 'Awaiting approval'],
      ['blocked', 'Blocked'],
    ]) {
      const all = agents.filter((a) => a.state === state);
      for (const floor of floors) {
        assert.deepEqual(
          queues.get(floor)[key],
          all.filter((a) => floorOf(a.room) === floor)
        );
      }
      assert.equal(
        floors.reduce((n, f) => n + queues.get(f)[key].length, 0),
        all.length
      );
    }
    return agents;
  }
  let agents = check(0);
  for (const [id, kind, choice] of [
    [13, 'return', 0],
    [13, 'submit'],
    [13, 'approve'],
    [11, 'assign', 1],
  ]) {
    assert.ok(sim.act(0, agents[id], kind, choice));
    agents = check(0);
  }
  check(88);
  const full = floorQueues(agents.map((a) => ({ ...a, state: 'Awaiting approval' })));
  assert.deepEqual(
    floors.map((floor) => full.get(floor).pending.length),
    [7, 9]
  );
});
