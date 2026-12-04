/** Browser ES module; normal file:// imports, never eval/function serialization. */
import { getBoxToBoxArrow } from '../../node_modules/perfect-arrows/dist/perfect-arrows.esm.js';
import { fitHandwriting } from './typography.mjs';
import { DESIGN_BUDGET, THEMES } from './tokens.mjs';
const rect = element => {
  const b = element.getBoundingClientRect();
  return { x: b.x, y: b.y, w: b.width, h: b.height };
};
function compactText(element) {
  const range = document.createRange(); range.selectNodeContents(element);
  const b = range.getBoundingClientRect();
  return { x: b.x, y: b.y, w: b.width, h: b.height };
}
const contains = (b, x, y, margin = 0) => x > b.x - margin && x < b.x + b.w + margin && y > b.y - margin && y < b.y + b.h + margin;
const overlaps = (a, b, gap = 0) => a.x < b.x + b.w + gap && a.x + a.w + gap > b.x && a.y < b.y + b.h + gap && a.y + a.h + gap > b.y;
export function addEdgeNotes(layout) {
  const root = document.querySelector('#page'), photos = [...document.querySelectorAll('.photo')];
  const blocked = [...document.querySelectorAll('.text-block,.music,.rec')].map(el => {
    const area = rect(el);
    return el.matches('.rec') ? { ...area, x: area.x - 18, w: area.w + 36 } : area;
  });
  const placedNotes = [];
  for (const [i, photo] of photos.slice(0, layout.structuredCopy?3:2).entries()) {
    if (!layout.notes?.[i]) continue;
    const note = document.createElement('span'); note.className = 'note';
    note.dataset.target = photo.dataset.index; note.textContent = layout.notes[i]; root.append(note);
    const size = compactText(note), b = rect(photo), options = [];
    for (let x = b.x + 12; x < b.x + b.w - size.w; x += 18) options.push([x, b.y + b.h + 30], [x, b.y - size.h - 30]);
    for (let y = b.y + 12; y < b.y + b.h - size.h; y += 18) options.push([b.x + b.w + 30, y], [b.x - size.w - 30, y]);
    // Structured captions are information, not optional decoration. Explore
    // remaining safe paper near the target before dropping an edge annotation.
    if(layout.structuredCopy){
      for(let y=16;y+size.h<1165;y+=16)for(let x=16;x+size.w<884;x+=32){
        options.push([x,y]);
      }
    }
    const scored = options.map(([x, y]) => {
      note.style.left = x + 'px'; note.style.top = y + 'px'; const n = compactText(note);
      const valid = n.x >= 12 && n.y >= 12 && n.x + n.w < 888 && n.y + n.h < 1170 &&
        ![...window.__photoGeometry.faces, ...blocked].some(other => overlaps(n, other, 6)) &&
        !(i === 1 ? [] : placedNotes).some(other => overlaps(n, other, 28)) &&
        photos.every(p => !overlaps(n, rect(p), 12));
      return { x, y, bounds: n, valid, score: Math.abs(y - b.y - b.h) + Math.abs(x + size.w / 2 - b.x - b.w / 2) * .3 };
    }).filter(option => option.valid).sort((a, b) => a.score - b.score);
    if (i > 0 && placedNotes.length) {
      const first = root.querySelector('.note');
      const original = { left: first.style.left, top: first.style.top };
      const follows = bounds => scored.filter(option =>
        option.bounds.y >= bounds.y + bounds.h + 18 && !overlaps(option.bounds, bounds, 28));
      let ordered = follows(placedNotes[placedNotes.length - 1]);
      if (!ordered.length && i === 1) {
        // Search both captions jointly: excluding the old first position here
        // would discard the very pockets that moving it is intended to free.
        for (const position of JSON.parse(first.dataset.safePositions ?? '[]')) {
          first.style.left = position.x + 'px'; first.style.top = position.y + 'px';
          const bounds = compactText(first);
          ordered = follows(bounds);
          if (ordered.length) { placedNotes[0] = bounds; break; }
        }
        if (!ordered.length) Object.assign(first.style, original);
      }
      scored.splice(0, scored.length, ...ordered);
    }
    if (!scored.length) { note.remove(); continue; }
    note.dataset.safePositions=JSON.stringify(scored.map(({x,y})=>({x,y})));
    note.style.left = scored[0].x + 'px'; note.style.top = scored[0].y + 'px'; placedNotes.push(rect(note));
  }
}
function curveSamples(curve, count = 12) {
  const [sx, sy, cx, cy, ex, ey] = curve;
  return Array.from({ length: count }, (_, i) => {
    const t = i / (count - 1), u = 1 - t;
    return [u * u * sx + 2 * u * t * cx + t * t * ex, u * u * sy + 2 * u * t * cy + t * t * ey];
  });
}
function arrowCollisions(curve, target) {
  const texts = [...document.querySelectorAll('.text-block,.note')].map(compactText);
  const photos = [...document.querySelectorAll('.photo')].filter(p => p !== target).map(rect);
  const points = curveSamples(curve);
  return {
    text: points.filter(([x, y]) => texts.some(b => contains(b, x, y, 2))).length,
    photo: points.filter(([x, y]) => photos.some(b => contains(b, x, y, 3))).length,
    face: points.filter(([x, y]) => window.__photoGeometry.faces.some(b => contains(b, x, y, 7))).length,
  };
}
function budgetArrow(svg, pen, color) {
  const budget = DESIGN_BUDGET;
  for (const note of document.querySelectorAll('.note')) {
    const photo = document.querySelector(`.photo[data-index="${note.dataset.target}"]`);
    const a = compactText(note), b = rect(photo);
    const dx = Math.max(b.x - a.x - a.w, a.x - b.x - b.w, 0);
    const dy = Math.max(b.y - a.y - a.h, a.y - b.y - b.h, 0);
    const distance = Math.hypot(dx, dy);
    if (distance < budget.minArrowDistancePx || distance > budget.maxArrowDistancePx) continue;
    const curve = getBoxToBoxArrow(a.x, a.y, a.w, a.h, b.x, b.y, b.w, b.h,
      { bow: .18, stretch: .35, padStart: 8, padEnd: 8 });
    const [sx0, sy0, , , ex0, ey0] = curve;
    const chord = Math.hypot(ex0 - sx0, ey0 - sy0);
    const onPage = curveSamples(curve).every(([x, y]) => x >= 10 && x <= 890 && y >= 10 && y <= 1190);
    // Large target boxes can produce a long bow despite a short nearest gap.
    if (chord > budget.maxArrowDistancePx || !onPage) continue;
    const collisions = arrowCollisions(curve, photo);
    if (collisions.text || collisions.photo || collisions.face) continue;
    const [sx, sy, cx, cy, ex, ey] = curve;
    const outside = Math.hypot(Math.max(b.x - ex, ex - b.x - b.w, 0), Math.max(b.y - ey, ey - b.y - b.h, 0));
    if (outside < 6 || outside > 10) continue;
    const group = document.createElementNS(svg.namespaceURI, 'g'); group.dataset.handArrow = 'true';
    const opts = { stroke: color, strokeWidth: 1.6, roughness: 1.1, seed: 71 };
    group.append(pen.path(`M ${sx} ${sy} Q ${cx} ${cy} ${ex} ${ey}`, opts));
    const angle = Math.atan2(ey - cy, ex - cx);
    for (const delta of [-.52, .52]) group.append(pen.line(ex, ey, ex - 11 * Math.cos(angle + delta), ey - 11 * Math.sin(angle + delta), opts));
    svg.append(group); window.__arrows.push({ curve, target: photo.dataset.index, outsideDistance: outside });
    if (window.__arrows.length >= budget.maxArrowsPerPage) break;
  }
}
// Six distinct, deliberately small assets; a page selects at most two identifiers.
const ASSETS = {
  tape: (pen, x, y, ink) => pen.path(`M ${x} ${y} l 95 -6 l 3 23 l -95 6 Z`, { fill: '#c9b89688', fillStyle: 'hachure', stroke: '#bbaa8844', roughness: .6, seed: 1 }),
  clip: (pen, x, y, ink) => pen.path(`M ${x} ${y + 25} v -25 c 0 -14 18 -14 18 0 v 32 c 0 19 -25 19 -25 0 v -29`, { stroke: ink, strokeWidth: 1.2, seed: 2 }),
  star: (pen, x, y, ink) => pen.path(`M ${x} ${y - 10} q 2 9 10 10 q -9 2 -10 10 q -2 -9 -10 -10 q 9 -2 10 -10`, { stroke: ink, strokeWidth: 1.2, seed: 3 }),
  wave: (pen, x, y, ink) => pen.path(`M ${x} ${y} q 10 -8 20 0 t 20 0 t 20 0`, { stroke: ink, strokeWidth: 1.3, seed: 4 }),
  cloud: (pen, x, y, ink) => pen.path(`M ${x} ${y} c -15 0 -15 -16 0 -16 c 0 -18 24 -20 30 -4 c 20 -6 28 18 8 20 Z`, { stroke: ink, strokeWidth: 1.2, seed: 5 }),
  timestamp: (pen, x, y, ink) => pen.path(`M ${x} ${y} h 45 m -45 4 h 45 m -40 4 h 2 m 5 0 h 2 m 5 0 h 2`, { stroke: ink, strokeWidth: 1, seed: 6 }),
};
function stickers(svg, pen, layout, color) {
  const picks = { warm_paper: ['tape', 'clip'], dark_chalkboard: ['star', 'wave'], bw_editorial: ['clip', 'wave'],
    blur_cinema: ['timestamp', 'star'], sunny_calendar: ['tape', 'cloud'], sky_bleed: ['cloud', 'wave'] }[layout.theme];
  const photos = [...document.querySelectorAll('.photo')], occupied = [...document.querySelectorAll('.text-block,.note,figcaption')].map(rect);
  for (const [i, id] of picks.slice(0, DESIGN_BUDGET.maxStickersPerPage).entries()) {
    const b = rect(photos[Math.min(i, photos.length - 1)]);
    const choices = id === 'tape' ? [[b.x + b.w * .28, b.y - 12]]
      : id === 'clip' ? [[b.x + b.w - 36, b.y - 14]]
      : [[b.x + 30, b.y - 10], [b.x + b.w - 80, b.y + b.h + 8]];
    const assetBox = (x, y) => id === 'clip' ? { x: x - 10, y: y - 30, w: 40, h: 65 }
      : id === 'tape' ? { x: x - 4, y: y - 4, w: 112, h: 34 }
      : { x: x - 16, y: y - 36, w: 86, h: 62 };
    const safe = choices.find(([x, y]) => {
      const area = assetBox(x, y);
      return area.x > 8 && area.y > 8 && area.x + area.w < 892 && area.y + area.h < 1180 &&
        ![...window.__photoGeometry.faces, ...occupied].some(f => overlaps(area, f, 4));
    });
    if (!safe) continue;
    const group = document.createElementNS(svg.namespaceURI, 'g'); group.dataset.sticker = id;
    if (id === 'tape') {
      const carrier = document.createElementNS(svg.namespaceURI, 'foreignObject');
      carrier.setAttribute('x', safe[0]); carrier.setAttribute('y', safe[1]);
      carrier.setAttribute('width', 110); carrier.setAttribute('height', 38);
      const tape = document.createElementNS('http://www.w3.org/1999/xhtml', 'div');
      tape.className = 'washi-tape'; tape.style.transform = 'rotate(-4deg)';
      carrier.append(tape); group.append(carrier);
    } else group.append(ASSETS[id](pen, safe[0], safe[1], color));
    svg.append(group);
  }
}
function maskLayer(svg) {
  const ns = svg.namespaceURI, id = svg.id + '-face-safe', defs = document.createElementNS(ns, 'defs');
  const mask = document.createElementNS(ns, 'mask'); mask.id = id; mask.setAttribute('maskUnits', 'userSpaceOnUse');
  mask.innerHTML = '<rect width="900" height="1200" fill="white"/>' + window.__photoGeometry.faces.map(f => `<rect x="${f.x - 7}" y="${f.y - 7}" width="${f.w + 14}" height="${f.h + 14}" fill="black"/>`).join('');
  defs.append(mask); const group = document.createElementNS(ns, 'g');
  while (svg.firstChild) group.append(svg.firstChild);
  group.setAttribute('mask', `url(#${id})`); svg.append(defs, group);
}
export function decorate(layout) {
  const svg = document.querySelector('#rough'), pen = rough.svg(svg), theme = THEMES[layout.theme];
  window.__arrows = [];
  window.__notations = [];
  const accents = [
    {target:document.querySelector('.journal.lead .rn-target'),type:['dark_chalkboard','bw_editorial','blur_cinema'].includes(layout.theme)?'underline':'highlight',color:theme.highlight},
    {target:document.querySelector('.title .display-mark'),type:'underline',color:theme.highlight},
  ];
  for (const [index, accent] of accents.slice(0, DESIGN_BUDGET.maxRoughNotationsPerPage).entries()) {
    if (!accent.target) continue;
    const annotation = RoughNotation.annotate(accent.target, {
      type:accent.type,color:accent.color,strokeWidth:index?1.3:2,
      multiline:true,animate:false,iterations:1,padding:1,
    });
    if (Number.isInteger(layout.decorationSeed)) {
      if (!('_seed' in annotation)) throw Error('Pinned rough-notation seed adapter is unavailable');
      annotation._seed = layout.decorationSeed+index;
    }
    annotation.show();
    const notation = accent.target.parentElement.querySelector('svg');
    if (notation) {
      const b=notation.getBoundingClientRect(),group=document.createElementNS(svg.namespaceURI,'g');
      group.setAttribute('transform',`translate(${b.x},${b.y})`);group.dataset.roughNotation='true';
      while(notation.firstChild)group.append(notation.firstChild);
      svg.append(group);
    }
    annotation.remove();
  }
  budgetArrow(svg, pen, theme.accent); stickers(svg, pen, layout, theme.accent);
  if (layout.theme === 'sunny_calendar') {
    const grid = document.querySelector('#calendar'), gridPen = rough.svg(grid);
    const options = { stroke: theme.accent, strokeWidth: 1.2, roughness: 1, seed: 99 };
    for (let i = 0; i <= 7; i++) grid.append(gridPen.line(40 + i * 117, 150, 40 + i * 117, 1150, options));
    for (let i = 0; i <= 3; i++) grid.append(gridPen.line(40, 205 + i * 315, 859, 205 + i * 315, options));
    ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'].forEach((day, i) => {
      const text = document.createElementNS(svg.namespaceURI, 'text'); text.setAttribute('x', 48 + i * 117); text.setAttribute('y', 180);
      text.setAttribute('fill', theme.accent); text.style.font = '20px Caveat'; text.textContent = day; grid.append(text);
    });
  }
  maskLayer(svg); maskLayer(document.querySelector('#calendar'));
}
export function refreshArrows(layout) {
  // Ink resolution may remove an unsafe note; refresh only its optional arrow.
  const svg = document.querySelector('#rough');
  svg.querySelectorAll('[data-hand-arrow]').forEach(node => node.remove());
  window.__arrows = [];
  const layer = svg.querySelector('g[mask]') ?? svg;
  budgetArrow(layer, rough.svg(svg), THEMES[layout.theme].accent);
}
export function auditDoodles() {
  let text = 0, photo = 0;
  for (const arrow of window.__arrows) {
    const target = document.querySelector(`.photo[data-index="${arrow.target}"]`), hit = arrowCollisions(arrow.curve, target);
    text += hit.text; photo += hit.photo;
  }
  const ids = [...document.querySelectorAll('[data-sticker]')].map(el => el.dataset.sticker);
  return { arrowTextCollisionCount: text, arrowPhotoInteriorStabCount: photo,
    roughNotationCount: document.querySelectorAll('[data-rough-notation]').length,
    uniqueStickerCount: new Set(ids).size, duplicateStickerCount: ids.length - new Set(ids).size,
    stickerIds: ids, arrows: window.__arrows };
}
if (typeof window !== 'undefined') window.V42Doodles = { addEdgeNotes, decorate, refreshArrows, auditDoodles, fitHandwriting };
