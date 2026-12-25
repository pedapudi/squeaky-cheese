// The insert designer. Projects live on the server, where AI agents edit the same ones.
import {$, esc, path, mm, el, FAMILIES, RED, INK, holderRects, sideView, burst, PAPER} from './lib.js';
import {View, Figure, partsOf, insertPart} from './scene.js';
import {showCatalog, showBin} from './catalog.js';

const STATIC = document.documentElement.hasAttribute('data-static');  // the published catalog, without a server behind it
let P = null, C, sel = null, photoId = null, tab = 'plan', mode = 'box', busy = 0, dragging = null;
let toastTimer; const toast = (t, keep) => { $('#toast').textContent = t; $('#toast').hidden = !t; clearTimeout(toastTimer); if (!keep) toastTimer = setTimeout(() => $('#toast').hidden = true, 7000); };
const binOf = () => C.bins.find(b => b.id === P.bin), look = () => FAMILIES[binOf().family];

async function op(name, args = {}, working) {
  busy++; if (working) toast(working, true);
  try {
    const r = await fetch('api/' + name, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(args)}), j = await r.json();
    if (!r.ok) throw Error(j.error);
    if (working) toast('');
    return j;
  } catch (e) { toast(e.message); throw e; } finally { busy--; }
}
async function change(name, args = {}, working) { try { const r = await op(name, {project:P.id, ...args}, working); await refresh(); return r; } catch { await refresh(); } }

async function refresh() {
  const r = await fetch(`files/${P.id}/project.json`); if (!r.ok) return;
  P = await r.json(); for (const c of P.cuts) { const {x, y, angle} = P.items.find(i => i.id === c.item); c.base = {x, y, angle}; }
  if (!P.items.some(i => i.id === sel)) sel = null;
  if (!P.photos.some(p => p.id === photoId)) photoId = P.photos.at(-1)?.id ?? null;
  draw();
}
async function projects() {
  const all = await op('list_projects');
  $('#projects').innerHTML = `<option value="">${all.length ? 'Open an insert' : 'No inserts yet'}</option>` + all.map(p => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('');
  $('#projects').value = P?.id ?? ''; return all;
}
// Addresses: #/catalog, #/bin/<id>, and #<project id>.
async function route() {
  const h = decodeURIComponent(location.hash.slice(1)), id = h.startsWith('/bin/') && h.slice(5), all = STATIC ? [] : await projects(), project = all.find(p => p.id === h);
  if (project) { if (P?.id !== h) { P = {id:h}; sel = photoId = null; tab = 'plan'; } } else P = null;
  $('#work').hidden = !project; $('#downloads').hidden = !project; const bin = !project && C.bins.some(b => b.id === id); $('#detail').hidden = !bin; $('#catalog').hidden = !!project || bin; if (!STATIC) $('#projects').value = P?.id ?? '';
  if (project) await refresh(); else if (bin) showBin(C, id, !STATIC && create); else showCatalog(C, all, !STATIC);
}
// An agent may be working on the same project, so follow its changes.
setInterval(async () => {
  if (STATIC || !P || busy || dragging || document.hidden || $('#dialog').open || $('#right').contains(document.activeElement)) return;
  const all = await fetch('api/list_projects', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'}).then(r => r.json()).catch(() => []);
  if (all.length !== $('#projects').options.length - 1) projects();
  const live = all.find(p => p.id === P?.id); if (live && live.rev !== P.rev && !busy && !dragging) refresh();
}, 1500);

function draw() {
  for (const b of document.querySelectorAll('[data-tab]')) b.setAttribute('aria-selected', b.dataset.tab === tab);
  const none = tab === 'photo' && !P.photos.length;
  $('#empty').textContent = 'Add a photo of your objects lying on a sheet of paper.'; $('#empty').hidden = !none;
  $('#plan').toggleAttribute('hidden', tab !== 'plan'); $('#photo').toggleAttribute('hidden', tab !== 'photo' || none); $('#solid').hidden = tab !== 'solid';
  $('#hint').textContent = none ? '' : {plan:'Drag a pocket to move it. Drag its round handle to turn it. Each line inside a pocket marks 5 mm of depth.', solid:'Drag to turn the model. Scroll to zoom.',
    photo:{box:'Drag a box around one object to trace it.', yes:'Click a part of the object that the outline leaves out.', no:'Click a part of the outline that is not the object.', corners:'Drag the four handles onto the paper corners.'}[mode]}[tab];
  $('#tools').replaceChildren();
  $('#photos').innerHTML = P.photos.map(p => `<button data-photo="${p.id}" aria-current="${p.id === photoId}"><span>Photo ${p.id.slice(1)}</span><small>${p.calibration ? (p.camera_height ? `camera ${p.camera_height / 10 | 0} cm up` : 'no paper') : 'needs corners'}</small></button>`).join('');
  const k = 84 / Math.max(1, ...P.items.map(i => size(i)[0]));  // silhouettes share one scale, so they compare
  $('#items').innerHTML = P.items.map(i => { const [l, w] = size(i); return `<button data-item="${i.id}" aria-current="${i.id === sel}"><span>${esc(i.name)}</span><small>${mm(l)} × ${mm(w)}, ${mm(i.depth)} deep</small><svg width="84" height="${Math.min(46, w * k + 2)}" viewBox="-42 ${-w * k / 2 - 1} 84 ${w * k + 2}"><path transform="scale(${k} ${-k})" d="${path([i.outline])}"/></svg></button>`; }).join('') || '<p class="note">Trace objects in a photo, or add them by size.</p>';
  const rank = {error:0, warning:1};
  $('#issues').innerHTML = [...P.issues].sort((a, b) => rank[a.level] - rank[b.level]).map(i => `<div class="issue ${i.level}"><span>${esc(i.message)}</span></div>`).join('') || `<div class="issue ok"><span>${P.items.length ? 'Ready to print.' : 'No problems.'}</span></div>`;
  inspector(); bin(); if (!none) ({plan, photo, solid})[tab]();
}
const size = i => [0, 1].map(k => Math.max(...i.outline.map(p => p[k])) - Math.min(...i.outline.map(p => p[k])));

const field = (label, key, value, step = 0.5) => `<label>${label}<input type="number" step="${step}" data-key="${key}" value="${+(+value).toFixed(2)}"></label>`;
function inspector() {
  const i = P.items.find(i => i.id === sel), box = $('#inspector');
  if (!i) { box.innerHTML = '<h3>Item</h3><p class="note">Select an item to adjust its pocket.</p>'; return; }
  const t = i.trace || {};
  box.innerHTML = `<h3>Item</h3><label>Name<input data-key="name" value="${esc(i.name)}"></label>${field('Pocket depth', 'depth', i.depth)}${i.thickness ? field('Object thickness', 'thickness', i.thickness) : ''}${field('Clearance', 'clearance', i.clearance, 0.1)}
    <label>Finger slot<input type="checkbox" data-key="finger" ${i.finger ? 'checked' : ''}></label>${field('X', 'x', i.x)}${field('Y', 'y', i.y)}${field('Angle', 'angle', i.angle, 5)}
    ${t.traced_length ? `<p class="note">The size from the photo is ${t.traced_length} × ${t.traced_width} mm. Check it with calipers.</p>` : ''}${t.warning ? `<div class="issue warning"><span>${esc(t.warning)}</span></div>` : ''}
    <div class="row">${i.photo ? '<button data-act="retrace">Trace again</button>' : ''}<button data-act="remove">Remove</button></div>`;
}
let binOpen = false;
function bin() {
  const b = binOf(), t = P.tub, held = b.tub.ribs.length + b.tub.blocks.length; if ($('#bin').contains(document.activeElement)) return;
  $('#bin').innerHTML = `<h3>${esc(b.name)}</h3><p class="note">${{'cross-checked':'The main dimensions agree across three published designs.', 'photo-measured':'The separator holders were measured on a catalog photo.', estimated:'Some dimensions are assumed to equal those of a similar container.', published:'Milwaukee publishes the width, depth and height, rounded to 0.1 in.', measured:'The dimensions are your measurements.'}[P.confidence]} <a href="#/bin/${b.id}">Dimensions and sources</a></p>` +
    field('Insert height', 'height', P.height) + field('Gap to bin, per side', 'fit', P.fit, 0.1) +
    [['notches', 'Finger notches'], ['vents', 'Air holes'], ['tabs', 'Corner tabs for printing']].map(([k, name]) => `<label>${name}<input type="checkbox" data-key="${k}" ${P[k] ?? true ? 'checked' : ''}></label>`).join('') +
    `<h3 style="margin-top:22px">Printer</h3><label>Nozzle, mm<select data-key="nozzle">${[...new Set([.4, .6, .8, t.nozzle])].sort().map(n => `<option ${n === t.nozzle ? 'selected' : ''}>${n}</option>`).join('')}</select></label><label>Printer<select data-key="printer" class="wide"><option value="">Other</option>${Object.keys(P.printers).map(n => `<option ${n === P.printer ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></label>
    ${P.printer ? `<p class="note">One part can be up to ${P.bed.map(mm).join(' × ')} mm.</p>` : ['Bed width', 'Bed depth', 'Print height'].map((name, n) => field(name, 'bed' + n, P.bed[n], 1)).join('')}
    ${P.parts > 1 ? `<p class="note">Prints in ${P.parts} parts, which meet at the ${t.ribs.some(r => r.kind === 'pair') ? 'separator holders' : 'lines in the plan'}.</p>` : ''}` +
    `<details ${binOpen ? 'open' : ''}><summary>Correct the interior</summary>${field('Width at the rim', 'width', t.width)}${field('Depth at the rim', 'depth', t.depth)}${field('Floor to rim', 'bin_height', t.height)}${field('Corner clip leg', 'corner', t.corner)}${field('Lean at floor, per side', 'bevel_run', t.bevel_run)}${field('Lean starts at height', 'bevel_rise', t.bevel_rise)}
    ${held ? `<label>Separator holders<input type="checkbox" data-key="ribs" ${t.ribs.length ? 'checked' : ''}></label>` : ''}<p class="note">The walls lean in towards the floor. Enter how much narrower the floor is on each side, and the height at which the lean starts. <a href="https://github.com/pedapudi/squeaky-cheese/blob/main/docs/measure.md" target="_blank" rel="noopener">Diagrams of what to measure</a></p></details>`;
  $('#bin details').ontoggle = e => binOpen = e.target.open;
}
const read = e => e.type === 'checkbox' ? e.checked : e.type === 'number' || e.dataset.key === 'nozzle' ? (e.value === '' ? undefined : +e.value) : e.value;
$('#inspector').onchange = e => change('update_item', {item:sel, [e.target.dataset.key]:read(e.target)});
$('#bin').onchange = e => { const k = e.target.dataset.key, v = read(e.target); e.target.blur();
  if (k === 'printer' || k.startsWith('bed')) return change('update_project', v && k === 'printer' ? {printer:v} : {bed:P.bed.map((old, n) => k === 'bed' + n && v ? v : old)});
  change('update_project', k === 'width' || k === 'depth' ? {width:+$('#bin [data-key=width]').value, depth:+$('#bin [data-key=depth]').value} : {[k]:v}); };
$('#inspector').onclick = e => { const a = e.target.dataset.act; if (a === 'remove') change('remove_item', {item:sel}); if (a === 'retrace') { photoId = P.items.find(i => i.id === sel).photo; tab = 'photo'; mode = 'box'; draw(); ask(null, sel); } };

// --- layout: plan above, side view below, at one scale ---
const at = (svg, e) => { const m = svg.getScreenCTM().inverse(); return [e.clientX * m.a + m.e, e.clientY * m.d + m.f]; };
const pose = (c, i) => `translate(${i.x} ${i.y}) rotate(${i.angle - c.base.angle}) translate(${-c.base.x} ${-c.base.y})`;
function plan() {
  const s = $('#plan'), t = P.tub, {width:w, depth:d} = t, f = look(), H = P.height; s.replaceChildren();
  const tops = P.items.map(i => H - i.depth + (i.thickness || 0)), high = Math.max(t.height, H, ...tops), px = Math.min((s.clientWidth - 110) / w, (s.clientHeight - 90) / (d + high)), u = 1 / px, gap = 44 * u, base = d / 2 + gap + high;
  s.setAttribute('viewBox', `${-w / 2 - 55 * u} ${-d / 2 - 8 * u} ${w + 110 * u} ${d + high + 90 * u}`);
  const text = (x, y, str, attrs = {}, to = s) => { const e = el('text', {x, y, style:`font-size:${15 * u}px`, ...attrs}, to); e.textContent = str; return e; };
  const g = el('g', {transform:'scale(1,-1)'}, s);
  el('path', {d:path(P.top), fill:f.field}, g);
  el('path', {d:path(P.floor), fill:'none', stroke:f.on, 'stroke-width':u, opacity:.55}, g);
  el('g', {fill:RED}, g).innerHTML = holderRects(P.holders);
  el('path', {d:path(P.rim), fill:'none', stroke:INK, 'stroke-width':u}, g);
  const step = Math.max(w, d) > 250 ? 100 : 20;
  for (let v = -step * Math.floor(w / 2 / step); v <= w / 2; v += step) { el('path', {d:`M${v} ${d / 2 + 3 * u}v${5 * u}`, stroke:INK, 'stroke-width':u}, s); text(v, d / 2 + 22 * u, mm(v), {'text-anchor':'middle'}); }
  for (let v = -step * Math.floor(d / 2 / step); v <= d / 2; v += step) { el('path', {d:`M${-w / 2 - 3 * u} ${-v}h${-5 * u}`, stroke:INK, 'stroke-width':u}, s); text(-w / 2 - 12 * u, -v + 5 * u, mm(v), {'text-anchor':'end'}); }
  // Notches and air holes go through to the floor; the dashed line is the undercut that a fingertip hooks under.
  el('g', {}, g).innerHTML = `<clipPath id="inside"><path d="${path(P.rim)}"/></clipPath>`;
  const openings = to => { const o = el('g', {'clip-path':'url(#inside)', 'pointer-events':'none'}, to); for (const r of P.openings) el('path', {d:path(r), fill:PAPER, stroke:INK, 'stroke-width':1.5 * u}, o); for (const r of P.undercuts) el('path', {d:path(r), fill:'none', stroke:INK, 'stroke-width':1.2 * u, 'stroke-dasharray':`${4 * u} ${3 * u}`}, o); };
  const bad = new Set(P.issues.filter(i => i.level === 'error').map(i => i.item)), line = f.cut === INK ? f.field : INK;
  const names = [];
  for (const c of P.cuts) {
    const i = P.items.find(i => i.id === c.item), on = i.id === sel, node = el('g', {class:'pocket', 'data-item':i.id, tabindex:0, role:'button', 'aria-label':i.name}, g), fault = bad.has(i.id);
    const body = el('g', {transform:pose(c, i)}, node);
    el('path', {d:path(c.shape), fill:fault ? RED : f.cut, stroke:on ? '#fffdf5' : 'none', 'stroke-width':3 * u, 'paint-order':'stroke'}, body);
    for (const r of c.contours) el('path', {d:path(r), fill:'none', stroke:fault ? '#fffdf5' : line, 'stroke-width':1.3 * u}, body);
    names.push(() => text(i.x, -i.y + 5 * u, i.name, {transform:'scale(1,-1)', 'text-anchor':'middle', 'pointer-events':'none', style:`font-size:${16 * u}px; fill:${f.cut === INK || fault ? '#fffdf5' : INK}; stroke:${fault ? RED : f.cut}; stroke-width:${5 * u}px; paint-order:stroke; stroke-linejoin:round`}, over));
    if (fault) el('g', {transform:`translate(${i.x} ${i.y + size(i)[1] / 2 + 34 * u}) scale(${.5 * u} ${-.5 * u})`, 'pointer-events':'none'}, node).innerHTML = burst('CLUNK!', PAPER, RED);
    if (on) { const a = i.angle * Math.PI / 180, r = size(i)[0] / 2 + 13 * u; el('circle', {cx:i.x + r * Math.cos(a), cy:i.y + r * Math.sin(a), r:7 * u, fill:'#fffdf5', stroke:INK, 'stroke-width':2 * u, 'data-turn':i.id, style:'cursor:grab'}, g); }
  }
  openings(g);
  const [xs, ys] = P.seams, seam = xs.map(x => `M${x} ${-d / 2}V${d / 2}`).join('') + ys.map(y => `M${-w / 2} ${y}H${w / 2}`).join('');
  el('path', {d:seam, fill:'none', stroke:f.on, 'stroke-width':2.5 * u, 'clip-path':'url(#inside)', 'pointer-events':'none'}, g);
  const over = el('g', {'pointer-events':'none'}, g); names.forEach(draw => draw());
  // Side view, looking from the front: the insert, its pockets, and each object standing in its pocket.
  const v = el('g', {transform:`translate(0 ${base}) scale(1 -1)`}, s);
  v.innerHTML = sideView(t, P.holders, H, f.field, `fill="none" stroke="${INK}" stroke-width="${u}"`, P.fit, '<g></g>'); const inside = v.querySelector('g:not([clip-path])');
  for (const c of [...P.cuts].sort((a, b) => b.base.y - a.base.y)) {
    const i = P.items.find(i => i.id === c.item), xs = c.pocket.flat().map(p => p[0] + i.x - c.base.x), x0 = Math.min(...xs), x1 = Math.max(...xs), z = H - i.depth;
    el('rect', {x:x0, y:z, width:x1 - x0, height:i.depth, fill:bad.has(i.id) ? RED : f.cut}, inside);
    if (i.thickness) el('rect', {x:x0 + i.clearance, y:z, width:x1 - x0 - 2 * i.clearance, height:i.thickness, fill:'#d8d7cb', stroke:INK, 'stroke-width':u}, inside);
  }
  text(w / 2 + 7 * u, base - t.height + 5 * u, mm(t.height)); text(-w / 2 - 12 * u, base - H + 5 * u, mm(H), {'text-anchor':'end'}); text(0, base + 20 * u, `${mm(w)} × ${mm(d)}`, {'text-anchor':'middle'});
}
new ResizeObserver(() => { if (P?.cuts && tab === 'plan' && !$('#work').hidden && !dragging) plan(); }).observe($('#stage'));
$('#plan').onpointerdown = e => {
  const turn = e.target.dataset.turn, id = turn || e.target.closest('[data-item]')?.dataset.item; const was = sel; sel = id || null; if (was !== sel) draw(); if (!id) return;
  $('#plan').setPointerCapture(e.pointerId); const i = P.items.find(i => i.id === id); dragging = {i, turn, from:at($('#plan'), e), x:i.x, y:i.y};
};
$('#plan').onpointermove = e => { if (!dragging) return; const {i, turn, from, x, y} = dragging, p = at($('#plan'), e), snap = (v, s) => e.altKey ? v : Math.round(v / s) * s; dragging.moved = true;
  if (turn) i.angle = snap(Math.atan2(-p[1] - i.y, p[0] - i.x) * 180 / Math.PI, 5); else { i.x = snap(x + p[0] - from[0], .5); i.y = snap(y - p[1] + from[1], .5); } plan(); };
$('#plan').onpointerup = () => { const d = dragging; dragging = null; if (d?.moved) change('update_item', {item:d.i.id, x:d.i.x, y:d.i.y, angle:d.i.angle}); };
let nudge; onkeydown = e => { const m = {ArrowLeft:[-.5, 0], ArrowRight:[.5, 0], ArrowUp:[0, .5], ArrowDown:[0, -.5]}[e.key]; if (!m || !P || !sel || tab !== 'plan' || /INPUT|SELECT/.test(e.target.tagName)) return; e.preventDefault();
  const i = P.items.find(i => i.id === sel); i.x += m[0]; i.y += m[1]; clearTimeout(nudge); nudge = setTimeout(() => change('update_item', {item:i.id, x:i.x, y:i.y}), 250); plan(); };

// --- photo ---
const TRACE = '#00734f', MARK = '#1546b0';
let pts = {yes:[], no:[]}, corners;
function photo() {
  const s = $('#photo'), ph = P.photos.find(p => p.id === photoId); s.replaceChildren(); if (!ph.calibration) mode = 'corners';
  if (mode === 'corners') {
    const [w, h] = ph.size, r = Math.max(w, h) / 90; corners ??= (ph.corners || [[.2, .2], [.8, .2], [.8, .8], [.2, .8]].map(([x, y]) => [x * w, y * h])).map(c => [...c]);
    s.setAttribute('viewBox', `0 0 ${w} ${h}`); el('image', {href:`files/${P.id}/${ph.id}.jpg`, width:w, height:h}, s);
    el('path', {d:path([corners]), fill:'none', stroke:MARK, 'stroke-width':r / 5}, s);
    corners.forEach((c, n) => el('circle', {cx:c[0], cy:c[1], r, fill:MARK + '33', stroke:MARK, 'stroke-width':r / 5, 'data-corner':n, style:'cursor:move'}, s));
    tools([['Use these corners', async () => { mode = 'box'; const c = corners; corners = null; await change('calibrate_photo', {photo_id:ph.id, paper:$('#paper').value === 'none' ? 'letter' : $('#paper').value, corners:c}, 'Flattening the photo…'); }], ['Cancel', () => { mode = 'box'; corners = null; if (ph.calibration) draw(); }]]);
    return;
  }
  const [w, h] = ph.sheet, m = 20; s.setAttribute('viewBox', `${-m} ${-m} ${w + 2 * m} ${h + 2 * m}`);
  el('image', {href:`files/${P.id}/${ph.id}-flat.jpg?r=${encodeURIComponent(JSON.stringify(ph.corners || 0))}`, x:-m, y:-m, width:w + 2 * m, height:h + 2 * m}, s);
  el('rect', {width:w, height:h, fill:'none', stroke:MARK, 'stroke-width':.4}, s);
  for (const i of P.items) if (i.photo === ph.id) el('path', {d:path([i.seen]), fill:i.id === sel ? TRACE + '33' : 'transparent', stroke:TRACE, 'stroke-width':i.id === sel ? 1.1 : .7, 'data-item':i.id, style:'cursor:pointer'}, s);
  for (const [k, c] of [['yes', TRACE], ['no', RED]]) for (const p of pts[k]) el('circle', {cx:p[0], cy:p[1], r:1.6, fill:c, stroke:'#fff', 'stroke-width':.4}, s);
  tools([['Trace everything', () => ask(null)], ['Fix paper corners', () => { mode = 'corners'; corners = null; draw(); }],
    ...(P.items.find(i => i.id === sel)?.photo === ph.id ? [['Add missed part', () => { mode = 'yes'; draw(); }, mode === 'yes'], ['Exclude part', () => { mode = 'no'; draw(); }, mode === 'no']] : [])]);
}
function tools(list) { $('#tools').replaceChildren(...list.map(([name, fn, on]) => { const b = document.createElement('button'); b.textContent = name; b.onclick = fn; if (on !== undefined) b.setAttribute('aria-pressed', on); return b; })); }
$('#photo').onpointerdown = e => { const p = at($('#photo'), e), n = e.target.dataset.corner; $('#photo').setPointerCapture(e.pointerId);
  if (n !== undefined) dragging = {corner:+n}; else if (mode === 'box') dragging = {box:p, item:e.target.dataset.item, rect:el('rect', {fill:MARK + '1a', stroke:MARK, 'stroke-width':.5, 'stroke-dasharray':'2 1'}, $('#photo'))};
  else if (mode === 'yes' || mode === 'no') { pts[mode].push(p); draw(); clearTimeout(nudge); nudge = setTimeout(refine, 700); } };
$('#photo').onpointermove = e => { if (!dragging) return; const p = at($('#photo'), e); if (dragging.corner !== undefined) { corners[dragging.corner] = p; photo(); } else if (dragging.box) { const b = dragging.box; dragging.to = p; for (const [k, v] of Object.entries({x:Math.min(b[0], p[0]), y:Math.min(b[1], p[1]), width:Math.abs(p[0] - b[0]), height:Math.abs(p[1] - b[1])})) dragging.rect.setAttribute(k, v); } };
$('#photo').onpointerup = () => { const d = dragging; dragging = null; if (!d?.box) return; d.rect.remove(); const b = d.to && [Math.min(d.box[0], d.to[0]), Math.min(d.box[1], d.to[1]), Math.max(d.box[0], d.to[0]), Math.max(d.box[1], d.to[1])];
  if (b && b[2] - b[0] > 3 && b[3] - b[1] > 3) ask(b); else { sel = d.item || null; pts = {yes:[], no:[]}; draw(); } };
const refine = () => { const i = P.items.find(i => i.id === sel); change('trace', {photo_id:photoId, replace:sel, thickness:i.thickness, profile:i.profile, foreground:pts.yes, background:pts.no, ...i.measured}, 'Tracing…'); };

async function ask(box, replace) {
  const i = P.items.find(i => i.id === replace), none = P.photos.find(p => p.id === photoId).calibration?.paper === 'none', v = await form(replace ? 'Trace again' : box ? 'Trace this object' : 'Trace everything on the paper', [
    ['name', 'Name', 'text', i?.name ?? ''], ['thickness', 'Thickness, mm', 'number', i?.thickness ?? '', true], ['profile', 'Cross-section', {flat:'Flat sides', round:'Round, lying down'}, i?.profile], ...(box || replace || none ? [['length', 'Length, mm', 'number', i?.measured?.length ?? '', none], ['width', 'Width, mm', 'number', i?.measured?.width ?? '']] : [])],
    'Thickness is the height of the object above the paper. It corrects the traced size, because tall objects look larger in a photo. ' + (none ? 'Without paper in the photo, the length sets the scale.' : box || replace ? 'Length and width are optional. Caliper readings entered here replace the sizes from the photo.' : 'The thickness applies to every object found.'), 'Trace');
  if (!v) return; pts = {yes:[], no:[]}; if (!v.name) delete v.name;
  const r = await change('trace', {photo_id:photoId, ...v, ...(box && {box}), ...(replace && {replace})}, 'Tracing… The first trace also downloads the 180 MB outline model.'); if (r) { sel = r.traced[0].id; draw(); }
}

// --- 3D: the insert in its bin while the bin still has its catalog dimensions ---
let model;
async function solid() {
  const key = P.id + P.rev, b = binOf(), f = look(), t = P.tub, box = $('#solid'); if (model?.key === key) return model.fig.view.redraw();
  const asBuilt = Object.keys(b.tub).every(k => JSON.stringify(b.tub[k]) === JSON.stringify(t[k])), insert = insertPart(`files/${P.id}/insert.stl?rev=${P.rev}`, f), parts = asBuilt ? [...partsOf(b, f), insert] : [insert];
  if (model?.for === P.id) { model.key = key; return model.fig.show(parts); }
  model?.fig.dispose(); const rise = P.height, k = Math.min(box.clientWidth / (t.width + t.depth) * 1.1, box.clientHeight / ((t.width + t.depth) * .42 + (t.height + rise) * .85));
  model = {key, for:P.id, fig:new Figure(box, {view:new View(), parts, size:[t.width, t.depth, t.height], k, rise, labels:false, wheel:true})}; model.fig.lift = rise * 1.15;
}

// --- commands ---
function form(title, fields, note, action) {
  const d = $('#dialog'); d.firstElementChild.innerHTML = `<h2>${title}</h2>` + fields.map(([k, l, t, v, req]) => `<label>${l}${typeof t === 'object' ? `<select name="${k}">${Object.entries(t).map(([o, n]) => `<option value="${o}" ${o === v ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>` : `<input name="${k}" type="${t}" step="any" min="0" value="${esc(v ?? '')}" ${req ? 'required' : ''}>`}</label>`).join('') + `<p class="note">${note}</p><div class="row"><button class="main" value="ok">${action}</button><button value="no" formnovalidate>Cancel</button></div>`;
  d.returnValue = ''; d.showModal();
  return new Promise(done => d.onclose = () => { if (d.returnValue !== 'ok') return done(null); const v = {}; for (const [k,, t] of fields) { const x = d.querySelector(`[name=${k}]`).value; if (t !== 'number') v[k] = x; else if (x !== '') v[k] = +x; } done(v); });
}
async function create(bin) { const v = await form('New insert', [['name', 'Name', 'text', '', true], ['bin', 'Goes in', Object.fromEntries(C.bins.map(b => [b.id, b.name])), bin]], 'Dimensions are most reliable for the low-profile bins. For other containers, print the fit gauge before the insert.', 'Create'); if (v) location.hash = (await op('create_project', v)).id; }
$('#new').onclick = () => create();
$('#projects').onchange = e => location.hash = e.target.value || '/catalog';
$('#upload').onclick = () => $('#file').click();
$('#file').onchange = e => { const f = e.target.files[0]; if (!f) return; const r = new FileReader(); r.onload = async () => { const res = await change('add_photo', {data_url:r.result, paper:$('#paper').value}, 'Finding the paper…'); if (res) { photoId = res.photo; tab = 'photo'; mode = 'box'; draw(); toast(res.note); } }; r.readAsDataURL(f); e.target.value = ''; };
$('#shape').onclick = async () => { const v = await form('Add by size', [['name', 'Name', 'text', '', true], ['shape', 'Shape', {rectangle:'Rectangle', circle:'Circle', hexagon:'Hexagon'}], ['length', 'Length or diameter, mm', 'number', '', true], ['width', 'Width, mm', 'number', ''], ['thickness', 'Object thickness, mm', 'number', ''], ['depth', 'Pocket depth, mm', 'number', '']], 'Without a depth, the pocket is as deep as the object is thick. For an open compartment, give only the depth.', 'Add'); if (v) { const r = await change('add_shape', v); if (r) { sel = r.added; tab = 'plan'; draw(); } } };
$('#arrange').onclick = () => change('arrange');
const save = async (part, format) => { const r = await op('export', {project:P.id, part, format}, 'Building…'); const a = document.createElement('a'); a.href = `files/${P.id}/${r.path.split(/[\\/]/).at(-1)}`; a.download = ''; a.click(); toast(`${r.parts.length > 1 ? `${r.parts.length} parts, the largest ` : ''}${r.parts.map(p => p.size).sort((a, b) => b[0] * b[1] - a[0] * a[1])[0].join(' × ')} mm. ${r.volume_cm3} cm³ in all, for a ${r.nozzle} mm nozzle. Also saved to ${r.path}`); };
$('#gauge').onclick = () => save('gauge', '3mf'); $('#stl').onclick = () => save('insert', 'stl'); $('#mf').onclick = () => save('insert', '3mf');
document.querySelector('.tabs').onclick = e => { if (e.target.dataset.tab) { tab = e.target.dataset.tab; draw(); } };
$('#left').addEventListener('click', e => { const b = e.target.closest('[data-photo],[data-item]'); if (!b) return; if (b.dataset.photo) { photoId = b.dataset.photo; tab = 'photo'; mode = 'box'; corners = null; } else { sel = b.dataset.item; pts = {yes:[], no:[]}; } draw(); });

C = await fetch('catalog.json').then(r => r.json()); addEventListener('hashchange', route); await route();
