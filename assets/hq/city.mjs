// Stylized sunlit Taipei Basin diorama backdrop companion.
// The skyline image renders via #cityBg CSS transform synchronized 1:1 with view.mjs's
// orthographic camera so zooming/panning never decouples HQ from the building rooftop.
// This module builds a clean 26.4×26.4m rooftop terrace deck with subtle planters and
// parapet coping locking HQ's footprint squarely onto all 4 corners of the tower crown.
import * as T from './vendor/three.module.min.js';

export const CITY_BG_ASSET = 'assets/hq/taipei-cbd-bg.jpg';
export const CITY_ROOF = Object.freeze({
  imgW: 1344,
  imgH: 756,
  anchorX: 674.25 / 1344,
  anchorY: 438.5 / 756,
  angle: 0.823,
  elevation: 0.305,
  scalePerImgPx: 12.454 / 1344,
  deckW: 26.4,
  deckD: 26.4,
  defaultZoom: 1.0,
});

export function createCity(scene) {
  const disposables = { geometries: [], materials: [], meshes: [] };
  const trackGeo = (g) => (disposables.geometries.push(g), g);
  const trackMat = (m) => (disposables.materials.push(m), m);

  const boxGeo = trackGeo(new T.BoxGeometry(1, 1, 1));
  const deckMat = trackMat(new T.MeshLambertMaterial({ color: 0xffffff }));
  const dummy = new T.Object3D();
  const color = new T.Color();

  const W = CITY_ROOF.deckW;
  const D = CITY_ROOF.deckD;
  const hw = W / 2;
  const hd = D / 2;

  // Build terrace deck, perimeter coping rails, subtle slate planters & lush hedges
  // on the front/back margins flanking HQ's 26×14 (1F) / 28×12 (2F) interior slab.
  const parts = [
    // Main flat rooftop stone deck matching the tower's 4 corners (±3px on 1344×756).
    { x: 0, y: -0.62, z: 0, w: W, h: 0.32, d: D, day: 0xcbd1d6, night: 0x283240 },
    // Lower aluminum cornice apron sealing the deck flush onto the skyscraper curtain wall.
    { x: 0, y: -0.92, z: 0, w: W + 0.16, h: 0.3, d: D + 0.16, day: 0x9aa6b0, night: 0x1d2633 },
    // Crisp thin light-silver outer parapet walls around all 4 edges.
    { x: 0, y: -0.3, z: -hd + 0.18, w: W, h: 0.34, d: 0.36, day: 0xe3e7ea, night: 0x3b495c },
    { x: 0, y: -0.3, z: hd - 0.18, w: W, h: 0.34, d: 0.36, day: 0xe3e7ea, night: 0x3b495c },
    { x: -hw + 0.18, y: -0.3, z: 0, w: 0.36, h: 0.34, d: D, day: 0xe3e7ea, night: 0x3b495c },
    { x: hw - 0.18, y: -0.3, z: 0, w: 0.36, h: 0.34, d: D, day: 0xe3e7ea, night: 0x3b495c },
    // Warm timber/stone lounge terrace walkways flanking the back & front edges of HQ.
    { x: 0, y: -0.45, z: -10.2, w: W - 1.2, h: 0.06, d: 5.2, day: 0xd9cdb8, night: 0x3a3734 },
    { x: 0, y: -0.45, z: 10.2, w: W - 1.2, h: 0.06, d: 5.2, day: 0xd9cdb8, night: 0x3a3734 },
    // Planter beds & vibrant hedges along the outer parapet edges (echoes JAVIS AI HUB terrace).
    { x: -7.2, y: -0.26, z: -11.5, w: 9.2, h: 0.34, d: 1.5, day: 0x5c6670, night: 0x262e38 },
    { x: -7.2, y: 0.08, z: -11.5, w: 8.6, h: 0.42, d: 1.05, day: 0x5c994c, night: 0x224228 },
    { x: 7.2, y: -0.26, z: -11.5, w: 9.2, h: 0.34, d: 1.5, day: 0x5c6670, night: 0x262e38 },
    { x: 7.2, y: 0.08, z: -11.5, w: 8.6, h: 0.42, d: 1.05, day: 0x67a354, night: 0x264a2c },
    { x: -7.2, y: -0.26, z: 11.5, w: 9.2, h: 0.34, d: 1.5, day: 0x5c6670, night: 0x262e38 },
    { x: -7.2, y: 0.08, z: 11.5, w: 8.6, h: 0.42, d: 1.05, day: 0x629d50, night: 0x224228 },
    { x: 7.2, y: -0.26, z: 11.5, w: 9.2, h: 0.34, d: 1.5, day: 0x5c6670, night: 0x262e38 },
    { x: 7.2, y: 0.08, z: 11.5, w: 8.6, h: 0.42, d: 1.05, day: 0x559146, night: 0x203e26 },
    // Small corner accent bushes for natural depth at the 4 corners.
    { x: -11.5, y: 0.25, z: -9.5, w: 1.5, h: 0.65, d: 1.5, day: 0x4f8a42, night: 0x1d3822 },
    { x: 11.5, y: 0.25, z: -9.5, w: 1.5, h: 0.65, d: 1.5, day: 0x4f8a42, night: 0x1d3822 },
    { x: -11.5, y: 0.25, z: 9.5, w: 1.5, h: 0.65, d: 1.5, day: 0x4f8a42, night: 0x1d3822 },
    { x: 11.5, y: 0.25, z: 9.5, w: 1.5, h: 0.65, d: 1.5, day: 0x4f8a42, night: 0x1d3822 },
  ];

  const deckMesh = new T.InstancedMesh(boxGeo, deckMat, parts.length);
  deckMesh.layers.set(0);
  deckMesh.castShadow = false;
  deckMesh.receiveShadow = false;
  parts.forEach((p, i) => {
    dummy.position.set(p.x, p.y, p.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(p.w, p.h, p.d);
    dummy.updateMatrix();
    deckMesh.setMatrixAt(i, dummy.matrix);
    deckMesh.setColorAt(i, color.setHex(p.day));
  });
  deckMesh.instanceMatrix.needsUpdate = true;
  deckMesh.instanceColor.needsUpdate = true;
  deckMesh.computeBoundingBox();
  deckMesh.computeBoundingSphere();

  const allMeshes = [deckMesh];
  // Subtle architectural terrace bollard lights glowing warm amber at night (0 extra live draw calls).
  const lightPositions = [
    [-11.8, -0.02, -12.0],
    [0, -0.02, -12.0],
    [11.8, -0.02, -12.0],
    [-11.8, -0.02, 12.0],
    [0, -0.02, 12.0],
    [11.8, -0.02, 12.0],
    [-11.8, -0.02, -8.4],
    [11.8, -0.02, -8.4],
    [-11.8, -0.02, 8.4],
    [11.8, -0.02, 8.4],
  ];
  const lampGeo = trackGeo(new T.BoxGeometry(0.46, 0.24, 0.46));
  const lampMat = trackMat(new T.MeshBasicMaterial({ color: 0xffffff }));
  const lampMesh = new T.InstancedMesh(lampGeo, lampMat, lightPositions.length);
  lampMesh.layers.set(0);
  lampMesh.castShadow = false;
  lampMesh.receiveShadow = false;
  lightPositions.forEach(([lx, ly, lz], i) => {
    dummy.position.set(lx, ly, lz);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(1, 1, 1);
    dummy.updateMatrix();
    lampMesh.setMatrixAt(i, dummy.matrix);
    lampMesh.setColorAt(i, color.setHex(0x8a959e));
  });
  lampMesh.instanceMatrix.needsUpdate = true;
  lampMesh.instanceColor.needsUpdate = true;
  lampMesh.computeBoundingBox();
  lampMesh.computeBoundingSphere();
  allMeshes.push(lampMesh);

  for (const m of allMeshes) {
    disposables.meshes.push(m);
    scene.add(m);
  }

  let currentNight = false;
  let isVisible = true;

  function applyColors() {
    parts.forEach((p, i) => deckMesh.setColorAt(i, color.setHex(currentNight ? p.night : p.day)));
    deckMesh.instanceColor.needsUpdate = true;
    const lampHex = currentNight ? 0xffd578 : 0x8a959e;
    lightPositions.forEach((_, i) => lampMesh.setColorAt(i, color.setHex(lampHex)));
    lampMesh.instanceColor.needsUpdate = true;
  }

  return {
    setFloor() {
      // Terrace deck stays fixed to the skyscraper's exact 26.4×26.4m crown on both 1F and 2F.
      for (const m of allMeshes) m.visible = isVisible;
    },
    setNight(night) {
      if (currentNight === !!night) return;
      currentNight = !!night;
      applyColors();
    },
    setVisible(visible) {
      isVisible = !!visible;
      for (const m of allMeshes) m.visible = isVisible;
    },
    dispose() {
      for (const m of disposables.meshes) {
        scene.remove(m);
        m.dispose?.();
      }
      for (const g of disposables.geometries) g.dispose();
      for (const mat of disposables.materials) mat.dispose();
    },
  };
}
