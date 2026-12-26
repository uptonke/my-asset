import assert from 'node:assert/strict';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { test } from 'node:test';
import { CITY_BG_ASSET, CITY_ROOF, createCity } from '../assets/hq/city.mjs';

test('stylized Taipei diorama backdrop asset is local, compressed and wired via coupled #cityBg layer', () => {
  const assetUrl = new URL('../' + CITY_BG_ASSET, import.meta.url);
  assert.ok(existsSync(assetUrl), `missing backdrop asset: ${CITY_BG_ASSET}`);
  const bytes = statSync(assetUrl).size;
  assert.ok(bytes > 40_000 && bytes < 350_000, `backdrop asset should be compressed (<350 KiB), got ${bytes}`);

  const html = readFileSync(new URL('../hq.html', import.meta.url), 'utf8');
  assert.match(html, /id="cityBg"/);

  const css = readFileSync(new URL('../assets/hq/hq.css', import.meta.url), 'utf8');
  assert.match(css, /#cityBg[\s\S]*url\('\.\/taipei-cbd-bg\.jpg'\)/);
  assert.match(css, /#stage\.has-city\.night #cityBg:after/);
  assert.match(css, /#stage\.has-city\.portrait #cityBg:before/);
  assert.match(css, /aspect-ratio:\s*16\s*\/\s*9/);
  assert.doesNotMatch(css, /mask-image:/, 'avoid mask-image compositor black-band risk on portrait #cityBg');

  const icons = readFileSync(new URL('../assets/hq/icons.mjs', import.meta.url), 'utf8');
  assert.match(icons, /\bmoon:\s*'/);

  assert.equal(CITY_ROOF.imgW, 1344);
  assert.equal(CITY_ROOF.imgH, 756);
  assert.equal(CITY_ROOF.defaultZoom, 1.0);
  assert.ok(CITY_ROOF.deckW >= 26 && CITY_ROOF.deckD >= 26);

  const uiTest = readFileSync(new URL('./ui/hq.mjs', import.meta.url), 'utf8');
  assert.match(uiTest, /woff2\|jpg/);
});

test('createCity builds a static 4-corner rooftop terrace deck plus night bollard lights and cleanly disposes resources', async () => {
  const { Scene } = await import('../assets/hq/vendor/three.module.min.js');
  const scene = new Scene();
  const city = createCity(scene);
  const meshes = scene.children.filter((m) => m.isInstancedMesh);
  assert.equal(meshes.length, 2, 'city companion should render the rooftop deck and night bollard lights');
  for (const m of meshes) {
    assert.equal(m.layers.mask, 1, 'city meshes must sit on static layer 0 for backdrop caching');
    assert.equal(m.castShadow, false);
  }
  assert.ok(meshes[0].count >= 12);
  assert.ok(meshes[1].count >= 8);

  city.setFloor(2);
  city.setNight(true);
  city.setVisible(false);
  assert.ok(meshes.every((m) => !m.visible));
  city.setVisible(true);
  assert.ok(meshes.every((m) => m.visible));
  city.setFloor(1);
  city.setNight(false);
  city.dispose();
  assert.equal(scene.children.filter((m) => m.isInstancedMesh).length, 0);
});
