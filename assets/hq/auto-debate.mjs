import { levels, profiles } from './panel-depth.mjs';

const dayRe = /^\d{4}-\d{2}-\d{2}$/;
const isoDateRe = /^\d{4}-\d{2}-\d{2}/;
const runKinds = new Set(['AUTO', 'PANEL', 'GEMINI']);
const runSources = new Set(['SAMPLE', 'MORNING', 'CLOSE', 'EVENT', 'US', 'CROSS']);
const runStates = new Set(['DONE', 'INTERRUPTED', 'RESERVED']);
const actorNames = { CIO: 'CIO 投資長', CRO: 'CRO 風控長', AUDITOR: '研究稽核' };
const memberNames = { CIO: 'Noah Kim', CRO: 'Aria Roy', AUDITOR: 'Ravi Sen' };
const stanceLabels = { FOR: '支持', AGAINST: '反對', OPEN: '保留' };
const kindLabels = { AUTO: '自動三模型', PANEL: '手動三模型', GEMINI: '手動 Gemini' };
const sourceLabels = { US: '美股', CROSS: '跨市場', SAMPLE: '合成議題', EVENT: '台股全天', MORNING: '晨報', CLOSE: '盤後' };

const taipeiDay = (ms) => new Date(ms + 8 * 3600000).toISOString().slice(0, 10);
const taipeiMinutes = (ms) => {
  const d = new Date(ms + 8 * 3600000);
  return d.getUTCHours() * 60 + d.getUTCMinutes();
};
const taipeiWeekday = (dayStr) => {
  const ms = Date.parse(dayStr + 'T00:00:00Z');
  return Number.isFinite(ms) ? new Date(ms).getUTCDay() : -1;
};
const taipeiStamp = (iso) => {
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return '';
  const d = new Date(ms + 8 * 3600000);
  return d.toISOString().slice(0, 16).replace('T', ' ') + ' 臺北';
};

export const formatMicros = (n) => 'US$' + (n / 1e6).toFixed(6);
export const debateKindLabel = (k) => kindLabels[k] ?? k ?? '辯論';
export const debateSourceLabel = (s) => sourceLabels[s] ?? s ?? '公開資料';

export function validateHistorySummary(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return false;
  if (typeof data.day !== 'string' || !dayRe.test(data.day)) return false;
  if (![data.used, data.month_used, data.daily, data.monthly].every((n) => Number.isSafeInteger(n) && n >= 0)) return false;
  if (data.daily <= 0 || data.monthly <= 0) return false;
  if (!Array.isArray(data.runs) || data.runs.length > 20) return false;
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
      runStates.has(r.state),
  );
}

/**
 * Classifies R-8.1~R-8.3 daily automatic US debate status purely from the verified
 * `aos_debate_history_v1` summary without fabricating live step progress or hidden cron state.
 */
export function classifyAutoDebate(history, now = Date.now()) {
  if (!validateHistorySummary(history)) {
    return Object.freeze({
      valid: false,
      status: 'UNKNOWN',
      label: '狀態未核對',
      tone: 'muted',
      detail: '無法核對自動研究紀錄與預算，未觸發付費呼叫。',
      schedule: '平日 08:35 臺北（08:35–11:50 每 15 分鐘檢查）',
      mode: '自動三模型 · 兩輪交叉質詢（美股公開證據）',
      depth: '標準（Gemini 中 ／ GPT 中 ／ Claude 低）',
      budget: null,
      todayAuto: null,
      runningAuto: null,
      latestDone: null,
    });
  }
  const { day, daily, monthly, used, month_used: monthUsed, runs } = history;
  const weekday = taipeiWeekday(day);
  const weekend = weekday === 0 || weekday === 6;
  const todayAuto = runs.find((r) => r.kind === 'AUTO' && taipeiDay(Date.parse(r.started)) === day) ?? null;
  const runningAuto = todayAuto?.state === 'RESERVED' ? todayAuto : null;
  const latestDone =
    (todayAuto?.state === 'DONE' ? todayAuto : null) ??
    runs.find((r) => r.state === 'DONE' && r.kind === 'AUTO') ??
    runs.find((r) => r.state === 'DONE') ??
    null;

  const exhausted = monthUsed >= monthly ? 'MONTHLY' : used >= daily ? 'DAILY' : null;
  const budget = Object.freeze({
    day,
    used,
    daily,
    monthUsed,
    monthly,
    dailyPct: Math.min(100, Math.round((used / daily) * 100)),
    monthPct: Math.min(100, Math.round((monthUsed / monthly) * 100)),
    exhausted,
  });

  let status, label, tone, detail;
  if (todayAuto?.state === 'DONE') {
    status = 'DONE';
    label = '已完成';
    tone = 'ok';
    detail = '今日 08:35 自動美股三模型辯論已完成並存檔（估算 ' + formatMicros(todayAuto.amount) + '）。';
  } else if (todayAuto?.state === 'RESERVED') {
    status = 'RUNNING';
    label = '執行中（已預留）';
    tone = 'running';
    detail = '今日自動辯論已鎖定額度（' + formatMicros(todayAuto.amount) + '），等待伺服器回寫完整成果；未模擬即時發言進度。';
  } else if (todayAuto?.state === 'INTERRUPTED') {
    status = 'FAILED';
    label = '失敗（中斷）';
    tone = 'alert';
    detail = '今日自動辯論未取得完整結果，依契約不自動重送（已計入預留／估算 ' + formatMicros(todayAuto.amount) + '）。';
  } else if (weekend) {
    status = 'CLOSED';
    label = '休市（週末）';
    tone = 'muted';
    detail = '臺北週末非平日排程，今日不派發自動美股辯論。';
  } else if (exhausted) {
    status = 'BUDGET_EXHAUSTED';
    label = exhausted === 'MONTHLY' ? '預算不足（本月已達上限）' : '預算不足（今日已達上限）';
    tone = 'alert';
    detail =
      exhausted === 'MONTHLY'
        ? '本月共用辯論預算已達上限（' + formatMicros(monthUsed) + ' / ' + formatMicros(monthly) + '），不自動觸發。'
        : '今日共用辯論預算已達上限（' + formatMicros(used) + ' / ' + formatMicros(daily) + '），不自動觸發。';
  } else {
    const mins = taipeiMinutes(now);
    const sameDay = taipeiDay(now) === day;
    status = 'WAITING_DATA';
    if (!sameDay || mins < 11 * 60 + 55) {
      label = '等待資料';
      tone = 'idle';
      detail = '平日 08:35–11:50 每 15 分鐘檢查今日 Muse V2 晨報（1–23 則）與最近美股收盤；若為美股休市或排程停用則不執行。';
    } else {
      label = '休市／缺料或未啟用';
      tone = 'muted';
      detail = '已過今日 08:35–11:50 排程視窗仍無自動紀錄（可能為美股休市、晨報／收盤未齊、剩餘額度不足預留或排程停用）。';
    }
  }

  return Object.freeze({
    valid: true,
    status,
    label,
    tone,
    detail,
    schedule: '平日 08:35 臺北（08:35–11:50 每 15 分鐘檢查）',
    mode: '自動三模型 · 兩輪交叉質詢（美股公開證據）',
    depth: '標準（Gemini 中 ／ GPT 中 ／ Claude 低）',
    budget,
    todayAuto,
    runningAuto,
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
