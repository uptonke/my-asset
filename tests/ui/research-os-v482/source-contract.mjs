import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
export function verifyShellSource(rootDir=root){
 const html=fs.readFileSync(path.join(rootDir,'index.html'),'utf8');
 const js=fs.readFileSync(path.join(rootDir,'assets/js/src/app.bundle.source.js'),'utf8');
 assert.ok(!html.includes('id="ros-mode-toggle"'),'UI 5.0.0 sole mode removes legacy toggle');
 const block=js.match(/\/\/ BEGIN UI 4\.8\.2 shell\n([\s\S]*?)\/\/ END UI 4\.8\.2 shell/);
 assert.ok(block,'scoped shell controller missing');
 const src=block[1];
 assert.match(src,/const rosActive = computed\(\(\) => rosAllowed\.value\)/);
 assert.doesNotMatch(src,/const rosMode = ref\(/,'legacy mode ref removed in UI 5.0.0');
 assert.doesNotMatch(src,/\b(fetch|supabase|localStorage|sessionStorage|dispatch|handleLogout)\s*[.(]/,'shell cannot introduce data or operation clients');
 const routes=[...src.matchAll(/\['([A-Z]+)','([^']+)','([^']+)','([^']+)'\]/g)].map(m=>m[1]);
 const nav=[...html.matchAll(/class="terminal-function-code" aria-hidden="true">([A-Z]+)<\/span>/g)].map(m=>m[1]);
 assert.equal(routes.length,14);assert.equal(new Set(routes).size,14);assert.deepEqual([...routes].sort(),[...nav].sort());
 for(const id of ['ros-palette','ros-search-query','ros-inspector','ros-tray','terminal-main','terminal-mobile-view']){
  assert.equal(html.split('id="'+id+'"').length-1,1,id+' unique static mount');
 }
 assert.ok(html.includes('assets/css/102-research-os-shell.css?v=ui-v500'));
 assert.equal(js,fs.readFileSync(path.join(rootDir,'assets/js/app.bundle.js'),'utf8'),'canonical/runtime match');
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){verifyShellSource();console.log('Research OS scoped source contract passed');}
