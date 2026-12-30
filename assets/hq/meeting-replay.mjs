import { team } from './team.mjs';

const actorMap = new Map(team.map(role => [role.actor, role]));

export const taskKindLabels = Object.freeze({
  HOLDINGS: '持倉分析',
  TW_CLOSE: '台股盤後分析',
  DAILY: '個人研究日報',
});

export function formatOffsetUs(us) {
  if (!Number.isInteger(us) || us < 0) return '—';
  if (us < 1000) return '+' + us + ' µs';
  if (us < 1000000) return '+' + (us / 1000).toFixed(2) + ' ms';
  return '+' + (us / 1000000).toFixed(2) + ' s';
}

export function resolveReplayActor(actor) {
  if (typeof actor !== 'string') return null;
  const role = actorMap.get(actor);
  if (!role?.member) return null;
  return { actor: role.actor, label: role.label, member: role.member };
}

export function normalizeReplayEvents(events) {
  if (!Array.isArray(events)) return [];
  const seen = new Set();
  const list = [];
  for (const event of events) {
    if (!event || typeof event !== 'object' || typeof event.task_id !== 'string' ||
        !Number.isInteger(event.seq) || event.seq < 1) continue;
    const key = event.task_id + ':' + event.seq;
    if (seen.has(key)) continue;
    seen.add(key);
    list.push({ ...event });
  }
  list.sort((a, b) => a.seq - b.seq);
  return list;
}

const actorDisplayNames = {
  CIO: 'CIO',
  CRO: 'CRO',
  AUDITOR: '稽核',
};

export function describeReplayEvent(event) {
  const actor = typeof event?.actor === 'string' ? event.actor : null;
  const to = typeof event?.to === 'string' ? event.to : null;
  const resolved = resolveReplayActor(actor);
  const resolvedTo = resolveReplayActor(to);
  const actorTag = actor ? (actorDisplayNames[actor] ?? actor) : '';
  let text = '';
  if (event?.type === 'START') text = '協作開始';
  else if (event?.type === 'END') text = '協作結束';
  else if (event?.type === 'JOIN') text = (actorTag || '未知角色') + ' 參與';
  else if (event?.type === 'SUBMIT') {
    text = actor === 'AUDITOR' ? '稽核提交重現結果' : (actorTag || '未知角色') + ' 提交結果';
  } else if (event?.type === 'HANDOFF') {
    text = (actor || '未知角色') + ' 交給 ' + (to || '未知角色');
  } else {
    text = String(event?.type ?? 'EVENT');
  }
  return {
    task_id: event.task_id,
    seq: event.seq,
    offset_us: event.offset_us,
    offsetText: formatOffsetUs(event.offset_us),
    type: event.type,
    actor,
    to,
    text,
    member: resolved?.member ?? null,
    actorLabel: resolved?.label ?? null,
    toMember: resolvedTo?.member ?? null,
    isSubmit: event.type === 'SUBMIT',
    isHandoff: event.type === 'HANDOFF',
  };
}

function buildState(meeting, events, stepIndex, playing) {
  const boundedIndex = Math.max(0, Math.min(events.length - 1, stepIndex));
  const currentEvent = events[boundedIndex] ?? null;
  const joined = [];
  const joinedSet = new Set();
  for (let i = 0; i <= boundedIndex; i++) {
    const ev = events[i];
    if (ev.type === 'JOIN' && ev.actor && !joinedSet.has(ev.actor)) {
      joinedSet.add(ev.actor);
      joined.push(ev.actor);
    }
  }
  let submitting = null;
  let handoff = null;
  if (playing && currentEvent) {
    if (currentEvent.type === 'SUBMIT') {
      const resolved = resolveReplayActor(currentEvent.actor);
      submitting = {
        actor: currentEvent.actor,
        member: resolved?.member ?? null,
        label: resolved?.label ?? currentEvent.actor,
      };
    } else if (currentEvent.type === 'HANDOFF') {
      const from = resolveReplayActor(currentEvent.actor);
      const to = resolveReplayActor(currentEvent.to);
      if (from?.member && to?.member) {
        handoff = { from: from.member, to: to.member, actor: currentEvent.actor, toActor: currentEvent.to };
      }
    }
  }
  const durationUs = meeting.offsets_us[3];
  return Object.freeze({
    task_id: meeting.task_id,
    kind: meeting.kind,
    kindLabel: taskKindLabels[meeting.kind] ?? meeting.kind,
    day: meeting.day,
    status: meeting.status,
    partial: meeting.status === 'PARTIAL',
    offsets_us: Object.freeze([...meeting.offsets_us]),
    durationUs,
    durationText: formatOffsetUs(durationUs),
    events: Object.freeze(events),
    stepIndex: boundedIndex,
    currentEvent,
    playing,
    completed: !playing && boundedIndex >= events.length - 1,
    submitting,
    handoff,
    joined: Object.freeze(joined),
  });
}

export function createMeetingReplayController(onChange, options = {}) {
  const stepMs = Number.isInteger(options.stepMs) && options.stepMs > 0 ? options.stepMs : 1100;
  const timers = options.timers ?? globalThis;
  let currentKey = null;
  let currentMeeting = null;
  let currentEvents = [];
  let currentState = null;
  let timer = null;
  let suspended = false;

  function cancelTimer() {
    if (timer !== null) {
      timers.clearTimeout(timer);
      timer = null;
    }
  }

  function emit(next) {
    currentState = next;
    onChange?.(next);
  }

  function scheduleStep(nextIndex) {
    cancelTimer();
    if (suspended) return;
    timer = timers.setTimeout(() => {
      timer = null;
      if (!currentMeeting || !currentEvents.length) return;
      const isLast = nextIndex >= currentEvents.length - 1;
      emit(buildState(currentMeeting, currentEvents, nextIndex, !isLast));
      if (!isLast) scheduleStep(nextIndex + 1);
    }, stepMs);
  }

  function startPlayback(reduced = false) {
    cancelTimer();
    if (!currentMeeting || !currentEvents.length) {
      emit(null);
      return;
    }
    if (reduced || currentEvents.length <= 1) {
      emit(buildState(currentMeeting, currentEvents, currentEvents.length - 1, false));
      return;
    }
    emit(buildState(currentMeeting, currentEvents, 0, true));
    scheduleStep(1);
  }

  function clear() {
    cancelTimer();
    const hadState = currentState !== null || currentKey !== null;
    currentKey = null;
    currentMeeting = null;
    currentEvents = [];
    if (hadState) emit(null);
  }

  function sync(meeting, reduced = false) {
    if (!meeting || !Array.isArray(meeting.events) || !meeting.events.length) {
      clear();
      return;
    }
    const key = [
      meeting.task_id,
      meeting.kind,
      meeting.day,
      meeting.status,
      Array.isArray(meeting.offsets_us) ? meeting.offsets_us.join(',') : '',
    ].join('|');
    if (key === currentKey) return;
    cancelTimer();
    const normalized = normalizeReplayEvents(meeting.events).map(describeReplayEvent);
    if (!normalized.length) {
      clear();
      return;
    }
    currentKey = key;
    currentMeeting = meeting;
    currentEvents = normalized;
    startPlayback(reduced);
  }

  function replay(reduced = false) {
    if (!currentMeeting || !currentEvents.length) return false;
    startPlayback(reduced);
    return true;
  }

  function stop() {
    cancelTimer();
    if (!currentMeeting || !currentEvents.length) return;
    if (currentState?.playing) {
      emit(buildState(currentMeeting, currentEvents, currentEvents.length - 1, false));
    }
  }

  return {
    get state() { return currentState; },
    suspend(value) {
      if (suspended === value) return;
      suspended = value;
      if (value) cancelTimer();
      else if (currentState?.playing) scheduleStep(currentState.stepIndex + 1);
    },
    sync,
    replay,
    stop,
    clear,
  };
}
