// Original 24-unit stroke pictograms.
const paths = {
  cube: 'M12 2 21 7v10l-9 5-9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5v5',
  people:
    'M2 20v-2a4 4 0 0 1 4-4h5a4 4 0 0 1 4 4v2 M12 7.5a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0 M16 4a3.5 3.5 0 0 1 0 7 M18 14q4 .5 4 5v1',
  activity: 'M2 12h5l3-9 4 18 3-9h5',
  gear: 'M10 2h4l.7 2.6 2 .99 2.53-.84 2.02 3.5-1.96 1.93v3.64l1.96 1.93-2.02 3.5-2.53-.84-2 .99L14 22h-4l-.7-2.6-2-.99-2.53.84-2.02-3.5 1.96-1.93v-3.64L2.75 8.25l2.02-3.5 2.53.84 2-.99Z M15.3 12a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0',
  expand: 'M3 9V4q0-1 1-1h5 M15 3h5q1 0 1 1v5 M21 15v5q0 1-1 1h-5 M9 21H4q-1 0-1-1v-5',
  shrink: 'M3 9h6V3 M15 3v6h6 M21 15h-6v6 M9 21v-6H3',
  layers: 'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  down: 'M6 9l6 6 6-6',
  back: 'M10 5l-7 7 7 7 M3 12h18',
  close: 'M6 6l12 12 M18 6 6 18',
  tag: 'M3 3h9l9.1 9.1a1.7 1.7 0 0 1 0 2.4l-6.6 6.6a1.7 1.7 0 0 1-2.4 0L3 12Z M9 8a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
  sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 1v2 M12 21v2 M1 12h2 M21 12h2 M4 4l1.5 1.5 M18.5 18.5 20 20 M4 20l1.5-1.5 M18.5 5.5 20 4',
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z',
  pause: 'M6 5h3v14H6z M15 5h3v14h-3z',
  play: 'M6 4l14 8-14 8z',
  move: 'M12 2v20 M2 12h20 M9 5l3-3 3 3 M9 19l3 3 3-3 M5 9l-3 3 3 3 M19 9l3 3-3 3',
  mouse: 'M5 9a7 7 0 0 1 14 0v6a7 7 0 0 1-14 0Z M12 6v4',
  pointer: 'm4 3 16 8-7 2-2 7Z M13 13l7 7',
  left: 'M3 4v6h6 M3 10a9 9 0 1 1 2 8',
  right: 'M21 4v6h-6 M21 10a9 9 0 1 0-2 8',
  minus: 'M5 12h14',
  plus: 'M5 12h14 M12 5v14',
  reset:
    'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M12 2v4 M12 18v4 M2 12h4 M18 12h4 M13.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0',
  crown: 'M3 6l5 5 4-8 4 8 5-5-2 11H5Z M6 20h12',
  chart: 'M4 3v17h17 M8 14l4-5 3 3 6-7 M16 5h5v5',
  shield: 'M12 2q4 3 9 3c0 10-3 14-9 17-6-3-9-7-9-17q5 0 9-3z M8 12l3 3 5-6',
  sigma: 'M19 8V4H5l8 8-8 8h14v-4',
  globe: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M2 12h20 M12 2q-9 10 0 20 9-10 0-20',
  bell: 'M2 20h20 M3 16a9 9 0 0 1 18 0Z M10 4h4 M12 4v3',
  checklist: 'M8 4H5v17h14V4h-3 M9 2h6v5H9Z M8 13l3 3 5-6',
  code: 'M7 6l-5 6 5 6 M17 6l5 6-5 6 M14 3l-4 18',
  next: 'M9 5l7 7-7 7',
  check: 'M5 12l5 5 9-10',
  blocked: 'M12 6v8 M12 18v.3',
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2',
};

export function icon(id) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.classList.add('icon');
  path.setAttribute('d', paths[id]);
  svg.append(path);
  return svg;
}
