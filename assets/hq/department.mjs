import { createDeptReader } from './aos-dept-status.mjs';
import { readRiskStatus } from './aos-risk-status.mjs';
import { readTaskHistory } from './aos-task-history.mjs';
import { team } from './team.mjs';

const taipeiDay = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });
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

const notices = {
  WAITING: '待命，臺北時間 17:05 執行',
  RUNNING: '執行中',
  CLOSED: '今日休市',
  RETRY: '行情缺件或逾時，18:35 補試',
  DELIVERED: '已送至私人終端機',
  PARTIAL: '已送出，晨報缺件或過期',
  DENIED: '已暫停，請核對定期監控授權與登入',
  BUSY: '持有人操作中，請核對授權後手動執行',
  BLOCKED: '受阻，請核對來源、帳本與設定',
  UNAVAILABLE: '行情缺件或逾時，今日不再重試',
  INTERRUPTED: '執行中斷，請人工確認是否收到',
};

export async function dailyNotice(file, frame, now = Date.now()) {
  if (!(file instanceof Blob) || file.size > 256 || !frame?.stream || frame.state === 'UNKNOWN') return null;
  try {
    const raw = await file.text();
    const item = JSON.parse(raw);
    if (JSON.stringify(item) !== raw || Object.keys(item).length !== 4 ||
        item.version !== 'AOS_DAILY_MONITOR_V1' || item.stream !== frame.stream ||
        item.day !== new Date(now + 28800000).toISOString().slice(0, 10) ||
        typeof item.status !== 'string' || !Object.hasOwn(notices, item.status)) return null;
    return notices[item.status];
  } catch {
    return null;
  }
}

export function departmentText(status) {
  const label = teamStatus(status);
  if (!status || status.state === 'UNKNOWN' || status.daily === undefined) return label;
  return label + ' · 自動日報｜' + (status.daily ?? '狀態無法核對');
}

function teamStatus(status) {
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
  function start(directory, autoDaily = false) {
    if (current?.directory === directory) return;
    stop();
    const session = { directory };
    current = session;
    let read = createDeptReader();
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
      const daily = autoDaily ? await dailyNotice(await snapshot('daily.json'), status) : undefined;
      if (current !== session) return;
      const riskRead = status.state === 'STANDBY' && status.phase === 'COMPLETE'
        ? await readRiskStatus(await snapshot('risk.json'), status)
        : null;
      if (current !== session) return;
      const tasksRead = status.state !== 'UNKNOWN' && status.run_id
        ? await readTaskHistory(await snapshot('tasks.json'), status)
        : null;
      if (current !== session) return;
      const now = Date.now();
      const freshDay = status.updated_at <= now && now - status.updated_at <= 15000 &&
        taipeiDay.format(now) === taipeiDay.format(status.changed_at);
      const risk = riskRead && freshDay ? riskRead : null;
      const tasks = tasksRead && freshDay ? tasksRead : null;
      clearTimeout(expiry);
      const ttl = status.state === 'UNKNOWN' ? 0 : status.updated_at + 15001 - now;
      if (ttl > 0) {
        update({ ...status, inbox, daily, risk, tasks });
        expiry = setTimeout(() => {
          if (current !== session) return;
          read = createDeptReader();
          update(unknown);
        }, ttl);
      } else {
        if (status.state !== 'UNKNOWN') read = createDeptReader();
        update(unknown);
      }
      poll = setTimeout(refresh, 1000);
    }
    refresh();
  }
  return { start, stop, get connected() { return !!current; } };
}
