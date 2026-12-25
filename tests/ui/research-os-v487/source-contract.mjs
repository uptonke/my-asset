// Source-level contract checks for UI 4.8.7 (cross-workspace tray, holding search, stale-selection invalidation).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

export function verifyV487Source(root) {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const src = fs.readFileSync(path.join(root, 'assets/js/src/app.bundle.source.js'), 'utf8');
  const bundle = fs.readFileSync(path.join(root, 'assets/js/app.bundle.js'), 'utf8');
  const css = fs.readFileSync(path.join(root, 'assets/css/102-research-os-shell.css'), 'utf8');

  assert.equal(src, bundle, 'runtime bundle must match canonical source');

  // Keep stylesheet count unchanged (F04): 100/101/102 remain exact tail.
  const sheets = [...html.matchAll(/<link[^>]*rel=["']stylesheet["'][^>]*href=["']([^"']+)["']/g)].map((m) => m[1]);
  assert.equal(sheets.length, 24, 'UI 4.8.7 must not add extra stylesheet layers');
  assert.ok(sheets.at(-3).includes('100-ui-visual-system.css'));
  assert.ok(sheets.at(-2).includes('101-ui-workspace-refinement.css'));
  assert.ok(sheets.at(-1).includes('102-research-os-shell.css?v=ui-v489-r2'));

  // Entire UI 4.8.2–4.8.7 shell controller must remain strictly read-only and session-only.
  const block = src.match(/\/\/ BEGIN UI 4\.8\.2 shell\n([\s\S]*?)\/\/ END UI 4\.8\.2 shell/);
  assert.ok(block, 'shell controller block missing');
  const ctrl = block[1];
  assert.doesNotMatch(
    ctrl,
    /\b(fetch|supabase|localStorage|sessionStorage|dispatch|handleLogout|agentSave|perfReportRequest|perfReportRead|loadEconometricsDetail|loadResearchDashboard)\s*[.(]/,
    'UI 4.8.7 shell must not introduce network, persistence, or write actions'
  );

  // Required exports and stale-selection invalidation watcher.
  for (const sym of [
    'rosTrayTab', 'rosSelectedHolding', 'rosAllHoldings', 'rosHoldingResults',
    'rosSelectedHoldingDetail', 'rosEvidenceRows', 'rosTaskRows',
    'setResearchTrayTab', 'selectResearchHolding', 'clearResearchHolding'
  ]) {
    assert.ok(ctrl.includes(sym), `controller must define ${sym}`);
    assert.ok(src.includes(sym), `symbol ${sym} must be exported`);
  }
  assert.ok(ctrl.includes('watch([rosAllowed, rosActive, groupedHoldings]'), 'stale-selection invalidation watcher required');
  assert.ok(ctrl.includes('rosTrayTab.value = \'evidence\'; rosSelectedHolding.value = null;'), 'mode switch must reset tray tab and holding selection');

  // Preserve [data-ros-route] count contract (14) separate from [data-ros-holding].
  assert.ok(html.includes(':data-ros-route="row[1]"'));
  assert.ok(html.includes(':data-ros-holding="h.ticker"'));
  assert.ok(html.includes('role="tablist"') && html.includes('id="ros-tray-tab-evidence"') && html.includes('id="ros-tray-tab-holdings"') && html.includes('id="ros-tray-tab-tasks"'));
  assert.ok(html.includes('權重分母為證券市值（不含現金）'));
  assert.ok(html.includes('找不到符合的頁面或持倉'));
  assert.ok(ctrl.includes('const rosFinite = v =>'), 'rosFinite missing-value helper required');
  assert.doesNotMatch(ctrl, /Number\.isFinite\(Number\(stock\./, 'must not coerce null/blank stock values to 0');
  assert.ok(html.includes('id="ros-inspector-heading" tabindex="-1"'), 'inspector heading must accept programmatic focus');
  assert.ok(ctrl.includes("querySelectorAll('[data-ros-route], [data-ros-holding]')"));

  // Every CSS selector in UI 4.8.7 block must be scoped to .ros-active.
  const marker = '/* === UI 4.8.7:';
  const idx = css.indexOf(marker);
  assert.ok(idx >= 0, '102-research-os-shell.css must include UI 4.8.7 block');
  const nextMarker = css.indexOf('/* === UI 4.8.8:', idx + marker.length);
  const section = nextMarker >= 0 ? css.slice(idx, nextMarker) : css.slice(idx);
  const stripped = section.replace(/\/\*[\s\S]*?\*\//g, '').replace(/@media[^{]*\{/g, '');
  const selectors = [...stripped.matchAll(/([^{}]+)\{/g)].map((x) => x[1].trim()).filter(Boolean);
  assert.ok(selectors.length >= 6, 'expected scoped UI 4.8.7 CSS rules');
  const splitTopLevel = (str) => {
    const out = []; let depth = 0, cur = '';
    for (const ch of str) {
      if (ch === '(') depth++;
      else if (ch === ')') depth = Math.max(0, depth - 1);
      if (ch === ',' && depth === 0) { if (cur.trim()) out.push(cur.trim()); cur = ''; }
      else cur += ch;
    }
    if (cur.trim()) out.push(cur.trim());
    return out;
  };
  for (const group of selectors) {
    for (const sel of splitTopLevel(group)) {
      assert.ok(sel.includes('.ros-active'), `UI 4.8.7 selector must be scoped to .ros-active: ${sel}`);
    }
  }
  return { sheets: sheets.length, scopedSelectors: selectors.length };
}
