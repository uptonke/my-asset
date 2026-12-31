import { readAosRun } from './aos-reader.mjs';
import { staff } from './office.mjs';

export const monitorId = staff.find(a => a.role === '營運專員').id;
export const unknown = Object.freeze({ label: '狀態未知', live: false, run: null });

function check(ok) {
  if (!ok) throw new Error('EVENT_LOG_INVALID');
}

export async function readMonitor(file, connected, now = Date.now()) {
  check(file.size <= 512 * 1024);
  const data = JSON.parse(await file.text());
  const { state, runId, at } = data;
  check(data.version === 'HQ_TWSE_V1' && Number.isSafeInteger(at) &&
    ['idle', 'running', 'stopped'].includes(state));
  const live = connected && state !== 'stopped' && at <= now && now - at <= 15000;
  let run = null;
  if (data.run) {
    check(data.run.runId === runId);
    const files = new Map();
    for (const [name, key] of [['events.jsonl', 'events'], ['response.json', 'response'], ['brief.md', 'brief']]) {
      if (data.run[key] !== undefined) {
        const bytes = Uint8Array.from(atob(data.run[key]), c => c.charCodeAt(0));
        files.set(name, new Blob([bytes]));
      }
    }
    run = await readAosRun({ files, runId, pin: data.run.pin, observing: live && state === 'running' });
    check(run.mode === 'PUBLIC_FETCH');
    if (state === 'running') check(run.status === (live ? 'RUNNING' : 'INTERRUPTED'));
    if (state === 'idle') check(['FAILED', 'COMPLETED'].includes(run.status));
  } else {
    check(state !== 'running' && runId === null);
  }
  if (connected && !live && state === 'running') return unknown;
  const label = live ? (state === 'running' ? '真實執行中' : '真實待命') :
    !connected && run ? '紀錄回放' : '狀態未知';
  return Object.freeze({ label, live, at, run, pin: data.run?.pin });
}

export function projectMonitor(sample, monitor) {
  const agents = [...sample.agents];
  const running = monitor.live && monitor.run?.status === 'RUNNING';
  agents[monitorId] = Object.freeze({
    ...staff[monitorId], monitor, task: '證交所公開市場監控', assigned: null, revision: 0,
    state: running ? 'Working' : 'Idle', recent: Object.freeze([]),
  });
  const events = agents.flatMap(a => a.recent)
    .sort((a, b) => b.at - a.at || b.serial - a.serial).slice(0, 40);
  return { agents: Object.freeze(agents), events: Object.freeze(events) };
}

export function monitorConnection(update) {
  let timer, expiry, firstAt, lastAt, generation = 0;
  function stop() {
    generation++;
    lastAt = undefined;
    firstAt = undefined;
    clearTimeout(timer);
    clearTimeout(expiry);
    update(unknown);
  }
  async function load(file, handle, id) {
    try {
      const next = await readMonitor(file, !!handle);
      if (id !== generation) return;
      if (handle && next.live) {
        firstAt ??= next.at;
        if (next.at === firstAt && lastAt === undefined) return;
        if (next.at === lastAt) return;
        check(next.at > (lastAt ?? firstAt));
        lastAt = next.at;
      } else {
        firstAt = lastAt = undefined;
      }
      clearTimeout(expiry);
      update(next);
      if (next.live) expiry = setTimeout(() => update(unknown), Math.max(0, next.at + 15001 - Date.now()));
    } catch {
      if (id === generation) {
        clearTimeout(expiry);
        firstAt = lastAt = undefined;
        update({ ...unknown, label: '資料不可驗證' });
      }
    }
  }
  async function watch(handle, id) {
    try {
      const file = await handle.getFile();
      if (id !== generation) return;
      await load(file, handle, id);
      if (id === generation) timer = setTimeout(() => watch(handle, id), 1000);
    } catch {
      if (id === generation) stop();
    }
  }
  return {
    stop,
    async connect() {
      try {
        const [handle] = await window.showOpenFilePicker({ multiple: false,
          types: [{ description: 'AOS 公開監控 hq.json', accept: { 'application/json': ['.json'] } }] });
        stop();
        await watch(handle, generation);
      } catch (error) {
        if (error.name !== 'AbortError') stop();
      }
    },
    replay(file) {
      stop();
      return load(file, null, generation);
    },
  };
}

const taipeiDay = ms => new Date(ms + 8 * 3600000).toISOString().slice(0, 10);
const taipeiMinutes = ms => {
  const d = new Date(ms + 8 * 3600000);
  return d.getUTCHours() * 60 + d.getUTCMinutes();
};
// aos-tw-close-daily.yml primary schedule is 16:30 Taipei (backup 18:00).
const TW_CLOSE_SCHEDULE_MINUTES = 16 * 60 + 30;
const sha256Re = /^[0-9a-f]{64}$/;
const dayRe = /^\d{4}-\d{2}-\d{2}$/;
const twCloseKeyRe = /^twclose-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function priorDayCloudMonitor(date, now) {
  const yesterday = taipeiDay(now - 86400000);
  if (date === yesterday && taipeiMinutes(now) < TW_CLOSE_SCHEDULE_MINUTES) {
    return Object.freeze({
      label: '尚未到今日盤後 · 最近 ' + date,
      live: false,
      cloud: true,
      run: null,
      at: null,
      day: date,
      status: 'PENDING_CLOSE',
      pin: null,
    });
  }
  return Object.freeze({
    label: '今日盤後未交付 · 已過期 ' + date,
    live: false,
    cloud: true,
    run: null,
    at: null,
    day: date,
    status: 'EXPIRED',
    pin: null,
  });
}

export function cloudMonitorState(row, now = Date.now()) {
  const today = taipeiDay(now);
  if (row === null) {
    return Object.freeze({
      label: '今日雲端尚未交付',
      live: false,
      cloud: true,
      run: null,
      at: null,
      day: null,
      status: 'MISSING',
      pin: null,
    });
  }
  if (!row || typeof row !== 'object' || Array.isArray(row)) return null;
  const keys = Object.keys(row).sort().join();
  if (keys === 'expired') {
    if (typeof row.expired !== 'string' || !dayRe.test(row.expired)) return null;
    const ms = Date.parse(row.expired + 'T00:00:00+08:00');
    return Number.isFinite(ms) && taipeiDay(ms) === row.expired && row.expired < today
      ? priorDayCloudMonitor(row.expired, now)
      : null;
  }
  if (keys !== 'at,day,pin,status,version' || row.version !== 'AOS_TW_CLOSE_STATUS_V1' ||
      typeof row.day !== 'string' || !dayRe.test(row.day) ||
      !['PUBLISHED', 'NO_PUBLICATION'].includes(row.status) ||
      !Number.isSafeInteger(row.at) || row.at <= 0 || row.at > now ||
      taipeiDay(row.at) !== row.day ||
      typeof row.pin !== 'string' || !sha256Re.test(row.pin)) return null;
  if (row.day < today) return priorDayCloudMonitor(row.day, now);
  if (row.day > today) return null;
  return Object.freeze({
    label: row.status === 'PUBLISHED' ? '雲端已發布' : '雲端休市・無發布',
    live: true,
    cloud: true,
    run: null,
    at: row.at,
    day: row.day,
    status: row.status,
    pin: row.pin,
  });
}

export function connectTwClose(update, initialKey = null) {
  const key = initialKey === null ? location.hash.slice(1) : initialKey;
  if (!twCloseKeyRe.test(key)) return false;
  if (initialKey === null) history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let timer, midnightTimer;
  function stop() {
    clearTimeout(timer);
    clearTimeout(midnightTimer);
    channel.close();
    update(null);
    window.removeEventListener('pagehide', stop);
  }
  function request() {
    channel.postMessage('READ');
    timer = setTimeout(stop, 20000);
  }
  channel.onmessage = ({ data }) => {
    clearTimeout(timer);
    clearTimeout(midnightTimer);
    if (!data || typeof data !== 'object' || !Object.hasOwn(data, 'row')) return stop();
    const state = cloudMonitorState(data.row, Date.now());
    if (!state) {
      update(Object.freeze({ label: '雲端狀態無法核對', live: false, cloud: true, run: null, at: null, day: null, status: 'UNVERIFIED', pin: null }));
    } else {
      update(state);
      if (state.live && state.day) {
        const midnight = Date.parse(state.day + 'T16:00:00Z');
        if (midnight > Date.now()) {
          midnightTimer = setTimeout(() => update(priorDayCloudMonitor(state.day, midnight)), midnight - Date.now());
        }
      }
    }
    timer = setTimeout(request, 60000);
  };
  window.addEventListener('pagehide', stop);
  request();
  return true;
}
