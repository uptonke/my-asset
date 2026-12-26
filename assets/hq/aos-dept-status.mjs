const roles = ['CIO', 'CRO', 'AUDITOR'];
const phases = ['STANDBY', 'PREPARING', ...roles, 'REPORTING', 'COMPLETE', 'BLOCKED'];
const uuid = value => typeof value === 'string' &&
  /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(value);

export function createDeptReader() {
  let previous, confirmed = false;
  function unknown() {
    confirmed = false;
    return { state: 'UNKNOWN', active: null };
  }
  return async function read(file, now = Date.now()) {
    if (!(file instanceof Blob) || file.size > 1024) return unknown();
    let frame, raw;
    try {
      raw = await file.text();
      frame = JSON.parse(raw);
    } catch {
      return unknown();
    }
    if (!frame || JSON.stringify(frame) !== raw ||
        Object.keys(frame).sort().join() !== 'changed_at,dept,phase,run_id,seq,stream,updated_at,version' ||
        frame.version !== 'AOS_DEPT_STATUS_V1' || frame.dept !== 'research' ||
        !uuid(frame.stream) || !phases.includes(frame.phase) ||
        !(frame.phase === 'STANDBY' ? frame.run_id === null : uuid(frame.run_id)) ||
        ![now, frame.seq, frame.changed_at, frame.updated_at].every(n => Number.isSafeInteger(n) && n > 0) ||
        frame.changed_at > frame.updated_at || frame.updated_at > now || now - frame.updated_at > 15000)
      return unknown();
    if (previous) {
      if (previous.stream !== frame.stream || frame.seq < previous.seq ||
          frame.updated_at < previous.updated_at || frame.changed_at < previous.changed_at ||
          (frame.seq === previous.seq && JSON.stringify(previous) !== raw) ||
          (frame.run_id && frame.run_id === previous.run_id && frame.phase !== previous.phase &&
            (['COMPLETE', 'BLOCKED'].includes(previous.phase) ||
             phases.indexOf(frame.phase) < phases.indexOf(previous.phase)))) return unknown();
      if (frame.updated_at > previous.updated_at) confirmed = true;
    }
    previous = frame;
    if (!confirmed) return unknown();
    const state = frame.phase === 'BLOCKED' ? 'BLOCKED' :
      ['STANDBY', 'COMPLETE'].includes(frame.phase) ? 'STANDBY' : 'RUNNING';
    return { ...frame, state, active: roles.includes(frame.phase) ? frame.phase : null };
  };
}
