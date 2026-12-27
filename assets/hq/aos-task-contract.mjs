const mode = 'SYNTHETIC';
const scope = 'RESEARCH_ONLY';
const tasks = {
  PORTFOLIO_REPORT: ['CIO', 'HOLDINGS_ONLY'],
  CONCENTRATION_REVIEW: ['CRO', 'NO_LIMIT_CONFIGURED'],
  EVIDENCE_REVIEW: ['AUDITOR', 'SECOND_SOURCE_MISSING'],
};
const steps = ['CHECK_EVIDENCE', 'REVIEW_FINDINGS', 'PREPARE_SUMMARY'];
const stops = {
  FAILED: 'PROCESSING_ERROR',
  UNAVAILABLE: 'SOURCE_UNAVAILABLE',
  PARTIAL: 'INCOMPLETE_COVERAGE',
  CANCELLED: 'REQUEST_CANCELLED',
  INTERRUPTED: 'WORKER_STOPPED',
};

function check(valid) {
  if (!valid) throw new Error('HQ_TASK_INVALID');
}

function id(value, version) {
  check(typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[45][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(value)
    && value[14] === version);
  return value;
}

function exact(value, expected) {
  check(value && Object.keys(value).length === Object.keys(expected).length &&
    Object.keys(expected).every(k => Object.hasOwn(value, k) && value[k] === expected[k]));
}

function canonical(obj) {
  return JSON.stringify(obj, Object.keys(obj).sort());
}

async function digest(text) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, '0')).join('');
}

export function assignTask(task_kind, request_id = crypto.randomUUID()) {
  check(typeof task_kind === 'string' && Object.hasOwn(tasks, task_kind));
  return { schema_version: 'AOS_HQ_TASK_COMMAND_V1', mode, action: 'ASSIGN', task_kind, request_id: id(request_id, '4') };
}

function review(view, decision, reason, request_id) {
  check(view.status === 'AWAITING_REVIEW' && request_id !== view.assignment.request_id);
  check((decision === 'APPROVE' && reason === null) ||
    (decision === 'RETURN' && ['CHECK_SOURCE', 'CHECK_METHOD'].includes(reason)));
  return {
    schema_version: 'AOS_HQ_TASK_COMMAND_V1', mode, action: 'REVIEW', request_id: id(request_id, '4'),
    task_id: view.task_id, run_id: view.run_id, expected_seq: 5, scope,
    log_sha256: view.pin, result_sha256: view.result_sha256, decision, reason,
  };
}

export async function requestReview(bundle, decision, reason) {
  return review(await readTask(bundle), decision, reason, crypto.randomUUID());
}

export async function readTask(bundle, expectedCommand = null) {
  const { task_id, run_id, assignment, events, result, evidence, pin } = bundle;
  exact(bundle, { task_id, run_id, assignment, events, result, evidence, pin });
  const command = assignTask(assignment.task_kind, assignment.request_id);
  exact(assignment, command);
  const expectedReview = expectedCommand?.action === 'ASSIGN' ? null : expectedCommand;
  if (expectedCommand !== null && expectedReview === null) exact(expectedCommand, command);
  const [actor, conclusion] = tasks[command.task_kind];
  const ids = { mode, task_id: id(task_id, '5'), run_id: id(run_id, '5') };
  check(task_id !== run_id && typeof events === 'string' && events.length <= 8192 && events.endsWith('\n'));
  check(await digest(events) === pin);
  const lines = events.slice(0, -1).split('\n');
  check(lines.length <= 6);
  const view = {
    ...ids, assignment: command, source: 'sim', execution_permission: false, ledger_write_permission: false,
    status: 'ACCEPTED', completed: 0, total: steps.length, pin, timeline: [],
    result: null, evidence: null, receipt: null, reason_code: null,
  };
  for (const [i, line] of lines.entries()) {
    const row = JSON.parse(line);
    const at = row.occurred_at;
    check(typeof at === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(at) &&
      Number.isFinite(Date.parse(at)) && new Date(at).toISOString() === at.replace('Z', '.000Z') &&
      (!i || at >= view.timeline[i - 1].occurred_at));
    const base = { ...ids, schema_version: 'AOS_HQ_TASK_EVENT_V1', seq: i + 1, occurred_at: at };
    let event;
    if (!i) {
      event = { event_type: 'TASK_ACCEPTED', request_id: command.request_id, task_kind: command.task_kind };
    } else if (row.event_type === 'TASK_STOPPED') {
      check(i <= 4 && i === lines.length - 1 && typeof row.status === 'string' && Object.hasOwn(stops, row.status));
      check(row.status !== 'PARTIAL' || view.completed > 0);
      view.status = row.status;
      view.reason_code = stops[row.status];
      event = { event_type: 'TASK_STOPPED', status: view.status, reason_code: view.reason_code };
    } else if (i <= 3) {
      event = { event_type: 'STEP_COMPLETED', step: steps[i - 1], actor };
      view.completed = i;
      view.status = 'RUNNING';
    } else if (i === 4) {
      view.evidence = {
        ...ids, schema_version: 'AOS_HQ_EVIDENCE_V1', source_id: 'SYNTHETIC_HOLDINGS',
        market_date: '2026-01-02', includes_cash: false, limit_configured: false, independent_sources: 0,
      };
      check(evidence === canonical(view.evidence) && at.slice(0, 10) >= view.evidence.market_date);
      view.result = {
        ...ids, schema_version: 'AOS_HQ_RESULT_V1', conclusion, evidence_sha256: await digest(evidence),
        unverified: 'LIVE_PRICES', cost_usd_micros: 0, scope, execution_permission: false, ledger_write_permission: false,
      };
      check(result === canonical(view.result));
      view.result_sha256 = await digest(result);
      event = { event_type: 'RESULT_READY', result_sha256: view.result_sha256 };
      view.status = 'AWAITING_REVIEW';
    } else {
      const prefix = await digest(lines.slice(0, i).join('\n') + '\n');
      const request = review({ ...view, pin: prefix }, row.decision, row.reason, row.request_id);
      if (expectedReview !== null) exact(expectedReview, request);
      event = {
        event_type: 'REVIEW_RECORDED', actor: 'SIMULATED_OWNER', request_id: request.request_id,
        scope, result_sha256: request.result_sha256, log_sha256: prefix, expected_seq: request.expected_seq,
        decision: request.decision, reason: request.reason,
      };
      view.receipt = { ...base, ...event };
      view.status = request.decision === 'APPROVE' ? 'APPROVED' : 'RETURNED';
    }
    check(line === canonical({ ...base, ...event }));
    view.timeline.push(row);
  }
  if (!view.result) check(result === null && evidence === null);
  if (expectedReview !== null) check(view.receipt);
  return view;
}

export async function readTaskHistory(bundles) {
  check(Array.isArray(bundles));
  const latest = new Map();
  const owners = new Map();
  for (const bundle of bundles) {
    const view = await readTask(bundle);
    const key = view.run_id;
    const ids = [view.task_id, view.assignment.request_id];
    if (view.receipt) ids.push(view.receipt.request_id);
    for (const uid of ids) {
      check(!owners.has(uid) || owners.get(uid) === key);
      owners.set(uid, key);
    }
    const previous = latest.get(key);
    if (previous) {
      const common = Math.min(previous.timeline.length, view.timeline.length);
      for (let i = 0; i < common; i++)
        check(canonical(previous.timeline[i]) === canonical(view.timeline[i]));
      if (common === view.timeline.length) continue;
    }
    latest.set(key, view);
  }
  return [...latest.values()].sort((a, b) => b.timeline.at(-1).occurred_at.localeCompare(a.timeline.at(-1).occurred_at));
}
