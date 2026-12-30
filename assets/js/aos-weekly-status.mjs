const allowed = new Map([
  ['DELIVERED', new Set([null, 'NORMAL', 'ALERT', 'UNVERIFIED', 'ALERT_UNVERIFIED'])],
  ['PARTIAL', new Set([null, 'UNVERIFIED', 'ALERT_UNVERIFIED'])],
  ['BLOCKED', new Set(['UNVERIFIED'])],
  ['STALE', new Set([null])],
]);

export async function readWeeklyStatus(client) {
  let result;
  try {
    result = await client.rpc('aos_weekly_status_v1');
  } catch {
    return null;
  }
  return weeklyStatus(result);
}

export function weeklyStatus(result) {
  const data = result?.data;
  if (result?.error !== null || data?.version !== 'AOS_WEEKLY_STATUS_V1' ||
      Object.keys(data).sort().join() !== 'version,weeklyAlert,weeklyBrief' ||
      !allowed.get(data.weeklyBrief)?.has(data.weeklyAlert)) return null;
  return { version: data.version, weeklyBrief: data.weeklyBrief, weeklyAlert: data.weeklyAlert };
}
