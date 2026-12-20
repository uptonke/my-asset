import assert from 'node:assert/strict';
import { test } from 'node:test';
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
  for (const root of [model.fixed, model.live]) {
    for (const id of [1, 2]) {
      const parent = group(root, id);
      parent.userData.floorId = id;
      model.box(group(parent), 0xffffff, 0, 0, 0, 1, 1, 1);
    }
  }
  model.bake();
  const original = scene.children.map((mesh) => mesh.id);
  assert.equal(original.length, 4);
  for (const id of [1, 2, 1]) {
    model.showFloor(id);
    assert.deepEqual(scene.children.map((mesh) => mesh.id), original);
    const visible = scene.children.filter((mesh) => mesh.visible);
    assert.deepEqual(visible.map((mesh) => mesh.layers.mask), [1, 2]);
    for (const mesh of visible) {
      assert.equal(mesh.count, 1);
      assert.equal(mesh.instanceMatrix.array[12], id);
    }
  }
});
