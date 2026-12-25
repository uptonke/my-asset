// Procedural, offline Taipei Basin & Xinyi CBD architectural diorama for HQ Layer 0 cache.
// HQ sits around 80F overlooking Xinyi landmarks, mid-ring Taipei icons, and far northern hills
// (Songshan Airport, Grand Hotel, National Palace Museum, plus a subtle Beitou-Shilin Tech Park).
import * as T from './vendor/three.module.min.js';

export const PLAZA_CLEARANCE = 3.5;
export const CITY_RADIUS = 102;
// World Y of the surrounding Taipei Basin floor relative to each HQ floor slab (y = 0).
export const CITY_FLOOR_Y = Object.freeze({ 1: -22.0, 2: -25.0 });

const DAY_FOG = 0xdde9f6;
const NIGHT_FOG = 0x203556;
const FOG_START = 46;
const FOG_END = 102;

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
  // Iconic 8-tier flared inverted-frustum bamboo silhouette + podium + crown + spire.
  // Total height ~24.4 m so from ~80F HQ the upper bamboo tiers & spire frame the sky cleanly.
  const tiers = [];
  const medallions = [];
  const baseH = 4.2;
  let y = baseH;
  for (let i = 0; i < 8; i++) {
    const t = i / 7;
    const h = 1.82;
    const w0 = 3.6 - t * 0.34;
    const w1 = 4.35 - t * 0.38;
    tiers.push(Object.freeze({ y: +(y + h / 2).toFixed(3), h, w0: +w0.toFixed(3), w1: +w1.toFixed(3) }));
    medallions.push(Object.freeze({ y: +(y + h * 0.94).toFixed(3), w: +(w1 * 1.02).toFixed(3) }));
    y += h;
  }
  const crownY = y;
  const crownH = 1.85;
  const spireY = crownY + crownH;
  const spireH = 3.8;
  return Object.freeze({
    x,
    z,
    baseW: 5.8,
    baseD: 5.8,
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
    { x: 0, z: -12.6, w: 146, d: 3.6 },
    { x: 0, z: 12.6, w: 146, d: 3.6 },
    { x: 0, z: -31.0, w: 146, d: 3.2 },
    { x: 0, z: 31.0, w: 146, d: 3.2 },
    { x: -19.8, z: 0, w: 3.6, d: 132 },
    { x: 19.8, z: 0, w: 3.6, d: 132 },
    { x: -39.0, z: 0, w: 3.2, d: 132 },
    { x: 39.0, z: 0, w: 3.2, d: 132 },
  ]);

  // White crosswalk stripes & dashed centerlines far below.
  const crosswalks = [];
  for (const sx of [-19.8, 19.8]) {
    for (const sz of [-12.6, 12.6]) {
      for (let i = -2; i <= 2; i++) {
        crosswalks.push({ x: sx + i * 0.62, z: sz + (sz < 0 ? 1.8 : -1.8), w: 0.28, d: 1.0, yaw: 0 });
        crosswalks.push({ x: sx + (sx < 0 ? 1.8 : -1.8), z: sz + i * 0.62, w: 1.0, d: 0.28, yaw: 0 });
      }
    }
  }
  for (const sz of [-12.6, 12.6]) {
    for (let i = -2; i <= 2; i++) {
      crosswalks.push({ x: -8.4 + i * 0.62, z: sz, w: 0.28, d: 2.9, yaw: 0 });
    }
  }
  for (const sz of [-12.6, 12.6]) {
    for (let x = -34; x <= 34; x += 3.2) {
      if (Math.abs(x + 19.8) < 2.8 || Math.abs(x - 19.8) < 2.8 || Math.abs(x + 8.4) < 2.8) continue;
      crosswalks.push({ x, z: sz, w: 1.45, d: 0.14, yaw: 0 });
    }
  }
  for (const sx of [-19.8, 19.8]) {
    for (let z = -26; z <= 26; z += 3.2) {
      if (Math.abs(z + 12.6) < 2.8 || Math.abs(z - 12.6) < 2.8) continue;
      crosswalks.push({ x: sx, z, w: 0.14, d: 1.45, yaw: 0 });
    }
  }

  // Keelung River curving across the north basin between Arena/Xinyi and Songshan/Grand Hotel/NPM/Beitou-Shilin.
  const river = freezeList([
    { x: -50, z: -47.0, w: 26, d: 4.8, yaw: 0.14 },
    { x: -28, z: -46.0, w: 26, d: 5.0, yaw: -0.05 },
    { x: -6, z: -46.8, w: 26, d: 5.0, yaw: -0.07 },
    { x: 16, z: -44.8, w: 26, d: 4.8, yaw: 0.11 },
    { x: 38, z: -42.2, w: 26, d: 4.6, yaw: 0.13 },
    { x: 58, z: -39.2, w: 24, d: 4.4, yaw: 0.12 },
  ]);

  const parks = freezeList([
    { x: 0, z: 0, w: 35.6, d: 21.2 }, // Index 0 = central textured plaza apron
    { x: -10.4, z: 18.8, w: 11.2, d: 5.0 },
    { x: 6.2, z: 18.6, w: 13.8, d: 5.4 },
    { x: 29.4, z: 18.8, w: 12.5, d: 8.8 },
    { x: -29.4, z: 19.0, w: 11.0, d: 8.4 },
    { x: 52.0, z: 10.0, w: 18.0, d: 34.0 }, // Xiangshan green belt
    { x: -25.8, z: -17.2, w: 10.6, d: 9.2 }, // Sun Yat-sen Memorial Hall park lawn
    { x: -23.5, z: -38.8, w: 12.4, d: 9.4 }, // Taipei Arena plaza apron
    { x: -34.0, z: -55.0, w: 15.0, d: 9.0 }, // Beitou-Shilin green tech campus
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

  // === Hero Core Xinyi Landmarks ===
  const landmark101 = buildTaipei101(8.2, -17.4);

  // Nan Shan Plaza (slanted crystalline prism)
  pushB('nanshan', 'slanted', -10.8, -19.2, 5.4, 4.8, 16.2, 0xb2d0e9, 0x213b5e, { beacon: true });
  // Fubon Xinyi A25 (crisp white-framed diagonal-cut glass monolith)
  pushB('fubon-a25', 'fubon', 1.6, -24.4, 4.8, 4.6, 17.6, 0xc6dcf0, 0x243d60, { beacon: true });
  // The Sky Taipei (stepped emerald bamboo-cut glass tower)
  pushB('sky-taipei', 'skytower', 14.2, -19.6, 4.4, 4.4, 15.8, 0x8cc2be, 0x21525e, { beacon: true });
  // Four Seasons Taipei (silver-white vertical-fin tower with recessed sky terraces — prominent next to 101!)
  pushB('four-seasons', 'fourseasons', 2.0, -18.2, 4.4, 4.0, 12.8, 0xe8eef4, 0x344c6e);
  // Tao Zhu Yin Yuan (signature helical twisting double-wing tower — prominently placed beside Sky Taipei!)
  pushB('taozhu-base', 'podium', 16.0, -26.2, 4.8, 4.2, 1.4, 0xc6d8ce, 0x24403d);

  // Sun Yat-sen Memorial Hall (golden sweeping roof + crimson wall + jade reflection pool)
  pushB('sysmh', 'palace-gold', -25.8, -17.2, 7.6, 5.8, 3.2, 0xd8b27c, 0x5c4738);

  // === Mid-distance Taipei Ring ===
  // Taipei Arena (elliptical dome rendered separately; base podium listed here)
  pushB('arena-base', 'arena', -23.5, -38.8, 9.0, 6.6, 1.8, 0xd9e3ed, 0x2c4264);
  // Taipei Twin Towers (C1/D1 asymmetric stepped glass twin towers on west flank)
  pushB('twin-a', 'twin', -34.8, -18.8, 4.8, 4.2, 18.6, 0xb6cfe5, 0x223b5e, { beacon: true });
  pushB('twin-b', 'twin', -34.8, -24.6, 4.8, 4.2, 14.8, 0xc5daec, 0x263f62, { beacon: true });
  // Mitsui Shopping Park LaLaport Nangang (wide stepped massing with warm wood louvers & green decks)
  pushB('lalaport', 'lalaport', 34.4, -18.4, 9.4, 6.4, 5.2, 0xe8e3da, 0x3e4452);

  // === Far Horizon Iconic Silhouettes ===
  // Songshan Airport (terminal + ATC tower; runway & mini jets added as dedicated details)
  pushB('tsa-terminal', 'terminal', 10.0, -54.0, 11.4, 3.6, 2.8, 0xe6edf4, 0x364f70);
  pushB('tsa-atc', 'tower', 17.2, -53.2, 1.6, 1.6, 6.4, 0xf2f6fa, 0x5f7da6, { beacon: true });
  // Grand Hotel (crimson palace body + double-eave golden roof perched near north foothill)
  pushB('grand-hotel', 'grandhotel', -14.0, -55.8, 10.6, 5.2, 4.2, 0xb84644, 0x6f2d35);
  // National Palace Museum (white stepped walls + jade-green glazed roof on north-east hillside)
  pushB('npm', 'npm', 4.0, -61.8, 9.8, 5.2, 3.8, 0xf0f3ef, 0x45575f);
  // Beitou-Shilin Technology Park (subtle NW Easter egg: twin streamlined white-cyan R&D halls)
  pushB('bstp-a', 'techpark', -36.5, -54.0, 5.6, 3.8, 7.6, 0xe4eff7, 0x284d69);
  pushB('bstp-b', 'techpark', -30.0, -57.2, 4.8, 3.4, 6.2, 0xd4eaf2, 0x23445e);

  // === Supporting Xinyi CBD & Taipei Basin infill towers ===
  pushB('breeze-l', 'tower', -4.2, -18.8, 4.8, 4.2, 11.2, 0xd1e0ed, 0x263d5c, { helipad: true });
  pushB('fubon-nw', 'tower', -15.8, -24.8, 5.4, 4.8, 12.6, 0xd9e4ee, 0x293e5d);
  pushB('tower-n1', 'tower', -8.0, -26.2, 5.6, 4.6, 13.8, 0xb8d1e6, 0x243a5a);
  pushB('tower-n3', 'tower', 2.8, -37.2, 6.2, 5.2, 13.6, 0xb2cde3, 0x213654);
  pushB('tower-n4', 'tower', -6.8, -37.8, 5.8, 5.2, 11.6, 0xd2e1ee, 0x283e5d);
  pushB('tower-n5', 'tower', 12.8, -37.8, 5.8, 5.0, 14.4, 0xadc8dd, 0x1f3552);

  // West flank infill
  pushB('west-3', 'tower', -26.4, -6.2, 5.2, 6.0, 12.2, 0xd9e3ed, 0x293e5d, { helipad: true });
  pushB('west-4', 'tower', -33.6, -5.8, 5.4, 5.8, 13.2, 0xc0d6e9, 0x243b59);
  pushB('west-5', 'podium', -26.6, 4.6, 5.4, 6.2, 9.8, 0xe3e9ef, 0x2d415d);
  pushB('west-6', 'tower', -33.8, 5.2, 5.2, 5.8, 11.4, 0xc6daea, 0x263c59);

  // East flank infill
  pushB('east-1', 'tower', 25.4, -17.6, 5.0, 4.6, 12.4, 0xc3d9ec, 0x243957);
  pushB('east-3', 'tower', 26.4, -6.4, 5.4, 5.8, 11.8, 0xd9e3ee, 0x283d5b, { helipad: true });
  pushB('east-4', 'tower', 33.6, -5.6, 5.4, 6.0, 13.0, 0xbfd5e8, 0x233856);
  pushB('east-5', 'podium', 26.4, 4.6, 5.6, 6.0, 8.8, 0xe5ebf1, 0x2e425f);
  pushB('east-6', 'tower', 33.8, 5.2, 5.2, 5.6, 10.6, 0xc8dcea, 0x263c5a);
  pushB('east-7', 'tower', 26.4, -25.4, 5.4, 4.6, 11.4, 0xdbe5ee, 0x293e5b);

  // Foreground (+z): realistic mid-rise Xinyi rooftops safely BELOW 80F HQ floor slab.
  pushB('mrt-canopy', 'mrt', -6.8, 17.6, 5.6, 2.6, 2.2, 0x82becf, 0x2b6278);
  pushB('pavilion-1', 'podium', 12.2, 18.2, 4.8, 3.6, 9.6, 0xe5ebf1, 0x334766);
  pushB('pavilion-2', 'podium', -14.8, 18.4, 4.2, 3.4, 10.4, 0xdce5ee, 0x304462);
  pushB('low-se-1', 'podium', 26.0, 25.0, 5.4, 4.4, 9.2, 0xe0e7ee, 0x2e425e);
  pushB('low-sw-1', 'podium', -26.2, 25.0, 5.4, 4.4, 9.8, 0xdbe4ed, 0x2c405c);

  // Soft low distant southern silhouette blocks beyond the park boulevard.
  let idx = 0;
  for (let x = -36; x <= 36; x += 12) {
    const w = 6.2 + rand() * 2.0;
    const d = 4.6 + rand() * 1.4;
    const h = 7.2 + rand() * 3.0;
    pushB(`south-far-${idx}`, 'podium', x, 37.8, w, d, h, 0xdce6f0, 0x293e5d);
    idx++;
  }
  // Low outer flank context blocks
  const outerPalette = [0xc7dbe9, 0xd6e2ed, 0xb7cfe3, 0xe0e7ef];
  const outerNight = [0x223654, 0x273c5b, 0x1e324f, 0x2b405f];
  for (const ringX of [-54.0, 54.0]) {
    for (const z of [-6.0, 8.0]) {
      const h = 7.5 + rand() * 5.0;
      pushB(
        `outer-${idx}`,
        'tower',
        ringX,
        z,
        5.8,
        5.4,
        h,
        outerPalette[idx % outerPalette.length],
        outerNight[idx % outerNight.length]
      );
      idx++;
    }
  }

  // Street trees down on the canyon floor around the base plaza, parks & landmarks.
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
    [-2.5, 17.8, 0.98],
    [4.4, 19.2, 1.04],
    [8.0, 17.8, 0.9],
    [-21.8, -14.2, 0.92],
    [-29.8, -14.2, 0.92],
    [-21.8, -20.2, 0.88],
    [-29.8, -20.2, 0.88],
    [45.5, 4.0, 1.28],
    [47.8, 10.5, 1.38],
    [51.2, 7.5, 1.44],
    [-28.5, -52.0, 1.0],
    [-40.5, -52.0, 1.0],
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

  // Taipei Basin surrounding hills: Xiangshan (east) + Yangmingshan / Yuanshan foothills (north).
  const hills = freezeList([
    { x: 54, z: 12, rx: 16, ry: 9.5, rz: 20, tint: 0x95bc99 },
    { x: 62, z: 0, rx: 15, ry: 12.2, rz: 18, tint: 0x86b28f },
    { x: 56, z: 28, rx: 16, ry: 7.4, rz: 15, tint: 0x9dc29e },
    // North hills cradling Grand Hotel & National Palace Museum
    { x: -14, z: -64, rx: 22, ry: 10.5, rz: 12, tint: 0x89b392 },
    { x: 6, z: -70, rx: 24, ry: 12.0, rz: 13, tint: 0x7fa98a },
    { x: -34, z: -66, rx: 20, ry: 9.2, rz: 12, tint: 0x92ba98 },
  ]);

  cachedLayout = Object.freeze({
    groundRadius: CITY_RADIUS,
    landmark101,
    roads,
    crosswalks: freezeList(crosswalks),
    river,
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

// Radial horizon haze + gentle street-canyon altitude mist calibrated for ~80F HQ elevation.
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
        'float cityDist = length(vCityWorld.xz);\nfloat radialFog = smoothstep(uFogNear, uFogFar, cityDist) * 0.78;\nfloat altMist = smoothstep(-8.0, -24.5, vCityWorld.y) * 0.36;\nfloat cityFog = clamp(max(radialFog, altMist), 0.0, 0.88);\ngl_FragColor.rgb = mix(gl_FragColor.rgb, uFogColor, cityFog);\n#include <dithering_fragment>'
      );
  };
  material.customProgramCacheKey = () => 'hq-city-80f-fog-inst';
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
  const dayShaftTex = trackTex(makeFacadeTexture(false, 4, 3.0));
  const nightShaftTex = trackTex(makeFacadeTexture(true, 4, 3.0));
  const dayPlazaTex = trackTex(makePlazaTexture(false));
  const nightPlazaTex = trackTex(makePlazaTexture(true));

  const dummy = new T.Object3D();
  const color = new T.Color();
  const boxGeo = trackGeo(new T.BoxGeometry(1, 1, 1));
  const poleGeo = trackGeo(new T.CylinderGeometry(0.5, 0.58, 1, 6));
  const canopyGeo = trackGeo(new T.SphereGeometry(0.62, 8, 6));
  const domeGeo = trackGeo(new T.SphereGeometry(0.5, 16, 10, 0, Math.PI * 2, 0, Math.PI * 0.56));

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
          float mixEdge = smoothstep(0.35, 0.88, d);
          float alpha = 1.0 - smoothstep(0.66, 0.99, d);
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

  // 3. Flat civic surfaces: roads, river, parks, runway, reflection pond, crosswalks, curbs & planters.
  const flatItems = [];
  for (const r of layout.roads) {
    flatItems.push({ x: r.x, y: -0.01, z: r.z, w: r.w, h: 0.04, d: r.d, yaw: 0, day: 0xb2c0d0, night: 0x1a2841 });
  }
  for (const rv of layout.river) {
    flatItems.push({ x: rv.x, y: -0.015, z: rv.z, w: rv.w, h: 0.04, d: rv.d, yaw: rv.yaw, day: 0x8fc3e6, night: 0x17345a });
  }
  for (let i = 1; i < layout.parks.length; i++) {
    const p = layout.parks[i];
    flatItems.push({ x: p.x, y: 0.03, z: p.z, w: p.w, h: 0.04, d: p.d, yaw: p.yaw ?? 0, day: 0xb7d5b8, night: 0x1e3940 });
  }
  // Cuihu reflection pond in front of Sun Yat-sen Memorial Hall
  flatItems.push({ x: -25.8, y: 0.06, z: -13.6, w: 6.2, h: 0.02, d: 1.6, yaw: 0, day: 0x7cb9d8, night: 0x1d4060 });
  // Songshan Airport runway + apron + threshold stripes
  flatItems.push({ x: 8.0, y: 0.015, z: -49.6, w: 28.0, h: 0.04, d: 3.8, yaw: -0.07, day: 0x8e9fb0, night: 0x202d42 });
  for (let rx = -4; rx <= 20; rx += 3.0) {
    flatItems.push({ x: rx, y: 0.04, z: -49.6 + (rx - 8) * 0.07, w: 1.5, h: 0.02, d: 0.22, yaw: -0.07, day: 0xffffff, night: 0xd4e2f5 });
  }
  for (const cw of layout.crosswalks) {
    flatItems.push({ x: cw.x, y: 0.017, z: cw.z, w: cw.w, h: 0.022, d: cw.d, yaw: cw.yaw, day: 0xffffff, night: 0x9ab4d6 });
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

  // 4. Primary CBD & landmark tower shafts with day/night curtain-wall facade texture.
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

  // 5. Landmark architectural trims: roofs, Tao Zhu helical twisting floors, Fubon A25, Sky Taipei,
  // Four Seasons fins, Twin Towers skybridge, LaLaport decks, SYS Memorial / Grand Hotel / NPM roofs,
  // Songshan parked jets, and Taipei 101 base/crown/spire.
  const t101 = layout.landmark101;
  const trimItems = [
    // Taipei 101 podium, crown & spire
    { x: t101.x, y: t101.baseH / 2, z: t101.z, w: t101.baseW, h: t101.baseH, d: t101.baseD, rx: 0, ry: 0, rz: 0, day: 0xd3e4e7, night: 0x2a455a },
    { x: t101.x, y: t101.baseH + 0.16, z: t101.z, w: t101.baseW * 0.84, h: 0.34, d: t101.baseD * 0.84, rx: 0, ry: 0, rz: 0, day: 0xf0f6f7, night: 0x3f6b78 },
    { x: t101.x, y: t101.crownY + t101.crownH / 2, z: t101.z, w: 2.55, h: t101.crownH, d: 2.55, rx: 0, ry: 0, rz: 0, day: 0x8ac2ba, night: 0x35697a },
    { x: t101.x, y: t101.crownY + t101.crownH + 0.18, z: t101.z, w: 1.72, h: 0.34, d: 1.72, rx: 0, ry: 0, rz: 0, day: 0xdcf0ed, night: 0x5ca4ad },
    { x: t101.x, y: t101.spireY + t101.spireH / 2, z: t101.z, w: 0.36, h: t101.spireH, d: 0.36, rx: 0, ry: 0, rz: 0, day: 0xe6f0f5, night: 0xb6e8f0 },
    // Taipei Twin Towers podium bridge
    { x: -34.8, y: 1.5, z: -21.7, w: 5.2, h: 3.0, d: 9.8, rx: 0, ry: 0, rz: 0, day: 0xdbe5ef, night: 0x2c4260 },
    // Two miniature static white aircraft parked on Songshan Airport apron
    { x: 5.0, y: 0.42, z: -51.6, w: 2.2, h: 0.42, d: 0.5, rx: 0, ry: 0.4, rz: 0, day: 0xffffff, night: 0xdce7f5 },
    { x: 5.0, y: 0.4, z: -51.6, w: 0.65, h: 0.12, d: 2.3, rx: 0, ry: 0.4, rz: 0, day: 0xe4eef8, night: 0xbccfe8 },
    { x: 11.5, y: 0.42, z: -51.3, w: 2.2, h: 0.42, d: 0.5, rx: 0, ry: -0.3, rz: 0, day: 0xffffff, night: 0xdce7f5 },
    { x: 11.5, y: 0.4, z: -51.3, w: 0.65, h: 0.12, d: 2.3, rx: 0, ry: -0.3, rz: 0, day: 0xe4eef8, night: 0xbccfe8 },
  ];

  // Tao Zhu Yin Yuan: 14 twisting helical double-wing tiers with lush green terrace edges!
  for (let i = 0; i < 14; i++) {
    const yaw = i * 0.088; // ~70 deg total helical twist
    const y = 1.65 + i * 0.72;
    trimItems.push({ x: 16.0, y, z: -26.2, w: 5.1, h: 0.52, d: 2.0, rx: 0, ry: yaw, rz: 0, day: 0xe8efe9, night: 0x3b5954 });
    trimItems.push({ x: 16.0, y: y + 0.27, z: -26.2, w: 5.35, h: 0.11, d: 2.22, rx: 0, ry: yaw, rz: 0, day: 0x61a66d, night: 0x26543d });
  }
  // Central core spine of Tao Zhu Yin Yuan
  trimItems.push({ x: 16.0, y: 6.2, z: -26.2, w: 1.65, h: 10.6, d: 1.65, rx: 0, ry: 0, rz: 0, day: 0xc5d6cc, night: 0x2e4a47 });

  for (const b of layout.buildings) {
    if (b.kind === 'slanted') {
      trimItems.push({ x: b.x, y: b.h + 0.65, z: b.z, w: b.w * 0.96, h: 1.9, d: b.d * 0.94, rx: 0, ry: 0, rz: -0.24, day: 0x99bddb, night: 0x2b4d75 });
      trimItems.push({ x: b.x + 0.6, y: b.h + 1.5, z: b.z, w: b.w * 0.48, h: 0.24, d: b.d * 0.72, rx: 0, ry: 0, rz: -0.24, day: 0xf4f8fc, night: 0x6ea8d6 });
    } else if (b.kind === 'fubon') {
      // Crisp white architectural outer frame + diagonal crown
      trimItems.push({ x: b.x, y: b.h + 0.55, z: b.z, w: b.w * 0.98, h: 1.4, d: b.d * 0.98, rx: 0.16, ry: 0, rz: 0.16, day: 0xf5f8fc, night: 0x456991 });
      trimItems.push({ x: b.x, y: b.h / 2, z: b.z - b.d / 2, w: b.w + 0.18, h: b.h, d: 0.24, rx: 0, ry: 0, rz: 0, day: 0xf2f6fb, night: 0x385073 });
    } else if (b.kind === 'skytower') {
      // Stepped bamboo-cut emerald crown
      for (let s = 0; s < 3; s++) {
        trimItems.push({
          x: b.x,
          y: b.h + 0.4 + s * 0.62,
          z: b.z,
          w: b.w * (0.86 - s * 0.18),
          h: 0.55,
          d: b.d * (0.86 - s * 0.18),
          rx: 0,
          ry: s * 0.25,
          rz: 0,
          day: s % 2 ? 0xd9efec : 0x7cbdb6,
          night: s % 2 ? 0x5ab8b8 : 0x2c6e78,
        });
      }
    } else if (b.kind === 'fourseasons') {
      // Silver-white vertical cornice & recessed sky terrace
      trimItems.push({ x: b.x, y: b.h + 0.25, z: b.z, w: b.w * 1.02, h: 0.45, d: b.d * 1.02, rx: 0, ry: 0, rz: 0, day: 0xf8fbff, night: 0x7298bf });
      trimItems.push({ x: b.x, y: b.h * 0.72, z: b.z, w: b.w * 1.06, h: 0.22, d: b.d * 1.06, rx: 0, ry: 0, rz: 0, day: 0xffffff, night: 0x5d82ab });
    } else if (b.kind === 'palace-gold') {
      // Sun Yat-sen Memorial Hall iconic sweeping golden Chinese roof
      trimItems.push({ x: b.x, y: b.h + 0.55, z: b.z, w: b.w + 1.4, h: 0.65, d: b.d + 1.2, rx: 0, ry: 0, rz: 0, day: 0xe6b94c, night: 0xc99636 });
      trimItems.push({ x: b.x, y: b.h + 1.25, z: b.z, w: b.w * 0.78, h: 0.9, d: b.d * 0.7, rx: 0, ry: 0, rz: 0, day: 0xf0c75c, night: 0xd9a845 });
      trimItems.push({ x: b.x, y: b.h + 1.78, z: b.z, w: b.w * 0.56, h: 0.25, d: 0.5, rx: 0, ry: 0, rz: 0, day: 0xfff0b3, night: 0xffe080 });
    } else if (b.kind === 'grandhotel') {
      // Grand Hotel crimson base + sweeping double-eave golden palace roof
      trimItems.push({ x: b.x, y: b.h + 0.45, z: b.z, w: b.w + 1.5, h: 0.7, d: b.d + 1.3, rx: 0, ry: 0, rz: 0, day: 0xe6b53c, night: 0xd99e30 });
      trimItems.push({ x: b.x, y: b.h + 1.2, z: b.z, w: b.w * 0.72, h: 0.95, d: b.d * 0.68, rx: 0, ry: 0, rz: 0, day: 0xf2c84e, night: 0xebba46 });
      trimItems.push({ x: b.x, y: b.h + 1.8, z: b.z, w: b.w * 0.48, h: 0.35, d: 0.7, rx: 0, ry: 0, rz: 0, day: 0xffdf7a, night: 0xffd263 });
    } else if (b.kind === 'npm') {
      // National Palace Museum white terrace + jade-green glazed palace roof
      trimItems.push({ x: b.x, y: b.h + 0.42, z: b.z, w: b.w + 1.1, h: 0.65, d: b.d + 1.0, rx: 0, ry: 0, rz: 0, day: 0x4b947f, night: 0x2b6e60 });
      trimItems.push({ x: b.x, y: b.h + 1.05, z: b.z, w: b.w * 0.72, h: 0.75, d: b.d * 0.66, rx: 0, ry: 0, rz: 0, day: 0x5aa891, night: 0x3b8575 });
    } else if (b.kind === 'lalaport') {
      // Stepped wood-louvered retail deck + lush green rooftop terrace
      trimItems.push({ x: b.x, y: b.h + 0.35, z: b.z, w: b.w * 0.96, h: 0.55, d: b.d * 0.96, rx: 0, ry: 0, rz: 0, day: 0xd6b489, night: 0x6e5942 });
      trimItems.push({ x: b.x - 1.4, y: b.h + 0.7, z: b.z, w: b.w * 0.52, h: 0.16, d: b.d * 0.66, rx: 0, ry: 0, rz: 0, day: 0x76b078, night: 0x2b5e43 });
    } else if (b.kind === 'techpark') {
      // Beitou-Shilin sleek streamlined white roof + cyan stripe accent
      trimItems.push({ x: b.x, y: b.h + 0.28, z: b.z, w: b.w + 0.35, h: 0.42, d: b.d + 0.2, rx: 0, ry: 0, rz: 0, day: 0xf7fbff, night: 0x7fbcd4 });
      trimItems.push({ x: b.x, y: b.h + 0.08, z: b.z + b.d / 2 + 0.05, w: b.w, h: 0.2, d: 0.12, rx: 0, ry: 0, rz: 0, day: 0x45c4d6, night: 0x6be8f5 });
    } else if (b.kind === 'terminal') {
      trimItems.push({ x: b.x, y: b.h + 0.22, z: b.z, w: b.w + 0.8, h: 0.36, d: b.d + 0.8, rx: 0, ry: 0, rz: 0, day: 0xf7fafe, night: 0x7599bf });
    } else if (b.kind === 'twin') {
      trimItems.push({ x: b.x, y: b.h + 0.35, z: b.z, w: b.w * 0.94, h: 0.65, d: b.d * 0.94, rx: 0, ry: 0, rz: 0, day: 0xf0f6fc, night: 0x4b6e99 });
    } else if (b.kind === 'mrt') {
      trimItems.push({ x: b.x, y: b.h + 0.14, z: b.z, w: b.w + 0.5, h: 0.2, d: b.d + 0.4, rx: 0.08, ry: 0, rz: 0, day: 0xffffff, night: 0xaadced });
      trimItems.push({ x: b.x, y: b.h - 0.04, z: b.z - b.d / 2 - 0.04, w: b.w + 0.3, h: 0.16, d: 0.12, rx: 0, ry: 0, rz: 0, day: 0xd94b57, night: 0xf26c78 });
    } else if (b.kind !== 'arena') {
      trimItems.push({ x: b.x, y: b.h + 0.12, z: b.z, w: b.w * 0.94, h: 0.26, d: b.d * 0.94, rx: 0, ry: 0, rz: 0, day: 0xf2f6fb, night: 0x354b6e });
      if (b.h >= 12.2) {
        trimItems.push({ x: b.x - b.w * 0.16, y: b.h + 0.45, z: b.z - b.d * 0.12, w: b.w * 0.42, h: 0.52, d: b.d * 0.42, rx: 0, ry: 0, rz: 0, day: 0xd4dfe9, night: 0x2b3f5e });
      }
      if (b.helipad) {
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.27, z: b.z + b.d * 0.08, w: 2.35, h: 0.04, d: 2.35, rx: 0, ry: 0, rz: 0, day: 0x8ea0b2, night: 0x2e435e });
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 1.5, h: 0.02, d: 0.22, rx: 0, ry: 0, rz: 0, day: 0xffffff, night: 0xc2d7f0 });
        trimItems.push({ x: b.x + b.w * 0.1 - 0.5, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, ry: 0, rz: 0, day: 0xffffff, night: 0xc2d7f0 });
        trimItems.push({ x: b.x + b.w * 0.1 + 0.5, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, ry: 0, rz: 0, day: 0xffffff, night: 0xc2d7f0 });
      }
    }
  }
  const trimMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const trimMesh = new T.InstancedMesh(boxGeo, trimMat, trimItems.length);
  trimItems.forEach((item, i) => {
    dummy.position.set(item.x, item.y, item.z);
    dummy.rotation.set(item.rx, item.ry, item.rz);
    dummy.scale.set(item.w, item.h, item.d);
    dummy.updateMatrix();
    trimMesh.setMatrixAt(i, dummy.matrix);
    trimMesh.setColorAt(i, color.setHex(item.day));
  });
  finalizeInstanced(trimMesh);

  // 6. Taipei Arena silver-white elliptical dome roof.
  const domeMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const domeMesh = new T.InstancedMesh(domeGeo, domeMat, 1);
  dummy.position.set(-23.5, 1.4, -38.8);
  dummy.rotation.set(0, 0, 0);
  dummy.scale.set(9.6, 5.8, 7.2);
  dummy.updateMatrix();
  domeMesh.setMatrixAt(0, dummy.matrix);
  domeMesh.setColorAt(0, color.setHex(0xeef3f8));
  finalizeInstanced(domeMesh);

  // 7. Taipei 101 iconic 8-tier flared bamboo body (4-sided frustum rotated 45 deg).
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

  // 8. Grounded structural poles: tree trunks + lamppost shafts.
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

  // 9. Glowing accents: Taipei 101 tier LED bands, spire beacon, Taipei Arena LED band, aviation beacons & streetlights.
  const glowItems = [];
  for (const m of t101.medallions) {
    glowItems.push({ x: t101.x, y: m.y, z: t101.z, w: m.w, h: 0.18, d: m.w, day: 0xe6f8f3, night: 0x72f5ea });
  }
  glowItems.push({ x: t101.x, y: t101.spireY + t101.spireH, z: t101.z, w: 0.62, h: 0.48, d: 0.62, day: 0xffd27a, night: 0xffcb62 });
  // Taipei Arena perimeter LED halo
  glowItems.push({ x: -23.5, y: 1.85, z: -38.8, w: 9.2, h: 0.24, d: 6.8, day: 0x9fc8f5, night: 0x7c9eff });
  for (const b of layout.buildings) {
    if (b.beacon) {
      glowItems.push({
        x: b.x + b.w * 0.25,
        y: b.h + (b.kind === 'slanted' ? 1.8 : b.kind === 'skytower' ? 2.1 : 0.85),
        z: b.z - b.d * 0.2,
        w: 0.36,
        h: 0.36,
        d: 0.36,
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

  // 10. Street trees & park canopy.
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

  // 11. Taipei Basin foothills (Xiangshan + Yangmingshan/Yuanshan).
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

  // 12. HQ's own ~80F skyscraper glass curtain-wall shaft extending down into the Taipei Basin mist.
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
    domeMesh,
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

    domeMesh.setColorAt(0, color.setHex(currentNight ? 0x354d73 : 0xeef3f8));
    domeMesh.instanceColor.needsUpdate = true;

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
