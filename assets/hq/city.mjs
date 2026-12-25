// Procedural, offline Taipei Xinyi CBD architectural diorama for HQ Layer 0 cache.
// HQ sits atop a high-rise skyscraper floor so the upper halves and crowns of Taipei 101
// and neighboring Xinyi landmarks frame the panoramic windows at default 100% zoom.
import * as T from './vendor/three.module.min.js';

export const PLAZA_CLEARANCE = 3.5;
export const CITY_RADIUS = 74;
// World Y of the surrounding street canyon relative to each HQ floor slab (y = 0).
export const CITY_FLOOR_Y = Object.freeze({ 1: -11.4, 2: -14.4 });

const DAY_FOG = 0xdde9f6;
const NIGHT_FOG = 0x203556;
const FOG_START = 30;
const FOG_END = 72;

// Deterministic LCG so camera resets produce byte-identical frames.
function rng(seed = 101024) {
  let s = seed >>> 0;
  return () => {
    s = (1664525 * s + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

const freezeList = (items) => Object.freeze(items.map((item) => Object.freeze(item)));

function buildTaipei101(x, z) {
  // Iconic 8-tier flared inverted-frustum bamboo silhouette + base + crown + spire.
  // Proportioned so all upper tiers, crown & spire sit cleanly below the header on 1F & 2F.
  const tiers = [];
  const medallions = [];
  const baseH = 2.1;
  let y = baseH;
  for (let i = 0; i < 8; i++) {
    const t = i / 7;
    const h = 1.06;
    const w0 = 3.15 - t * 0.28;
    const w1 = 3.82 - t * 0.3;
    tiers.push(Object.freeze({ y: +(y + h / 2).toFixed(3), h, w0: +w0.toFixed(3), w1: +w1.toFixed(3) }));
    medallions.push(Object.freeze({ y: +(y + h * 0.94).toFixed(3), w: +(w1 * 1.02).toFixed(3) }));
    y += h;
  }
  const crownY = y;
  const crownH = 1.05;
  const spireY = crownY + crownH;
  const spireH = 2.5;
  return Object.freeze({
    x,
    z,
    baseW: 5.0,
    baseD: 5.0,
    baseH,
    tiers: Object.freeze(tiers),
    medallions: Object.freeze(medallions),
    crownY: +crownY.toFixed(3),
    crownH,
    spireY: +spireY.toFixed(3),
    spireH,
  });
}

let cachedLayout;

export function cityLayout() {
  if (cachedLayout) return cachedLayout;
  const rand = rng(20261225);

  // Union HQ footprint: x in [-14, 14], z in [-7, 7]. Plaza buffer: [-17.5, 17.5] x [-10.5, 10.5].
  const roads = freezeList([
    { x: 0, z: -12.6, w: 138, d: 3.8 },
    { x: 0, z: 12.6, w: 138, d: 3.8 },
    { x: 0, z: -31.0, w: 138, d: 3.2 },
    { x: 0, z: 31.0, w: 138, d: 3.2 },
    { x: -19.8, z: 0, w: 3.8, d: 138 },
    { x: 19.8, z: 0, w: 3.8, d: 138 },
    { x: -39.0, z: 0, w: 3.2, d: 138 },
    { x: 39.0, z: 0, w: 3.2, d: 138 },
  ]);

  // White crosswalk stripes & dashed lane centerlines far below in the street canyon.
  const crosswalks = [];
  for (const sx of [-19.8, 19.8]) {
    for (const sz of [-12.6, 12.6]) {
      for (let i = -2; i <= 2; i++) {
        crosswalks.push({ x: sx + i * 0.62, z: sz + (sz < 0 ? 1.9 : -1.9), w: 0.28, d: 1.05, yaw: 0 });
        crosswalks.push({ x: sx + (sx < 0 ? 1.9 : -1.9), z: sz + i * 0.62, w: 1.05, d: 0.28, yaw: 0 });
      }
    }
  }
  for (const sz of [-12.6, 12.6]) {
    for (let i = -2; i <= 2; i++) {
      crosswalks.push({ x: -8.4 + i * 0.62, z: sz, w: 0.28, d: 3.1, yaw: 0 });
    }
  }
  for (const sz of [-12.6, 12.6]) {
    for (let x = -34; x <= 34; x += 3.2) {
      if (Math.abs(x - -19.8) < 2.8 || Math.abs(x - 19.8) < 2.8 || Math.abs(x + 8.4) < 2.8) continue;
      crosswalks.push({ x, z: sz, w: 1.45, d: 0.14, yaw: 0 });
    }
  }
  for (const sx of [-19.8, 19.8]) {
    for (let z = -26; z <= 26; z += 3.2) {
      if (Math.abs(z - -12.6) < 2.8 || Math.abs(z - 12.6) < 2.8) continue;
      crosswalks.push({ x: sx, z, w: 0.14, d: 1.45, yaw: 0 });
    }
  }

  const parks = freezeList([
    { x: 0, z: 0, w: 35.6, d: 21.2 }, // Index 0 = ground plaza apron around HQ skyscraper base
    { x: -10.4, z: 18.8, w: 11.2, d: 5.0 },
    { x: 6.2, z: 18.6, w: 13.8, d: 5.4 },
    { x: 29.4, z: 18.8, w: 12.5, d: 8.8 },
    { x: -29.4, z: 19.0, w: 11.0, d: 8.4 },
    { x: 49.0, z: 8.0, w: 15.0, d: 32.0 },
    { x: -15.6, z: 9.2, w: 3.4, d: 1.9 },
    { x: 15.6, z: 9.2, w: 3.4, d: 1.9 },
    { x: 10.6, z: 9.2, w: 4.8, d: 1.9 },
    { x: 1.4, z: 9.2, w: 6.8, d: 1.9 },
    { x: -15.6, z: -9.2, w: 3.4, d: 1.9 },
    { x: 15.6, z: -9.2, w: 3.4, d: 1.9 },
  ]);

  const buildings = [];
  const pushB = (id, kind, x, z, w, d, h, tint, nightTint = 0x263a5a, extra = {}) => {
    buildings.push({ id, kind, x, z, w, d, h, y: h / 2, yaw: 0, tint, nightTint, ...extra });
  };

  // Taipei 101 positioned so its upper bamboo tiers, crown & spire sit cleanly in view
  // beside HQ on both 1F (upper-right sky corner) and 2F (center-right panoramic backdrop).
  const landmark101 = buildTaipei101(8.0, -17.2);

  // Back skyline tuned so rooftop crowns, Nan Shan slanted wedge & helipad show cleanly inside 1440×900.
  pushB('nanshan', 'slanted', -10.8, -19.2, 5.4, 4.8, 12.6, 0xb2d0e9, 0x213b5e, { beacon: true });
  pushB('breeze-l', 'tower', -4.2, -18.8, 4.8, 4.2, 10.8, 0xd1e0ed, 0x263d5c, { helipad: true });
  pushB('cathay-n', 'tower', 2.0, -18.4, 5.0, 4.4, 11.8, 0xc0d6ea, 0x223856, { beacon: true });
  pushB('fubon-nw', 'tower', -15.8, -24.8, 5.6, 5.2, 12.0, 0xd9e4ee, 0x293e5d);
  pushB('tower-n1', 'tower', -8.0, -26.2, 5.8, 4.8, 13.0, 0xb8d1e6, 0x243a5a, { beacon: true });
  pushB('tower-n2', 'tower', -0.4, -25.8, 6.2, 5.0, 10.6, 0xe0e6ed, 0x2a3d59);
  pushB('tower-n3', 'tower', 15.8, -25.2, 5.2, 4.6, 12.4, 0xc5daeb, 0x233958, { beacon: true });
  pushB('tower-n4', 'tower', 2.8, -37.2, 6.8, 5.6, 14.8, 0xb2cde3, 0x213654);
  pushB('tower-n5', 'tower', -6.8, -37.8, 6.2, 5.6, 12.8, 0xd2e1ee, 0x283e5d);
  pushB('tower-n6', 'tower', 12.8, -37.8, 6.4, 5.4, 15.6, 0xadc8dd, 0x1f3552);
  pushB('tower-n7', 'tower', -16.8, -37.6, 6.2, 5.8, 12.0, 0xe0e7ef, 0x2c405c);

  // Far-west flank — high-rise rooftops framing the left blank corner of 1F.
  pushB('west-1', 'tower', -26.2, -17.8, 5.4, 5.0, 15.2, 0xc9dce9, 0x253b5a, { beacon: true });
  pushB('west-2', 'tower', -33.2, -18.2, 5.8, 5.2, 16.8, 0xb6cfe4, 0x233958);
  pushB('west-3', 'tower', -26.4, -6.2, 5.2, 6.4, 13.4, 0xd9e3ed, 0x293e5d, { helipad: true });
  pushB('west-4', 'tower', -33.6, -5.8, 5.6, 6.2, 14.8, 0xc0d6e9, 0x243b59);
  pushB('west-5', 'tower', -26.6, 4.6, 5.4, 6.4, 11.4, 0xe3e9ef, 0x2d415d);
  pushB('west-6', 'tower', -33.8, 5.2, 5.4, 6.0, 13.2, 0xc6daea, 0x263c59);
  pushB('west-7', 'tower', -26.6, -26.2, 6.0, 4.8, 14.4, 0xd5e2ee, 0x273d5b);
  pushB('west-8', 'tower', -33.8, -26.0, 5.6, 5.0, 16.2, 0xb9d1e5, 0x223756);

  // East flank — high-rise rooftops framing the right side beside Taipei 101.
  pushB('east-1', 'tower', 26.2, -17.8, 5.6, 5.0, 15.6, 0xc1d7eb, 0x243957, { beacon: true });
  pushB('east-2', 'tower', 33.4, -18.2, 5.8, 5.2, 14.0, 0xd9e4ee, 0x293e5c);
  pushB('east-3', 'tower', 26.4, -6.4, 5.4, 6.2, 12.6, 0xd9e3ee, 0x283d5b, { helipad: true });
  pushB('east-4', 'tower', 33.6, -5.6, 5.6, 6.4, 14.6, 0xbfd5e8, 0x233856);
  pushB('east-5', 'podium', 26.4, 4.6, 5.6, 6.2, 9.6, 0xe5ebf1, 0x2e425f);
  pushB('east-6', 'tower', 33.8, 5.2, 5.2, 5.8, 12.2, 0xc8dcea, 0x263c5a);
  pushB('east-7', 'tower', 26.6, -26.0, 6.0, 5.0, 16.6, 0xb4cee5, 0x213755);
  pushB('east-8', 'tower', 33.8, -26.0, 5.6, 5.0, 13.8, 0xdbe5ee, 0x293e5b);

  // Foreground (+z): realistic mid-rise Xinyi rooftops positioned strictly BELOW HQ floor slab
  // (max h = 9.2 => top at y = -2.2 on 1F, -5.2 on 2F) so sightlines stay 100% clear.
  pushB('mrt-canopy', 'mrt', -6.8, 17.6, 5.6, 2.6, 2.0, 0x82becf, 0x2b6278);
  pushB('pavilion-1', 'podium', 12.2, 18.2, 4.8, 3.6, 7.6, 0xe5ebf1, 0x334766);
  pushB('pavilion-2', 'podium', -14.8, 18.4, 4.2, 3.4, 8.2, 0xdce5ee, 0x304462);
  pushB('low-se-1', 'podium', 26.0, 25.0, 5.4, 4.4, 7.4, 0xe0e7ee, 0x2e425e);
  pushB('low-sw-1', 'podium', -26.2, 25.0, 5.4, 4.4, 7.8, 0xdbe4ed, 0x2c405c);

  // Outer perimeter ring for zoom-out (60%) & atmospheric horizon fade.
  const outerPalette = [0xc7dbe9, 0xd6e2ed, 0xb7cfe3, 0xe0e7ef, 0xc0d6e8];
  const outerNight = [0x223654, 0x273c5b, 0x1e324f, 0x2b405f];
  let idx = 0;
  for (const ringX of [-47.5, -45.5, 45.5]) {
    for (let z = -38; z <= 18; z += 11.2) {
      if (ringX > 0 && z > -2) continue;
      const w = 5.4 + rand() * 2.2;
      const d = 5.2 + rand() * 2.2;
      const h = 9.5 + rand() * 8.5;
      pushB(
        `outer-${idx}`,
        'tower',
        ringX + (rand() - 0.5) * 1.6,
        z + (rand() - 0.5) * 1.2,
        w,
        d,
        h,
        outerPalette[idx % outerPalette.length],
        outerNight[idx % outerNight.length]
      );
      idx++;
    }
  }
  for (let x = -34; x <= 34; x += 10.8) {
    const w = 5.6 + rand() * 2.4;
    const d = 5.0 + rand() * 2.0;
    const h = 11.5 + rand() * 8.5;
    pushB(
      `north-far-${idx}`,
      'tower',
      x + (rand() - 0.5) * 1.5,
      -47.5 + (rand() - 0.5) * 2.0,
      w,
      d,
      h,
      outerPalette[idx % outerPalette.length],
      outerNight[idx % outerNight.length]
    );
    idx++;
  }
  for (let x = -36; x <= 36; x += 12) {
    const w = 6.2 + rand() * 2.0;
    const d = 4.6 + rand() * 1.4;
    const h = 5.8 + rand() * 2.4;
    pushB(`south-far-${idx}`, 'podium', x, 37.8, w, d, h, 0xdce6f0, 0x293e5d);
    idx++;
  }

  // Street trees down on the canyon floor around the base plaza & parks.
  const trees = [];
  for (let x = -15.6; x <= 15.6; x += 4.4) {
    trees.push({ x, z: -9.4, s: 0.72 + rand() * 0.22 });
    if (Math.abs(x + 8.4) > 2.2) trees.push({ x, z: 9.4, s: 0.72 + rand() * 0.24 });
  }
  for (let z = -6.2; z <= 6.2; z += 4.1) {
    trees.push({ x: -16.6, z, s: 0.72 + rand() * 0.2 });
    trees.push({ x: 16.6, z, s: 0.72 + rand() * 0.2 });
  }
  for (const [tx, tz, ts] of [
    [-12.5, 17.6, 0.9],
    [-10.2, 19.6, 0.82],
    [-2.5, 17.8, 0.98],
    [1.8, 17.4, 0.88],
    [4.4, 19.2, 1.04],
    [8.0, 17.8, 0.9],
    [15.8, 17.8, 0.84],
    [24.2, 17.0, 0.96],
    [28.5, 19.4, 1.08],
    [32.6, 17.6, 0.9],
    [-25.4, 17.2, 0.95],
    [-30.2, 19.2, 1.02],
    [45.5, 4.0, 1.22],
    [47.8, 10.5, 1.32],
    [46.0, 17.0, 1.25],
    [51.2, 7.5, 1.38],
  ]) {
    trees.push({ x: tx, z: tz, s: ts });
  }

  // Avenue streetlights grounded on the canyon sidewalks.
  const lamps = [];
  for (const x of [-14.8, -5.2, 4.2, 13.8]) {
    lamps.push({ x, z: -10.35 });
    lamps.push({ x, z: 10.35 });
  }
  for (const z of [-4.8, 4.8]) {
    lamps.push({ x: -17.35, z });
    lamps.push({ x: 17.35, z });
  }
  for (const x of [-28.0, -10.0, 10.0, 28.0]) {
    lamps.push({ x, z: -14.85 });
    lamps.push({ x, z: 14.85 });
  }

  // Subtle Xiangshan (象山) green foothills framing the far east / south-east edge.
  const hills = freezeList([
    { x: 52, z: 12, rx: 14, ry: 7.5, rz: 18, tint: 0x95bc99 },
    { x: 58, z: 2, rx: 13, ry: 9.8, rz: 16, tint: 0x86b28f },
    { x: 54, z: 26, rx: 15, ry: 6.4, rz: 14, tint: 0x9dc29e },
    { x: 64, z: 14, rx: 15, ry: 11.4, rz: 20, tint: 0x7ba685 },
  ]);

  cachedLayout = Object.freeze({
    groundRadius: CITY_RADIUS,
    landmark101,
    roads,
    crosswalks: freezeList(crosswalks),
    parks,
    buildings: freezeList(buildings),
    trees: freezeList(trees),
    lamps: freezeList(lamps),
    hills,
  });
  return cachedLayout;
}

function makeFacadeTexture(night, rx = 1, ry = 3) {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#1b2b47' : '#edf3f8';
  g.fillRect(0, 0, 256, 256);

  const r = rng(night ? 7711 : 3317);
  const cols = 8;
  const rows = 16;
  const cw = 256 / cols;
  const rh = 256 / rows;
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const lit = r();
      if (night) {
        if (lit > 0.7) g.fillStyle = '#ffe094';
        else if (lit > 0.5) g.fillStyle = '#7fd2ef';
        else if (lit > 0.34) g.fillStyle = '#4e719f';
        else g.fillStyle = '#223656';
      } else {
        g.fillStyle = lit > 0.78 ? '#ffffff' : lit > 0.42 ? '#c5dcef' : '#b0cbe3';
      }
      g.fillRect(col * cw + 4, row * rh + 3, cw - 8, rh - 6);
    }
    g.fillStyle = night ? '#15233b' : '#ffffffaa';
    g.fillRect(0, row * rh, 256, 2);
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(rx, ry);
  tex.anisotropy = 4;
  return tex;
}

function makePlazaTexture(night) {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#273854' : '#e1e8f0';
  g.fillRect(0, 0, 256, 256);
  const step = 32;
  const r = rng(5123);
  for (let y = 0; y < 256; y += step) {
    for (let x = 0; x < 256; x += step) {
      const shade = r();
      if (night) {
        g.fillStyle = shade > 0.6 ? '#2d4160' : shade > 0.25 ? '#263752' : '#23334c';
      } else {
        g.fillStyle = shade > 0.65 ? '#eaf0f6' : shade > 0.25 ? '#dfe7f0' : '#d6e0eb';
      }
      g.fillRect(x + 1, y + 1, step - 2, step - 2);
    }
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(8, 5);
  tex.anisotropy = 4;
  return tex;
}

// Radial horizon haze + gentle street-canyon altitude mist so HQ clearly reads high above Xinyi.
function applyCityFog(material, fogUniforms) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.uFogColor = fogUniforms.color;
    shader.uniforms.uFogNear = fogUniforms.near;
    shader.uniforms.uFogFar = fogUniforms.far;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vCityWorld;')
      .replace(
        '#include <begin_vertex>',
        '#include <begin_vertex>\nvec4 cityWp = modelMatrix * instanceMatrix * vec4(transformed, 1.0);\nvCityWorld = cityWp.xyz;'
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        '#include <common>\nuniform vec3 uFogColor;\nuniform float uFogNear;\nuniform float uFogFar;\nvarying vec3 vCityWorld;'
      )
      .replace(
        '#include <dithering_fragment>',
        'float cityDist = length(vCityWorld.xz);\nfloat radialFog = smoothstep(uFogNear, uFogFar, cityDist);\nfloat altMist = smoothstep(-2.0, -13.5, vCityWorld.y) * 0.48;\nfloat cityFog = clamp(max(radialFog, altMist), 0.0, 0.94);\ngl_FragColor.rgb = mix(gl_FragColor.rgb, uFogColor, cityFog);\n#include <dithering_fragment>'
      );
  };
  material.customProgramCacheKey = () => 'hq-city-altfog-inst';
  return material;
}

function finalizeInstanced(mesh) {
  mesh.layers.set(0);
  mesh.castShadow = false;
  mesh.receiveShadow = false;
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.computeBoundingBox();
  mesh.computeBoundingSphere();
  return mesh;
}

export function createCity(scene) {
  const layout = cityLayout();
  const fogUniforms = {
    color: { value: new T.Color(DAY_FOG) },
    near: { value: FOG_START },
    far: { value: FOG_END },
  };
  const disposables = { geometries: [], materials: [], textures: [], meshes: [] };
  const trackGeo = (g) => (disposables.geometries.push(g), g);
  const trackMat = (m) => (disposables.materials.push(m), m);
  const trackTex = (t) => (disposables.textures.push(t), t);

  const dayFacade = trackTex(makeFacadeTexture(false, 1, 3));
  const nightFacade = trackTex(makeFacadeTexture(true, 1, 3));
  const dayTierTex = trackTex(makeFacadeTexture(false, 1, 0.45));
  const nightTierTex = trackTex(makeFacadeTexture(true, 1, 0.45));
  const dayShaftTex = trackTex(makeFacadeTexture(false, 4, 1.5));
  const nightShaftTex = trackTex(makeFacadeTexture(true, 4, 1.5));
  const dayPlazaTex = trackTex(makePlazaTexture(false));
  const nightPlazaTex = trackTex(makePlazaTexture(true));

  const dummy = new T.Object3D();
  const color = new T.Color();
  const boxGeo = trackGeo(new T.BoxGeometry(1, 1, 1));
  const poleGeo = trackGeo(new T.CylinderGeometry(0.5, 0.58, 1, 6));
  const canopyGeo = trackGeo(new T.SphereGeometry(0.62, 8, 6));

  // 1. Circular base ground disc with smooth alpha fade into #stage CSS gradient.
  const groundMat = trackMat(
    new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: {
        uColor: { value: new T.Color(0xe1ebf6) },
        uEdge: { value: new T.Color(DAY_FOG) },
        uRadius: { value: CITY_RADIUS },
      },
      vertexShader:
        'varying vec2 vXZ; void main(){ vec4 wp = modelMatrix * instanceMatrix * vec4(position, 1.0); vXZ = wp.xz; gl_Position = projectionMatrix * viewMatrix * wp; }',
      fragmentShader: `
        uniform vec3 uColor;
        uniform vec3 uEdge;
        uniform float uRadius;
        varying vec2 vXZ;
        void main() {
          float d = length(vXZ) / uRadius;
          float mixEdge = smoothstep(0.32, 0.85, d);
          float alpha = 1.0 - smoothstep(0.58, 0.98, d);
          vec3 col = mix(uColor, uEdge, mixEdge);
          gl_FragColor = vec4(col, alpha);
          #include <colorspace_fragment>
        }
      `,
    })
  );
  const groundGeo = trackGeo(new T.CircleGeometry(CITY_RADIUS, 48));
  groundGeo.rotateX(-Math.PI / 2);
  const groundMesh = new T.InstancedMesh(groundGeo, groundMat, 1);
  dummy.position.set(0, -0.04, 0);
  dummy.rotation.set(0, 0, 0);
  dummy.scale.set(1, 1, 1);
  dummy.updateMatrix();
  groundMesh.setMatrixAt(0, dummy.matrix);
  groundMesh.renderOrder = -2;
  finalizeInstanced(groundMesh);

  // 2. Textured central Xinyi pedestrian plaza apron around the skyscraper base.
  const apron = layout.parks[0];
  const plazaMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayPlazaTex }), fogUniforms));
  const plazaMesh = new T.InstancedMesh(boxGeo, plazaMat, 1);
  dummy.position.set(apron.x, 0.005, apron.z);
  dummy.rotation.set(0, 0, 0);
  dummy.scale.set(apron.w, 0.04, apron.d);
  dummy.updateMatrix();
  plazaMesh.setMatrixAt(0, dummy.matrix);
  plazaMesh.setColorAt(0, color.setHex(0xffffff));
  finalizeInstanced(plazaMesh);

  // 3. Flat civic surfaces: roads, parks, crosswalks, curbs, planter beds, benches.
  const flatItems = [];
  for (const r of layout.roads) {
    flatItems.push({ x: r.x, y: -0.01, z: r.z, w: r.w, h: 0.04, d: r.d, yaw: 0, day: 0xb2c0d0, night: 0x1a2841 });
  }
  for (let i = 1; i < layout.parks.length; i++) {
    const p = layout.parks[i];
    flatItems.push({
      x: p.x,
      y: 0.03,
      z: p.z,
      w: p.w,
      h: 0.04,
      d: p.d,
      yaw: p.yaw ?? 0,
      day: 0xb7d5b8,
      night: 0x1e3940,
    });
  }
  for (const cw of layout.crosswalks) {
    flatItems.push({
      x: cw.x,
      y: 0.017,
      z: cw.z,
      w: cw.w,
      h: 0.022,
      d: cw.d,
      yaw: cw.yaw,
      day: 0xffffff,
      night: 0x9ab4d6,
    });
  }
  for (const sz of [-10.65, 10.65]) {
    flatItems.push({ x: 0, y: 0.02, z: sz, w: 35.8, h: 0.06, d: 0.28, yaw: 0, day: 0xcbd6e3, night: 0x354b6e });
  }
  for (const sx of [-17.85, 17.85]) {
    flatItems.push({ x: sx, y: 0.02, z: 0, w: 0.28, h: 0.06, d: 21.6, yaw: 0, day: 0xcbd6e3, night: 0x354b6e });
  }
  for (const tr of layout.trees) {
    flatItems.push({ x: tr.x, y: 0.035, z: tr.z, w: 1.05, h: 0.055, d: 1.05, yaw: 0, day: 0x736352, night: 0x202733 });
  }
  for (const l of layout.lamps) {
    flatItems.push({ x: l.x, y: 0.04, z: l.z, w: 0.24, h: 0.08, d: 0.24, yaw: 0, day: 0x55677e, night: 0x28364e });
  }
  for (const bx of [-12.2, -4.6, 6.5]) {
    flatItems.push({ x: bx, y: 0.14, z: 8.85, w: 1.25, h: 0.22, d: 0.42, yaw: 0, day: 0xc79e72, night: 0x4d433d });
  }
  const flatMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const flatMesh = new T.InstancedMesh(boxGeo, flatMat, flatItems.length);
  flatItems.forEach((item, i) => {
    dummy.position.set(item.x, item.y, item.z);
    dummy.rotation.set(0, item.yaw, 0);
    dummy.scale.set(item.w, item.h, item.d);
    dummy.updateMatrix();
    flatMesh.setMatrixAt(i, dummy.matrix);
    flatMesh.setColorAt(i, color.setHex(item.day));
  });
  finalizeInstanced(flatMesh);

  // 4. High-rise CBD buildings with day/night procedural curtain-wall texture.
  const towerItems = layout.buildings.map((b) => ({
    ...b,
    day: b.tint,
    night: b.nightTint,
  }));
  const towerMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayFacade }), fogUniforms));
  const towerMesh = new T.InstancedMesh(boxGeo, towerMat, towerItems.length);
  towerItems.forEach((b, i) => {
    dummy.position.set(b.x, b.y, b.z);
    dummy.rotation.set(0, b.yaw, 0);
    dummy.scale.set(b.w, b.h, b.d);
    dummy.updateMatrix();
    towerMesh.setMatrixAt(i, dummy.matrix);
    towerMesh.setColorAt(i, color.setHex(b.day));
  });
  finalizeInstanced(towerMesh);

  // 5. Roof parapets, mechanical penthouses, helipads, Nan Shan slanted crown, MRT stripe & Taipei 101 base/crown/spire.
  const t101 = layout.landmark101;
  const trimItems = [
    { x: t101.x, y: t101.baseH / 2, z: t101.z, w: t101.baseW, h: t101.baseH, d: t101.baseD, rx: 0, rz: 0, day: 0xd3e4e7, night: 0x2a455a },
    { x: t101.x, y: t101.baseH + 0.14, z: t101.z, w: t101.baseW * 0.82, h: 0.28, d: t101.baseD * 0.82, rx: 0, rz: 0, day: 0xf0f6f7, night: 0x3f6b78 },
    { x: t101.x, y: t101.crownY + t101.crownH / 2, z: t101.z, w: 2.35, h: t101.crownH, d: 2.35, rx: 0, rz: 0, day: 0x8ac2ba, night: 0x35697a },
    { x: t101.x, y: t101.crownY + t101.crownH + 0.14, z: t101.z, w: 1.55, h: 0.28, d: 1.55, rx: 0, rz: 0, day: 0xdcf0ed, night: 0x5ca4ad },
    { x: t101.x, y: t101.spireY + t101.spireH / 2, z: t101.z, w: 0.34, h: t101.spireH, d: 0.34, rx: 0, rz: 0, day: 0xe6f0f5, night: 0xb6e8f0 },
  ];
  for (const b of layout.buildings) {
    if (b.kind === 'slanted') {
      trimItems.push({ x: b.x, y: b.h + 0.65, z: b.z, w: b.w * 0.96, h: 1.85, d: b.d * 0.94, rx: 0, rz: -0.24, day: 0x99bddb, night: 0x2b4d75 });
      trimItems.push({ x: b.x + 0.6, y: b.h + 1.5, z: b.z, w: b.w * 0.48, h: 0.24, d: b.d * 0.72, rx: 0, rz: -0.24, day: 0xf4f8fc, night: 0x6ea8d6 });
    } else if (b.kind === 'mrt') {
      trimItems.push({ x: b.x, y: b.h + 0.14, z: b.z, w: b.w + 0.5, h: 0.2, d: b.d + 0.4, rx: 0.08, rz: 0, day: 0xffffff, night: 0xaadced });
      trimItems.push({ x: b.x, y: b.h - 0.04, z: b.z - b.d / 2 - 0.04, w: b.w + 0.3, h: 0.16, d: 0.12, rx: 0, rz: 0, day: 0xd94b57, night: 0xf26c78 });
    } else {
      trimItems.push({ x: b.x, y: b.h + 0.12, z: b.z, w: b.w * 0.94, h: 0.26, d: b.d * 0.94, rx: 0, rz: 0, day: 0xf2f6fb, night: 0x354b6e });
      if (b.h >= 12.4) {
        // Mechanical penthouse & subtle rooftop garden terrace detail visible from high-rise HQ.
        trimItems.push({ x: b.x - b.w * 0.16, y: b.h + 0.45, z: b.z - b.d * 0.12, w: b.w * 0.42, h: 0.52, d: b.d * 0.42, rx: 0, rz: 0, day: 0xd4dfe9, night: 0x2b3f5e });
      }
      if (b.helipad) {
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.27, z: b.z + b.d * 0.08, w: 2.35, h: 0.04, d: 2.35, rx: 0, rz: 0, day: 0x8ea0b2, night: 0x2e435e });
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 1.5, h: 0.02, d: 0.22, rx: 0, rz: 0, day: 0xffffff, night: 0xc2d7f0 });
        trimItems.push({ x: b.x + b.w * 0.1 - 0.5, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, rz: 0, day: 0xffffff, night: 0xc2d7f0 });
        trimItems.push({ x: b.x + b.w * 0.1 + 0.5, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, rz: 0, day: 0xffffff, night: 0xc2d7f0 });
      }
    }
  }
  const trimMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const trimMesh = new T.InstancedMesh(boxGeo, trimMat, trimItems.length);
  trimItems.forEach((item, i) => {
    dummy.position.set(item.x, item.y, item.z);
    dummy.rotation.set(item.rx, 0, item.rz);
    dummy.scale.set(item.w, item.h, item.d);
    dummy.updateMatrix();
    trimMesh.setMatrixAt(i, dummy.matrix);
    trimMesh.setColorAt(i, color.setHex(item.day));
  });
  finalizeInstanced(trimMesh);

  // 6. Taipei 101 iconic 8-tier flared bamboo body (4-sided frustum rotated 45 deg).
  const tierGeo = trackGeo(new T.CylinderGeometry((0.5 / Math.SQRT2) * 2, (0.5 / Math.SQRT2) * 1.64, 1, 4));
  tierGeo.rotateY(Math.PI / 4);
  const tierMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayTierTex }), fogUniforms));
  const tierMesh = new T.InstancedMesh(tierGeo, tierMat, t101.tiers.length);
  t101.tiers.forEach((tier, i) => {
    dummy.position.set(t101.x, tier.y, t101.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(tier.w1, tier.h, tier.w1);
    dummy.updateMatrix();
    tierMesh.setMatrixAt(i, dummy.matrix);
    tierMesh.setColorAt(i, color.setHex(i % 2 ? 0x8bc3bc : 0x7cb6af));
  });
  finalizeInstanced(tierMesh);

  // 7. Grounded structural poles: tree trunks + lamppost shafts.
  const poleItems = [];
  for (const tr of layout.trees) {
    poleItems.push({ x: tr.x, y: 0.32 * tr.s, z: tr.z, r: 0.14 * tr.s, h: 0.68 * tr.s, day: 0x7e5a3e, night: 0x3b2c25 });
  }
  for (const l of layout.lamps) {
    poleItems.push({ x: l.x, y: 0.68, z: l.z, r: 0.055, h: 1.36, day: 0x4b5c73, night: 0x26354d });
  }
  const poleMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const poleMesh = new T.InstancedMesh(poleGeo, poleMat, poleItems.length);
  poleItems.forEach((p, i) => {
    dummy.position.set(p.x, p.y, p.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(p.r * 2, p.h, p.r * 2);
    dummy.updateMatrix();
    poleMesh.setMatrixAt(i, dummy.matrix);
    poleMesh.setColorAt(i, color.setHex(p.day));
  });
  finalizeInstanced(poleMesh);

  // 8. Glowing accents: Taipei 101 tier LED bands, spire beacon, rooftop aviation beacons & streetlights.
  const glowItems = [];
  for (const m of t101.medallions) {
    glowItems.push({ x: t101.x, y: m.y, z: t101.z, w: m.w, h: 0.15, d: m.w, day: 0xe6f8f3, night: 0x72f5ea });
  }
  glowItems.push({
    x: t101.x,
    y: t101.spireY + t101.spireH,
    z: t101.z,
    w: 0.56,
    h: 0.44,
    d: 0.56,
    day: 0xffd27a,
    night: 0xffcb62,
  });
  for (const b of layout.buildings) {
    if (b.beacon) {
      glowItems.push({
        x: b.x + b.w * 0.25,
        y: b.h + (b.kind === 'slanted' ? 1.8 : 0.85),
        z: b.z - b.d * 0.2,
        w: 0.34,
        h: 0.34,
        d: 0.34,
        day: 0xe86b5c,
        night: 0xff6e5e,
      });
    }
  }
  for (const l of layout.lamps) {
    glowItems.push({ x: l.x, y: 1.4, z: l.z, w: 0.24, h: 0.14, d: 0.24, day: 0xfff8e2, night: 0xffda82 });
  }
  const glowMat = trackMat(applyCityFog(new T.MeshBasicMaterial(), fogUniforms));
  const glowMesh = new T.InstancedMesh(boxGeo, glowMat, glowItems.length);
  glowItems.forEach((item, i) => {
    dummy.position.set(item.x, item.y, item.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(item.w, item.h, item.d);
    dummy.updateMatrix();
    glowMesh.setMatrixAt(i, dummy.matrix);
    glowMesh.setColorAt(i, color.setHex(item.day));
  });
  finalizeInstanced(glowMesh);

  // 9. Street trees & park canopy.
  const canopyMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const treePalette = [0x67a872, 0x549865, 0x79b67d, 0x5e9f6b];
  const treeNight = [0x244943, 0x1e3f3b, 0x2a5248, 0x21443f];
  const treeMesh = new T.InstancedMesh(canopyGeo, canopyMat, layout.trees.length);
  layout.trees.forEach((tr, i) => {
    dummy.position.set(tr.x, 0.9 * tr.s, tr.z);
    dummy.rotation.set(0, i * 1.1, 0);
    dummy.scale.set(tr.s * 0.95, tr.s * 0.92, tr.s * 0.95);
    dummy.updateMatrix();
    treeMesh.setMatrixAt(i, dummy.matrix);
    treeMesh.setColorAt(i, color.setHex(treePalette[i % treePalette.length]));
  });
  finalizeInstanced(treeMesh);

  // 10. Subtle Xiangshan green foothills on the far east perimeter.
  const hillGeo = trackGeo(new T.SphereGeometry(1, 10, 7));
  const hillMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const hillMesh = new T.InstancedMesh(hillGeo, hillMat, layout.hills.length);
  layout.hills.forEach((h, i) => {
    dummy.position.set(h.x, -0.4, h.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(h.rx, h.ry, h.rz);
    dummy.updateMatrix();
    hillMesh.setMatrixAt(i, dummy.matrix);
    hillMesh.setColorAt(i, color.setHex(h.tint));
  });
  finalizeInstanced(hillMesh);

  // 11. HQ's own high-rise skyscraper curtain-wall shaft extending from slab down into the street canyon.
  const shaftMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayShaftTex }), fogUniforms));
  const shaftMesh = new T.InstancedMesh(boxGeo, shaftMat, 1);
  shaftMesh.setColorAt(0, color.setHex(0xd4e4f2));
  finalizeInstanced(shaftMesh);

  const worldMeshes = [
    groundMesh,
    plazaMesh,
    flatMesh,
    towerMesh,
    trimMesh,
    tierMesh,
    poleMesh,
    glowMesh,
    treeMesh,
    hillMesh,
  ];
  const allMeshes = [...worldMeshes, shaftMesh];
  for (const m of allMeshes) {
    disposables.meshes.push(m);
    scene.add(m);
  }

  let currentFloor = 1;
  let currentNight = false;
  let isVisible = true;

  function updateVisibility() {
    for (const m of allMeshes) m.visible = isVisible;
  }

  function applyFloor() {
    const yOffset = CITY_FLOOR_Y[currentFloor] ?? CITY_FLOOR_Y[1];
    for (const m of worldMeshes) m.position.y = yOffset;
    // Match HQ footprint: 1F (26×14), 2F (28×12), extending cleanly to the street canyon below.
    const w = currentFloor === 2 ? 27.8 : 25.8;
    const d = currentFloor === 2 ? 11.8 : 13.8;
    const topY = -0.57;
    const shaftH = topY - yOffset;
    dummy.position.set(0, topY - shaftH / 2, 0);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(w, shaftH, d);
    dummy.updateMatrix();
    shaftMesh.setMatrixAt(0, dummy.matrix);
    shaftMesh.instanceMatrix.needsUpdate = true;
    shaftMesh.computeBoundingBox();
    shaftMesh.computeBoundingSphere();
    updateVisibility();
  }

  function applyNight(night) {
    currentNight = !!night;
    fogUniforms.color.value.setHex(currentNight ? NIGHT_FOG : DAY_FOG);
    groundMat.uniforms.uColor.value.setHex(currentNight ? 0x1a2842 : 0xe1ebf6);
    groundMat.uniforms.uEdge.value.setHex(currentNight ? NIGHT_FOG : DAY_FOG);

    plazaMat.map = currentNight ? nightPlazaTex : dayPlazaTex;
    plazaMat.needsUpdate = true;
    towerMat.map = currentNight ? nightFacade : dayFacade;
    towerMat.needsUpdate = true;
    tierMat.map = currentNight ? nightTierTex : dayTierTex;
    tierMat.needsUpdate = true;
    shaftMat.map = currentNight ? nightShaftTex : dayShaftTex;
    shaftMat.needsUpdate = true;

    flatItems.forEach((item, i) => flatMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    flatMesh.instanceColor.needsUpdate = true;

    towerItems.forEach((item, i) => towerMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    towerMesh.instanceColor.needsUpdate = true;

    trimItems.forEach((item, i) => trimMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    trimMesh.instanceColor.needsUpdate = true;

    t101.tiers.forEach((_, i) =>
      tierMesh.setColorAt(i, color.setHex(currentNight ? (i % 2 ? 0x2f6873 : 0x265864) : i % 2 ? 0x8bc3bc : 0x7cb6af))
    );
    tierMesh.instanceColor.needsUpdate = true;

    poleItems.forEach((item, i) => poleMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    poleMesh.instanceColor.needsUpdate = true;

    glowItems.forEach((item, i) => glowMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    glowMesh.instanceColor.needsUpdate = true;

    layout.trees.forEach((_, i) =>
      treeMesh.setColorAt(
        i,
        color.setHex(currentNight ? treeNight[i % treeNight.length] : treePalette[i % treePalette.length])
      )
    );
    treeMesh.instanceColor.needsUpdate = true;

    layout.hills.forEach((h, i) => hillMesh.setColorAt(i, color.setHex(currentNight ? 0x1e3842 : h.tint)));
    hillMesh.instanceColor.needsUpdate = true;

    shaftMesh.setColorAt(0, color.setHex(currentNight ? 0x283f63 : 0xd4e4f2));
    shaftMesh.instanceColor.needsUpdate = true;
  }

  applyFloor();

  return {
    setFloor(id) {
      if (currentFloor === id) return;
      currentFloor = id;
      applyFloor();
    },
    setNight(night) {
      if (currentNight === !!night) return;
      applyNight(night);
    },
    setVisible(visible) {
      isVisible = !!visible;
      updateVisibility();
    },
    dispose() {
      for (const m of disposables.meshes) {
        scene.remove(m);
        m.dispose?.();
      }
      for (const g of disposables.geometries) g.dispose();
      for (const mat of disposables.materials) mat.dispose();
      for (const tex of disposables.textures) tex.dispose();
    },
  };
}
