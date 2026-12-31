import { boundedText, strictJSON } from '../aos-gemini-planner-v110b/planner.mjs';

export const taipeiDay = ms => new Date(ms + 28800000).toISOString().slice(0,10);

export async function publicTopic(source, env, req, fetcher) {
  const day = taipeiDay(Date.now());
  async function read(name) {
    const response = await fetcher(env('SUPABASE_URL') + '/rest/v1/rpc/' + name, {
      method:'POST', redirect:'error', signal:AbortSignal.timeout(5000), body:'{}',
      headers:{ apikey:env('SUPABASE_ANON_KEY'), Authorization:req.headers.get('authorization'), 'Content-Type':'application/json' },
    });
    if (!response.ok) throw Error('SOURCE');
    return strictJSON(await boundedText(response, 49152, 5000), 49152);
  }
  const [m, c] = await Promise.all([
    source === 'CLOSE' ? null : read('aos_debate_morning_v2'),
    source === 'MORNING' ? null : read('aos_debate_close_v1'),
  ]);
  if (source !== 'CLOSE' && (m?.version !== 'AOS_MACRO_BRIEF_V2' || m.date !== day ||
      !Number.isSafeInteger(m.at) || m.at > Date.now() || taipeiDay(m.at) !== day ||
      !Number.isSafeInteger(m.count) || m.count < 1 || typeof m.limited !== 'boolean' ||
      !Array.isArray(m.items) || m.items.length !== m.count ||
      m.items[0]?.title !== m.headline)) throw Error('MORNING');
  if (m && m.count > (source === 'EVENT' ? 22 : 24)) throw Error('NEWS_TOO_LARGE');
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
  if (source !== 'MORNING' && (c?.day !== day || typeof c.twse !== 'string' || typeof c.tpex !== 'string' ||
      !/^加權指數收盤 [0-9]{1,9}(?:[.][0-9]{1,6})? 點$/.test(c.twse) ||
      !/^上櫃三大法人買賣超 [+-][0-9]{1,3}(?:,[0-9]{3}){0,5} 元$/.test(c.tpex))) throw Error('CLOSE');
  const morning = m && day + ' Muse 晨報全 ' + m.count + ' 則（UTC 發布時間）' + (m.limited ? '（來源受限）' : '');
  const index = c && day + ' TWSE · ' + c.twse;
  const flow = c && day + ' TPEx · ' + c.tpex + '（新臺幣）';
  if (source === 'MORNING') return {
    question:morning + '可能透過哪些途徑影響台股？還缺哪些證據？',
    proposition:'現有證據足以判斷這些事件對台股的影響方向。',
    evidence:news,
  };
  if (source === 'CLOSE') return {
    question:'今日上市指數與上櫃法人動向能否代表整體市場？',
    proposition:'兩項盤後資料足以判定台股整體風險偏好變化。',
    evidence:{ A:index, B:flow, C:'兩者市場範圍不同，未提供前日指數或漲跌家數。' },
  };
  return {
    question:morning + '和今日台股盤後數據有何關聯？有哪些替代解釋？',
    proposition:'現有證據足以將今日盤後表現歸因於晨報所列事件。',
    evidence:{ ...news, TWSE:index, TPEX:flow },
  };
}
