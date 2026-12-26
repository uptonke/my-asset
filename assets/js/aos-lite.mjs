const payload = 'c6b2d0b9b6db78d90fd7d0e589ec869b5b105a403718c292fce73fe3b76fcf32';
const request = '5cc1453e21c4b008d67bbe6c30cfc0ad06482e341c9ce5247421740f29b4820b';
const model = 'gemini-3.8-flash';

async function validResult(packet) {
  const step = packet.plan?.steps?.[0];
  if (packet.status !== 'PUBLIC_PLAN_VALIDATED' || packet.provider_attempted !== true ||
      packet.execution_permission !== false || packet.ledger_write_permission !== false ||
      packet.actual_billed_usd_micros !== null || typeof step?.id !== 'string' ||
      !/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(step.id)) return false;
  const expected = {
    completion: 'ALL_STEPS_ALL_METRICS_CANDIDATE', plan_id: 'fixture-public-probe',
    steps: [{
      arguments: {
        anchor_date: '2026-12-05', decision_at: '2026-12-11T00:00:00Z', metric_ids: ['PORT_NAV'],
        source_manifest_sha256: 'c372e36c92f2ecd36be7e77f8753d9d1cd7ecefc03933ac983775edd8a61271e',
        tool_version: 'AOS_QUANT_TOOL_V020',
      },
      depends_on: [], id: step.id, tool: 'get_portfolio_snapshot',
    }],
    version: 'AOS_DYNAMIC_PLAN_V030',
  };
  const canonical = JSON.stringify(packet.plan, (_, value) => value && typeof value === 'object' &&
    !Array.isArray(value) ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => a < b ? -1 : 1)) : value);
  if (canonical !== JSON.stringify(expected)) return false;
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(canonical));
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('') === packet.plan_sha256;
}

export async function testGeminiLite(url, publicKey, token, confirmSend, progress, signal) {
  async function post(body) {
    const response = await fetch(url + '/functions/v1/aos-gemini-lite', {
      method: 'POST', redirect: 'error', credentials: 'omit', cache: 'no-store',
      headers: { apikey: publicKey, Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
      signal: AbortSignal.any([signal, AbortSignal.timeout(55000)]), body: JSON.stringify(body),
    });
    if (response.status === 401 || response.status === 403) throw Error('AUTH');
    if (response.status !== 200) throw Error('UNAVAILABLE');
    const packet = await response.json();
    if (packet.version !== 'AOS_GEMINI_LITE_V1' || packet.mode !== 'PUBLIC_SYNTHETIC_ONLY' ||
        packet.model !== model || packet.payload_sha256 !== payload || packet.request_sha256 !== request)
      throw Error('BINDING');
    return packet;
  }

  let sent = false;
  try {
    const check = await post({ action: 'prepare' });
    if (check.provider_attempted !== false || typeof check.enabled !== 'boolean') throw Error('INVALID');
    if (!check.enabled) return '伺服器未啟用 Gemini，未送出模型請求。';
    if (signal.aborted || !confirmSend('已核對持有人。送出一次 Gemini 3.8 Flash 測試？僅使用公開合成資料，可能計費，且不計入 AGENT 代理的日、月限制。'))
      return '已取消，未送出模型請求。';
    progress('正在等待 Gemini 回應，請勿重複送出。');
    sent = true;
    const result = await post({ action: 'generate', payload_sha256: payload });
    const total = result.usage?.total_tokens;
    if (!await validResult(result) || !(total === null || (Number.isSafeInteger(total) && total >= 0)))
      throw Error('INVALID');
    return 'Gemini 3.8 Flash 連線成功，合成計畫已核對。' +
      (total === null ? '未回報用量。' : '共使用 ' + total + ' tokens。');
  } catch (error) {
    if (sent) return '未能確認模型結果，可能已計費。請先核對用量再重試。';
    return error.message === 'AUTH' ? '請以持有人帳號重新登入，未送出模型請求。' :
      '無法核對 Lite 服務，未送出模型請求。';
  }
}
