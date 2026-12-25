// Source-level contract checks for UI 4.8.8 (RWD, a11y, F05 axis readability, compact single-column inspector, AUDT findings/remediation clarity).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

export function verifyV488Source(root) {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const src = fs.readFileSync(path.join(root, 'assets/js/src/app.bundle.source.js'), 'utf8');
  const bundle = fs.readFileSync(path.join(root, 'assets/js/app.bundle.js'), 'utf8');
  const css = fs.readFileSync(path.join(root, 'assets/css/102-research-os-shell.css'), 'utf8');

  assert.equal(src, bundle, 'runtime bundle must match canonical source');

  // F04: Keep stylesheet count unchanged at 24 with exact tail 100/101/102?v=ui-v488.
  const sheets = [...html.matchAll(/<link[^>]*rel=["']stylesheet["'][^>]*href=["']([^"']+)["']/g)].map((m) => m[1]);
  assert.equal(sheets.length, 24, 'UI 4.8.8 must not add extra stylesheet layers');
  assert.ok(sheets.at(-3).includes('100-ui-visual-system.css'));
  assert.ok(sheets.at(-2).includes('101-ui-workspace-refinement.css'));
  assert.ok(sheets.at(-1).includes('102-research-os-shell.css?v=ui-v489-r2'));

  // Shell controller remains strictly read-only.
  const block = src.match(/\/\/ BEGIN UI 4\.8\.2 shell\n([\s\S]*?)\/\/ END UI 4\.8\.2 shell/);
  assert.ok(block, 'shell controller block missing');
  const ctrl = block[1];
  assert.doesNotMatch(
    ctrl,
    /\b(fetch|supabase|localStorage|sessionStorage|dispatch|handleLogout|agentSave|perfReportRequest|perfReportRead|loadEconometricsDetail|loadResearchDashboard)\s*[.(]/,
    'UI 4.8.8 shell must remain strictly read-only'
  );

  // AUDT findings + remediation.open_by_priority side-by-side summary.
  assert.ok(ctrl.includes('const rosAudtSummary = report =>'), 'rosAudtSummary helper required');
  assert.ok(ctrl.includes('audit?.remediation?.open_by_priority'), 'must read remediation.open_by_priority');
  assert.ok(ctrl.includes("label: '原始 findings'") && ctrl.includes("label: '待辦案件（未結案）'"), 'governance inspector must show findings and remediation separately');
  assert.ok(ctrl.includes("label: 'AUDT 稽核與待辦案件'"), 'tray AUDT-CHK row must label findings + remediation');

  // WAI-ARIA tablist keyboard navigation + roving tabindex.
  assert.ok(ctrl.includes('function onResearchTrayTabKey(event)'), 'onResearchTrayTabKey required');
  assert.ok(ctrl.includes("'ArrowLeft','ArrowRight','Home','End'"), 'tablist must handle ArrowLeft/ArrowRight/Home/End');
  assert.ok(src.includes('onResearchTrayTabKey,'), 'onResearchTrayTabKey must be exported');
  assert.ok(html.includes('@keydown="onResearchTrayTabKey"'), 'tablist must bind onResearchTrayTabKey');
  assert.ok(html.includes(':tabindex="rosTrayTab===\'evidence\'?0:-1"'), 'evidence tab must use roving tabindex');
  assert.ok(html.includes(':tabindex="rosTrayTab===\'holdings\'?0:-1"'), 'holdings tab must use roving tabindex');
  assert.ok(html.includes(':tabindex="rosTrayTab===\'tasks\'?0:-1"'), 'tasks tab must use roving tabindex');

  // Subtitle updated.
  assert.ok(html.includes("rosIsMigrated ? 'Research OS 4.8.9 候選"));

  // Every selector in UI 4.8.8 CSS block must be scoped to .ros-active.
  const marker = '/* === UI 4.8.8:';
  const idx = css.indexOf(marker);
  assert.ok(idx >= 0, '102-research-os-shell.css must include UI 4.8.8 block');
  const nextMarker = css.indexOf('/* === UI 4.8.9 feedback fixes:', idx + marker.length);
  const section = nextMarker >= 0 ? css.slice(idx, nextMarker) : css.slice(idx);
  assert.ok(section.includes('max-height:44vh'), 'single-column inspector must bound vertical height');
  assert.ok(section.includes('.port-axis-text {font-size:11px!important}'), 'F05 port axis 11px opt-in rule required');
  assert.ok(section.includes('.ui-axis span {font-size:11px!important}'), 'F05 ui-axis 11px opt-in rule required');
  assert.ok(section.includes('prefers-reduced-motion:reduce'), 'reduced-motion guard required');

  const stripped = section.replace(/\/\*[\s\S]*?\*\//g, '').replace(/@media[^{]*\{/g, '');
  const selectors = [...stripped.matchAll(/([^{}]+)\{/g)].map((x) => x[1].trim()).filter(Boolean);
  assert.ok(selectors.length >= 8, 'expected scoped UI 4.8.8 CSS rules');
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
      assert.ok(sel.includes('.ros-active'), `UI 4.8.8 selector must be scoped to .ros-active: ${sel}`);
    }
  }
  return { sheets: sheets.length, scopedSelectors: selectors.length };
}
