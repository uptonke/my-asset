// PRICE 1.0.2 — bounded CSV and explicit aliases; no market-time claim.
export const MAX_CSV_BYTES=131072, MAX_KEYS=512;
const KEY=/^[A-Z0-9][A-Z0-9.:-]{0,31}$/;
export function sheetCsvUrl(raw){
  if(typeof raw!=='string'||raw.length>2048)throw Error('SOURCE_URL_INVALID');
  const u=new URL(raw);
  const m=/^\/spreadsheets\/d\/([A-Za-z0-9_-]+)(?:\/[^?#]*)?$/.exec(u.pathname);
  if(u.origin!=='https://docs.google.com'||u.username||u.password||!m)throw Error('SOURCE_URL_INVALID');
  const gid=u.searchParams.get('gid')??new URLSearchParams(u.hash.slice(1)).get('gid')??'0';
  if(!/^\d{1,20}$/.test(gid))throw Error('SOURCE_GID_INVALID');
  return 'https://docs.google.com/spreadsheets/d/'+m[1]+'/gviz/tq?tqx=out:csv&gid='+gid;
}
export function csvRows(text){
  if(typeof text!=='string'||new TextEncoder().encode(text).length>MAX_CSV_BYTES)throw Error('CSV_SIZE_INVALID');
  text=text.replace(/^\uFEFF/,'');
  const rows=[];let row=[],field='',quoted=false,closed=false;
  const add=()=>{row.push(field);field='';closed=false;if(row.length>64)throw Error('CSV_COLUMN_LIMIT');};
  const finish=()=>{add();rows.push(row);row=[];if(rows.length>1024)throw Error('CSV_ROW_LIMIT');};
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(quoted){if(c==='"'){if(text[i+1]==='"'){field+='"';i++;}else{quoted=false;closed=true;}}else field+=c;continue;}
    if(c===','){add();continue;}
    if(c==='\r'||c==='\n'){if(c==='\r'&&text[i+1]==='\n')i++;finish();continue;}
    if(closed)throw Error('CSV_SYNTAX');
    if(c==='"'){if(field.length)throw Error('CSV_SYNTAX');quoted=true;}else field+=c;
  }
  if(quoted)throw Error('CSV_SYNTAX');
  if(row.length||field.length||closed)finish();
  return rows;
}
const HEADERS=new Set(['TICKER','SYMBOL','代號','股票代號','標的','股票','證券代號']);
function priceNumber(raw){
  const t=raw.trim();
  if(!/^(?:\d+(?:\.\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?)$/.test(t))throw Error('INVALID_QUOTE');
  const v=Number(t.replaceAll(',',''));
  if(!Number.isFinite(v)||v<=0||v>1e9)throw Error('INVALID_QUOTE');
  return v;
}
export function parsePrices(text){
  const prices=Object.create(null), owners=new Map(), seen=new Set();
  let first=true, quotes=0;
  for(const row of csvRows(text)){
    if(row.every(x=>!x.trim()))continue;
    const ticker=(row[0]??'').trim().toUpperCase();
    if(first&&HEADERS.has(ticker)){first=false;continue;}
    first=false;
    if(row.length<2||!KEY.test(ticker)||seen.has(ticker))throw Error('INVALID_OR_DUPLICATE_TICKER');
    seen.add(ticker);
    const value=priceNumber(row[1]);
    const aliases=new Set([ticker]);
    if(ticker.includes(':')){
      const parts=ticker.split(':');
      if(parts.length!==2||!KEY.test(parts[1]))throw Error('INVALID_TICKER_ALIAS');
      aliases.add(parts[1]);
    }
    const tw=/^(\d{4,6}[A-Z]?)\.(TW|TWO)$/.exec(ticker);
    if(tw)aliases.add(tw[1]);
    for(const key of aliases){
      if(owners.has(key)&&owners.get(key)!==ticker)throw Error('AMBIGUOUS_TICKER_ALIAS');
      owners.set(key,ticker);prices[key]=value;
    }
    if(owners.size>MAX_KEYS)throw Error('QUOTE_LIMIT');
    quotes++;
  }
  if(!quotes)throw Error('EMPTY_QUOTES');
  if(new TextEncoder().encode(JSON.stringify(prices)).length>32768)throw Error('PRICE_MAP_LIMIT');
  return prices;
}
function allowedRedirect(raw){
  const u=new URL(raw);
  return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&
    (u.hostname==='docs.google.com'||u.hostname.endsWith('.googleusercontent.com'));
}
export async function downloadCsv(url,fetcher=fetch){
  let current=url;
  const signal=AbortSignal.timeout(20000);
  for(let i=0;i<4;i++){
    const r=await fetcher(current,{redirect:'manual',signal,headers:{Accept:'text/csv,text/plain'}});
    if([301,302,303,307,308].includes(r.status)){
      const loc=r.headers.get('location');
      await r.body?.cancel();
      if(!loc)throw Error('SOURCE_REDIRECT_INVALID');
      current=new URL(loc,current).href;
      if(!allowedRedirect(current))throw Error('SOURCE_REDIRECT_INVALID');
      continue;
    }
    const type=(r.headers.get('content-type')||'').toLowerCase();
    if(!r.ok||!/^text\/(csv|plain)(?:;|$)/.test(type)||!r.body){await r.body?.cancel();throw Error('SOURCE_RESPONSE_INVALID');}
    const reader=r.body.getReader();const chunks=[];let n=0;
    try{
      while(true){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;
        if(n>MAX_CSV_BYTES){await reader.cancel();throw Error('CSV_SIZE_INVALID');}chunks.push(value);}
    }finally{reader.releaseLock();}
    const bytes=new Uint8Array(n);let at=0;for(const c of chunks){bytes.set(c,at);at+=c.length;}
    return new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  }
  throw Error('SOURCE_REDIRECT_LIMIT');
}
