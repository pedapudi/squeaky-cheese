// The plan of an insert, and moving the pockets in it. The server says where a pocket may be, see places() in state.js.
import {$, path, FAMILIES, RED, INK, PAPER, holderRects, burst, esc} from './lib.js';
import {S, bin, change, cutOf, places, remember, view} from './state.js';

export const span = (ring, k) => Math.max(...ring.map(p => p[k])) - Math.min(...ring.map(p => p[k]));
export const unnamed = i => /^Object( \d+)?$/.test(i.name);
export function colours(family) {
  const f = FAMILIES[family];
  return {...f, line:f.on === INK ? f.field : f.cut === INK ? PAPER : INK};
}

// --- geometry ---
const between = (p, [a, b]) => {  // the point of a line closest to p
  const u = [b[0] - a[0], b[1] - a[1]], long = u[0] ** 2 + u[1] ** 2 || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]) / long));
  return [a[0] + t * u[0], a[1] + t * u[1]];
};
const far = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);
const edges = rings => rings.flatMap(r => r.slice(1).map((q, k) => [r[k], q]));
export const onEdge = (p, rings) => edges(rings).map(e => between(p, e)).reduce((a, b) => far(p, b) < far(p, a) ? b : a, [Infinity, Infinity]);
export const distance = (p, rings) => far(p, onEdge(p, rings));
// A point is inside if a line from it crosses an odd number of edges.
const inside = ([x, y], rings) => edges(rings).filter(([a, b]) => (a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]).length % 2;
const nearest = (p, rings) => inside(p, rings) ? p : onEdge(p, rings);

// --- moving a pocket ---
let drag = null;  // the pocket in hand
let ghost = null; // where the pointer wants it, if it cannot be there
export const dragging = () => drag !== null;

// Puts a pocket at the nearest free place to a point.
function put(item, rings, [x, y], angle) {
  const [nx, ny] = nearest([x, y], rings);
  if (nx !== Infinity) Object.assign(item, {x:+nx.toFixed(2), y:+ny.toFixed(2), angle});
  ghost = far([x, y], [item.x, item.y]) > .02 || item.angle !== angle ? {x, y, angle} : null;
}
const point = (box, e) => {
  const m = box.getScreenCTM().inverse();
  return [e.clientX * m.a + m.e, -(e.clientY * m.d + m.f)];
};
const quarter = a => {  // whole degrees, held for a moment at every eighth of a turn
  const straight = Math.round(a / 45) * 45;
  return ((Math.abs(a - straight) < 4 ? straight : Math.round(a)) + 360) % 360;
};

// Turning asks the server for one angle at a time, and always for the latest.
async function turn(d, angle) {
  d.angle = angle;
  if (d.asking) return;
  d.asking = true;
  while (d.shown !== d.angle) {
    const angle = d.angle, rings = await places(d.cut.item, angle);
    put(d.cut.item, rings, [d.from.x, d.from.y], d.shown = angle);
    if (drag === d) plan();
  }
  d.asking = false;
}

export function moveable(svg, choose) {
  svg.onpointerdown = e => {
    const [grip, turned, item] = ['[data-grip]', '[data-turn]', '.item'].map(s => e.target.closest(s));
    const id = grip?.dataset.grip ?? turned?.dataset.turn ?? item?.dataset.item ?? null;
    choose(id);
    if (!id) return;
    const cut = cutOf(id), start = point(svg, e), {x, y, angle} = cut.item;
    const d = drag = {cut, start, how:grip ? 'grip' : turned ? 'turn' : 'move', from:{x, y, angle}, shown:angle, angle};
    if (d.how === 'move') d.free = places(cut.item, angle).then(rings => d.rings = rings);
    svg.setPointerCapture(e.pointerId);
    e.preventDefault();
  };
  svg.onpointermove = e => {
    if (!drag) return;
    const at = point(svg, e), {cut, from, start} = drag;
    if (!drag.moved && far(at, start) < 1) return;
    if (!drag.moved) remember();
    drag.moved = true;
    if (drag.how === 'grip') {
      const a = -from.angle * Math.PI / 180;
      cut.grip = [(at[0] - from.x) * Math.cos(a) - (at[1] - from.y) * Math.sin(a), ...cut.grip.slice(1)];
    } else if (drag.how === 'turn') {
      turn(drag, quarter(Math.atan2(at[1] - from.y, at[0] - from.x) * 180 / Math.PI));
    } else {
      drag.to = [from.x + at[0] - start[0], from.y + at[1] - start[1]];
      if (drag.rings) put(cut.item, drag.rings, drag.to, from.angle);
    }
    plan();
  };
  svg.onpointerup = svg.onpointercancel = async () => {
    const d = drag;
    if (!d?.moved) return drag = null;
    const item = d.cut.item;
    if (d.how === 'move') put(item, await d.free, d.to, d.from.angle);
    while (d.asking) await new Promise(done => setTimeout(done, 20));
    drag = ghost = null;
    const {id, x, y, angle} = item;
    change(['update_item', d.how === 'grip' ? {item:id, grip:+d.cut.grip[0].toFixed(1), every:true} : {item:id, x, y, angle}]);
  };
}

// The arrow keys move the chosen pocket by a millimetre. The server hears of it when the keys rest.
let resting, steps = null;
export async function nudge(dx, dy) {
  const item = cutOf(S.chosen).item;
  if (!steps) remember();
  steps ??= places(item, item.angle);
  put(item, await steps, [item.x + dx, item.y + dy], item.angle);
  ghost = null;
  plan();
  clearTimeout(resting);
  resting = setTimeout(() => {
    steps = null;
    change(['update_item', {item:item.id, x:item.x, y:item.y}]);
  }, 300);
}

// --- drawing ---
export function plan() {
  const svg = $('#plan'), v = view(), {field, on, cut, line} = colours(bin().family);
  const [w, d] = [0, 1].map(k => 2.08 * Math.max(...v.rim.flat().map(p => p[k]))), b = svg.getBoundingClientRect();
  const u = Math.max(w / (b.width || 160), d / (b.height || 104));  // one pixel in mm
  const ink = (width = 1) => `stroke="${INK}" stroke-width="${width * u}"`;
  const shape = (rings, look) => `<path d="${path(rings)}" ${look}/>`;
  svg.setAttribute('viewBox', `${-w / 2} ${-d / 2} ${w} ${d}`);

  const insert = shape(v.top, `fill="${field}"`) + shape(v.floor, `fill="none" stroke="${on}" stroke-width="${u}" opacity=".5"`)
    + `<g fill="${RED}">${v.base ? '' : holderRects(S.project.holders)}</g>` + shape(v.posts, `fill="${PAPER}" ${ink()}`) + shape(v.rim, `fill="none" ${ink()}`)
    + v.labels.map(([x0, y0, x1, y1]) => `<rect x="${x0}" y="${y0}" width="${x1 - x0}" height="${y1 - y0}" fill="${PAPER}" ${ink()}/>`).join('');
  // Notches go through to the floor. The dashed line is the undercut that a fingertip hooks under.
  const notches = v.openings.map(r => shape(r, `fill="${PAPER}" ${ink()}`)).join('')
    + v.undercuts.map(r => shape(r, `fill="none" ${ink()} stroke-dasharray="${4 * u} ${3 * u}"`)).join('');
  const [xs, ys] = v.seams, seams = xs.map(x => `M${x} -999V999`).join('') + ys.map(y => `M-999 ${y}H999`).join('');

  const bad = new Set(S.project.issues.filter(i => i.level === 'error').map(i => i.item));
  let pockets = '', over = '';
  for (const c of v.cuts) {
    const i = c.item, chosen = S.chosen === i.id, fault = bad.has(i.id), fill = fault ? RED : cut;
    const place = p => `transform="translate(${p.x} ${p.y}) rotate(${p.angle})"`;
    pockets += `<g class="item" data-item="${i.id}" tabindex="0" role="button" aria-label="${esc(i.name)}" ${place(i)}>`
      + (chosen ? shape(c.shape, `fill="none" stroke="${PAPER}" stroke-width="${6 * u}"`) : '') + shape(c.shape, `fill="${fill}"`)
      + c.lines.map(r => shape(r, `fill="none" stroke="${fault ? PAPER : line}" stroke-width="${1.2 * u}" pointer-events="none"`)).join('') + '</g>';
    if (!unnamed(i)) over += `<text x="${i.x}" y="${-i.y + 5 * u}" transform="scale(1,-1)" text-anchor="middle" pointer-events="none"
      style="font-size:${16 * u}px;fill:${cut === INK || fault ? PAPER : INK};stroke:${fill};stroke-width:${5 * u}px;paint-order:stroke">${esc(i.name)}</text>`;
    if (fault) over += `<g transform="translate(${i.x} ${i.y + 30 * u}) scale(${.45 * u} ${-.45 * u})" pointer-events="none">${burst('CLUNK!', PAPER, RED)}</g>`;
    if (c.grip && (chosen || v.cuts.length === 1)) over += `<g ${place(i)}>${grabArrow(i.id, c.grip, u)}</g>`;
    if (chosen) over += `<g ${place(i)}>${turnHandle(i, u)}</g>`;
    if (chosen && ghost) over += `<g ${place(ghost)}>${shape(c.pocket, `fill="none" stroke="${PAPER}" stroke-width="${2 * u}" stroke-dasharray="${7 * u} ${5 * u}" pointer-events="none"`)}</g>`;
  }
  svg.innerHTML = `<clipPath id="rim"><path d="${path(v.rim)}"/></clipPath><g transform="scale(1,-1)">${insert}<g clip-path="url(#rim)">${notches}</g>${pockets}
    <path clip-path="url(#rim)" d="${seams}" stroke="${on}" stroke-width="${2.5 * u}" fill="none" pointer-events="none"/>${over}</g>`;
}

const grabArrow = (id, [x, , high], u) => `<g data-grip="${id}" style="cursor:ew-resize" transform="translate(${x} ${high + 10 + 4 * u})">
  <circle cy="${10 * u}" r="${20 * u}" fill="transparent"/>
  <path d="M${-11 * u} ${19 * u}h${22 * u}l${-11 * u} ${-16 * u}z" fill="${PAPER}" stroke="${INK}" stroke-width="${2 * u}" stroke-linejoin="round"/></g>`;

function turnHandle(item, u) {
  const end = Math.max(...item.outline.map(p => p[0])), tip = item.outline.filter(p => p[0] > end - 1).map(p => p[1]);
  return `<g data-turn="${item.id}" style="cursor:grab" transform="translate(0 ${(Math.min(...tip) + Math.max(...tip)) / 2})">
    <circle cx="${end + 16 * u}" r="${18 * u}" fill="transparent"/><path d="M${end} 0h${10 * u}" stroke="${PAPER}" stroke-width="${2 * u}"/>
    <circle cx="${end + 16 * u}" r="${7.5 * u}" fill="${PAPER}" stroke="${INK}" stroke-width="${2 * u}"/></g>`;
}
