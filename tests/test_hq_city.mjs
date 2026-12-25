import assert from 'node:assert/strict';
import { test } from 'node:test';
import { floors } from '../assets/hq/office.mjs';
import { CITY_FLOOR_Y, CITY_RADIUS, PLAZA_CLEARANCE, cityLayout } from '../assets/hq/city.mjs';

function footprintsOverlap(ax, az, aw, ad, bx0, bz0, bx1, bz1) {
  return ax + aw / 2 > bx0 && ax - aw / 2 < bx1 && az + ad / 2 > bz0 && az - ad / 2 < bz1;
}

test('city layout is deterministic and keeps both HQ floor footprints plus plaza buffer clear', () => {
  const first = cityLayout();
  const second = cityLayout();
  assert.deepEqual(first, second);
  assert.ok(PLAZA_CLEARANCE >= 3.5);
  assert.ok(CITY_RADIUS >= 50);

  const unionX = Math.max(...floors.map((f) => f.width / 2)) + PLAZA_CLEARANCE;
  const unionZ = Math.max(...floors.map((f) => f.depth / 2)) + PLAZA_CLEARANCE;

  for (const b of first.buildings) {
    assert.ok(
      !footprintsOverlap(b.x, b.z, b.w, b.d, -unionX, -unionZ, unionX, unionZ),
      `building ${b.id} invades HQ plaza clearance`
    );
  }
  const t = first.landmark101;
  assert.ok(t && t.tiers.length === 8, 'Taipei 101 must have 8 stacked bamboo tiers');
  assert.ok(
    !footprintsOverlap(t.x, t.z, t.baseW, t.baseD, -unionX, -unionZ, unionX, unionZ),
    'Taipei 101 invades HQ plaza clearance'
  );
  for (const tree of first.trees) {
    assert.ok(
      !footprintsOverlap(tree.x, tree.z, 1.4, 1.4, -14.8, -7.8, 14.8, 7.8),
      'tree overlaps HQ floor slab'
    );
  }
});

test('80F HQ keeps foreground rooftops below floor slab and includes all Taipei landmarks', () => {
  const layout = cityLayout();
  assert.ok(CITY_FLOOR_Y[2] < CITY_FLOOR_Y[1] && CITY_FLOOR_Y[1] <= -20);
  const ids = new Set(layout.buildings.map((b) => b.id));
  for (const id of [
    'nanshan',
    'fubon-a25',
    'sky-taipei',
    'four-seasons',
    'taozhu-base',
    'sysmh',
    'arena-base',
    'twin-a',
    'twin-b',
    'lalaport',
    'tsa-terminal',
    'tsa-atc',
    'grand-hotel',
    'npm',
    'bstp-a',
    'bstp-b',
  ]) {
    assert.ok(ids.has(id), `missing landmark: ${id}`);
  }
  assert.ok(layout.river.length >= 4, 'Keelung River ribbon should be present');
  for (const floor of floors) {
    const a = floor.angle;
    const sa = Math.sin(a),
      ca = Math.cos(a);
    const baseY = CITY_FLOOR_Y[floor.id];
    for (const b of layout.buildings) {
      const towardCamera = b.x * sa + b.z * ca;
      const across = Math.abs(b.x * ca - b.z * sa);
      if (towardCamera > 0 && across < floor.width * 0.68) {
        const topY = baseY + b.h;
        assert.ok(topY <= -1.2, `floor ${floor.id} foreground building ${b.id} top too high (${topY}m)`);
      }
    }
    const t = layout.landmark101;
    const tTowardCamera = t.x * sa + t.z * ca;
    assert.ok(tTowardCamera < 0, `floor ${floor.id}: Taipei 101 must sit behind HQ`);
    const minTipY = floor.id === 1 ? 2.0 : -1.0;
    assert.ok(baseY + t.spireY + t.spireH > minTipY, `floor ${floor.id}: Taipei 101 spire should frame the skyline`);
  }
});

test('city geometry stays well inside HQ triangle and draw-call budgets', () => {
  const layout = cityLayout();
  // Box = 12 tris, pyramid/cylinder ~ 12-32 tris, tree = sphere/cone ~ 40 tris.
  const boxCount =
    layout.buildings.length +
    layout.roads.length +
    layout.crosswalks.length +
    layout.parks.length +
    layout.lamps.length +
    layout.landmark101.tiers.length +
    layout.landmark101.medallions.length +
    4;
  const estTriangles = boxCount * 12 + layout.trees.length * 96 + layout.hills.length * 144 + 896;
  assert.ok(estTriangles < 25000, `estimated triangles too high: ${estTriangles}`);
  assert.ok(layout.buildings.length >= 60, 'city should feel like a dense realistic Taipei fabric');
  assert.ok(layout.trees.length >= 30, 'city should include Xinyi street trees and park greenery');
});

test('createCity exposes lifecycle methods and cleanly disposes resources', async () => {
  const { createCity } = await import('../assets/hq/city.mjs');
  const { Scene } = await import('../assets/hq/vendor/three.module.min.js');
  const prevDoc = globalThis.document;
  const stubCtx = {
    fillStyle: '',
    strokeStyle: '',
    lineWidth: 1,
    fillRect() {},
    clearRect() {},
    beginPath() {},
    arc() {},
    fill() {},
    stroke() {},
    moveTo() {},
    lineTo() {},
    closePath() {},
    createLinearGradient: () => ({ addColorStop() {} }),
    createRadialGradient: () => ({ addColorStop() {} }),
  };
  globalThis.document = {
    createElement: () => ({ width: 0, height: 0, getContext: () => stubCtx }),
  };
  try {
    const scene = new Scene();
    const city = createCity(scene);
    const meshes = scene.children.filter((m) => m.isInstancedMesh);
    assert.ok(meshes.length >= 5 && meshes.length <= 18, `unexpected mesh count: ${meshes.length}`);
    for (const m of meshes) {
      assert.equal(m.layers.mask, 1, 'city meshes must sit on static layer 0 for backdrop caching');
      assert.equal(m.castShadow, false);
    }
    city.setFloor(2);
    city.setNight(true);
    city.setVisible(false);
    assert.ok(meshes.every((m) => !m.visible));
    city.setVisible(true);
    city.setFloor(1);
    city.setNight(false);
    city.dispose();
  } finally {
    if (prevDoc === undefined) delete globalThis.document;
    else globalThis.document = prevDoc;
  }
});
