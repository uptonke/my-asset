const allowedStatus = new Set(['LIVE', 'ATTENTION', 'STALE', 'EMPTY']);
const allowedTelemetry = new Set(['PASS', 'UNCHANGED', 'BLOCKED', 'FAILED']);
const allowedObservation = new Set(['BASELINE_ONLY', 'OBSERVED', 'NEW_LEDGER_OBSERVATION', 'NO_CHANGE', 'UNAVAILABLE']);
const allowedResearch = new Set(['NOT_REQUESTED', 'READY', 'CALLING', 'PASS', 'UNCONFIRMED', 'SKIPPED', 'BLOCKED']);
const isoStampRe = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;
const expectedKeys = [
  'counterfactualLatestAt',
  'counterfactualPublished',
  'counterfactualRegistered',
  'observationAt',
  'observationStatus',
  'researchAt',
  'researchCount',
  'researchStatus',
  'status',
  'tradeTelemetryAt',
  'tradeTelemetryStatus',
  'version',
].join();

function validNullableStamp(value) {
  if (value === null) return true;
  return typeof value === 'string' && isoStampRe.test(value) && Number.isFinite(Date.parse(value));
}

function validCount(value) {
  return Number.isSafeInteger(value) && value >= 0 && value <= 1000000;
}

export async function readCroResearchStatus(client) {
  let result;
  try {
    result = await client.rpc('aos_cro_research_status_v1');
  } catch {
    return null;
  }
  return croResearchStatus(result);
}

export function croResearchStatus(result) {
  const data = result?.data;
  if (result?.error !== null || !data || typeof data !== 'object' || Array.isArray(data)) return null;
  if (data.version !== 'AOS_CRO_RESEARCH_STATUS_V1' || Object.keys(data).sort().join() !== expectedKeys) return null;
  if (!allowedStatus.has(data.status)) return null;
  if (data.tradeTelemetryStatus !== null && !allowedTelemetry.has(data.tradeTelemetryStatus)) return null;
  if (data.observationStatus !== null && !allowedObservation.has(data.observationStatus)) return null;
  if (data.researchStatus !== null && !allowedResearch.has(data.researchStatus)) return null;
  if (!validNullableStamp(data.tradeTelemetryAt) ||
      !validNullableStamp(data.observationAt) ||
      !validNullableStamp(data.researchAt) ||
      !validNullableStamp(data.counterfactualLatestAt)) return null;
  if (!validCount(data.researchCount) ||
      !validCount(data.counterfactualRegistered) ||
      !validCount(data.counterfactualPublished)) return null;
  return {
    version: data.version,
    status: data.status,
    tradeTelemetryStatus: data.tradeTelemetryStatus,
    tradeTelemetryAt: data.tradeTelemetryAt,
    observationStatus: data.observationStatus,
    observationAt: data.observationAt,
    researchStatus: data.researchStatus,
    researchAt: data.researchAt,
    researchCount: data.researchCount,
    counterfactualRegistered: data.counterfactualRegistered,
    counterfactualPublished: data.counterfactualPublished,
    counterfactualLatestAt: data.counterfactualLatestAt,
  };
}
