// The settings of an insert as pictures: the container, the printer, and the sizes on a drawing.
import {$, esc, path, mm, RED, INK, PAPER} from './lib.js';
import {icon} from './icons.js';
import {S, USUAL, bin, shownCut, view} from './state.js';
import {colours, distance, unnamed} from './plan.js';

const tile = (data, on, picture, name, note, more = '') =>
  `<button class="tile" ${data} aria-pressed="${!!on}" ${more}><span class="pics">${picture}</span><span><b>${name}</b><small>${note}</small></span></button>`;
const tiles = list => `<div class="tiles">${list.join('')}</div>`;

// --- the container ---
// One tile for each different interior, with the scale of the pictures in a group.
const GROUPS = {
  'Organizer bins':[2.6, {
    'low-profile-small':['Small bin, shallow', 'Low-profile organizers'],
    'low-profile-large':['Large bin, shallow', 'Low-profile organizers'],
    'low-profile-large-half':['Half of a large bin, shallow', 'Two fit side by side'],
    'organizer-small':['Small bin, deep', 'Full-height organizers'],
    'organizer-large':['Large bin, deep', 'Full-height organizers'],
    'organizer-large-half':['Half of a large bin, deep', 'Two fit side by side'],
  }],
  'Drawers':[1.75, {
    'drawer-4':['Shallow drawer', '4-drawer box, or a shallow drawer of the multi-depth box'],
    'drawer-3':['Medium drawer', '3-drawer box'],
    'drawer-2':['Deep drawer', '2-drawer box, or the deep drawer of the multi-depth box'],
  }],
  'Organizers without their bins':[1.75, {
    'low-profile-half':['Half, shallow', 'Low-profile organizers'],
    'organizer-half':['Half, deep', 'Full-height organizers'],
    'deep-organizer-front':['Deep organizer, front', 'In front of the fixed wall'],
    'deep-organizer-back':['Deep organizer, back', 'Behind the fixed wall'],
  }],
  'Tool boxes':[1.3, {
    'tool-case':['Tool case', ''],
    'tool-box':['Tool box', ''],
    'large-tool-box':['Large tool box', ''],
    'xl-tool-box':['XL or rolling tool box', 'Same inside'],
    'compact-tool-box':['Compact tool box', ''],
    'crate':['Crate', ''],
    'rolling-tool-chest':['Rolling tool chest', ''],
  }],
};
// Products with the same inside share the tile of one of them.
const SAME = {'drawer-multi-deep':'drawer-2', 'drawer-multi-shallow':'drawer-4', 'rolling-tool-box':'xl-tool-box'};
const shown = id => SAME[id] ?? id;

function current() {
  const id = shown(S.project.bin), [scale, group] = Object.values(GROUPS).find(([, group]) => id in group), [name, note] = group[id];
  return {id, scale, name, note};
}
export function whereCard() {
  const {id, scale, name, note} = current(), t = S.project.tub, inside = [t.width, t.depth, t.height].map(Math.round).join(' × ');
  return `<span class="pics">${icon(id, scale * (scale > 2 ? 1.25 : .88))}</span><u>${S.panel === 'bin' ? 'Close' : 'Change'}</u><b>${name}</b><br><small>${note ? note + '. ' : ''}${inside} mm inside.</small>`;
}
function bins() {
  const fitting = S.more.bins?.map(shown), now = shown(S.project.bin);
  return Object.entries(GROUPS).map(([title, [scale, group]]) => `<h3>${title}</h3>` + tiles(Object.entries(group).map(([id, [name, note]]) => {
    const fits = !fitting || fitting.includes(id);
    return tile(`data-bin="${id}"`, id === now, icon(id, scale), name, fits ? note : 'Too small', fits ? '' : 'disabled');
  }))).join('');
}

// --- the printer ---
const BUILT = {
  slinger:['Bambu Lab A1', 'Bambu Lab A2L', 'Anycubic Kobra 3', 'Creality Ender-3 V3, V3 SE', 'Creality Hi', 'Elegoo Neptune 4, 4 Pro', 'Prusa MK4, MK4S'],
  arm:['Bambu Lab A1 mini', 'Prusa MINI'],
  frame:['Prusa XL', 'Snapmaker U1', 'Sovol SV08', 'Flashforge Adventurer 5M, 5M Pro'],
};
const BRANDS = ['Bambu Lab', 'Creality', 'Prusa', 'Elegoo', 'Anycubic'];
const NOZZLES = {.4:'Finest edges, slowest', .6:'In between', .8:'Quickest, for large inserts'};
const built = name => Object.keys(BUILT).find(k => BUILT[k].includes(name)) ?? 'closed';
const brand = name => BRANDS.find(b => name.startsWith(b)) ?? 'Others';
const short = name => brand(name) === 'Others' ? name : name.slice(brand(name).length + 1);
export const printerIcon = scale => icon.printer(built(S.project.printer ?? ''), S.project.bed, scale);
export const printerName = () => S.project.printer ? short(S.project.printer).split(',')[0] : 'Printer';

function printers() {
  const p = S.project, parts = S.more.parts ?? {}, names = Object.keys(p.printers), nozzles = {[p.nozzle]:'Set by hand', ...NOZZLES};
  const inParts = n => n === undefined ? '' : n === 1 ? 'Prints in one part' : `Prints in ${n} parts`;
  const nozzle = m => tile(`data-nozzle="${m}"`, +m === p.nozzle, icon.nozzle(+m, 5.4), `${m} mm`, nozzles[m]);
  const printer = n => tile(`data-printer="${esc(n)}"`, n === p.printer, icon.printer(built(n), p.printers[n], 1.75), esc(short(n)), inParts(parts[n]));
  return '<h3>Nozzle</h3>' + tiles(Object.keys(nozzles).sort().map(nozzle))
    + [...BRANDS, 'Others'].map(b => `<h3>${b}</h3>` + tiles(names.filter(n => brand(n) === b).map(printer))).join('')
    + `<h3>Another printer</h3><p class="note">Type the size that it can print.</p><div class="row bed">${['Width', 'Depth', 'Height'].map((name, n) =>
      `<label>${name}<input type="number" min="100" step="1" data-bed="${n}" value="${p.bed[n]}"></label>`).join('')}</div>`;
}

// --- pictures of choices ---
// The two shapes of a pocket, enlarged at the place where they differ most
export function pocketPicture(cut, simple) {
  const [exact, easy] = cut.either, look = colours(bin().family), w = 96, h = 60;
  const [x, y] = exact[0].reduce((a, b) => distance(b, easy) > distance(a, easy) ? b : a);
  return `<svg class="pocketpic" viewBox="${x - w / 2} ${-y - h / 2} ${w} ${h}" preserveAspectRatio="xMidYMid slice"><rect x="-999" y="-999" width="1998" height="1998" fill="${look.field}"/>
    <g transform="scale(1,-1)"><path d="${path(simple ? easy : exact)}" fill="${look.cut}"/><path d="${path([cut.item.outline])}" fill="#b9bec4" stroke="${look.cut}" stroke-width=".8"/></g></svg>`;
}
export function countPicture(all) {
  const [columns, rows] = all ? [3, 3] : [2, 2], dashes = [...Array(rows)].flatMap((_, r) => [...Array(columns)].map((_, c) => `M${8 + 15.5 * c} ${10 + 10 * r}h11`));
  return `<svg width="58" height="40" viewBox="0 0 58 40" aria-hidden="true"><rect x="1.5" y="1.5" width="55" height="37" fill="#f7b500" stroke="#111" stroke-width="3"/>
    <path d="${dashes.join('')}" stroke="#111" stroke-width="5"/></svg>`;
}
// Three upright objects cut through, with a fingertip between them at the same scale
const TIP = 13;
export function spacePicture(space) {
  const w = 5, step = w + space, x = step / 2, r = TIP / 2, ink = `stroke="${INK}" stroke-width=".7"`;
  const object = (v, k) => `<rect x="${v - w / 2 - .5}" y="20" width="${w + 1}" height="${k % 2 ? 8 : 12}" fill="#111"/><rect x="${v - w / 2}" y="${k % 2 ? 6 : 10}" width="${w}" height="22" fill="#b9bec4" ${ink}/>`;
  return `<svg viewBox="-42 -8 84 46" aria-hidden="true"><path d="M-41 20H41V37H-41Z" fill="${colours(bin().family).field}" ${ink}/>${[-step, 0, step].map(object).join('')}
    <defs><marker id="gap" viewBox="0 0 6 6" refX="5.5" refY="3" markerWidth="4" markerHeight="4" orient="auto-start-reverse"><path d="M0 0L6 3L0 6Z" fill="${INK}"/></marker></defs>
    <path d="M${-step + w / 2 + .5} 16H${-w / 2 - .5}" ${ink} marker-start="url(#gap)" marker-end="url(#gap)"/>
    <path d="M${x - r} -9V8a${r} ${r} 0 0 0 ${2 * r} 0V-9" fill="${PAPER}" fill-opacity=".55" ${ink} stroke-dasharray="1.6 1.2"/>
    <path d="M${x - r * .55} 4.5q${r * .55} -3 ${r * 1.1} 0" fill="none" stroke="${INK}" stroke-width=".5"/></svg>`;
}
export const spaceText = space => `At least ${mm(space)} mm`;

// --- the sizes ---
// The insert cut open, seen from the side, with its sizes on the drawing. Heights are to scale.
function cutaway(cut) {
  const v = view(), i = cut.item, tall = i.assumed ? 0 : i.thickness, H = v.tall, floor = H - i.depth, field = colours(bin().family).field;
  const top = Math.max(H, floor + tall) + 7, wall = Math.min(top - 3, v.deep), left = -75, wide = 150, high = top + 16, y = z => top - z;
  const k = Math.min(7.2, ($('#stage').clientWidth - 50) / wide, 420 / high), gap = 3, thin = `stroke="${INK}" stroke-width=".5"`;
  const arrow = (x, a, b) => `<path d="M${x} ${y(a)}V${y(b)}" ${thin} marker-start="url(#tip)" marker-end="url(#tip)"/>`;
  const size = (key, name, value, x, z, auto) => `<label style="left:${((x - left) * k).toFixed(0)}px;top:${(y(z) * k).toFixed(0)}px"><input type="number" step=".1" min="0"
    data-set="${key}" value="${+(+value).toFixed(1)}" aria-label="${name} in mm"> mm<small>${name}${auto ? '<br>automatic' : ''}</small></label>`;
  // Red is the raised part itself, with 1.5 mm of room on either side.
  const raised = ([w, t, rise, flat, one, red, taper], half = Math.max((flat || w) - 3, 1) / 2, peak = one ? w / 2 : flat / 2, inner = Math.max(half - taper, one ? -half : 0)) => `<path d="M${-w / 2} ${y(.6)}V${y(t)}L${one ? peak : -peak} ${y(Math.min(t + rise, floor - 1.4))}H${peak}L${w / 2} ${y(t)}V${y(.6)}Z" fill="${PAPER}" ${thin}/>
    <path d="M${-half} ${y(0)}L${one ? -half + Math.min(taper, 2 * half) : -inner} ${y(red)}H${one ? half : inner}L${half} ${y(0)}Z" fill="${RED}"/>`;
  return `<div class="cut" style="width:${wide * k}px;height:${high * k}px"><svg width="${wide * k}" height="${high * k}" viewBox="${left} 0 ${wide} ${high}" aria-hidden="true">
    <defs><marker id="tip" viewBox="0 0 6 6" refX="5.5" refY="3" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M.5 .5L5.5 3L.5 5.5" fill="none" stroke="${INK}"/></marker></defs>
    <path d="M-44 ${y(wall)}V${y(0)}H44V${y(wall)}" fill="none" stroke="${INK}" stroke-width="1.6"/>
    <path d="M${gap - 44} ${y(H)}V${y(.9)}H${44 - gap}V${y(H)}H22V${y(floor)}H-22V${y(H)}Z" fill="${field}" ${thin}/>${cut.under ? raised(cut.under) : ''}
    ${tall ? `<rect x="-20.5" y="${y(floor + tall)}" width="41" height="${tall}" fill="#b9bec4" ${thin}/>` : ''}
    <path d="M-44 ${y(H)}H-56M22 ${y(floor)}H56M44 ${y(H)}H56" stroke="${INK}" stroke-width=".25" stroke-dasharray="1.2 1"/>
    ${arrow(-53, .4, H)}${arrow(53, floor, H)}<path d="M${44 - gap / 2} ${y(-1.2)}V${y(-6)}" ${thin}/></svg>
    ${size(v.tier === 'upper' ? 'upper_height' : 'height', 'Insert height', H, -65, H / 2, v.follows)}${size('i.depth', 'Pocket depth', i.depth, 65, H - i.depth / 2, i.auto)}
    ${size('fit', 'Gap to the bin', S.project.fit, 44 - gap / 2, -11)}</div>`;
}

const number = (name, key, value, step = .5) => `<label>${name}<input type="number" step="${step}" data-set="${key}" value="${value === undefined ? '' : +(+value).toFixed(2)}"></label>`;
const tick = (name, key, on) => `<label>${name}<input type="checkbox" data-set="${key}" ${on ? 'checked' : ''}></label>`;
const TIERS = {auto:'Automatic', lower:'Lower', upper:'Upper'};

function adjust() {
  const p = S.project, cut = shownCut(), i = cut.item, tiers = p.views.length > 1, known = bin(), t = p.tub, traced = i.trace ?? {}, space = p.spacing ?? USUAL;
  const extras = [
    ['labels', 'Label strips', 'Flat places for tape at the front and back', p.label > 0],
    ['notches', 'Finger notches', 'To lift the insert out', p.notches],
    ['ironing', 'Smooth top', 'The printer irons it. It takes longer', p.ironing],
    ['slot', 'Finger slot', 'To lift this object out of its pocket', i.finger],
    ...(known.tiers ? [['tiers', 'Two tiers', 'One insert above the other', tiers]] : []),
  ].map(([key, name, note, on]) => tile(`data-extra="${key}"`, on, icon.insert(key === 'ironing' ? 'smooth' : key, on || key === 'tiers', 7), `${name}<span class="state">${on ? 'On' : 'Off'}</span>`, note));
  const object = [
    number('Height', 'i.thickness', i.assumed ? undefined : i.thickness),
    i.photo ? number('Measured length', 'm.length', i.measured?.length) + number('Measured width', 'm.width', i.measured?.width) : '',
    number('Clearance around it', 'i.clearance', i.clearance, .1), number('Right of the centre', 'p.x', i.x), number('Behind the centre', 'p.y', i.y), number('Angle', 'p.angle', i.angle, 5),
    i.auto && !i.finger ? tick('Stands higher', 'p.raised', i.raised) : '',
    tiers ? `<label>Tier<select data-set="p.tier">${Object.entries(TIERS).map(([k, n]) => `<option value="${k}" ${k === (i.tier ?? 'auto') ? 'selected' : ''}>${n}</option>`).join('')}</select></label>` : '',
  ];
  const inside = [
    number('Width above the floor bevel', 'width', t.width), number('Depth above the floor bevel', 'depth', t.depth), number('Floor to rim', 'bin_height', t.height),
    number('Corner clip leg', 'corner', t.corner), number('Lean at floor, per side', 'bevel_run', t.bevel_run), number('Lean starts at height', 'bevel_rise', t.bevel_rise),
    known.tub.ribs.length + known.tub.blocks.length ? tick('Separator holders', 'ribs', t.ribs.length) : '',
  ];
  return `<h3>Space between objects</h3><div class="space"><span id="spacepic">${spacePicture(space)}</span><span><output id="spaceout">${spaceText(space)}</output>
      <input type="range" id="space" min="4" max="16" step=".5" value="${space}" aria-label="Least space between objects in mm">
      <small>${p.spacing == null ? 'Automatic. Less where not everything would fit.' : '<button data-auto-space>Back to automatic</button>'}</small>
      <p class="note">The dashed fingertip is ${TIP} mm thick. Objects that can lean aside in their pockets need less space than that. Spare room is always shared out.</p></span></div>
    <h3>Sizes</h3>${cutaway(cut)}${cut.under ? '<p class="note">Red is a raised part of the floor. The pocket sits above it, so the insert is thicker than the object needs.</p>' : ''}
    ${view().follows && i.auto ? '' : '<button data-auto>Back to automatic sizes</button>'}
    <h3>Extras</h3>${tiles(extras)}
    <details data-open="object"><summary>${unnamed(i) ? 'This object' : esc(i.name)} by numbers</summary><div class="numbers">${object.join('')}</div>
      ${traced.traced_length ? `<p class="note">The size from the photo is ${traced.traced_length} × ${traced.traced_width} mm.</p>` : ''}
      ${traced.warning ? `<div class="issue warning"><span>${esc(traced.warning)}</span></div>` : ''}</details>
    <details data-open="bin"><summary>Correct the inside of the container</summary><div class="numbers">${inside.join('')}</div>
      <p class="note">The walls lean in towards the floor. Enter how much narrower the floor is on each side, and the height at which the lean starts.</p></details>`;
}

// --- after the download ---
function done() {
  const r = S.saved, {id, scale} = current(), parts = r.parts.length > 1 ? `${r.parts.length} parts` : 'one part';
  const step = (picture, title, text) => `<div>${picture}<b>${title}</b>${text}</div>`;
  return '<div class="steps">'
    + step(printerIcon(2.4), 'Print', `${S.project.printer ? esc(printerName()) + ' with the' : 'Use a'} ${r.nozzle} mm nozzle, ${parts}, ${Math.round(r.volume_cm3)} cm³. Supports off. Brim off in the slicer, because the file has its own.`)
    + step(icon.insert('slot', true, 6), 'Peel off the brim', 'The thin ring around the bottom comes away by hand.' + (r.support ? ' Then pull the grid of thin ribs out of the hollow underneath with pliers.' : ''))
    + step(icon(id, scale * 1.2), 'First insert for this container?', 'Print the thin fit gauge first. It shows in a few minutes whether the size is right.<br><button data-save="gauge">Download the fit gauge</button>')
    + `</div><p class="note">The file is also in ${esc(r.path)} on the computer that runs Squeaky Cheese. <button data-save="stl">Download as STL</button></p>`;
}

export const PANELS = {bin:bins, printer:printers, adjust, done};
export const HINTS = {
  bin:'Yellow is the space that the insert fills.',
  printer:'Yellow is the space that one printed part can use.',
  done:'Your file is saved.',
  adjust:'Everything here follows from your objects. Change only what you need.',
};
