const transport = ['SOURCE_TIMEOUT', 'SOURCE_HTTP_ERROR', 'SOURCE_TRANSPORT_ERROR'];
const unavailable = [...transport, 'SOURCE_FORMAT_INVALID', 'SOURCE_DATE_MISMATCH',
  'EXPECTED_PUBLICATION_MISSING', 'CALENDAR_UNVERIFIED'];

function check(ok, code = 'EVENT_LOG_INVALID') {
  if (!ok) throw new Error(code);
}

async function artifact(files, name, pin, limit) {
  const file = files.get(name);
  check(file instanceof Blob, 'ARTIFACT_MISSING');
  check(file.size <= limit && typeof pin === 'string' && /^[a-f0-9]{64}$/.test(pin));
  const bytes = await file.arrayBuffer();
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  check(Array.from(hash, b => b.toString(16).padStart(2, '0')).join('') === pin, 'DIGEST_MISMATCH');
  return bytes;
}

function decode(bytes) {
  try {
    return new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes);
  } catch {
    throw new Error('EVENT_LOG_INVALID');
  }
}

function validDate(day) {
  return typeof day === 'string' && /^\d{4}-\d\d-\d\d$/.test(day) &&
    Number.isFinite(Date.parse(day)) && new Date(day).toISOString().slice(0, 10) === day;
}

function timestamp(text) {
  const parts = typeof text === 'string' &&
    /^(\d{4}-\d\d-\d\d)T([01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.(\d+))?(?:Z|\+00:00)$/.exec(text);
  check(parts && validDate(parts[1]));
  return text.slice(0, 19) + '.' + (parts[3] || '').replace(/0+$/, '');
}

function parseLog(raw) {
  const lines = raw.split('\n');
  const tail = lines.pop();
  check(lines.length <= 3 && (!tail || lines.length < 3));
  if (tail) {
    try {
      JSON.parse(tail);
      lines.push(tail);
    } catch {
      check(tail.startsWith('{') && !tail.includes('}'));
      const inString = tail.split('"').length % 2 === 0;
      const suffix = inString ? '"' : tail.trimEnd().at(-1);
      const completion = inString ? ['"}', '":null}'] :
        suffix === ':' ? ['null}'] : suffix === ',' || suffix === '{' ? ['"end":null}'] :
        ['}', ':null}', 'ull}', 'll}', 'l}'];
      check(completion.some(end => {
        try {
          JSON.parse(tail + end);
          return true;
        } catch {
          return false;
        }
      }));
    }
  }
  check(lines.length > 0);
  return lines.map(line => {
    let event;
    try {
      event = JSON.parse(line);
    } catch {
      throw new Error('EVENT_LOG_INVALID');
    }
    check(event && typeof event === 'object' && !Array.isArray(event));
    const keys = line.match(/"(?:[^"\\]|\\.)*"\s*:/g);
    check(keys?.length === Object.keys(event).length);
    const fields = {
      RUN_STARTED: [],
      SOURCE_CHECKED: ['source_id', 'url', 'market_date', 'checked_at', 'status', 'reason_code',
        'response_ref', 'response_sha256'],
      RUN_COMPLETED: ['report_ref', 'report_sha256', 'source_seq'],
      RUN_FAILED: ['reason_code'],
    };
    check(Object.hasOwn(fields, event.event_type));
    const required = ['schema_version', 'run_id', 'seq', 'task_id', 'mode', 'occurred_at', 'event_type',
      ...fields[event.event_type]];
    check(required.length === keys.length && required.every(key => Object.hasOwn(event, key)));
    return event;
  });
}

async function validateSource(event, files, start) {
  const { market_date: day, source_id: id, status, reason_code: reason } = event;
  check(event.event_type === 'SOURCE_CHECKED' && validDate(day));
  const checked = timestamp(event.checked_at);
  check(start <= checked && checked <= timestamp(event.occurred_at));
  const index = id === 'TWSE_FMTQIK';
  check(index || id === 'TWSE_HOLIDAY_SCHEDULE');
  const date = event.mode === 'REPLAY' ? '20250102' : day.replaceAll('-', '');
  const url = index ? 'afterTrading/FMTQIK?date=' + date + '&response=json' :
    'holidaySchedule/holidaySchedule?response=json&date=' + date.slice(0, 4) + '0101';
  check(event.url === 'https://www.twse.com.tw/rwd/zh/' + url);
  check((status === 'PUBLISHED' && index && reason === null) ||
    (status === 'NO_PUBLICATION' && !index && ['MARKET_CLOSED', 'NO_SCHEDULED_PUBLICATION'].includes(reason)) ||
    (status === 'UNAVAILABLE' && unavailable.includes(reason)));
  if (event.response_ref === null) {
    check(transport.includes(reason) && event.response_sha256 === null);
  } else {
    check(event.response_ref === 'response.json');
    await artifact(files, 'response.json', event.response_sha256, 262144);
  }
}

export async function readAosRun({ files, runId, pin, observing = false }) {
  check(typeof runId === 'string' && /^[a-zA-Z0-9_-]{1,128}$/.test(runId) && typeof observing === 'boolean');
  const events = parseLog(decode(await artifact(files, 'events.jsonl', pin, 32768)));
  const [first, source, last] = events;
  const mode = first.mode;
  check(first.event_type === 'RUN_STARTED' && ['REPLAY', 'PUBLIC_FETCH'].includes(mode));
  let previous = '';
  const timeline = events.map((event, i) => {
    check(event.schema_version === 'AOS_RUN_EVENT_V1' && event.task_id === 'twse-daily-index' &&
      event.run_id === runId && event.seq === i + 1 && event.mode === mode);
    const time = timestamp(event.occurred_at);
    check(time >= previous);
    previous = time;
    return Object.freeze({ seq: event.seq, type: event.event_type, at: event.occurred_at,
      sourceStatus: i === 1 ? event.status : null, reason: event.reason_code ?? null });
  });
  if (source) await validateSource(source, files, timestamp(first.occurred_at));
  let status = observing ? 'RUNNING' : 'INTERRUPTED';
  let reason = observing ? null : 'TERMINAL_EVENT_MISSING';
  let brief = null;
  if (last?.event_type === 'RUN_COMPLETED') {
    check(source.status !== 'UNAVAILABLE' && last.source_seq === source.seq && last.report_ref === 'brief.md');
    brief = decode(await artifact(files, 'brief.md', last.report_sha256, 32768));
    check(brief.includes('run_id：`' + runId + '`') &&
      brief.includes('response_sha256：`' + source.response_sha256 + '`') &&
      brief.includes('市場日期（Asia/Taipei）：' + source.market_date));
    status = 'COMPLETED';
    reason = source.reason_code;
  } else if (last) {
    check(last.event_type === 'RUN_FAILED');
    reason = last.reason_code;
    check(source.status === 'UNAVAILABLE' ? reason === source.reason_code :
      ['REPORT_GENERATION_FAILED', 'REPORT_WRITE_FAILED'].includes(reason));
    status = 'FAILED';
  }
  return Object.freeze({ runId, mode, status, reason, marketDate: source?.market_date ?? null,
    sourceStatus: source?.status ?? null, timeline: Object.freeze(timeline), brief });
}
