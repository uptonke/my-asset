import * as T from './vendor/three.module.min.js';
import { backdrop } from './backdrop.mjs';
import { CITY_ROOF, createCity } from './city.mjs';
import { kit } from './kit.mjs';
import { interior } from './interior.mjs';
import { characters } from './people.mjs';
import { floors, rooms, staff } from './office.mjs';

const presets = { Auto: [1, 1024], High: [1, 2048], Medium: [0.8, 1024], Low: [0.6, 0] };
const clamp = T.MathUtils.clamp;
const cos = Math.cos,
  sin = Math.sin;
const vector = new T.Vector3();

export function createView(canvas, context, controls) {
  const renderer = new T.WebGLRenderer({ canvas, context, antialias: false, alpha: true });
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 0.1, 380);
  const light = new T.DirectionalLight(0xffecd6, 2.4);
  light.position.set(-7, 14, -3);
  Object.assign(light.shadow.camera, { left: -20, right: 20, top: 17, bottom: -17, far: 65 });
  light.shadow.camera.updateProjectionMatrix();
  light.shadow.bias = -0.00033;
  light.shadow.normalBias = 0.022;
  light.shadow.radius = 3;
  renderer.shadowMap.type = T.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;
  scene.add(light, new T.HemisphereLight(0xfffaff, 0xe0deff, 1.52));
  const roomLight = new T.PointLight(0xffe1ab, 0, 7);
  roomLight.position.set(-3.3, 3.6, -5.3);
  scene.add(roomLight);
  const fill = new T.DirectionalLight(0xdbeaff, 0.78);
  fill.position.set(6, 4, 7);
  scene.add(fill);

  const model = kit(scene);
  let people;
  const picked = new T.Mesh(
    new T.RingGeometry(0.595, 0.679, 40),
    new T.MeshBasicMaterial({ color: 0x2867ff, depthTest: false, transparent: true, opacity: 0.93 })
  );
  picked.rotation.x = -Math.PI / 2;
  picked.renderOrder = 4;
  scene.add(picked);
  const outline = new T.LineLoop(
    new T.BufferGeometry().setFromPoints(
      [
        [-0.5, 0, -0.5],
        [0.5, 0, -0.5],
        [0.5, 0, 0.5],
        [-0.5, 0, 0.5],
      ].map((v) => new T.Vector3(...v))
    ),
    new T.LineBasicMaterial({ color: 0x1f62eb, depthTest: false, transparent: true })
  );
  outline.renderOrder = 4;
  scene.add(outline);
  for (const mesh of [picked, outline]) mesh.layers.set(1);
  scene.traverse((obj) => {
    if (obj.isLight) obj.layers.enable(1);
  });
  const background = backdrop(renderer, scene, camera);
  const city = createCity(scene);
  let disposed = false;
  function dispose() {
    if (disposed) return;
    disposed = true;
    background.dispose();
    city.dispose();
    model.dispose();
    for (const m of [picked, outline]) {
      m.geometry.dispose();
      m.material.dispose();
    }
    light.shadow.dispose();
    renderer.dispose();
    scene.clear();
  }
  try {
    interior(model);
    people = characters(model);
    model.bake();
  } catch (error) {
    dispose();
    throw error;
  }

  let width,
    height,
    scale,
    dirty = true,
    portrait = false,
    defaultAngle = floors[0].angle,
    angle = defaultAngle,
    target = angle,
    zoom = 1,
    centerX = 0,
    centerZ = 0;
  let quality,
    resolution = 1,
    cityVisible = true;
  const byId = people.actors.slice(0, staff.length).map((_, id) => ({ id }));
  let floor,
    hits = [];
  const isCityView = () => cityVisible && !portrait;
  function syncRotateButtons() {
    const locked = isCityView();
    city.setVisible(locked);
    if (controls.stage) controls.stage.classList.toggle('portrait', portrait);
    if (!controls.rotateButtons) return;
    const lockNote = '城市背景開啟時固定視角；於「設定」關閉城市背景即可旋轉';
    for (const btn of controls.rotateButtons) {
      if (!btn) continue;
      if (!btn.dataset.baseTitle) btn.dataset.baseTitle = btn.title || '';
      if (!btn.dataset.baseLabel) btn.dataset.baseLabel = btn.getAttribute('aria-label') || '';
      btn.disabled = locked;
      btn.title = locked ? lockNote : btn.dataset.baseTitle;
      btn.setAttribute('aria-label', locked ? `${btn.dataset.baseLabel}（${lockNote}）` : btn.dataset.baseLabel);
    }
  }
  function homeAngle(level = floors[0]) {
    if (portrait) return level.portraitAngle;
    return cityVisible ? CITY_ROOF.angle : level.angle;
  }
  function showFloor(next) {
    if (floor === next) return;
    floor = next;
    model.showFloor(floor.id);
    city.setFloor(floor.id);
    background.invalidate();
    renderer.shadowMap.needsUpdate = true;
    angle = defaultAngle = homeAngle(floor);

    move('reset');
  }
  function applyBufferSize() {
    if (!width || !height || !quality) return;
    const ratio = Math.min(devicePixelRatio, quality === 'Auto' ? 1.25 : 1.5) * presets[quality][0] * resolution;
    renderer.setDrawingBufferSize(width, height, Math.min(ratio, 4096 / Math.max(width, height)));
    if (scale) model.actorDetail(quality !== 'High' && scale * renderer.getPixelRatio() < 45);
  }
  function resize() {
    const nextW = Math.max(1, canvas.clientWidth);
    const nextH = Math.max(1, canvas.clientHeight);
    background.invalidate();
    if (nextW === width && nextH === height) {
      applyBufferSize();
      return;
    }
    dirty = true;
    width = nextW;
    height = nextH;
    portrait = width < height * 0.84;
    const nextAngle = homeAngle(floor);
    angle += nextAngle - defaultAngle;
    target += nextAngle - defaultAngle;
    defaultAngle = nextAngle;
    syncRotateButtons();
    applyBufferSize();
  }
  function configure(q, r) {
    const size = presets[q][1];
    if (light.shadow.mapSize.width !== size) {
      light.shadow.dispose();
      light.shadow.map = null;
      light.shadow.mapSize.set(size, size);
    }
    if (quality !== q) renderer.shadowMap.needsUpdate = true;
    quality = q;
    resolution = r;
    renderer.shadowMap.enabled = light.castShadow = !!size;
    resize();
  }
  function project(x, y, z) {
    vector.set(x, y, z).project(camera);
    return { x: ((1 + vector.x) * width) / 2, y: ((1 - vector.y) * height) / 2 };
  }
  function onFloor(x, y) {
    const { elevation } = camera.userData;
    const dx = (x - width / 2) / scale;
    const dz = (y - height / 2) / scale / sin(elevation) - camera.userData.lift / Math.tan(elevation);
    return { x: centerX + dx * cos(angle) + dz * sin(angle), z: centerZ - dx * sin(angle) + dz * cos(angle) };
  }
  function pick(x, y) {
    if (!floor) return null;
    for (const hit of hits) {
      if (Math.hypot((hit.x - x) / Math.max(13, 0.54 * scale), (hit.y - y) / Math.max(17, scale * 0.91)) < 1)
        return { kind: 'agent', id: hit.id };
    }
    const p = onFloor(x, y);
    const room = rooms.find(
      (r) => floor.rooms.includes(r.id) && p.x >= r.x0 && p.x <= r.x1 && p.z >= r.z0 && p.z <= r.z1
    );
    return room ? { kind: 'room', id: room.id } : null;
  }
  function pan(dx, dy) {
    const { elevation } = camera.userData;
    const unit = camera.userData.unit * zoom;
    if (!unit) return;
    if (isCityView() && zoom <= 1.001) {
      centerX = centerZ = 0;
      return;
    }
    const x = dx / unit,
      z = dy / unit / sin(elevation);
    const maxW = isCityView() ? (CITY_ROOF.deckW * 0.65 * (zoom - 1)) / zoom + 1.5 : floor.width / 2;
    const maxD = isCityView() ? (CITY_ROOF.deckD * 0.65 * (zoom - 1)) / zoom + 1.5 : floor.depth / 2;
    centerX = clamp(centerX - x * cos(angle) - z * sin(angle), -maxW, maxW);
    centerZ = clamp(centerZ + x * sin(angle) - z * cos(angle), -maxD, maxD);
  }
  function move(action, n, x = width / 2, y = height / 2) {
    dirty = true;
    // Manual and floor-change resets restore the same camera controls.
    controls.tips.hidden = action !== 'reset';
    if (action === 'reset') {
      centerX = centerZ = 0;
      zoom = isCityView() ? CITY_ROOF.defaultZoom : 1;
      target = defaultAngle + Math.PI * 2 * Math.round((angle - defaultAngle) / (Math.PI * 2));
    }
    if (action === 'rotate') {
      if (isCityView()) return;
      target += n;
    }
    if (action === 'zoom') {
      const minZ = isCityView() ? 1 : 0.42;
      const next = clamp(zoom * n, minZ, 3.8);
      if (isCityView() && next <= 1.001) {
        centerX = centerZ = 0;
      } else {
        pan((x - width / 2) * (zoom / next - 1), (y - height / 2) * (zoom / next - 1));
      }
      zoom = next;
    }
    if (action === 'pan') pan(x, y);
    if (action === 'reset' || action === 'zoom') controls.zoom.textContent = Math.round(100 * zoom) + '%';
  }

  function projectPerson(person) {
    return project(person.x, person.sitting ? 1.08 : 1.35, person.z);
  }
  function locate(level, person, inset) {
    showFloor(level);
    move('zoom', Math.max(1, (isCityView() ? 3 : 2) / zoom));
    centerX = person.x;
    centerZ = person.z;
    updateCamera(0, true);
    const hit = projectPerson(person);
    pan(-inset / 2, height / 2 - hit.y);
  }

  function updateCamera(dt, reduced) {
    const locked = isCityView();
    if (locked) {
      angle = target = CITY_ROOF.angle;
    } else {
      angle += (target - angle) * (reduced ? 1 : 1 - Math.exp(-Math.max(dt, 1 / 120) * 13));
      if (Math.abs(target - angle) < 0.001) angle = target;
    }
    const elevation = portrait ? 1.01 : locked ? CITY_ROOF.elevation : floor.elevation;
    camera.userData.elevation = elevation;
    let lift;
    let roofAnchorX = width / 2;
    let roofAnchorY = height / 2;
    if (locked) {
      const baseImgScale = Math.max(width / CITY_ROOF.imgW, height / CITY_ROOF.imgH);
      const imgDispW = CITY_ROOF.imgW * baseImgScale;
      const imgDispH = CITY_ROOF.imgH * baseImgScale;
      roofAnchorX = width / 2 + (CITY_ROOF.anchorX - 0.5) * imgDispW;
      roofAnchorY = height / 2 + (CITY_ROOF.anchorY - 0.5) * imgDispH;
      camera.userData.unit = CITY_ROOF.scalePerImgPx * imgDispW;
      scale = zoom * camera.userData.unit;
      // Keep world (0, -0.57, 0) anchored to the building rooftop center; gently recenter as user zooms in.
      const recenter = clamp((zoom - 1) / 0.85, 0, 1);
      const targetScreenY = roofAnchorY + (height / 2 - roofAnchorY) * recenter;
      lift = -0.57 + (targetScreenY - height / 2) / (scale * cos(elevation));
    } else {
      const sx = Math.abs(sin(angle)),
        cz = Math.abs(cos(angle));
      const w = (floor.width + 0.5) * cz + (floor.depth + 0.5) * sx;
      const d = (floor.width + 0.5) * sx + (floor.depth + 0.5) * cz;
      // Turn the long axis up the screen, keeping the two rows of mobile controls clear.
      camera.userData.unit = Math.min(
        Math.max(1, width - (portrait ? 20 : 54)) / (w + (portrait ? 0.4 : 1.5)),
        Math.max(1, height - (width <= 680 ? 210 : 91)) / (d * sin(elevation) + 3.95 * cos(elevation))
      );
      scale = zoom * camera.userData.unit;
      lift = portrait ? 1.02 - 30 / (scale * cos(elevation)) : 1.02;
    }
    // Preserve close-up detail and the manual high preset. At this distance a face is <36 pixels wide.
    model.actorDetail(quality !== 'High' && scale * renderer.getPixelRatio() < 45);
    camera.userData.lift = lift;
    camera.position.set(
      centerX + 52 * sin(angle) * cos(elevation),
      lift + 52 * sin(elevation),
      centerZ + 52 * cos(angle) * cos(elevation)
    );
    camera.lookAt(centerX, lift, centerZ);
    Object.assign(camera, {
      left: -width / 2 / scale,
      right: width / 2 / scale,
      top: height / 2 / scale,
      bottom: -height / 2 / scale,
    });
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld(true);
    if (controls.cityBg) {
      if (locked) {
        const pt0 = project(0, -0.57, 0);
        const tx = pt0.x - roofAnchorX;
        const ty = pt0.y - roofAnchorY;
        controls.cityBg.style.transformOrigin = `${roofAnchorX.toFixed(2)}px ${roofAnchorY.toFixed(2)}px`;
        controls.cityBg.style.transform = `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0) scale(${zoom.toFixed(5)})`;
      } else {
        controls.cityBg.style.transform = '';
        controls.cityBg.style.transformOrigin = '';
      }
    }
  }
  function draw(t, frame, selection, dt, reduced, paused, currentFloor) {
    showFloor(currentFloor);
    const cameraChanged = dirty || angle !== target;
    if (cameraChanged) updateCamera(dt, reduced);
    dirty = false;
    if (scene.userData.night !== frame.scene.night || scene.userData.lit !== frame.scene.lit) {
      scene.userData.night = frame.scene.night;
      scene.userData.lit = frame.scene.lit;
      light.intensity = frame.scene.night ? 0.72 : 2.4;
      fill.color.setHex(frame.scene.night ? 0x759fea : 0xdbeaff);
      city.setNight(frame.scene.night);
      background.invalidate();
    }
    roomLight.intensity = floor.id === 1 && frame.scene.lit ? 12 : 0;
    people.animate(t, frame, reduced, paused || reduced ? 0 : dt, frame.scene, angle, floor.id);
    hits = [];
    for (const hit of byId) {
      const p = frame.scene.people[hit.id];
      hit.visible = p.floorId === floor.id;
      if (!hit.visible) continue;
      Object.assign(hit, projectPerson(p));
      hits.push(hit);
    }
    hits.sort((a, b) => b.y - a.y);
    picked.visible = selection?.kind === 'agent' && byId[selection.id].visible;
    if (picked.visible) picked.position.copy(people.actors[selection.id].root.position).y = 0.14;
    outline.visible = selection?.kind === 'room';
    if (outline.visible) {
      const r = rooms.find((r) => r.id === selection.id);
      outline.position.set((r.x0 + r.x1) / 2, 0.155, (r.z0 + r.z1) / 2);
      outline.scale.set(r.x1 - r.x0 - 0.22, 1, r.z1 - r.z0 - 0.22);
    }
    controls.labels(project, byId, scale, width, height, portrait, cameraChanged);
    const cached = background.render();
    const { render, memory } = renderer.info;
    return {
      calls: render.calls,
      triangles: render.triangles,
      staticCalls: cached.calls,
      staticTriangles: cached.triangles,
      geometries: memory.geometries,
      textures: memory.textures,
      width: canvas.width,
      height: canvas.height,
      moving: angle !== target,
    };
  }
  function setCity(visible) {
    cityVisible = !!visible;
    city.setVisible(cityVisible);
    if (floor) defaultAngle = homeAngle(floor);
    syncRotateButtons();
    background.invalidate();
    if (width && height) move('reset');
    else dirty = true;
  }
  return { draw, move, locate, pick, configure, resize, setCity, dispose };
}
