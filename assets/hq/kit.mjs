// Small modelling kit. Parts are transform nodes, never individual draw calls.
import * as T from './vendor/three.module.min.js';

function cushion() {
  const g = new T.BoxGeometry(1, 1, 1, 3, 3, 3);
  const { position, normal } = g.attributes;
  const p = new T.Vector3(),
    core = new T.Vector3();
  for (let i = 0; i < position.count; i++) {
    p.fromBufferAttribute(position, i);
    for (let k of ['x', 'y', 'z']) if (Math.abs(p[k]) < 0.4) p[k] = Math.sign(p[k]) * 0.36;
    core.copy(p).clampScalar(-0.36, 0.36);
    p.sub(core).normalize();
    normal.setXYZ(i, p.x, p.y, p.z);
    p.multiplyScalar(0.14).add(core);
    position.setXYZ(i, p.x, p.y, p.z);
  }
  return g;
}

export function group(parent, x = 0, y = 0, z = 0, yaw = 0) {
  const node = new T.Object3D();
  node.position.set(x, y, z);
  node.rotation.y = yaw;
  parent?.add(node);
  return node;
}

export function kit(scene) {
  const shapes = {
    box: new T.BoxGeometry(),
    pad: cushion(),
    ball: new T.SphereGeometry(0.5, 10, 7),
    oval: new T.SphereGeometry(0.5, 16, 10),
    drum: new T.CylinderGeometry(0.5, 0.5, 1, 16),
    pot: new T.CylinderGeometry(0.5, 0.38, 1, 12),
    pole: new T.CylinderGeometry(0.5, 0.5, 1, 7),
    plane: new T.PlaneGeometry(),
  };
  const distant = {
    ball: new T.SphereGeometry(0.5, 7, 5),
    oval: new T.SphereGeometry(0.5, 10, 7),
  };
  const materials = new Map();
  const textures = new Set();
  const batch = new Map();
  const moving = [];
  const floorMeshes = [];
  const fixed = group(),
    live = group();
  const color = new T.Color();

  function paint(width, height, draw) {
    const c = document.createElement('canvas');
    c.width = width;
    c.height = height;
    draw(c.getContext('2d'), width, height);
    const map = new T.CanvasTexture(c);
    map.colorSpace = T.SRGBColorSpace;
    map.anisotropy = 4;
    textures.add(map);
    return map;
  }

  const shade = paint(128, 128, (c) => {
    const gradient = c.createRadialGradient(64, 64, 1, 64, 64, 64);
    for (const [p, a] of [
      [0, 0.52],
      [0.43, 0.34],
      [0.7, 0.13],
      [1, 0],
    ]) {
      gradient.addColorStop(p, 'rgba(37,29,53,' + a + ')');
    }
    c.fillStyle = gradient;
    c.fillRect(0, 0, 128, 128);
  });

  function material(key) {
    if (!materials.has(key)) {
      let mat;
      if (key.userData?.base)
        mat = new T.MeshBasicMaterial({ map: key, transparent: true, opacity: 0.42, depthWrite: false });
      else if (key === 'solid') mat = new T.MeshLambertMaterial();
      else if (key === 'lit') mat = new T.MeshBasicMaterial();
      else if (key === 'glass') mat = new T.MeshBasicMaterial({ transparent: true, opacity: 0.22, depthWrite: false });
      else if (key === shade) mat = new T.MeshBasicMaterial({ map: shade, transparent: true, depthWrite: false });
      else if (key.userData.floor) mat = new T.MeshLambertMaterial({ map: key });
      else mat = new T.MeshBasicMaterial({ map: key, transparent: true, alphaTest: 0.04 });
      materials.set(key, mat);
    }
    return materials.get(key);
  }

  function part(type, parent, tint, x, y, z, w, h, d, surface = 'solid') {
    let root = parent;
    // Separate the static and animated batches so switching floors needs no rebuild.
    let floorId, owner;
    while (root.parent) {
      if (root.parent === live || root.parent === fixed) {
        owner = root;
        floorId = root.userData.floorId;
      }
      root = root.parent;
    }
    if (floorId == null) {
      throw new Error(
        `Missing floorId for ${type} under ${parent.name || parent.type + '#' + parent.id} at (${x}, ${y}, ${z})`
      );
    }
    const node = group(parent, x, y, z);
    node.scale.set(w, h, d);
    const mat = material(surface);
    const key = [root.id, mat.id, type, floorId].join('-');
    if (!batch.has(key)) batch.set(key, { nodes: [], colors: [], root, mat, type, floorId });
    const list = batch.get(key);
    if (root === live) node.userData.owner = owner;
    list.nodes.push(node);
    list.colors.push(tint);
    return node;
  }

  function plane(parent, map, x, y, z, w, h, flat = false, tint = 0xffffff) {
    const p = part('plane', parent, tint, x, y, z, w, h, 1, map);
    if (flat) p.rotation.x = -Math.PI / 2;
    return p;
  }

  function shadow(parent, x, y, z, w, d) {
    return plane(parent, shade, x, y, z, w, d, true);
  }

  function upload({ mesh, nodes }) {
    for (let i = 0; i < nodes.length; i++) mesh.setMatrixAt(i, nodes[i].matrixWorld);
    mesh.instanceMatrix.needsUpdate = true;
  }

  function bake() {
    fixed.updateMatrixWorld(true);
    live.updateMatrixWorld(true);
    for (const item of batch.values()) {
      const { root, type, mat, nodes, colors } = item;
      const mesh = (item.mesh = new T.InstancedMesh(shapes[type], mat, nodes.length));
      if (root === live) {
        moving.push(item);
        mesh.layers.set(1);
        mesh.frustumCulled = false;
        mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
        mesh.receiveShadow = !mat.transparent;
      } else {
        mesh.castShadow = mat === materials.get('solid');
        mesh.receiveShadow = !mat.transparent;
      }
      for (let i = 0; i < nodes.length; i++) mesh.setColorAt(i, color.setHex(colors[i]));
      upload(item);
      floorMeshes.push({ mesh, floorId: item.floorId });
      scene.add(mesh);
    }
    // Static transforms can be reclaimed after baking.
    fixed.clear();
    batch.clear();
  }
  function actorDetail(small) {
    for (const { mesh, type } of moving) {
      mesh.geometry = (small && distant[type]) || shapes[type];
    }
  }
  let activeFloor;
  function showFloor(id) {
    activeFloor = id;
    for (const item of floorMeshes) item.mesh.visible = item.floorId === id;
  }
  function update() {
    live.updateMatrixWorld(true);
    // A travelling actor keeps its original buffers. Compact each live batch
    // by current floor so riders and off-floor actors submit no triangles.
    for (const { mesh, nodes, colors } of moving) {
      let count = 0,
        changed = false;
      mesh.userData.sources ??= [];
      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        const owner = n.userData.owner;
        if (owner.userData.floorId !== activeFloor || !owner.visible) continue;
        mesh.setMatrixAt(count, n.matrixWorld);
        if (mesh.userData.sources[count] !== i) {
          mesh.userData.sources[count] = i;
          mesh.setColorAt(count, color.setHex(colors[i]));
          changed = true;
        }
        count++;
      }
      mesh.count = count;
      mesh.visible = count > 0;
      if (count) mesh.instanceMatrix.needsUpdate = true;
      if (changed) mesh.instanceColor.needsUpdate = true;
    }
  }
  function dispose() {
    scene.traverse((m) => {
      if (m.isInstancedMesh) m.dispose();
    });
    Object.values(shapes).forEach((g) => g.dispose());
    Object.values(distant).forEach((g) => g.dispose());
    materials.forEach((m) => m.dispose());
    textures.forEach((t) => t.dispose());
  }
  return {
    fixed,
    live,
    paint,
    plane,
    shadow,
    part,
    bake,
    actorDetail,
    showFloor,
    update,
    dispose,
    ...Object.fromEntries(
      Object.keys(shapes)
        .filter((k) => k !== 'plane')
        .map((k) => [k, (...args) => part(k, ...args)])
    ),
  };
}
