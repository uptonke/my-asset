"""Matched theme task witnesses; not an incumbent-app or live performance benchmark."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json, os, hashlib
ROOT=Path(__file__).resolve().parent
OUT=Path(os.environ.get('UI481_OUTPUT','ui481-results'));OUT.mkdir(parents=True,exist_ok=True)
source=ROOT/'index.html'
results=[]; screens=[]; checks=[]
def check(label,ok):
    assert ok,label
    checks.append(label)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    for theme in ['graphite','light']:
        for task in ['holding','metric','report']:
            c=b.new_context(viewport={'width':1920,'height':1080},offline=True,device_scale_factor=1,reduced_motion='reduce');c.route('**/*',lambda r:r.abort());pg=c.new_page();req=[];errors=[];pg.on('request',lambda r:req.append(r.url));pg.on('pageerror',lambda e:errors.append(str(e)));pg.set_content(source.read_text());pg.locator(f'button[data-theme={theme}]').click()
            if task=='metric':pg.locator('#period').select_option('recent')
            if task=='report':pg.locator('#report-state').select_option('pending')
            pg.evaluate('scrollTo(0,0)');start=pg.evaluate('scrollY');steps=[];scroll=[start]
            def step(label,fn):
                fn();steps.append(label);scroll.append(pg.evaluate('scrollY'))
            def shot(name):
                path=OUT/f'{theme}-{task}-{name}.png';pg.screenshot(path=str(path),animations='disabled');screens.append({'name':path.name,'sha256':digest(path),'viewport':pg.viewport_size})
            if task=='holding':
                step('open palette',lambda:pg.locator('#search').click());step('enter known holding code',lambda:pg.locator('#query').fill('SYN-H02'));step('Enter',lambda:pg.keyboard.press('Enter'));check(theme+' holding selected','SYN-H02' in pg.locator('#inspect-body').inner_text());step('open source',lambda:pg.locator('#inspect-body [data-evidence=E01]').click());shot('evidence');step('Escape',lambda:pg.keyboard.press('Escape'));step('return to table',lambda:pg.locator('#return-holdings').click());check(theme+' holding return focus',pg.evaluate('document.activeElement.dataset.holding')=='SYN-H02')
            elif task=='metric':
                step('select 06-26 observation',lambda:pg.locator('#date-perf').select_option('2026-06-26'));step('open metric source',lambda:pg.locator('#inspect-body [data-evidence=E01]').click());shot('evidence');step('Escape',lambda:pg.keyboard.press('Escape'));check(theme+' retained period and date',pg.locator('#period').input_value()=='recent' and pg.locator('#date-perf').input_value()=='2026-06-26')
            else:
                step('open report state detail',lambda:pg.locator('#report-detail').click());check(theme+' report pending unpublished','未發布' in pg.locator('#detail-body').inner_text());shot('evidence');step('Escape',lambda:pg.keyboard.press('Escape'));check(theme+' no dispatch controls',pg.get_by_role('button',name='生成報告',exact=True).count()==0)
            check(theme+' '+task+' no requests/errors',not req and not errors)
            results.append({'theme':theme,'task':task,'starting_state':{'route':'prototype portfolio','period':'recent' if task=='metric' else 'all','report':'pending' if task=='report' else 'available','viewport':'1920x1080'},'steps':steps,'step_count':len(steps),'scrollY_after_each_action':scroll,'external_requests':len(req),'result':'PASS_PROTOTYPE_ONLY'});c.close()
        # Actual text token contrast, names, DOM IDs, chart click and keyboard slider, first fold.
        c=b.new_context(viewport={'width':1920,'height':1080},offline=True);c.route('**/*',lambda r:r.abort());pg=c.new_page();pg.set_content(source.read_text());pg.locator(f'button[data-theme={theme}]').click();
        ratios=pg.evaluate('''()=>{const css=getComputedStyle(document.documentElement),rgb=x=>x.match(/[a-fA-F0-9]{2}/g).map(v=>parseInt(v,16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4),l=x=>rgb(x).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0),p=css.getPropertyValue('--panel').trim();return Object.fromEntries(['--text','--muted','--accent','--gain','--loss','--risk'].map(k=>{let a=l(css.getPropertyValue(k).trim()),b=l(p);return [k,(Math.max(a,b)+.05)/(Math.min(a,b)+.05)]}))}''')
        check(theme+' sampled text colors >= 4.5:1',min(ratios.values())>=4.5)
        check(theme+' no duplicate IDs',pg.evaluate("()=>{const a=[...document.querySelectorAll('[id]')].map(x=>x.id);return new Set(a).size===a.length}"))
        check(theme+' named charts',pg.get_by_role('img').count()==4 and pg.locator('svg[role=img][aria-label]').count()==4)
        svg=pg.locator('[data-chart=perf]');point=svg.evaluate("e=>{const w=e.viewBox.baseVal.width;const x=46+(25/29)*(w-58);return new DOMPoint(x,40).matrixTransform(e.getScreenCTM()).toJSON()}");pg.mouse.click(point['x'],point['y']);check(theme+' chart pointer selects actual 06-26',pg.locator('#date-perf').input_value()=='2026-06-26' and pg.locator('#date-dd').input_value()=='2026-06-26');pg.locator('#cursor').focus();pg.locator('#cursor').press('Home');check(theme+' slider keyboard first actual date',pg.locator('#date-perf').input_value()=='2026-06-01' and pg.locator('[data-value=ret]').inner_text()=='缺值');pg.locator('[data-panel=perf] details summary').click();check(theme+' visible data alternative',pg.locator('[data-panel=perf] details table').is_visible());results.append({'theme':theme,'sampled_contrast_ratios':ratios,'first_fold_tray_entry_visible':pg.locator('.trayhead').bounding_box()['y']<1080,'note':'Fold checked after expanding a data alternative; initial screenshots separately show toolbar.'});c.close()
    b.close()
(OUT/'tasks.json').write_text(json.dumps({'checks':checks,'results':results,'screenshots':screens,'source_sha256':digest(source),'baseline_comparison':'NOT_RUN: actual incumbent checkout unavailable; fixtures not matched with existing CI artifact','status':'PASS_PROTOTYPE_ONLY'},ensure_ascii=False,indent=2));print('PASS',len(checks),'additional task/contrast checks',len(screens),'evidence screenshots')
