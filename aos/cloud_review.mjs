const uuid = value => typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(value);
const validReason = (decision, reason) => decision === 'APPROVE' ? reason === null :
  decision === 'RETURN' && ['CHECK_SOURCE', 'CHECK_METHOD'].includes(reason);

export function reviewProjection(taskId, row, request = null) {
  if (!uuid(taskId) || row?.task_id !== taskId || row.schema_version !== 'AOS_RESEARCH_REVIEW_V1' ||
      row.scope !== 'RESEARCH_ONLY' || typeof row.report_sha256 !== 'string' ||
      !/^[0-9a-f]{64}$/.test(row.report_sha256)) return null;
  const keys = Object.keys(row).sort().join();
  if (row.state === 'AWAITING_REVIEW') {
    if (request !== null || keys !== 'report_sha256,schema_version,scope,state,task_id') return null;
  } else {
    const decision = row.state === 'APPROVED' ? 'APPROVE' : row.state === 'RETURNED' ? 'RETURN' : null;
    if (keys !== 'expires_at,reason,report_sha256,review_id,reviewed_at,schema_version,scope,state,task_id' ||
        !uuid(row.review_id) || row.review_id === taskId || !validReason(decision, row.reason) ||
        typeof row.reviewed_at !== 'string' || typeof row.expires_at !== 'string' ||
        !(Date.parse(row.reviewed_at) < Date.parse(row.expires_at))) return null;
    if (request !== null && (request.task_id !== taskId || request.review_id !== row.review_id ||
        request.report_sha256 !== row.report_sha256 || request.decision !== decision ||
        request.reason !== row.reason || Date.parse(request.expires_at) !== Date.parse(row.expires_at))) return null;
  }
  return { task_id: taskId, state: row.state };
}

export async function reportDigest(body) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(body));
  return Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, '0')).join('');
}

export async function prepareReview(taskId, body, pending, decision, reason = null) {
  if (reviewProjection(taskId, pending)?.state !== 'AWAITING_REVIEW' || !validReason(decision, reason) ||
      typeof body !== 'string' || !body.length) return null;
  const digest = await reportDigest(body);
  if (digest !== pending.report_sha256) return null;
  return Object.freeze({ task_id: taskId, review_id: crypto.randomUUID(), report_sha256: digest,
    decision, reason, expires_at: new Date(Date.now() + 45000).toISOString() });
}
