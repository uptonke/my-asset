// Procedural, offline sunlit architectural miniature of Taipei Basin & Xinyi CBD.
// Styled as a vibrant, warm, high-altitude diorama matching HQ's interior lighting while
// keeping connect-src 'none' CSP isolation and zero extra per-frame draw calls when still.
import * as T from './vendor/three.module.min.js';

export const PLAZA_CLEARANCE = 3.5;
export const CITY_RADIUS = 108;
// World Y of the Taipei Basin ground relative to each HQ floor slab (y = 0, ~80F view).
export const CITY_FLOOR_Y = Object.freeze({ 1: -22.0, 2: -25.0 });

const DAY_FOG = 0xb8d7e8;
const NIGHT_FOG = 0x182d4d;
const FOG_START = 52;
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

  const roads = freezeList([
    { x: 0, z: -12.6, w: 152, d: 3.6 },
    { x: 0, z: 12.6, w: 152, d: 3.6 },
    { x: 0, z: -31.0, w: 152, d: 3.2 },
    { x: 0, z: 31.0, w: 152, d: 3.2 },
    // Terminate north-south avenues cleanly at Keelung River south embankment (z ≈ -42)
    { x: -19.8, z: 2.0, w: 3.6, d: 88 },
    { x: 19.8, z: 2.0, w: 3.6, d: 88 },
    { x: -39.0, z: 2.0, w: 3.2, d: 88 },
    { x: 39.0, z: 2.0, w: 3.2, d: 88 },
  ]);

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

  // Wide, shimmering cerulean Keelung River curving dramatically across the north vista.
  // Positioned cleanly south of Songshan Airport runway (z ≈ -53.0) with green banks between.
  const river = freezeList([
    { x: -50, z: -46.2, w: 28, d: 7.2, yaw: 0.12 },
    { x: -28, z: -45.4, w: 28, d: 7.6, yaw: -0.04 },
    { x: -6, z: -45.6, w: 28, d: 7.6, yaw: -0.05 },
    { x: 16, z: -43.4, w: 28, d: 7.2, yaw: 0.09 },
    { x: 38, z: -41.0, w: 28, d: 7.0, yaw: 0.11 },
    { x: 58, z: -38.4, w: 24, d: 6.8, yaw: 0.11 },
  ]);

  // Lush warm green parks, riverside greenways & monument lawns.
  const parks = freezeList([
    { x: 0, z: 0, w: 35.6, d: 21.2 }, // Index 0 = central warm stone plaza apron
    { x: -10.4, z: 18.8, w: 11.2, d: 5.0 },
    { x: 6.2, z: 18.6, w: 13.8, d: 5.4 },
    { x: 29.4, z: 18.8, w: 12.5, d: 8.8 },
    { x: -29.4, z: 19.0, w: 11.0, d: 8.4 },
    { x: 52.0, z: 10.0, w: 18.0, d: 34.0 },
    { x: -25.8, z: -17.2, w: 11.2, d: 9.8 }, // Sun Yat-sen Memorial Hall park lawn
    { x: -23.5, z: -38.0, w: 12.6, d: 9.6 }, // Taipei Arena apron
    { x: -34.0, z: -55.5, w: 15.0, d: 9.0 }, // Beitou-Shilin green tech campus
    // Vibrant green riverside parks flanking both banks of Keelung River
    { x: -28.0, z: -50.6, w: 40.0, d: 2.6, yaw: -0.02 },
    { x: 10.0, z: -49.0, w: 34.0, d: 2.8, yaw: 0.08 },
    { x: 38.0, z: -45.6, w: 28.0, d: 2.4, yaw: 0.11 },
    { x: -28.0, z: -40.5, w: 36.0, d: 2.4, yaw: -0.02 },
    { x: 14.0, z: -39.0, w: 36.0, d: 2.4, yaw: 0.08 },
    { x: 40.0, z: -36.2, w: 28.0, d: 2.2, yaw: 0.11 },
    // Small plaza lawn beds around HQ base
    { x: -15.6, z: 9.2, w: 3.4, d: 1.9 },
    { x: 15.6, z: 9.2, w: 3.4, d: 1.9 },
    { x: 10.6, z: 9.2, w: 4.8, d: 1.9 },
    { x: 1.4, z: 9.2, w: 6.8, d: 1.9 },
    { x: -15.6, z: -9.2, w: 3.4, d: 1.9 },
    { x: 15.6, z: -9.2, w: 3.4, d: 1.9 },
  ]);

  const buildings = [];
  const pushB = (id, kind, x, z, w, d, h, tint, nightTint = 0x223656, extra = {}) => {
    buildings.push({ id, kind, x, z, w, d, h, y: h / 2, yaw: 0, tint, nightTint, ...extra });
  };

  // === Hero Core Xinyi Landmarks (vibrant, sunlit storybook-realistic palette!) ===
  const landmark101 = buildTaipei101(8.2, -17.4);

  // Nan Shan Plaza (sunny azure-steel slanted prism)
  pushB('nanshan', 'slanted', -10.8, -19.2, 5.4, 4.8, 16.2, 0x7cb6db, 0x233f64, { beacon: true, mat: 'glass' });
  // Fubon Xinyi A25 (crisp sky-blue glass w/ bright ivory frame)
  pushB('fubon-a25', 'fubon', 1.6, -24.4, 4.8, 4.6, 17.6, 0x8fc0e0, 0x264168, { beacon: true, mat: 'glass' });
  // The Sky Taipei (vibrant emerald-teal glass tower)
  pushB('sky-taipei', 'skytower', 14.2, -19.6, 4.4, 4.4, 15.8, 0x5eb3a8, 0x1d4d57, { beacon: true, mat: 'glass' });
  // Four Seasons Taipei (warm champagne-gold luxury tower — echoes warm golden skyline pops!)
  pushB('four-seasons', 'fourseasons', 2.0, -18.2, 4.4, 4.0, 12.8, 0xe8d5b2, 0x454354, { mat: 'stone' });
  // Tao Zhu Yin Yuan (crisp ivory-white 20-floor helical double-wing green tower)
  pushB('taozhu-base', 'podium', 16.0, -26.2, 4.8, 4.2, 1.4, 0xc9dbc8, 0x27453f, { mat: 'stone' });

  // Sun Yat-sen Memorial Hall (warm golden facade + sweeping imperial roof + bright Cuihu pond)
  pushB('sysmh', 'palace-gold', -25.8, -17.2, 7.6, 5.8, 2.8, 0xe6be83, 0x5e4938, { mat: 'stone' });

  // === Mid-distance Taipei Ring ===
  pushB('arena-base', 'arena', -23.5, -38.0, 9.0, 6.6, 1.8, 0xcbd6e3, 0x2c4264, { mat: 'stone' });
  pushB('twin-a', 'twin', -34.8, -18.8, 4.8, 4.2, 18.6, 0x7eb2d6, 0x233e63, { beacon: true, mat: 'glass' });
  pushB('twin-b', 'twin', -34.8, -24.6, 4.8, 4.2, 14.8, 0x9ac4e2, 0x284369, { beacon: true, mat: 'glass' });
  pushB('lalaport', 'lalaport', 34.4, -18.4, 9.4, 6.4, 5.2, 0xede2cf, 0x45424d, { mat: 'stone' });

  // === Far Horizon Iconic Silhouettes (crisp, joyful colors visible across the river!) ===
  pushB('tsa-terminal', 'terminal', 10.6, -57.2, 11.4, 3.6, 2.8, 0xebe3d5, 0x3b4e6b, { mat: 'stone' });
  pushB('tsa-atc', 'tower', 18.0, -56.4, 1.6, 1.6, 6.6, 0xeef1f5, 0x5f7da6, { beacon: true, mat: 'stone' });
  // Grand Hotel — vibrant vermilion crimson palace + gleaming imperial gold double roofs!
  pushB('grand-hotel', 'grandhotel', -14.0, -56.4, 10.6, 5.2, 4.2, 0xc93e3c, 0x7a2a30, { mat: 'stone' });
  // National Palace Museum — bright ivory stepped walls + jade-green glazed roofs!
  pushB('npm', 'npm', 4.0, -63.0, 9.8, 5.2, 3.8, 0xede9de, 0x4a595f, { mat: 'stone' });
  // Beitou-Shilin Technology Park (NW sleek cyan-ivory R&D campus)
  pushB('bstp-a', 'techpark', -36.5, -54.8, 5.6, 3.8, 7.6, 0xd8ebf7, 0x29526e, { mat: 'glass' });
  pushB('bstp-b', 'techpark', -30.0, -58.0, 4.8, 3.4, 6.2, 0xbfe0f0, 0x234863, { mat: 'glass' });

  // === Supporting Xinyi Towers (varied warm gold, cream & sunny blue-teal like reference!) ===
  pushB('breeze-l', 'tower', -4.2, -18.8, 4.8, 4.2, 11.2, 0x9ac4de, 0x253e5e, { helipad: true, mat: 'glass' });
  pushB('fubon-nw', 'tower', -15.8, -24.8, 5.4, 4.8, 12.6, 0xe8dcc7, 0x3a4054, { mat: 'stone' });
  pushB('tower-n1', 'tower', -8.0, -26.2, 5.6, 4.6, 13.8, 0xdfb976, 0x4f4338, { mat: 'stone' });
  pushB('tower-n3', 'tower', 2.8, -36.6, 6.2, 5.2, 13.6, 0x80b5d6, 0x213a59, { mat: 'glass' });
  pushB('tower-n4', 'tower', -6.8, -37.2, 5.8, 5.2, 11.6, 0xebe0ce, 0x3b4154, { mat: 'stone' });
  pushB('tower-n5', 'tower', 12.8, -37.2, 5.8, 5.0, 14.4, 0x6ea8c9, 0x1e3654, { mat: 'glass' });

  pushB('west-3', 'tower', -26.4, -6.2, 5.2, 6.0, 12.2, 0xe6dac4, 0x363e52, { helipad: true, mat: 'stone' });
  pushB('west-4', 'tower', -33.6, -5.8, 5.4, 5.8, 13.2, 0x88b9d9, 0x233b59, { mat: 'glass' });
  pushB('west-5', 'podium', -26.6, 4.6, 5.4, 6.2, 9.8, 0xede3d2, 0x3d4050, { mat: 'stone' });
  pushB('west-6', 'tower', -33.8, 5.2, 5.2, 5.8, 11.4, 0x7cb0cf, 0x233a56, { mat: 'glass' });

  // East flank: warm heritage-meets-modern cream & copper accent towers (echoes Bund warmth!)
  pushB('east-1', 'tower', 25.4, -17.6, 5.0, 4.6, 12.4, 0xe8d9be, 0x3d3f50, { mat: 'stone', roofColor: 0x458b7a });
  pushB('east-3', 'tower', 26.4, -6.4, 5.4, 5.8, 11.8, 0xe8e0d2, 0x363e52, { helipad: true, mat: 'stone' });
  pushB('east-4', 'tower', 33.6, -5.6, 5.4, 6.0, 13.0, 0x8dbcd9, 0x223856, { mat: 'glass' });
  pushB('east-5', 'podium', 26.4, 4.6, 5.6, 6.0, 8.8, 0xefe5d4, 0x3c3e4d, { mat: 'stone', roofColor: 0xb85842 });
  pushB('east-6', 'tower', 33.8, 5.2, 5.2, 5.6, 10.6, 0xdfcaa4, 0x3e3b46, { mat: 'stone', roofColor: 0xb85842 });
  pushB('east-7', 'tower', 26.4, -25.4, 5.4, 4.6, 11.4, 0xe8e2d5, 0x343f52, { mat: 'stone', roofColor: 0x458b7a });

  // Foreground (+z): realistic mid-rise Xinyi rooftops safely BELOW 80F HQ floor slab.
  pushB('mrt-canopy', 'mrt', -6.8, 17.6, 5.6, 2.6, 2.2, 0x76b8cb, 0x26586e, { mat: 'glass' });
  pushB('pavilion-1', 'podium', 12.2, 18.2, 4.8, 3.6, 9.6, 0xebe1d0, 0x3a3f50, { mat: 'stone' });
  pushB('pavilion-2', 'podium', -14.8, 18.4, 4.2, 3.4, 10.4, 0xe4d7c1, 0x383d4e, { mat: 'stone' });
  pushB('low-se-1', 'podium', 26.0, 25.0, 5.4, 4.4, 9.2, 0xe8decc, 0x3a3d4c, { mat: 'stone' });
  pushB('low-sw-1', 'podium', -26.2, 25.0, 5.4, 4.4, 9.8, 0xe6dbc8, 0x383c4c, { mat: 'stone' });

  // Continuous sunlit far-northern horizon skyline band (like the top horizon in photo-1.jpg!)
  const horizonColors = [0xa8cbe0, 0xd9cdb6, 0x9ac0d9, 0xe4d8c3, 0x8bb6d1, 0xcabfa8];
  const horizonNight = [0x213654, 0x2e354a, 0x1c314c, 0x333749];
  let idx = 0;
  for (let hx = -58; hx <= 58; hx += 6.4) {
    // Frame Grand Hotel, Songshan & NPM softly in the distance; pull flanks slightly closer for skyline continuity
    const flank = hx >= 22 || hx <= -28;
    const w = 4.6 + rand() * 1.8;
    const d = 4.0 + rand() * 1.4;
    const h = (flank ? 9.5 : 7.5) + rand() * 10.5;
    pushB(
      `horizon-${idx}`,
      'horizon',
      hx + (rand() - 0.5) * 1.2,
      (flank ? -64.5 : -71.0) + (rand() - 0.5) * 2.5,
      w,
      d,
      h,
      horizonColors[idx % horizonColors.length],
      horizonNight[idx % horizonNight.length],
      { mat: 'glass' }
    );
    idx++;
  }

  // Dense warm cream / sandstone / terracotta-roofed neighborhood fabric filling gaps!
  const infillPalette = [0xf0e7d8, 0xe8d9c0, 0xede3d3, 0xdfd3bf, 0xe5d2b5, 0xdbe6ee];
  const infillNight = [0x2d3647, 0x293242, 0x343948, 0x252e3f];
  const occupied = buildings.map((b) => [b.x - b.w / 2, b.z - b.d / 2, b.x + b.w / 2, b.z + b.d / 2]);
  occupied.push([-17.8, -10.8, 17.8, 10.8]);
  occupied.push([landmark101.x - 3.2, landmark101.z - 3.2, landmark101.x + 3.2, landmark101.z + 3.2]);
  occupied.push([-10.0, -55.0, 28.0, -45.5]);
  occupied.push([-52, -52.5, 62, -38.5]);
  occupied.push([-32.5, -23.5, -19.2, -11.5]);
  occupied.push([-31, -44.0, -16.2, -32.2]);

  for (let gx = -56; gx <= 56; gx += 6.0) {
    for (let gz = -40; gz <= 40; gz += 6.0) {
      if (gx > 42 && gz > -4) continue;
      if (Math.abs(gz + 12.6) < 3.4 || Math.abs(gz - 12.6) < 3.4) continue;
      if (Math.abs(gz + 31.0) < 3.2 || Math.abs(gz - 31.0) < 3.2) continue;
      if (Math.abs(gx + 19.8) < 3.4 || Math.abs(gx - 19.8) < 3.4) continue;
      if (Math.abs(gx + 39.0) < 3.2 || Math.abs(gx - 39.0) < 3.2) continue;

      const x = gx + (rand() - 0.5) * 1.3;
      const z = gz + (rand() - 0.5) * 1.3;
      const w = 3.2 + rand() * 1.9;
      const d = 3.0 + rand() * 1.8;
      if (occupied.some(([x0, z0, x1, z1]) => overlapsRect(x, z, w, d, x0, z0, x1, z1, 0.65))) continue;
      if (Math.hypot(x, z) > 64) continue;

      const h = z > 0 ? 3.2 + rand() * 4.4 : 4.2 + rand() * 6.8;
      // Add warm terracotta / verdigris pitched roofs on ~45% of neighborhood blocks for Bund-like warmth!
      const pitched = rand() > 0.52;
      const roofHex = rand() > 0.25 ? 0xb55741 : 0x4b8e7d;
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
        { mat: 'city', pitched, roofHex }
      );
      occupied.push([x - w / 2, z - d / 2, x + w / 2, z + d / 2]);
      idx++;
    }
  }

  for (let x = -38; x <= 38; x += 9.5) {
    pushB(`south-far-${idx}`, 'infill', x, 37.8, 5.4 + rand() * 1.8, 4.2 + rand() * 1.2, 5.8 + rand() * 2.8, 0xe8dfd0, 0x2c3445, { mat: 'city', pitched: idx % 2 === 0, roofHex: 0xb55741 });
    idx++;
  }

  // Vibrant warm subtropical street trees & park groves.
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
    [-18.0, -41.4, 0.92],
    [-12.0, -41.4, 0.98],
    [-6.0, -41.4, 0.9],
    [-20.0, -51.4, 0.95],
    [-14.0, -51.4, 1.0],
    [-8.0, -51.4, 0.92],
    [45.5, 4.0, 1.32],
    [47.8, 10.5, 1.44],
    [51.2, 7.5, 1.5],
    [46.5, 18.0, 1.36],
    [53.0, 16.5, 1.48],
    [-28.5, -52.5, 1.0],
    [-40.5, -52.5, 1.0],
  ]) {
    trees.push({ x: tx, z: tz, s: ts });
  }

  const lamps = [];
  for (const x of [-14.8, -5.2, 4.2, 13.8]) {
    lamps.push({ x, z: -10.35 });
    lamps.push({ x, z: 10.35 });
  }
  for (const z of [-4.8, 4.8]) {
    lamps.push({ x: -17.35, z });
    lamps.push({ x: 17.35, z });
  }

  const hills = freezeList([
    { x: 56, z: 12, rx: 18, ry: 9.2, rz: 22, tint: 0x5c9150 },
    { x: 64, z: -2, rx: 16, ry: 12.6, rz: 19, tint: 0x4f8245 },
    { x: 58, z: 30, rx: 17, ry: 7.4, rz: 16, tint: 0x679c59 },
    { x: 68, z: 14, rx: 18, ry: 13.8, rz: 22, tint: 0x487840 },
    { x: -14, z: -65, rx: 24, ry: 10.2, rz: 12, tint: 0x5a8e4e },
    { x: 6, z: -70, rx: 24, ry: 11.4, rz: 12, tint: 0x4d8044 },
    { x: -34, z: -66, rx: 22, ry: 9.2, rz: 12, tint: 0x629655 },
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

// === Warm, sunlit procedural textures matching reference diorama craft ===
function makeGlassFacade(night, rx = 1, ry = 2.6, tintHex = '#8ebad6') {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const g = c.getContext('2d');
  const grad = g.createLinearGradient(0, 0, 0, 512);
  if (night) {
    grad.addColorStop(0, '#162845');
    grad.addColorStop(1, '#203659');
  } else {
    grad.addColorStop(0, '#cce4f2');
    grad.addColorStop(0.55, tintHex);
    grad.addColorStop(1, '#7ea3bd');
  }
  g.fillStyle = grad;
  g.fillRect(0, 0, 512, 512);

  const r = rng(night ? 7711 : 3317);
  const cols = 10;
  const rows = 20;
  const cw = 512 / cols;
  const rh = 512 / rows;
  for (let row = 0; row < rows; row++) {
    const floorLit = r() > 0.56;
    for (let col = 0; col < cols; col++) {
      const v = r();
      if (night) {
        if (floorLit && v > 0.36) g.fillStyle = v > 0.7 ? '#ffe29c' : '#c0e0f7';
        else if (v > 0.85) g.fillStyle = '#ffd985';
        else if (v > 0.72) g.fillStyle = '#6d92bf';
        else g.fillStyle = '#1b3050';
      } else {
        g.fillStyle = v > 0.78 ? '#eef7fc' : v > 0.38 ? '#b3d4e8' : '#96bfd9';
      }
      g.fillRect(col * cw + 3, row * rh + 3, cw - 6, rh - 6);
    }
    g.fillStyle = night ? '#111f38' : '#ffffffaa';
    g.fillRect(0, row * rh, 512, 2);
  }
  if (!night) {
    g.fillStyle = 'rgba(255,255,255,0.14)';
    g.beginPath();
    g.moveTo(0, 120);
    g.lineTo(512, 0);
    g.lineTo(512, 110);
    g.lineTo(0, 230);
    g.closePath();
    g.fill();
  }
  g.fillStyle = night ? '#13223b' : '#ffffff88';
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
  g.fillStyle = night ? '#14323e' : '#3d9994';
  g.fillRect(0, 0, 512, 256);
  const r = rng(night ? 1019 : 1011);
  const cols = 16;
  const rows = 8;
  const cw = 512 / cols;
  const rh = 256 / rows;
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const v = r();
      if (night) g.fillStyle = v > 0.6 ? '#ffe29c' : v > 0.4 ? '#7ef0e6' : '#1e4a54';
      else g.fillStyle = v > 0.72 ? '#9de0db' : v > 0.3 ? '#62bdb8' : '#4ba6a1';
      g.fillRect(col * cw + 2, row * rh + 3, cw - 4, rh - 6);
    }
    g.fillStyle = night ? '#102730' : '#eaf7f5';
    g.fillRect(0, row * rh, 512, 2);
  }
  g.fillStyle = night ? '#3c858a' : '#f2faf9';
  for (const fx of [0, 128, 256, 384, 504]) g.fillRect(fx, 0, 9, 256);
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.anisotropy = 4;
  return tex;
}

function makeCityInfillFacade(night) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#212b3d' : '#f5ede0';
  g.fillRect(0, 0, 512, 512);
  const r = rng(night ? 8813 : 4419);
  const cols = 8;
  const rows = 14;
  const cw = 512 / cols;
  const rh = 512 / rows;
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const v = r();
      if (night) g.fillStyle = v > 0.72 ? '#ffdd8c' : v > 0.6 ? '#b8d7f0' : '#1b2638';
      else g.fillStyle = v > 0.8 ? '#d6cbbb' : v > 0.3 ? '#6c7c8c' : '#536270';
      g.fillRect(col * cw + 8, row * rh + 6, cw - 16, rh - 12);
      g.fillStyle = night ? '#283348' : '#dfd4c2';
      g.fillRect(col * cw + 5, row * rh + rh - 6, cw - 10, 3);
    }
    g.fillStyle = night ? '#1b2434' : '#e3d8c6';
    g.fillRect(0, row * rh, 512, 2);
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(1, 1.3);
  tex.anisotropy = 4;
  return tex;
}

function makeWaterTexture(night) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 128;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#183f69' : '#4a98c4';
  g.fillRect(0, 0, 512, 128);
  const r = rng(9911);
  for (let i = 0; i < 65; i++) {
    g.fillStyle = night ? 'rgba(130,190,240,0.18)' : 'rgba(255,255,255,0.28)';
    g.fillRect(r() * 480, r() * 120, 18 + r() * 46, 3 + r() * 2);
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  tex.repeat.set(3, 1);
  tex.anisotropy = 4;
  return tex;
}

function makePlazaTexture(night) {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = night ? '#243248' : '#e8e2d5';
  g.fillRect(0, 0, 256, 256);
  const step = 32;
  const r = rng(5123);
  for (let y = 0; y < 256; y += step) {
    for (let x = 0; x < 256; x += step) {
      const shade = r();
      if (night) g.fillStyle = shade > 0.6 ? '#2a3a54' : '#212e42';
      else g.fillStyle = shade > 0.62 ? '#f2ece1' : shade > 0.25 ? '#e6dfd1' : '#dcd4c4';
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
  g.fillStyle = night ? '#485b7a' : '#eef2f6';
  g.fillRect(0, 0, 512, 256);
  for (let y = 0; y < 256; y += 16) {
    g.fillStyle = night ? '#364661' : '#cad4df';
    g.fillRect(0, y, 512, 3);
    g.fillStyle = night ? '#5e7394' : '#ffffff';
    g.fillRect(0, y + 3, 512, 2);
  }
  const tex = new T.CanvasTexture(c);
  tex.colorSpace = T.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

// Gentle sunlit horizon haze + light canyon AO so the whole Taipei Basin reads bright and airy.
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
        `float canyonAo = mix(1.0 - uAoStrength, 1.0, smoothstep(-24.0, -6.0, vCityWorld.y));
gl_FragColor.rgb *= canyonAo;
float cityDist = length(vCityWorld.xz);
float radialFog = smoothstep(uFogNear, uFogFar, cityDist) * 0.62;
float altMist = smoothstep(-11.0, -24.5, vCityWorld.y) * 0.16;
float cityFog = clamp(max(radialFog, altMist), 0.0, 0.72);
gl_FragColor.rgb = mix(gl_FragColor.rgb, uFogColor, cityFog);
#include <dithering_fragment>`
      );
  };
  material.customProgramCacheKey = () => 'hq-city-sunlit-ao-fog-inst';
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
    aoStrength: { value: 0.18 },
  };
  const disposables = { geometries: [], materials: [], textures: [], meshes: [] };
  const trackGeo = (g) => (disposables.geometries.push(g), g);
  const trackMat = (m) => (disposables.materials.push(m), m);
  const trackTex = (t) => (disposables.textures.push(t), t);

  const dayGlass = trackTex(makeGlassFacade(false, 1, 2.5, '#8dbad6'));
  const nightGlass = trackTex(makeGlassFacade(true, 1, 2.5));
  const dayT101 = trackTex(makeTaipei101Facade(false));
  const nightT101 = trackTex(makeTaipei101Facade(true));
  const dayInfill = trackTex(makeCityInfillFacade(false));
  const nightInfill = trackTex(makeCityInfillFacade(true));
  const dayWater = trackTex(makeWaterTexture(false));
  const nightWater = trackTex(makeWaterTexture(true));
  const dayShaftTex = trackTex(makeGlassFacade(false, 3.2, 2.4, '#b8cfe0'));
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
  const palaceRoofGeo = trackGeo(new T.CylinderGeometry(0.28, 0.72, 1, 4));
  palaceRoofGeo.rotateY(Math.PI / 4);

  // 1. Warm sunlit limestone-concrete city ground dissolving smoothly into the distant horizon haze.
  const groundMat = trackMat(
    new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: {
        uColor: { value: new T.Color(0xd9d4c9) },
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
          float mixEdge = smoothstep(0.45, 0.90, d);
          float alpha = 1.0 - smoothstep(0.72, 0.99, d);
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

  // 2. Warm granite Xinyi pedestrian plaza apron around HQ skyscraper base.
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

  // 3. Vibrant cerulean Keelung River + Cuihu pond with subtle white ripple texture!
  const riverMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayWater }), fogUniforms));
  const riverItems = [
    ...layout.river.map((rv) => ({ ...rv, y: -0.015, h: 0.05 })),
    { x: -25.8, z: -13.6, w: 6.4, d: 1.7, yaw: 0, y: 0.06, h: 0.025 },
  ];
  const riverMesh = new T.InstancedMesh(boxGeo, riverMat, riverItems.length);
  riverItems.forEach((rv, i) => {
    dummy.position.set(rv.x, rv.y, rv.z);
    dummy.rotation.set(0, rv.yaw, 0);
    dummy.scale.set(rv.w, rv.h, rv.d);
    dummy.updateMatrix();
    riverMesh.setMatrixAt(i, dummy.matrix);
    riverMesh.setColorAt(i, color.setHex(0xffffff));
  });
  finalizeInstanced(riverMesh);

  // 4. Flat civic surfaces: crisp charcoal-blue roads, lush green parks, river embankments, runway, crosswalks & planters.
  const flatItems = [];
  for (const r of layout.roads) {
    flatItems.push({ x: r.x, y: -0.01, z: r.z, w: r.w, h: 0.04, d: r.d, yaw: 0, day: 0x6f7a87, night: 0x1b2538 });
  }
  for (let i = 1; i < layout.parks.length; i++) {
    const p = layout.parks[i];
    flatItems.push({ x: p.x, y: 0.03, z: p.z, w: p.w, h: 0.04, d: p.d, yaw: p.yaw ?? 0, day: 0x70a85b, night: 0x1e4033 });
  }
  // Crisp warm limestone floodwall/promenade edges along both banks of Keelung River
  for (const rv of layout.river) {
    const nx = Math.sin(rv.yaw);
    const nz = Math.cos(rv.yaw);
    const half = rv.d / 2 + 0.25;
    for (const side of [-1, 1]) {
      flatItems.push({
        x: rv.x + nx * side * half,
        y: 0.08,
        z: rv.z + nz * side * half,
        w: rv.w,
        h: 0.16,
        d: 0.55,
        yaw: rv.yaw,
        day: 0xe6dfd2,
        night: 0x3b4961,
      });
    }
  }
  // Songshan Airport concrete apron, runway + piano-key threshold markings (north of river bank!)
  flatItems.push({ x: 9.8, y: 0.005, z: -55.0, w: 26.8, h: 0.03, d: 8.6, yaw: 0, day: 0xcfc8bb, night: 0x242f40 });
  flatItems.push({ x: 9.6, y: 0.025, z: -53.0, w: 24.4, h: 0.04, d: 3.1, yaw: 0, day: 0x5c6673, night: 0x1a2230 });
  for (let rx = -1.2; rx <= 20.4; rx += 2.7) {
    flatItems.push({ x: rx, y: 0.05, z: -53.0, w: 1.4, h: 0.02, d: 0.2, yaw: 0, day: 0xeef2f6, night: 0xc4d8f0 });
  }
  for (const ex of [-1.8, 21.0]) {
    for (let k = -1.0; k <= 1.0; k += 0.5) {
      flatItems.push({ x: ex, y: 0.052, z: -53.0 + k, w: 1.1, h: 0.02, d: 0.22, yaw: 0, day: 0xeef2f6, night: 0xcde0f5 });
    }
  }
  for (const cw of layout.crosswalks) {
    flatItems.push({ x: cw.x, y: 0.017, z: cw.z, w: cw.w, h: 0.022, d: cw.d, yaw: cw.yaw, day: 0xf4f6f8, night: 0x92a9cc });
  }
  for (const sz of [-10.65, 10.65]) {
    flatItems.push({ x: 0, y: 0.02, z: sz, w: 35.8, h: 0.06, d: 0.28, yaw: 0, day: 0xc8c2b6, night: 0x35455e });
  }
  for (const sx of [-17.85, 17.85]) {
    flatItems.push({ x: sx, y: 0.02, z: 0, w: 0.28, h: 0.06, d: 21.6, yaw: 0, day: 0xc8c2b6, night: 0x35455e });
  }
  for (const tr of layout.trees) {
    flatItems.push({ x: tr.x, y: 0.035, z: tr.z, w: 1.05, h: 0.055, d: 1.05, yaw: 0, day: 0x705e4d, night: 0x242833 });
  }
  for (const l of layout.lamps) {
    flatItems.push({ x: l.x, y: 0.04, z: l.z, w: 0.24, h: 0.08, d: 0.24, yaw: 0, day: 0x4c5869, night: 0x243045 });
  }
  for (const bx of [-12.2, -4.6, 6.5]) {
    flatItems.push({ x: bx, y: 0.14, z: 8.85, w: 1.25, h: 0.22, d: 0.42, yaw: 0, day: 0xc49562, night: 0x4c4036 });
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

  // 5. Building batches by material type.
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

  // 6. Sloped Chinese palace roofs + charming Bund-inspired terracotta & copper-green pitched roofs!
  const palaceRoofs = [
    { x: -25.8, y: 3.35, z: -17.2, w: 9.8, h: 1.35, d: 7.8, day: 0xe2b139, night: 0x997324 },
    { x: -25.8, y: 4.35, z: -17.2, w: 5.8, h: 0.9, d: 4.4, day: 0xefc24a, night: 0xb0842c },
    { x: -14.0, y: 4.65, z: -56.4, w: 12.8, h: 1.25, d: 7.2, day: 0xe2b132, night: 0x9e7422 },
    { x: -14.0, y: 5.65, z: -56.4, w: 8.6, h: 1.15, d: 4.8, day: 0xf0c445, night: 0xb88829 },
    { x: 4.0, y: 4.25, z: -63.0, w: 11.4, h: 1.2, d: 6.8, day: 0x3f8f7b, night: 0x266153 },
    { x: 4.0, y: 5.1, z: -63.0, w: 6.6, h: 0.85, d: 4.2, day: 0x4ca690, night: 0x327564 },
  ];
  for (const b of layout.buildings) {
    if (b.roofColor) {
      palaceRoofs.push({
        x: b.x,
        y: b.h + 0.85,
        z: b.z,
        w: b.w * 1.12,
        h: 1.5,
        d: b.d * 1.12,
        day: b.roofColor,
        night: b.roofColor === 0xb85842 ? 0x6b3228 : 0x25574c,
      });
    } else if (b.pitched) {
      palaceRoofs.push({
        x: b.x,
        y: b.h + 0.55,
        z: b.z,
        w: b.w * 1.12,
        h: 1.05,
        d: b.d * 1.12,
        day: b.roofHex,
        night: b.roofHex === 0xb55741 ? 0x633025 : 0x245449,
      });
    }
  }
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

  // 7. Landmark architectural details, Dazhi Bridge, Songshan jets, riverboats with wakes & Tao Zhu Yin Yuan.
  const t101 = layout.landmark101;
  const trimItems = [
    // Taipei 101 podium, ruyi cloud emblems, crown & telescoping spire
    { x: t101.x, y: t101.baseH / 2, z: t101.z, w: t101.baseW, h: t101.baseH, d: t101.baseD, rx: 0, ry: 0, rz: 0, day: 0x6eb8b3, night: 0x214448 },
    { x: t101.x, y: t101.baseH + 0.16, z: t101.z, w: t101.baseW * 0.84, h: 0.34, d: t101.baseD * 0.84, rx: 0, ry: 0, rz: 0, day: 0xdcebe9, night: 0x3b6e75 },
    { x: t101.x, y: t101.crownY + t101.crownH / 2, z: t101.z, w: 2.55, h: t101.crownH, d: 2.55, rx: 0, ry: 0, rz: 0, day: 0x4ca6a1, night: 0x295d66 },
    { x: t101.x, y: t101.crownY + t101.crownH + 0.18, z: t101.z, w: 1.72, h: 0.34, d: 1.72, rx: 0, ry: 0, rz: 0, day: 0xdbeae8, night: 0x529ba3 },
    { x: t101.x, y: t101.spireY + t101.spireH * 0.38, z: t101.z, w: 0.56, h: t101.spireH * 0.55, d: 0.56, rx: 0, ry: 0, rz: 0, day: 0xe6edf2, night: 0x8fbcc4 },
    { x: t101.x, y: t101.spireY + t101.spireH * 0.78, z: t101.z, w: 0.24, h: t101.spireH * 0.45, d: 0.24, rx: 0, ry: 0, rz: 0, day: 0xf4f7fa, night: 0xc2edf5 },
    // Ruyi gold/jade medallions on 101 waist
    { x: t101.x, y: t101.baseH + 1.55, z: t101.z + 2.0, w: 1.35, h: 1.35, d: 0.28, rx: 0, ry: 0, rz: Math.PI / 4, day: 0xf0c969, night: 0xffd778 },
    { x: t101.x, y: t101.baseH + 1.55, z: t101.z - 2.0, w: 1.35, h: 1.35, d: 0.28, rx: 0, ry: 0, rz: Math.PI / 4, day: 0xf0c969, night: 0xffd778 },
    { x: t101.x + 2.0, y: t101.baseH + 1.55, z: t101.z, w: 0.28, h: 1.35, d: 1.35, rx: Math.PI / 4, ry: 0, rz: 0, day: 0xf0c969, night: 0xffd778 },
    { x: t101.x - 2.0, y: t101.baseH + 1.55, z: t101.z, w: 0.28, h: 1.35, d: 1.35, rx: Math.PI / 4, ry: 0, rz: 0, day: 0xf0c969, night: 0xffd778 },
    // Grand Hotel crimson eaves band & gleaming imperial gold roof ridge cap
    { x: -14.0, y: 4.18, z: -56.4, w: 11.4, h: 0.28, d: 5.8, rx: 0, ry: 0, rz: 0, day: 0xa62d2b, night: 0x5c1d20 },
    { x: -14.0, y: 6.26, z: -56.4, w: 3.8, h: 0.24, d: 0.42, rx: 0, ry: 0, rz: 0, day: 0xf7cf52, night: 0xc99a32 },
    // Taipei Twin Towers podium bridge
    { x: -34.8, y: 1.5, z: -21.7, w: 5.2, h: 3.0, d: 9.8, rx: 0, ry: 0, rz: 0, day: 0xdfd7c8, night: 0x2c4260 },
    // Dazhi Bridge (大直橋) white tilted fishing-pole arch & stays visible across Keelung River
    { x: -17.8, y: 0.55, z: -45.5, w: 2.2, h: 0.34, d: 8.6, rx: 0, ry: 0, rz: 0, day: 0xe6edf2, night: 0x5c7291 },
    { x: -17.8, y: 3.0, z: -44.8, w: 0.34, h: 5.8, d: 0.44, rx: 0.38, ry: 0, rz: 0, day: 0xf4f7fa, night: 0xd0e2fa },
    { x: -17.8, y: 2.65, z: -45.2, w: 0.09, h: 4.8, d: 0.09, rx: -0.35, ry: 0, rz: 0, day: 0xeef3f7, night: 0x99bce6 },
    { x: -17.8, y: 2.05, z: -46.1, w: 0.09, h: 4.2, d: 0.09, rx: -0.58, ry: 0, rz: 0, day: 0xeef3f7, night: 0x99bce6 },
    { x: -17.8, y: 1.58, z: -47.1, w: 0.09, h: 3.5, d: 0.09, rx: -0.78, ry: 0, rz: 0, day: 0xeef3f7, night: 0x99bce6 },
    // Charming static Keelung River ferry boats with tapered bows & white wakes
    { x: -26.2, y: 0.22, z: -45.4, w: 2.4, h: 0.34, d: 0.96, rx: 0, ry: -0.04, rz: 0, day: 0xf2f5f8, night: 0x9db4cc },
    { x: -24.9, y: 0.21, z: -45.35, w: 0.65, h: 0.32, d: 0.65, rx: 0, ry: Math.PI / 4 - 0.04, rz: 0, day: 0xf2f5f8, night: 0x9db4cc },
    { x: -26.3, y: 0.44, z: -45.4, w: 1.35, h: 0.24, d: 0.68, rx: 0, ry: -0.04, rz: 0, day: 0xedb84e, night: 0xc29842 },
    { x: -28.6, y: 0.05, z: -45.5, w: 2.4, h: 0.04, d: 1.2, rx: 0, ry: -0.04, rz: 0, day: 0xd9eef8, night: 0x4b749c },
    { x: 4.8, y: 0.22, z: -45.0, w: 2.2, h: 0.32, d: 0.88, rx: 0, ry: 0.08, rz: 0, day: 0xf2f5f8, night: 0x9db4cc },
    { x: 6.0, y: 0.21, z: -44.9, w: 0.6, h: 0.3, d: 0.6, rx: 0, ry: Math.PI / 4 + 0.08, rz: 0, day: 0xf2f5f8, night: 0x9db4cc },
    { x: 4.7, y: 0.42, z: -45.0, w: 1.15, h: 0.22, d: 0.62, rx: 0, ry: 0.08, rz: 0, day: 0x52a8cf, night: 0x5292b8 },
    { x: 2.5, y: 0.05, z: -45.2, w: 2.1, h: 0.04, d: 1.1, rx: 0, ry: 0.08, rz: 0, day: 0xd9eef8, night: 0x4b749c },
    { x: -34.2, y: 0.22, z: -46.0, w: 2.0, h: 0.3, d: 0.82, rx: 0, ry: 0.02, rz: 0, day: 0xf2f5f8, night: 0x9db4cc },
    { x: -34.2, y: 0.4, z: -46.0, w: 1.0, h: 0.2, d: 0.58, rx: 0, ry: 0.02, rz: 0, day: 0xd95f50, night: 0xb35247 },
    // Songshan Airport miniature airliners parked cleanly on concrete apron (north of runway)
    { x: 6.0, y: 0.42, z: -55.2, w: 2.3, h: 0.38, d: 0.44, rx: 0, ry: 0.38, rz: 0, day: 0xf0f3f6, night: 0xb2c5db },
    { x: 6.0, y: 0.4, z: -55.2, w: 0.54, h: 0.09, d: 2.35, rx: 0, ry: 0.38, rz: 0, day: 0xd6e0eb, night: 0x8ea4bd },
    { x: 5.0, y: 0.72, z: -54.8, w: 0.4, h: 0.46, d: 0.12, rx: 0, ry: 0.38, rz: -0.25, day: 0x3b7ec7, night: 0x4b7eb8 },
    { x: 12.2, y: 0.42, z: -55.0, w: 2.3, h: 0.38, d: 0.44, rx: 0, ry: -0.32, rz: 0, day: 0xf0f3f6, night: 0xb2c5db },
    { x: 12.2, y: 0.4, z: -55.0, w: 0.54, h: 0.09, d: 2.35, rx: 0, ry: -0.32, rz: 0, day: 0xd6e0eb, night: 0x8ea4bd },
    { x: 11.2, y: 0.72, z: -54.7, w: 0.4, h: 0.46, d: 0.12, rx: 0, ry: -0.32, rz: -0.25, day: 0xd94848, night: 0xbf4d4d },
  ];

  // Tao Zhu Yin Yuan: vibrant ivory-white 20-floor helical double-wing DNA twist + lush green terraces!
  for (let i = 0; i < 20; i++) {
    const yaw = i * (Math.PI / 2 / 19);
    const y = 1.55 + i * 0.5;
    trimItems.push({ x: 16.0, y, z: -26.2, w: 5.15, h: 0.36, d: 2.0, rx: 0, ry: yaw, rz: 0, day: 0xe3e7df, night: 0x3b5954 });
    trimItems.push({ x: 16.0, y: y + 0.2, z: -26.2, w: 5.38, h: 0.1, d: 2.22, rx: 0, ry: yaw, rz: 0, day: 0x54a858, night: 0x22543a });
  }
  trimItems.push({ x: 16.0, y: 6.4, z: -26.2, w: 1.55, h: 10.8, d: 1.55, rx: 0, ry: 0, rz: 0, day: 0xc2d1c6, night: 0x2b4542 });

  for (const b of layout.buildings) {
    if (b.kind === 'slanted') {
      trimItems.push({ x: b.x, y: b.h + 0.65, z: b.z, w: b.w * 0.96, h: 1.9, d: b.d * 0.94, rx: 0, ry: 0, rz: -0.24, day: 0x8cc2e6, night: 0x2a4f78 });
      trimItems.push({ x: b.x + 0.6, y: b.h + 1.5, z: b.z, w: b.w * 0.48, h: 0.24, d: b.d * 0.72, rx: 0, ry: 0, rz: -0.24, day: 0xd0d9e2, night: 0x73a9e0 });
    } else if (b.kind === 'fubon') {
      trimItems.push({ x: b.x, y: b.h + 0.55, z: b.z, w: b.w * 0.98, h: 1.4, d: b.d * 0.98, rx: 0.16, ry: 0, rz: 0.16, day: 0xcfd8e2, night: 0x456991 });
      trimItems.push({ x: b.x, y: b.h / 2, z: b.z - b.d / 2, w: b.w + 0.2, h: b.h, d: 0.24, rx: 0, ry: 0, rz: 0, day: 0xe2e8ee, night: 0x385073 });
      for (const sx of [-1, 1]) {
        trimItems.push({ x: b.x + sx * (b.w / 2), y: b.h / 2, z: b.z, w: 0.22, h: b.h + 0.3, d: 0.24, rx: 0, ry: 0, rz: 0, day: 0xe2e8ee, night: 0x52739e });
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
          day: s % 2 ? 0xcde3df : 0x52a89d,
          night: s % 2 ? 0x52b8ba : 0x266c78,
        });
      }
    } else if (b.kind === 'fourseasons') {
      trimItems.push({ x: b.x, y: b.h + 0.22, z: b.z, w: b.w * 1.02, h: 0.42, d: b.d * 1.02, rx: 0, ry: 0, rz: 0, day: 0xd9d1c3, night: 0x7089ad });
      trimItems.push({ x: b.x, y: b.h * 0.72, z: b.z, w: b.w * 1.06, h: 0.22, d: b.d * 1.06, rx: 0, ry: 0, rz: 0, day: 0xe5dccb, night: 0x5d7aa3 });
    } else if (b.kind === 'lalaport') {
      trimItems.push({ x: b.x, y: b.h + 0.35, z: b.z, w: b.w * 0.96, h: 0.55, d: b.d * 0.96, rx: 0, ry: 0, rz: 0, day: 0xc29567, night: 0x69543e });
      trimItems.push({ x: b.x - 1.4, y: b.h + 0.7, z: b.z, w: b.w * 0.52, h: 0.16, d: b.d * 0.66, rx: 0, ry: 0, rz: 0, day: 0x6aa358, night: 0x27573d });
    } else if (b.kind === 'techpark') {
      trimItems.push({ x: b.x, y: b.h + 0.24, z: b.z, w: b.w + 0.3, h: 0.38, d: b.d + 0.2, rx: 0, ry: 0, rz: 0, day: 0xd4e2ed, night: 0x74a9c4 });
      trimItems.push({ x: b.x, y: b.h + 0.46, z: b.z, w: b.w * 0.78, h: 0.08, d: b.d * 0.68, rx: 0.08, ry: 0, rz: 0, day: 0x35618c, night: 0x223e5e });
      trimItems.push({ x: b.x, y: b.h + 0.06, z: b.z + b.d / 2 + 0.05, w: b.w, h: 0.18, d: 0.12, rx: 0, ry: 0, rz: 0, day: 0x45c4d6, night: 0x6be8f5 });
    } else if (b.kind === 'terminal') {
      trimItems.push({ x: b.x, y: b.h + 0.22, z: b.z, w: b.w + 0.8, h: 0.34, d: b.d + 0.8, rx: 0, ry: 0, rz: 0, day: 0xd2d8df, night: 0x6280a3 });
    } else if (b.kind === 'twin') {
      trimItems.push({ x: b.x, y: b.h + 0.35, z: b.z, w: b.w * 0.94, h: 0.62, d: b.d * 0.94, rx: 0, ry: 0, rz: 0, day: 0xcbd5df, night: 0x4b6e99 });
    } else if (b.kind === 'mrt') {
      trimItems.push({ x: b.x, y: b.h + 0.14, z: b.z, w: b.w + 0.5, h: 0.2, d: b.d + 0.4, rx: 0.08, ry: 0, rz: 0, day: 0xdde5ec, night: 0x9ecbe0 });
      trimItems.push({ x: b.x, y: b.h - 0.04, z: b.z - b.d / 2 - 0.04, w: b.w + 0.3, h: 0.16, d: 0.12, rx: 0, ry: 0, rz: 0, day: 0xd94848, night: 0xf26363 });
    } else if (b.kind === 'infill' && !b.pitched) {
      trimItems.push({ x: b.x, y: b.h + 0.1, z: b.z, w: b.w * 0.95, h: 0.2, d: b.d * 0.95, rx: 0, ry: 0, rz: 0, day: 0xc7bfb0, night: 0x2c3648 });
      if (b.w > 3.6 && b.h > 4.5) {
        trimItems.push({ x: b.x + b.w * 0.14, y: b.h + 0.34, z: b.z - b.d * 0.12, w: b.w * 0.34, h: 0.38, d: b.d * 0.32, rx: 0, ry: 0, rz: 0, day: 0xa6a095, night: 0x242e3e });
      }
    } else if (b.kind === 'horizon') {
      trimItems.push({ x: b.x, y: b.h + 0.15, z: b.z, w: b.w * 0.92, h: 0.3, d: b.d * 0.92, rx: 0, ry: 0, rz: 0, day: 0xcad4df, night: 0x354d70 });
    } else if (!b.roofColor && !b.pitched && b.kind !== 'arena' && b.kind !== 'palace-gold' && b.kind !== 'grandhotel' && b.kind !== 'npm') {
      const stoneTop = b.mat === 'stone';
      trimItems.push({
        x: b.x,
        y: b.h + 0.12,
        z: b.z,
        w: b.w * 0.96,
        h: 0.24,
        d: b.d * 0.96,
        rx: 0,
        ry: 0,
        rz: 0,
        day: stoneTop ? 0xcfc7b8 : 0xc2cbd4,
        night: 0x344a6e,
      });
      trimItems.push({
        x: b.x,
        y: b.h + 0.25,
        z: b.z,
        w: b.w * 0.78,
        h: 0.06,
        d: b.d * 0.78,
        rx: 0,
        ry: 0,
        rz: 0,
        day: stoneTop ? 0xb5aea0 : 0x9aa6b5,
        night: 0x23334d,
      });
      if (b.h >= 12.0) {
        trimItems.push({ x: b.x - b.w * 0.16, y: b.h + 0.5, z: b.z - b.d * 0.12, w: b.w * 0.4, h: 0.5, d: b.d * 0.4, rx: 0, ry: 0, rz: 0, day: stoneTop ? 0xc7bfb0 : 0xb4bfcc, night: 0x2a3e5c });
      }
      if (b.helipad) {
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.29, z: b.z + b.d * 0.08, w: 2.35, h: 0.04, d: 2.35, rx: 0, ry: 0, rz: 0, day: 0x627080, night: 0x2a3c54 });
        trimItems.push({ x: b.x + b.w * 0.1, y: b.h + 0.315, z: b.z + b.d * 0.08, w: 1.5, h: 0.02, d: 0.22, rx: 0, ry: 0, rz: 0, day: 0xe8edf2, night: 0xc8dcf2 });
        trimItems.push({ x: b.x + b.w * 0.1 - 0.5, y: b.h + 0.315, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, ry: 0, rz: 0, day: 0xe8edf2, night: 0xc8dcf2 });
        trimItems.push({ x: b.x + b.w * 0.1 + 0.5, y: b.h + 0.315, z: b.z + b.d * 0.08, w: 0.22, h: 0.02, d: 1.2, rx: 0, ry: 0, rz: 0, day: 0xe8edf2, night: 0xc8dcf2 });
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

  // 8. Taipei Arena gleaming metallic ribbed dome.
  const domeMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayArenaTex }), fogUniforms));
  const domeMesh = new T.InstancedMesh(domeGeo, domeMat, 1);
  dummy.position.set(-23.5, 1.4, -38.0);
  dummy.rotation.set(0, 0, 0);
  dummy.scale.set(9.6, 5.8, 7.2);
  dummy.updateMatrix();
  domeMesh.setMatrixAt(0, dummy.matrix);
  domeMesh.setColorAt(0, color.setHex(0xffffff));
  finalizeInstanced(domeMesh);

  // 9. Taipei 101 iconic 8-tier flared bamboo body.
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
    tierMesh.setColorAt(i, color.setHex(i % 2 ? 0xffffff : 0xeef9f7));
  });
  finalizeInstanced(tierMesh);

  // 10. Grounded structural poles: tree trunks + lamppost shafts.
  const poleItems = [];
  for (const tr of layout.trees) {
    poleItems.push({ x: tr.x, y: 0.32 * tr.s, z: tr.z, r: 0.14 * tr.s, h: 0.68 * tr.s, day: 0x7a573e, night: 0x362a24 });
  }
  for (const l of layout.lamps) {
    poleItems.push({ x: l.x, y: 0.68, z: l.z, r: 0.055, h: 1.36, day: 0x4c5a6e, night: 0x222f45 });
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

  // 11. Glowing accents: Taipei 101 ivory/cyan LED bands, golden spire beacon, Arena blue halo & beacons.
  const glowItems = [];
  for (const m of t101.medallions) {
    glowItems.push({ x: t101.x, y: m.y, z: t101.z, w: m.w, h: 0.18, d: m.w, day: 0xf4fcfa, night: 0x75f5ea });
  }
  glowItems.push({ x: t101.x, y: t101.spireY + t101.spireH, z: t101.z, w: 0.56, h: 0.46, d: 0.56, day: 0xffcf5c, night: 0xffcb52 });
  glowItems.push({ x: -23.5, y: 1.85, z: -38.0, w: 9.2, h: 0.24, d: 6.8, day: 0x6ea8e8, night: 0x7599ff });
  for (const b of layout.buildings) {
    if (b.beacon) {
      glowItems.push({
        x: b.x + b.w * 0.25,
        y: b.h + (b.kind === 'slanted' ? 1.8 : b.kind === 'skytower' ? 2.1 : 0.85),
        z: b.z - b.d * 0.2,
        w: 0.34,
        h: 0.34,
        d: 0.34,
        day: 0xe8584c,
        night: 0xff6254,
      });
    }
  }
  for (const l of layout.lamps) {
    glowItems.push({ x: l.x, y: 1.4, z: l.z, w: 0.22, h: 0.13, d: 0.22, day: 0xfff8df, night: 0xffd578 });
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

  // 12. Lush sunlit double-lobed subtropical trees.
  const canopyMat = trackMat(applyCityFog(new T.MeshLambertMaterial(), fogUniforms));
  const treePalette = [0x549449, 0x67a652, 0x468240, 0x76b05a];
  const treeNight = [0x1c3a2d, 0x224534, 0x173228, 0x264c38];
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

  // 13. Sunlit lush green Taipei Basin mountains.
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

  // 14. HQ's own airy sunlit ivory-blue skyscraper curtain-wall shaft.
  const shaftMat = trackMat(applyCityFog(new T.MeshLambertMaterial({ map: dayShaftTex }), fogUniforms));
  const shaftMesh = new T.InstancedMesh(boxGeo, shaftMat, 1);
  shaftMesh.setColorAt(0, color.setHex(0xe8eff5));
  finalizeInstanced(shaftMesh);

  const worldMeshes = [
    groundMesh,
    plazaMesh,
    riverMesh,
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
    fogUniforms.aoStrength.value = currentNight ? 0.24 : 0.18;
    groundMat.uniforms.uColor.value.setHex(currentNight ? 0x1c283b : 0xd9d4c9);
    groundMat.uniforms.uEdge.value.setHex(currentNight ? NIGHT_FOG : DAY_FOG);

    plazaMat.map = currentNight ? nightPlazaTex : dayPlazaTex;
    plazaMat.needsUpdate = true;
    riverMat.map = currentNight ? nightWater : dayWater;
    riverMat.needsUpdate = true;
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
      tierMesh.setColorAt(i, color.setHex(currentNight ? (i % 2 ? 0xd2ecea : 0xc0e0dd) : i % 2 ? 0xffffff : 0xeef9f7))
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

    layout.hills.forEach((h, i) => hillMesh.setColorAt(i, color.setHex(currentNight ? 0x182b2e : h.tint)));
    hillMesh.instanceColor.needsUpdate = true;

    shaftMesh.setColorAt(0, color.setHex(currentNight ? 0x263c5e : 0xe8eff5));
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
