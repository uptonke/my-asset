export function meetingReplay(task, row) {
  if (!task || !row || Object.keys(row).sort().join() !== 'day,kind,offsets_us,schema_version,task_id' ||
      row.schema_version !== 'AOS_MEETING_V1' || row.task_id !== task.request_id ||
      typeof row.task_id !== 'string' || !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(row.task_id) ||
      row.kind !== task.kind || !['HOLDINGS','DAILY','TW_CLOSE'].includes(row.kind) ||
      row.day !== task.day || typeof row.day !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(row.day) ||
      !(task.status === 'DELIVERED' || (task.status === 'PARTIAL' && task.kind === 'DAILY'))) return null;
  const times = row.offsets_us;
  if (!Array.isArray(times) || times.length !== 4 || times[0] !== 0 ||
      Object.keys(times).join() !== '0,1,2,3' ||
      times.some((t, i) => !Number.isInteger(t) || t >= 900000000 || (i && t < times[i-1]))) return null;
  const [start, risk, audit, end] = times;
  return [
    { offset_us: start, type: 'START' },
    { offset_us: start, type: 'JOIN', actor: 'CIO' },
    { offset_us: risk, type: 'SUBMIT', actor: 'CIO' },
    { offset_us: risk, type: 'JOIN', actor: 'CRO' },
    { offset_us: audit, type: 'SUBMIT', actor: 'CRO' },
    { offset_us: audit, type: 'JOIN', actor: 'AUDITOR' },
    { offset_us: audit, type: 'HANDOFF', actor: 'CIO', to: 'AUDITOR' },
    { offset_us: audit, type: 'HANDOFF', actor: 'CRO', to: 'AUDITOR' },
    { offset_us: end, type: 'SUBMIT', actor: 'AUDITOR' },
    { offset_us: end, type: 'END' }
  ].map((event, i) => ({ task_id: row.task_id, seq: i + 1, ...event }));
}
