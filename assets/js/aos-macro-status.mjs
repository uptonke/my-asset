const allowedStatus = new Set(['LIVE', 'DEGRADED', 'STALE']);
const allowedFred = new Set(['ON', 'PARTIAL', 'OFF']);
const allowedRegime = new Set([
  '系統性警戒',
  '脆弱 Risk-On / 窄基礎上漲',
  '強勢但窄基礎',
  '偏空防守',
  '觀望',
  '觀望偏多',
  'Risk-on',
  '強勢過熱',
]);
const allowedLabel = new Set([
  '系統性危機',
  '偏空防守',
  '觀望',
  '脆弱偏多',
  'Risk-on',
  '強勢過熱',
]);
const isoDateRe = /^\d{4}-\d{2}-\d{2}$/;
const isoStampRe = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;

function validDate(value) {
  if (typeof value !== 'string' || !isoDateRe.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

export async function readMacroStatus(client) {
  let result;
  try {
    result = await client.rpc('aos_macro_status_v1');
  } catch {
    return null;
  }
  return macroStatus(result);
}

export function macroStatus(result) {
  const data = result?.data;
  if (result?.error !== null || !data || typeof data !== 'object' || Array.isArray(data)) return null;
  if (data.version !== 'AOS_MACRO_STATUS_V1' ||
      Object.keys(data).sort().join() !== 'asOf,fredStatus,label,regime,score,status,updatedAt,version') return null;
  if (!allowedStatus.has(data.status) ||
      !allowedFred.has(data.fredStatus) ||
      !allowedRegime.has(data.regime) ||
      !allowedLabel.has(data.label)) return null;
  if (!validDate(data.asOf) ||
      typeof data.updatedAt !== 'string' || !isoStampRe.test(data.updatedAt) ||
      !Number.isFinite(Date.parse(data.updatedAt))) return null;
  if (typeof data.score !== 'number' || !Number.isFinite(data.score) || data.score < 0 || data.score > 100) return null;
  return {
    version: data.version,
    status: data.status,
    asOf: data.asOf,
    updatedAt: data.updatedAt,
    score: Math.round(data.score * 100) / 100,
    regime: data.regime,
    label: data.label,
    fredStatus: data.fredStatus,
  };
}
