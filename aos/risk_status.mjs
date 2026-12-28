const taipei = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' });
const states = new Set(['DISABLED', 'NORMAL', 'ALERT', 'UNVERIFIED']);

export async function readRiskStatus(file, dept, now = Date.now()) {
  if (dept?.state !== 'STANDBY' || dept.phase !== 'COMPLETE' || dept.version !== 'AOS_DEPT_STATUS_V1' ||
      dept.dept !== 'research' || !dept.stream || !dept.run_id || !(file instanceof Blob) || file.size > 512 ||
      ![now, dept.updated_at, dept.changed_at].every(t => Number.isSafeInteger(t) && t > 0 && t <= 8640000000000000) ||
      dept.changed_at > dept.updated_at || dept.updated_at > now || now - dept.updated_at > 15000) return null;
  const day = taipei.format(now);
  if (day !== taipei.format(dept.changed_at)) return null;
  try {
    const raw = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
    const { status } = JSON.parse(raw);
    if (!states.has(status)) return null;
    const expected = { version: 'AOS_RISK_STATUS_V1', stream: dept.stream, run_id: dept.run_id,
      changed_at: dept.changed_at, day, status };
    return raw === JSON.stringify(expected) ? status : null;
  } catch {
    return null;
  }
}
