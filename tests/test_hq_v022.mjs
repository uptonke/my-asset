import assert from 'node:assert/strict';
import { test } from 'node:test';
import { floors, floorOf, liftLanding, rooms, staff } from '../assets/hq/office.mjs';

test('each floor is tiled exactly once and has its own camera and roster', () => {
  assert.deepEqual(floors.flatMap((f) => f.rooms).sort(), rooms.map((r) => r.id).sort());
  assert.deepEqual(floors.map((f) => staff.filter((a) => floorOf(a.room) === f).length), [7, 9]);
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
    // Roster order follows employee IDs, not left-to-right seat position.
    const pair = staff.filter((p) => p.room === room).sort((a, b) => a.x - b.x);
    assert.equal(pair.length, 2, room);
    const [a, b] = pair;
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
test('built furniture clears walking routes, patrols and both lift landings', async () => {
  const { Box3, Group, Object3D, Vector3 } = await import('../assets/hq/vendor/three.module.min.js');
  const { interior } = await import('../assets/hq/interior.mjs');
  const fixed = new Group();
  const bounds = new Box3(new Vector3(-0.5, -0.5, -0.5), new Vector3(0.5, 0.5, 0.5));
  const corridor = (x0, z0, x1 = x0, z1 = z0) =>
    new Box3(new Vector3(x0 - 0.5, 0.08, z0 - 0.48), new Vector3(x1 + 0.5, 2.6, z1 + 0.48));
  const landing = corridor(liftLanding.x, liftLanding.z);
  const routes = new Map(floors.map((floor) => [floor.id, [landing]]));
  for (const walker of staff.filter((a) => a.route))
    routes.get(floorOf(walker.room).id).push(corridor(-10.5, walker.z, 10.5, walker.z));
  // Synthetic patrol from the upper landing into the research aisle.
  const patrol = corridor(liftLanding.x, liftLanding.z, liftLanding.x, 4.5);
  routes.get(2).push(patrol);
  function assertClear(id, boxes) {
    for (const lane of routes.get(id))
      for (const box of boxes)
        if (lane.intersectsBox(box)) assert.fail(`${id}F obstruction: ${JSON.stringify(box)}`);
  }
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
    const boxes = furniture.map((part) => bounds.clone().applyMatrix4(part.matrixWorld));
    assertClear(floor.id, boxes);
    assert.throws(() => assertClear(floor.id, [...boxes, landing]), /obstruction/);
    if (floor.id === 2) {
      const cabinet = corridor(liftLanding.x, 4);
      assert.ok(!cabinet.intersectsBox(landing));
      assert.throws(() => assertClear(floor.id, [...boxes, cabinet]), /2F obstruction/);
    }
  }
});
