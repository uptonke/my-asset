// Photorealistic Taipei Basin skyline backdrop companion.
// The skyline photograph itself renders via CSS on #stage.has-city (./taipei-cbd-bg.jpg)
// for crisp full-resolution photography at zero WebGL draw-call cost while keeping
// connect-src 'none' CSP isolation. This module adds only a subtle steel-and-glass
// crown plinth beneath HQ so the 3D office slab seats naturally on the foreground tower.
import * as T from './vendor/three.module.min.js';

export const CITY_BG_ASSET = 'assets/hq/taipei-cbd-bg.jpg';
export const CITY_DEFAULT_FRAMING = Object.freeze({
  zoom: 0.52,
  // Normalized vertical screen offset (+down) to seat HQ on the front skyscraper roof.
  offsetY: 0.165,
});

export function createCity(scene) {
  const disposables = { geometries: [], materials: [], meshes: [] };
  const trackGeo = (g) => (disposables.geometries.push(g), g);
  const trackMat = (m) => (disposables.materials.push(m), m);

  const boxGeo = trackGeo(new T.BoxGeometry(1, 1, 1));
  const plinthMat = trackMat(new T.MeshLambertMaterial({ color: 0xffffff }));
  const plinthMesh = new T.InstancedMesh(boxGeo, plinthMat, 2);
  plinthMesh.layers.set(0);
  plinthMesh.castShadow = false;
  plinthMesh.receiveShadow = false;

  const dummy = new T.Object3D();
  const color = new T.Color();
  const allMeshes = [plinthMesh];
  for (const m of allMeshes) {
    disposables.meshes.push(m);
    scene.add(m);
  }

  let currentFloor = 1;
  let currentNight = false;
  let isVisible = true;

  function applyLayout() {
    const w = currentFloor === 2 ? 28.4 : 26.4;
    const d = currentFloor === 2 ? 12.4 : 14.4;
    // Upper dark brushed-steel roof cornice matching the foreground tower in taipei-cbd-bg.jpg.
    dummy.position.set(0, -0.78, 0);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(w + 0.5, 0.44, d + 0.5);
    dummy.updateMatrix();
    plinthMesh.setMatrixAt(0, dummy.matrix);
    // Slightly inset structural parapet neck anchoring the floor slab to the rooftop below.
    dummy.position.set(0, -1.46, 0);
    dummy.scale.set(w - 0.1, 0.92, d - 0.1);
    dummy.updateMatrix();
    plinthMesh.setMatrixAt(1, dummy.matrix);
    plinthMesh.instanceMatrix.needsUpdate = true;
    plinthMesh.computeBoundingBox();
    plinthMesh.computeBoundingSphere();
    applyColors();
    plinthMesh.visible = isVisible;
  }

  function applyColors() {
    // Upper rim matches silver-slate aluminum cornice; lower neck matches dark glass facade.
    plinthMesh.setColorAt(0, color.setHex(currentNight ? 0x263140 : 0x5c6873));
    plinthMesh.setColorAt(1, color.setHex(currentNight ? 0x161f2b : 0x2f3b47));
    plinthMesh.instanceColor.needsUpdate = true;
  }

  applyLayout();

  return {
    setFloor(id) {
      if (currentFloor === id) return;
      currentFloor = id;
      applyLayout();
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
