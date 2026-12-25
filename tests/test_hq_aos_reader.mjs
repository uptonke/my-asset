import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { readAosRun } from '../assets/hq/aos-reader.mjs';

const examples = JSON.parse(execFileSync('python3', ['-c', `
from aos.public_monitor import record, sample
from aos.public_monitor_reader import inspect_run
from pathlib import Path
from tempfile import TemporaryDirectory
import json
records = {}
with TemporaryDirectory() as root:
    for case in ('published', 'closed', 'invalid', 'timeout'):
        source, day, raw = sample('closed' if case == 'closed' else 'published')
        run, pin = record(Path(root), source, day,
            body={'invalid':b'invalid', 'timeout':None}.get(case, raw),
            error='SOURCE_TIMEOUT' if case == 'timeout' else None)
        records[case] = dict(runId=run.name, pin=pin, expected=inspect_run(run, pin),
                             files={f.name:f.read_text() for f in run.iterdir()})
print(json.dumps(records))
`], { encoding: 'utf8' }));

function input(sample = examples.published) {
  const files = new Map(Object.entries(sample.files).map(([key, text]) => [key, new Blob([text])]));
  return { runId: sample.runId, pin: sample.pin, files };
}

function replaceLog(text) {
  const data = input();
  data.files.set('events.jsonl', new Blob([text]));
  data.pin = createHash('sha256').update(text).digest('hex');
  return data;
}

test('HQ matches Python completion, closure, invalid source and timeout', async () => {
  for (const sample of Object.values(examples)) {
    const run = await readAosRun(input(sample));
    assert.equal(run.status, sample.expected.status);
    assert.equal(run.reason, sample.expected.reason_code);
    assert.equal(run.mode, 'REPLAY');
    assert.equal(run.runId, sample.runId);
    assert.deepEqual(run.timeline.map(step => step.seq), [1, 2, 3]);
    assert.equal(run.brief, sample.files['brief.md'] ?? null);
  }
});

test('verified TWSE capture remains a historical observation', async () => {
  const runId = 'b3d79a00-fbbf-42e3-ab40-fda9d2765e9d';
  const dir = 'examples/aos_public_monitor/twse-14d-pilot-20261223/' + runId;
  const files = new Map(['events.jsonl', 'response.json', 'brief.md'].map(name =>
    [name, new Blob([readFileSync(dir + '/' + name)])]));
  const run = await readAosRun({ files, runId, pin: 'd4b1f357a3dc12322906205252f41a54f858199ed6a7813e99d70e5d1fb83c61' });
  assert.equal(run.mode, 'PUBLIC_FETCH');
  assert.equal(run.status, 'COMPLETED');
  assert.equal(run.sourceStatus, 'PUBLISHED');
  assert.equal(run.marketDate, '2026-12-23');
});

const raw = examples.published.files['events.jsonl'];
test('truncated log needs its own trusted pin and an explicit producer state', async () => {
  for (const prefix of [raw.slice(0, raw.indexOf('\n') + 1), raw.slice(0, -9)]) {
    const data = replaceLog(prefix);
    await assert.rejects(readAosRun({ ...data, pin: examples.published.pin }), /DIGEST_MISMATCH/);
    const run = await readAosRun(data);
    assert.equal(run.status, 'INTERRUPTED');
    assert.equal(run.brief, null);
    assert.equal((await readAosRun({ ...data, observing: true })).status, 'RUNNING');
  }
});

test('reject foreign runs, unknown versions, bad ordering, references and malformed logs', async () => {
  for (const edit of [
    rows => rows[1].schema_version = 'AOS_RUN_EVENT_V2',
    rows => rows[1].run_id = examples.closed.runId,
    rows => rows[1].seq = 1,
    rows => rows[1].seq = 3,
    rows => rows[2].source_seq = 1,
    rows => rows[1].response_ref = '../response.json',
    rows => rows[2].report_ref = 'https://example.org',
    rows => rows[1].status = 'UNAVAILABLE',
    rows => rows[1].occurred_at = 'invalid',
    rows => rows.push(rows[2]),
  ]) {
    const rows = raw.trim().split('\n').map(JSON.parse);
    edit(rows);
    await assert.rejects(readAosRun(replaceLog(rows.map(row => JSON.stringify(row)).join('\n') + '\n')), /EVENT_LOG_INVALID/);
  }
  await assert.rejects(readAosRun(replaceLog(raw.split('\n')[0] + '\n{"bad":wat')), /EVENT_LOG_INVALID/);
  await assert.rejects(readAosRun({ ...input(), runId: examples.closed.runId }), /EVENT_LOG_INVALID/);
});

test('missing or replaced attachments block the whole projection', async () => {
  for (const name of ['brief.md', 'response.json']) {
    const data = input();
    data.files.delete(name);
    await assert.rejects(readAosRun(data), /ARTIFACT_MISSING/);
    data.files.set(name, new Blob(['replacement']));
    await assert.rejects(readAosRun(data), /DIGEST_MISMATCH/);
  }
});
