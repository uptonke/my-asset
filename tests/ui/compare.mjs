import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
const {PNG}=createRequire(path.join(process.env.UI_DEPS,'package.json'))('pngjs');
const [base,head,out]=process.argv.slice(2);
fs.mkdirSync(out,{recursive:true});
const results=[];
function compareImage(baseDir,headDir,outDir,name){
 if(!fs.existsSync(path.join(headDir,name)))throw Error('Missing candidate screenshot '+name);
 const a=PNG.sync.read(fs.readFileSync(path.join(baseDir,name))),b=PNG.sync.read(fs.readFileSync(path.join(headDir,name)));
 if(a.width!==b.width||a.height!==b.height)throw Error('Viewport mismatch '+name);
 let changed=0;const diff=new PNG({width:a.width,height:a.height});
 for(let i=0;i<a.data.length;i+=4){
  const delta=Math.max(Math.abs(a.data[i]-b.data[i]),Math.abs(a.data[i+1]-b.data[i+1]),Math.abs(a.data[i+2]-b.data[i+2]));
  if(delta>16){changed++;diff.data[i]=255;diff.data[i+1]=60;diff.data[i+2]=80;}
  else{for(let c=0;c<3;c++)diff.data[i+c]=Math.round(b.data[i+c]*.35);}
  diff.data[i+3]=255;
 }
 fs.writeFileSync(path.join(outDir,name),PNG.sync.write(diff));
 return {name,changed_pixels:changed,changed_pct:100*changed/(a.width*a.height)};
}
for(const name of fs.readdirSync(base).filter(x=>x.endsWith('.png')).sort()){
 results.push(compareImage(base,head,out,name));
}
const required=['desktop','mobile'].flatMap(v=>['PORT','PERF','RISK','ALOC','ATTR','AUDT'].map(code=>v+'-'+code+'.png'));
for(const name of required)if(!results.some(r=>r.name===name))throw Error('Missing shared screenshot '+name);
const added=fs.readdirSync(head).filter(n=>n.endsWith('.png')&&!fs.existsSync(path.join(base,n))).sort();
for(const name of added)if(!['desktop-ECON.png','mobile-ECON.png','desktop-AGENT.png','mobile-AGENT.png'].includes(name))throw Error('Unexpected screenshot '+name);
for(const code of ['ECON','AGENT'])if(added.includes('desktop-'+code+'.png')!==added.includes('mobile-'+code+'.png'))throw Error('Incomplete '+code+' screenshots');
fs.writeFileSync(path.join(out,'added.json'),JSON.stringify(added,null,2));
fs.writeFileSync(path.join(out,'summary.json'),JSON.stringify(results,null,2));
console.log(JSON.stringify(results,null,2)); // visual review, not an arbitrary automatic approval threshold

 // UI 1.4.0: the responsive screenshots already existed but were not compared.
 // Keep the original top-level comparison and its requirements intact.
 const responsiveBase=path.join(base,'responsive'),responsiveHead=path.join(head,'responsive');
 const responsiveOut=path.join(out,'responsive');
 const routes=['PORT','HOLD','MON','LEDG','PERF','ATTR','RISK','RCTL','MKT','ECON','OPT','AGENT','ALOC','AUDT'];
 const wide=['1920x1080','2560x1440'].flatMap(v=>routes.map(c=>v+'-'+c+'.png'));
 const compact=['1024x768','768x1024','430x932','320x700'].flatMap(v=>['PORT','HOLD','LEDG','PERF'].map(c=>v+'-'+c+'.png'));
 const expected=[...wide,...compact].sort();
 function verifyMatrix(dir){
  const actual=fs.readdirSync(dir).filter(x=>x.endsWith('.png')).sort();
  if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error('Responsive matrix mismatch '+dir+' expected '+expected.length+' got '+actual.length+' missing '+expected.filter(n=>!actual.includes(n)).join(',')+' extra '+actual.filter(n=>!expected.includes(n)).join(','));
 }
 if(!fs.existsSync(responsiveHead))throw Error('Missing candidate responsive matrix');
 verifyMatrix(responsiveHead);
 fs.mkdirSync(responsiveOut,{recursive:true});
 if(fs.existsSync(responsiveBase)){
  verifyMatrix(responsiveBase);
  const matrix=expected.map(name=>{
   const item=compareImage(responsiveBase,responsiveHead,responsiveOut,name);
   return item;
  });
  fs.writeFileSync(path.join(responsiveOut,'summary.json'),JSON.stringify({status:'COMPARED',count:matrix.length,results:matrix},null,2));
  console.log('Responsive matrix compared: '+matrix.length+' screenshots; visual review required');
 }else{
  // The manual workflow may use a historical baseline predating V120.
  // Never describe this as a comparison or invent base images.
  fs.writeFileSync(path.join(responsiveOut,'summary.json'),JSON.stringify({status:'BASE_MATRIX_UNAVAILABLE',candidate_count:expected.length,results:[]},null,2));
  console.warn('Historical baseline has no responsive matrix; visual comparison unavailable');
 }
