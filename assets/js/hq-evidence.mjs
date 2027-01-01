import { auditPanel } from '../hq/panel-audit.mjs?v=075';

const metrics = { TAIEX:'TWSE 加權指數', CBC:'央行 USD/TWD', FOREIGN:'上市外陸資淨額（不含外資自營商）', MANUAL:'人工查證' };
const units = { TAIEX:' 點', CBC:' 新臺幣／美元', FOREIGN:' 新臺幣元' };
const us = {SPX:'標普 500',IXIC:'那斯達克綜合',VIX:'VIX 波動率',XLK:'科技',XLE:'能源',XLF:'金融',XLV:'醫療',XLY:'非必需消費',XLP:'必需消費',XLI:'工業',XLU:'公用事業',XLRE:'不動產',XLB:'原材料',XLC:'通訊服務'};
for (const [key,label] of Object.entries(us)) {
  metrics[key] = key+' · '+label;
  units[key] = key.startsWith('XL') ? ' 美元' : ' 點';
}
const outcomes = { HIT:'符合方向', MISS:'方向相反', FLAT:'持平', MISSING:'缺資料，未驗證', CLOSED:'未發布，未驗證', RESOLVED:'人工結案' };
const time = new Intl.DateTimeFormat('zh-TW',{timeZone:'Asia/Taipei',dateStyle:'short',timeStyle:'short'});

function baseText(metric,base) {
  return '基準 · ' + (base.day ? base.day + ' 收盤 ' : '') + base.value + units[metric];
}

function line(tag,text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}

export function createEvidence(client,owner,frame) {
  const dialog = document.querySelector('#evidence');
  const section = dialog.querySelector('section'), status = dialog.querySelector('[role=status]');
  const field = name => dialog.querySelector('#evidence-' + name);
  const choice = field('choice'), metric = field('metric'), direction = field('direction'), day = field('day');
  const add = field('add'), list = field('list');
  const horizon = field('horizon');
  const group = document.createElement('optgroup');
  group.label = '美股 · 紐約收盤';
  for (const key of Object.keys(us)) group.append(new Option(metrics[key],key));
  metric.add(group,1);
  let panel, bases, request, dates;

  function reset() {
    panel = null;
    dismiss();
  }

  function dismiss() {
    request = null;
    dialog.close();
    section.hidden = true;
    choice.replaceChildren();
    list.replaceChildren();
    field('quote').textContent = field('base').textContent = status.textContent = '';
    bases = dates = null;
    horizon.replaceChildren();
  }

  function preview() {
    const manual = metric.value === 'MANUAL';
    const base = bases[metric.value];
    const american = Object.hasOwn(us,metric.value);
    horizon.parentElement.hidden = field('us-note').hidden = !american;
    day.parentElement.hidden = field('tw-note').hidden = american;
    field('quote').textContent = choice.value;
    field('auto').hidden = manual;
    field('base').textContent = base ? baseText(metric.value,base) : '最近收盤基準未核對，暫時無法登記。';
    const valid = american ? dates[horizon.value] : day.value && day.validity.valid && ![0,6].includes(day.valueAsDate.getUTCDay());
    if (american && !valid) field('base').textContent='目前沒有可登記的美股基準。請在收盤入庫後至下次開盤前登記。';
    add.disabled = !choice.value || (!manual && (!base || !direction.value || !valid));
  }

  function card(task) {
    const row = document.createElement('article');
    const manual = task.metric === 'MANUAL';
    const result = task.status === 'PENDING' ? (manual ? '待人工查證' : '待盤後驗證') : outcomes[task.status] ?? '未核對';
    row.append(line('strong',result + ' · ' + metrics[task.metric]),line('p',task.excerpt));
    if (task.benchmark) {
      row.append(line('p',task.target+' 紐約 · 第 '+task.horizon+' 交易日 · 預期'+(task.direction==='UP'?'跑贏':'跑輸')+' SPX'),
        line('small',baseText(task.metric,task.baseline)+' ／ SPX '+task.benchmark.value+' 點'));
      if (task.spread_pp!=null) row.append(line('p','相對 SPX · '+task.spread_pp+' 個百分點'),
        line('small','未還原收盤 · '+task.actual+' 美元 ／ SPX '+task.benchmark_actual+' 點'));
    } else if (!manual) {
      row.append(line('p',task.target + (task.horizon ? ' 紐約 · 第 '+task.horizon+' 交易日' : '') + ' 預期' + (task.direction === 'UP' ? '高於' : '低於') + '基準'),
        line('small',baseText(task.metric,task.baseline)));
      if (task.actual != null) row.append(line('p','實際 · ' + task.actual + units[task.metric]));
    }
    row.append(line('small','辯論 ' + task.case_hash.slice(0,10) + ' · 登記 ' + time.format(new Date(task.created_at)) +
      (task.checked_at ? ' · 結案 ' + time.format(new Date(task.checked_at)) : '')));
    if (manual && task.status === 'PENDING') {
      const close = line('button','人工結案');
      close.onclick = event => {
        if (event.isTrusted) load('aos_evidence_close_v1',{p_id:task.id});
      };
      row.append(close);
    }
    return row;
  }

  async function load(action,args,caseHash) {
    const uid = owner();
    if (request || !uid || !dialog.open) return;
    const token = request = {};
    const active = () => request === token && owner() === uid && dialog.open;
    section.hidden = true;
    list.replaceChildren();
    dialog.scrollTop = 0;
    status.textContent = action ? '正在儲存…' : '正在核對任務…';
    try {
      if (action) {
        const {error} = await client.rpc(action,args);
        if (!active()) return;
        if (error) throw error;
      }
      let {data,error} = await client.rpc('aos_evidence_tasks_v2');
      if (active() && error?.code==='PGRST202') ({data,error}=await client.rpc('aos_evidence_tasks_v1'));
      if (!active()) return;
      if (error) throw error;
      dialog.querySelector('h3').textContent=caseHash?'本場自動驗證 · 紐約交易日':'最近 100 筆 · 臺北時間';
      if (caseHash) {
        const tasks=data.tasks.filter(t=>t.case_hash===caseHash && t.benchmark).sort((a,b)=>a.metric.localeCompare(b.metric)||a.horizon-b.horizon);
        list.replaceChildren(...tasks.map(card));
        status.textContent=tasks.length?'登記與結案時間為臺北時間。':'最近 100 筆未找到本場紀錄，請勿重跑付費辯論。';
        return;
      }
      list.replaceChildren(...data.tasks.map(card));
      status.textContent = action ? '已儲存。' : data.tasks.length ? '' : '目前沒有證據任務。';
      if (panel && !action) {
        bases = data.bases;
        dates = data.horizons ?? {};
        horizon.replaceChildren(...[1,5,20].map(n=>new Option('第 '+n+' 交易日 · '+(dates[n] ?? '未開放'),String(n))));
        choice.replaceChildren(...panel.excerpts.map(t=>new Option(t,t)));
        day.min = day.value = data.first_day;
        day.max = data.last_day;
        metric.value = 'MANUAL';
        direction.value = '';
        preview();
        section.hidden = false;
      }
    } catch {
      if (active()) status.textContent = action ?
        '未能確認寫入。請重新開啟核對紀錄、基準與登記期限，同一任務不可改方向。' : '無法讀取證據任務，請稍後重新開啟。';
    } finally {
      if (active()) request = null;
    }
  }

  function open(caseHash) {
    if (!owner() || document.querySelector('dialog[open]')) return;
    dialog.showModal();
    load(undefined,undefined,caseHash);
  }

  add.onclick = event => {
    if (!event.isTrusted || !panel || add.disabled || section.hidden) return;
    const manual = metric.value === 'MANUAL';
    const common = {p_case:panel.hash,p_excerpt:choice.value,p_metric:metric.value};
    if (Object.hasOwn(us,metric.value)) {
      load('aos_us_register_v1',{...common,p_direction:direction.value,p_target:dates[horizon.value],
        p_horizon:Number(horizon.value),p_base:bases[metric.value]});
      return;
    }
    load('aos_evidence_add_v1',{...common,
      p_direction:manual ? null : direction.value,p_target:manual ? null : day.value,p_base:manual ? null : bases[metric.value]});
  };
  section.oninput = preview;
  field('exit').onclick = dialog.oncancel = dismiss;
  document.querySelector('#evidence-history').onclick = () => open();
  window.addEventListener('message',event=>{
    if (event.origin!==location.origin || event.source!==frame()?.contentWindow || typeof event.data!=='string') return;
    const ro = /^AOS_FORECAST_OPEN:([a-f0-9]{64})$/.exec(event.data);
    if (ro) return open(ro[1]);
    if (!panel) return;
    if (event.data==='AOS_EVIDENCE_OPEN') open();
    if (event.data==='AOS_FORECAST_OPEN') open(panel.hash);
    if (event.data==='AOS_EVIDENCE_CLEAR') reset();
  });
  return { reset, openCase:open, attach(hash,turns) {
    const excerpts = auditPanel(turns).gaps;
    turns.slice(3).forEach((turn,i)=>{
      const [body,challenge] = turn.text.split(/｜回應#|｜逐則：/)[0].split('｜檢驗：');
      excerpts.push('#' + (i+4) + ' ' + (challenge ?? body));
    });
    panel = {hash,excerpts};
  } };
}
