import { group } from './kit.mjs';
import { surfaces } from './surfaces.mjs';
import { rooms, staff } from './office.mjs';

const white = 0xf8fbff,
  trim = 0xc9d6df,
  ink = 0x273952,
  dark = 0x192b41,
  steel = 0x54657a;
const oak = 0xe8ae74,
  walnut = 0xae6a42,
  paper = 0xf9fbef,
  teal = 0x207e8e;
const right = Math.PI / 2;
const carpet = {
  chair: 0x648398,
  meeting: 0x94aebf,
  cio: 0xa3bfdc,
  risk: 0xe6c1a4,
  quant: 0xb3bedf,
  macro: 0x9acec9,
  audit: 0xd2b9cd,
  eng: 0x9ac8bd,
};

export function interior(k) {
  const { fixed: f, box, pad, ball, drum, pot, pole, shadow, plane } = k;
  const art = surfaces(k);
  // Model plinth and contact shadow. Separate upper lip, reveal and foundation.
  art.shadow.userData.base = true;
  plane(f, art.shadow, 0.23, -0.76, 0.23, 33.25, 21.05, true);
  box(f, 0x899db7, 0, -0.43, 0, 28.27, 0.35, 16.27);
  box(f, 0xeff5fa, 0, -0.24, 0, 28.46, 0.36, 16.46);
  box(f, trim, 0, -0.058, 0, 28.27, 0.08, 16.27);
  for (const r of rooms) {
    const x = (r.x0 + r.x1) / 2,
      z = (r.z0 + r.z1) / 2,
      w = r.x1 - r.x0,
      d = r.z1 - r.z0;
    plane(f, ['chair', 'reception', 'meeting'].includes(r.id) ? art.wood : art.tile, x, 0, z, w, d, true);
    if (carpet[r.id]) {
      const margin = r.id === 'chair' ? 0.93 : 0.48;
      box(f, carpet[r.id], x, 0.017, z, w - margin, 0.032, d - margin);
      // Woven border on the low-pile carpets.
      for (const s of [-1, 1]) {
        box(f, 0xe4e3de, x, 0.034, z + (s * (d - margin - 0.26)) / 2, w - margin - 0.24, 0.004, 0.022);
        box(f, 0xe4e3de, x + (s * (w - margin - 0.26)) / 2, 0.034, z, 0.022, 0.004, d - margin - 0.24);
      }
    }
  }

  function wall(parent, x, z, w, height = 3.2) {
    box(parent, 0xe4e9ed, x, height / 2, z, w, height, 0.2);
    box(parent, white, x, height + 0.035, z, w + 0.025, 0.07, 0.235);
    box(parent, 0x98a7b6, x, 0.105, z + 0.106, w, 0.21, 0.04);
  }
  function windows(parent, x, z, width, count) {
    wall(parent, x, z, width, 0.43);
    box(parent, trim, x, 3.02, z, width, 0.36, 0.19);
    box(parent, white, x, 3.22, z, width, 0.12, 0.26);
    const w = width / count;
    for (let j = 0; j < count; j++) {
      const px = x - width / 2 + w * (j + 0.5);
      plane(parent, art.window, px, 1.64, z, w, 2.45);
      box(parent, 0x788fa9, px - w / 2, 1.65, z, 0.065, 2.5, 0.12);
    }
    for (const s of [-1, 1]) box(parent, white, x + (s * width) / 2, 1.63, z, 0.2, 3.26, 0.31);
    box(parent, 0x7893ad, x, 2.46, z + 0.04, width, 0.055, 0.07);
    box(parent, white, x, 0.45, z + 0.04, width, 0.11, 0.35);
  }
  function glass(x, z, length, yaw = 0, height = 1.72) {
    const g = group(f, x, 0, z, yaw);
    box(g, trim, 0, 0.13, 0, length, 0.26, 0.105);
    box(g, 0x80c5f5, 0, height * 0.5, 0, length, height, 0.055, 'glass');
    box(g, 0x5e798d, 0, height, 0, length, 0.065, 0.084);
    box(g, 0xffffff, 0, height * 0.57, 0, length, 0.114, 0.065, 'glass');
    const pieces = Math.ceil(length / 2.2);
    for (let j = 0; j <= pieces; j++)
      box(g, 0x65788a, length * (j / pieces - 0.5), height * 0.5, 0, 0.056, height, 0.087);
  }
  windows(f, -11, -8, 6, 4);
  wall(f, -4.25, -8, 7.5);
  windows(f, 3.15, -8, 7.3, 5);
  wall(f, 9.08, -8, 4.56);
  windows(f, 12.68, -8, 2.64, 2);
  const side = group(f, -14, 0, 0, right);
  wall(side, 5, 0, 6);
  windows(side, -0.1, 0, 4.2, 3);
  wall(side, -5.1, 0, 5.8);
  for (const x of [-8, -0.5, 6.8]) {
    const divider = group(f, x, 0, -6.85, right);
    wall(divider, 0, 0, 2.26, 2.75);
    glass(x, -3.95, 3.65, right, 2.08);
  }
  for (const x of [-8.3, -3, 3.5, 8.7]) {
    glass(x, 2.18, 3.12, right, 1.48);
    box(f, white, x, 0.47, 5.95, 0.18, 0.94, 4.09);
    box(f, oak, x, 0.97, 5.95, 0.2, 0.07, 4.09);
  }
  for (const [x, z, w] of [
    [-12, -2.1, 4],
    [-4.97, -2.1, 6],
    [1.8, -2.1, 4.6],
    [11.5, -2.1, 5],
    [-12, 0.6, 4],
    [-5.1, 0.6, 4.1],
    [5.25, 0.6, 3.5],
    [12.1, 0.6, 3.75],
  ])
    glass(x, z, w, 0, z < 0 ? 1.48 : 1.1);
  // Cutaway perimeter.
  box(f, white, 0, 0.085, 8.04, 28.3, 0.17, 0.16);
  for (const [z, len] of [
    [-5, 6],
    [4.3, 7.4],
  ]) {
    box(f, white, 14, 0.23, z, 0.18, 0.46, len);
    box(f, 0x9fb7c5, 14, 0.48, z, 0.21, 0.05, len);
  }

  function tree(parent, x, z, s = 1, y = 0) {
    const g = group(parent, x, y, z);
    g.scale.setScalar(s);
    shadow(g, 0, 0.055, 0, 1.55, 1.46);
    pot(g, white, 0, 0.343, 0, 0.79, 0.68, 0.79);
    drum(g, 0x78543d, 0, 0.69, 0, 0.69, 0.029, 0.69);
    pole(g, 0x376743, 0, 1.06, 0, 0.084, 0.9, 0.084);
    if (s > 1.07) {
      for (let i = 0; i < 15; i++) {
        const leaf = group(g, 0, 0, 0, i * 2.4);
        const h = (i % 5) * 0.18;
        const green = [0x25734c, 0x87b753, 0x41a051][i % 3];
        pole(leaf, 0x377840, 0, 1.14 + h * 0.4, 0.118, 0.039, 0.85 + h, 0.039).rotation.x = 0.29;
        ball(leaf, green, 0, 1.42 + h, 0.339, 0.226, 0.853, 0.088).rotation.x = 0.89 - h * 0.67;
      }
      return;
    }
    for (let i = 0; i < 10; i++) {
      const leaf = group(g, 0, 0, 0, i * 2.4);
      const h = i / 10;
      ball(
        leaf,
        [0x217652, 0x43914b, 0x70ac42, 0x2f8954][i % 4],
        0,
        1.01 + h * 0.82,
        0.38 - h * 0.23,
        0.34,
        0.87,
        0.2
      ).rotation.x = 1.27 - h * 0.98;
    }
  }
  function lamp(parent, x, z, h = 1.9, y = 0) {
    const g = group(parent, x, y, z);
    drum(g, ink, 0, 0.055, 0, 0.47, 0.08, 0.47);
    pole(g, 0xc28643, 0, h / 2, 0, 0.046, h, 0.046);
    pot(g, 0xffe7b0, 0, h, 0, 0.67, 0.49, 0.67, 'lit').rotation.z = Math.PI;
    ball(g, 0xfff5ce, 0, h - 0.22, 0, 0.42, 0.15, 0.42, 'lit');
  }
  function books(parent, x, y, z, n) {
    const cols = [0x425578, 0x247f8a, 0xf5c27e, 0xaa5b45, 0xf8faf5, 0x6896b7, 0x2e435a];
    for (let j = 0; j < n; j++) {
      const h = 0.29 + ((j * 11) % 4) * 0.05;
      box(parent, cols[j % cols.length], x + j * 0.12, y + h / 2, z, 0.108, h, 0.29);
      if (j % 2 === 0) box(parent, white, x + j * 0.12, y + 0.09, z + 0.15, 0.08, 0.03, 0.022);
    }
  }
  function bookcase(parent, x, z, w, h = 2.16, yaw = 0) {
    const g = group(parent, x, 0, z, yaw);
    shadow(g, 0, 0.05, 0, w * 1.65, 1.34);
    box(g, walnut, 0, h / 2, -0.17, w, h, 0.12);
    for (const s of [-1, 1]) box(g, oak, s * w * 0.48, h / 2, 0, 0.075, h, 0.48);
    const levels = Math.round(h / 0.54);
    for (let j = 0; j <= levels; j++) {
      const y = (j * (h - 0.1)) / levels + 0.065;
      box(g, oak, 0, y, 0, w, 0.075, 0.5);
      if (j < levels) {
        books(g, -w * 0.43 + (j % 2) * 0.31, y + 0.04, 0.045, Math.max(3, Math.floor((w - 0.58) * 6)));
        if (j % 2 === 0) pad(g, 0xc3d6dd, w * 0.31, y + 0.2, 0.04, w * 0.25, 0.31, 0.32);
      }
    }
  }
  function artwork(parent, x, y, z, w = 1) {
    box(parent, white, x, y, z, w + 0.14, w * 1.25 + 0.14, 0.1);
    plane(parent, art.poster, x, y, z + 0.056, w, w * 1.25);
  }
  function tv(x, z, w, map) {
    box(f, dark, x, 1.88, z, w + 0.14, w * 0.55 + 0.14, 0.095);
    plane(f, map, x, 1.88, z + 0.056, w, w * 0.55);
    box(f, 0x56708b, x, 0.99, z + 0.06, w * 0.34, 0.072, 0.096);
  }
  function chair(parent, x, z, yaw, c = ink) {
    const g = group(parent, x, 0, z, yaw);
    shadow(g, 0, 0.054, 0, 1.36, 1.42);
    pole(g, steel, 0, 0.3, 0, 0.15, 0.47, 0.15);
    for (let j = 0; j < 5; j++) {
      const leg = group(g, 0, 0, 0, (j * 2 * Math.PI) / 5);
      box(leg, ink, 0, 0.15, 0.19, 0.068, 0.064, 0.4);
      pole(leg, dark, 0, 0.106, 0.375, 0.109, 0.092, 0.109).rotation.z = right;
    }
    pad(g, c, 0, 0.55, 0, 0.81, 0.18, 0.75);
    pad(g, c, 0, 1, -0.351, 0.84, 0.94, 0.18).rotation.x = -0.13;
    for (const s of [-1, 1]) {
      box(g, ink, s * 0.395, 0.71, 0, 0.055, 0.28, 0.11);
      pad(g, c, s * 0.395, 0.86, 0, 0.095, 0.069, 0.45);
    }
  }
  function monitor(parent, x, z, map, s = 1, y = 0.9) {
    const g = group(parent, x, y, z, Math.PI);
    g.scale.setScalar(s);
    pad(g, steel, 0, 0.032, 0, 0.44, 0.055, 0.28);
    box(g, steel, 0, 0.22, -0.02, 0.08, 0.42, 0.07);
    pad(g, dark, 0, 0.505, 0, 1.12, 0.7, 0.084);
    plane(g, map, 0, 0.52, 0.045, 1.035, 0.587);
    box(g, 0x83a1b3, 0, 0.5, -0.045, 0.155, 0.083, 0.01);
  }
  function mug(parent, x, z, y = 0.9) {
    drum(parent, white, x, y + 0.119, z, 0.17, 0.232, 0.17);
    drum(parent, 0x6a3d29, x, y + 0.239, z, 0.136, 0.012, 0.136);
    pad(parent, white, x + 0.09, y + 0.122, z, 0.1, 0.124, 0.046);
  }
  function papers(parent, x, z, y = 0.9) {
    const g = group(parent, x, y, z, 0.24);
    box(g, 0x557aa5, 0, 0.025, 0, 0.39, 0.046, 0.51);
    box(g, paper, 0.01, 0.052, -0.02, 0.345, 0.012, 0.44);
    for (let j = 0; j < 4; j++) box(g, 0x8097ad, 0, 0.061, 0.11 - j * 0.055, 0.245, 0.006, 0.019);
  }
  function station(a) {
    const g = group(f, a.x, 0, a.z, a.yaw);
    const chief = a.room === 'chair';
    const w = chief ? 3.17 : 2.22;
    chair(g, 0, 0, 0, chief ? 0x693c2d : ink);
    shadow(g, 0, 0.043, 1.03, w * 1.56, 2.18);
    for (const sign of [-1, 1]) {
      const x = sign * (w / 2 - 0.19);
      box(g, chief ? walnut : white, x, 0.44, 1.01, 0.115, 0.8, 0.91);
      box(g, chief ? dark : steel, x, 0.081, 1.01, 0.145, 0.076, 1.01);
    }
    box(g, chief ? walnut : trim, 0, 0.64, 1.52, w - 0.23, 0.43, 0.074);
    pad(g, chief ? 0xb46e3d : oak, 0, 0.835, 1.025, w, 0.13, 1.11);
    pad(g, 0x405471, 0, 0.908, 0.796, 1.065, 0.021, 0.564);
    box(g, 0xd6e0e7, -0.05, 0.933, 0.716, 0.6, 0.047, 0.22);
    ball(g, white, -0.419, 0.96, 0.69, 0.12, 0.085, 0.17);
    const screen = a.room === 'eng' ? art.code : a.room === 'risk' ? art.risk : art.chart;
    if (['eng', 'quant', 'cio'].includes(a.room)) {
      monitor(g, -0.505, 1.342, screen, 0.85);
      monitor(g, 0.482, 1.342, art.chart, 0.85);
    } else monitor(g, 0.225, 1.28, screen);
    if (a.id % 2 || chief) papers(g, -w * 0.354, 1.068);
    else tree(g, -w * 0.38, 0.93, 0.27, 0.9);
    mug(g, w * 0.35, 0.71);
    if (chief) lamp(g, 1.185, 1.23, 0.61, 0.9);
  }
  function sofa(parent, x, z, yaw, w, c) {
    const g = group(parent, x, 0, z, yaw);
    shadow(g, 0, 0.05, 0, w * 1.53, 1.98);
    pad(g, c, 0, 0.346, 0, w, 0.47, 1);
    pad(g, c, 0, 0.811, -0.413, w, 0.74, 0.32).rotation.x = -0.13;
    pad(g, c, 0, 0.59, 0.096, w - 0.27, 0.17, 0.79);
    for (const s of [-1, 1]) pad(g, c, s * (w / 2 - 0.104), 0.67, 0.007, 0.268, 0.485, 1.03);
    if (w > 1.9) pad(g, 0xffcd7b, -w * 0.25, 0.856, -0.073, 0.44, 0.45, 0.19).rotation.z = 0.23;
  }
  function coffeeTable(x, z) {
    shadow(f, x, 0.06, z, 1.71, 1.71);
    drum(f, ink, x, 0.31, z, 0.45, 0.53, 0.45);
    drum(f, oak, x, 0.6, z, 1.14, 0.1, 1.14);
    mug(f, x + 0.2, z - 0.09, 0.652);
    tree(f, x - 0.15, z + 0.11, 0.22, 0.65);
  }

  // Executive and meeting suites.
  bookcase(side, 5.75, 0.424, 2.8);
  artwork(side, 3.31, 1.86, 0.171, 1.23);
  tree(f, -8.71, -7.02, 1.16);
  lamp(f, -12.71, -7.05);
  sofa(f, -12.34, -3.2, Math.PI - 0.23, 1.23, 0xce7a45);
  sofa(f, -10.16, -3.2, Math.PI + 0.23, 1.23, 0xce7a45);
  for (let i = 0; i < 30; i++) box(f, walnut, -6.85 + i * 0.185, 1.64, -7.86, 0.095, 3.06, 0.12);
  tv(-4.26, -7.71, 3.3, art.big);
  tree(f, -7.29, -7.15);
  tree(f, -1.34, -7.18, 0.92);
  shadow(f, -4.25, 0.05, -5, 6.67, 3.21);
  for (const x of [-5.6, -2.9]) pad(f, walnut, x, 0.46, -5, 0.38, 0.85, 1.018);
  pad(f, oak, -4.25, 0.858, -5, 4.62, 0.15, 1.36);
  pad(f, walnut, -4.25, 0.94, -5, 2.17, 0.028, 0.23);
  for (const x of [-5.76, -4.16, -2.7]) {
    chair(f, x, -5.94, 0);
    chair(f, x, -4.06, Math.PI);
    papers(f, x, -5.28, 0.941);
    mug(f, x + 0.36, -4.72, 0.94);
  }
  for (const a of staff) if (!['ops', 'reception', 'meeting'].includes(a.room)) station(a);

  // Investment and risk departments.
  bookcase(f, 3.93, -7.46, 3.46, 1.08);
  tree(f, 4.96, -7.46, 0.55, 1.1);
  bookcase(f, 0.03, -6.31, 1.92, 2.16, right);
  tree(f, 6.1, -7.1, 1.22);
  tree(f, 0.27, -2.94, 0.69);
  tv(9.08, -7.817, 3.03, art.risk);
  tree(f, 13.23, -7.07, 1.12);
  bookcase(f, 7.32, -6.38, 1.72, 2.16, right);
  tree(f, 7.61, -2.94, 0.78);
  // Copy centre and shared coffee station leave both walking lanes clear.
  for (const s of [-1, 1]) {
    const g = group(f, s * 13.18, 0, -0.72, -s * right);
    box(g, white, 0, 0.5, 0, 2.06, 0.97, 0.92);
    box(g, oak, 0, 1.03, 0, 2.17, 0.107, 1.05);
    for (const dx of [-0.5, 0.5]) box(g, steel, dx, 0.799, 0.477, 0.32, 0.05, 0.042);
    if (s === 1) {
      pad(g, dark, -0.44, 1.52, 0, 0.76, 0.85, 0.59);
      box(g, steel, -0.44, 1.36, 0.29, 0.59, 0.39, 0.061);
      mug(g, -0.44, 0.34, 1.1);
      mug(g, 0.3, -0.08, 1.09);
    } else {
      pad(g, trim, 0.39, 1.38, 0, 1.02, 0.62, 0.72);
      box(g, dark, 0.39, 1.42, 0.362, 0.88, 0.105, 0.09);
      box(g, white, 0.39, 1.445, 0.45, 0.69, 0.03, 0.22);
      papers(g, -0.58, 0, 1.09);
    }
  }
  // Front studios and lounge.
  artwork(side, -3.2, 1.89, 0.17, 1.1);
  bookcase(side, -5.38, 0.412, 2.51);
  for (const [x, z, s] of [
    [-13.17, 7.16, 1.17],
    [-9.05, 1.34, 0.86],
    [-7.55, 1.36, 0.78],
    [-3.73, 4.85, 0.86],
    [-2.31, 1.43, 1.03],
    [2.74, 1.45, 0.98],
    [4.22, 1.43, 0.76],
    [8, 4.61, 0.71],
    [9.4, 7.3, 0.72],
    [13.23, 1.34, 1.07],
  ])
    tree(f, x, z, s);
  bookcase(f, -5.36, 0.98, 2.72, 1.08);
  bookcase(f, 6.22, 1.04, 2.61, 1.08);
  bookcase(f, 8.19, 6.19, 2.45, 1.61, -right);
  bookcase(f, 9.28, 5.27, 1.99, 1.08, right);
  tree(f, 9.27, 5.64, 0.41, 1.1);
  for (const x of [-4.4, 6.92]) {
    tree(f, x, 1, 0.34, 1.1);
    books(f, x - 1.58, 1.1, 1, 6);
  }
  // Lockers beside the development team.
  for (let i = 0; i < 3; i++) {
    const x = 10.6 + i * 0.68;
    box(f, 0x456783, x, 0.69, 1.061, 0.66, 1.31, 0.59);
    box(f, 0x7894a6, x, 0.69, 1.369, 0.59, 1.19, 0.034);
    for (const y of [1.05, 1.15]) box(f, ink, x, y, 1.393, 0.32, 0.031, 0.009);
    pole(f, white, x - 0.21, 0.714, 1.405, 0.057, 0.042, 0.057).rotation.x = right;
  }
  sofa(f, -6.47, 7.12, Math.PI, 2.44, teal);
  coffeeTable(-6.37, 5.89);
  lamp(f, -4.62, 7.19);
  sofa(f, 5.6, 7.08, Math.PI, 2.44, 0xb05d71);
  coffeeTable(5.68, 5.87);

  // Reception desk with ribbed timber, inset logo and two waiting seats.
  const front = group(f, 0.11, 0, 4.72);
  chair(front, 0, -0.99, 0);
  shadow(front, 0, 0.043, 0, 5.9, 2.16);
  pad(front, walnut, 0, 0.549, 0, 4.12, 1.04, 1.04);
  for (let i = 0; i < 32; i++) box(front, oak, -1.87 + i * 0.12, 0.569, 0.513, 0.061, 0.93, 0.088);
  pad(front, white, 0, 1.096, 0, 4.26, 0.15, 1.157);
  pad(front, 0x28466d, 0, 0.604, 0.583, 1.98, 0.77, 0.104);
  plane(front, art.brand, 0, 0.61, 0.643, 1.78, 0.59);
  monitor(front, 0.16, 0.144, art.chart, 0.83, 1.176);
  tree(front, -1.53, 0.04, 0.4, 1.17);
  papers(front, 1.49, 0, 1.17);
  for (const s of [-1, 1]) {
    sofa(f, 0.12 + s * 2.42, 6.84, -s * right, 1.46, 0x347397);
    tree(f, 0.12 + s * 2.45, 5.42, 0.71);
  }
}
