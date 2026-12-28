// Only explicit display choices survive a same-tab reload. Never store queries or DOM text.
const allowed = {
  mode: ['2d', '3d'],
  quality: ['Auto', 'High', 'Medium', 'Low'],
  resolution: ['1', '.85', '.7', '.5'],
  speed: [1, 2, 4],
  labels: [true, false],
  city: [true, false],
  reduced: [true, false],
};
export function preferences(data) {
  return Object.fromEntries(
    Object.entries(allowed)
      .filter(([key, values]) => values.includes(data?.[key]))
      .map(([key]) => [key, data[key]])
  );
}

// Ignore context setup and the first two frame gaps. Sample only continuous animation.
export function frameMeter() {
  let warmup = 2,
    start,
    count = 0;
  return (now) => {
    if (warmup > 0) {
      warmup--;
      return;
    }
    if (start === undefined) {
      start = now;
      return;
    }
    count++;
    if (now - start < 1000 || count < 3) return;
    const ms = (now - start) / count;
    start = now;
    count = 0;
    return ms;
  };
}

// Lower one step at a time. No automatic up/down oscillation or changes to manual presets.
export function nextScale(scale, ms) {
  if (ms < 28) return scale;
  return scale === 1 ? 0.85 : scale === 0.85 ? 0.7 : 0.6;
}

const labelSides = [1, -1];
const iconSide = [1];

export function placeSignal(hit, monitor, view, pins, placed) {
  const { width, top, bottom, half, scale } = view;
  const y = Math.round(hit.y - scale * 0.72);
  if (y < top || y > bottom) return null;
  const radius = monitor ? 68 : 18;
  for (const side of monitor ? labelSides : iconSide) {
    const x = Math.round(hit.x + side * scale * 0.48);
    if (x < radius || x > width - radius) continue;
    if (pins.some(p => Math.abs(p.x - x) < half + radius && Math.abs(p.y - y) < 42)) continue;
    if (placed.some(p => Math.abs(p.x - x) < p.radius + radius && Math.abs(p.y - y) < 30)) continue;
    return { x, y, radius };
  }
  return null;
}
