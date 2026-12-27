// The insert designer: which page to show, what each button does, and drawing it all again after a change.
// Projects live on the server, where AI agents edit the same ones.
import {$, esc, toast, FAMILIES} from './lib.js';
import {View, Figure, partsOf, insertPart} from './scene.js';
import {showCatalog, showBin} from './catalog.js';
import {icon} from './icons.js';
import {S, LABEL, arrange, ask, bin, busy, change, faulty, goBack, kinds, onRefresh, op, read, remember, settings, shownCut, view} from './state.js';
import {dragging, moveable, nudge, plan} from './plan.js';
import {BODIES, sizes, start} from './entry.js';
import {T, addPhoto, choosePaper, drawPhoto, markable, reset, trace, useCorners, useTool, withoutHeight} from './photo.js';
import {hint, options, status, things} from './sidebar.js';
import {PANELS, printerIcon, printerName, spacePicture, spaceText, whereCard} from './panels.js';

const STATIC = document.documentElement.hasAttribute('data-static');  // the published catalog, without a server behind it
const narrow = () => innerWidth < 981;
// What is typed in the size form, the item whose sizes it changes, and the container to start with
const form = {body:'box', typed:{}, editing:null, bin:null};

// --- pages: #/catalog, #/bin/<id>, #/new, #/new/<container>, and #<project id> ---
async function route() {
  const address = decodeURIComponent(location.hash.slice(1)), all = STATIC ? [] : await listProjects();
  const known = all.some(p => p.id === address), fresh = !STATIC && /^\/new(\/|$)/.test(address);
  const container = S.catalog.bins.find(b => '/bin/' + b.id === address);
  $('#work').hidden = !known && !fresh;
  $('#detail').hidden = !container;
  $('#catalog').hidden = known || fresh || !!container;
  $('#downloads').hidden = !known;
  if (!STATIC) $('#projects').value = known ? address : '';
  if (known && S.project?.id === address) return;  // the page has just made it
  Object.assign(S, {project:known ? {id:address} : null, stage:'start', panel:null, chosen:null, level:0, photo:null, solid:false, undo:[], more:{}});
  Object.assign(form, {typed:{}, editing:null, bin:address.slice('/new/'.length) || null});
  if (known) {
    await read();
    const {items, photos} = S.project;
    S.stage = items.length && !items.some(i => i.assumed && i.photo) ? 'place' : photos.length ? 'photo' : 'start';
    update();
  } else if (fresh) render();
  else if (container) showBin(S.catalog, container.id, !STATIC && (id => location.hash = '/new/' + id));
  else showCatalog(S.catalog, all, !STATIC);
}
async function listProjects() {
  const all = await op('list_projects'), choice = (id, name) => `<option value="${esc(id)}">${esc(name)}</option>`;
  $('#projects').innerHTML = choice('', all.length ? 'Open an insert' : 'No inserts yet') + all.map(p => choice(p.id, p.name)).join('');
  $('#projects').value = S.project?.id ?? '';
  return all;
}
// The project starts with its first object.
async function begin() {
  if (S.project) return;
  const name = 'Insert, ' + new Date().toLocaleDateString('en', {day:'numeric', month:'short'});
  const {id} = await op('create_project', {name, ...(form.bin && {bin:form.bin})});
  await op('update_project', {project:id, label:LABEL});
  history.replaceState(null, '', '#' + id);
  S.project = {id};
  await listProjects();
  await read();
}
// An agent may be working on the same project, so follow its changes.
setInterval(async () => {
  const waits = () => STATIC || !S.project || busy() || dragging() || document.hidden || $('#dialog').open || document.activeElement?.matches('#work input');
  if (waits()) return;
  const all = await ask('list_projects') ?? [], live = all.find(p => p.id === S.project?.id);
  if (all.length !== $('#projects').options.length - 1) listProjects();
  if (live && live.rev !== S.project.rev && !waits()) refresh();
}, 1500);

// --- drawing ---
async function refresh() {
  await read();
  update();
}
onRefresh(refresh);
function update() {
  const {items, photos} = S.project;
  if (!items.some(i => i.id === S.chosen)) S.chosen = null;
  if (!photos.some(p => p.id === S.photo)) S.photo = photos.at(-1)?.id ?? null;
  if (!items.length && S.stage === 'place') S.stage = photos.length ? 'photo' : 'start';
  render();
  extras();
}
// What takes the server a while and changes rarely: the containers that hold everything, the parts for each printer, and the ways to stand
async function extras() {
  const p = S.project, all = kinds();
  if (S.stage !== 'place' || !all.length) return;
  const key = JSON.stringify([p.id, p.bin, p.tub, p.bed, p.fit, p.label, p.notches, p.spacing, p.views.length, all.map(({item:i}) => [i.outline, i.thickness, i.clearance])]);
  if (S.more.key === key) return;
  const more = S.more = {key, bins:S.more.bins, parts:S.more.parts};
  Object.assign(more, await ask('choices', {project:p.id}));
  if (more === S.more) render();
  if (!all[0].item.sizes || all.length > 1 || p.views.length > 1) return;
  more.ways = await ask('ways', {project:p.id});
  if (more === S.more) render();
}

// Replaces a part of the page and keeps the field that a person is typing in.
function fill(box, html, anew) {
  if (!anew && box.innerHTML && box.last === html) return;
  const active = box.contains(document.activeElement) && document.activeElement, open = [...box.querySelectorAll('details[open]')].map(d => d.dataset.open), {scrollTop} = box;
  box.last = html;
  box.innerHTML = html;
  for (const d of box.querySelectorAll('details')) d.open = open.includes(d.dataset.open);
  box.scrollTop = scrollTop;
  const [key, value] = active ? Object.entries(active.dataset)[0] ?? [] : [];
  const same = key && [...box.querySelectorAll('input, select, button')].find(e => e.dataset[key] === value);
  if (!same) return;
  if (same.type === 'text' || same.type === 'number') same.value = active.value;
  same.focus();
}

function render(anew = false) {
  const p = S.project, {stage, panel} = S;
  if (p?.views) {
    const level = p.views.findIndex(v => v.cuts.some(c => c.item.id === S.chosen));
    S.level = level >= 0 ? level : Math.min(S.level, p.views.length - 1);
  }
  const place = stage === 'place', photo = stage === 'photo';
  if (photo && !photoReady()) T.tool = 'corners';
  $('#work').dataset.stage = stage;
  const shown = {'#left':photo || place, '#downloads':place, '#step2':place, '#more':place, '#status':place && !panel, '#title':p,
    '#plan':place && !panel && !S.solid, '#solid':place && !panel && S.solid, '#photo':photo, '#panel':!photo && !(place && !panel)};
  for (const id in shown) $(id).toggleAttribute('hidden', !shown[id]);
  fill($('#things'), things());
  fill($('.options'), options());
  fill($('#hint'), hint());
  if (p && document.activeElement !== $('#title')) $('#title').value = p.name;
  if (photo) return drawPhoto();
  if (stage === 'start') return fill($('#panel'), start());
  if (stage === 'size') return fill($('#panel'), sizes(form.body, form.typed), anew);
  $('#where').innerHTML = whereCard();
  $('#where').setAttribute('aria-expanded', panel === 'bin');
  $('#sources').href = '#/bin/' + p.bin;
  const settingsOf = (name, picture, text) => `<button class="pic" data-panel="${name}" aria-pressed="${panel === name}">${picture}<span>${text}</span></button>`;
  $('#more').innerHTML = settingsOf('adjust', icon.insert('slot', true, 4.1), 'Adjust') + settingsOf('printer', printerIcon(1.35), `${esc(printerName())}, ${p.nozzle}`);
  if (panel) return fill($('#panel'), PANELS[panel](), anew);
  fill($('#status'), status());
  if (S.solid) solid(); else plan();
}
const photoReady = () => S.project.photos.find(ph => ph.id === S.photo)?.calibration;
new ResizeObserver(() => { if (!$('#work').hidden && !dragging() && (S.project?.views || S.stage === 'size')) render(); }).observe($('#stage'));

// The insert in 3D, in its container while that still has its catalog dimensions
let model;
function solid() {
  const p = S.project, b = bin(), t = p.tub, f = FAMILIES[b.family], box = $('#solid'), key = p.id + p.rev, place = p.id + p.bin;
  if (model?.key === key) return model.figure.view.redraw();
  const asBuilt = Object.keys(b.tub).every(k => JSON.stringify(b.tub[k]) === JSON.stringify(t[k]));
  const parts = [...(asBuilt ? partsOf(b, f) : []), insertPart(`files/${p.id}/insert.stl?rev=${p.rev}`, f)];
  if (model?.place === place) {
    model.key = key;
    return model.figure.show(parts);
  }
  model?.figure.dispose();
  const top = p.views.at(-1), rise = top.base + top.tall + (p.views.length > 1 ? 25 : 0), wide = t.width + t.depth;
  const k = Math.min(box.clientWidth / wide * 1.1, box.clientHeight / (wide * .42 + (t.height + rise) * .85));
  const figure = new Figure(box, {view:new View(), parts, size:[t.width, t.depth, t.height], k, rise, labels:false, wheel:true});
  figure.lift = rise * 1.15;
  model = {key, place, figure};
}

// --- steps ---
async function placeAll() {
  Object.assign(S, {stage:'place', panel:null, chosen:null});
  reset();
  await arrange(true);
}
async function placeSize() {
  const {shape, fields} = BODIES[form.body], values = Object.fromEntries(fields.map(([, key]) => [key, +form.typed[key]]));
  const empty = Object.keys(values).find(key => !(values[key] > 0));
  if (empty) {
    $(`[data-size="${empty}"]`).focus();
    return toast('Type every size first.');
  }
  try {
    await begin();
    const p = S.project, {id} = p, old = kinds().find(k => k.item.id === form.editing), others = p.items.length - (old?.all.length ?? 0);
    const full = !others && (!old || p.fill);  // the first kind of object fills the container
    if (old) {
      await op('set_count', {project:id, item:old.item.id, count:1});
      await op('remove_item', {project:id, item:old.item.id});
    }
    const {added} = await op('add_shape', {project:id, name:'Object', shape, ...values, count:full ? 1 : old?.all.length ?? 1});
    Object.assign(form, {editing:null, typed:{}});
    S.stage = 'place';
    if (!full) return await placeAll();
    await op('arrange', {project:id}, 'Choosing the container…');
    await change(['set_count', {item:added, count:'fit'}, 'Counting how many fit…']);
  } catch {
    if (S.project) refresh();
  }
}
async function save(part, format) {
  const {id} = S.project, r = await op('export', {project:id, part, format}, 'Building…').catch(() => null);
  if (!r) return;
  const a = document.createElement('a');
  a.href = `files/${id}/${r.path.split(/[\\/]/).at(-1)}`;
  a.download = '';
  a.click();
  if (part !== 'insert' || format !== '3mf') return;
  S.saved = r;
  toggle('done');
}
function toggle(panel) {
  S.panel = S.panel === panel ? null : panel;
  render(true);
  $('#panel').scrollTop = 0;
  if (narrow()) $('#work main').scrollIntoView();
}
function askNumber(title, label, note) {
  const d = $('#dialog');
  d.firstElementChild.innerHTML = `<h2>${title}</h2><label>${label}<input name="v" type="number" step="any" min="0.1" required></label><p class="note">${note}</p>
    <div class="row"><button class="main" value="ok">OK</button><button value="no" formnovalidate>Cancel</button></div>`;
  d.returnValue = '';
  d.showModal();
  return new Promise(done => d.onclose = () => done(d.returnValue === 'ok' ? +d.querySelector('input').value : null));
}

// --- commands: each button names one in its data attribute ---
const show = changes => { Object.assign(S, changes); render(); };
const kindOf = id => kinds().find(k => k.item.id === id);
const chosenIn = id => kindOf(id).all.some(i => i.id === S.chosen);
const update_item = (item, changes) => ['update_item', {item, ...changes}];

const DO = {
  // adding objects
  photo:() => $('#file').click(),
  size:() => {
    Object.assign(form, {editing:null, typed:{}});
    Object.assign(S, {stage:'size', panel:null});
    render(true);
  },
  body:body => { form.body = body; render(true); },
  cancel:() => { form.editing = null; show({stage:'place'}); },
  async place() {
    if (S.stage === 'size') return placeSize();
    const unknown = await withoutHeight();
    if (!unknown) return placeAll();
    render();
    $(`[data-high="${unknown.id}"]`).focus();
    toast('Type the height of every object first.');
  },
  back:stage => {
    if (stage === 'size') {
      const {id, sizes:[shape, length, width, thickness]} = S.project.items[0];
      Object.assign(form, {editing:id, body:Object.keys(BODIES).find(k => BODIES[k].shape === shape), typed:{length, width, thickness}});
    }
    Object.assign(S, {stage, chosen:null});
    render(true);
  },
  // the objects
  thing:id => show({chosen:chosenIn(id) ? null : id}),
  find:id => show({chosen:id}),
  remove:id => change(...(kindOf(id).all.length > 1 ? [['set_count', {item:id, count:1}]] : []), ['remove_item', {item:id}]),
  profile:(profile, {of}) => change(update_item(of, {profile, every:true})),
  async simple(on, {of}) {
    remember();
    await change(update_item(of, {simple:on === '1', every:true}));
    if (faulty()) arrange();
  },
  fill:id => change(['set_count', {item:id, count:'fit'}, 'Counting how many fit…']),
  async some(id) {
    if (!S.project.fill) return;
    await change(['set_count', {item:id, count:S.project.items.length}]);
    $('[data-count]')?.select();
  },
  stands:stands => change(update_item(S.project.items[0].id, {stands}), ['arrange', {}, 'Laying it out…']),
  // the photo
  show:photo => { reset(); show({photo, chosen:null}); },
  tool:tool => { useTool(tool); render(); },
  cornersOk:useCorners,
  // the plan
  level:n => show({level:+n, chosen:null}),
  undo:goBack,
  arrange:() => { remember(); arrange(); },
  solid:() => show({solid:!S.solid}),
  // the settings
  panel:toggle,
  close:() => toggle(S.panel),
  bin:bin => {
    Object.assign(S, {panel:null, undo:[]});
    change(['update_project', {bin}], ['arrange', {}, 'Laying it out…']);
  },
  nozzle:v => settings({nozzle:+v}),
  printer:printer => settings({printer}),
  extra:key => {
    const p = S.project, {item} = shownCut();
    if (key === 'slot') return change(update_item(item.id, {finger:!item.finger, every:true}));
    if (key === 'labels') return settings({label:p.label ? 0 : LABEL}, true);
    if (key === 'tiers') return settings({tiers:p.views.length > 1 ? 1 : 2}, true);
    settings({[key]:!p[key]});
  },
  auto:() => change(['update_project', {height:'auto', ...(S.project.views.length > 1 && {upper_height:'auto'})}],
    ...kinds().filter(({item:i}) => !i.assumed && !i.auto).map(({item}) => update_item(item.id, {depth:'auto', every:true}))),
  autoSpace:() => settings({spacing:'auto'}, true),
  save:what => what === 'stl' ? save('insert', 'stl') : save('gauge', '3mf'),
  download:() => save('insert', '3mf'),
};
const run = button => {
  for (const key in button.dataset) if (DO[key]) return DO[key](button.dataset[key], button.dataset);
};
$('#downloads').onclick = e => run(e.target);
$('#work').onclick = e => {
  const {name} = e.target.dataset;
  if (name && S.stage === 'place' && !S.panel && !chosenIn(name)) show({chosen:name});
  if (e.target.closest('input, select, summary, a')) return;
  const button = e.target.closest('button, [data-thing], [data-find]');
  if (!button) return;
  if (button.closest('form')) e.preventDefault();
  run(button);
};
$('#work').addEventListener('submit', e => { e.preventDefault(); placeSize(); });

// --- fields: each names what it sets in its data attribute ---
const SET = {
  paper:choosePaper,
  name:(name, item) => change(update_item(item, {name:name || 'Object', every:true})),
  high:(thickness, item) => thickness > 0 && change(update_item(item, {thickness, every:true})),
  count:(count, item) => count > 0 && change(['set_count', {item, count:Math.round(count)}, 'Laying it out…']),
  bed:(size, axis) => size && settings({bed:S.project.bed.map((old, n) => n === +axis ? size : old)}),
  set:(value, name) => {
    const {item} = shownCut(), [scope, key] = name.split('.'), p = S.project;
    document.activeElement?.blur();
    if (scope === 'i' || scope === 'p') {  // of all equal items, or of this one
      remember();
      const to = value ?? (key === 'depth' ? 'auto' : undefined);
      return change(update_item(item.id, {[key]:to, ...(scope === 'i' && {every:true})}), ...(key === 'tier' ? [['arrange']] : []));
    }
    if (scope === 'm') return trace({photo_id:item.photo, replace:item.id, thickness:item.thickness, profile:item.profile, ...item.measured, [key]:value});
    if (name === 'width' || name === 'depth') return value && settings({width:p.tub.width, depth:p.tub.depth, [name]:value});
    settings({[name]:value ?? (name === 'height' || name === 'upper_height' ? 'auto' : undefined)});
  },
};
$('#work').oninput = ({target:t}) => {
  if (t.dataset.size) form.typed[t.dataset.size] = t.value;
  if (t.id !== 'space') return;
  $('#spacepic').innerHTML = spacePicture(+t.value);
  $('#spaceout').textContent = spaceText(t.value);
};
$('#work').onchange = async ({target:t}) => {
  const number = t.value === '' ? undefined : +t.value, value = t.type === 'checkbox' ? t.checked : t.type === 'number' ? number : t.value;
  if (t.id === 'space') return settings({spacing:number}, true);
  if (t.id === 'title') {
    if (value) await change(['update_project', {name:value}]);
    return value && listProjects();
  }
  for (const key in t.dataset) SET[key]?.(value, t.dataset[key]);
};

moveable($('#plan'), id => { if (S.chosen !== id) show({chosen:id}); });
markable(askNumber, render);
addEventListener('keydown', e => {
  if (e.key === 'Escape' && S.panel) return toggle(S.panel);
  const step = {ArrowLeft:[-1, 0], ArrowRight:[1, 0], ArrowUp:[0, 1], ArrowDown:[0, -1]}[e.key];
  if (!step || !S.project || !S.chosen || S.stage !== 'place' || S.panel || S.solid || e.target.matches?.('input, select')) return;
  e.preventDefault();
  nudge(...step);
});
$('#new').onclick = () => location.hash === '#/new' ? route() : location.hash = '/new';
$('#projects').onchange = e => location.hash = e.target.value || '/catalog';
$('#file').onchange = e => {
  const [file] = e.target.files;
  e.target.value = '';
  if (file) addPhoto(file, begin);
};

S.catalog = await fetch('catalog.json').then(r => r.json());
addEventListener('hashchange', route);
await route();
