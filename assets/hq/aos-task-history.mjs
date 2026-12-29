const taipei = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });
const uuid = value => typeof value === 'string' &&
  /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(value);
const validTime = t => Number.isSafeInteger(t) && t > 0 && t <= 8640000000000000;

export async function readTaskHistory(file, dept, now = Date.now()) {
  if (!(file instanceof Blob) || file.size > 8192 || dept?.version !== 'AOS_DEPT_STATUS_V1' ||
      dept.dept !== 'research' || !uuid(dept.stream) || !uuid(dept.run_id) ||
      ![now, dept.updated_at, dept.changed_at].every(validTime) ||
      dept.changed_at > dept.updated_at || dept.updated_at > now || now - dept.updated_at > 15000) return null;
  const day = taipei.format(now);
  try {
    const raw = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
    const { tasks } = JSON.parse(raw);
    if (!Array.isArray(tasks) || !tasks.length || tasks.length > 20) return null;
    const requests = new Set(), runs = new Set(), rows = [];
    let end = 0;
    for (const { request_id, run_id, kind, started_at, finished_at, state } of tasks) {
      if (!uuid(run_id) || runs.has(run_id) || !['HOLDINGS', 'TW_CLOSE', 'DAILY'].includes(kind) ||
          (request_id === null ? kind !== 'DAILY' : !uuid(request_id) || requests.has(request_id)) ||
          !validTime(started_at) || started_at < end || taipei.format(started_at) !== day) return null;
      if (state === 'RUNNING') {
        if (finished_at !== null || rows.length !== tasks.length - 1) return null;
      } else {
        if (!['COMPLETE', 'BLOCKED'].includes(state) || !validTime(finished_at) ||
            finished_at < started_at || finished_at > dept.changed_at || taipei.format(finished_at) !== day) return null;
        end = finished_at;
      }
      requests.add(request_id);
      runs.add(run_id);
      rows.push({ request_id, run_id, kind, started_at, finished_at, state });
    }
    const last = rows.at(-1);
    if (last.run_id !== dept.run_id || last.started_at > dept.changed_at || taipei.format(dept.changed_at) !== day) return null;
    if (last.state === 'RUNNING') {
      if (dept.state !== 'RUNNING' || !['PREPARING', 'CIO', 'CRO', 'AUDITOR', 'REPORTING'].includes(dept.phase)) return null;
    } else if (last.finished_at !== dept.changed_at || last.state !== dept.phase ||
               dept.state !== (last.state === 'COMPLETE' ? 'STANDBY' : 'BLOCKED')) return null;
    const expected = { version: 'AOS_TASK_HISTORY_V1', stream: dept.stream, day, tasks: rows };
    return raw === JSON.stringify(expected) ? rows : null;
  } catch {
    return null;
  }
}
