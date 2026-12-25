// Procedural, offline realism-oriented Taipei Basin & Xinyi CBD architectural diorama.
// All geometry, facade textures, and shading run locally under HQ's strict connect-src 'none' CSP
// and bake into Layer 0 so steady-state animation adds zero extra draw calls.
import * as T from './vendor/three.module.min.js';

export const PLAZA_CLEARANCE = 3.5;
export const CITY_RADIUS = 108;
// World Y of the Taipei Basin ground relative to each HQ floor slab (y = 0, ~80F view).
export const CITY_FLOOR_Y = Object.freeze({ 1: -22.0, 2: -25.0 });

const DAY_FOG = 0xd2dfec;
const NIGHT_FOG = 0x121d33;
const FOG_START = 48;
const FOG_END = 108;

function rng(seed = 101024) {
  let s = seed >>> 0;
  return () => {
    s = (1664525 * s + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

const freezeList = (items) => Object.freeze(items.map((item) => Object.freeze(item)));

function buildTaipei101(x, z) {
  // Authentic 8-tier flared inverted-frustum bamboo modules + stepped mall podium + crown + spire.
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

function overlapsRect(ax, az, aw, ad, bx0, bz0, bx1, bz1, pad = 0.6) {
  return ax + aw / 2 + pad > bx0 && ax - aw / 2 - pad < bx1 && az + ad / 2 + pad > bz0 && az - ad / 2 - pad < bz1;
}

let cachedLayout;

export function cityLayout() {
  if (cachedLayout) return cachedLayout;
  const rand = rng(20261225);

  // Union HQ footprint: x in [-14, 14], z in [-7, 7]. Plaza buffer: [-17.5, 17.5] x [-10.5, 10.5].
  const roads = freezeList([
    { x: 0, z: -12.6, w: 152, d: 3.6 },
    { x: 0, z: 12.6, w: 152, d: 3.6 },
    { x: 0, z: -31.0, w: 152, d: 3.2 },
    { x: 0, z: 31.0, w: 152, d: 3.2 },
    { x: -19.8, z: 0, w: 3.6, d: 136 },
    { x: 19.8, z: 0, w: 3.6, d: 136 },
    { x: -39.0, z: 0, w: 3.2, d: 136 },
    { x: 39.0, z: 0, w: 3.2, d: 136 },
  ]);

  // White crosswalk stripes, stop bars & dashed lane centerlines.
  const crosswalks = [];
  for (const sx of [-19.8, 19.8]) {
    for (const sz of [-12.6, 12.6]) {
      for (let i = -2; i <= 2; i++) {
        crosswalks.push({ x: sx + i * 0.62, z: sz + (sz < 0 ? 1.85 : -1.85), w: 0.26, d: 0.95, yaw: 0 });
        crosswalks.push({ x: sx + (sx < 0 ? 1.85 : -1.85), z: sz + i * 0.62, w: 0.95, d: 0.26, yaw: 0 });
      }
    }
  }
  for (const sz of [-12.6, 12.6]) {
    for (let i = -2; i <= 2; i++) {
      crosswalks.push({ x: -8.4 + i * 0.62, z: sz, w: 0.26, d: 2.9, yaw: 0 });
    }
  }
  for (const sz of [-12.6, 12.6]) {
    for (let x = -46; x <= 46; x += 3.2) {
      if (Math.abs(x + 19.8) < 2.8 || Math.abs(x - 19.8) < 2.8 || Math.abs(x + 8.4) < 2.8) continue;
      crosswalks.push({ x, z: sz, w: 1.4, d: 0.12, yaw: 0 });
    }
  }
  for (const sx of [-19.8, 19.8]) {
    for (let z = -26; z <= 26; z += 3.2) {
      if (Math.abs(z + 12.6) < 2.8 || Math.abs(z - 12.6) < 2.8) continue;
      crosswalks.push({ x: sx, z, w: 0.12, d: 1.4, yaw: 0 });
    }
  }

  // Keelung River curving across the north Taipei Basin (Dazhi / Songshan / Yuanshan corridor).
  const river = freezeList([
    { x: -50, z: -47.0, w: 26, d: 5.0, yaw: 0.14 },
    { x: -28, z: -46.0, w: 26, d: 5.2, yaw: -0.05 },
    { x: -6, z: -46.8, w: 26, d: 5.2, yaw: -0.07 },
    { x: 16, z: -44.8, w: 26, d: 5.0, yaw: 0.11 },
    { x: 38, z: -42.2, w: 26, d: 4.8, yaw: 0.13 },
    { x: 58, z: -39.2, w: 24, d: 4.6, yaw: 0.12 },
  ]);

  // Landscaped parks, riverside greenways (河濱公園), and monument lawns.
  const parks = freezeList([
    { x: 0, z: 0, w: 35.6, d: 21.2 }, // Index 0 = central textured granite plaza apron
    { x: -10.4, z: 18.8, w: 11.2, d: 5.0 },
    { x: 6.2, z: 18.6, w: 13.8, d: 5.4 },
    { x: 29.4, z: 18.8, w: 12.5, d: 8.8 },
    { x: -29.4, z: 19.0, w: 11.0, d: 8.4 },
    { x: 52.0, z: 10.0, w: 18.0, d: 34.0 }, // Xiangshan green belt
    { x: -25.8, z: -17.2, w: 10.8, d: 9.4 }, // Sun Yat-sen Memorial Hall park lawn
    { x: -23.5, z: -38.8, w: 12.4, d: 9.4 }, // Taipei Arena apron
    { x: -34.0, z: -55.0, w: 15.0, d: 9.0 }, // Beitou-Shilin green tech campus
    // Keelung River greenbanks (河濱公園)
    { x: -14.0, z: -49.5, w: 46.0, d: 2.2 },
    { x: -10.0, z: -42.8, w: 42.0, d: 2.2 },
    { x: 18.0, z: -40.8, w: 32.0, d: 2.0 },
    // Small plaza lawn beds around HQ base
    { x: -15.6, z: 9.2, w: 3.4, d: 1.9 },
    { x: 15.6, z: 9.2, w: 3.4, d: 1.9 },
    { x: 10.6, z: 9.2, w: 4.8, d: 1.9 },
    { x: 1.4, z: 9.2, w: 6.8, d: 1.9 },
    { x: -15.6, z: -9.2, w: 3.4, d: 1.9 },
    { x: 15.6, z: -9.2, w: 3.4, d: 1.9 },
  ]);

  const buildings = [];
  const pushB = (id, kind, x, z, w, d, h, tint, nightTint = 0x1e2b40, extra = {}) => {
    buildings.push({ id, kind, x, z, w, d, h, y: h / 2, yaw: 0, tint, nightTint, ...extra });
  };

  // === Hero Core Xinyi Landmarks (realistic architectural albedos) ===
  const landmark101 = buildTaipei101(8.2, -17.4);

  // Nan Shan Plaza (muted reflective blue-steel prism)
  pushB('nanshan', 'slanted', -10.8, -19.2, 5.4, 4.8, 16.2, 0x7a96b2, 0x1d2f48, { beacon: true, mat: 'glass' });
  // Fubon Xinyi A25 (crisp limestone-framed silver-blue glass monolith)
  pushB('fubon-a25', 'fubon', 1.6, -24.4, 4.8, 4.6, 17.6, 0x8ea6bd, 0x1f314b, { beacon: true, mat: 'glass' });
  // The Sky Taipei (realistic deep celadon-slate glass tower)
  pushB('sky-taipei', 'skytower', 14.2, -19.6, 4.4, 4.4, 15.8, 0x5c8b89, 0x193d45, { beacon: true, mat: 'glass' });
  // Four Seasons Taipei (warm champagne-silver vertical-fin luxury tower)
  pushB('four-seasons', 'fourseasons', 2.0, -18.2, 4.4, 4.0, 12.8, 0xbec4cc, 0x2a394e, { mat: 'stone' });
  // Tao Zhu Yin Yuan (signature helical twisting double-wing green tower)
  pushB('taozhu-base', 'podium', 16.0, -26.2, 4.8, 4.2, 1.4, 0x8da095, 0x1f3532, { mat: 'stone' });

  // Sun Yat-sen Memorial Hall (warm ochre stone base + real pitched golden roof)
  pushB('sysmh', 'palace-gold', -25.8, -17.2, 7.6, 5.8, 2.8, 0xb58d5e, 0x4b3b2e, { mat: 'stone' });

  // === Mid-distance Taipei Ring ===
  pushB('arena-base', 'arena', -23.5, -38.8, 9.0, 6.6, 1.8, 0x9aa4b2, 0x223248, { mat: 'stone' });
  pushB('twin-a', 'twin', -34.8, -18.8, 4.8, 4.2, 18.6, 0x7d96ae, 0x1c2e47, { beacon: true, mat: 'glass' });
  pushB('twin-b', 'twin', -34.8, -24.6, 4.8, 4.2, 14.8, 0x8ba2b8, 0x20334d, { beacon: true, mat: 'glass' });
  pushB('lalaport', 'lalaport', 34.4, -18.4, 9.4, 6.4, 5.2, 0xc3bbb0, 0x353740, { mat: 'stone' });

  // === Far Horizon Iconic Silhouettes ===
  pushB('tsa-terminal', 'terminal', 10.0, -54.0, 11.4, 3.6, 2.8, 0xb8c0c9, 0x2b3e57, { mat: 'stone' });
  pushB('tsa-atc', 'tower', 17.2, -53.2, 1.6, 1.6, 6.6, 0xcfd6de, 0x475e7d, { beacon: true, mat: 'stone' });
  pushB('grand-hotel', 'grandhotel', -14.0, -55.8, 10.6, 5.2, 4.0, 0x8f2d2c, 0x5c2026, { mat: 'stone' });
  pushB('npm', 'npm', 4.0, -61.8, 9.8, 5.2, 3.6, 0xc8c7be, 0x394549, { mat: 'stone' });
  pushB('bstp-a', 'techpark', -36.5, -54.0, 5.6, 3.8, 7.6, 0xadbcc9, 0x213d54, { mat: 'glass' });
  pushB('bstp-b', 'techpark', -30.0, -57.2, 4.8, 3.4, 6.2, 0x9eb3c4, 0x1d364a, { mat: 'glass' });

  // === Supporting Xinyi CBD Office Towers ===
  pushB('breeze-l', 'tower', -4.2, -18.8, 4.8, 4.2, 11.2, 0x8e9fae, 0x1e2e45, { helipad: true, mat: 'glass' });
  pushB('fubon-nw', 'tower', -15.8, -24.8, 5.4, 4.8, 12.6, 0xa2aeb9, 0x233349, { mat: 'stone' });
  pushB('tower-n1', 'tower', -8.0, -26.2, 5.6, 4.6, 13.8, 0x7f95ab, 0x1c2c43, { mat: 'glass' });
  pushB('tower-n3', 'tower', 2.8, -37.2, 6.2, 5.2, 13.6, 0x7890a6, 0x1b2b42, { mat: 'glass' });
  pushB('tower-n4', 'tower', -6.8, -37.8, 5.8, 5.2, 11.6, 0x9ca7b3, 0x223248, { mat: 'stone' });
  pushB('tower-n5', 'tower', 12.8, -37.8, 5.8, 5.0, 14.4, 0x738ba1, 0x19293e, { mat: 'glass' });

  pushB('west-3', 'tower', -26.4, -6.2, 5.2, 6.0, 12.2, 0x9aa6b2, 0x223348, { helipad: true, mat: 'stone' });
  pushB('west-4', 'tower', -33.6, -5.8, 5.4, 5.8, 13.2, 0x8498ac, 0x1e2f45, { mat: 'glass' });
  pushB('west-5', 'podium', -26.6, 4.6, 5.4, 6.2, 9.8, 0xb2b6ba, 0x283649, { mat: 'stone' });
  pushB('west-6', 'tower', -33.8, 5.2, 5.2, 5.8, 11.4, 0x8e9fae, 0x203046, { mat: 'glass' });

  pushB('east-1', 'tower', 25.4, -17.6, 5.0, 4.6, 12.4, 0x8599ad, 0x1d2e44, { mat: 'glass' });
  pushB('east-3', 'tower', 26.4, -6.4, 5.4, 5.8, 11.8, 0x9da7b2, 0x223246, { helipad: true, mat: 'stone' });
  pushB('east-4', 'tower', 33.6, -5.6, 5.4, 6.0, 13.0, 0x8196aa, 0x1d2c42, { mat: 'glass' });
  pushB('east-5', 'podium', 26.4, 4.6, 5.6, 6.0, 8.8, 0xb4b7b9, 0x293648, { mat: 'stone' });
  pushB('east-6', 'tower', 33.8, 5.2, 5.2, 5.6, 10.6, 0x8fa0af, 0x203045, { mat: 'glass' });
  pushB('east-7', 'tower', 26.4, -25.4, 5.4, 4.6, 11.4, 0xa3adb7, 0x233246, { mat: 'stone' });

  // Foreground (+z): realistic mid-rise Xinyi rooftops safely BELOW 80F HQ floor slab.
  pushB('mrt-canopy', 'mrt', -6.8, 17.6, 5.6, 2.6, 2.2, 0x6c9eb0, 0x244f62, { mat: 'glass' });
  pushB('pavilion-1', 'podium', 12.2, 18.2, 4.8, 3.6, 9.6, 0xb0b4b8, 0x2a374a, { mat: 'stone' });
  pushB('pavilion-2', 'podium', -14.8, 18.4, 4.2, 3.4, 10.4, 0xa6acb2, 0x273549, { mat: 'stone' });
  pushB('low-se-1', 'podium', 26.0, 25.0, 5.4, 4.4, 9.2, 0xacb0b4, 0x283548, { mat: 'stone' });
  pushB('low-sw-1', 'podium', -26.2, 25.0, 5.4, 4.4, 9.8, 0xa8aeb4, 0x263447, { mat: 'stone' });

  // Dense realistic Taipei neighborhood infill fabric filling gaps between avenues & landmarks.
  const infillPalette = [0xa8a69e, 0x9fa3a8, 0xb3afa6, 0x95999e, 0xaba79f, 0x8f99a3];
  const infillNight = [0x262f3e, 0x212b3a, 0x2c3442, 0x1e2836];
  const occupied = buildings.map((b) => [b.x - b.w / 2, b.z - b.d / 2, b.x + b.w / 2, b.z + b.d / 2]);
  occupied.push([-17.8, -10.8, 17.8, 10.8]); // HQ plaza apron
  occupied.push([landmark101.x - 3.2, landmark101.z - 3.2, landmark101.x + 3.2, landmark101.z + 3.2]);
  occupied.push([-10.0, -53.5, 28.0, -45.5]); // Songshan runway safety zone
  occupied.push([-52, -49.5, 62, -39.5]); // Keelung River channel
  occupied.push([-32, -23, -19.5, -11.5]); // SYS Memorial Hall park lawn
  occupied.push([-31, -44.5, -16.5, -33.0]); // Taipei Arena apron

  let idx = 0;
  for (let gx = -56; gx <= 56; gx += 6.2) {
    for (let gz = -42; gz <= 42; gz += 6.2) {
      // Skip Xiangshan forest east edge and streets
      if (gx > 42 && gz > -4) continue;
      if (Math.abs(gz + 12.6) < 3.4 || Math.abs(gz - 12.6) < 3.4) continue;
      if (Math.abs(gz + 31.0) < 3.2 || Math.abs(gz - 31.0) < 3.2) continue;
      if (Math.abs(gx + 19.8) < 3.4 || Math.abs(gx - 19.8) < 3.4) continue;
      if (Math.abs(gx + 39.0) < 3.2 || Math.abs(gx - 39.0) < 3.2) continue;

      const x = gx + (rand() - 0.5) * 1.4;
      const z = gz + (rand() - 0.5) * 1.4;
      const w = 3.2 + rand() * 1.9;
      const d = 3.0 + rand() * 1.8;
      if (occupied.some(([x0, z0, x1, z1]) => overlapsRect(x, z, w, d, x0, z0, x1, z1, 0.7))) continue;
      const dist = Math.hypot(x, z);
      if (dist > 64) continue;

      // Keep foreground infill low/mid-rise so HQ sightlines stay unobstructed.
      const h = z > 0 ? 3.2 + rand() * 4.4 : 4.2 + rand() * 6.8;
      pushB(
        `infill-${idx}`,
        'infill',
        +x.toFixed(2),
        +z.toFixed(2),
        +w.toFixed(2),
        +d.toFixed(2),
        +h.toFixed(2),
        infillPalette[idx % infillPalette.length],
        infillNight[idx % infillNight.length],
        { mat: 'city' }
      );
      occupied.push([x - w / 2, z - d / 2, x + w / 2, z + d / 2]);
      idx++;
    }
  }

  // Southern horizon band
  for (let x = -38; x <= 38; x += 9.5) {
    const w = 5.4 + rand() * 1.8;
    const d = 4.2 + rand() * 1.2;
    const h = 5.8 + rand() * 2.8;
    pushB(`south-far-${idx}`, 'infill', x, 37.8, w, d, h, 0xa8a9a6, 0x242e3e, { mat: 'city' });
    idx++;
  }

  // Realistic muted subtropical street trees & park groves.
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
    [-21.8, -14.2, 0.95],
    [-29.8, -14.2, 0.95],
    [-21.8, -20.2, 0.92],
    [-29.8, -20.2, 0.92],
    [-18.0, -42.8, 0.85],
    [-12.0, -42.8, 0.92],
    [-6.0, -42.8, 0.85],
    [-20.0, -49.5, 0.9],
    [-14.0, -49.5, 0.95],
    [-8.0, -49.5, 0.88],
    [45.5, 4.0, 1.32],
    [47.8, 10.5, 1.44],
    [51.2, 7.5, 1.5],
    [46.5, 18.0, 1.36],
    [53.0, 16.5, 1.48],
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

  // Deep subtropical Taipei Basin mountains: Xiangshan (east) + Yangmingshan/Yuanshan (north).
  const hills = freezeList([
    { x: 56, z: 12, rx: 18, ry: 9.2, rz: 22, tint: 0x435e46 },
    { x: 64, z: -2, rx: 16, ry: 12.6, rz: 19, tint: 0x3b543f },
    { x: 58, z: 30, rx: 17, ry: 7.4, rz: 16, tint: 0x4b664d },
    { x: 68, z: 14, rx: 18, ry: 13.8, rz: 22, tint: 0x354d39 },
    // North hills cradling Grand Hotel & National Palace Museum
    { x: -14, z: -65, rx: 24, ry: 11.2, rz: 13, tint: 0x3d5741 },
    { x: 6, z: -71, rx: 26, ry: 13.0, rz: 14, tint: 0x374f3b },
    { x: -34, z: -67, rx: 22, ry: 9.8, rz: 13, tint: 0x455f48 },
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

// High-resolution procedural architectural facade & terrain textures.
function makeGlassFacade(night, rx = 1, ry = 3, tintHex = '#6c87a3') {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const g = c.getContext('2d');
  // Subtle sky reflection vertical gradient
  const grad = g.createLinearGradient(0, 0, 0, 512);
  if (night) {
    grad.addColorStop(0, '#101a2d');
    grad.addColorStop(1, '#182640');
  } else {
    grad.addColorStop(0, '#8ba6c2');
    grad.addColorStop(0.55, tintHex);
    grad.addColorStop(1, '#587088');
  }
  g.fillStyle = grad;
  g.fillRect(0, 0, 512, 512);

  const r = rng(night ? 7711 : 3317);
  const cols = 12;
  const rows = 24;
  const cw = 512 / cols;
  const rh = 512 / rows;
  for (let row = 0; row < rows; row++) {
    // Occasional lit office floor band at night for realistic occupancy rhythm
    const floorLit = r() > 0.58;
    for (let col = 0; col < cols; col++) {
      const v = r();
      if (night) {
        if (floorLit && v > 0.35) g.fillStyle = v > 0.72 ? '#ffdf9e' : '#b7d7f2';
        else if (v > 0.86) g.fillStyle = '#ffd784';
        else if (v > 0.74) g.fillStyle = '#5c7ea6';
        else g.fillStyle = '#132036';
      } else {
        g.fillStyle = v > 0.82 ? '#b8d0e6' : v > 0.45 ? '#7c98b5' : v > 0.18 ? '#657f99' : '#536c84';
      }
      g.fillRect(col * cw + 2, row * rh + 2, cw - 4, rh - 5);
    }
    // Thin aluminum spandrel band
    g.fillStyle = night ? '#0e1626' : '#3e5266';
    g.fillRect(0, row * rh, 512, 3);
  }
  // Subtle diagonal reflection glint in daylight
  if (!night) {
    g.fillStyle = 'rgba(255,255,255,0.09)';
    g.beginPath();
    g.moveTo(0, 120);
    g.lineTo(512, 0);
    g.lineTo(512, 110);
    g.lineTo(0, 230);
    g.closePath();
    g.fill();
  }
  // Vertical mullions
  g.fillStyle = night ? '#0f1828' : '#4a5f73';
  for (let col = 0; col < cols; col++) g.fillRect(col * cw, 0, 2, 512);

  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(rx, ry);
  tex.anisotropy = 4;
  return tex;
}

function makeTaipei101Facade(night) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#12262f' : '#5a8f8c';
  g.fillRect(0, 0, 512, 256);
  const r = rng(night ? 1019 : 1011);
  const cols = 16;
  const rows = 8;
  const cw = 512 / cols;
  const rh = 256 / rows;
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const v = r();
      if (night) {
        g.fillStyle = v > 0.62 ? '#ffdf9a' : v > 0.42 ? '#78d8cf' : '#1b3942';
      } else {
        g.fillStyle = v > 0.78 ? '#9accc6' : v > 0.35 ? '#6ba39e' : '#558783';
      }
      g.fillRect(col * cw + 2, row * rh + 3, cw - 4, rh - 6);
    }
    g.fillStyle = night ? '#0e1f27' : '#3a6260';
    g.fillRect(0, row * rh, 512, 3);
  }
  // Signature structural vertical outrigger ribs
  g.fillStyle = night ? '#2e696d' : '#c8dfdc';
  for (const fx of [0, 128, 256, 384, 504]) g.fillRect(fx, 0, 8, 256);

  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(1, 1);
  tex.anisotropy = 4;
  return tex;
}

function makeCityInfillFacade(night) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#1b2230' : '#aba8a0';
  g.fillRect(0, 0, 512, 512);
  const r = rng(night ? 8813 : 4419);
  const cols = 10;
  const rows = 16;
  const cw = 512 / cols;
  const rh = 512 / rows;
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const v = r();
      if (night) {
        g.fillStyle = v > 0.76 ? '#ffd889' : v > 0.64 ? '#b7d4ee' : '#161f2d';
      } else {
        g.fillStyle = v > 0.8 ? '#c7c5bd' : v > 0.28 ? '#515a64' : '#3e4650';
      }
      g.fillRect(col * cw + 6, row * rh + 6, cw - 12, rh - 12);
      // Concrete balcony/AC ledge
      g.fillStyle = night ? '#212938' : '#8e8c84';
      g.fillRect(col * cw + 4, row * rh + rh - 6, cw - 8, 3);
    }
    g.fillStyle = night ? '#171d29' : '#96938b';
    g.fillRect(0, row * rh, 512, 2);
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(1, 1.4);
  tex.anisotropy = 4;
  return tex;
}

function makePlazaTexture(night) {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#202938' : '#c6c9cc';
  g.fillRect(0, 0, 256, 256);
  const step = 32;
  const r = rng(5123);
  for (let y = 0; y < 256; y += step) {
    for (let x = 0; x < 256; x += step) {
      const shade = r();
      if (night) g.fillStyle = shade > 0.6 ? '#263144' : '#1e2736';
      else g.fillStyle = shade > 0.62 ? '#d4d6d8' : shade > 0.25 ? '#c7cace' : '#bec2c7';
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

function makeArenaRoofTexture(night) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#3c4a63' : '#cfd5dc';
  g.fillRect(0, 0, 512, 256);
  for (let y = 0; y < 256; y += 16) {
    g.fillStyle = night ? '#2d394e' : '#aeb6c0';
    g.fillRect(0, y, 512, 3);
    g.fillStyle = night ? '#4c5c78' : '#e2e6eb';
    g.fillRect(0, y + 3, 512, 2);
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

// Realistic street-canyon ambient occlusion + Rayleigh horizon mist + subtle night city glow.
function applyCityFog(material, fogUniforms) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.uFogColor = fogUniforms.color;
    shader.uniforms.uFogNear = fogUniforms.near;
    shader.uniforms.uFogFar = fogUniforms.far;
    shader.uniforms.uAoStrength = fogUniforms.aoStrength;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vCityWorld;')
      .replace(
        '#include <begin_vertex>',
        '#include <begin_vertex>\nvec4 cityWp = modelMatrix * instanceMatrix * vec4(transformed, 1.0);\nvCityWorld = cityWp.xyz;'
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        '#include <common>\nuniform vec3 uFogColor;\nuniform float uFogNear;\nuniform float uFogFar;\nuniform float uAoStrength;\nvarying vec3 vCityWorld;'
      )
      .replace(
        '#include <dithering_fragment>',
        `float canyonAo = mix(1.0 - uAoStrength, 1.0, smoothstep(-24.0, -5.5, vCityWorld.y));
gl_FragColor.rgb *= canyonAo;
float cityDist = length(vCityWorld.xz);
float radialFog = smoothstep(uFogNear, uFogFar, cityDist) * 0.74;
float altMist = smoothstep(-9.5, -24.5, vCityWorld.y) * 0.30;
float cityFog = clamp(max(radialFog, altMist), 0.0, 0.85);
gl_FragColor.rgb = mix(gl_FragColor.rgb, uFogColor, cityFog);
#include <dithering_fragment>`
      );
  };
  material.customProgramCacheKey = () => 'hq-city-real-ao-fog-inst';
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
    aoStrength: { value: 0.36 },
  };
  const disposables = { geometries: [], materials: [], textures: [], meshes: [] };
  const trackGeo = (g) => (disposables.geometries.push(g), g);
  const trackMat = (m) => (disposables.materials.push(m), m);
  const trackTex = (t) => (disposables.textures.push(t), t);

  const dayGlass = trackTex(makeGlassFacade(false, 1, 2.5, '#6c87a3'));
  const nightGlass = trackTex(makeGlassFacade(true, 1, 2.5));
  const dayT101 = trackTex(makeTaipei101Facade(false));
  const nightT101 = trackTex(makeTaipei101Facade(true));
  const dayInfill = trackTex(makeCityInfillFacade(false));
  const nightInfill = trackTex(makeCityInfillFacade(true));
  const dayShaftTex = trackTex(makeGlassFacade(false, 3.2, 2.4, '#607a94'));
  const nightShaftTex = trackTex(makeGlassFacade(true, 3.2, 2.4));
  const dayPlazaTex = trackTex(makePlazaTexture(false));
  const nightPlazaTex = trackTex(makePlazaTexture(true));
  const dayArenaTex = trackTex(makeArenaRoofTexture(false));
  const nightArenaTex = trackTex(makeArenaRoofTexture(true));

  const dummy = new T.Object3D();
  const color = new T.Color();
  const boxGeo = trackGeo(new T.BoxGeometry(1, 1, 1));
  const poleGeo = trackGeo(new T.CylinderGeometry(0.5, 0.58, 1, 6));
  const canopyGeo = trackGeo(new T.SphereGeometry(0.62, 8, 6));
  const domeGeo = trackGeo(new T.SphereGeometry(0.5, 28, 16, 0, Math.PI * 2, 0, Math.PI * 0.56));
  // Real sloped Chinese four-sided hipped palace roof geometry (flared eaves → ridge cap)
  const palaceRoofGeo = trackGeo(new T.CylinderGeometry(0.28, 0.72, 1, 4));
  palaceRoofGeo.rotateY(Math.PI / 4);

  // 1. Urban ground substrate fading smoothly into realistic horizon haze.
  const groundMat = trackMat(
    new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: {
        uColor: { value: new T.Color(0x9b9fa3) },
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
          float mixEdge = smoothstep(0.32, 0.86, d);
          float alpha = 1.0 - smoothstep(0.68, 0.99, d);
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

  // 2. Textured granite Xinyi pedestrian plaza apron around HQ skyscraper base.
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

  // 3. Flat civic surfaces: dark charcoal asphalt roads, Keelung River, greenparks, runway & crosswalks.
  const flatItems = [];
  for (const r of layout.roads) {
    flatItems.push({ x: r.x, y: -0.01, z: r.z, w: r.w, h: 0.04, d: r.d, yaw: 0, day: 0x565e68, night: 0x161d2b });
  }
  for (const rv of layout.river) {
    flatItems.push({ x: rv.x, y: -0.015, z: rv.z, w: rv.w, h: 0.04, d: rv.d, yaw: rv.yaw, day: 0x456e85, night: 0x10253d });
  }
  for (let i = 1; i < layout.parks.length; i++) {
    const p = layout.parks[i];
    flatItems.push({ x: p.x, y: 0.03, z: p.z, w: p.w, h: 0.04, d: p.d, yaw: p.yaw ?? 0, day: 0x5d7a58, night: 0x182b27 });
  }
  // Cuihu reflective pond in front of Sun Yat-sen Memorial Hall
  flatItems.push({ x: -25.8, y: 0.06, z: -13.6, w: 6.4, h: 0.02, d: 1.7, yaw: 0, day: 0x3b6c7d, night: 0x152f42 });
  // Songshan Airport realistic dark asphalt runway + threshold piano keys
  flatItems.push({ x: 8.0, y: 0.015, z: -49.6, w: 28.0, h: 0.04, d: 3.8, yaw: -0.07, day: 0x474e57, night: 0x151c27 });
  for (let rx = -4; rx <= 20; rx += 3.0) {
    flatItems.push({ x: rx, y: 0.04, z: -49.6 + (rx - 8) * 0.07, w: 1.5, h: 0.02, d: 0.2, yaw: -0.07, day: 0xe6e8eb, night: 0xc2d4ec });
  }
  // Piano key threshold stripes at both ends of runway
  for (const ex of [-5.2, 21.2]) {
    for (let k = -1.2; k <= 1.2; k += 0.6) {
      flatItems.push({ x: ex, y: 0.042, z: -49.6 + (ex - 8) * 0.07 + k, w: 1.2, h: 0.02, d: 0.26, yaw: -0.07, day: 0xf2f4f7, night: 0xd0ddef });
    }
  }
  for (const cw of layout.crosswalks) {
    flatItems.push({ x: cw.x, y: 0.017, z: cw.z, w: cw.w, h: 0.022, d: cw.d, yaw: cw.yaw, day: 0xe3e5e8, night: 0x899ec0 });
  }
  for (const sz of [-10.65, 10.65]) {
    flatItems.push({ x: 0, y: 0.02, z: sz, w: 35.8, h: 0.06, d: 0.28, yaw: 0, day: 0x8f949a, night: 0x2a374c });
  }
  for (const sx of [-17.85, 17.85]) {
    flatItems.push({ x: sx, y: 0.02, z: 0, w: 0.28, h: 0.06, d: 21.6, yaw: 0, day: 0x8f949a, night: 0x2a374c });
  }
  for (const tr of layout.trees) {
    flatItems.push({ x: tr.x, y: 0.035, z: tr.z, w: 1.05, h: 0.055, d: 1.05, yaw: 0, day: 0x52483f, night: 0x1b2029 });
  }
  for (const l of layout.lamps) {
    flatItems.push({ x: l.x, y: 0.04, z: l.z, w: 0.24, h: 0.08, d: 0.24, yaw: 0, day: 0x3b4452, night: 0x202a3b });
  }
  for (const bx of [-12.2, -4.6, 6.5]) {
    flatItems.push({ x: bx, y: 0.14, z: 8.85, w: 1.25, h: 0.22, d: 0.42, yaw: 0, day: 0x8f6b4b, night: 0x3e352e });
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

  // 4. Separate building meshes by real-world material: Glass Curtain-Wall vs Stone/Concrete vs Dense City Infill.
  const glassBuildings = layout.buildings.filter((b) => b.mat === 'glass');
  const stoneBuildings = layout.buildings.filter((b) => b.mat === 'stone');
  const cityBuildings = layout.buildings.filter((b) => b.mat === 'city');

  function makeBuildingBatch(list, dayMap, nightMap) {
    const mat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayMap }), fogUniforms));
    const mesh = new T.InstancedMesh(boxGeo, mat, list.length);
    list.forEach((b, i) => {
      dummy.position.set(b.x, b.y, b.z);
      dummy.rotation.set(0, b.yaw, 0);
      dummy.scale.set(b.w, b.h, b.d);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
      mesh.setColorAt(i, color.setHex(b.tint));
    });
    finalizeInstanced(mesh);
    return { mesh, mat, list, dayMap, nightMap };
  }
  const bGlass = makeBuildingBatch(glassBuildings, dayGlass, nightGlass);
  const bStone = makeBuildingBatch(stoneBuildings, dayInfill, nightInfill);
  const bCity = makeBuildingBatch(cityBuildings, dayInfill, nightInfill);

  // 5. Real sloped Chinese hipped palace roofs (SYS Memorial Hall, Grand Hotel, National Palace Museum).
  const palaceRoofs = [
    // Sun Yat-sen Memorial Hall double-eave golden roof
    { x: -25.8, y: 3.35, z: -17.2, w: 9.8, h: 1.35, d: 7.8, day: 0xc99c38, night: 0xa67c2a },
    { x: -25.8, y: 4.35, z: -17.2, w: 5.8, h: 0.9, d: 4.4, day: 0xd9ad45, night: 0xb88b32 },
    // Grand Hotel iconic double-tier crimson & imperial golden roof
    { x: -14.0, y: 4.45, z: -55.8, w: 12.8, h: 1.25, d: 7.2, day: 0xcc9d33, night: 0xb58628 },
    { x: -14.0, y: 5.45, z: -55.8, w: 8.6, h: 1.15, d: 4.8, day: 0xdcb142, night: 0xc99834 },
    // National Palace Museum imperial jade-green glazed roof
    { x: 4.0, y: 4.05, z: -61.8, w: 11.4, h: 1.2, d: 6.8, day: 0x3a7363, night: 0x224f45 },
    { x: 4.0, y: 4.9, z: -61.8, w: 6.6, h: 0.85, d: 4.2, day: 0x458574, night: 0x2d6155 },
  ];
  const roofMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const roofMesh = new T.InstancedMesh(palaceRoofGeo, roofMat, palaceRoofs.length);
  palaceRoofs.forEach((rf, i) => {
    dummy.position.set(rf.x, rf.y, rf.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(rf.w, rf.h, rf.d);
    dummy.updateMatrix();
    roofMesh.setMatrixAt(i, dummy.matrix);
    roofMesh.setColorAt(i, color.setHex(rf.day));
  });
  finalizeInstanced(roofMesh);

  // 6. Detailed architectural trims: Tao Zhu Yin Yuan 20-floor helical DNA twist + greenery,
  // Taipei 101 podium/ruyi medallions/crown/spire, Dazhi Bridge arch & cables, rooftop AC/penthouse units,
  // Fubon A25 exoskeleton, Four Seasons louver fins, LaLaport timber decks, Beitou-Shilin solar panels, jets.
  const t101 = layout.landmark101;
  const trimItems = [
    // Taipei 101 stepped mall podium, ruyi emblems on all 4 sides, crown & telescoping spire
    { x: t101.x, y: t101.baseH / 2, z: t101.z, w: t101.baseW, h: t101.baseH, d: t101.baseD, rx: 0, ry: 0, rz: 0, day: 0x7da19f, night: 0x1e383b },
    { x: t101.x, y: t101.baseH + 0.16, z: t101.z, w: t101.baseW * 0.84, h: 0.34, d: t101.baseD * 0.84, rx: 0, ry: 0, rz: 0, day: 0xbdd1cf, night: 0x2f5357 },
    { x: t101.x, y: t101.crownY + t101.crownH / 2, z: t101.z, w: 2.55, h: t101.crownH, d: 2.55, rx: 0, ry: 0, rz: 0, day: 0x5c8f8c, night: 0x244f55 },
    { x: t101.x, y: t101.crownY + t101.crownH + 0.18, z: t101.z, w: 1.72, h: 0.34, d: 1.72, rx: 0, ry: 0, rz: 0, day: 0x9fc2bf, night: 0x427c82 },
    { x: t101.x, y: t101.spireY + t101.spireH * 0.38, z: t101.z, w: 0.56, h: t101.spireH * 0.55, d: 0.56, rx: 0, ry: 0, rz: 0, day: 0xd0dadf, night: 0x7ca2ab },
    { x: t101.x, y: t101.spireY + t101.spireH * 0.78, z: t101.z, w: 0.24, h: t101.spireH * 0.45, d: 0.24, rx: 0, ry: 0, rz: 0, day: 0xe3eaee, night: 0xaad8e0 },
    // Ruyi cloud medallions centered on the upper 101 waist
    { x: t101.x, y: t101.baseH + 1.55, z: t101.z + 2.0, w: 1.35, h: 1.35, d: 0.28, rx: 0, ry: 0, rz: Math.PI / 4, day: 0xc2d6cf, night: 0x62cfc4 },
    { x: t101.x, y: t101.baseH + 1.55, z: t101.z - 2.0, w: 1.35, h: 1.35, d: 0.28, rx: 0, ry: 0, rz: Math.PI / 4, day: 0xc2d6cf, night: 0x62cfc4 },
    { x: t101.x + 2.0, y: t101.baseH + 1.55, z: t101.z, w: 0.28, h: 1.35, d: 1.35, rx: Math.PI / 4, ry: 0, rz: 0, day: 0xc2d6cf, night: 0x62cfc4 },
    { x: t101.x - 2.0, y: t101.baseH + 1.55, z: t101.z, w: 0.28, h: 1.35, d: 1.35, rx: Math.PI / 4, ry: 0, rz: 0, day: 0xc2d6cf, night: 0x62cfc4 },
    // Taipei Twin Towers podium bridge
    { x: -34.8, y: 1.5, z: -21.7, w: 5.2, h: 3.0, d: 9.8, rx: 0, ry: 0, rz: 0, day: 0x9aa4b0, night: 0x223348 },
    // Dazhi Bridge (大直橋) spanning Keelung River — white road deck + tilted fishing-pole arch + harp stays
    { x: -8.0, y: 0.55, z: -46.8, w: 2.0, h: 0.32, d: 7.4, rx: 0, ry: 0, rz: 0, day: 0xd0d4d8, night: 0x45536b },
    { x: -8.0, y: 2.6, z: -46.2, w: 0.28, h: 5.2, d: 0.38, rx: 0.42, ry: 0, rz: 0, day: 0xf4f6f9, night: 0xcce0fa },
    { x: -8.0, y: 2.4, z: -46.5, w: 0.08, h: 4.4, d: 0.08, rx: -0.35, ry: 0, rz: 0, day: 0xe6edf5, night: 0x9bbce6 },
    { x: -8.0, y: 1.85, z: -47.2, w: 0.08, h: 3.8, d: 0.08, rx: -0.58, ry: 0, rz: 0, day: 0xe6edf5, night: 0x9bbce6 },
    { x: -8.0, y: 1.45, z: -48.0, w: 0.08, h: 3.2, d: 0.08, rx: -0.78, ry: 0, rz: 0, day: 0xe6edf5, night: 0x9bbce6 },
    // Two miniature detailed airliners parked at Songshan Airport
    { x: 5.0, y: 0.42, z: -51.6, w: 2.4, h: 0.4, d: 0.46, rx: 0, ry: 0.38, rz: 0, day: 0xf2f4f7, night: 0xcfdbe8 },
    { x: 5.0, y: 0.4, z: -51.6, w: 0.58, h: 0.09, d: 2.45, rx: 0, ry: 0.38, rz: 0, day: 0xd8dfe6, night: 0xaabbd1 },
    { x: 4.0, y: 0.72, z: -51.2, w: 0.42, h: 0.48, d: 0.12, rx: 0, ry: 0.38, rz: -0.25, day: 0x628ec2, night: 0x4b74a6 },
    { x: 11.5, y: 0.42, z: -51.3, w: 2.4, h: 0.4, d: 0.46, rx: 0, ry: -0.32, rz: 0, day: 0xf2f4f7, night: 0xcfdbe8 },
    { x: 11.5, y: 0.4, z: -51.3, w: 0.58, h: 0.09, d: 2.45, rx: 0, ry: -0.32, rz: 0, day: 0xd8dfe6, night: 0xaabbd1 },
    { x: 10.5, y: 0.72, z: -51.0, w: 0.42, h: 0.48, d: 0.12, rx: 0, ry: -0.32, rz: -0.25, day: 0xbe4e4f, night: 0x993e40 },
  ];

  // Tao Zhu Yin Yuan: 20 realistic twisting DNA double-wing floors (90 deg total twist!) with dark balcony greenery
  for (let i = 0; i < 20; i++) {
    const yaw = i * (Math.PI / 2 / 19);
    const y = 1.55 + i * 0.5;
    trimItems.push({ x: 16.0, y, z: -26.2, w: 5.15, h: 0.36, d: 2.0, rx: 0, ry: yaw, rz: 0, day: 0xbac3bd, night: 0x2c423f });
    trimItems.push({ x: 16.0, y: y + 0.2, z: -26.2, w: 5.38, h: 0.09, d: 2.22, rx: 0, ry: yaw, rz: 0, day: 0x416b46, night: 0x1a3b2a });
  }
  trimItems.push({ x: 16.0, y: 6.4, z: -26.2, w: 1.55, h: 10.8, d: 1.55, rx: 0, ry: 0, rz: 0, day: 0x7b8982, night: 0x1f3331 });

  for (const b of layout.buildings) {
    if (b.kind === 'slanted') {
      trimItems.push({ x: b.x, y: b.h + 0.65, z: b.z, w: b.w * 0.96, h: 1.9, d: b.d * 0.94, rx: 0, ry: 0, rz: -0.24, day: 0x7390ad, night: 0x223b5c });
      trimItems.push({ x: b.x + 0.6, y: b.h + 1.5, z: b.z, w: b.w * 0.48, h: 0.24, d: b.d * 0.72, rx: 0, ry: 0, rz: -0.24, day: 0xcbd5df, night: 0x5682b0 });
    } else if (b.kind === 'fubon') {
      trimItems.push({ x: b.x, y: b.h + 0.55, z: b.z, w: b.w * 0.98, h: 1.4, d: b.d * 0.98, rx: 0.16, ry: 0, rz: 0.16, day: 0xcbd2da, night: 0x355373 });
      trimItems.push({ x: b.x, y: b.h / 2, z: b.z - b.d / 2, w: b.w + 0.2, h: b.h, d: 0.24, rx: 0, ry: 0, rz: 0, day: 0xc8cfd6, night: 0x2a3e5a });
      for (const sx of [-1, 1]) {
        trimItems.push({ x: b.x + sx * (b.w / 2), y: b.h / 2, z: b.z, w: 0.22, h: b.h + 0.3, d: 0.24, rx: 0, ry: 0, rz: 0, day: 0xd8dee4, night: 0x415c80 });
      }
    } else if (b.kind === 'skytower') {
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
          day: s % 2 ? 0x99bab6 : 0x518380,
          night: s % 2 ? 0x408a8c : 0x1f525a,
        });
      }
    } else if (b.kind === 'fourseasons') {
      trimItems.push({ x: b.x, y: b.h + 0.22, z: b.z, w: b.w * 1.02, h: 0.42, d: b.d * 1.02, rx: 0, ry: 0, rz: 0, day: 0xd4d9de, night: 0x557396 });
      trimItems.push({ x: b.x, y: b.h * 0.72, z: b.z, w: b.w * 1.06, h: 0.22, d: b.d * 1.06, rx: 0, ry: 0, rz: 0, day: 0xc2cbd4, night: 0x496688 });
    } else if (b.kind === 'lalaport') {
      trimItems.push({ x: b.x, y: b.h + 0.35, z: b.z, w: b.w * 0.96, h: 0.55, d: b.d * 0.96, rx: 0, ry: 0, rz: 0, day: 0x9e7d58, night: 0x524231 });
      trimItems.push({ x: b.x - 1.4, y: b.h + 0.7, z: b.z, w: b.w * 0.52, h: 0.16, d: b.d * 0.66, rx: 0, ry: 0, rz: 0, day: 0x4e754d, night: 0x1f4531 });
    } else if (b.kind === 'techpark') {
      trimItems.push({ x: b.x, y: b.h + 0.24, z: b.z, w: b.w + 0.3, h: 0.38, d: b.d + 0.2, rx: 0, ry: 0, rz: 0, day: 0xd2dbe3, night: 0x5e8da6 });
      // Dark navy solar array panels on Beitou-Shilin R&D rooftops
      trimItems.push({ x: b.x, y: b.h + 0.46, z: b.z, w: b.w * 0.78, h: 0.08, d: b.d * 0.68, rx: 0.08, ry: 0, rz: 0, day: 0x2a4563, night: 0x1b334f });
      trimItems.push({ x: b.x, y: b.h + 0.06, z: b.z + b.d / 2 + 0.05, w: b.w, h: 0.18, d: 0.12, rx: 0, ry: 0, rz: 0, day: 0x3eaac0, night: 0x5ad2e8 });
    } else if (b.kind === 'terminal') {
      trimItems.push({ x: b.x, y: b.h + 0.22, z: b.z, w: b.w + 0.8, h: 0.34, d: b.d + 0.8, rx: 0, ry: 0, rz: 0, day: 0xcbd2d9, night: 0x5c789c });
    } else if (b.kind === 'twin') {
      trimItems.push({ x: b.x, y: b.h + 0.35, z: b.z, w: b.w * 0.94, h: 0.62, d: b.d * 0.94, rx: 0, ry: 0, rz: 0, day: 0xc3cdd7, night: 0x3a577a });
    } else if (b.kind === 'mrt') {
      trimItems.push({ x: b.x, y: b.h + 0.14, z: b.z, w: b.w + 0.5, h: 0.2, d: b.d + 0.4, rx: 0.08, ry: 0, rz: 0, day: 0xe6eaee, night: 0x8dbad0 });
      trimItems.push({ x: b.x, y: b.h - 0.04, z: b.z - b.d / 2 - 0.04, w: b.w + 0.3, h: 0.16, d: 0.12, rx: 0, ry: 0, rz: 0, day: 0xc43b46, night: 0xd95661 });
    } else if (b.kind === 'infill') {
      // Realistic Taipei rooftop parapet + compact AC / water-tank penthouse unit
      trimItems.push({ x: b.x, y: b.h + 0.1, z: b.z, w: b.w * 0.95, h: 0.2, d: b.d * 0.95, rx: 0, ry: 0, rz: 0, day: 0x918f88, night: 0x222a38 });
      if (b.w > 3.6 && b.h > 4.5) {
        trimItems.push({ x: b.x + b.w * 0.14, y: b.h + 0.34, z: b.z - b.d * 0.12, w: b.w * 0.34, h: 0.38, d: b.d * 0.32, rx: 0, ry: 0, rz: 0, day: 0x7d8287, night: 0x1e2531 });
      }
    } else if (b.kind !== 'arena' && b.kind !== 'palace-gold' && b.kind !== 'grandhotel' && b.kind !== 'npm') {
      trimItems.push({ x: b.x, y: b.h + 0.12, z: b.z, w: b.w * 0.94, h: 0.26, d: b.d * 0.94, rx: 0, ry: 0, rz: 0, day: 0xc8cdd3, night: 0x2a3c59 });
      if (b.h >= 12.0) {
        trimItems.push({ x: b.x - b.w * 0.16, y: b.h + 0.45, z: b.z - b.d * 0.12, w: b.w * 0.42, h: 0.52, d: b.d * 0.42, rx: 0, ry: 0, rz: 0, day: 0x9ea7b0, night: 0x22324a });
      }
      if (b.helipad) {
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.27, z: b.z + b.d * 0.08, w: 2.35, h: 0.04, d: 2.35, rx: 0, ry: 0, rz: 0, day: 0x5c6672, night: 0x223146 });
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 1.5, h: 0.02, d: 0.22, rx: 0, ry: 0, rz: 0, day: 0xe6e8eb, night: 0xb2c8e0 });
        trimItems.push({ x: b.x + b.w * 0.1 - 0.5, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, ry: 0, rz: 0, day: 0xe6e8eb, night: 0xb2c8e0 });
        trimItems.push({ x: b.x + b.w * 0.1 + 0.5, y: b.h + 0.295, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, ry: 0, rz: 0, day: 0xe6e8eb, night: 0xb2c8e0 });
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

  // 7. Taipei Arena high-segment metallic ribbed elliptical dome.
  const domeMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayArenaTex }), fogUniforms));
  const domeMesh = new T.InstancedMesh(domeGeo, domeMat, 1);
  dummy.position.set(-23.5, 1.4, -38.8);
  dummy.rotation.set(0, 0, 0);
  dummy.scale.set(9.6, 5.8, 7.2);
  dummy.updateMatrix();
  domeMesh.setMatrixAt(0, dummy.matrix);
  domeMesh.setColorAt(0, color.setHex(0xffffff));
  finalizeInstanced(domeMesh);

  // 8. Taipei 101 iconic 8-tier flared bamboo body with realistic jade-glass outrigger texture.
  const tierGeo = trackGeo(new T.CylinderGeometry((0.5 / Math.SQRT2) * 2, (0.5 / Math.SQRT2) * 1.64, 1, 4));
  tierGeo.rotateY(Math.PI / 4);
  const tierMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayT101 }), fogUniforms));
  const tierMesh = new T.InstancedMesh(tierGeo, tierMat, t101.tiers.length);
  t101.tiers.forEach((tier, i) => {
    dummy.position.set(t101.x, tier.y, t101.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(tier.w1, tier.h, tier.w1);
    dummy.updateMatrix();
    tierMesh.setMatrixAt(i, dummy.matrix);
    tierMesh.setColorAt(i, color.setHex(i % 2 ? 0xdde8e6 : 0xcde0dd));
  });
  finalizeInstanced(tierMesh);

  // 9. Grounded structural poles: tree trunks + lamppost shafts.
  const poleItems = [];
  for (const tr of layout.trees) {
    poleItems.push({ x: tr.x, y: 0.32 * tr.s, z: tr.z, r: 0.14 * tr.s, h: 0.68 * tr.s, day: 0x5c4636, night: 0x2b221e });
  }
  for (const l of layout.lamps) {
    poleItems.push({ x: l.x, y: 0.68, z: l.z, r: 0.055, h: 1.36, day: 0x3b4554, night: 0x1d2738 });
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

  // 10. Glowing accents: Taipei 101 tier LED bands, spire beacon, Arena halo, aviation beacons & streetlights.
  const glowItems = [];
  for (const m of t101.medallions) {
    glowItems.push({ x: t101.x, y: m.y, z: t101.z, w: m.w, h: 0.15, d: m.w, day: 0xc2d9d5, night: 0x62ede2 });
  }
  glowItems.push({ x: t101.x, y: t101.spireY + t101.spireH, z: t101.z, w: 0.54, h: 0.44, d: 0.54, day: 0xe6b865, night: 0xffc652 });
  glowItems.push({ x: -23.5, y: 1.85, z: -38.8, w: 9.2, h: 0.22, d: 6.8, day: 0x99b2cc, night: 0x6e92ff });
  for (const b of layout.buildings) {
    if (b.beacon) {
      glowItems.push({
        x: b.x + b.w * 0.25,
        y: b.h + (b.kind === 'slanted' ? 1.8 : b.kind === 'skytower' ? 2.1 : 0.85),
        z: b.z - b.d * 0.2,
        w: 0.34,
        h: 0.34,
        d: 0.34,
        day: 0xd14c42,
        night: 0xff5e52,
      });
    }
  }
  for (const l of layout.lamps) {
    glowItems.push({ x: l.x, y: 1.4, z: l.z, w: 0.22, h: 0.13, d: 0.22, day: 0xf7edd2, night: 0xffd175 });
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

  // 11. Organic subtropical forest canopy (two clustered foliage lobes per tree).
  const canopyMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const treePalette = [0x3d5c43, 0x49694b, 0x35503a, 0x527350];
  const treeNight = [0x172b25, 0x1c332b, 0x142621, 0x203830];
  const treeMesh = new T.InstancedMesh(canopyGeo, canopyMat, layout.trees.length * 2);
  layout.trees.forEach((tr, i) => {
    dummy.position.set(tr.x, 0.88 * tr.s, tr.z);
    dummy.rotation.set(0, i * 1.1, 0);
    dummy.scale.set(tr.s * 0.92, tr.s * 0.84, tr.s * 0.92);
    dummy.updateMatrix();
    treeMesh.setMatrixAt(i * 2, dummy.matrix);
    treeMesh.setColorAt(i * 2, color.setHex(treePalette[i % treePalette.length]));

    dummy.position.set(tr.x + 0.22 * tr.s, 1.08 * tr.s, tr.z - 0.14 * tr.s);
    dummy.scale.set(tr.s * 0.64, tr.s * 0.62, tr.s * 0.64);
    dummy.updateMatrix();
    treeMesh.setMatrixAt(i * 2 + 1, dummy.matrix);
    treeMesh.setColorAt(i * 2 + 1, color.setHex(treePalette[(i + 1) % treePalette.length]));
  });
  finalizeInstanced(treeMesh);

  // 12. Deep subtropical Taipei Basin mountains (Xiangshan + Yangmingshan/Yuanshan).
  const hillGeo = trackGeo(new T.SphereGeometry(1, 12, 8));
  const hillMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const hillMesh = new T.InstancedMesh(hillGeo, hillMat, layout.hills.length);
  layout.hills.forEach((h, i) => {
    dummy.position.set(h.x, -0.8, h.z);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(h.rx, h.ry, h.rz);
    dummy.updateMatrix();
    hillMesh.setMatrixAt(i, dummy.matrix);
    hillMesh.setColorAt(i, color.setHex(h.tint));
  });
  finalizeInstanced(hillMesh);

  // 13. HQ's own ~80F realistic reflective glass curtain-wall shaft descending into canyon mist.
  const shaftMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayShaftTex }), fogUniforms));
  const shaftMesh = new T.InstancedMesh(boxGeo, shaftMat, 1);
  shaftMesh.setColorAt(0, color.setHex(0xb8cbdf));
  finalizeInstanced(shaftMesh);

  const worldMeshes = [
    groundMesh,
    plazaMesh,
    flatMesh,
    bGlass.mesh,
    bStone.mesh,
    bCity.mesh,
    roofMesh,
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
    fogUniforms.aoStrength.value = currentNight ? 0.24 : 0.36;
    groundMat.uniforms.uColor.value.setHex(currentNight ? 0x111a2b : 0x9b9fa3);
    groundMat.uniforms.uEdge.value.setHex(currentNight ? NIGHT_FOG : DAY_FOG);

    plazaMat.map = currentNight ? nightPlazaTex : dayPlazaTex;
    plazaMat.needsUpdate = true;
    for (const batch of [bGlass, bStone, bCity]) {
      batch.mat.map = currentNight ? batch.nightMap : batch.dayMap;
      batch.mat.needsUpdate = true;
      batch.list.forEach((item, i) => batch.mesh.setColorAt(i, color.setHex(currentNight ? item.nightTint : item.tint)));
      batch.mesh.instanceColor.needsUpdate = true;
    }
    tierMat.map = currentNight ? nightT101 : dayT101;
    tierMat.needsUpdate = true;
    domeMat.map = currentNight ? nightArenaTex : dayArenaTex;
    domeMat.needsUpdate = true;
    shaftMat.map = currentNight ? nightShaftTex : dayShaftTex;
    shaftMat.needsUpdate = true;

    flatItems.forEach((item, i) => flatMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    flatMesh.instanceColor.needsUpdate = true;

    palaceRoofs.forEach((rf, i) => roofMesh.setColorAt(i, color.setHex(currentNight ? rf.night : rf.day)));
    roofMesh.instanceColor.needsUpdate = true;

    trimItems.forEach((item, i) => trimMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    trimMesh.instanceColor.needsUpdate = true;

    t101.tiers.forEach((_, i) =>
      tierMesh.setColorAt(i, color.setHex(currentNight ? (i % 2 ? 0xd2ecea : 0xc0e0dd) : i % 2 ? 0xdde8e6 : 0xcde0dd))
    );
    tierMesh.instanceColor.needsUpdate = true;

    poleItems.forEach((item, i) => poleMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    poleMesh.instanceColor.needsUpdate = true;

    glowItems.forEach((item, i) => glowMesh.setColorAt(i, color.setHex(currentNight ? item.night : item.day)));
    glowMesh.instanceColor.needsUpdate = true;

    layout.trees.forEach((_, i) => {
      treeMesh.setColorAt(i * 2, color.setHex(currentNight ? treeNight[i % treeNight.length] : treePalette[i % treePalette.length]));
      treeMesh.setColorAt(i * 2 + 1, color.setHex(currentNight ? treeNight[(i + 1) % treeNight.length] : treePalette[(i + 1) % treePalette.length]));
    });
    treeMesh.instanceColor.needsUpdate = true;

    layout.hills.forEach((h, i) => hillMesh.setColorAt(i, color.setHex(currentNight ? 0x162426 : h.tint)));
    hillMesh.instanceColor.needsUpdate = true;

    shaftMesh.setColorAt(0, color.setHex(currentNight ? 0x20324e : 0xb8cbdf));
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
