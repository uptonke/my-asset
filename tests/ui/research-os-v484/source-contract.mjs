// Source-level contract checks for UI 4.8.4 (PERF / ATTR / ALOC / RISK / RCTL opt-in scope).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

export function verifyV484Source(root) {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const src = fs.readFileSync(path.join(root, 'assets/js/src/app.bundle.source.js'), 'utf8');
  const bundle = fs.readFileSync(path.join(root, 'assets/js/app.bundle.js'), 'utf8');
  const css = fs.readFileSync(path.join(root, 'assets/css/102-research-os-shell.css'), 'utf8');

  assert.equal(src, bundle, 'runtime bundle must match canonical source');

  // Keep stylesheet count unchanged (F04): 100/101/102 remain exact tail.
  const sheets = [...html.matchAll(/<link[^>]*rel=["']stylesheet["'][^>]*href=["']([^"']+)["']/g)].map((m) => m[1]);
  assert.equal(sheets.length, 24, 'UI 4.8.4 must not add extra stylesheet layers');
  assert.ok(sheets.at(-3).includes('100-ui-visual-system.css'));
  assert.ok(sheets.at(-2).includes('101-ui-workspace-refinement.css'));
  assert.ok(sheets.at(-1).includes('102-research-os-shell.css?v=ui-v489-r2'));

  // All 9 routes migrated through 4.8.4 remain present in rosMigratedRoutes and covered in rosInspectorSummary.
  const expectedRoutes = [
    'summary', 'holdings', 'monitor', 'ledger',
    'performance', 'decision-attribution', 'allocation-policy', 'risk-attribution', 'analytics:risk'
  ];
  const m = src.match(/const rosMigratedRoutes = Object\.freeze\((\[[^\]]+\])\);/);
  assert.ok(m, 'rosMigratedRoutes must exist');
  const actualRoutes = Function(`"use strict"; return (${m[1]});`)();
  for (const key of expectedRoutes) {
    assert.ok(actualRoutes.includes(key), `rosMigratedRoutes must keep ${key}`);
  }

  const inspBlock = src.match(/const rosInspectorSummary = computed\(\(\) => \{([\s\S]*?)\n        \}\);/);
  assert.ok(inspBlock, 'rosInspectorSummary block must exist');
  const insp = inspBlock[1];
  for (const key of expectedRoutes) {
    assert.ok(insp.includes(`key === '${key}'`), `rosInspectorSummary must handle ${key}`);
  }
  assert.doesNotMatch(insp, /\b(fetch|supabase|localStorage|sessionStorage|perfReportRequest|perfReportRead|loadEconometricsDetail)\s*[.(]/,
    'rosInspectorSummary must remain strictly read-only');
  assert.ok(html.includes("rosIsMigrated ? 'Research OS 4.8.9 候選"));

  // Every selector in UI 4.8.4 CSS block must be scoped to .ros-active and preserve semantic/chart colors.
  const marker = '/* === UI 4.8.4:';
  const idx = css.indexOf(marker);
  assert.ok(idx >= 0, '102-research-os-shell.css must include UI 4.8.4 block');
  const nextMarker = css.indexOf('/* === UI 4.8.5:', idx + marker.length);
  const section = nextMarker >= 0 ? css.slice(idx, nextMarker) : css.slice(idx);
  const stripped = section.replace(/\/\*[\s\S]*?\*\//g, '').replace(/@media[^{]*\{/g, '');
  const selectors = [...stripped.matchAll(/([^{}]+)\{/g)].map((x) => x[1].trim()).filter(Boolean);
  assert.ok(selectors.length >= 6, 'expected scoped UI 4.8.4 CSS rules');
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
      assert.ok(sel.includes('.ros-active'), `UI 4.8.4 selector must be scoped to .ros-active: ${sel}`);
    }
  }
  for (const forbidden of ['.ws-gold', '.ws-green', '.aloc-alert', '.aloc-outside', '.nav-change-fill-', '.risk-chart-negative', '.port-positive', '.port-negative', 'Chart.defaults']) {
    assert.ok(!section.includes(forbidden), `UI 4.8.4 must not override semantic/chart token: ${forbidden}`);
  }
  return { sheets: sheets.length, routes: actualRoutes.length, scopedSelectors: selectors.length };
}
