const taipeiDay = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });
const uuid4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const kinds = new Set(['HOLDINGS', 'TW_CLOSE', 'DAILY']);
const statuses = new Set(['QUEUED', 'RUNNING', 'DELIVERED', 'PARTIAL', 'BLOCKED', 'UNAVAILABLE', 'INTERRUPTED']);
const parseIso = value => typeof value === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? Date.parse(value) : NaN;

export function cloudTasksSummary(data, now = Date.now()) {
  if (!data || typeof data !== 'object' || Array.isArray(data) ||
      Object.keys(data).sort().join() !== 'sent,tasks,version' ||
      data.version !== 'AOS_CLOUD_TASKS_V1' ||
      !Number.isSafeInteger(data.sent) || data.sent > now || now - data.sent > 15000 ||
      !Array.isArray(data.tasks) || data.tasks.length > 20) return null;
  const today = taipeiDay.format(now);
  const seen = new Set();
  const tasks = [];
  for (const row of data.tasks) {
    if (!row || typeof row !== 'object' || Array.isArray(row)) return null;
    const hasRisk = Object.hasOwn(row, 'risk_status');
    const risk_status = hasRisk ? row.risk_status : null;
    const expectedKeys = hasRisk ? 'day,finished_at,kind,queued_at,request_id,risk_status,started_at,status'
      : 'day,finished_at,kind,queued_at,request_id,started_at,status';
    if (Object.keys(row).sort().join() !== expectedKeys) return null;
    const { request_id, kind, day, queued_at, started_at, finished_at, status } = row;
    const queuedMs = parseIso(queued_at);
    const startedMs = started_at === null ? null : parseIso(started_at);
    const finishedMs = finished_at === null ? null : parseIso(finished_at);
    const unfinished = status === 'QUEUED' || status === 'RUNNING' || status === 'INTERRUPTED';
    if (!uuid4.test(request_id) || seen.has(request_id) || !kinds.has(kind) || !statuses.has(status) ||
        (status === 'PARTIAL' && kind !== 'DAILY') ||
        (risk_status !== null && (kind === 'TW_CLOSE' || !['DELIVERED', 'PARTIAL'].includes(status) ||
          !['ALERT', 'NORMAL', 'DISABLED', 'UNVERIFIED'].includes(risk_status))) ||
        typeof day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(day) || day > today ||
        new Date(day).toISOString().slice(0, 10) !== day ||
        !Number.isFinite(queuedMs) ||
        (started_at !== null && (!Number.isFinite(startedMs) || startedMs < queuedMs)) ||
        (unfinished ? finished_at !== null : (!Number.isFinite(finishedMs) || finishedMs < (startedMs ?? queuedMs)))) {
      return null;
    }
    seen.add(request_id);
    tasks.push({ request_id, kind, day, queued_at, started_at, finished_at, status, risk_status });
  }
  return { sent: data.sent, tasks };
}

export function connectCloudTasks(update) {
  const key = location.hash.slice(1);
  if (!/^cloud-tasks-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(key)) return false;
  history.replaceState(history.state, '', location.pathname + location.search);
  if (!window.BroadcastChannel) return false;
  const channel = new BroadcastChannel(key);
  let last = 0, expiry;
  const poll = setInterval(() => channel.postMessage('READ'), 5000);
  function stop() {
    clearInterval(poll);
    clearTimeout(expiry);
    channel.close();
    update(null);
    window.removeEventListener('pagehide', stop);
  }
  channel.onmessage = ({ data }) => {
    const parsed = cloudTasksSummary(data, Date.now());
    if (!parsed || parsed.sent <= last) return stop();
    last = parsed.sent;
    clearTimeout(expiry);
    expiry = setTimeout(stop, last + 15001 - Date.now());
    update(parsed);
  };
  expiry = setTimeout(stop, 15000);
  window.addEventListener('pagehide', stop);
  channel.postMessage('READ');
  return true;
}
