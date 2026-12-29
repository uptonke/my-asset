import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
const {PNG}=createRequire(path.join(process.env.UI_DEPS,'package.json'))('pngjs');
// Regression witness: run IDs and attempts are nonempty ASCII decimal strings.
const isRunIdentity=value=>typeof value==='string'&&value.length>0&&!/[^0-9]/.test(value);
for(const [value,expected] of [['49710148868',true],['1',true],['',false],[String.fromCharCode(92)+'d',false],['1x',false],['1'+String.fromCharCode(10),false],[' 1',false],[undefined,false]]){
 if(isRunIdentity(value)!==expected)throw Error('CI identity validation regression');
}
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
const pairedScreens=['ECON','AGENT','daily','cloud-tasks','cloud-alerts','cloud-review','mc-weekly','aos-weekly'];
const allowedAdditions=pairedScreens.flatMap(code=>['desktop-'+code+'.png','mobile-'+code+'.png']);
for(const name of added)if(!allowedAdditions.includes(name))throw Error('Unexpected screenshot '+name);
for(const code of pairedScreens)if(added.includes('desktop-'+code+'.png')!==added.includes('mobile-'+code+'.png'))throw Error('Incomplete '+code+' screenshots');
for(const name of ['desktop-daily.png','mobile-daily.png','desktop-cloud-tasks.png','mobile-cloud-tasks.png'])if(!fs.existsSync(path.join(head,name)))throw Error('Missing candidate screenshot '+name);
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
 const digest=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 function inspectImage(dir,name){
  const [width,height]=name.split('-')[0].split('x').map(Number);
  const file=path.join(dir,name), bytes=fs.readFileSync(file), image=PNG.sync.read(bytes);
  if(image.width!==width||image.height!==height)throw Error('Incorrect responsive image dimensions '+name+' actual '+image.width+'x'+image.height);
  return {width,height,sha256:createHash('sha256').update(bytes).digest('hex')};
 }
 // The Actions checkout may be a synthetic PR merge. Record its actual identity,
 // not an assumed PR head. No local invocation can impersonate CI evidence.
 const ci=process.env.GITHUB_ACTIONS==='true';
 const gitSha=(cwd,rev='HEAD')=>{
  const sha=execFileSync('git',['rev-parse','--verify',rev],{cwd,encoding:'utf8'}).trim();
  if(!/^[0-9a-f]{40}$/.test(sha))throw Error('Invalid Git identity');
  return sha;
 };
 let identity={candidate_checkout:null,base_checkout:null,run_id:null,run_attempt:null};
 let baseRequiresMatrix=false;
 if(ci){
  const baseRoot=path.join(process.env.RUNNER_TEMP,'ui-base');
  const candidate=gitSha(process.cwd()), baseline=gitSha(baseRoot);
  if(candidate!==process.env.GITHUB_SHA||baseline!==gitSha(process.cwd(),process.env.BASE_SHA+'^{commit}'))throw Error('UI evidence checkout identity mismatch');
  if(!isRunIdentity(process.env.GITHUB_RUN_ID)||!isRunIdentity(process.env.GITHUB_RUN_ATTEMPT))throw Error('Missing CI run identity');
  identity={candidate_checkout:candidate,base_checkout:baseline,run_id:process.env.GITHUB_RUN_ID,run_attempt:process.env.GITHUB_RUN_ATTEMPT};
  baseRequiresMatrix=fs.readFileSync(path.join(baseRoot,'index.html'),'utf8').includes('id="terminal-skip-main"');
 }
 const receipt={schema:'ui-responsive-evidence-v200',...identity,environment:ci?'GITHUB_ACTIONS':'LOCAL_UNBOUND',visual_review:'PENDING',production_acceptance:'PENDING',release_authorized:false};
 function verifyMatrix(dir){
  const actual=fs.readdirSync(dir).filter(x=>x.endsWith('.png')).sort();
  if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error('Responsive matrix mismatch '+dir+' expected '+expected.length+' got '+actual.length+' missing '+expected.filter(n=>!actual.includes(n)).join(',')+' extra '+actual.filter(n=>!expected.includes(n)).join(','));
 }
 if(!fs.existsSync(responsiveHead))throw Error('Missing candidate responsive matrix');
 verifyMatrix(responsiveHead);
 const candidateImages=Object.fromEntries(expected.map(name=>[name,inspectImage(responsiveHead,name)]));
 fs.mkdirSync(responsiveOut,{recursive:true});
 if(fs.existsSync(responsiveBase)){
  verifyMatrix(responsiveBase);
  const pairs=[];
  const matrix=expected.map(name=>{
   const baseline=inspectImage(responsiveBase,name);
   const item=compareImage(responsiveBase,responsiveHead,responsiveOut,name);
   pairs.push({name,base:baseline,candidate:candidateImages[name],diff_sha256:digest(path.join(responsiveOut,name)),changed_pixels:item.changed_pixels});
   return item;
  });
  fs.writeFileSync(path.join(responsiveOut,'evidence.json'),JSON.stringify({...receipt,status:'COMPARED',count:pairs.length,pairs},null,2));
  fs.writeFileSync(path.join(responsiveOut,'summary.json'),JSON.stringify({status:'COMPARED',count:matrix.length,results:matrix},null,2));
  console.log('Responsive matrix compared: '+matrix.length+' screenshots; visual review required');
 }else{
  if(baseRequiresMatrix)throw Error('Missing responsive matrix from a baseline that supports it');
  fs.writeFileSync(path.join(responsiveOut,'evidence.json'),JSON.stringify({...receipt,status:'BASE_MATRIX_UNAVAILABLE',candidate_count:expected.length,candidate_images:candidateImages},null,2));
  // The manual workflow may use a historical baseline predating V120.
  // Never describe this as a comparison or invent base images.
  fs.writeFileSync(path.join(responsiveOut,'summary.json'),JSON.stringify({status:'BASE_MATRIX_UNAVAILABLE',candidate_count:expected.length,results:[]},null,2));
  console.warn('Historical baseline has no responsive matrix; visual comparison unavailable');
 }
