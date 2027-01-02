import { boundedText, strictJSON } from '../aos-gemini-planner-v110b/planner.mjs';

export const taipeiDay = ms => new Date(ms + 28800000).toISOString().slice(0,10);

function recent(value, today, days = 14) {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const ms = Date.parse(value);
  return Number.isFinite(ms) && taipeiDay(ms) === value && value <= today && Date.parse(today) - ms <= days * 86400000;
}

function session(now, day, market) {
  const local = new Date(now + 28800000);
  const time = local.toISOString().slice(11,16);
  if (market?.day === day) return '盤後研究';
  if (market?.closed || [0,6].includes(local.getUTCDay())) return '假日研究';
  if (time < '08:30') return '隔夜研究';
  if (time < '09:00') return '盤前研究';
  if (time < '13:30') return '盤中研究';
  return market ? '收盤待確認' : '晨報研究';
}

function fredLine(series, today) {
  const units={DGS2:'%',DGS10:'%',DTWEXBGS:'點',DCOILWTICO:'美元/桶'};
  if (!series || typeof series!=='object' || Array.isArray(series) ||
      Object.keys(series).some(k=>!Object.hasOwn(units,k))) throw Error('FRED');
  return 'FRED '+Object.entries(units).map(([k,unit])=>{
    const name=k==='DCOILWTICO'?'WTI現貨':k;
    if (!Object.hasOwn(series,k)) return name+' 缺';
    const pair=series[k];
    if (!Array.isArray(pair) || pair.length!==2 || !recent(pair[0],today) || pair[0]>=today) throw Error('FRED');
    const [date,value]=pair;
    if (value===null) return date+' '+name+' 同日數值衝突';
    if (typeof value!=='string' || !/^-?[0-9]{1,8}(?:[.][0-9]{1,6})?$/.test(value) ||
        (k==='DTWEXBGS' && Number(value)<=0)) throw Error('FRED');
    return date+' '+name+' '+value+unit+'（距今'+(Date.parse(today)-Date.parse(date))/86400000+'日）';
  }).join('；');
}

function freshnessNotice(items, series) {
  const differences=[];
  for (const [i,item] of items.entries()) {
    const text=(item.title+'｜'+item.summary).normalize('NFKC').replaceAll(' ','');
    const quotes=text.matchAll(/(?<![0-9一二三四五六七八九十])(2|二|兩|10|十)年期?美(?:國(?:公|國)?)?債殖利率(?:升至|降至|報|為|達)?(-?\d{1,2}(?:\.\d+)?)%/gu);
    for (const [,term,rate] of quotes) {
      const value=series[/^(2|二|兩)$/.test(term)?'DGS2':'DGS10']?.[1];
      if (value!=null && Number(rate)!==Number(value)) {
        differences.push('N'+(i+1));
        break;
      }
    }
  }
  const warning=differences.length ? differences.join('、')+'與FRED殖利率數值不同，先核對時點與口徑。' : '';
  return ' FRED最新入庫觀測（非即時，臺北日曆），僅供背景，收盤時未必可得。DGS2、DGS10為2年及10年美債殖利率，DTWEXBGS為廣義美元。布蘭特與WTI不可互代。'+warning;
}

function marketSeries(context, day, panel) {
  const names = { DGS2:'美債2年殖利率', DGS10:'美債10年殖利率', DTWEXBGS:'廣義美元指數',
    DCOILWTICO:'WTI現貨', CHIP:'上市半導體類指數' };
  const units = { DGS2:'%', DGS10:'%', DTWEXBGS:'（2006/1=100）', DCOILWTICO:'美元/桶', CHIP:'點' };
  return Object.entries(names).filter(([key])=>!panel || key==='CHIP').map(([key,label]) => {
    const item = context[key];
    if (!item) return label + '未取得';
    const v = item.values;
    if (!recent(item.day,day) || !Array.isArray(v) || v.length !== 2 || !recent(v[0],item.day) ||
        (key === 'CHIP' ? v[0] !== item.day : v[0] >= item.day) ||
        typeof v[1] !== 'string' || !/^-?[0-9]{1,6}(?:[.][0-9]{1,6})?$/.test(v[1]) ||
        (['CHIP','DTWEXBGS'].includes(key) && Number(v[1]) <= 0)) throw Error(key);
    if (!recent(v[0],day)) return label + '已過期';
    return v[0] + (key === 'CHIP' ? ' TWSE ' : ' FRED ') + label + ' ' + v[1] + units[key];
  }).join('；');
}

function statistics(context, day) {
  const names = { EXPORT:'出口', CPI:'CPI', IP:'工業生產指數', UNEMP:'失業率' };
  const lines = Object.entries(names).map(([key,label]) => {
    const item = context[key];
    if (!item) return label + '未取得';
    const v = item.values;
    const unemployment = key === 'UNEMP';
    if (!recent(item.day,day) || !Array.isArray(v) || v.length !== (unemployment ? 3 : 4) ||
        !recent(v[0],item.day,92) || !v[0].endsWith('-01') || !recent(v[1],item.day,92) ||
        v[0].slice(0,7) >= v[1].slice(0,7) || typeof v[2] !== 'string' ||
        !/^[0-9]{1,9}(?:[.][0-9]{1,6})?$/.test(v[2]) || Number(v[2]) <= 0 ||
        (unemployment ? Number(v[2]) > 100 : typeof v[3] !== 'string' ||
          !/^-?[0-9]{1,4}(?:[.][0-9]{1,4})?$/.test(v[3]) || Number(v[3]) < -100)) throw Error(key);
    if (!recent(v[0],day,92)) return label + '已過期';
    return v[0].slice(0,7) + label + ' ' + v[2] + (key === 'EXPORT' ? '億美元' : '') +
      (unemployment ? '%' : '年增' + v[3] + '%') + ' ' + v[1] + '發布';
  });
  return '經濟部統計處 ' + lines.join('；');
}

function contextLines(c, day, panel) {
  const { CBC:fx, BFI82U:flows, CNA_FX:volume, OMO:omo } = c.context;
  let rate = '央行匯率未取得', listed = '上市法人未取得';
  let turnover = '台北外匯市場成交額未取得', liquidity = '央行定存單未取得';
  if (volume) {
    const v = volume.values;
    if (!recent(volume.day, day) || !Array.isArray(v) || v.length !== 1 ||
        typeof v[0] !== 'string' || !/^[1-9][0-9]{0,2}(?:[.][0-9]{1,2})?$/.test(v[0])) throw Error('CNA_FX');
    turnover = volume.day + ' 中央社 台北外匯市場 USD/TWD 成交額 ' + v[0] + ' 億美元';
  }
  if (omo) {
    const v = omo.values;
    if (!recent(omo.day, day) || !Array.isArray(v) || v.length !== 7 ||
        !v.every((x,i) => typeof x === 'string' && /^-?[0-9]{1,12}[.][0-9]{2}$/.test(x) &&
          (i === 2 || i === 5 || !x.startsWith('-')))) throw Error('OMO');
    const [issued,due,net,monthly,matured,cumulative] = v.map(x => BigInt(x.replace('.','')));
    if (issued - due !== net || monthly - matured !== cumulative || monthly < issued || matured < due) throw Error('OMO');
    liquidity = omo.day + ' 央行定存單（新臺幣億元）發行 ' + v[0] + '、到期 ' + v[1] + '、日淨發行 ' + v[2] +
      '、月累計淨發行 ' + v[5] + '、未到期餘額 ' + v[6] + '。正值回收流動性，不能據此認定升息或干預匯市。';
  }
  if (fx) {
    if (!recent(fx.day, day) || !Array.isArray(fx.values) || fx.values.length !== 1 ||
        typeof fx.values[0] !== 'string' || !/^[1-9][0-9]{0,2}[.][0-9]{3}$/.test(fx.values[0])) throw Error('CBC');
    rate = fx.day + ' 央行 USD/TWD 收盤 ' + fx.values[0];
  }
  if (flows) {
    const v = flows.values;
    if (!recent(flows.day, day) || !Array.isArray(v) || v.length !== 4 ||
        !v.every(x => typeof x === 'string' && /^-?[0-9]{1,18}$/.test(x)) ||
        BigInt(v[0]) + BigInt(v[1]) + BigInt(v[2]) !== BigInt(v[3])) throw Error('BFI82U');
    listed = flows.day + ' TWSE 上市買賣超（新臺幣元）外資及陸資（不含外資自營商）' + v[0] +
      '、投信 ' + v[1] + '、自營商 ' + v[2] + '、合計 ' + v[3];
  }
  return {
    index:c.day + ' TWSE · ' + c.twse + '；' + listed + '；' + marketSeries(c.context, day, panel),
    flow:c.day + ' TPEx · ' + c.tpex + '（新臺幣）；' + rate + '；' + turnover + '；' + liquidity + '；' + statistics(c.context, day),
  };
}

function slopes(c, day, series) {
  const labels = { DGS2:'DGS2', DGS10:'DGS10', CBC:'央行 USD/TWD', DCOILWTICO:'WTI' };
  if (c.as_of !== day || Object.keys(series).sort().join() !== 'CBC,DCOILWTICO,DGS10,DGS2') throw Error('HISTORY');
  const rows = Object.entries(labels).map(([id,label]) => {
    const {n,last,beta} = series[id];
    if (!Number.isInteger(n) || n < 0 || n > 88 ||
        (n === 0 ? last !== null : !recent(last,day,88) || last >= day || last > c.day) ||
        (beta !== null && (n < 30 || !Number.isFinite(beta)))) throw Error('HISTORY');
    const value = n < 30 ? '樣本不足' : !recent(last,day) ? '已過期' :
      beta === null ? '因子無變異' : beta.toFixed(4);
    return label + ' ' + value + '（n=' + n + (last ? '，末日' + last : '') + '）';
  });
  return rows.join('；');
}

function sensitivity(c, day) {
  const measured = slopes(c,day,c.sensitivity);
  const basis = '歷史敏感度｜臺北前90日，加權次日報酬斜率（百分點），美債每升10基點、匯率及WTI每升1%。至少30組，僅描述關聯。當時入庫：';
  if (c.recovered === undefined) return basis+measured;
  const recovered = slopes(c,day,c.recovered);
  return basis+measured+'。事後回補（按觀測日，當時未必可得，禁止推論因果或預測）：'+recovered;
}

function usLine(snapshot,today,fred) {
  const {day,quotes,macro}=snapshot;
  const names=['SPX','IXIC','VIX','XLK','XLE','XLF','XLV','XLY','XLP','XLI','XLU','XLRE','XLB','XLC'];
  const factors=['DGS2','DGS10','DTWEXBGS'];
  if (!recent(day,today,7) || !quotes.SPX || !quotes.IXIC ||
      Object.keys(quotes).some(k=>!names.includes(k)) || Object.keys(macro).some(k=>!factors.includes(k))) throw Error('US');
  const price = v => {
    if (typeof v!=='string' || !/^[0-9]{1,8}(?:[.][0-9]{1,6})?$/.test(v) || !(Number(v)>0)) throw Error('US');
    return v;
  };
  const lines=names.map(k=>k+' '+(Object.hasOwn(quotes,k)?price(quotes[k]):'缺'));
  for (const k of factors) {
    if (!Object.hasOwn(macro,k)) continue;
    const pair=macro[k];
    if (!Array.isArray(pair) || pair.length!==2 || !recent(pair[0],day)) throw Error('FRED');
    price(pair[1]);
  }
  const line=day+' 紐約 Yahoo Finance 收盤（非即時，SPX 標普500、IXIC 那斯達克綜合、VIX 為點，產業 ETF 為美元未還原價）｜'+lines.join('；')+'；'+fred;
  if ([...line].length>500) throw Error('US');
  return line;
}

export async function publicTopic(source, env, req, fetcher, now = Date.now(), panel = false, inputs) {
  const day = taipeiDay(now);
  async function read(name) {
    const response = await fetcher(env('SUPABASE_URL') + '/rest/v1/rpc/' + name, {
      method:'POST', redirect:'error', signal:AbortSignal.timeout(5000), body:'{}',
      headers:{ apikey:env('SUPABASE_ANON_KEY'), Authorization:req.headers.get('authorization'), 'Content-Type':'application/json' },
    });
    if (!response.ok) throw Error('SOURCE');
    return strictJSON(await boundedText(response, 49152, 5000), 49152);
  }
  const us = panel && ['US','CROSS'].includes(source);
  const hasMarket=panel && source!=='MORNING';
  const [american, m, c, latest] = inputs ? [inputs.american,inputs.morning,null,inputs.fred] : await Promise.all([
    us ? read('aos_us_snapshot_v2') : null,
    source === 'CLOSE' ? null : read('aos_latest_morning_v1'),
    ['MORNING','US'].includes(source) ? null : read(panel ? 'aos_debate_close_v4' : 'aos_debate_close_v2'),
    hasMarket ? read('aos_panel_fred_v1') : null,
  ]);
  const fred=hasMarket ? fredLine(latest,day) : '';
  if (source !== 'CLOSE' && (m?.version !== 'AOS_MACRO_BRIEF_V2' || !recent(m.date, day) ||
      !Number.isSafeInteger(m.at) || m.at > now || taipeiDay(m.at) !== m.date ||
      !Number.isSafeInteger(m.count) || m.count < 1 || typeof m.limited !== 'boolean' ||
      !Array.isArray(m.items) || m.items.length !== m.count ||
      m.items[0]?.title !== m.headline)) throw Error('MORNING');
  if (m && m.count > ({EVENT:22,US:23,CROSS:21}[source] ?? 24)) throw Error('NEWS_TOO_LARGE');
  const news = {};
  const titles = new Set();
  for (const [i, item] of (m?.items ?? []).entries()) {
    if (Object.keys(item).sort().join() !== 'published_at,source,summary,title' ||
        !Number.isSafeInteger(item.published_at) || item.published_at < 1e12 || item.published_at > m.at ||
        ![item.title,item.summary,item.source].every((v,j) => typeof v === 'string' && v.trim() &&
          [...v].length <= [180,160,60][j] && !/[<>\p{C}\p{Zl}\p{Zp}]/u.test(v)) ||
        titles.has(item.title.trim())) throw Error('MORNING');
    titles.add(item.title.trim());
    news['N' + (i+1)] = item.title + '｜' + item.summary + '｜' + item.source + '｜' + new Date(item.published_at).toISOString();
  }
  if (!['MORNING','US'].includes(source) && (!recent(c?.day, day) || typeof c.closed !== 'boolean' ||
      !c.context || typeof c.context !== 'object' || Array.isArray(c.context) || typeof c.twse !== 'string' || typeof c.tpex !== 'string' ||
      !/^加權指數收盤 [0-9]{1,9}(?:[.][0-9]{1,6})? 點$/.test(c.twse) ||
      !/^上櫃三大法人買賣超 [+-][0-9]{1,3}(?:,[0-9]{3}){0,5} 元$/.test(c.tpex))) throw Error('CLOSE');
  const notice=hasMarket ? freshnessNotice(m?.items??[],latest) : '';
  const mode = day + ' 臺北 · ' + session(now, day, c) + '｜';
  const morning = m && m.date + ' Muse 晨報全 ' + m.count + ' 則（UTC 發布時間）' +
    (m.date < day ? '（歷史晨報）' : '') + (m.limited ? '（來源受限）' : '');
  if (us) {
    const evidence={...news,USA:usLine(american,day,fred)};
    if (c) {
      const {index,flow}=contextLines(c,day,panel);
      evidence.TWSE=index+'；'+sensitivity(c,day);
      evidence.TPEX=flow;
    } else if (source==='CROSS') throw Error('CLOSE');
    const {close_utc,horizons,quotes}=american;
    if (!/^(17|18|20|21):00$/.test(close_utc) || !horizons || Array.isArray(horizons) || typeof horizons!=='object') throw Error('US');
    const cutoff=american.day+'T'+close_utc+':00Z';
    if (Date.parse(cutoff)>now) throw Error('US');
    const late=m.items.flatMap((item,i)=>item.published_at>=Date.parse(cutoff)?['N'+(i+1)]:[]);
    const sectors=Object.keys(quotes).filter(k=>k.startsWith('XL')).sort();
    const market={day:american.day,cutoff,late,horizons,sectors};
    return {market,quotes,titles:m.items.map(t=>t.title),question:day+' 臺北 · '+morning+'如何影響'+(c?'美股與台股':'美股')+'？比較產業傳導與替代解釋，列明未來 1、5、20 個交易日的可驗證假設。'+notice,
      proposition:'現有證據支持可檢驗的產業差異假說。逐則只核對美股歷史收盤，未來假說另列，勿以方向推論因果。',evidence};
  }
  if (source === 'MORNING') return {
    question:mode + morning + '可能透過哪些途徑影響台股？還缺哪些證據？',
    proposition:'現有證據足以判斷這些事件對台股的影響方向。',
    evidence:news,
  };
  const { index:market, flow } = contextLines(c, day, panel);
  const index = panel ? market + '；' + fred + '；' + sensitivity(c, day) : market;
  if (panel && [...index].length>800) throw Error('CLOSE');
  const label = mode + (c.day < day ? '今日無已核對收盤，最近入庫 ' : '已入庫 ') + c.day + '（非即時）｜';
  if (source === 'CLOSE') return {
    question:label + '市場資金流與匯率能否代表整體風險偏好？'+notice,
    proposition:'最近已發布的資料足以判定台股整體風險偏好變化。',
    evidence:{ A:index, B:flow, C:'上市與上櫃範圍不同。各項依標示日期解讀，缺值不可視為零。' },
  };
  const sameDay = c.day === m.date && c.day === day;
  return {
    question:label + morning + (sameDay ? '與收盤資料有何關聯？請核對時間順序與替代解釋。' :
      '可能透過哪些途徑影響台股？列出待驗證假設，勿用舊行情推斷今日反應。')+notice,
    proposition:sameDay ? '現有證據足以將當日盤後表現歸因於晨報所列事件。' :
      '歷史行情僅供背景。現有證據足以預判這些事件對台股的影響方向。',
    evidence:{ ...news, TWSE:index, TPEX:flow },
  };
}
