import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
const {PNG}=createRequire(path.join(process.env.UI_DEPS,'package.json'))('pngjs');
const [base,head,out]=process.argv.slice(2);
fs.mkdirSync(out,{recursive:true});
const results=[];
for(const name of fs.readdirSync(base).filter(x=>x.endsWith('.png')).sort()){
 if(!fs.existsSync(path.join(head,name)))throw Error('Missing candidate screenshot '+name);
 const a=PNG.sync.read(fs.readFileSync(path.join(base,name))),b=PNG.sync.read(fs.readFileSync(path.join(head,name)));
 if(a.width!==b.width||a.height!==b.height)throw Error('Viewport mismatch '+name);
 let changed=0;const diff=new PNG({width:a.width,height:a.height});
 for(let i=0;i<a.data.length;i+=4){
  const delta=Math.max(...[0,1,2].map(c=>Math.abs(a.data[i+c]-b.data[i+c])));
  if(delta>16){changed++;diff.data[i]=255;diff.data[i+1]=60;diff.data[i+2]=80;}
  else{for(let c=0;c<3;c++)diff.data[i+c]=Math.round(b.data[i+c]*.35);}
  diff.data[i+3]=255;
 }
 fs.writeFileSync(path.join(out,name),PNG.sync.write(diff));
 results.push({name,changed_pixels:changed,changed_pct:100*changed/(a.width*a.height)});
}
const required=['desktop','mobile'].flatMap(v=>['PORT','PERF','RISK','ALOC','ATTR','AUDT'].map(code=>v+'-'+code+'.png'));
for(const name of required)if(!results.some(r=>r.name===name))throw Error('Missing shared screenshot '+name);
const added=fs.readdirSync(head).filter(n=>n.endsWith('.png')&&!fs.existsSync(path.join(base,n))).sort();
for(const name of added)if(!['desktop-ECON.png','mobile-ECON.png','desktop-AGENT.png','mobile-AGENT.png'].includes(name))throw Error('Unexpected screenshot '+name);
for(const code of ['ECON','AGENT'])if(added.includes('desktop-'+code+'.png')!==added.includes('mobile-'+code+'.png'))throw Error('Incomplete '+code+' screenshots');
fs.writeFileSync(path.join(out,'added.json'),JSON.stringify(added,null,2));
fs.writeFileSync(path.join(out,'summary.json'),JSON.stringify(results,null,2));
console.log(JSON.stringify(results,null,2)); // visual review, not an arbitrary automatic approval threshold
