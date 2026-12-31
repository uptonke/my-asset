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
  if (!['MORNING','EVENT'].includes(p.source)) return 0;
  const n = Object.keys(p.topic.evidence).length - (p.source === 'EVENT' ? 2 : 0);
  check(n > 0 && n <= (p.source === 'EVENT' ? 22 : 24));
  return n;
}

export function validatePreview(p) {
  const count = newsCount(p);
  const ids = count ? Array.from({ length:count }, (_,i) => 'N' + (i+1)) : ['A','B','C'];
  if (p.source === 'EVENT') ids.push('TWSE','TPEX');
  if (count) check(Array.isArray(p.input_limits) && p.input_limits.length === p.max_calls &&
    p.input_limits.every(n => integer(n) && n <= 8192));
  else check(p.input_limits === undefined);
  check(p.version === version && p.model === model && p.enabled === true && p.provider_attempted === false &&
    /^[a-f0-9]{64}$/.test(p.payload_sha256) && Date.parse(p.expires_at) > Date.now() &&
    [1,2,3].includes(p.rounds) && p.max_calls === p.rounds * 3 && p.input_upper === 8192 &&
    [p.input_rate,p.output_rate,p.max_usd_micros].every(integer) &&
    p.reserved_usd_micros === (count ? p.input_limits.reduce((sum,n) => sum + price(p,n,512), 0) : price(p,8192,512) * p.max_calls) && p.reserved_usd_micros <= p.max_usd_micros &&
    Object.keys(p.topic).sort().join() === 'evidence,proposition,question' &&
    canonical(Object.keys(p.topic.evidence).sort()) === canonical(ids.sort()) &&
    [p.topic.question,p.topic.proposition,...Object.values(p.topic.evidence)].every(t => typeof t === 'string' && t.length && [...t].length <= 500));
}

export async function validateResult(p, result) {
  check(result.version === version && result.model === model && result.payload_sha256 === p.payload_sha256 &&
    result.provider_attempted === true && result.execution_permission === false && result.ledger_write_permission === false &&
    result.actual_billed_usd_micros === null && result.attempts === p.max_calls &&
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
    check(Object.keys(t).sort().join() === 'refs,reply_to,role,stance,text' && t.role === roles[i%3] &&
      JSON.stringify(t.reply_to) === JSON.stringify(i === 0 ? [] : i%3 === 1 ? [i] : [i-1,i]) &&
      ['FOR','AGAINST','OPEN'].includes(t.stance) && typeof t.text === 'string' && speech.trim() && speech.length <= 160 &&
      Array.isArray(refs) && (refs.length || t.stance === 'OPEN') && new Set(refs).size === refs.length &&
      refs.every(id => typeof id === 'string' && Object.hasOwn(topic.evidence,id)));
    const u = result.usage[i], output = u.total_tokens - u.input_tokens;
    check(integer(u.input_tokens) && u.input_tokens <= (p.input_limits?.[i] ?? 8192) && integer(u.total_tokens) &&
      integer(u.output_tokens) && u.output_tokens <= output && output <= 512);
    cost += price(p, u.input_tokens, output);
  });
  check(cost === result.estimated_usd_micros && cost <= p.reserved_usd_micros);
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
  notify({ turns, source:preview.source, topic:preview.topic, cost:money(result.estimated_usd_micros) });
}

export function createDebate(client, owner, frame, apiKey) {
  const dialog = document.querySelector('#debate');
  const confirm = dialog.querySelector('#debate-confirm');
  const message = dialog.querySelector('p');
  let job;
  function clear() {
    job?.abort();
    job = null;
    dialog.close();
    confirm.onclick = null;
    message.textContent = '';
  }
  dialog.querySelector('#debate-cancel').onclick = clear;
  dialog.oncancel = clear;
  window.addEventListener('message', async event => {
    const target = frame()?.contentWindow, uid = owner();
    if (!target || event.source !== target || event.origin !== location.origin ||
        !['AOS_DEBATE_PREVIEW','AOS_DEBATE_MORNING','AOS_DEBATE_CLOSE','AOS_DEBATE_EVENT'].includes(event.data)) return;
    const source = event.data === 'AOS_DEBATE_PREVIEW' ? undefined : event.data.slice('AOS_DEBATE_'.length);
    if (!uid || job || document.querySelector('dialog[open]')) {
      target.postMessage({ type:'AOS_DEBATE', unavailable:!uid, busy:Boolean(uid) }, location.origin);
      return;
    }
    const controller = job = new AbortController();
    const current = () => job === controller && uid === owner() && target === frame()?.contentWindow;
    const notify = data => {
      if (current()) target.postMessage({ type:'AOS_DEBATE', ...data }, location.origin);
    };
    async function post(body) {
      const { data, error } = await client.auth.getSession();
      check(current() && !controller.signal.aborted && !error && data.session?.user.id === uid && data.session.access_token);
      const response = await fetch(endpoint, { method:'POST', redirect:'error', signal:controller.signal,
        headers:{ Authorization:'Bearer ' + data.session.access_token, apikey:apiKey, 'Content-Type':'application/json',
          Accept:body.action === 'prepare' ? 'application/json' : 'application/x-ndjson' }, body:JSON.stringify({ ...body, source }) });
      if (source && response.status === 413) throw Error('NEWS_TOO_LARGE');
      if (source && [400,409].includes(response.status)) throw Error('SOURCE_CHANGED');
      check(response.ok && current());
      return response;
    }
    confirm.disabled = true;
    dialog.querySelector('h2').textContent = source ? 'Gemini 辯論 · 今日公開議題' : 'Gemini 辯論 · 合成議題';
    message.textContent = '正在核對預算，尚未呼叫模型。';
    try {
      dialog.showModal();
      notify({ previewOpen:true });
    } catch {
      notify({ unavailable:true });
      clear();
      return;
    }
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const p = await (await post({ action:'prepare' })).json();
      check(p.source === source);
      validatePreview(p);
      if (!current()) return;
      message.textContent = [p.topic.question, p.topic.proposition, ...Object.entries(p.topic.evidence).map(([id,text]) => id + ' · ' + text), model + ' · ' + p.rounds + ' 輪 · 最多 ' + p.max_calls + ' 次呼叫',
        '單場預估預留 ' + money(p.reserved_usd_micros) + '，預算 ' + money(p.max_usd_micros),
        (source ? '將上述公開議題、證據及辯論發言送往 Gemini。' : '只送合成資料。') + '每次確認都可能計費，無跨場上限。離開頁面仍可能產生費用。'].join('\n');
      confirm.disabled = false;
      confirm.onclick = async e => {
        if (!e.isTrusted || !current() || confirm.disabled) return;
        confirm.disabled = true;
        dialog.close();
        const timeout = setTimeout(() => controller.abort(), 130000);
        try {
          validatePreview(p);
          notify({ pending:true });
          await receive(await post({ action:'generate', payload_sha256:p.payload_sha256 }), p, notify);
        } catch (error) {
          notify(error.message === 'SOURCE_CHANGED' ? { changed:true } : { failed:true });
        } finally {
          clearTimeout(timeout);
          if (current()) clear();
        }
      };
    } catch (error) {
      if (current()) message.textContent = error.message === 'NEWS_TOO_LARGE' ?
        '全則晨報超出單場輸入上限，未截取部分新聞，也未呼叫模型。' : error.message === 'SOURCE_CHANGED' ?
        '今日公開證據不足或無法核對。晨報需完整逐則交付。盤後資料須等交易日發布，休市不沿用舊資料。尚未呼叫模型。' : '辯論未啟用或預算無法核對。尚未送出模型請求。';
    } finally {
      clearTimeout(timer);
    }
  });
  return { clear };
}
