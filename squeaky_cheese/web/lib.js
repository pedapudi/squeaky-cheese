// Shared by the catalog and the insert designer.
let clips = 0;
export const $ = s => document.querySelector(s);
export const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;'}[c]));
export const path = rings => rings.map(r => 'M' + r.map(p => p[0].toFixed(2) + ' ' + p[1].toFixed(2)).join('L') + 'Z').join('');
export const mm = v => String(+(+v).toFixed(1)).replace('-', '−');
export const el = (tag, attrs, parent) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent?.append(e); return e; };

let toastTimer;
// A message at the bottom of the page, for a while or until the next one.
export function toast(text, keep) {
  const box = $('#toast');
  box.textContent = text;
  box.hidden = !text;
  clearTimeout(toastTimer);
  if (!keep) toastTimer = setTimeout(() => box.hidden = true, 7000);
}

// Flat colour fields, one per family. A pocket is drawn in `cut` with contour lines in the field's colour.
export const FAMILIES = {
  'Organizer bins': {field:'#f7b500', on:'#111', cut:'#111', scale:1.15, note:'Removable bins that come with the organizers.'},
  'Drawers': {field:'#1546b0', on:'#fffdf5', cut:'#111', scale:.54, byHeight:true, note:'One drawer from each drawer box, grouped by the height from floor to rim.'},
  'Organizers': {field:'#00734f', on:'#fffdf5', cut:'#111', scale:.54, note:'Organizers with the removable bins taken out.'},
  'Tool boxes': {field:'#111', on:'#fffdf5', cut:'#fffdf5', scale:.285, note:'Tool boxes, the tool case, the rolling chest and the crate.'},
};
export const RED = '#dd2a1b', INK = '#111', PAPER = '#fffdf5';
// A jagged burst with a word in it, centred on 0,0 and about 200 wide.
export const burst = (word, fill, ink) => { const n = 13, p = [...Array(2 * n)].map((_, i) => { const a = i * Math.PI / n, r = i % 2 ? 62 : 92 + 9 * Math.sin(i * 2.4); return [r * 1.12 * Math.cos(a), r * .78 * Math.sin(a)].map(v => v.toFixed(1)).join(' '); }); return `<path d="M${p.join('L')}Z" fill="${fill}" stroke="${INK}" stroke-width="5" stroke-linejoin="miter"/><text class="comic" text-anchor="middle" y="15" style="font-size:${Math.min(46, 190 / word.length)}px;fill:${ink}" transform="rotate(-7)">${word}</text>`; };

// The interior seen from the side: floor, lean, rim. Returns SVG path data with z up.
const lean = (t, h) => Math.tan((t.lean || 0) * Math.PI / 180) * Math.max(0, h - t.bevel_rise);
const profile = (t, half = t.width / 2) => { const a = half - t.bevel_run, r = t.bevel_rise, top = half + lean(t, t.height); return `M${-top} ${t.height}L${-half} ${r}L${-a} 0L${a} 0L${half} ${r}L${top} ${t.height}`; };
// The same outline cut off at height h, closed, moved in by g.
const filled = (t, h, g = 0) => { const half = t.width / 2 - g, a = half - t.bevel_run, r = Math.min(t.bevel_rise, h), at = t.bevel_rise ? half - t.bevel_run * (1 - r / t.bevel_rise) : half, top = at + lean(t, h); return `M${-top} ${h}L${-at} ${r}L${-a} 0L${t.half ? `${-g} 0L${-g} ${h}` : `${a} 0L${at} ${r}L${top} ${h}`}Z`; };
export const holderRects = (holders, side) => holders.map(([, [x, y, z], [w, d, h], t]) => side ? `<path d="M${x} ${z}H${x + w}L${x + w - t[2]} ${z + h}H${x + t[0]}Z"/>` : `<rect x="${x}" y="${y}" width="${w}" height="${d}"/>`).join('');

// Side view: the space for an insert up to height h in colour, holders in red, walls and floor as a line.
export const sideView = (t, holders, h, colour, line, gap = 0, inside = '') => { const id = 'c' + ++clips; return `<clipPath id="${id}"><path d="${filled(t, t.height)}"/></clipPath><path d="${filled(t, h, gap)}" fill="${colour}"/><g fill="${RED}" clip-path="url(#${id})">${holderRects(holders, true)}</g>${inside}<path d="${profile(t)}" ${line}/>`; };
