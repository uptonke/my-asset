import { debateController } from './debate.mjs?v=0549.22';
import { speakerPlaybackInfo } from './auto-debate.mjs?v=0549.22';
import { connectQuant } from './quant.mjs';
import { connectWeeklyStatus } from './weekly-status.mjs';
import { connectEngStatus } from './eng-status.mjs';
import { connectMacroStatus } from './macro-status.mjs?v=0544';
import { connectOpsStatus } from './ops-status.mjs?v=0548';
import { connectCroStatus } from './cro-status.mjs?v=0545';
import { connectShadowStatus } from './shadow-status.mjs?v=0548';
import { connectCloudTasks } from './cloud-tasks.mjs';
import { createMeetingReplayController } from './meeting-replay.mjs?v=r5';
import { parseLaunchHash } from './launch.mjs?v=0548';
import { taipeiClock, rooms, stateName } from './office.mjs';
import { departmentConnection, projectTeam, researchStep } from './department.mjs';
import { researchHistory } from './team.mjs';
import { life, projectReplay } from './life.mjs?v=0549.22';
import { connectTwClose, monitorConnection, monitorId, projectMonitor, unknown } from './monitor.mjs';
import { simulation } from './workflow.mjs';
import { inspector, el } from './inspector.mjs?v=0549.22';
import { applyCloudPhaseCues, applyEngPhaseCues, cloudRoleVisual, colorSchemeMeta, isRealFirstMode, preferences, realMemberStatus, frameMeter, nextScale } from './display.mjs?v=0548';
import { icon } from './icons.mjs';

for (const e of document.querySelectorAll('[data-icon]')) e.prepend(icon(e.dataset.icon));
const canvas = el('office3d'),
  stage = el('stage');
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const narrow = matchMedia('(max-width: 680px)');
const checkpoint = 'hq.simulation.v0.2.4';
function unavailable() {
  el('retention').textContent = '瀏覽器已停用暫存，離開本頁後會重設偏好與模擬進度。';
}
const displayKey = 'hq.display.v1';
function loadPreferences() {
  try {
    const raw = sessionStorage.getItem(displayKey);
    if (raw && raw.length <= 256) return preferences(JSON.parse(raw));
  } catch (error) {
    if (!(error instanceof SyntaxError)) unavailable();
  }
  return {};
}
let prefs = loadPreferences();
function remember(changes) {
  prefs = preferences({ ...prefs, ...changes });
  try {
    sessionStorage.setItem(displayKey, JSON.stringify(prefs));
  } catch {
    unavailable();
  }
}
function resume() {
  try {
    const saved = sessionStorage.getItem(checkpoint) ?? sessionStorage.getItem('hq.simulation.v0.2.0');
    return saved ? simulation(saved) : null;
  } catch {
    unavailable();
    return null;
  }
}
let localMonitor = unknown, cloudMonitor = null, department = null, quant = null, expiredQuant = null, quantWeekly = null, cloudWeekly = null, engStatus = null, macroCompass = null, opsStatus = null, croStatus = null, shadowStatus = null, cloudTasks = null, cloudReviews = null, cloudMeeting = null, cloudTasksControl = null, nightOverride = null, ui = null;
const launch = parseLaunchHash(location.hash);
const cloudMode = Boolean(launch.weekly && launch.cloudTasks);
const activeMonitor = () => (localMonitor !== unknown ? localMonitor : (cloudMonitor ?? unknown));
let office = resume() ?? simulation();
let world = life(office.start);
function currentWall() {
  const wall = taipeiClock(Date.now());
  return nightOverride === null ? wall : Object.freeze({ ...wall, nightOverride });
}
function wallKey(wall) {
  const turn = wall.meeting
    ? Math.floor((10 * (wall.minute - wall.meeting.minute + wall.second / 60)) / wall.meeting.span)
    : '';
  return [wall.nightOverride ?? wall.night, wall.meeting?.name ?? '', turn, wall.nextMeeting?.name ?? '', wall.nextTomorrow].join('|');
}
let activeWall = currentWall(),
  lastWallKey = wallKey(activeWall);
let followedTask = null, seatedTask = null;
const debate = cloudMode ? debateController(() => {
  if (debate.state.pending) meetingReplayCtrl.stop();
  frame = readFrame(seconds);
  ui.refresh(frame);
  wake();
}, () => el('reduced').checked) : null;
function readFrame(t, wall = activeWall) {
  const sample = projectMonitor(projectTeam(office.read(t, wall), department), activeMonitor());
  const running = followedTask && cloudTasks?.tasks.find(row => row.request_id === followedTask && row.status === 'RUNNING');
  const liveSession = running && (!department || department.state === 'UNKNOWN') ? running : null;
  const session = debate?.state;
  const autoRunning = debate?.autoStatus?.status === 'RUNNING';
  const liveAuto = autoRunning ? debate.autoStatus.liveProgress : null;
  const available = !liveSession && !cloudMeeting?.playing && (!department || department.state === 'UNKNOWN');
  const generating = available && (session?.pending || session?.phase || autoRunning)
    ? (session?.pending || session?.phase
        ? session
        : { pending: true, autoRunning: true, phase: liveAuto?.role ?? null, step: liveAuto?.step ?? null, model: liveAuto?.model ?? null })
    : null;
  const speaker = available && session?.playing ? speakerPlaybackInfo(session) : null;
  const cloudVisual = liveSession || generating || speaker ? null : cloudRoleVisual({ department, cloudTasks, cloudMode });
  const pinnedId = cloudMeeting?.playing ? null : (cloudVisual?.role?.member.id ?? null);
  const cloudHandoff = !cloudMeeting?.playing && cloudVisual?.handoff?.from && cloudVisual?.handoff?.to
    ? { from: cloudVisual.handoff.from.id, to: cloudVisual.handoff.to.id }
    : null;
  const base = world.advance(t, { ...sample, liveSession:liveSession ?? generating }, wall, pinnedId, cloudHandoff);
  if (liveSession && base.liveGroup?.present.length === 3) seatedTask = liveSession.request_id;
  const scene = department && department.state !== 'UNKNOWN' ? base : projectReplay(base, cloudMeeting, speaker);
  applyCloudPhaseCues(sample, scene, cloudVisual, Boolean(cloudMeeting?.playing));
  applyEngPhaseCues(sample, scene, engStatus);
  const showSimTasks = Boolean(el('showSimTasks')?.checked);
  const morningLive = Boolean(ui?.morningLive);
  return { ...sample, debate, generating, liveSession, cloudMode, showSimTasks, morningLive, cloudMonitor, department, quant, expiredQuant, quantWeekly, cloudWeekly, engStatus, macroCompass, opsStatus, croStatus, shadowStatus, cloudTasks, cloudReviews, cloudMeeting, followedTask, scene };
}
function save() {
  try {
    sessionStorage.setItem(checkpoint, office.save(seconds));
  } catch {
    unavailable();
  }
}
function decide(agent, kind, choice) {
  activeWall = currentWall();
  lastWallKey = wallKey(activeWall);
  if (agent.monitor || !office.act(seconds, agent, kind, choice, activeWall)) return false;
  frame = readFrame(seconds, activeWall);
  save();
  wake();
  return true;
}
let paused = motion.matches,
  speed = 1,
  seconds = office.start,
  frame = readFrame(seconds),
  sampleTime = -1;
let view,
  loading = false,
  pageActive = true,
  epoch = 0,
  lost = false;
let raf = 0,
  timer = 0,
  last = 0,
  sample = frameMeter(),
  scale = 1,
  slowSamples = 0,
  frameTime = 0,
  stats,
  draws = 0;
const connection = monitorConnection(next => {
  localMonitor = next;
  el('tooltip').hidden = true;
  sampleTime = -1;
  wake();
});
const deptConnection = departmentConnection(next => {
  department = { ...researchStep(department, next), history: researchHistory(department, next) };
  el('tooltip').hidden = true;
  sampleTime = -1;
  frame = readFrame(seconds);
  syncModeBadge();
  wake();
});
const meetingReplayCtrl = createMeetingReplayController(next => {
  cloudMeeting = next;
  frame = readFrame(seconds);
  ui?.refresh(frame);
  wake();
});
const meetingActions = {
  replay: () => meetingReplayCtrl.replay(el('reduced').checked),
  stop: () => meetingReplayCtrl.stop(),
  clear: () => {
    followedTask = seatedTask = null;
    meetingReplayCtrl.clear();
    cloudTasksControl?.selectMeeting(null);
  },
  select: taskId => {
    followedTask = seatedTask = null;
    meetingReplayCtrl.clear();
    return cloudTasksControl?.selectMeeting(taskId) ?? false;
  },
};
if (cloudMode) {
  el('privateGrants').hidden = true;
  el('cloudLogin').hidden = true;
  window.addEventListener('message', event => {
    if (event.source !== window.parent || event.origin !== location.origin || typeof event.data !== 'string' ||
        !event.data.startsWith('AOS_FOLLOW_')) return;
    const id = event.data.slice('AOS_FOLLOW_'.length);
    if (!cloudTasksControl?.selectMeeting(id)) return;
    seatedTask = null;
    followedTask = id;
    meetingReplayCtrl.clear();
    frame = readFrame(seconds);
    ui.show({ kind:'room', id:'meeting' });
    wake();
  });
}
if (launch.morning || launch.quant || launch.cloudTasks || launch.twClose || launch.weekly || launch.eng || launch.compass || launch.ops || launch.cro || launch.shadow) {
  history.replaceState(history.state, '', location.pathname + location.search);
}
ui = inspector(
  () => {
    wake();
    diagnostics();
  },
  () => frame,
  decide,
  connection,
  deptConnection,
  (level, person, inset) => {
    view.locate(level, person, inset);
    wake();
  },
  launch.morning ?? '',
  meetingActions
);
function applyTheme(theme) {
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) meta.setAttribute('content', colorSchemeMeta(theme));
}
function applyPreferences() {
  speed = prefs.speed ?? 1;
  for (const b of el('speed').children) b.setAttribute('aria-pressed', Number(b.value) === speed);
  el('quality').value = prefs.quality ?? 'Auto';
  el('resolution').value = prefs.resolution ?? '1';
  if (el('themeMode')) el('themeMode').value = prefs.theme ?? 'auto';
  applyTheme(prefs.theme ?? 'auto');
  el('reduced').checked = prefs.reduced ?? motion.matches;
  el('showLabels').checked = prefs.labels ?? true;
  el('showCity').checked = prefs.city ?? true;
  if (el('showSimTasks')) el('showSimTasks').checked = prefs.showSim ?? false;
  stage.classList.toggle('has-city', el('showCity').checked);
  el('tags').setAttribute('aria-pressed', el('showLabels').checked);
}
applyPreferences();
el('diagnostics').open = !narrow.matches;
el('diagnostics').ontoggle = diagnostics;
const active = () => pageActive && !document.hidden;

function diagnostics() {
  if (el('preferences').hidden || !el('diagnostics').open) return;
  const load = performance.getEntriesByType('resource').filter((r) => r.name.includes('/assets/hq/'));
  const bytes = load.reduce((n, r) => n + r.encodedBodySize, 0);
  const live = stats && !paused && !el('reduced').checked && frameTime;
  const memory = performance.memory?.usedJSHeapSize;
  const items = {
    繪圖模式: view ? 'WebGL 2' : '清單檢視',
    繪圖緩衝區: stats ? stats.width + ' × ' + stats.height : '—',
    畫面更新率: live
      ? (1000 / frameTime).toFixed(1) + ' FPS'
      : paused
        ? '已暫停'
        : view && !el('reduced').checked
          ? '暖機中'
          : '按需繪製',
    自動畫質比例: view && el('quality').value === 'Auto' ? Math.round(scale * 100) + '%' : '—',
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
function resetMeter() {
  sample = frameMeter();
  frameTime = slowSamples = 0;
}
let wallTimer = 0;
function syncClockText(wall) {
  if (el('day').textContent !== wall.day) el('day').textContent = wall.day;
  if (el('time').textContent !== wall.time) el('time').textContent = wall.time;
}
function tickClock() {
  wallTimer = 0;
  if (!active()) return;
  const wall = currentWall();
  syncClockText(wall);
  if (wallKey(wall) !== lastWallKey) wake();
  wallTimer = setTimeout(tickClock, 1000 - (Date.now() % 1000) + 15);
}
function scheduleClock() {
  if (!active() || wallTimer) return;
  wallTimer = setTimeout(tickClock, 1000 - (Date.now() % 1000) + 15);
}
function stop() {
  cancelAnimationFrame(raf);
  clearTimeout(timer);
  clearTimeout(wallTimer);
  raf = timer = wallTimer = last = 0;
  resetMeter();
}
function wake() {
  if (!active()) return;
  scheduleClock();
  if (raf) return;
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
  const wall = currentWall();
  syncClockText(wall);
  const key = wallKey(wall);
  const sampled = Math.floor(seconds * 4);
  if (sampled !== sampleTime || key !== lastWallKey) {
    sampleTime = sampled;
    lastWallKey = key;
    activeWall = wall;
    frame = readFrame(seconds, activeWall);
    ui.refresh(frame);
  } else {
    world.advance(seconds, frame.generating ? { ...frame, liveSession:frame.generating } : frame, activeWall);
  }
  const isNight = !!frame.scene.night;
  const jumpLabel = nightOverride === null
    ? (isNight ? '預覽日間光影（目前即時夜間）' : '預覽夜間光影（目前即時日間）')
    : (isNight ? '恢復即時光影（目前預覽夜間）' : '恢復即時光影（目前預覽日間）');
  if (el('jumpTime').textContent !== jumpLabel) el('jumpTime').textContent = jumpLabel;
  if (stage.classList.contains('night') !== isNight) {
    stage.classList.toggle('night', isNight);
    const slot = el('clock').querySelector('[data-icon]');
    if (slot) {
      slot.dataset.icon = isNight ? 'moon' : 'sun';
      slot.replaceChildren(icon(isNight ? 'moon' : 'sun'));
    }
  }
  const first = !stats;
  if (view) {
    try {
      const sceneTime = reduced ? Math.floor(seconds / 5) * 5 : seconds;
      stats = view.draw(sceneTime, frame, ui.selection, dt, reduced, paused, ui.floor);
      canvas.dataset.frames = ++draws;
    } catch {
      fallback('3D 畫面已停止，可在清單中繼續操作模擬任務。');
    }
  }
  if (!paused && view && !reduced) {
    const ms = sample(now);
    if (ms) {
      frameTime = ms;
      const next = nextScale(scale, ms);
      slowSamples = next < scale && !stats.moving ? slowSamples + 1 : 0;
      if (el('quality').value === 'Auto' && slowSamples >= 2) configure(next);
    }
    if (ms || first) diagnostics();
  } else diagnostics();
  if (stats?.moving || (!paused && view && !reduced)) wake();
  else if (!paused) timer = setTimeout(wake, 500);
}

function release() {
  epoch++;
  loading = false;
  resetMeter();
  cancelDrag();
  view?.dispose();
  view = null;
  stats = null;
  canvas.dataset.renderer = 'released';
}
function mode(three) {
  for (const id of ['office3d', 'camera', 'tips', 'tags']) el(id).hidden = !three;
  for (const id of ['quality', 'resolution', 'showLabels', 'showCity']) el(id).disabled = !three;
  el('labels').hidden = !three || !el('showLabels').checked;
  stage.classList.toggle('has-city', three && el('showCity').checked);
  el('directory').hidden = three;
  ui.syncFold();
  el('viewMode').hidden = lost;
  el('viewMode').textContent = three ? '切換至 2D' : '切換至 3D';
  el('retry').hidden = three || lost;
  el('modeHint').textContent = lost
    ? '正在等候 3D 繪圖環境恢復。'
    : three
      ? '自動畫質會在持續掉幀時降低解析度。重新選取自動可恢復原始比例。'
      : '切換至 3D 後可調整畫質、解析度與部門標籤。';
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
function configure(factor = 1) {
  scale = factor;
  resetMeter();
  stats = null;
  view?.configure(el('quality').value, Number(el('resolution').value) * scale);
  wake();
}
async function start() {
  if (!active() || loading || view || lost) return;
  if (prefs.mode === '2d' || (!prefs.mode && narrow.matches)) return fallback();
  const token = ++epoch;
  loading = true;
  try {
    // The office cache already uses 4x MSAA. Avoid multisampling the entire composite every frame.
    const gl = canvas.getContext('webgl2', { alpha: true, antialias: false, powerPreference: 'high-performance' });
    if (!gl) return fallback('無法使用 WebGL 2，可從清單選取部門或成員。');
    const { createView } = await import('./view.mjs');
    if (token !== epoch || !active()) return;
    mode(true);
    view = createView(canvas, gl, {
      labels: ui.labels,
      zoom: el('zoom'),
      tips: el('tips'),
      stage,
      cityBg: el('cityBg'),
      rotateButtons: [el('left'), el('right')],
    });
    configure();
    view.setCity(el('showCity').checked);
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
  meetingReplayCtrl.suspend(document.hidden);
  stop();
  if (active()) {
    if (!view && (el('directory').hidden || canvas.dataset.renderer === 'released')) start();
    wake();
  }
});
window.addEventListener('pagehide', () => {
  deptConnection.stop();
  meetingReplayCtrl.clear();
  save();
  pageActive = false;
  stop();
  release();
});
window.addEventListener('pageshow', (e) => {
  if (e.persisted) {
    // Another HQ document in this tab may have advanced since this page was cached.
    prefs = loadPreferences();
    applyPreferences();
    const restored = resume();
    if (restored) {
      office = restored;
      seconds = restored.start;
      world = life(seconds);
      frame = readFrame(seconds);
      sampleTime = -1;
      ui.show(null);
    }
    pageActive = true;
    start();
    wake();
  }
});
new ResizeObserver(() => {
  resetMeter();
  stats = null;
  view?.resize();
  wake();
}).observe(stage);
narrow.addEventListener('change', () => {
  if (prefs.mode) return;
  if (narrow.matches) fallback();
  else start();
});
el('viewMode').onclick = el('retry').onclick = () => {
  if (loading || lost) return;
  ui.show(null);
  remember({ mode: view ? '2d' : '3d' });
  if (view) fallback();
  else start();
};
el('quality').onchange = el('resolution').onchange = () => {
  remember({ quality: el('quality').value, resolution: el('resolution').value });
  configure();
};
el('jumpTime').onclick = () => {
  const base = taipeiClock(Date.now());
  const nextNight = !frame.scene.night;
  nightOverride = nextNight === base.night ? null : nextNight;
  activeWall = currentWall();
  lastWallKey = wallKey(activeWall);
  frame = readFrame(seconds, activeWall);
  sampleTime = -1;
  wake();
};
el('reduced').onchange = () => {
  remember({ reduced: el('reduced').checked });
  if (el('reduced').checked) {
    debate?.stop();
    meetingReplayCtrl.stop();
  }
  stop();
  diagnostics();
  wake();
};
motion.addEventListener('change', () => {
  remember({ reduced: undefined });
  el('reduced').checked = motion.matches;
  if (motion.matches) paused = true;
  updatePause();
});
function syncModeBadge() {
  const realFirst = isRealFirstMode(frame, Boolean(el('showSimTasks')?.checked));
  const badge = document.querySelector('.badge');
  badge.textContent = realFirst ? (paused ? '畫面暫停' : '真實優先') : (paused ? '模擬暫停' : '模擬中');
  badge.dataset.real = String(realFirst);
  badge.classList.toggle('paused', paused);
}
function updatePause() {
  const btn = el('pause');
  btn.replaceChildren(icon(paused ? 'play' : 'pause'));
  btn.title = paused ? '繼續模擬' : '暫停模擬';
  btn.setAttribute('aria-label', btn.title);
  syncModeBadge();
  stop();
  diagnostics();
  wake();
}
el('pause').onclick = () => {
  paused = !paused;
  updatePause();
};
el('speed').onclick = (e) => {
  if (!e.target.value) return;
  speed = Number(e.target.value);
  remember({ speed });
  for (const b of el('speed').children) b.setAttribute('aria-pressed', e.target === b);
};
function tags() {
  remember({ labels: el('showLabels').checked });
  el('tags').setAttribute('aria-pressed', el('showLabels').checked);
  el('labels').hidden = !view || !el('showLabels').checked;
  wake();
}
el('tags').onclick = () => {
  el('showLabels').checked = !el('showLabels').checked;
  tags();
};
el('showLabels').onchange = tags;
el('showCity').onchange = () => {
  const show = el('showCity').checked;
  remember({ city: show });
  stage.classList.toggle('has-city', !!view && show);
  view?.setCity(show);
  wake();
};
if (el('themeMode')) {
  el('themeMode').onchange = () => {
    const theme = el('themeMode').value;
    remember({ theme });
    applyTheme(theme);
  };
}
if (el('showSimTasks')) {
  el('showSimTasks').onchange = () => {
    remember({ showSim: el('showSimTasks').checked });
    frame = readFrame(seconds);
    syncModeBadge();
    ui.refresh(frame);
    wake();
  };
}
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
document.addEventListener('keydown', (e) => {
  if (
    e.defaultPrevented ||
    e.isComposing ||
    e.metaKey ||
    e.ctrlKey ||
    e.altKey ||
    e.target.isContentEditable ||
    e.target.closest('input,select,textarea')
  )
    return;
  const stageFocus = e.target === canvas || e.target === document.body;
  if (e.key === ' ' && stageFocus) {
    e.preventDefault();
    if (!e.repeat) el('pause').click();
    return;
  }
  if (!view || (e.key.startsWith('Arrow') && !stageFocus)) return;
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
  if (args) {
    e.preventDefault();
    move(...args);
  }
});
canvas.onwheel = (e) => {
  e.preventDefault();
  move('zoom', Math.exp(-Math.sign(e.deltaY) * 0.093), e.offsetX, e.offsetY);
};
let drag;
const pointers = new Map();
function cancelDrag() {
  pointers.clear();
  drag = null;
  canvas.classList.remove('drag');
}
function pinch() {
  const [a, b] = pointers.values();
  return { distance: Math.max(1, Math.hypot(b.x - a.x, b.y - a.y)), x: (b.x + a.x) / 2, y: (b.y + a.y) / 2 };
}
canvas.onpointerdown = (e) => {
  if (pointers.size >= 2) return;
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, { x: e.offsetX, y: e.offsetY });
  if (pointers.size === 2) {
    drag = null;
    return;
  }
  drag = { x: e.offsetX, y: e.offsetY, distance: 0, rotate: e.button === 2 || e.shiftKey };
  el('tooltip').hidden = true;
};
canvas.oncontextmenu = (e) => e.preventDefault();
canvas.onpointermove = (e) => {
  if (!view) return;
  if (pointers.size === 2 && pointers.has(e.pointerId)) {
    const prev = pinch();
    pointers.set(e.pointerId, { x: e.offsetX, y: e.offsetY });
    const next = pinch();
    move('zoom', next.distance / prev.distance, prev.x, prev.y);
    move('pan', 0, next.x - prev.x, next.y - prev.y);
    return;
  }
  if (!e.isPrimary || (pointers.size && !drag)) return;
  const x = e.offsetX,
    y = e.offsetY;
  if (drag) {
    pointers.set(e.pointerId, { x, y });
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
      const realFirst = isRealFirstMode(frame, Boolean(el('showSimTasks')?.checked));
      const cloudVisual = cloudRoleVisual(frame);
      const engCue = frame.engStatus?.ciState === 'RUNNING' &&
        (agent.id === 13 ? 'GitHub CI · 執行中' : agent.id === 11 && frame.engStatus.auditState === 'RUNNING' ? '資安與驗證閘門 · 執行中' : null);
      const status = document.createElement('span');
      status.textContent = agent.monitor
        ? agent.monitor.label
        : cloudVisual?.role?.member.id === agent.id && cloudVisual.cue
          ? cloudVisual.cue
          : engCue ?? (realFirst ? realMemberStatus(agent, frame).text : '模擬活動 · ' + stateName[agent.state]);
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
  if (drag && pointers.has(e.pointerId) && drag.distance <= 4 && !drag.rotate && view)
    ui.show(view.pick(e.offsetX, e.offsetY));
};
canvas.onlostpointercapture = canvas.onpointercancel = (e) => {
  if (pointers.delete(e.pointerId)) {
    drag = null;
    canvas.classList.remove('drag');
  }
};
// Navigation can paint before the deferred module graph has loaded. Enable
// it once the inspector has handlers, independently of the WebGL imports.
for (const button of document.querySelectorAll('nav button')) button.disabled = false;
frame = readFrame(seconds);
updatePause();
start();

const quantConnected = connectQuant((lines, expired = null, weekly = null) => {
  expiredQuant = expired;
  quant = lines;
  quantWeekly = weekly;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
}, launch.quant ?? '');
const weeklyConnected = connectWeeklyStatus(next => {
  cloudWeekly = next;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
}, launch.weekly ?? '', cloudMode);
const engConnected = connectEngStatus(next => {
  engStatus = next;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
  wake();
}, launch.eng ?? '');
const compassConnected = connectMacroStatus(next => {
  macroCompass = next;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
  wake();
}, launch.compass ?? '', cloudMode);
const opsConnected = connectOpsStatus(next => {
  opsStatus = next;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
  wake();
}, launch.ops ?? '');
const croConnected = connectCroStatus(next => {
  croStatus = next;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
  wake();
}, launch.cro ?? '', cloudMode);
const shadowConnected = connectShadowStatus(next => {
  shadowStatus = next;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
  wake();
}, launch.shadow ?? '', cloudMode);
const cloudTasksConnected = connectCloudTasks((nextTasks, nextReviews = null, nextMeeting = null) => {
  cloudTasks = nextTasks;
  if (!nextTasks) followedTask = seatedTask = null;
  cloudReviews = nextReviews;
  meetingReplayCtrl.suspend(document.hidden);
  meetingReplayCtrl.sync(followedTask && nextMeeting?.task_id !== followedTask ? null : nextMeeting, el('reduced').checked || Boolean(seatedTask && seatedTask === nextMeeting?.task_id));
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
  wake();
}, launch.cloudTasks ?? '', control => {
  cloudTasksControl = control;
}, cloudMode);
const twCloseConnected = connectTwClose(next => {
  cloudMonitor = next;
  el('tooltip').hidden = true;
  sampleTime = -1;
  frame = readFrame(seconds);
  syncModeBadge();
  ui.refresh(frame);
  wake();
}, launch.twClose ?? '');
if (launch.initialView === 'macro') ui.show({ kind: 'room', id: 'macro' });
else if (launch.initialView === 'quant' && (quantConnected || weeklyConnected)) ui.show({ kind: 'room', id: 'quant' });
else if (launch.initialView === 'eng' && engConnected) ui.show({ kind: 'room', id: 'eng' });
else if (launch.initialView === 'ops' && opsConnected) ui.show({ kind: 'room', id: 'ops' });
else if (launch.initialView === 'risk' && croConnected) ui.show({ kind: 'room', id: 'risk' });
else if (launch.initialView === 'audit' && shadowConnected) ui.show({ kind: 'room', id: 'audit' });
else if (launch.initialView === 'tasks' && cloudTasksConnected) ui.show({ kind: 'tasks', tab: 'aos' });
else if (launch.initialView === 'monitor' && twCloseConnected) ui.show({ kind: 'agent', id: monitorId });
void compassConnected;
