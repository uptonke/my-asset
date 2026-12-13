import assert from 'node:assert/strict';
import {sheetCsvUrl,csvRows,parsePrices,downloadCsv,MAX_CSV_BYTES} from '../supabase/functions/price-sync-v100/sheet.mjs';
import {createPriceSync} from '../supabase/functions/price-sync-v100/proxy.mjs';

const goodUrl='https://docs.google.com/spreadsheets/d/synthetic-id/edit#gid=12';
assert.equal(sheetCsvUrl(goodUrl),'https://docs.google.com/spreadsheets/d/synthetic-id/gviz/tq?tqx=out:csv&gid=12');
for(const url of ['http://docs.google.com/spreadsheets/d/x','https://evil.test/spreadsheets/d/x','https://docs.google.com.evil.test/spreadsheets/d/x','https://docs.google.com/spreadsheets/d/x/edit#gid=bad'])assert.throws(()=>sheetCsvUrl(url));
assert.deepEqual(csvRows('"a","b,b"\r\n"c","d""e"\n'),[['a','b,b'],['c','d"e']]);
const quotes=parsePrices('\uFEFFticker,price\r\nTPE:00981A,23.5\nNASDAQ:QQQ,"1,234.56"\n2317.TW,100\n');
assert.deepEqual({...quotes},{'TPE:00981A':23.5,'00981A':23.5,'NASDAQ:QQQ':1234.56,QQQ:1234.56,'2317.TW':100,'2317':100});
for(const csv of ['ticker,price\n','A,#N/A','A,0','A,-1','A,NaN','A,1oops','A,1\nA,2','TPE:2317,10\nTWSE:2317,10','A,"oops','A,1\nB,','A,1\n,B','__proto__,2','A,1000000001'])assert.throws(()=>parsePrices(csv));
await assert.rejects(downloadCsv(sheetCsvUrl(goodUrl),async()=>new Response('login',{headers:{'content-type':'text/html'}})));
await assert.rejects(downloadCsv(sheetCsvUrl(goodUrl),async()=>new Response(null,{status:302,headers:{location:'https://evil.test/'}})));
await assert.rejects(downloadCsv(sheetCsvUrl(goodUrl),async()=>new Response('x'.repeat(MAX_CSV_BYTES+1),{headers:{'content-type':'text/csv'}})));
assert.equal(await downloadCsv(sheetCsvUrl(goodUrl),async()=>new Response('A,1',{headers:{'content-type':'text/csv; charset=utf-8'}})),'A,1');
const token='a'.repeat(40), config={PRICE_SYNC_TOKEN:token,SUPABASE_URL:'https://example.test',SUPABASE_SERVICE_ROLE_KEY:'synthetic-key'};
const calls=[];
let csv='TPE:00981A,23.5', publishStatus='PUBLISHED';
const handler=createPriceSync(k=>config[k],async(url,opt)=>{
  calls.push({url,opt});
  if(url.includes('price_sync_source_v100'))return Response.json({sheet_url:goodUrl,source_sha256:'a'.repeat(64),started_at:'2026-12-13T00:00:00Z'});
  if(url.includes('price_publish_v100')){const p=JSON.parse(opt.body);assert.equal(p.p_prices['00981A'],23.5);return Response.json({status:publishStatus,quote_count:2});}
  assert(!opt.headers.Authorization);
  return new Response(csv,{headers:{'content-type':'text/csv'}});
});
function req(t=token){return new Request('https://example.test',{method:'POST',headers:{'x-price-sync-token':t}});}
assert.equal((await handler(req('wrong'))).status,401);assert.equal(calls.length,0);
assert.equal((await handler(req())).status,200);assert.equal(calls.length,3);
calls.length=0;csv='A,#N/A';assert.equal((await handler(req())).status,502);assert.equal(calls.length,2);
csv='TPE:00981A,23.5';publishStatus='STALE_WRITE_BLOCKED';assert.equal((await handler(req())).status,409);
console.log('PRICE_V100_SYNTHETIC_PASS');
