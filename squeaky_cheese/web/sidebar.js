// What stands around the plan: the objects on the left, the choices and hints above, and the faults below.
import {esc, mm, path} from './lib.js';
import {icon} from './icons.js';
import {S, kinds, photoOf, view} from './state.js';
import {HINTS, countPicture, pocketPicture} from './panels.js';
import {span, unnamed} from './plan.js';
import {PLIERS} from './entry.js';
import {T} from './photo.js';

const press = (data, on, inner, cls = '') => `<button ${data} aria-pressed="${!!on}" class="${cls}">${inner}</button>`;
const pair = (label, a, b) => `<div class="pair" role="group" aria-label="${label}">${a}${b}</div>`;
const GLYPH = {
  add:'<path d="M4 15C2 8 8 3 13 5s9 4 7 9-12 9-16 1z" stroke-dasharray="3 3"/><path d="M12 7v8M8 11h8"/>',
  cut:'<path d="M4 15C2 8 8 3 13 5s9 4 7 9-12 9-16 1z" stroke-dasharray="3 3"/><path d="M8 11h8"/>',
  corners:'<path d="M3 8V3h5M16 3h5v5M21 16v5h-5M8 21H3v-5"/>',
  camera:'<path d="M3 7h4l2-3h6l2 3h4v13H3z"/><circle cx="12" cy="13" r="4"/>',
  back:'<path d="M4 12h16M4 12l6-6M4 12l6 6"/>',
  undo:'<path d="M9 4L4 9l5 5M4 9h10a6 6 0 010 12H8"/>',
  solid:'<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9"/>',
  tidy:'<path d="M3 4h7v6H3zM14 4h7v6h-7zM3 14h7v6H3zM14 14h7v6h-7z"/>',
};
const button = (data, glyph, name, title = '', on) =>
  `<button class="tool" ${data} title="${title}" ${on === undefined ? '' : `aria-pressed="${on}"`}><svg viewBox="0 0 24 24" aria-hidden="true">${GLYPH[glyph]}</svg>${name}</button>`;

// The objects of this step: those of the photo on the screen, or all.
const listed = () => S.stage === 'photo' ? kinds().filter(k => k.item.photo === S.photo) : kinds();

export function things() {
  const all = listed(), many = all.length > 1;
  if (S.stage === 'photo') return all.map((k, n) => thing(k, n) + height(k.item)).join('')
    + (all.length ? `<p class="note">How tall is ${many ? 'each one' : 'it'}? A photo from above cannot show this.</p><button class="main" data-place>Place ${many ? 'them' : 'it'}</button>` : '');
  if (S.stage !== 'place') return '';
  return all.map((k, n) => thing(k, n) + shapes(k, all) + count(k, all)).join('') + `<div class="pair adds">
    <button class="pic" data-photo title="Add a photo with more objects">${icon.photo(PLIERS, 1.55)}<span>Add photo</span></button>
    <button class="pic" data-size title="Add an object by its size">${icon.size(2.5)}<span>Add size</span></button></div>`;
}
const chosen = k => k.all.some(i => i.id === S.chosen);

function thing(k, n) {
  const i = k.item, w = span(i.outline, 0), h = span(i.outline, 1), u = Math.max(w / 90, h / 42);
  return `<div class="thing" data-thing="${i.id}" aria-current="${chosen(k)}">
    <input class="named" data-name="${i.id}" value="${unnamed(i) ? '' : esc(i.name)}" placeholder="Name, if you like" aria-label="Name of object ${n + 1}">
    <small>${mm(w)} × ${mm(h)} mm${i.assumed ? '' : `, ${mm(i.thickness)} tall`}</small>
    <svg viewBox="${-48 * u} ${-23 * u} ${96 * u} ${46 * u}" aria-hidden="true"><path transform="scale(1,-1)" d="${path([i.outline])}"/></svg>
    <button class="x" data-remove="${i.id}" aria-label="Remove object ${n + 1}" title="Remove">×</button></div>`;
}
function height(i) {
  const profile = (k, title) => press(`data-profile="${k}" data-of="${i.id}" title="${title}"`, i.profile === k, icon.tall(k === 'round', 2.5), 'pic');
  return `<div class="height" role="group" aria-label="Height and cross-section">${profile('flat', 'Flat sides')}${profile('round', 'Round, lying down')}<span class="grow"></span><small>Height</small>
    <input type="number" min="0.1" step="any" data-high="${i.id}" value="${i.assumed ? '' : i.thickness}" aria-label="Height in mm"> mm</div>`;
}
function shapes(k, all) {
  const cut = S.project.views.flatMap(v => v.cuts).find(c => c.item === k.item);
  if (!cut.either || !(chosen(k) || all.length === 1)) return '';
  const shape = (simple, name) => press(`data-simple="${simple}" data-of="${k.item.id}"`, !!k.item.simple === !!simple, `${pocketPicture(cut, simple)}<span>${name}</span>`, 'pic');
  return pair('Pocket shape', shape(0, 'Exact'), shape(1, 'Simple'));
}
function count(k, all) {
  const {id} = k.item, {fill, views} = S.project, alone = all.length === 1;
  const choice = pair('How many', press(`data-fill="${id}"`, fill, countPicture(true) + '<span>As many as fit</span>', 'pic'),
    press(`data-some="${id}"`, !fill, countPicture(false) + '<span>A number</span>', 'pic'));
  const number = `<label class="height"><span class="grow"></span><small>How many</small>
    <input type="number" min="1" max="300" step="1" data-count="${id}" value="${k.all.length}"></label>`;
  const typed = alone ? !fill : chosen(k) || k.all.length > 1;
  return (alone && views.length === 1 ? choice : '') + (typed ? number : '');
}

// --- above the plan ---
const PAPERS = {letter:'Letter paper', a4:'A4 paper', a5:'A5 paper', a3:'A3 paper', none:'No paper'};
function papers() {
  const now = photoOf()?.calibration?.paper ?? T.paper;
  return `<select data-paper aria-label="Paper under the objects">${Object.entries(PAPERS).map(([k, n]) => `<option value="${k}" ${k === now ? 'selected' : ''}>${n}</option>`).join('')}</select>`;
}

export function options() {
  const {stage, panel, project:p} = S;
  if (stage === 'photo') return photoTools(p);
  if (stage !== 'place' || panel) return '';
  if (p.views.length > 1) return p.views.map((v, n) => press(`data-level="${n}"`, n === S.level, n ? 'Upper tier' : 'Lower tier')).join('');
  return (S.more.ways?.length ?? 0) > 1 ? S.more.ways.map(way).join('') : '';
}
function photoTools(p) {
  if (T.tool === 'corners') return '<button class="main" data-corners-ok>Use these corners</button>' + papers();
  const photos = p.photos.length > 1 ? p.photos.map((ph, n) => press(`data-show="${ph.id}"`, ph.id === S.photo, `Photo ${n + 1}`)) : [];
  return photos.join('') + button('data-tool="yes"', 'add', 'Add to outline', 'Click a part that the line missed', T.tool === 'yes')
    + button('data-tool="no"', 'cut', 'Cut from outline', 'Click a part that does not belong', T.tool === 'no')
    + button('data-tool="corners"', 'corners', 'Paper corners', 'Move the corners onto the paper') + button('data-photo', 'camera', 'Another photo') + papers();
}
function way({stands, fits, size, height}) {
  const {sizes:[shape], stands:now} = S.project.items[0], typed = shape === 'rectangle';
  const name = {flat:typed ? 'As typed' : 'Upright', edge:typed ? 'On its edge' : 'Lying', end:'On its end'}[stands];
  return press(`data-stands="${stands}"`, stands === now, `${icon.standing(shape, stands === 'flat', [...size, height].map(v => v / 10), 40)}<span>${name}<small>${fits} fit</small></span>`);
}

const say = text => `<span>${text}</span>`;
export function hint() {
  const {stage, panel, project:p} = S;
  if (stage === 'size') return say('Type its sizes. The height is measured as it will stand.') + (p?.items.length ? button('data-cancel', 'back', 'Back') : '');
  if (stage === 'photo') return say(photoHint(listed().length));
  if (stage !== 'place') return '';
  if (panel) return say(HINTS[panel]) + '<button data-close>Done</button>';
  const {cuts} = view(), many = p.items.length > 1;
  const text = S.solid ? 'Drag to turn it. Scroll to zoom.' : S.chosen ? 'Drag to move, or the round handle to turn.'
    : cuts.length === 1 && cuts[0].grip ? 'Drag to move. The arrow is where you grab it.' : 'Drag to move.';
  const back = p.photos.length ? button('data-back="photo"', 'back', 'Photo') : kinds().length === 1 && p.items[0].sizes ? button('data-back="size"', 'back', 'Sizes') : '';
  return say(text) + (S.undo.length ? button('data-undo', 'undo', 'Undo') : '') + (many ? button('data-arrange', 'tidy', 'Arrange', 'Lay everything out again') : '')
    + button('data-solid', 'solid', '3D', 'Show the insert in 3D', S.solid) + back;
}
function photoHint(n) {
  const doing = {
    corners:'Drag the four handles onto the corners of the paper.',
    yes:'Click a part of the object that the line leaves out.',
    no:'Click a part inside the line that is not the object.',
  }[T.tool];
  if (doing) return doing;
  if (!n) return 'Drag a box around each object.';
  return `${n > 1 ? `${n} objects` : 'One object'} found. Check that the green line follows ${n > 1 ? 'each one' : 'it'}. Drag a box around anything it missed.`;
}

// --- below the plan ---
export function status() {
  const p = S.project, v = view(), top = p.views.at(-1), n = v.labels.length;
  const issue = i => `<div class="issue ${i.level}" ${i.item ? `data-find="${i.item}"` : ''}><span>${esc(i.message)}</span></div>`;
  const issues = ['error', 'warning'].flatMap(level => p.issues.filter(i => i.level === level)).map(issue).join('');
  const parts = v.parts > 1 ? `printed in ${v.parts} parts` : p.views.length > 1 ? 'one part for each tier' : 'one part';
  return (issues || '<div class="issue ok"><span>Ready to print.</span></div>')
    + say(`${mm(top.base + top.tall)} mm high, ${parts}${n ? `, room for ${n} label${n > 1 ? 's' : ''}` : ''}`)
    + (p.holders.length ? '<span class="key"><i></i>Raised parts of the container. The insert is hollow there.</span>' : '');
}
