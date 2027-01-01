const outcomes = { HIT:'符合方向', MISS:'方向相反', FLAT:'持平', MISSING:'缺資料，未驗證' };
const labels = { FOR:'支持', AGAINST:'反對', OPEN:'保留', UP:'預期跑贏', DOWN:'預期跑輸' };
const groups = { horizon:'驗證期限', sector:'產業 ETF', direction:'預期方向', event:'事件類型', model:'末輪命題立場對照' };
const count = row => row.hits + row.misses + row.flat;
const rate = row => count(row) ? (100 * row.hits / count(row)).toFixed(1)+'%' : '—';
const spread = n => n == null ? '—' : (n>0?'+':'')+n;

function validStats(rows) {
  if (!Array.isArray(rows)) return false;
  const totals=rows.filter(r=>r.axis==='all');
  return !rows.length || (totals.length===1 && rows.every(r=>
    typeof r.label==='string' && [r.hits,r.misses,r.flat,r.missing,r.pending,r.total,r.cases].every(n=>Number.isSafeInteger(n) && n>=0) &&
    r.cases<=r.total && count(r)+r.missing+r.pending===r.total && (count(r) ? Number.isFinite(r.mean_pp) : r.mean_pp===null)));
}

function el(tag,text) {
  const node=document.createElement(tag);
  if (text!=null) node.textContent=text;
  return node;
}

function summary(row) {
  return row ? '符合 '+row.hits+' · 相反 '+row.misses+' · 持平 '+row.flat+' · 待結算 '+row.pending+' · 缺資料 '+row.missing : '無到期假說';
}

function breakdown(axis,rows) {
  const box=el('details');
  box.open=axis==='horizon';
  const table=el('table');
  const head=table.createTHead().insertRow();
  for (const name of [groups[axis],'已驗證','命中率','平均差']) head.append(el('th',name));
  const body=table.createTBody();
  for (const row of rows) {
    const tr=body.insertRow();
    const name=axis==='horizon' ? row.label+' 日' : row.label.split(' ').map(x=>labels[x]??x).join(' ');
    tr.append(el('th',name),el('td',count(row)));
    const cell=el('td',rate(row));
    if (count(row)) {
      const bar=el('progress');
      bar.className='score-bar';
      bar.max=count(row);
      bar.value=row.hits;
      bar.setAttribute('aria-label',name+' 命中筆數');
      cell.append(bar);
    }
    tr.append(cell,el('td',spread(row.mean_pp)));
  }
  box.append(el('summary',groups[axis]),table);
  return box;
}

export function createPerformance(client,owner,frame=()=>{}) {
  const dialog=document.querySelector('#performance');
  const content=document.querySelector('#performance-content');
  const badge=document.querySelector('#performance-badge');
  const notice=document.querySelector('#performance-notice');
  let request,timer,brief,latestSummary=null;

  function syncFrame() {
    const target=frame?.()?.contentWindow;
    if (target) target.postMessage({type:'AOS_PERFORMANCE_SYNC',summary:latestSummary},location.origin);
  }

  function openDialog() {
    if (!owner() || !timer || document.querySelector('dialog[open]')) return;
    dialog.showModal();
    dialog.scrollTop=0;
    load();
  }

  function render({stats,items,unread,yesterday}) {
    const all=stats.find(r=>r.axis==='all');
    const yesterdayRow=stats.find(r=>r.axis==='yesterday');
    const horizons=['1','5','20'].map(h=>{
      const r=stats.find(x=>x.axis==='horizon' && x.label===h);
      return r ? {horizon:h,verified:count(r),total:r.total,hits:r.hits,misses:r.misses,flat:r.flat,pending:r.pending,missing:r.missing,rate:rate(r),mean_pp:r.mean_pp} : null;
    }).filter(Boolean);
    latestSummary={
      yesterday,
      unread,
      all:all ? {cases:all.cases,verified:count(all),total:all.total,hits:all.hits,misses:all.misses,flat:all.flat,pending:all.pending,missing:all.missing,rate:rate(all),mean_pp:all.mean_pp} : null,
      horizons,
      yesterdaySummary:summary(yesterdayRow),
    };
    syncFrame();
    brief=[yesterday,...['hits','misses','flat','pending','missing'].map(k=>yesterdayRow ? yesterdayRow[k] : 0)];
    const digest='晨報 · '+yesterday+' 美股驗證 · '+summary(yesterdayRow);
    badge.hidden=!unread;
    badge.textContent=unread ? String(unread) : '';
    notice.textContent=(unread ? '結算通知 '+unread+' 筆未讀 · ' : '')+digest;
    content.replaceChildren(el('small','美股自動假說 · 全部歷史 · 基準 SPX'),el('p',digest));
    if (!all) {
      content.append(el('p','尚無自動登記的產業假說。'));
      return;
    }
    const hero=el('section');
    hero.className='score-result';
    hero.append(el('strong','命中率 '+rate(all)),el('p',all.cases+' 場 · 已驗證 '+count(all)+' / '+all.total+' 筆'),
      el('p','平均報酬差 '+spread(all.mean_pp)+' 個百分點'),el('p',summary(all)));
    content.append(hero,el('small','命中率含持平，排除待結算與缺資料。平均差為 ETF 減 SPX 的未還原價格報酬差（百分點），跑輸假說也保留原符號。'),
      el('small','同場與不同期限可能重疊，樣本非獨立，僅作描述。晨報按臺北昨日對應的紐約目標交易日彙整。'));
    if (items.length) {
      content.append(el('h3','未讀結算 · '+unread));
      const mark=el('button','將以下 '+items.length+' 筆標為已讀');
      mark.onclick=()=>load(items.map(i=>i.id));
      content.append(mark);
      for (const i of items) {
        const item=el('article');
        item.append(el('b',i.metric+' · '+labels[i.direction]+' · '+outcomes[i.status]),
          el('small',i.target+' 紐約 · 第 '+i.horizon+' 日 · '+i.debate),
          el('p',i.spread_pp==null?'無法比較':'相對 SPX '+spread(i.spread_pp)+' 個百分點'));
        content.append(item);
      }
    }
    for (const axis of Object.keys(groups)) {
      const rows=stats.filter(r=>r.axis===axis);
      if (rows.length) content.append(breakdown(axis,rows));
    }
    const covered=stats.find(r=>r.axis==='coverage')?.total??0;
    content.append(el('small','事件依新聞標題關鍵字分類。末輪立場涵蓋 '+covered+' / '+all.total+' 筆，對照同場 CIO 假說結果。命題立場不代表個別 ETF 預測。'));
  }

  async function load(ids=[]) {
    if (!owner() || !timer || request) return;
    const current=request=new AbortController();
    const timeout=setTimeout(()=>current.abort(),15000);
    if (dialog.open) content.replaceChildren(el('p','正在核對研究績效…'));
    try {
      const {data,error}=await client.rpc('aos_research_performance_v1',{p_seen:ids}).abortSignal(current.signal);
      if (current!==request) return;
      if (error || current.signal.aborted || !validStats(data?.stats) || !Array.isArray(data.items) ||
          !Number.isSafeInteger(data.unread) || data.unread<0 || data.items.length!==Math.min(50,data.unread) ||
          data.items.some(i=>!Object.hasOwn(outcomes,i.status) || typeof i.id!=='string' ||
            (i.status==='MISSING' ? i.spread_pp!==null : !Number.isFinite(i.spread_pp))) ||
          !/^\d{4}-\d\d-\d\d$/.test(data.yesterday)) throw Error();
      render(data);
    } catch {
      if (current!==request) return;
      brief=null;
      latestSummary=null;
      syncFrame();
      badge.hidden=true;
      badge.textContent='';
      notice.textContent='研究績效未核對';
      content.replaceChildren(el('p','無法核對結算與已讀狀態，請重新開啟研究績效。'));
    } finally {
      clearTimeout(timeout);
      if (current===request) request=null;
    }
  }

  document.querySelector('#performance-open').onclick=openDialog;
  document.querySelector('#performance-exit').onclick=()=>dialog.close();
  window.addEventListener('message',event=>{
    if (event.origin!==location.origin || event.source!==frame?.()?.contentWindow) return;
    if (event.data==='AOS_PERFORMANCE_OPEN') openDialog();
  });
  return {
    digest:()=>brief,
    syncFrame,
    open:openDialog,
    start() {
      document.querySelector('#performance-open').disabled=false;
      timer=setInterval(()=>{ if (!document.hidden && !dialog.open) load(); },300000);
      load();
    },
    reset() {
      clearInterval(timer);
      timer=null;
      document.querySelector('#performance-open').disabled=true;
      request?.abort();
      request=null;
      dialog.close();
      content.replaceChildren();
      notice.textContent=badge.textContent='';
      brief=null;
      latestSummary=null;
      badge.hidden=true;
    },
  };
}
