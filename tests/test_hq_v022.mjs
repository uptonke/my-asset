import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rooms, staff } from '../assets/hq/office.mjs';

test('floor has three rear suites, a central aisle and a front lobby, without gaps or overlaps', () => {
  const byId = Object.fromEntries(rooms.map((r) => [r.id, r]));
  for (const name of ['chair', 'meeting', 'audit']) assert.equal(byId[name].z0, -10);
  assert.equal(byId.reception.z1, 10);
  let area = 0;
  for (const a of rooms) {
    assert.ok(a.x0 >= -14 && a.x0 < a.x1 && a.x1 <= 14 && a.z0 >= -10 && a.z0 < a.z1 && a.z1 <= 10);
    area += (a.x1 - a.x0) * (a.z1 - a.z0);
    for (const b of rooms) if (a !== b) assert.ok(a.x0 >= b.x1 || b.x0 >= a.x1 || a.z0 >= b.z1 || b.z0 >= a.z1);
  }
  assert.ok(Math.abs(area - 560) < 1e-6);
});
test('paired desks face each other and leave both walking lanes clear', () => {
  for (const room of ['cio', 'quant', 'risk', 'eng']) {
    const [a, b] = staff.filter((p) => p.room === room);
    assert.equal(a.z, b.z);
    assert.equal(a.yaw, Math.PI / 2);
    assert.equal(b.yaw, -Math.PI / 2);
    assert.ok(b.x - a.x >= 3.2);
    for (const walker of staff.filter((p) => p.route)) assert.ok(Math.abs(a.z - walker.z) > 2.1);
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
  assert.ok(parts.length > 100);
  for (const part of parts) {
    const b = bounds.clone().applyMatrix4(part.matrixWorld);
    for (const lane of lanes) assert.ok(!lane.intersectsBox(b), JSON.stringify(b));
  }
});
