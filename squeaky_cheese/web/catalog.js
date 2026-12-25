// The reference catalog: every container to scale, and one page for each.
import {$, esc, path, mm, FAMILIES, RED, INK, holderRects, sideView, viewer} from './lib.js';

const CONFIDENCE = {'cross-checked':'Cross-checked: independent models agree.', 'photo-measured':'Holders measured from a catalog photo, good to about 3 mm.', estimated:'Partly carried over from a similar container.', published:'Rounded published sizes only.'};
let view;

// Plan above, side view below, both at k pixels per mm. Coloured: what an insert can occupy at the floor. Red: holders.
function drawing(b, k, ticks) {
  const t = b.tub, W = t.width * k, D = t.depth * k, H = t.height * k, f = FAMILIES[b.family], pad = ticks ? 46 : 0, gap = ticks ? 48 : 12;
  const line = `fill="none" stroke="${INK}" stroke-width="1" vector-effect="non-scaling-stroke"`, X = pad + W / 2, side = pad ? 22 : 0, Z = side + D + gap + H;
  const front = t.ribs.filter(r => r.wall === 'front'), left = t.ribs.filter(r => r.wall === 'left');
  const marks = !ticks ? '' : [...new Set(front.map(r => r.at))].map(v => `<path d="M${X + v * k} ${side + D + 3}v6" ${line}/><text x="${X + v * k}" y="${side + D + 23}" text-anchor="middle">${mm(v)}</text>`).join('') +
    [...new Set(left.map(r => r.at))].map(v => `<path d="M${pad - 9} ${side + D / 2 - v * k}h6" ${line}/><text x="${pad - 13}" y="${side + D / 2 - v * k + 5}" text-anchor="end">${mm(v)}</text>`).join('');
  return `<svg width="${W + pad + 48}" height="${Z + 24}" role="img" aria-label="${esc(b.name)}, plan and side view">
    <g transform="translate(${X} ${side + D / 2}) scale(${k} ${-k})"><path d="${path(b.floor)}" fill="${f.field}"/><g fill="${RED}">${holderRects(b.holders)}</g><path d="${path(b.rim)}" ${line}/></g>
    <g transform="translate(${X} ${Z}) scale(${k} ${-k})">${sideView(t, b.holders, t.insert_height, f.field, line)}</g>
    <text x="${pad + W + 7}" y="${side + D / 2 + 5}">${mm(t.depth)}</text><text x="${pad + W + 7}" y="${Z - H / 2 + 5}">${mm(t.height)}</text><text x="${X}" y="${Z + 19}" text-anchor="middle">${mm(t.width)}</text>${marks}</svg>`;
}

// The small bin, large, with its parts named in place: this is the key to every other drawing.
function key(b) {
  const k = 3.6, W = b.tub.width * k, line = `fill="none" stroke="${INK}"`, at = (y, x, text, red) => `<path d="M${x} ${y}H${W + 22}" ${line}/><text x="${W + 28}" y="${y + 6}" style="font-size:18px${red ? ';fill:' + RED : ''}">${text}</text>`;
  return `<a href="#/bin/${b.id}" aria-label="${esc(b.name)}"><svg width="${W + 190}" viewBox="0 0 ${W + 190} ${W + 2}"><g transform="translate(${W / 2} ${W / 2 + 1}) scale(${k} ${-k})"><path d="${path(b.floor)}" fill="${FAMILIES[b.family].field}"/><g fill="${RED}">${holderRects(b.holders)}</g><path d="${path(b.rim)}" ${line} vector-effect="non-scaling-stroke"/></g>
    ${at(W * .28, W, 'rim')}${at(W * .455, W - 6, 'separator holder', true)}${at(W * .66, W - 46, 'free at the floor')}</svg></a>`;
}

export function showCatalog(C, projects) {
  const bar = k => { const n = k > 1 ? 50 : 200; return `<svg width="${n * k + 60}" height="16"><path d="M.5 3v8M.5 7H${n * k}M${n * k} 3v8" stroke="${INK}" fill="none"/><text x="${n * k + 8}" y="12">${n} mm</text></svg>`; };
  $('#catalog').innerHTML = `<div class="opening"><div><h1>The insides of Packout containers</h1>
    <p>Colour is the space an insert can fill at the floor. <span class="red">Red is a separator holder</span>, which the insert has to go around. The black line is the rim. Choose a container to see its dimensions, or to design an insert for it.</p>
    ${projects.length ? `<p class="note">Your inserts: ${projects.map(p => `<a href="#${esc(p.id)}">${esc(p.name)}</a>`).join(', ')}</p>` : ''}</div>${key(C.bins[0])}</div>` +
    Object.entries(FAMILIES).map(([name, f]) => `<section class="family"><div><h2>${name}</h2><p class="note">${f.note}</p>${bar(f.scale)}</div><div class="plates">${C.bins.filter(b => b.family === name).map(b =>
      `<a class="plate" href="#/bin/${b.id}">${drawing(b, f.scale)}<span><b>${esc(b.name)}</b><br><small>${b.skus.join(', ')}</small></span></a>`).join('')}</div></section>`).join('') +
    `<p class="note">Drawn to one scale within each group, in millimetres at the rim. Models built in SolidCraft from the same numbers. Not made or endorsed by Milwaukee Tool.</p>`;
}

// One holder, enlarged: seen from the middle of the container, and from the side against its leaning wall.
function holder(r, t, all) {
  const k = Math.min(210 / t.height, 5), w = r.width * k, H = t.height * k, z = v => H - v * k, deep = Math.max(r.reach, r.foot_reach || 0, t.bevel_run) * k;
  const bottom = {pair:0, ladder:43, ledge:r.top - 8}[r.kind], fin = r.kind === 'ledge' ? w : w / 3, X = w + 60, wall = v => X + (t.bevel_rise ? t.bevel_run * Math.max(0, 1 - v / t.bevel_rise) : 0) * k;
  const side = `M${wall(r.top)} ${z(r.top)}H${X + r.reach * k}V${r.foot_top ? z(r.foot_top) + `H${X + r.foot_reach * k}V${z(0)}` : z(bottom)}H${wall(bottom)}${t.bevel_rise > bottom && t.bevel_rise < r.top ? `L${X} ${z(t.bevel_rise)}` : ''}Z`;
  const name = {pair:'Separator holder', ladder:'Ladder holder', ledge:'Tray ledge'}[r.kind], walls = [...new Set(all.map(a => a.wall))].join(', ');
  return `<figure style="margin:0"><svg width="${X + deep + 110}" height="${H + 46}"><path d="M0 ${H}H${w}" stroke="${INK}"/><g fill="${RED}"><rect y="${z(r.top)}" width="${fin}" height="${(r.top - bottom) * k}"/><rect x="${w - fin}" y="${z(r.top)}" width="${fin}" height="${(r.top - bottom) * k}"/><path d="${side}"/></g>
    <path d="M${X} 0V${z(t.bevel_rise)}L${wall(0)} ${H}H${X + deep + 16}" fill="none" stroke="${INK}"/>
    <text x="${w / 2}" y="${H + 19}" text-anchor="middle">${mm(r.width)} wide</text><text x="${X + r.reach * k + 7}" y="${z(r.top) + 12}">${mm(r.top)} high, ${mm(r.reach)} out</text>
    ${r.foot_top ? `<text x="${X + r.foot_reach * k + 7}" y="${z(r.foot_top) + 5}">${mm(r.foot_top)} high, ${mm(r.foot_reach)} out</text>` : ''}</svg><figcaption>${name}, ${all.length} in all<br><small>${walls}</small></figcaption></figure>`;
}

// Each source's reading as a dot, at its distance from the value used. Every row has the same scale.
function strip(e) {
  const R = 8, k = 9, X = R * k + 34, dots = {};
  for (const r of e.readings) { const d = +(r.value - e.use).toFixed(1); (dots[d] ??= []).push(r); }
  return `<svg width="${2 * X}" height="26"><path d="M34 13H${2 * X - 34}" stroke="#cfcec4"/><path d="M${X} 3V23" stroke="${INK}" stroke-width="2"/>${Object.keys(dots).map(Number).map(d => Math.abs(d) <= R
    ? `<circle cx="${X + d * k}" cy="13" r="4.5" fill="${INK}"><title>${esc(dots[d].map(r => r.from + ': ' + r.value).join('; '))}</title></circle>`
    : `<text x="${d > 0 ? 2 * X - 30 : 30}" y="18" text-anchor="${d > 0 ? 'start' : 'end'}">${d > 0 ? '+' : ''}${mm(d)}</text>`).join('')}</svg>`;
}

export async function showBin(C, id, start) {
  const b = C.bins.find(b => b.id === id), t = b.tub, box = $('#detail'), f = FAMILIES[b.family], k = Math.min((Math.min(box.clientWidth - 36, 720) - 100) / t.width, 430 / t.depth, 5);
  const link = n => { const s = C.sources.find(s => n.toLowerCase().includes(s.name.split(' ').at(-1).toLowerCase()) || n.startsWith(s.name) || /catalog/i.test(n) && /catalog/.test(s.name)); return s ? `<a href="${s.url}" target="_blank" rel="noopener">${esc(n)}</a>` : esc(n); };
  const kinds = {}; for (const r of t.ribs) (kinds[[r.kind, r.width, r.reach, r.top]] ??= []).push(r);
  box.innerHTML = `<div class="top"><div><h1>${esc(b.name)}</h1><p>${b.skus.join(', ')}. ${CONFIDENCE[b.confidence]} ${esc(b.holders_note)}</p></div>
    <div class="row"><a href="/catalog/${id}/${id}.step" download>STEP</a><a href="/catalog/${id}/${id}.sc" download>SolidCraft</a><button class="main" id="start">Design an insert</button></div></div>
    <div class="spread"><div>${drawing(b, k, true)}</div><div><div class="model" id="model"></div><p class="note">SolidCraft model, wall thickness nominal. Drag to turn.</p>
    ${t.ribs.length ? `<div style="margin-top:34px"><h3 style="margin-bottom:18px">What gets in the way</h3><div class="holders">${Object.values(kinds).map(all => holder(all[0], t, all)).join('')}</div></div>` : ''}</div></div>
    <div style="margin-top:48px"><h3>Where the numbers come from</h3><p class="note">Bar: the value used. Dots: what each source gives, at its distance from that value. The line spans 8 mm either side.</p>
    <table><tr><th>Dimension<th style="text-align:right">Used, mm<th>Sources, difference<th>Readings</tr>${b.evidence.map(e => `<tr><td>${esc(e.what)}<td class="n">${mm(e.use)}<td>${strip(e)}<td><p>${e.readings.map(r => `${link(r.from)}: ${r.min ? 'at least ' : ''}${mm(r.value)}`).join(', ')}</p><p class="note">${esc(e.note)}</p></tr>`).join('')}</table></div>`;
  $('#start').onclick = () => start(id); box.scrollTop = 0; view?.dispose(); view = await viewer($('#model'));
  view.show([{url:`/catalog/${id}/tub.stl`, color:'#ecebe0'}, ...(b.holders.length ? [{url:`/catalog/${id}/holders.stl`, color:RED}] : [])], [t.width, t.depth, t.height]);
}
