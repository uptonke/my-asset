// Source-level contract checks for UI 4.8.6 (all 14/14 opt-in Research OS routes complete).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

export function verifyV486Source(root) {
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const src = fs.readFileSync(path.join(root, 'assets/js/src/app.bundle.source.js'), 'utf8');
  const bundle = fs.readFileSync(path.join(root, 'assets/js/app.bundle.js'), 'utf8');
  const css = fs.readFileSync(path.join(root, 'assets/css/102-research-os-shell.css'), 'utf8');

  assert.equal(src, bundle, 'runtime bundle must match canonical source');

  // Keep stylesheet count unchanged (F04): 100/101/102 remain exact tail.
  const sheets = [...html.matchAll(/<link[^>]*rel=["']stylesheet["'][^>]*href=["']([^"']+)["']/g)].map((m) => m[1]);
  assert.equal(sheets.length, 24, 'UI 4.8.6 must not add extra stylesheet layers');
  assert.ok(sheets.at(-3).includes('100-ui-visual-system.css'));
  assert.ok(sheets.at(-2).includes('101-ui-workspace-refinement.css'));
  assert.ok(sheets.at(-1).includes('102-research-os-shell.css?v=ui-v489-r2'));

  // 14/14 route coverage matches rosRoutes allowlist exactly.
  const rosRoutesBlock = src.match(/const rosRoutes = Object\.freeze\(\[([\s\S]*?)\]\.map/);
  assert.ok(rosRoutesBlock, 'rosRoutes allowlist must exist');
  const allowlistKeys = [...rosRoutesBlock[1].matchAll(/\['[A-Z]+','([^']+)'/g)].map((x) => x[1]);
  assert.equal(allowlistKeys.length, 14);

  const m = src.match(/const rosMigratedRoutes = Object\.freeze\((\[[^\]]+\])\);/);
  assert.ok(m, 'rosMigratedRoutes must exist');
  const migratedRoutes = Function(`"use strict"; return (${m[1]});`)();
  assert.equal(migratedRoutes.length, 14, 'all 14 routes must be migrated in UI 4.8.6');
  assert.deepEqual([...migratedRoutes].sort(), [...allowlistKeys].sort());

  const inspBlock = src.match(/const rosInspectorSummary = computed\(\(\) => \{([\s\S]*?)\n        \}\);/);
  assert.ok(inspBlock, 'rosInspectorSummary block must exist');
  const insp = inspBlock[1];
  for (const key of allowlistKeys) {
    assert.ok(insp.includes(`key === '${key}'`), `rosInspectorSummary must handle ${key}`);
  }
  assert.doesNotMatch(
    insp,
    /\b(fetch|supabase|localStorage|sessionStorage|perfReportRequest|perfReportRead|loadEconometricsDetail|loadResearchDashboard|agentRead|agentSave|dispatch)\s*[.(]/,
    'rosInspectorSummary must remain strictly read-only'
  );
  assert.ok(html.includes("rosIsMigrated ? 'Research OS 4.8.9 候選"));

  // Check UI 4.8.6 CSS scoping and preserved audit/agent severity tokens.
  const marker = '/* === UI 4.8.6:';
  const idx = css.indexOf(marker);
  assert.ok(idx >= 0, '102-research-os-shell.css must include UI 4.8.6 block');
  const nextMarker = css.indexOf('/* === UI 4.8.7:', idx + marker.length);
  const section = nextMarker >= 0 ? css.slice(idx, nextMarker) : css.slice(idx);
  const stripped = section.replace(/\/\*[\s\S]*?\*\//g, '').replace(/@media[^{]*\{/g, '');
  const selectors = [...stripped.matchAll(/([^{}]+)\{/g)].map((x) => x[1].trim()).filter(Boolean);
  assert.ok(selectors.length >= 6, 'expected scoped UI 4.8.6 CSS rules');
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
      assert.ok(sel.includes('.ros-active'), `UI 4.8.6 selector must be scoped to .ros-active: ${sel}`);
    }
  }
  for (const forbidden of ['.audt-invalid', '.audt-review', '.audt-severity', '.audt-threshold', '.agent-delta-up', 'Chart.defaults']) {
    assert.ok(!section.includes(forbidden), `UI 4.8.6 must not override severity/chart token: ${forbidden}`);
  }
  // Confirm both remaining ECON accordions from 4.8.5 review are converged.
  assert.ok(section.includes('#mc-dcc-prospective-v2712') && section.includes('#econ-research-dashboard-v1711'));
  return { sheets: sheets.length, routes: migratedRoutes.length, scopedSelectors: selectors.length };
}
