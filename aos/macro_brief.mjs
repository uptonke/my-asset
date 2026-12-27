import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { projectBrief } from '../assets/hq/macro.mjs';

const [source, output] = process.argv.slice(2);
const result = JSON.parse(readFileSync(source, 'utf8'));
if (result.content_truncated !== false || result.is_failure_message !== false ||
    !/Z$/.test(result.completed_at)) throw new Error('INCOMPLETE_MORNING_BRIEF');
const at = Date.parse(result.completed_at);
if (!Number.isFinite(at) || at > Date.now()) throw new Error('INVALID_COMPLETION_TIME');
const row = projectBrief(result.content_text, at);
const temp = output + '.' + process.pid + '.tmp';
writeFileSync(temp, JSON.stringify(row), { flag: 'wx', mode: 0o600 });
renameSync(temp, output);
