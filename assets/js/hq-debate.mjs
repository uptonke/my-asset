import { profiles, limits, expanded, levels, validDepth } from '../hq/panel-depth.mjs?v=5';

const roles = ['CIO','CRO','AUDITOR'];
const version = 'AOS_GEMINI_DEBATE_V1';
const model = 'gemini-helium';
const endpoint = 'https://yrccanqxzrcoknzabifz.supabase.co/functions/v1/aos-gemini-debate';
const money = n => 'US$' + (n / 1e6).toFixed(6);
const integer = n => Number.isSafeInteger(n) && n > 0;
const canonical = v => Array.isArray(v) ? '[' + v.map(canonical).join(',') + ']' :
  v && typeof v === 'object' ? '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}' : JSON.stringify(v);

function check(ok) {
  if (!ok) throw Error('UNVERIFIED');
}

function price(p, input, output) {
  return Number((BigInt(input) * BigInt(p.input_rate) + BigInt(output) * BigInt(p.output_rate) + 999999n) / 1000000n);
}

function newsCount(p) {
  if (!['MORNING','EVENT','US','CROSS'].includes(p.source)) return 0;
  const extra = {MORNING:0,EVENT:2,US:1,CROSS:3}[p.source];
  const n = Object.keys(p.topic.evidence).length - extra;
  check(n > 0 && n <= 24-extra);
  return n;
}

const panelVersion = 'AOS_PANEL_V1';
const panelEndpoint = 'https://yrccanqxzrcoknzabifz.supabase.co/functions/v1/aos-panel';
const seats = [
  ['google','gemini-helium','CIO 投資長','Google'],
  ['openai','gpt-6-luna','CRO 風控長','OpenAI'],
  ['anthropic','claude-haiku-5-5','研究稽核','Anthropic'],
];
const targets = i => i === 0 ? [] : i%3 === 1 ? [i] : [i-1,i];
const panelPrice = (step,input,output) => price({input_rate:step.rates[0],output_rate:step.rates[1]},input,output);

export function panelFailure(data) {
  const {version,code,attempts,provider_attempted,stage,step} = data ?? {};
  if (version !== panelVersion || code !== 'PANEL_UNVERIFIED' || !Number.isInteger(attempts) ||
      attempts < 0 || attempts > 6 || provider_attempted !== (attempts > 0)) return '';
  if (stage === undefined && step === undefined) return '已嘗試 ' + attempts + ' 次，失敗階段未提供。';
  if (!integer(step) || step > 6 || step !== attempts + Number(stage === 'BUILD' || stage === 'DEADLINE') || typeof stage !== 'string') return '';
  const fields = { FORECAST:'產業假說的標的、方向或引用不符', FUTURE:'未分列未來假說或超過字數', CHALLENGE:'缺少有效檢驗條件或結果', CITATION:'引證已用過、未列入引用或原文不符',
    REPEAT:'重複先前的條件或質詢', QUESTION:'質詢未以問號結尾', REPLY:'回應欄位缺漏或格式不符', DUPLICATE_REPLY:'回應內容重複',
    REFS:'證據編號缺漏、重複、無效或發言提及但未引用', REVIEWS:'逐則判斷代碼或數量不符', FORMAT:'發言格式不符' };
  const turn = typeof data.reason === 'string' && Object.hasOwn(fields,data.reason) ? fields[data.reason] : '發言或質詢未通過核對';
  const google = { MAX_TOKENS:'達到輸出上限，未完成發言', BLOCKED:'供應商攔截請求', MODEL:'模型版本無法核對',
    CANDIDATES:'候選回覆數量異常', FINISH:'生成提前中止', PARTS:'無法辨識唯一完整發言', USAGE:'用量缺漏或總數不符',
    INPUT_LIMIT:'輸入用量超過預留上限', OUTPUT_LIMIT:'含思考的輸出用量超過預留上限', ENVELOPE:'無法讀取完整回覆' };
  const claude = { MAX_TOKENS:google.MAX_TOKENS, REFUSAL:'供應商拒絕生成', FINISH:google.FINISH, MODEL:google.MODEL,
    PARTS:google.PARTS, CACHE:'快取用量不在預估費率內', USAGE:google.USAGE, INPUT_LIMIT:google.INPUT_LIMIT,
    OUTPUT_LIMIT:google.OUTPUT_LIMIT, ENVELOPE:'回覆過大或無法解析' };
  const openai = { MAX_TOKENS:google.MAX_TOKENS, BLOCKED:google.BLOCKED, REFUSAL:claude.REFUSAL,
    BODY_LIMIT:'完整回覆超過 128 KiB 接收上限', BODY_READ:'回覆讀取失敗或 UTF-8 編碼無效',
    BODY_TIMEOUT:'讀取回覆逾時', BODY_JSON:'外層回覆未通過 JSON 結構核對',
    FINISH:'回覆未完成或供應商回報錯誤', MODEL:google.MODEL, PARTS:'無法核對唯一完整的助理文字訊息',
    USAGE:google.USAGE, INPUT_LIMIT:google.INPUT_LIMIT, OUTPUT_LIMIT:google.OUTPUT_LIMIT, ENVELOPE:claude.ENVELOPE };
  const errors = step%3 === 1 ? google : step%3 === 0 ? claude : openai;
  const response = typeof data.reason === 'string' && Object.hasOwn(errors,data.reason)
    ? errors[data.reason] : '回覆格式或用量無法核對';
  const labels = { DEADLINE:'等待時間已到，這次尚未送出', BUILD:'送出前無法組成請求', NETWORK:'連線中斷或逾時', RESPONSE:response, TURN:turn };
  const reason = Object.hasOwn(labels,stage) ? labels[stage] : /^HTTP_[1-5][0-9]{2}$/.test(stage) ? stage.replace('_',' ') : '';
  return reason ? '第 ' + step + ' 次 · ' + seats[(step-1)%3][3] + ' · ' + reason + '。已嘗試 ' + (attempts+(integer(data.prior_failures) ? data.prior_failures : 0)) + ' 次。' +
    (data.resume_blocked==='BUDGET' ? '續跑預留將超出單場預算，已停止。' : '') : '';
}

function validatePanel(p) {
  check(validDepth(p.depth) && (p.challenge_policy===undefined || p.challenge_policy==='NEW_OR_COUNTER_V1'));
  const selected = p.depth.split('-');
  check(p.version === panelVersion && ['SAMPLE','EVENT','MORNING','CLOSE','US','CROSS'].includes(p.source) &&
    p.rounds === 2 && p.max_calls === 6 && p.max_usd_micros <= 200000 && Array.isArray(p.steps) && p.steps.length === 6);
  let total = 0;
  p.steps.forEach((s,i) => {
    const [provider,id] = seats[i%3];
    check(s.role === roles[i%3] && s.provider === provider && s.model === id &&
      canonical(s.reply_to) === canonical(targets(i)) && s.input === (i%3 ? 12288 : 8192) &&
      Array.isArray(s.rates) && s.rates.length === 2 && s.rates.every(n=>integer(n) && n<=1e10) &&
      (i%3 === 0 || (s.rates[0] >= 125000 && s.rates[1] >= 500000)) &&
      (i < 3 || canonical(s.rates) === canonical(p.steps[i-3].rates)) &&
      s.effort === selected[i%3] && s.output === (p.max_usd_micros>100000 ? expanded[i] : limits[i%3])[s.effort] &&
      s.reserved === panelPrice(s,s.input,s.output));
    total += s.reserved;
  });
  check(total === p.reserved_usd_micros);
}

export function validatePreview(p, panel = false, at = Date.now()) {
  const count = newsCount(p);
  const ids = count ? Array.from({ length:count }, (_,i) => 'N' + (i+1)) : ['A','B','C'];
  if (['US','CROSS'].includes(p.source)) {
    check(panel);
    ids.push('USA');
    const m=p.market;
    check(p.auto_forecast==='SECTOR_SPX_V2' && m && m.day===p.topic.evidence.USA.slice(0,10) &&
      m.cutoff.startsWith(m.day+'T') && Number.isFinite(Date.parse(m.cutoff)) && Array.isArray(m.late) &&
      Array.isArray(m.sectors) && m.sectors.every(k=>/^XL(K|E|F|V|Y|P|I|U|RE|B|C)$/.test(k)) &&
      (Object.keys(m.horizons).length===0 || [1,5,20].every((h,i)=>/^\d{4}-\d{2}-\d{2}$/.test(m.horizons[h]) &&
        m.horizons[h]>(i?m.horizons[i===1?1:5]:m.day))));
    check(canonical(m.late)===canonical(ids.slice(0,count).filter(id=>Date.parse(p.topic.evidence[id].split('｜').at(-1))>=Date.parse(m.cutoff))));
  }
  if (['EVENT','CROSS'].includes(p.source)) ids.push('TWSE','TPEX');
  if (panel) validatePanel(p);
  else {
    if (count) check(Array.isArray(p.input_limits) && p.input_limits.length === p.max_calls &&
      p.input_limits.every(n => integer(n) && n <= 8192));
    else check(p.input_limits === undefined);
    check(p.version === version && p.model === model && [1,2,3].includes(p.rounds) &&
      p.max_calls === p.rounds * 3 && p.input_upper === 8192 && [p.input_rate,p.output_rate].every(integer) &&
      p.reserved_usd_micros === (count ? p.input_limits.reduce((sum,n) => sum + price(p,n,512), 0) : price(p,8192,512) * p.max_calls));
  }
  check(p.enabled === true && p.provider_attempted === false && integer(p.max_usd_micros) &&
    p.reserved_usd_micros <= p.max_usd_micros && /^[a-f0-9]{64}$/.test(p.payload_sha256) && Number.isFinite(at) && Date.parse(p.expires_at) > at &&
    Object.keys(p.topic).sort().join() === 'evidence,proposition,question' &&
    canonical(Object.keys(p.topic.evidence).sort()) === canonical(ids.sort()) &&
    [p.topic.question,p.topic.proposition].every(t => typeof t === 'string' && t.length && [...t].length <= 500) &&
    Object.entries(p.topic.evidence).every(([id,t]) => typeof t === 'string' && t.length &&
      [...t].length <= (panel && ((['EVENT','CROSS'].includes(p.source) && id === 'TWSE') || (p.source === 'CLOSE' && id === 'A')) ? 800 : 500)));
}

export function validateResume(p,failure,previous) {
  validatePreview(p,true);
  const {step,resume:r} = failure;
  check(panelFailure(failure) && step>1 && r && typeof r.id==='string' &&
    /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(r.id) && Date.parse(r.expires_at)>Date.now() &&
    integer(r.completed_cost) && failure.prior_failures===(previous?.failures ?? 0) &&
    r.failed_reserve===(previous?.failed_reserve ?? 0)+(failure.attempts===step ? p.steps[step-1].reserved : 0) &&
    r.remaining===p.steps.slice(step-1).reduce((n,s)=>n+s.reserved,0) &&
    r.completed_cost<=p.reserved_usd_micros-r.remaining &&
    r.completed_cost+r.failed_reserve+r.remaining<=p.max_usd_micros);
  return {...r,failures:failure.prior_failures+Number(failure.attempts===step)};
}

export async function validateResult(p, result, resume) {
  const failedReserve = resume?.failed_reserve ?? 0;
  const panel = p.version === panelVersion;
  check(result.version === p.version && (panel || result.model === model) && result.payload_sha256 === p.payload_sha256 &&
    result.provider_attempted === true && result.execution_permission === false && result.ledger_write_permission === false &&
    result.actual_billed_usd_micros === null && result.attempts===p.max_calls+(resume?.failures ?? 0) &&
    (!panel || (result.failed_reserve ?? 0)===failedReserve) &&
    Array.isArray(result.usage) && result.usage.length === p.max_calls);
  const { turns, ...topic } = result.case;
  check(canonical(topic) === canonical(p.topic) && Array.isArray(turns) && turns.length === p.max_calls);
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(canonical(result.case)));
  check(Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2,'0')).join('') === result.case_sha256);
  let cost = 0;
  turns.forEach((t, i) => {
    const refs = t.refs;
    const n = newsCount(p);
    const [speech, review, ...extra] = t.text.split('｜逐則：');
    check(!extra.length && (n ? review?.split('；').length === n && review.split('；').every((v,j) =>
      v.startsWith('N' + (j+1) + ' ') && v.length < 32) : review === undefined));
    const future=panel && n>0;
    const plans=i===3 && p.auto_forecast==='SECTOR_SPX_V2';
    if (future) {
      check(typeof t.future==='string' && t.future.trim() && [...t.future].length<=80 &&
        !/[\p{C}\p{Zl}\p{Zp}｜]/u.test(t.future));
      const mentioned=(speech+' '+t.future).normalize('NFKC').match(/(?<![a-z0-9_])(?:N\d+|USA|TWSE|TPEX)(?![a-z0-9_])/gi) ?? [];
      check(mentioned.every(id=>refs.includes(id.toUpperCase())) && review.split('；').every((v,j)=>
        (!v.includes(' 採用') || refs.includes('N'+(j+1))) &&
        (!p.market?.late.includes('N'+(j+1)) || v.endsWith(' 排除，時間不符'))));
    }
    if (plans) {
      const rows=t.forecasts;
      check(Array.isArray(rows) && rows.length<=3 && new Set(rows.map(r=>r.sector)).size===rows.length &&
        rows.every(r=>Object.keys(r).sort().join()==='direction,news,sector' && p.market.sectors.includes(r.sector) &&
          refs.includes('USA') && /^N\d+$/.test(r.news) && refs.includes(r.news) && ['UP','DOWN'].includes(r.direction)));
      check(!p.market.sectors.length ? result.registration==='NO_BASE' : !rows.length ? result.registration==='NONE' : !p.market.horizons[1] ? result.registration==='CLOSED' :
        ['UNKNOWN','SAVED'].includes(result.registration));
    }
    check(Object.keys(t).sort().join() === (plans?'forecasts,':'')+(future?'future,':'')+'refs,reply_to,role,stance,text' && t.role === roles[i%3] &&
      JSON.stringify(t.reply_to) === JSON.stringify(targets(i)) &&
      ['FOR','AGAINST','OPEN'].includes(t.stance) && typeof t.text === 'string' && speech.trim() && speech.length <= (panel ? 560 : 160) &&
      Array.isArray(refs) && (refs.length || t.stance === 'OPEN') && new Set(refs).size === refs.length &&
      refs.every(id => typeof id === 'string' && Object.hasOwn(topic.evidence,id)));
    const u = result.usage[i];
    if (panel) {
      const step = p.steps[i];
      const parts = speech.split('｜回應#');
      const [body,challenge,...duplicates] = parts[0].split('｜檢驗：');
      check(!duplicates.length && body.trim() && body.length <= 160);
      if (i>=3 && p.challenge_policy==='NEW_OR_COUNTER_V1') {
        check(challenge && challenge.length<=140);
        const quote = /^新引證 (\w+)「(.+)」→(.+)$/u.exec(challenge);
        if (quote) {
          const [,id,basis] = quote;
          check(refs.includes(id) && topic.evidence[id].includes(basis) && !turns.slice(0,i).some(prev=>prev.refs.includes(id)));
        } else {
          check(challenge.startsWith('假設反例 ' + refs[0] + ' 若') && /若.+，則.+$/u.test(challenge));
        }
      } else check(challenge===undefined);
      check(refs.length && parts.length === step.reply_to.length+1 &&
        step.reply_to.every((id,j) => parts[j+1].startsWith(id+' ') && parts[j+1].length <= 122 &&
          parts[j+1].slice(2).trim().length >= 3 && (t.role !== 'CRO' || /[?？]$/.test(parts[j+1]))) &&
        u.provider === step.provider && u.model === step.model && integer(u.input) && u.input <= step.input &&
        integer(u.output) && u.output <= step.output && u.estimated_usd_micros === panelPrice(step,u.input,u.output));
      cost += u.estimated_usd_micros;
      return;
    }
    const output = u.total_tokens - u.input_tokens;
    check(integer(u.input_tokens) && u.input_tokens <= (p.input_limits?.[i] ?? 8192) && integer(u.total_tokens) &&
      integer(u.output_tokens) && u.output_tokens <= output && output <= 512);
    cost += price(p, u.input_tokens, output);
  });
  check(cost === result.estimated_usd_micros && cost <= p.reserved_usd_micros && cost+failedReserve<=p.max_usd_micros);
  return turns;
}

async function receive(response, preview, notify) {
  check(response.headers.get('content-type')?.startsWith('application/x-ndjson'));
  const reader = response.body.pipeThrough(new TextDecoderStream('utf-8', { fatal:true })).getReader();
  let buffer = '', count = 0, size = 0, result;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.length;
    check(size <= 32768);
    const lines = (buffer + value).split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      const row = JSON.parse(line);
      check(!result);
      if (count === preview.max_calls) result = row;
      else {
        check(Object.keys(row).sort().join() === 'role,seq' && row.seq === count + 1 && row.role === roles[count%3]);
        notify({ phase:row.role, seq:++count, total:preview.max_calls });
      }
    }
  }
  check(!buffer && result);
  const turns = await validateResult(preview, result);
  notify({ turns, source:preview.source, topic:preview.topic, cost:money(result.estimated_usd_micros)+(result.archived===false?' · 保存未確認，請勿重送':'') });
}

function panelDetails(container,p) {
  const summary = document.createElement('strong');
  summary.textContent = (profiles[p.depth] ?? '自訂') + ' · 2 輪交叉質詢 · 最多 6 次呼叫';
  if (p.challenge_policy==='NEW_OR_COUNTER_V1') summary.textContent += ' · 第二輪每人須補新引證或假設反例';
  if (p.market) summary.textContent += !p.market.sectors.length ? '。缺少產業 ETF 基準，本場不登記。' : p.market.horizons[1] ?
    '。確認付費即同意完成後自動登記 #4 明確假說並保存末輪模型與命題立場，最多 3 個產業 ETF 相對 SPX，採未還原價，驗證日 '+Object.values(p.market.horizons).join('、')+'（第 1、5、20 交易日）。無方向不登記。' :
    '。已過登記時限或交易日不足，本場不登記。';
  const list = document.createElement('dl');
  for (const [i,[,id,role,provider]] of seats.entries()) {
    const label = document.createElement('dt');
    label.textContent = role + ' · ' + provider;
    const amount = document.createElement('dd');
    amount.textContent = money(p.steps[i].reserved + p.steps[i+3].reserved);
    const detail = document.createElement('small');
    const step = p.steps[i];
    detail.textContent = id + ' × 2 · ' + levels[step.effort] + ' · 第一輪 ' + step.output + ' ／ 第二輪 ' + p.steps[i+3].output;
    label.append(detail);
    list.append(label,amount);
  }
  const total = document.createElement('div');
  total.className = 'panel-total';
  total.textContent = '預估預留 ' + money(p.reserved_usd_micros) + ' ／ 預算 ' + money(p.max_usd_micros);
  const evidence = document.createElement('details');
  const heading = document.createElement('summary');
  heading.textContent = '查看證據與六次呼叫明細';
  const detail = document.createElement('div');
  detail.textContent = [...Object.entries(p.topic.evidence).map(([key,value])=>key+' · '+value),
    ...p.steps.map((step,i)=>'#'+(i+1)+' '+step.role+' · '+step.output+' tokens · '+money(step.reserved)+' · '+step.task)].join('\n');
  evidence.append(heading,detail);
  const warning = document.createElement('div');
  warning.textContent = '每次輸出上限（tokens）含推理，耗盡可能中斷。確認後議題、證據及先前發言送至上述三家。每場可能計費，所有辯論共用臺北每日 US$0.20、每月 US$5 額度。完成後保存議題、證據、發言及用量供回放。離開仍可能扣款。' +
    (p.max_usd_micros>100000 ? '中斷時伺服器可暫存已核對的公開發言與用量，15 分鐘內可確認續跑。' : '');
  container.replaceChildren(summary,list,total,evidence,warning);
}

export function createDebate(client, owner, frame, apiKey, evidence, onComplete = () => {}) {
  const dialog = document.querySelector('#debate');
  const confirm = dialog.querySelector('#debate-confirm');
  const message = dialog.querySelector('p');
  const details = dialog.querySelector('#panel-details');
  let job;
  function clear() {
    job?.abort();
    job = null;
    dialog.close();
    confirm.onclick = null;
    confirm.textContent = '確認付費生成';
    message.textContent = '';
    details.replaceChildren();
  }
  dialog.querySelector('#debate-cancel').onclick = clear;
  dialog.oncancel = clear;
  window.addEventListener('message', async event => {
    const target = frame()?.contentWindow, uid = owner();
    if (!target || event.source !== target || event.origin !== location.origin || typeof event.data !== 'string') return;
    const match = /^AOS_(DEBATE|PANEL)_(PREVIEW|MORNING|CLOSE|EVENT|US|CROSS)(?:_([a-z-]+))?$/.exec(event.data);
    if (!match) return;
    const panel = match[1] === 'PANEL';
    const depth = match[3];
    if (panel ? !validDepth(depth) : depth !== undefined) return;
    const source = match[2] === 'PREVIEW' ? undefined : match[2];
    if (!panel && ['US','CROSS'].includes(source)) return;
    if (!uid || job || document.querySelector('dialog[open]')) {
      target.postMessage({ type:'AOS_DEBATE', unavailable:!uid, busy:Boolean(uid) }, location.origin);
      return;
    }
    evidence.reset();
    const controller = job = new AbortController();
    const current = () => job === controller && uid === owner() && target === frame()?.contentWindow;
    const notify = data => {
      if (current()) target.postMessage({ type:'AOS_DEBATE', ...data }, location.origin);
    };
    let failure;
    async function post(body) {
      const { data, error } = await client.auth.getSession();
      check(current() && !controller.signal.aborted && !error && data.session?.user.id === uid && data.session.access_token);
      const response = await fetch(panel ? panelEndpoint : endpoint, { method:'POST', redirect:'error', signal:controller.signal,
        headers:{ Authorization:'Bearer ' + data.session.access_token, apikey:apiKey, 'Content-Type':'application/json',
          Accept:panel || body.action === 'prepare' ? 'application/json' : 'application/x-ndjson' }, body:JSON.stringify({ ...body, source, depth }) });
      if (body.action==='generate' && response.status===429) {
        const {code}=await response.json();
        const reason=({SPEND_DAY:'今日額度不足',SPEND_MONTH:'本月額度不足',SPEND_STALE:'日期或授權已變更'})[code]??'無法預留額度';
        throw Error('LIMIT:'+reason);
      }
      if (panel && body.action === 'prepare' && response.status === 400) throw Error('DEPTH_UNAVAILABLE');
      if (panel && body.action === 'prepare' && response.status === 503) throw Error('PANEL_DISABLED');
      if (panel && response.status === 413) throw Error('PANEL_TOO_LARGE');
      if (source && response.status === 413) throw Error('NEWS_TOO_LARGE');
      if (body.resume_id && response.status===409) throw Error('RESUME_UNAVAILABLE');
      if (source && [400,409].includes(response.status)) throw Error('SOURCE_CHANGED');
      if (panel && body.action === 'generate' && response.status === 502 && current()) {
        failure = await response.json();
        notify({ failed:true, panel:true, diagnostic:panelFailure(failure) });
        return null;
      }
      check(response.ok && current());
      return response;
    }
    confirm.disabled = true;
    dialog.querySelector('h2').textContent = (panel ? '三模型辯論' : 'Gemini 辯論') + (source ? ' · 公開研究' : ' · 合成議題');
    message.textContent = '正在核對預算，尚未呼叫模型。';
    try {
      dialog.showModal();
      message.parentElement.scrollTop = 0;
      notify({ previewOpen:true });
    } catch {
      notify({ unavailable:true });
      clear();
      return;
    }
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const p = await (await post({ action:'prepare' })).json();
      if (!current()) return;
      check(!controller.signal.aborted && (!panel || p.depth === depth) && p.source === (panel && !source ? 'SAMPLE' : source));
      const over = panel && p.enabled === false && p.reserved_usd_micros > p.max_usd_micros;
      if (over) {
        validatePanel(p);
        check(integer(p.max_usd_micros));
        message.textContent = '超過單場預算，請取消並調低思考深度。尚未呼叫模型。';
        panelDetails(details,p);
        return;
      }
      validatePreview(p,panel);
      if (panel) {
        message.textContent = p.topic.question + '\n待驗證命題 · ' + p.topic.proposition;
        panelDetails(details,p);
      } else message.textContent = [p.topic.question, p.topic.proposition, ...Object.entries(p.topic.evidence).map(([id,text]) => id + ' · ' + text), model + ' · ' + p.rounds + ' 輪 · 最多 ' + p.max_calls + ' 次呼叫',
        '單場預估預留 ' + money(p.reserved_usd_micros) + '，預算 ' + money(p.max_usd_micros),
        (source ? '將上述公開議題、證據及辯論發言送往 Gemini。' : '只送合成資料。') + '每次確認都可能計費，所有辯論共用臺北每日 US$0.20、每月 US$5 額度。完成後保存議題、證據、發言及用量供回放。離開頁面仍可能產生費用。'].join('\n');
      confirm.disabled = false;
      let resume;
      confirm.onclick = async e => {
        if (!e.isTrusted || !current() || confirm.disabled) return;
        confirm.disabled = true;
        let offered = false;
        dialog.close();
        const timeout = setTimeout(() => controller.abort(), 130000);
        try {
          validatePreview(p,panel);
          notify({ pending:true, panel });
          if (resume && Date.parse(resume.expires_at)<=Date.now()) throw Error('RESUME_UNAVAILABLE');
          const response = await post({ action:'generate', payload_sha256:p.payload_sha256, auto_forecast:p.auto_forecast, resume_id:resume?.id });
          if (!response) {
            if (!current() || !failure?.resume) return;
            resume = validateResume(p,failure,resume);
            const step = failure.step;
            dialog.querySelector('h2').textContent = '續跑三模型辯論 · 已完成 ' + (step-1) + '／6';
            message.textContent = [panelFailure(failure),p.topic.question,
              '保留已核對的發言，從第 ' + step + ' 次繼續。取消後無法取回。',
              '已完成估算 ' + money(resume.completed_cost) + '，中斷請求按上限預留 ' + money(resume.failed_reserve),
              '本次最多再呼叫 ' + (7-step) + ' 次，預留 ' + money(resume.remaining),
              '累計最多 ' + money(resume.completed_cost+resume.failed_reserve+resume.remaining) + ' ／ ' + money(p.max_usd_micros),
              (p.market?.horizons[1] && p.market.sectors.length ? '完成後仍會自動登記 #4 明確假說並保存末輪模型與命題立場。' : '')+'限本頁，15 分鐘內且證據與費率未變才可續跑。確認後會再送出議題、證據及先前發言，可能再計費。'].join('\n');
            details.replaceChildren();
            for (const s of p.steps.slice(step-1)) {
              const row = document.createElement('div');
              row.textContent = s.model+' · '+s.output+' tokens · '+money(s.reserved);
              details.append(row);
            }
            confirm.textContent = '確認付費續跑';
            dialog.showModal();
            message.parentElement.scrollTop = 0;
            confirm.disabled = false;
            offered = true;
            return;
          }
          if (panel) {
            const result = await response.json();
            const turns = await validateResult(p,result,resume);
            if (source && current()) evidence.attach(result.case_sha256,turns);
            notify({ turns,source,market:p.market,registration:result.registration,case_sha256:result.case_sha256,topic:p.topic,cost:money(result.estimated_usd_micros)+(result.archived===false?' · 保存未確認，請勿重送':'')+
              (resume ? '（六次完成用量，另有中斷請求預留 '+money(resume.failed_reserve)+'，實扣未核實）' : ''),models:seats.map(s=>s[1]),depth,kind:'PANEL' });
            onComplete();
          } else {
            await receive(response,p,notify);
            onComplete();
          }
        } catch (error) {
          notify(error.message.startsWith('LIMIT:') ? {budget:error.message.slice(6)+'，本次未呼叫模型。請查看辯論紀錄。'} :
            error.message==='RESUME_UNAVAILABLE' ? {failed:true,diagnostic:'續跑已失效、已使用或資料已變動。'} :
            error.message === 'SOURCE_CHANGED' ? { changed:true } : { failed:true });
        } finally {
          clearTimeout(timeout);
          if (current() && !offered) clear();
        }
      };
    } catch (error) {
      if (current()) message.textContent = error.message === 'DEPTH_UNAVAILABLE' ?
        '目前的三模型通道不支援此思考設定，尚未呼叫模型。' : error.message === 'PANEL_DISABLED' ?
        '三模型通道未啟用，請核對金鑰、費率及預算期限。尚未呼叫模型。' : error.message === 'PANEL_TOO_LARGE' ?
        '議題超過三模型輸入上限，請改選單一來源。尚未呼叫模型。' : error.message === 'NEWS_TOO_LARGE' ?
        '全則晨報超出單場輸入上限，未截取部分新聞，也未呼叫模型。' : error.message === 'SOURCE_CHANGED' ?
        ['US','CROSS'].includes(source) ? '無法核對完整晨報或市場資料。美股須有近 7 日標普與那斯達克收盤，跨市場另需台股資料。尚未呼叫模型。' :
        '近 14 日內缺少可核對資料。晨報須完整逐則交付，市場對照須有收盤紀錄。可改選單一來源，尚未呼叫模型。' : '辯論未啟用或預算無法核對。尚未送出模型請求。';
    } finally {
      clearTimeout(timer);
    }
  });
  return { clear };
}
