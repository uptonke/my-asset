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
