import { validatePreview, validateResult } from './hq-debate.mjs?v=0549.19';
import { profiles } from '../hq/panel-depth.mjs?v=5';

const money=n=>'US$'+(n/1e6).toFixed(6);
const time=new Intl.DateTimeFormat('zh-TW',{dateStyle:'short',timeStyle:'short',timeZone:'Asia/Taipei'});
const kind={AUTO:'自動三模型',PANEL:'手動三模型',GEMINI:'手動 Gemini'};
const source={US:'美股',CROSS:'跨市場',SAMPLE:'合成議題',EVENT:'台股',MORNING:'晨報',CLOSE:'盤後'};
const stance={FOR:'支持',AGAINST:'反對',OPEN:'保留'};

function el(tag,text) {
  const n=document.createElement(tag);
  n.textContent=text;
  return n;
}

function button(text,click) {
  const b=el('button',text);
  b.onclick=click;
  return b;
}

export function createHistory(client,owner) {
  const dialog=document.querySelector('#debate-history');
  const body=dialog.querySelector('section');
  const open=document.querySelector('#history-open');
  let pending,timer;
  function reset() {
    clearInterval(timer);
    pending?.abort();
    pending=null;
    body.replaceChildren();
    dialog.close();
  }

  function replay(p,r,turns,back) {
    const detail=el('details','');
    detail.append(el('summary','查看本場證據'));
    for (const [id,value] of Object.entries(p.topic.evidence)) detail.append(el('p',id+' · '+value));
    const controls=el('div','');
    const play=button('逐則播放',()=>{
      if (timer) return stop();
      let i=0;
      play.textContent='暫停';
      function advance() {
        if (document.hidden || i===rows.length) return stop();
        rows.forEach((row,j)=>row.classList.toggle('speaking',j===i));
        rows[i++].scrollIntoView({block:'nearest'});
      }
      timer=setInterval(advance,4500);
      advance();
    });
    function stop() {
      clearInterval(timer);
      timer=null;
      play.textContent='從頭播放';
    }
    controls.append(button('返回列表',back),play);
    body.append(controls,el('h3',p.topic.question),el('p',p.topic.proposition),
      el('small',(profiles[p.depth]??p.depth??p.model)+' · 完成用量估算 '+money(r.estimated_usd_micros)+
        (r.failed_reserve?' · 中斷預留 '+money(r.failed_reserve):'')+' · 回放不計費'),detail);
    if (p.market) body.append(el('p','歷史截止 '+p.market.cutoff+' · 時間排除 '+(p.market.late.join('、')||'無')));
    const rows=turns.map((t,i)=>{
      const article=el('article','');
      article.append(el('b','#'+(i+1)+' '+t.role+' · '+stance[t.stance]),el('small','第 '+(1+Math.floor(i/3))+' 輪 · '+(p.steps?.[i].model??p.model)));
      for (const text of t.text.split(/｜(?=回應#|檢驗：|逐則：)/u)) article.append(el('p',text));
      if (t.future) article.append(el('p','未來假說 · '+t.future));
      for (const f of t.forecasts??[]) article.append(el('p',f.news+' · '+f.sector+(f.direction==='UP'?' 跑贏':' 跑輸')+' SPX'));
      article.append(el('small','引用 '+t.refs.join('、')));
      body.append(article);
      return article;
    });
    if (r.registration) body.append(el('p','登記狀態 · '+({SAVED:'已登記',NONE:'無方向',NO_BASE:'缺基準',CLOSED:'已截止',UNKNOWN:'待核對'}[r.registration])));
  }

  async function load(before=null,item=null) {
    clearInterval(timer);
    timer=null;
    pending?.abort();
    const req=pending=new AbortController();
    const uid=owner();
    const active=()=>uid && uid===owner() && pending===req && dialog.open;
    if (!active()) return;
    const timeout=setTimeout(()=>req.abort(),15000);
    body.replaceChildren(el('p','正在核對辯論紀錄…'));
    dialog.scrollTop=0;
    try {
      const {data,error}=await client.rpc('aos_debate_history_v1',{p_before:before,p_id:item?.seq??null}).abortSignal(req.signal);
      if (!active()) return;
      if (!data || error || req.signal.aborted) throw Error();
      body.replaceChildren();
      if (item) {
        const {preview:p,result:r}=data;
        validatePreview(p,p.version==='AOS_PANEL_V1',Date.parse(item.started));
        const turns=await validateResult(p,r,{failed_reserve:r.failed_reserve??0,failures:r.attempts-p.max_calls});
        if (active()) replay(p,r,turns,()=>load(before));
        return;
      }
      if (![data.used,data.month_used,data.daily,data.monthly].every(n=>Number.isSafeInteger(n)&&n>=0) ||
          !Array.isArray(data.runs) || data.runs.length>20) throw Error();
      body.append(el('strong',data.day+' 臺北 · 辯論預算'),
        el('p','今日 '+money(data.used)+' / '+money(data.daily)),
        el('p','本月 '+money(data.month_used)+' / '+money(data.monthly)),
        el('small','含手動與自動辯論的估算及未確認預留。實扣以供應商帳單為準。'));
      if (before) body.append(button('最新紀錄',()=>load()));
      if (!data.runs.length) body.append(el('p','沒有更多辯論紀錄。'));
      for (const run of data.runs) {
        const row=el('article','');
        row.append(el('b',kind[run.kind]+' · '+source[run.source]),el('small',time.format(new Date(run.started))+' 臺北 · 本次 '+money(run.amount)));
        if (run.state==='DONE') row.append(button('完整回放',()=>load(before,run)));
        else row.append(el('p',run.state==='INTERRUPTED'?'中斷 · 無完整結果':'已預留 · 結果未確認'));
        body.append(row);
      }
      if (data.runs.length===20) body.append(button('更早紀錄',()=>load(data.runs.at(-1).seq)));
    } catch {
      if (active()) body.replaceChildren(el('p','紀錄無法核對，未重新呼叫模型。'),button('返回列表',()=>load()));
    } finally { clearTimeout(timeout); }
  }
  open.onclick=()=>{
    if (!owner()) return;
    dialog.showModal();
    load();
  };
  dialog.querySelector('button').onclick=reset;
  dialog.oncancel=reset;
  return {reset};
}
