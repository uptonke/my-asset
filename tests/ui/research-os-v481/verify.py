"""Isolated browser check. Uses preinstalled Python Playwright and Chromium; no package installs or network."""
from pathlib import Path
import json, hashlib, os, time
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parent
OUT=Path(os.environ.get('UI481_OUTPUT','ui481-results')).resolve(); OUT.mkdir(parents=True,exist_ok=True)
source=ROOT/'index.html'
checks=[]; captures=[]
def check(name,condition):
    assert condition,name
    checks.append(name)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    def session(width,height):
        ctx=browser.new_context(viewport={'width':width,'height':height},device_scale_factor=1,offline=True,reduced_motion='reduce')
        requests=[];errors=[]
        ctx.route('**/*',lambda route:route.abort())
        page=ctx.new_page(); page.on('request',lambda r:requests.append(r.url));page.on('pageerror',lambda e:errors.append(str(e)))
        page.set_content(source.read_text());page.wait_for_selector('[data-panel="perf"]');return ctx,page,requests,errors
    def shot(page,name):
        file=OUT/(name+'.png');page.screenshot(path=str(file),animations='disabled');captures.append({'file':file.name,'sha256':digest(file),'viewport':page.viewport_size})
    def overflow(page):return page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    ctx,page,requests,errors=session(1920,1080)
    shot(page,'graphite-1920-portfolio')
    vals=page.locator('.metric .value').all_text_contents();dates=page.locator('[data-date]').evaluate_all('(nodes)=>nodes.map(n=>n.value)')
    page.get_by_role('button',name='Research Desk Light').click();shot(page,'light-1920-portfolio');check('palette preserves metrics and dates',vals==page.locator('.metric .value').all_text_contents() and dates==page.locator('[data-date]').evaluate_all('(nodes)=>nodes.map(n=>n.value)'))
    page.locator('#date-perf').select_option('2026-06-26');check('exact compatible date',page.locator('#date-dd').input_value()=='2026-06-26' and page.locator('#date-ret').input_value()=='2026-06-26');check('independent volatility retains 06-28',page.locator('#date-vol').input_value()=='2026-06-28');check('missing benchmark not zero','缺值' in page.locator('#inspect-body').inner_text());check('report-period KPI stable',vals==page.locator('.metric .value').all_text_contents());shot(page,'light-1920-selected-missing-benchmark')
    page.locator('#date-ret').focus();page.locator('#date-ret').press('ArrowUp');check('true zero displayed',page.locator('[data-value=ret]').inner_text()=='0.00%');check('keyboard focus survives select render',page.evaluate('document.activeElement.id')=='date-ret')
    page.locator('#sync').click();page.locator('#date-dd').select_option('2026-06-04');check('sync off independent date',page.locator('#date-perf').input_value()=='2026-06-18');page.locator('#sync').click();page.locator('#period').select_option('recent');check('display only crop, fixed period metric',vals==page.locator('.metric .value').all_text_contents());check('fixed start index, no rebase',page.locator('[data-panel=perf] details').inner_text().find('108.30')>=0 or page.locator('[data-panel=perf] details').text_content().find('108.30')>=0)
    page.locator('#single').click();check('single layout',page.locator('#panels').evaluate("e=>getComputedStyle(e).gridTemplateColumns.split(' ').length")==1);page.locator('#split').click();page.locator('#width').fill('350');check('inspector width',abs(page.locator('#inspector').bounding_box()['width']-350)<2);page.locator('#inspect-toggle').click();check('inspector hide',not page.locator('#inspector').is_visible());page.locator('#inspect-toggle').click();page.locator('#tray-toggle').click();check('tray collapse',not page.locator('#tray-body').is_visible());page.locator('#tray-toggle').click()
    page.locator('#search').focus();page.keyboard.press('Control+k');page.locator('#query').fill('RISK');page.keyboard.press('ArrowDown');page.keyboard.press('Enter');check('keyboard palette risk',page.locator('#title').inner_text()=='風險分析工作區');page.locator('#period').select_option('all');page.locator('#date-var').select_option('2026-06-12');check('VaR missing / ES missing',page.locator('[data-value=var]').inner_text()=='缺值' and page.locator('[data-value=es]').inner_text()=='缺值');check('risk negative and >100 retained','110%' in page.locator('.contrib').inner_text() and '-25%' in page.locator('.contrib').inner_text());shot(page,'light-1920-risk');page.get_by_role('button',name='Graphite',exact=True).click();shot(page,'graphite-1920-risk')
    page.locator('#search').click();page.locator('#query').fill('SYN-H02');page.keyboard.press('Enter');check('holding palette read-only detail','SYN-H02' in page.locator('#inspect-body').inner_text());page.locator('#return-holdings').click();check('return focus to holding',page.evaluate("document.activeElement.dataset.holding")=='SYN-H02');page.locator('#hold-query').fill('SYN-H03');check('holding filter and missing return',page.locator('#hold-rows tr').count()==1 and '缺值' in page.locator('#hold-rows').inner_text());page.locator('#hold-query').fill('')
    page.locator('#report-state').select_option('pending');page.locator('#report-detail').click();check('pending not published','未發布' in page.locator('#detail-body').inner_text());page.keyboard.press('Escape');check('detail escape focus',page.evaluate('document.activeElement.id')=='report-detail');page.locator('#report-state').select_option('failed');page.locator('#report-detail').click();check('failed explicit','讀取失敗' in page.locator('#detail-body').inner_text());page.keyboard.press('Escape')
    page.locator('[data-work=research]').click();check('execution disabled',page.get_by_role('button',name='執行研究（停用）').is_disabled());page.locator('#search').focus();page.keyboard.press('Control+k');page.locator('#query').fill('not-existing');check('empty palette','無符合結果' in page.locator('#results').inner_text());page.keyboard.press('Escape');check('palette escape focus',page.evaluate('document.activeElement.id')=='search');shot(page,'graphite-1920-research');page.get_by_role('button',name='Research Desk Light').click();shot(page,'light-1920-research');check('no external requests, desktop',requests==[]);check('no JS errors, desktop',errors==[]);check('no document overflow, desktop',overflow(page));ctx.close()
    for w,h in [(2560,1440),(1440,900),(1280,800),(1024,768),(768,1024),(430,932),(390,844),(375,812),(320,700)]:
        ctx,page,requests,errors=session(w,h)
        for theme in ['graphite','light']:
            page.locator('button[data-theme='+theme+']').click();check(f'{theme} {w}x{h} no overflow',overflow(page));shot(page,f'{theme}-{w}x{h}-portfolio')
        if w<=600:
            check(f'{w} mobile single column',page.locator('#panels').evaluate("e=>getComputedStyle(e).gridTemplateColumns.split(' ').length")==1)
            page.locator('#inspect-toggle').click();check(f'{w} mobile inspector accessible',page.locator('#inspector').is_visible());page.locator('#inspect-close').click();page.locator('#search').click();page.locator('#query').fill('E03');page.keyboard.press('Enter');check(f'{w} mobile evidence dialog',page.locator('#detail').is_visible());page.keyboard.press('Escape');check(f'{w} mobile detail closed',not page.locator('#detail').is_visible());shot(page,f'light-{w}x{h}-evidence-return')
        check(f'{w} no requests or errors',requests==[] and errors==[]);ctx.close()
    result={'status':'PASS_ISOLATED_PROTOTYPE_ONLY','browser':browser.version,'source_sha256':digest(source),'checks':checks,'screenshots':captures,'environment':'LOCAL_UNBOUND; offline set_content of exact local HTML, all network requests blocked, no repository checkout','production_acceptance':False,'release_authorized':False}
    (OUT/'evidence.json').write_text(json.dumps(result,indent=2,ensure_ascii=False));print('PASS',len(checks),'checks',len(captures),'screenshots',browser.version);browser.close()
