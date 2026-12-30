const allowedStatus = new Set(['LIVE', 'ATTENTION', 'STALE', 'EMPTY']);
const allowedTelemetry = new Set(['PASS', 'UNCHANGED', 'BLOCKED', 'FAILED']);
const allowedRunStatus = new Set(['READY', 'CALLING', 'PASS', 'FAIL', 'UNCONFIRMED']);
const isoDateRe = /^\d{4}-\d{2}-\d{2}$/;
const isoStampRe = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;
const expectedKeys = [
  'outcomeCount',
  'outcomeLatestAt',
  'registeredCount',
  'runCount',
  'runNavDate',
  'runStatus',
  'status',
  'telemetryAt',
  'telemetryStatus',
  'version',
].join();

function validNullableDate(value) {
  if (value === null) return true;
  if (typeof value !== 'string' || !isoDateRe.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

function validNullableStamp(value) {
  if (value === null) return true;
  return typeof value === 'string' && isoStampRe.test(value) && Number.isFinite(Date.parse(value));
}

function validCount(value) {
  return Number.isSafeInteger(value) && value >= 0 && value <= 1000000;
}

export async function readShadowResearchStatus(client) {
  let result;
  try {
    result = await client.rpc('aos_shadow_research_status_v1');
  } catch {
    return null;
  }
  return shadowResearchStatus(result);
}

export function shadowResearchStatus(result) {
  const data = result?.data;
  if (result?.error !== null || !data || typeof data !== 'object' || Array.isArray(data)) return null;
  if (data.version !== 'AOS_SHADOW_RESEARCH_STATUS_V1' || Object.keys(data).sort().join() !== expectedKeys) return null;
  if (!allowedStatus.has(data.status)) return null;
  if (data.telemetryStatus !== null && !allowedTelemetry.has(data.telemetryStatus)) return null;
  if (data.runStatus !== null && !allowedRunStatus.has(data.runStatus)) return null;
  if (!validNullableStamp(data.telemetryAt) ||
      !validNullableDate(data.runNavDate) ||
      !validNullableStamp(data.outcomeLatestAt)) return null;
  if (!validCount(data.runCount) ||
      !validCount(data.registeredCount) ||
      !validCount(data.outcomeCount)) return null;
  return {
    version: data.version,
    status: data.status,
    telemetryStatus: data.telemetryStatus,
    telemetryAt: data.telemetryAt,
    runStatus: data.runStatus,
    runNavDate: data.runNavDate,
    runCount: data.runCount,
    registeredCount: data.registeredCount,
    outcomeCount: data.outcomeCount,
    outcomeLatestAt: data.outcomeLatestAt,
  };
}
