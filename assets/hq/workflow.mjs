// Local fixture decisions only. Every label comes from the bundled role catalog.
import { sample, snapshot, staff } from './office.mjs';

export const reasons = Object.freeze(['補齊缺漏項目', '釐清不一致的內容', '依驗收重點重新核對']);
const pending = 'Awaiting approval';
const inRange = (items, i) => Number.isInteger(i) && i >= 0 && i < items.length;
const validTime = (t) => Number.isFinite(t) && t >= 0 && t <= Number.MAX_SAFE_INTEGER / 100;
const canSubmit = (a) => a.revision > 0 && ['Working', 'Reviewing'].includes(a.state);
export function actions(a) {
  if (a.state === pending) return ['approve', 'return', 'assign'];
  if (a.state === 'Blocked') return ['resolve', 'assign'];
  return canSubmit(a) ? ['submit', 'assign'] : ['assign'];
}

function validCommand(person, cmd) {
  if (
    !cmd ||
    !validTime(cmd.at) ||
    !Number.isSafeInteger(cmd.serial) ||
    cmd.serial <= 0 ||
    !inRange(person.jobs, cmd.job)
  )
    return false;
  if (cmd.kind === 'return') return inRange(reasons, cmd.reason);
  if (cmd.kind === 'resolve') return !!person.block && cmd.job === 0;
  return ['approve', 'assign', 'submit'].includes(cmd.kind);
}

// Allow time for an inter-floor conversation before automatic review.
export const assignmentDuration = (id, serial) => 38 + ((id * 17 + serial * 13) % 6);

function project(person, record, t, wall = null) {
  if (!record) return sample(person, t, wall);
  const { history, stopped } = record;
  const original = sample(person, stopped);
  const recent = [...original.recent];
  let progress;
  for (const [i, cmd] of history.entries()) {
    const { kind, job, at, serial, reason } = cmd;
    const age = (history[i + 1]?.at ?? t) - at;
    const { title: task, check } = person.jobs[job];
    function add(state, note, delay = 0) {
      recent.unshift(
        Object.freeze({ id: person.id, at: at + delay, state, task, note, serial, kind: delay ? 'auto' : kind })
      );
    }
    if (kind === 'approve') {
      add('Completed', '已核准並結案');
      progress = 100;
    } else if (kind === 'submit') {
      add(pending, '已手動送審');
      progress = 98;
    } else {
      const newTask = kind === 'assign';
      const duration = newTask ? (cmd.legacy ? 16 : assignmentDuration(person.id, serial)) : 8;
      const start = newTask ? 0 : 60;
      add(
        'Working',
        newTask
          ? '已指派新任務'
          : kind === 'return'
            ? '退回修改 · ' + reasons[reason]
            : person.block.remedy + '，繼續處理'
      );
      progress = Math.floor(start + ((85 - start) * age) / duration);
      if (age >= duration) {
        add('Reviewing', check, duration);
        progress = 85 + Math.floor((13 * (age - duration)) / 6);
      }
      if (age >= duration + 6) {
        add(pending, kind === 'return' ? '已完成修正，再次送審' : '已完成覆核，送交核准', duration + 6);
        progress = 98;
      }
    }
  }
  const last = history.at(-1);
  return Object.freeze({
    ...original,
    state: recent[0].state,
    progress,
    task: recent[0].task,
    job: last.job,
    assigned: record.assigned,
    assignmentId: record.assignmentId,
    revision: last.serial,
    recent: Object.freeze(recent.slice(0, 4)),
  });
}

// A bounded tab checkpoint. Discard unknown keys. Reject invalid IDs and non-monotone records.
// Keep only catalog indices, times and command kinds. No DOM text or account data.
function restore(text) {
  if (!text || text.length > 32768) return;
  try {
    const { seconds, records, roster } = JSON.parse(text);
    if (roster !== undefined && roster !== 2) return;
    if (!validTime(seconds) || !Array.isArray(records) || records.length > (roster ? staff.length : 17)) return;
    const byId = new Map();
    let serial = 0;
    for (const { id: old, stopped, history, assigned, assignmentId } of records) {
      // Liv left the employee roster. Elle and Sofia now occupy the open slots.
      if (!roster && old === 11) continue;
      const id = !roster && old === 14 ? 11 : !roster && old === 16 ? 14 : old;
      if (assigned !== undefined && (!validTime(assigned) || assigned > seconds)) return;
      if (
        !inRange(staff, id) ||
        byId.has(id) ||
        !validTime(stopped) ||
        !Array.isArray(history) ||
        !history.length ||
        history.length > 4
      )
        return;
      let prev = { at: stopped, serial: 0 };
      const clean = [];
      for (const cmd of history) {
        if (!validCommand(staff[id], cmd) || cmd.at < prev.at || cmd.at > seconds || cmd.serial <= prev.serial) return;
        const { kind, job, at, serial: n } = cmd;
        clean.push({
          kind,
          job,
          at,
          serial: n,
          legacy: (kind === 'assign' && (!roster || cmd.legacy === true)) || undefined,
          reason: kind === 'return' ? cmd.reason : undefined,
        });
        serial = Math.max(serial, n);
        prev = cmd;
      }
      byId.set(id, {
        id,
        stopped,
        history: clean,
        assignmentId:
          clean.findLast((c) => c.kind === 'assign')?.serial ??
          (Number.isSafeInteger(assignmentId) ? assignmentId : undefined),
        assigned: clean.findLast((c) => c.kind === 'assign')?.at ?? assigned,
      });
    }
    return { seconds, byId, serial };
  } catch {
    // A corrupt checkpoint starts a fresh simulation.
  }
}

export function simulation(saved) {
  const initial = restore(saved);
  const byId = initial?.byId ?? new Map();
  let serial = initial?.serial ?? 0;
  let latest = initial?.seconds ?? 0;
  function current(person, t, wall = null) {
    return project(person, byId.get(person.id), t, wall);
  }
  return {
    start: latest,
    read(t, wall = null) {
      if (t < latest) throw new RangeError('Cannot replay before the latest decision');
      return snapshot(t, (person, now) => current(person, now, wall));
    },
    act(t, selected, kind, choice, wall = null) {
      const id = selected?.id;
      if (!validTime(t) || t < latest || !inRange(staff, id)) return false;
      const person = staff[id];
      const a = current(person, t, wall);
      if (a.revision !== selected.revision || a.state !== selected.state || !actions(a).includes(kind)) return false;
      const job = kind === 'assign' ? choice : a.job;
      if (kind === 'assign' && job === a.job) return false;
      const cmd = { kind, job, at: t, serial: serial + 1, reason: kind === 'return' ? choice : undefined };
      if (!validCommand(person, cmd)) return false;
      const last = byId.get(id);
      const history = [...(last?.history ?? []), cmd].slice(-4);
      byId.set(id, {
        id,
        stopped: last?.stopped ?? t,
        history,
        assignmentId: kind === 'assign' ? cmd.serial : last?.assignmentId,
        assigned: kind === 'assign' ? t : last?.assigned,
      });
      serial++;
      latest = t;
      return true;
    },
    save(seconds) {
      return JSON.stringify({ roster: 2, seconds, records: [...byId.values()] });
    },
  };
}
