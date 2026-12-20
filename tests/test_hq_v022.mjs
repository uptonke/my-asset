import assert from 'node:assert/strict';
import { test } from 'node:test';
import { floors, floorOf, rooms, staff } from '../assets/hq/office.mjs';

test('each floor is tiled exactly once and has its own camera and roster', () => {
  assert.deepEqual(floors.flatMap((f) => f.rooms).sort(), rooms.map((r) => r.id).sort());
  assert.deepEqual(floors.map((f) => staff.filter((a) => floorOf(a.room) === f).length), [8, 9]);
  assert.notEqual(floors[0].angle, floors[1].angle);
  assert.notEqual(floors[0].portraitAngle, floors[1].portraitAngle);
  for (const floor of floors) {
    const local = rooms.filter((r) => floorOf(r.id) === floor);
    const { width, depth } = floor;
    let area = 0;
    for (const a of local) {
      assert.ok(a.x0 >= -width / 2 && a.x0 < a.x1 && a.x1 <= width / 2);
      assert.ok(a.z0 >= -depth / 2 && a.z0 < a.z1 && a.z1 <= depth / 2);
      area += (a.x1 - a.x0) * (a.z1 - a.z0);
      for (const b of local) if (a !== b) assert.ok(a.x0 >= b.x1 || b.x0 >= a.x1 || a.z0 >= b.z1 || b.z0 >= a.z1);
    }
    assert.equal(area, width * depth);
  }
});
test('paired desks face each other and leave both walking lanes clear', () => {
  for (const room of ['cio', 'quant', 'risk', 'eng']) {
    const [a, b] = staff.filter((p) => p.room === room);
    assert.equal(a.z, b.z);
    assert.equal(a.yaw, Math.PI / 2);
    assert.equal(b.yaw, -Math.PI / 2);
    assert.ok(b.x - a.x >= 3.2);
    for (const walker of staff.filter((p) => p.route && floorOf(p.room) === floorOf(room)))
      assert.ok(Math.abs(a.z - walker.z) > 2.1);
  }
});

// Run the real furniture placement, replacing texture drawing and GPU batches
// with unit boxes transformed by each part's complete parent chain.
test('built furniture clears the swept volume of both walking routes', async () => {
  const { Box3, Group, Object3D, Vector3 } = await import('../assets/hq/vendor/three.module.min.js');
  const { interior } = await import('../assets/hq/interior.mjs');
  const fixed = new Group();
  const bounds = new Box3(new Vector3(-0.5, -0.5, -0.5), new Vector3(0.5, 0.5, 0.5));
  const lanes = staff
    .filter((a) => a.route)
    .map(({ z }) => new Box3(new Vector3(-11, 0.08, z - 0.48), new Vector3(11, 2.6, z + 0.48)));
  const parts = [];
  function add(parent, color, x, y, z, w, h, d) {
    const obj = new Object3D();
    obj.position.set(x, y, z);
    obj.scale.set(w, h, d);
    parent.add(obj);
    parts.push(obj);
    return obj;
  }
  interior({
    fixed,
    paint: () => ({ userData: {} }),
    box: add,
    pad: add,
    ball: add,
    drum: add,
    pot: add,
    pole: add,
    plane() {},
    shadow() {},
  });
  fixed.updateMatrixWorld(true);
  assert.deepEqual(fixed.children.map((group) => group.userData.floorId), floors.map((floor) => floor.id));
  for (const group of fixed.children) {
    const floor = floors.find((f) => f.id === group.userData.floorId);
    const local = new Set();
    group.traverse((obj) => local.add(obj));
    const furniture = parts.filter((part) => local.has(part));
    assert.ok(furniture.length > 100);
    assert.ok(furniture.some((part) => part.scale.x === floor.width + 0.46 && part.scale.z === floor.depth + 0.46));
    if (floor !== floorOf('ops')) continue;
    for (const part of furniture) {
      const b = bounds.clone().applyMatrix4(part.matrixWorld);
      for (const lane of lanes) assert.ok(!lane.intersectsBox(b), JSON.stringify(b));
    }
  }
});
