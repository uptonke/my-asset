import { levels, profiles } from './panel-depth.mjs';

const dayRe = /^\d{4}-\d{2}-\d{2}$/;
const isoDateRe = /^\d{4}-\d{2}-\d{2}/;
const modelRe = /^[a-z0-9.-]{1,64}$/;
const httpStageRe = /^HTTP_[1-5][0-9]{2}$/;
const runKinds = new Set(['AUTO', 'PANEL', 'GEMINI']);
const runSources = new Set(['SAMPLE', 'MORNING', 'CLOSE', 'EVENT', 'US', 'CROSS']);
const runStates = new Set(['DONE', 'INTERRUPTED', 'RESERVED']);
const autoStatuses = new Set([
  'RUNNING',
  'DONE',
  'FAILED',
  'UNCONFIRMED',
  'DISABLED',
  'CLOSED',
  'BUDGET_EXHAUSTED',
  'MISSED',
  'WAITING_DATA',
  'WAITING',
  'READY',
]);
const missingInputCodes = new Set(['MUSE_V2', 'US_CLOSE']);
const rolesSet = new Set(['CIO', 'CRO', 'AUDITOR']);
const stagesSet = new Set(['BUILD', 'NETWORK', 'TURN', 'RESPONSE', 'DEADLINE', 'STOPPED', 'PROGRESS']);

const actorNames = { CIO: 'CIO 投資長', CRO: 'CRO 風控長', AUDITOR: '研究稽核' };
const memberNames = { CIO: 'Noah Kim', CRO: 'Aria Roy', AUDITOR: 'Ravi Sen' };
const stepVendors = ['CIO · Google', 'CRO · OpenAI', '研究稽核 · Anthropic'];
const stanceLabels = { FOR: '支持', AGAINST: '反對', OPEN: '保留' };
const kindLabels = { AUTO: '自動三模型', PANEL: '手動三模型', GEMINI: '手動 Gemini' };
const sourceLabels = { US: '美股', CROSS: '跨市場', SAMPLE: '合成議題', EVENT: '台股全天', MORNING: '晨報', CLOSE: '盤後' };
const missingLabels = {
  MUSE_V2: '今日 Muse V2 晨報（1–23 則）',
  US_CLOSE: '最近美股收盤／產業基準／驗證日',
};

const failureReasons = {
  UNVERIFIED: '回覆或狀態未通過核對',
  ENVELOPE: '無法讀取完整供應商回覆',
  BLOCKED: '供應商攔截請求',
  BODY_JSON: '外層回覆未通過 JSON 結構核對',
  BODY_LIMIT: '完整回覆超過 128 KiB 上限',
  BODY_READ: '回覆讀取失敗或 UTF-8 編碼無效',
  BODY_TIMEOUT: '讀取回覆逾時',
  CACHE: '快取用量不在預估費率內',
  CANDIDATES: '候選回覆數量異常',
  FINISH: '生成提前中止或供應商回報錯誤',
  INPUT_LIMIT: '輸入用量超過預留上限',
  MAX_TOKENS: '達到輸出上限，未完成發言',
  MODEL: '模型版本無法核對',
  OUTPUT_LIMIT: '含思考的輸出用量超過預留上限',
  PARTS: '無法辨識唯一完整發言',
  REFUSAL: '供應商拒絕生成',
  USAGE: '用量缺漏或總數不符',
  CHALLENGE: '缺少有效檢驗條件或結果',
  CITATION: '引證已用過、未列入引用或原文不符',
  DUPLICATE_REPLY: '回應內容重複',
  FORECAST: '產業假說的標的、方向或引用不符',
  FORMAT: '發言格式不符',
  FUTURE: '未分列未來假說或超過字數',
  QUESTION: '質詢未以問號結尾',
  REFS: '證據編號缺漏、重複、無效或未引用',
  REPEAT: '重複先前的條件或質詢',
  REPLY: '回應欄位缺漏或格式不符',
  REVIEWS: '逐則判斷代碼或數量不符',
};

const failureStages = {
  BUILD: '送出前無法組成請求',
  NETWORK: '連線中斷或逾時',
  DEADLINE: '等待時間已到，尚未送出',
  STOPPED: '流程已停止',
  PROGRESS: '伺服器進度回寫未確認，已阻擋下一筆付費呼叫',
};

const taipeiDay = (ms) => new Date(ms + 8 * 3600000).toISOString().slice(0, 10);
const taipeiStamp = (iso) => {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return '';
  const d = new Date(ms + 8 * 3600000);
  return d.toISOString().slice(0, 16).replace('T', ' ') + ' 臺北';
};
const taipeiClockStamp = (iso) => {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return '';
  const d = new Date(ms + 8 * 3600000);
  return d.toISOString().slice(11, 19) + ' 臺北';
};

const validTimestampOrNull = (v) => v == null || (typeof v === 'string' && Number.isFinite(Date.parse(v)));
const validStepOrNull = (v) => v == null || (Number.isInteger(v) && v >= 1 && v <= 6);
const validStageOrNull = (v) => v == null || (typeof v === 'string' && (stagesSet.has(v) || httpStageRe.test(v)));

export const formatMicros = (n) => 'US$' + (n / 1e6).toFixed(6);
export const debateKindLabel = (k) => kindLabels[k] ?? k ?? '辯論';
export const debateSourceLabel = (s) => sourceLabels[s] ?? s ?? '公開資料';

export function formatDebateFailure(run) {
  if (!run || typeof run !== 'object') return '';
  const { step, stage, reason } = run;
  if (step == null && stage == null && reason == null) return '';
  const parts = [];
  if (Number.isInteger(step) && step >= 1 && step <= 6) {
    parts.push('第 ' + step + ' 步（' + stepVendors[(step - 1) % 3] + '）');
  }
  if (typeof stage === 'string') {
    if (httpStageRe.test(stage)) parts.push(stage.replace('_', ' '));
    else if (Object.hasOwn(failureStages, stage)) parts.push(failureStages[stage]);
    else if (stage === 'RESPONSE' || stage === 'TURN') parts.push(stage === 'RESPONSE' ? '供應商回覆' : '發言核對');
  }
  if (typeof reason === 'string' && Object.hasOwn(failureReasons, reason)) {
    parts.push(failureReasons[reason]);
  }
  return parts.join(' · ');
}

export function validateHistorySummary(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return false;
  if (typeof data.day !== 'string' || !dayRe.test(data.day)) return false;
  if (![data.used, data.month_used, data.daily, data.monthly].every((n) => Number.isSafeInteger(n) && n >= 0)) return false;
  if (data.daily <= 0 || data.monthly <= 0) return false;
  if (!Array.isArray(data.runs) || data.runs.length > 20) return false;

  if (data.auto_status !== undefined && !autoStatuses.has(data.auto_status)) return false;
  if (data.auto_reason !== undefined && data.auto_reason !== null && typeof data.auto_reason !== 'string') return false;
  if (data.cron_active !== undefined && typeof data.cron_active !== 'boolean') return false;
  if (
    data.min_auto_reserve_usd_micros !== undefined &&
    (!Number.isSafeInteger(data.min_auto_reserve_usd_micros) || data.min_auto_reserve_usd_micros <= 0)
  ) {
    return false;
  }
  if (
    data.missing_inputs !== undefined &&
    (!Array.isArray(data.missing_inputs) || !data.missing_inputs.every((code) => missingInputCodes.has(code)))
  ) {
    return false;
  }

  return data.runs.every(
    (r) =>
      r &&
      typeof r === 'object' &&
      Number.isSafeInteger(r.seq) &&
      r.seq > 0 &&
      typeof r.started === 'string' &&
      Number.isFinite(Date.parse(r.started)) &&
      runKinds.has(r.kind) &&
      runSources.has(r.source) &&
      Number.isSafeInteger(r.amount) &&
      r.amount >= 0 &&
      runStates.has(r.state) &&
      validTimestampOrNull(r.seen_at) &&
      validTimestampOrNull(r.updated_at) &&
      validStepOrNull(r.current_step) &&
      (r.current_role == null || rolesSet.has(r.current_role)) &&
      (r.current_model == null || (typeof r.current_model === 'string' && modelRe.test(r.current_model))) &&
      validStepOrNull(r.step) &&
      validStageOrNull(r.stage) &&
      (r.reason == null || typeof r.reason === 'string'),
  );
}

/**
 * Authoritative cross-device unread state from server `seen_at` timestamps on `DONE` runs.
 * Reading, pagination, or opening an archive NEVER marks runs as read.
 */
export function serverUnreadState(history) {
  if (!validateHistorySummary(history)) {
    return Object.freeze({ supported: false, count: 0, latestSeq: null, seqs: Object.freeze([]) });
  }
  const doneRuns = history.runs.filter((r) => r.state === 'DONE');
  const supported = doneRuns.some((r) => Object.hasOwn(r, 'seen_at')) || history.auto_status !== undefined;
  if (!supported) {
    return Object.freeze({ supported: false, count: 0, latestSeq: null, seqs: Object.freeze([]) });
  }
  const unreadRuns = doneRuns.filter((r) => r.seen_at === null);
  const seqs = unreadRuns.map((r) => r.seq);
  const todayAutoUnread = unreadRuns.find((r) => r.kind === 'AUTO' && taipeiDay(Date.parse(r.started)) === history.day);
  return Object.freeze({
    supported: true,
    count: seqs.length,
    latestSeq: todayAutoUnread?.seq ?? seqs[0] ?? null,
    seqs: Object.freeze(seqs),
  });
}

/**
 * Projects AOS #606 / ADR 0056 server-authoritative automatic debate status.
 * Never infers weekday/holiday/window schedule status on the client when server `auto_status` is absent.
 */
export function classifyAutoDebate(history) {
  const baseSpec = {
    schedule: '平日 08:35 臺北（08:35–11:50 每 15 分鐘檢查）',
    mode: '自動三模型 · 兩輪交叉質詢（美股公開證據）',
    depth: '標準（Gemini 中 ／ GPT 中 ／ Claude 低）',
  };
  if (!validateHistorySummary(history)) {
    return Object.freeze({
      valid: false,
      status: 'UNKNOWN',
      reason: null,
      label: '狀態未核對',
      tone: 'muted',
      detail: '無法核對自動研究紀錄與預算，未觸發付費呼叫。',
      cronActive: null,
      missingInputs: Object.freeze([]),
      failureDiagnostic: '',
      ...baseSpec,
      budget: null,
      todayAuto: null,
      runningAuto: null,
      liveProgress: null,
      latestDone: null,
    });
  }

  const { day, daily, monthly, used, month_used: monthUsed, runs } = history;
  const minAutoReserve = history.min_auto_reserve_usd_micros ?? null;
  const cronActive = typeof history.cron_active === 'boolean' ? history.cron_active : null;
  const missingInputs = Object.freeze([...(history.missing_inputs ?? [])]);
  const todayAuto = runs.find((r) => r.kind === 'AUTO' && taipeiDay(Date.parse(r.started)) === day) ?? null;
  const latestDone =
    (todayAuto?.state === 'DONE' ? todayAuto : null) ??
    runs.find((r) => r.state === 'DONE' && r.kind === 'AUTO') ??
    runs.find((r) => r.state === 'DONE') ??
    null;

  const exhausted =
    history.auto_status === 'BUDGET_EXHAUSTED'
      ? history.auto_reason === 'MONTH'
        ? 'MONTHLY'
        : 'DAILY'
      : monthUsed >= monthly
        ? 'MONTHLY'
        : used >= daily
          ? 'DAILY'
          : null;

  const budget = Object.freeze({
    day,
    used,
    daily,
    monthUsed,
    monthly,
    minAutoReserve,
    dailyPct: Math.min(100, Math.round((used / daily) * 100)),
    monthPct: Math.min(100, Math.round((monthUsed / monthly) * 100)),
    exhausted,
  });

  const serverStatus = history.auto_status;
  const reason = history.auto_reason ?? null;
  const failureDiagnostic = todayAuto?.state === 'INTERRUPTED' ? formatDebateFailure(todayAuto) : '';

  if (!serverStatus) {
    return Object.freeze({
      valid: true,
      status: 'UNKNOWN',
      reason: null,
      label: '排程狀態未回傳',
      tone: 'muted',
      detail: '伺服器摘要未含自動排程狀態欄位，前端不自行推測，未觸發付費呼叫。',
      cronActive,
      missingInputs,
      failureDiagnostic,
      ...baseSpec,
      budget,
      todayAuto,
      runningAuto: null,
      liveProgress: null,
      latestDone,
    });
  }

  let runningAuto = null;
  let liveProgress = null;
  let label = '狀態未核對';
  let tone = 'muted';
  let detail = '';

  switch (serverStatus) {
    case 'DONE':
      label = '已完成';
      tone = 'ok';
      detail = todayAuto
        ? '今日自動美股三模型辯論已完成並存檔（估算 ' + formatMicros(todayAuto.amount) + '）。'
        : '今日自動美股三模型辯論已完成並存檔。';
      break;
    case 'RUNNING': {
      runningAuto = todayAuto;
      const step = todayAuto?.current_step ?? null;
      const role = todayAuto?.current_role ?? null;
      const model = todayAuto?.current_model ?? null;
      const updatedAt = todayAuto?.updated_at ?? null;
      liveProgress = Object.freeze({
        seq: todayAuto?.seq ?? null,
        step,
        role,
        actorName: role ? actorNames[role] ?? role : null,
        memberName: role ? memberNames[role] ?? role : null,
        model,
        updatedAt,
        updatedLabel: updatedAt ? taipeiClockStamp(updatedAt) : '',
      });
      label = step ? '執行中 · 第 ' + step + '/6 步' : '執行中（已預留）';
      tone = 'running';
      detail = role
        ? '正在處理第 ' +
          step +
          '/6 步 · ' +
          (actorNames[role] ?? role) +
          (model ? '（' + model + '）' : '') +
          (liveProgress.updatedLabel ? ' · 更新 ' + liveProgress.updatedLabel : '') +
          '。已開始處理此步驟，尚未代表發言完成。'
        : '今日自動辯論已鎖定額度，等待伺服器回報第 1 步進度；未模擬發言順序。';
      break;
    }
    case 'FAILED':
      label = '失敗（中斷）';
      tone = 'alert';
      detail =
        (failureDiagnostic ? '中斷原因：' + failureDiagnostic + '。' : '今日自動辯論未取得完整結果。') +
        '依契約不自動重送付費請求' +
        (todayAuto ? '（計入 ' + formatMicros(todayAuto.amount) + '）。' : '。');
      break;
    case 'UNCONFIRMED':
      // CRITICAL (ADR 0056): Stop speaking animation and NEVER retry paid calls on UNCONFIRMED.
      label = '結果未確認';
      tone = 'alert';
      detail =
        reason === 'DISPATCHED'
          ? '已派發今日排程票據，但尚未確認額度預留；已停止發言動畫，不會自動重送付費請求。'
          : '自動辯論預留已逾 4 分鐘未收到完成回執；已停止發言動畫，不會自動重送付費請求，原預留仍計入額度。';
      break;
    case 'DISABLED':
      label = '排程停用';
      tone = 'muted';
      detail = '資料庫排程 aos-debate-daily-v1 目前為停用狀態，不會自動觸發美股辯論。';
      break;
    case 'CLOSED':
      label = reason === 'US_HOLIDAY' ? '休市（美股國定假日）' : '休市（週末）';
      tone = 'muted';
      detail =
        reason === 'US_HOLIDAY'
          ? '依已封存美股交易日曆，今日為美股國定假日，不派發自動辯論。'
          : '臺北週末非平日排程，今日不派發自動美股辯論。';
      break;
    case 'BUDGET_EXHAUSTED': {
      const thresholdText = minAutoReserve ? '（標準自動辯論需預留 ' + formatMicros(minAutoReserve) + '）' : '';
      label = reason === 'MONTH' ? '預算不足（本月）' : '預算不足（今日）';
      tone = 'alert';
      detail =
        (reason === 'MONTH' ? '本月剩餘額度不足' : '今日剩餘額度不足') +
        thresholdText +
        '，不會自動觸發付費呼叫。';
      break;
    }
    case 'MISSED':
      label = '今日視窗已結束';
      tone = 'muted';
      detail = '已過 08:35–11:50 臺北排程檢查視窗，今日不補跑自動辯論，將於下一交易日再檢核。';
      break;
    case 'WAITING_DATA': {
      const list = missingInputs.length
        ? missingInputs.map((c) => missingLabels[c] ?? c).join('、')
        : reason && missingLabels[reason]
          ? missingLabels[reason]
          : '今日公開研究輸入資料';
      label = '等待資料';
      tone = 'idle';
      detail = '尚缺：' + list + '。資料齊全前不會派發自動辯論。';
      break;
    }
    case 'WAITING':
      label = '等待 08:35 排程';
      tone = 'idle';
      detail = '尚未到達今日 08:35 臺北自動排程視窗，資料檢核就緒後將於視窗內自動派發。';
      break;
    case 'READY':
      label = '資料就緒 · 待派發';
      tone = 'idle';
      detail = '今日 Muse V2 晨報與美股收盤均已齊備且額度充足，等待下一次 15 分鐘排程派發。';
      break;
  }

  return Object.freeze({
    valid: true,
    status: serverStatus,
    reason,
    label,
    tone,
    detail,
    cronActive,
    missingInputs,
    failureDiagnostic,
    ...baseSpec,
    budget,
    todayAuto,
    runningAuto,
    liveProgress,
    latestDone,
  });
}

/**
 * Deterministically parses evidence source and observation date from `topic.evidence` entries.
 */
export function parseEvidenceMeta(id, text, sourceKind = '', lateIds = []) {
  const raw = String(text ?? '');
  const isLate = Array.isArray(lateIds) && lateIds.includes(id);

  if (/^N\d+$/.test(id)) {
    const parts = raw.split('｜');
    if (parts.length >= 4) {
      const iso = parts.at(-1).trim();
      const source = parts.at(-2).trim() || 'Muse 晨報';
      const title = parts[0].trim();
      const summary = parts.slice(1, -2).join('｜').trim();
      const date = taipeiStamp(iso) || iso;
      return Object.freeze({ id, title, summary, source, date, isLate });
    }
    return Object.freeze({ id, title: parts[0]?.trim() || raw, summary: parts.slice(1).join('｜'), source: 'Muse 晨報', date: '依晨報日期', isLate });
  }

  if (id === 'USA') {
    const [head, body = ''] = raw.split('｜');
    const dateMatch = isoDateRe.exec(raw);
    const date = dateMatch ? dateMatch[0] + '（紐約收盤）' : '依美股收盤日';
    const fredDates = [...new Set([...body.matchAll(/(\d{4}-\d{2}-\d{2})\s+(?:DGS2|DGS10|DTWEXBGS)/g)].map((m) => m[1]))];
    const source = fredDates.length ? 'Yahoo Finance ／ FRED（' + fredDates.join('、') + '）' : 'Yahoo Finance ／ FRED';
    return Object.freeze({ id, title: head || '美股收盤與總經因子', summary: body, source, date, isLate: false });
  }

  if (id === 'TWSE' || (sourceKind === 'CLOSE' && id === 'A')) {
    const dateMatch = isoDateRe.exec(raw);
    const sources = ['TWSE'];
    if (raw.includes('FRED')) sources.push('FRED');
    return Object.freeze({
      id,
      title: '台股加權與上市籌碼',
      summary: raw,
      source: sources.join(' ／ '),
      date: dateMatch ? dateMatch[0] : '依收盤日',
      isLate: false,
    });
  }

  if (id === 'TPEX' || (sourceKind === 'CLOSE' && id === 'B')) {
    const dateMatch = isoDateRe.exec(raw);
    const sources = ['TPEx'];
    if (raw.includes('央行')) sources.push('央行');
    if (raw.includes('中央社')) sources.push('中央社');
    if (raw.includes('經濟部統計處')) sources.push('經濟部統計處');
    return Object.freeze({
      id,
      title: '上櫃法人、匯率與總經統計',
      summary: raw,
      source: sources.join(' ／ '),
      date: dateMatch ? dateMatch[0] : '依發布日',
      isLate: false,
    });
  }

  if (!sourceKind || sourceKind === 'SAMPLE') {
    return Object.freeze({ id, title: raw, summary: '', source: '合成證據', date: '合成範例', isLate: false });
  }

  return Object.freeze({ id, title: raw, summary: '', source: debateSourceLabel(sourceKind), date: isoDateRe.exec(raw)?.[0] ?? '依公開資料', isLate });
}

/**
 * Extracts real speaker, model, round, stance, and cross-examination info for the currently
 * playing/inspected turn so 3D meeting room animation and mobile/desktop stage stay synchronized.
 */
export function speakerPlaybackInfo(state) {
  if (!state?.turns?.length) return null;
  const idx = Number.isInteger(state.index) && state.index >= 0 && state.index < state.turns.length ? state.index : 0;
  const turn = state.turns[idx];
  const round = Math.floor(idx / 3) + 1;
  const model = state.models?.[idx % 3] ?? state.model ?? 'gemini-helium';
  const effortCode = state.depth?.split('-')?.[idx % 3];
  const effort = effortCode ? levels[effortCode] ?? effortCode : '';
  const [speech] = String(turn.text ?? '').split('｜逐則：');
  const [first, ...replies] = state.models ? speech.split('｜回應#') : [speech];
  const [bodyText, challenge = ''] = state.models ? first.split('｜檢驗：') : [first];
  const replyTo = Array.isArray(turn.reply_to) ? turn.reply_to : [];
  const replyActors = [...new Set(replyTo.map((n) => state.turns[n - 1]?.role).filter((r) => r && r !== turn.role))];
  return Object.freeze({
    index: idx,
    turnNumber: idx + 1,
    total: state.turns.length,
    round,
    role: turn.role,
    actorName: actorNames[turn.role] ?? turn.role,
    memberName: memberNames[turn.role] ?? turn.role,
    model,
    effort,
    profile: profiles[state.depth] ?? state.depth ?? '',
    stance: stanceLabels[turn.stance] ?? turn.stance,
    replyTo,
    replyActors,
    replies: replies.map((v) => '回應 #' + v),
    challenge,
    speech: bodyText,
    future: turn.future ?? '',
    playing: Boolean(state.playing),
  });
}
