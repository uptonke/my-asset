import { clock, rooms, stateName } from './office.mjs';
import { simulation } from './workflow.mjs';
import { inspector, el } from './inspector.mjs';
import { icon } from './icons.mjs';

for (const e of document.querySelectorAll('[data-icon]')) e.prepend(icon(e.dataset.icon));
const canvas = el('office3d'),
  stage = el('stage');
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const narrow = matchMedia('(max-width: 680px)');
const checkpoint = 'hq.simulation.v0.2.0';
function unavailable() {
  el('retention').textContent = '瀏覽器已停用暫存，離開本頁後會重設模擬進度。';
}
function resume() {
  try {
    const saved = sessionStorage.getItem(checkpoint);
    return saved ? simulation(saved) : null;
  } catch {
    unavailable();
    return null;
  }
}
let office = resume() ?? simulation();
function save() {
  try {
    sessionStorage.setItem(checkpoint, office.save(seconds));
  } catch {
    unavailable();
  }
}
function decide(agent, kind, choice) {
  if (!office.act(seconds, agent, kind, choice)) return false;
  frame = office.read(seconds);
  save();
  wake();
  return true;
}
let paused = motion.matches,
  speed = 1,
  seconds = office.start,
  frame = office.read(seconds),
  sampleTime = -1;
let view,
  loading = false,
  pageActive = true,
  epoch = 0,
  lost = false,
  force = false;
let raf = 0,
  timer = 0,
  last = 0,
  frames = 0,
  period = 0,
  frameTime = 0,
  stats,
  draws = 0;
const ui = inspector(wake, () => frame, decide);
el('reduced').checked = motion.matches;
const active = () => pageActive && !document.hidden;

function diagnostics() {
  if (el('preferences').hidden) return;
  const load = performance.getEntriesByType('resource').filter((r) => r.name.includes('/assets/hq/'));
  const bytes = load.reduce((n, r) => n + r.encodedBodySize, 0);
  const live = stats && !paused && !el('reduced').checked && frameTime;
  const memory = performance.memory?.usedJSHeapSize;
  const items = {
    繪圖模式: view ? 'WebGL 2' : '清單檢視',
    繪圖緩衝區: stats ? stats.width + ' × ' + stats.height : '—',
    畫面更新率: live ? (1000 / frameTime).toFixed(1) + ' FPS' : paused ? '已暫停' : '按需繪製',
    畫面間隔: live ? frameTime.toFixed(1) + ' ms' : '—',
    繪圖呼叫次數: stats?.calls ?? '—',
    辦公室快取: stats
      ? stats.staticTriangles.toLocaleString('zh-TW') + ' 個三角形 / ' + stats.staticCalls + ' 次繪製'
      : '—',
    三角形數量: stats?.triangles.toLocaleString('zh-TW') ?? '—',
    '幾何體 / 紋理': stats ? stats.geometries + ' / ' + stats.textures : '—',
    本機資源: load.length + ' · ' + Math.round(bytes / 1024) + ' KiB',
    'JS 記憶體估計用量': memory ? Math.round(memory / 1048576) + ' MiB' : '無法取得',
  };
  const rows = [];
  for (const [key, value] of Object.entries(items)) {
    const term = document.createElement('dt'),
      data = document.createElement('dd');
    term.textContent = key;
    data.textContent = value;
    rows.push(term, data);
  }
  el('stats').replaceChildren(...rows);
}
function stop() {
  cancelAnimationFrame(raf);
  clearTimeout(timer);
  raf = timer = last = frames = period = frameTime = 0;
}
function wake() {
  if (!active() || raf) return;
  clearTimeout(timer);
  raf = requestAnimationFrame(tick);
}
function tick(now) {
  raf = 0;
  if (!active()) return;
  const dt = last ? Math.min(1, (now - last) / 1000) : 0;
  last = now;
  if (!paused) seconds += dt * speed;
  const reduced = el('reduced').checked;
  const sampled = Math.floor(seconds * 4);
  if (sampled !== sampleTime) {
    sampleTime = sampled;
    frame = office.read(seconds);
    const current = clock(seconds);
    el('day').textContent = '第 ' + Number(current.day) + ' 天';
    el('time').textContent = current.time;
    ui.refresh(frame);
  }
  if (view) {
    try {
      stats = view.draw(reduced ? Math.floor(seconds / 5) * 5 : seconds, frame, ui.selection, dt, reduced);
      canvas.dataset.frames = ++draws;
    } catch {
      fallback('3D 畫面已停止，可在清單中繼續操作模擬任務。');
    }
  }
  if (!period || now - period >= 1000 || !frameTime || paused) {
    if (period && frames && now > period) frameTime = (now - period) / frames;
    period = now;
    frames = 0;
    diagnostics();
  }
  frames++;
  if (stats?.moving || (!paused && view && !reduced)) wake();
  else if (!paused) timer = setTimeout(wake, 500);
}

function release() {
  epoch++;
  loading = false;
  view?.dispose();
  view = null;
  stats = null;
  canvas.dataset.renderer = 'released';
}
function mode(three) {
  for (const id of ['office3d', 'camera', 'tips', 'tags']) el(id).hidden = !three;
  for (const id of ['quality', 'resolution', 'showLabels']) el(id).disabled = !three;
  el('labels').hidden = !three || !el('showLabels').checked;
  el('directory').hidden = three;
  el('retry').hidden = three || lost;
  el('notice').hidden = el('tooltip').hidden = true;
  el('instructions').hidden = !three;
  canvas.dataset.renderer = three ? 'webgl' : 'status';
}
function fallback(message) {
  release();
  mode(false);
  ui.directory(message);
  wake();
}
function configure() {
  view?.configure(el('quality').value, Number(el('resolution').value));
  wake();
}
async function start() {
  if (!active() || loading || view || lost) return;
  if (narrow.matches && !force) return fallback('點選部門或成員即可管理模擬任務。可在設定開啟 3D 檢視。');
  const token = ++epoch;
  loading = true;
  try {
    const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'high-performance' });
    if (!gl) return fallback('無法使用 WebGL 2，可從清單選取部門或成員。');
    const { createView } = await import('./view.mjs');
    if (token !== epoch || !active()) return;
    mode(true);
    view = createView(canvas, gl, { labels: ui.labels, zoom: el('zoom') });
    el('zoom').textContent = '100%';
    configure();
  } catch {
    if (token === epoch) fallback('無法啟動 3D 檢視，可從清單選取部門或成員。');
  } finally {
    if (token === epoch) loading = false;
  }
}
canvas.addEventListener('webglcontextlost', (e) => {
  e.preventDefault();
  lost = true;
  fallback('WebGL 連線中斷，畫面恢復前可使用清單繼續操作。');
});
canvas.addEventListener('webglcontextrestored', () => {
  lost = false;
  canvas.dataset.renderer = 'released';
  start();
});
document.addEventListener('visibilitychange', () => {
  stop();
  if (active()) {
    if (!view && (el('directory').hidden || canvas.dataset.renderer === 'released')) start();
    wake();
  }
});
window.addEventListener('pagehide', () => {
  save();
  pageActive = false;
  stop();
  release();
});
window.addEventListener('pageshow', (e) => {
  if (e.persisted) {
    // Another HQ document in this tab may have advanced since this page was cached.
    const restored = resume();
    if (restored) {
      office = restored;
      seconds = restored.start;
      frame = office.read(seconds);
      sampleTime = -1;
      ui.show(null);
    }
    pageActive = true;
    start();
    wake();
  }
});
new ResizeObserver(() => {
  view?.resize();
  wake();
}).observe(stage);
narrow.addEventListener('change', () => {
  force = false;
  if (narrow.matches) fallback('精簡檢視 · 所有任務均為模擬。');
  else start();
});
el('retry').onclick = () => {
  force = true;
  start();
};
el('quality').onchange = el('resolution').onchange = configure;
el('reduced').onchange = () => {
  stop();
  wake();
};
motion.addEventListener('change', () => {
  el('reduced').checked = motion.matches;
  if (motion.matches) paused = true;
  updatePause();
});
function updatePause() {
  const btn = el('pause');
  btn.replaceChildren(icon(paused ? 'play' : 'pause'));
  btn.title = paused ? '繼續模擬' : '暫停模擬';
  btn.setAttribute('aria-label', btn.title);
  const badge = document.querySelector('.badge');
  badge.textContent = paused ? '模擬暫停' : '模擬中';
  badge.classList.toggle('paused', paused);
  stop();
  wake();
}
el('pause').onclick = () => {
  paused = !paused;
  updatePause();
};
el('speed').onclick = (e) => {
  if (!e.target.value) return;
  speed = Number(e.target.value);
  for (const b of el('speed').children) b.setAttribute('aria-pressed', e.target === b);
};
function tags() {
  el('tags').setAttribute('aria-pressed', el('showLabels').checked);
  el('labels').hidden = !view || !el('showLabels').checked;
  wake();
}
el('tags').onclick = () => {
  el('showLabels').checked = !el('showLabels').checked;
  tags();
};
el('showLabels').onchange = tags;
el('full').hidden = !document.fullscreenEnabled;
el('full').onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch {
    el('full').title = '此瀏覽器無法使用全螢幕模式';
  }
};
document.addEventListener('fullscreenchange', () => {
  const b = el('full');
  b.replaceChildren(icon(document.fullscreenElement ? 'shrink' : 'expand'));
  b.title = document.fullscreenElement ? '退出全螢幕' : '全螢幕';
  b.setAttribute('aria-label', b.title);
});

function move(...args) {
  // Keep the control hints off the furniture in closer camera views.
  el('tips').hidden = !view || args[0] !== 'reset';
  view?.move(...args);
  wake();
}
const commands = {
  left: ['rotate', -Math.PI / 4],
  right: ['rotate', Math.PI / 4],
  minus: ['zoom', 1 / 1.2],
  plus: ['zoom', 1.2],
  reset: ['reset'],
};
for (const [id, args] of Object.entries(commands)) el(id).onclick = () => move(...args);
canvas.onkeydown = (e) => {
  const keys = {
    q: commands.left,
    e: commands.right,
    r: commands.reset,
    '+': commands.plus,
    '=': commands.plus,
    '-': commands.minus,
    arrowup: ['pan', 0, 0, 42],
    arrowdown: ['pan', 0, 0, -42],
    arrowleft: ['pan', 0, 42, 0],
    arrowright: ['pan', 0, -42, 0],
  };
  const args = keys[e.key.toLowerCase()];
  if (args && !e.metaKey && !e.ctrlKey && !e.altKey) {
    e.preventDefault();
    move(...args);
  }
};
canvas.onwheel = (e) => {
  e.preventDefault();
  move('zoom', Math.exp(-Math.sign(e.deltaY) * 0.093), e.offsetX, e.offsetY);
};
let drag;
canvas.onpointerdown = (e) => {
  if (!e.isPrimary) return;
  canvas.setPointerCapture(e.pointerId);
  drag = { x: e.offsetX, y: e.offsetY, distance: 0, rotate: e.button === 2 || e.shiftKey };
  el('tooltip').hidden = true;
};
canvas.oncontextmenu = (e) => e.preventDefault();
canvas.onpointermove = (e) => {
  if (!view || !e.isPrimary) return;
  const x = e.offsetX,
    y = e.offsetY;
  if (drag) {
    const dx = x - drag.x,
      dy = y - drag.y;
    drag.distance += Math.hypot(dx, dy);
    if (drag.distance > 4) {
      if (drag.rotate) move('rotate', dx * 0.008);
      else move('pan', 0, dx, dy);
      canvas.classList.add('drag');
    }
    drag.x = x;
    drag.y = y;
    return;
  }
  const hit = view.pick(x, y);
  canvas.classList.toggle('hit', !!hit);
  const tip = el('tooltip');
  tip.hidden = !hit;
  if (hit) {
    const agent = hit.kind === 'agent' ? frame.agents[hit.id] : null;
    tip.textContent = agent ? agent.name : rooms.find((r) => r.id === hit.id).name;
    if (agent) {
      const status = document.createElement('span');
      status.textContent = stateName[agent.state];
      tip.append(status);
    }
    tip.style.transform =
      'translate(' + Math.max(120, Math.min(stage.clientWidth - 120, x)) + 'px,' + Math.max(42, y - 19) + 'px)';
  }
};
canvas.onpointerleave = () => {
  el('tooltip').hidden = true;
};
canvas.onpointerup = (e) => {
  if (drag && drag.distance <= 4 && !drag.rotate && view) ui.show(view.pick(e.offsetX, e.offsetY));
};
canvas.onlostpointercapture = () => {
  drag = null;
  canvas.classList.remove('drag');
};
updatePause();
start();
