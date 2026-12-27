import { createDeptReader } from './aos-dept-status.mjs';
import { team } from './team.mjs';

const unknown = Object.freeze({ state: 'UNKNOWN', active: null });
const phases = {
  STANDBY: '持有人服務待命',
  PREPARING: '正在準備資料',
  CIO: 'Noah 正在分析持倉',
  CRO: 'Aria 正在檢視風險',
  AUDITOR: 'Ravi 正在獨立複核',
  REPORTING: '複核通過，正在產出本機報告',
  BLOCKED: '本次研究受阻',
};

export function researchStep(previous, next) {
  if (!next.active || !previous?.active || previous.stream !== next.stream || previous.run_id !== next.run_id)
    return next;
  if (previous.active === next.active) return { ...next, handoff: previous.handoff };
  const index = team.findIndex(role => role.actor === next.active);
  if (index < 1 || team[index - 1].actor !== previous.active) return next;
  return { ...next, handoff: { from: team[index - 1].member, to: team[index].member } };
}

export function departmentText(status) {
  if (!status) return '尚未連接持有人服務';
  if (status.state === 'UNKNOWN') return '研究團隊 · 狀態未知';
  if (status.phase === 'COMPLETE') {
    const time = new Date(status.changed_at).toLocaleString('zh-TW', { timeZone: 'Asia/Taipei', hour12: false });
    return 'LIVE · 團隊待命 · 最近完成（臺北）' + time + ' · 報告請至本機終端機查看';
  }
  if (status.handoff) {
    const { from, to } = status.handoff;
    return 'LIVE · ' + from.name.split(' ')[0] + ' → ' + to.name.split(' ')[0] + ' · ' + phases[status.phase];
  }
  return 'LIVE · ' + phases[status.phase];
}

export function projectTeam(sample, status) {
  if (!status) return sample;
  const agents = [...sample.agents];
  const live = status.state !== 'UNKNOWN';
  for (const { actor, member, focus } of team) {
    const working = live && actor === status.active;
    const label = !live ? '狀態未知' : working ? '真實執行中' : '真實待命';
    agents[member.id] = Object.freeze({
      ...member, department: true, monitor: { live, label }, task: focus,
      state: working ? 'Working' : 'Idle', assigned: null, revision: 0, recent: [],
    });
  }
  return { ...sample, agents };
}

export async function readInbox(file, frame) {
  if (!(file instanceof Blob) || file.size > 512 || !frame?.stream || frame.state === 'UNKNOWN') return null;
  try {
    const raw = await file.text();
    const item = JSON.parse(raw);
    const status = frame.phase === 'COMPLETE' ? 'AWAITING_REVIEW' : frame.phase === 'BLOCKED' ? 'BLOCKED' : 'EMPTY';
    if (!item || JSON.stringify(item) !== raw || Object.keys(item).length !== 5 ||
        item.version !== 'AOS_OWNER_INBOX_V1' || item.stream !== frame.stream ||
        item.run_id !== frame.run_id || item.changed_at !== frame.changed_at || item.status !== status) return null;
    return status;
  } catch {
    return null;
  }
}

export function departmentConnection(update) {
  let current, poll, expiry;
  function stop() {
    if (!current) return;
    current = null;
    clearTimeout(poll);
    clearTimeout(expiry);
    update(unknown);
  }
  function start(directory) {
    if (current?.directory === directory) return;
    stop();
    const session = { directory };
    current = session;
    const read = createDeptReader();
    update(unknown);
    async function snapshot(name) {
      try {
        return await (await directory.getFileHandle(name)).getFile();
      } catch {
        return null;
      }
    }
    async function refresh() {
      const status = await read(await snapshot('dept.json'));
      if (current !== session) return;
      const inbox = status.state === 'UNKNOWN' ? null : await readInbox(await snapshot('inbox.json'), status);
      if (current !== session) return;
      clearTimeout(expiry);
      const ttl = status.state === 'UNKNOWN' ? 0 : status.updated_at + 15001 - Date.now();
      if (ttl > 0) {
        update({ ...status, inbox });
        expiry = setTimeout(() => update(unknown), ttl);
      } else update(unknown);
      poll = setTimeout(refresh, 1000);
    }
    refresh();
  }
  return { start, stop, get connected() { return !!current; } };
}
