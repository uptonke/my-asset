// Original textures drawn once on local canvases. Screens show abstract glyphs.
export function surfaces({ paint }) {
  let seed = 238;
  function random() {
    seed = (1664525 * seed + 1013904223) >>> 0;
    return seed / 4294967296;
  }

  function flooring(wood) {
    const map = paint(1024, 1024, (c, w, h) => {
      c.fillStyle = wood ? '#b58863' : '#98abbb';
      c.fillRect(0, 0, w, h);
      const dx = wood ? 255 : 128,
        dy = wood ? 44 : 128;
      for (let y = 0; y < h; y += dy) {
        for (let x = wood ? -random() * dx : 0; x < w; x += dx) {
          c.fillStyle = wood ? '#c69c78' : '#e3e4df';
          c.fillRect(x, y, dx - 1, dy - 1);
          c.fillStyle = 'rgba(122,76,46,' + random() * (wood ? 0.15 : 0.042) + ')';
          c.fillRect(x, y, dx - 1, dy - 1);
          if (wood) {
            c.fillStyle = '#975e3112';
            for (let i = 0; i < 38; i++) c.fillRect(x + random() * 140, y + dy * random(), random() * 100, 1.5);
          }
        }
      }
    });
    map.userData.floor = true;
    return map;
  }

  function screen(main, accent, mode) {
    return paint(512, 288, (c) => {
      const rect = (x, y, w, h, color) => {
        c.fillStyle = color;
        c.fillRect(x, y, w, h);
      };
      rect(0, 0, 512, 288, main);
      rect(0, 0, 512, 30, '#ffffff20');
      for (let i = 0; i < 3; i++) rect(15 + 15 * i, 10, 8, 8, accent);
      c.font = 'bold 18px sans-serif';
      c.fillStyle = '#cfebff';
      c.fillText('SIM  /  ' + mode.toUpperCase(), 80, 22);
      if (mode === 'matrix') {
        for (let i = 0; i < 11; i++)
          for (let j = 0; j < 6; j++)
            rect(
              13 + i * 45,
              46 + j * 39,
              40,
              34,
              ['#335176', '#44789a', '#5ca9be', '#ffd48c', '#819ab1'][Math.floor(random() * 5)]
            );
        return;
      }
      if (mode === 'atlas') {
        // Stylised dot continents. No geography or market feed is queried.
        for (const [cx, cy, rx, ry] of [
          [94, 103, 65, 36],
          [122, 126, 33, 38],
          [154, 198, 26, 52],
          [244, 100, 24, 26],
          [266, 164, 39, 52],
          [356, 108, 92, 46],
          [364, 144, 24, 35],
          [421, 204, 35, 21],
        ]) {
          for (let x = 0; x < 500; x += 9)
            for (let y = 45; y < 275; y += 9)
              if (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 1 && random() > 0.08)
                rect(x, y, 6, 6, random() > 0.85 ? '#ffd993' : accent);
        }
        return;
      }
      if (mode === 'code') {
        for (let i = 0; i < 14; i++) {
          let x = 42 + Math.floor(random() * 5) * 19;
          for (let j = 0; j < 4; j++) {
            const size = random() * 65 + 12;
            rect(x, 46 + i * 17, size, 6, ['#a06afd', accent, '#97d7fc', '#f7ac73'][j]);
            x += size + 9;
          }
        }
        return;
      }
      for (let i = 0; i < 6; i++) rect(16, 58 + i * 35, 299, 2, '#ffffff22');
      for (let i = 0; i < 24; i++) {
        const h = 10 + random() * 66;
        rect(18 + i * 12.2, 260 - h, 7, h, i % 5 ? '#65aeeb' : accent);
      }
      c.beginPath();
      for (let i = 0; i < 21; i++) c.lineTo(18 + i * 14.5, 170 - 5 * i + Math.sin(i * 1.8) * 18 + random() * 25);
      c.strokeStyle = accent;
      c.lineWidth = 8;
      c.stroke();
      if (mode === 'big') {
        for (const [offset, col] of [
          [0, '#5583cc'],
          [0.5, accent],
          [1.32, '#faf9ff'],
        ]) {
          c.beginPath();
          c.arc(414, 118, 46, Math.PI * offset, 2 * Math.PI);
          c.lineWidth = 22;
          c.strokeStyle = col;
          c.stroke();
        }
      }
      for (let i = 0; i < (mode === 'big' ? 4 : 12); i++) {
        const y = 246 - i * 17;
        rect(342, y, random() * 42 + 58, 8, '#9dbbe9');
        rect(453, y, 34, 8, i % 3 ? accent : '#ff8b67');
      }
    });
  }

  const carpet = paint(1024, 768, (c, w, h) => {
    for (let y = 0; y < h; y += 48)
      for (let x = 0; x < w; x += 48) {
        c.fillStyle = ['#8799a7', '#8c9fac', '#92a2ad', '#90a2b0'][Math.floor(random() * 4)];
        c.fillRect(x, y, 48, 48);
        const across = (x + y) % 96 === 0;
        for (let i = 0; i < 48; i += 3) {
          c.fillStyle = random() > 0.48 ? '#ffffff12' : '#31445e16';
          c.fillRect(x + (across ? 0 : i), y + (across ? i : 0), across ? 48 : 1, across ? 1 : 48);
        }
      }
  });
  carpet.userData.floor = true;
  const brand = paint(600, 200, (c, w, h) => {
    c.font = 'bold 148px Arial,sans-serif';
    c.fillStyle = '#f9ffff';
    c.textAlign = 'center';
    c.fillText('A O S', w / 2, h * 0.77);
  });
  const poster = paint(256, 320, (c, w, h) => {
    c.fillStyle = '#e1eff6';
    c.fillRect(0, 0, w, h);
    c.fillStyle = '#ff995e';
    c.beginPath();
    c.arc(155, 88, 47, 0, Math.PI * 2);
    c.fill();
    for (let i = 0; i < 3; i++) {
      c.fillStyle = ['#8dcad1', '#4483a8', '#213d65'][i];
      c.beginPath();
      c.moveTo(0, 205 + i * 34);
      c.lineTo(i % 2 ? 185 : 63, 99 + i * 65);
      c.lineTo(w, 205 + i * 27);
      c.lineTo(w, h);
      c.lineTo(0, h);
      c.fill();
    }
  });
  const window = paint(256, 256, (c, w, h) => {
    const grad = c.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, '#96cff2');
    grad.addColorStop(0.72, '#e5f8ff');
    grad.addColorStop(1, '#bdcee4');
    c.fillStyle = grad;
    c.fillRect(0, 0, w, h);
    for (let i = 0; i < 9; i++) {
      const top = 110 + random() * 91;
      c.fillStyle = i % 2 ? '#b3ccdf' : '#c8dae4';
      c.fillRect(i * 29, top, 32, h - top);
      c.fillStyle = '#e5f2ff';
      for (let row = top + 7; row < h; row += 12) c.fillRect(i * 29 + 3, row, 22, 3);
    }
    c.fillStyle = '#ffffff55';
    c.transform(1, 0, -0.32, 1, 0, 0);
    c.fillRect(52, 0, 18, h);
    c.fillRect(75, 0, 7, h);
  });
  const shadow = paint(1024, 640, (c, w, h) => {
    c.shadowBlur = 46;
    c.shadowColor = '#2a456c';
    c.fillStyle = '#2a456c';
    c.fillRect(86, 84, w - 172, h - 168);
  });
  return {
    wood: flooring(true),
    tile: flooring(false),
    carpet,
    atlas: screen('#182f49', '#86c7dc', 'atlas'),
    matrix: screen('#122d4c', '#ffcc7b', 'matrix'),
    brand,
    poster,
    window,
    shadow,
    chart: screen('#162e59', '#4de5cc', 'chart'),
    code: screen('#1f304d', '#5be8c5', 'code'),
    big: screen('#182f54', '#49cdea', 'big'),
    risk: screen('#293658', '#ff9e64', 'big'),
  };
}
