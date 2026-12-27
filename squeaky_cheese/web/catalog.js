// The reference catalog: every container to scale, and one page for each.
import {$, esc, path, mm, FAMILIES, RED, INK, holderRects, sideView, burst} from './lib.js';
import {View, Figure, PRESETS, partsOf, tween} from './scene.js';

const CONFIDENCE = {'cross-checked':'The main dimensions come from three published designs, which agree within about 2 mm.', tried:'Printed rings fit, and the height was measured in a real bin. The bevel at the floor and the lid are assumed to match those of the low-profile bins.', 'photo-measured':'Milwaukee publishes the width, depth and height. The positions of the separator holders were measured on photos and may be off by about 3 mm.', estimated:'Some dimensions are assumed to equal those of a similar container.', published:'Milwaukee publishes the width, depth and height, rounded to 0.1 in.'};

// Plan above, side view below, both at k pixels per mm. Coloured: what an insert can occupy at the floor. Red: holders.
function drawing(b, k, ticks) {
  const t = b.tub, W = t.width * k, D = t.depth * k, H = t.height * k, f = FAMILIES[b.family], pad = ticks ? 46 : 0, gap = ticks ? 48 : 12;
  const line = `fill="none" stroke="${INK}" stroke-width="1" vector-effect="non-scaling-stroke"`, X = pad + W / 2, side = pad ? 22 : 0, Z = side + D + gap + H;
  const front = t.ribs.filter(r => r.wall === 'front'), left = t.ribs.filter(r => r.wall === 'left' && r.kind !== 'housing');
  const marks = !ticks ? '' : [...new Set(front.map(r => r.at))].map(v => `<path d="M${X + v * k} ${side + D + 3}v6" ${line}/><text x="${X + v * k}" y="${side + D + 23}" text-anchor="middle">${mm(v)}</text>`).join('') +
    [...new Set(left.map(r => r.at))].map(v => `<path d="M${pad - 9} ${side + D / 2 - v * k}h6" ${line}/><text x="${pad - 13}" y="${side + D / 2 - v * k + 5}" text-anchor="end">${mm(v)}</text>`).join('');
  return `<svg width="${W + pad + 48}" height="${Z + 24}" role="img" aria-label="${esc(b.name)}, plan and side view">
    <g transform="translate(${X} ${side + D / 2}) scale(${k} ${-k})"><path d="${path(b.floor)}" fill="${f.field}"/><g fill="${RED}">${holderRects(b.holders)}</g><path d="${path(b.rim)}" ${line}/></g>
    <g transform="translate(${X} ${Z}) scale(${k} ${-k})">${sideView(t, b.holders, t.insert_height, f.field, line)}</g>
    <text x="${pad + W + 7}" y="${side + D / 2 + 5}">${mm(t.depth)}</text><text x="${pad + W + 7}" y="${Z - H / 2 + 5}">${mm(t.height)}</text><text x="${X}" y="${Z + 19}" text-anchor="middle">${mm(t.width)}</text>${marks}</svg>`;
}

// What the tool does, in three pictures. The third is the real model: click it to drop the insert again.
const STRIP = (() => {
  const dots = (id, colour, r, gap) => `<pattern id="${id}" width="${gap}" height="${gap}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><circle cx="${gap / 2}" cy="${gap / 2}" r="${r}" fill="${colour}"/></pattern>`, ink = `stroke="${INK}" stroke-width="4" stroke-linejoin="round"`;
  const level = `<rect x="-80" y="-14" width="160" height="28" rx="5" fill="#f7b500" ${ink}/><rect x="-80" y="3" width="160" height="11" rx="4" fill="url(#shade)"/><rect x="-22" y="-14" width="44" height="28" fill="#b9e3c6" ${ink}/><ellipse cx="3" cy="-3" rx="9" ry="5" fill="#fffdf5" stroke="${INK}" stroke-width="2.500"/><path d="M-9 -14v28M14 -14v28" stroke="${INK}" stroke-width="2"/>`;
  const socket = r => `<circle r="${r}" fill="#fffdf5" ${ink}/><circle r="${r}" fill="url(#steel)"/><circle r="${r * .62}" fill="${INK}"/><path d="M${[0, 1, 2, 3, 4, 5].map(n => `${r * .42 * Math.cos(n * Math.PI / 3)} ${r * .42 * Math.sin(n * Math.PI / 3)}`).join('L')}Z" fill="#fffdf5"/>`;
  const things = `<g transform="translate(200 215) rotate(-38)">${level}</g><g transform="translate(138 150)">${socket(22)}</g><g transform="translate(264 286)">${socket(18)}</g>`, view = 'viewBox="0 0 400 430" preserveAspectRatio="xMidYMid slice"';
  const photo = `<svg ${view} role="img" aria-label="A line level and two sockets on a sheet of paper"><defs>${dots('table', '#1546b0', 3.6, 11)}${dots('shade', INK, 1.300, 4.500)}${dots('steel', '#1546b0', 1.500, 5)}</defs><rect x="-300" y="-300" width="1000" height="1100" fill="#8fb0ea"/><rect x="-300" y="-300" width="1000" height="1100" fill="url(#table)"/>
    <g transform="rotate(5 200 220)"><path d="M84 88h252v290H84z" fill="${INK}"/><path d="M74 78h252v290H74z" fill="#fffdf5" ${ink}/></g>${things}<path d="M34 118V88h30M336 88h30v30M366 352v30h-30M64 382H34v-30" fill="none" stroke="#fffdf5" stroke-width="6"/></svg>`;
  const T = (x, y, t, a = 'middle') => `<text x="${x}" y="${y}" text-anchor="${a}" style="font-size:22px">${t}</text>`;
  const trace = `<svg ${view} role="img" aria-label="The same objects as outlines with their sizes"><g transform="translate(200 232) scale(1.32) translate(-200 -218)" fill="${INK}"><g transform="translate(200 215) rotate(-38)"><rect x="-80" y="-14" width="160" height="28" rx="5"/><path d="M-86 -30V-50M86 -30V-50M-86 -40H86" stroke="${INK}" stroke-width="2"/><text y="-50" text-anchor="middle" style="font-size:24px">80 mm</text></g><circle cx="138" cy="150" r="22"/><circle cx="264" cy="286" r="18"/>${T(108, 157, '20', 'end')}${T(290, 293, '17', 'start')}</g></svg>`;
  return `<div class="strip"><div class="panel">${photo}<div class="caption">Photograph your tools on paper</div></div><div class="panel" style="--tone:var(--yellow);--to:0deg">${trace}<div class="caption">Trace them at true size</div></div>
    <div class="panel" style="--to:135deg"><div class="figure" id="hero" data-fill></div><svg class="burst" viewBox="-115 -85 230 170">${burst('CLICK!', '#f7b500', INK)}</svg><div class="caption">Print the insert</div></div></div>`;
})();

// A cube for each view: the black face is the one that turns to the reader. No black face means a corner view.
const FACE = {round:'', above:'M16 4L27 10L16 16L5 10Z', front:'M5 10L16 16V28L5 22Z'};
const turn = new View(), presets = `<span class="views">${Object.entries({round:'Corner view', above:'Top view', front:'Front view'}).map(([v, name]) => `<button class="icon" data-view="${v}" aria-label="${name}" title="${name}"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="${FACE[v]}" fill="currentColor"/><path d="M16 4L27 10V22L16 28L5 22V10ZM5 10L16 16L27 10M16 16V28"/></svg></button>`).join('')}</span>`;
const onPreset = (box, view) => box.querySelectorAll('[data-view]').forEach(b => b.onclick = () => view.go(b.dataset.view));
let figures = [];
const clear = () => { for (const f of figures) f.dispose(); figures = []; };

function hero(b) {
  const box = $('#hero'), f = FAMILIES[b.family], t = b.tub, rise = 62, pop = $('.strip .burst'); if (!box.clientWidth) return;
  const fit = () => Math.min(box.clientWidth / 150, box.clientHeight / 168), fig = new Figure(box, {view:new View({az:.5, el:.6}), parts:partsOf(b, f, 'catalog/example.stl'), size:[t.width, t.depth, t.height], k:fit(), rise, labels:false}); figures.push(fig);
  const drop = () => { pop.classList.remove('on'); tween(1000, s => { fig.lift = rise * (1 - s) ** 1.2; fig.view.redraw(); if (s === 1) pop.classList.add('on'); }, id => fig.move = id, fig.move); };
  fig.lift = rise; fig.ready.then(() => new IntersectionObserver((e, o) => { if (e.at(-1).isIntersecting) { o.disconnect(); setTimeout(drop, 600); } }, {threshold:.5}).observe(box)); fig.canvas.addEventListener('click', () => { if (!fig.dragged) drop(); }); new ResizeObserver(() => { fig.k = fit(); fig.view.redraw(); }).observe(box);
}

export function showCatalog(C, projects, local) {
  clear(); const {az, el} = PRESETS.round;
  $('#catalog').innerHTML = `<div class="opening"><h1>3D-printed tool inserts for Packout</h1><p>Squeaky Cheese designs inserts for Milwaukee Packout bins and drawers from a photo of your tools. The catalog below shows ${C.bins.length} interiors, with dimensions and CAD files.
    ${local ? (projects.length ? `<br><span class="note">Your inserts: ${projects.map(p => `<a href="#${esc(p.id)}">${esc(p.name)}</a>`).join(', ')}</span>` : '') : '<br><span class="note">To design an insert, <a href="https://github.com/pedapudi/squeaky-cheese#run-it">install Squeaky Cheese</a> on your computer.</span>'}</p></div>${STRIP}
    <div class="controls"><h2>${C.bins.length} interiors</h2>${presets}</div>` +
    Object.entries(FAMILIES).map(([name, f]) => { const n = f.scale > 1 ? 100 : 200, plate = b => { const t = b.tub, k = f.scale, wide = (t.width * Math.cos(az) + t.depth * Math.sin(az)) * k + 50;
      return `<a class="plate" href="#/bin/${b.id}" draggable="false"><div class="figure${wide > 310 ? ' wide' : ''}" data-bin="${b.id}" style="width:${wide}px;height:${((t.width * Math.sin(az) + t.depth * Math.cos(az)) * Math.sin(el) + t.height * Math.cos(el)) * k + 34}px"></div><span><b>${esc(b.name)}</b><br><small>${b.skus.join(', ')}</small></span></a>`; };
      const bins = C.bins.filter(b => b.family === name), groups = f.byHeight ? [...new Set(bins.map(b => b.tub.height))].sort((a, b) => a - b).map(h => [h, bins.filter(b => b.tub.height === h)]) : [[0, bins]];
      return `<section class="family panel" style="--field:${f.field};--on:${f.on};--tone:${f.field}"><div><h2>${name}</h2><p class="note">${f.note}</p><div class="bar" style="width:${n * f.scale}px"></div><span class="note">${n} mm</span>${f.byHeight ? `<div class="heights">${groups.map(([h]) => `<span>${mm(h)}<i style="height:${h * f.scale}px"></i></span>`).join('')}</div><span class="note">Drawer heights in mm, same scale</span>` : ''}</div><div class="plates">${groups.map(([h, of]) => f.byHeight ? `<div class="height"><h3>${mm(h)} mm high</h3><div>${of.map(plate).join('')}</div></div>` : of.map(plate).join('')).join('')}</div></section>`; }).join('') +
    `<p class="note">Dimensions are interior sizes in millimetres, and each group is drawn to one scale. They come from published sizes, photos and other designers\u2019 models, so print the fit gauge (a low test ring) before a full insert. Squeaky Cheese is not affiliated with Milwaukee Tool.</p>`;
  onPreset($('.controls'), turn); hero(C.bins[0]);
  for (const box of document.querySelectorAll('[data-bin]')) { const b = C.bins.find(b => b.id === box.dataset.bin), f = FAMILIES[b.family], t = b.tub; figures.push(new Figure(box, {view:turn, parts:partsOf(b, f), size:[t.width, t.depth, t.height], k:f.scale})); }
}

// One holder, enlarged: seen from the middle of the container, and from the side against its leaning wall.
function holder(r, t, all) {
  const k = Math.min(210 / t.height, 5), w = r.width * k, H = t.height * k, z = v => H - v * k, deep = Math.max(r.reach, r.foot_reach || 0, t.bevel_run) * k;
  const bottom = {pair:0, ladder:43, ledge:r.top - 8, housing:0}[r.kind], fin = r.kind === 'ledge' || r.kind === 'housing' ? w : w / 3, X = w + 60, wall = v => X + (t.bevel_rise ? t.bevel_run * Math.max(0, 1 - v / t.bevel_rise) : 0) * k;
  const side = `M${wall(r.top)} ${z(r.top)}H${X + r.reach * k}V${r.foot_top ? z(r.foot_top) + `H${X + r.foot_reach * k}V${z(0)}` : z(bottom)}H${wall(bottom)}${t.bevel_rise > bottom && t.bevel_rise < r.top ? `L${X} ${z(t.bevel_rise)}` : ''}Z`;
  const name = {pair:'Separator holder', ladder:'Toothed holder', ledge:'Tray ledge', housing:'Slide housing'}[r.kind], walls = new Intl.ListFormat('en-GB').format(new Set(all.map(a => a.wall)));
  return `<figure style="margin:0"><svg width="${X + deep + 110}" height="${H + 46}"><path d="M0 ${H}H${w}" stroke="${INK}"/><g fill="${RED}"><rect y="${z(r.top)}" width="${fin}" height="${(r.top - bottom) * k}"/><rect x="${w - fin}" y="${z(r.top)}" width="${fin}" height="${(r.top - bottom) * k}"/><path d="${side}"/></g>
    <path d="M${X} 0V${z(t.bevel_rise)}L${wall(0)} ${H}H${X + deep + 16}" fill="none" stroke="${INK}"/>
    <text x="0" y="${H + 19}">${mm(r.width)} wide</text><text x="${X + r.reach * k + 7}" y="${z(r.top) + 12}">${mm(r.top)} high, projects ${mm(r.reach)}</text>
    ${r.foot_top ? `<text x="${X + r.foot_reach * k + 7}" y="${z(r.foot_top) + 5}">${mm(r.foot_top)} high, projects ${mm(r.foot_reach)}</text>` : ''}</svg><figcaption>${name}, ${all.length} per container<br><small>On the ${walls} walls</small></figcaption></figure>`;
}

// Each source's reading as a dot, at its distance from the value used. Every row has the same scale.
function strip(e) {
  const R = 8, k = 9, X = R * k + 34, dots = {};
  for (const r of e.readings) { const d = +(r.value - e.use).toFixed(1); (dots[d] ??= []).push(r); }
  return `<svg width="${2 * X}" height="26"><path d="M34 13H${2 * X - 34}" stroke="#cfcec4"/><path d="M${X} 3V23" stroke="${INK}" stroke-width="2"/>${Object.keys(dots).map(Number).map(d => Math.abs(d) <= R
    ? `<circle cx="${X + d * k}" cy="13" r="4.5" fill="${INK}"><title>${esc(dots[d].map(r => r.from + ': ' + r.value).join('; '))}</title></circle>`
    : `<text x="${d > 0 ? 2 * X - 30 : 30}" y="18" text-anchor="${d > 0 ? 'start' : 'end'}">${d > 0 ? '+' : ''}${mm(d)}</text>`).join('')}</svg>`;
}

export function showBin(C, id, start) {
  clear(); const b = C.bins.find(b => b.id === id), t = b.tub, box = $('#detail'), f = FAMILIES[b.family], k = Math.min(Math.min(370, box.clientWidth - 150) / t.width, 330 / t.depth, 4);
  const link = n => { const s = C.sources.find(s => n.startsWith(s.name)); return s ? `<a href="${s.url}" target="_blank" rel="noopener">${esc(n)}</a>` : esc(n); };
  const kinds = {}; for (const r of t.ribs) (kinds[[r.kind, r.width, r.reach, r.top]] ??= []).push(r);
  box.innerHTML = `<div class="top"><div><h1>${esc(b.name)}</h1><p>${b.skus.join(', ')}. ${CONFIDENCE[b.confidence]} ${esc(b.holders_note)}</p></div>
    <div class="row"><a href="catalog/${id}/${id}.step" download>STEP file</a><a href="catalog/${id}/${id}.sc" download>SolidCraft file</a><a href="catalog/${id}/block.stl" download="${id}-blank-insert.stl">Blank insert, STL</a>${start ? '<button class="main" id="start">Design an insert</button>' : ''}</div></div>
    <div class="spread" style="--field:${f.field};--tone:${f.field}"><div class="panel stage3"><div class="row">${presets}</div><div class="figure" data-fill id="model"></div><div class="lower"><label for="lower" style="display:block;margin:0">Lower an insert</label><input type="range" id="lower" min="0" max="100" value="0"></div></div>
    <div class="panel"><h3>Plan and side view</h3><p class="note">Colour shows the space for an insert: at floor level in the plan, and up to the insert height in the side view.</p>${drawing(b, k, true)}</div>
    ${t.ribs.length ? `<div class="panel wide" style="--tone:var(--red);--to:270deg"><h3>Separator holders${t.ribs.some(r => r.kind === 'ledge') ? ' and tray ledges' : t.ribs.some(r => r.kind === 'housing') ? ' and slide housings' : ''}</h3><div class="holders">${Object.values(kinds).map(all => holder(all[0], t, all)).join('')}</div></div>` : ''}</div>
    <div style="margin-top:48px"><h3>Sources</h3><p class="note">The bar marks the value used in the model. Each dot is a source, placed by how far its value differs. The line covers 8 mm in each direction.</p>
    <table><tr><th>Dimension<th style="text-align:right">Used, mm<th>Difference<th>Source values</tr>${b.evidence.map(e => `<tr><td>${esc(e.what)}<td class="n">${mm(e.use)}<td>${strip(e)}<td><p>${e.readings.map(r => `${link(r.from)}: ${r.min ? 'at least ' : ''}${mm(r.value)}`).join(', ')}</p><p class="note">${esc(e.note)}</p></tr>`).join('')}</table></div>`;
  if (start) $('#start').onclick = () => start(id); box.scrollTop = 0; scrollTo(0, 0);
  const stage = $('#model'), rise = t.height * 1.05, view = new View({az:.55, el:.68}), fit = () => Math.min((stage.clientWidth - 130) / (t.width * .85 + t.depth * .53), (stage.clientHeight - 90) / ((t.width * .53 + t.depth * .85) * .63 + (t.height + rise) * .78));
  const fig = new Figure(stage, {view, parts:partsOf(b, f, `catalog/${id}/block.stl`), size:[t.width, t.depth, t.height], k:fit(), rise:rise + t.insert_height * .4}); figures.push(fig); fig.lift = rise; onPreset(box, view);
  $('#lower').oninput = e => { fig.lift = rise * (1 - e.target.value / 100); view.redraw(); }; new ResizeObserver(() => { fig.k = fit(); view.redraw(); }).observe(stage);
}
