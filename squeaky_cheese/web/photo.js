// The photo of the objects: outlines to check, boxes to drag around what was missed, and the corners of the paper.
import {$, el, path, toast, RED} from './lib.js';
import {S, change, kinds, op, photoOf, queued, refresh} from './state.js';

const TRACE = '#00a651', MARK = '#1546b0';
const TRACING = 'Finding the outlines… The first time, this also downloads the 180 MB outline model.';
// tool: box draws a box around an object, yes and no add to and cut from an outline, corners moves the corners of the paper.
export const T = {tool:'box', paper:localStorage.paper ?? 'letter'};
let points = {yes:[], no:[]}, corners = null, drag = null, resting;
export const reset = () => { T.tool = 'box'; corners = null; };

const svg = () => $('#photo');
const onPhoto = () => kinds().filter(k => k.item.photo === S.photo);
export const trace = args => change(['trace', {photo_id:S.photo, ...args}, TRACING]);

export async function addPhoto(file, start) {
  const data_url = await new Promise((done, fail) => {
    const r = new FileReader();
    r.onload = () => done(r.result);
    r.onerror = fail;
    r.readAsDataURL(file);
  });
  try {
    await start();
    S.photo = (await op('add_photo', {project:S.project.id, data_url, paper:T.paper}, 'Finding the paper…')).photo;
  } catch {
    return S.project && refresh();
  }
  Object.assign(S, {stage:'photo', panel:null, chosen:null});
  reset();
  await refresh();
  if (photoOf().calibration && T.paper !== 'none') await trace();
}

export function choosePaper(paper) {
  localStorage.paper = T.paper = paper;
  const ph = photoOf();
  if (T.tool === 'corners' || !ph) return;
  change(['calibrate_photo', {photo_id:S.photo, paper, ...(paper !== 'none' && ph.corners && {corners:ph.corners})}, 'Changing the scale…']);
}

export async function useCorners() {
  const first = !photoOf().calibration, paper = $('[data-paper]').value, args = {photo_id:S.photo, paper, ...(paper !== 'none' && {corners})};
  reset();
  const done = await change(['calibrate_photo', args, 'Flattening the photo…']);
  if (done && first && paper !== 'none') trace();
}

export function useTool(tool) {
  const found = onPhoto();
  if (tool === 'corners') corners = null;
  else if (!found.some(k => k.item.id === S.chosen)) {
    if (found.length !== 1) return toast('Click the outline that you want to change first.');
    S.chosen = found[0].item.id;
  }
  T.tool = T.tool === tool ? 'box' : tool;
}

export function drawPhoto() {
  const ph = photoOf(), s = svg();
  s.replaceChildren();
  if (!ph) return;
  if (T.tool === 'corners') return drawCorners(ph);
  const [w, h] = ph.sheet, margin = 20, version = encodeURIComponent(JSON.stringify([ph.corners, ph.sheet]));
  s.setAttribute('viewBox', `${-margin} ${-margin} ${w + 2 * margin} ${h + 2 * margin}`);
  el('image', {href:`files/${S.project.id}/${ph.id}-flat.jpg?r=${version}`, x:-margin, y:-margin, width:w + 2 * margin, height:h + 2 * margin}, s);
  if (ph.calibration.paper !== 'none') el('rect', {width:w, height:h, fill:'none', stroke:MARK, 'stroke-width':.5}, s);
  for (const {item} of onPhoto()) {
    const chosen = item.id === S.chosen;
    el('path', {d:path([item.seen]), fill:chosen ? TRACE + '33' : 'transparent', stroke:TRACE, 'stroke-width':chosen ? 1.6 : 1.1, 'data-item':item.id, style:'cursor:pointer'}, s);
  }
  for (const [kind, colour] of [['yes', TRACE], ['no', RED]])
    for (const [cx, cy] of points[kind]) el('circle', {cx, cy, r:1.6, fill:colour, stroke:'#fff', 'stroke-width':.4}, s);
}

function drawCorners(ph) {
  const [w, h] = ph.size, r = Math.max(w, h) / 60, guess = [[.2, .2], [.8, .2], [.8, .8], [.2, .8]].map(([x, y]) => [x * w, y * h]);
  corners ??= (ph.corners || guess).map(c => [...c]);
  svg().setAttribute('viewBox', `0 0 ${w} ${h}`);
  el('image', {href:`files/${S.project.id}/${ph.id}.jpg`, width:w, height:h}, svg());
  el('path', {d:path([corners]), fill:'none', stroke:MARK, 'stroke-width':r / 5}, svg());
  corners.forEach(([cx, cy], n) => el('circle', {cx, cy, r, fill:MARK + '33', stroke:MARK, 'stroke-width':r / 5, 'data-corner':n, style:'cursor:move'}, svg()));
}

const at = e => {
  const m = svg().getScreenCTM().inverse();
  return [e.clientX * m.a + m.e, e.clientY * m.d + m.f];
};
const around = (p, q) => [Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.max(p[0], q[0]), Math.max(p[1], q[1])];

// `ask` asks the person for a number, `render` draws the page again.
export function markable(ask, render) {
  svg().onpointerdown = e => {
    const from = at(e), {item, corner} = e.target.dataset;
    svg().setPointerCapture(e.pointerId);
    if (T.tool === 'corners') {
      if (corner !== undefined) drag = {corner:+corner};
    } else if (T.tool === 'box') {
      drag = {from, item, rect:el('rect', {fill:MARK + '1a', stroke:MARK, 'stroke-width':.5, 'stroke-dasharray':'2 1'}, svg())};
    } else {
      points[T.tool].push(from);
      render();
      clearTimeout(resting);
      resting = setTimeout(refine, 700);
    }
  };
  svg().onpointermove = e => {
    if (!drag) return;
    if (drag.corner !== undefined) {
      corners[drag.corner] = at(e);
      return drawPhoto();
    }
    const [x, y, x1, y1] = drag.box = around(drag.from, at(e));
    for (const [k, v] of Object.entries({x, y, width:x1 - x, height:y1 - y})) drag.rect.setAttribute(k, v);
  };
  svg().onpointerup = () => {
    const d = drag;
    drag = null;
    if (!d?.rect) return;
    d.rect.remove();
    if (d.box && d.box[2] - d.box[0] > 3 && d.box[3] - d.box[1] > 3) return traceBox(d.box, ask, render);
    S.chosen = d.item === S.chosen ? null : d.item ?? null;
    render();
  };
}

async function traceBox(box, ask, render) {
  let length;
  if (photoOf().calibration.paper === 'none') {
    length = await ask('How long is it?', 'Length, mm', 'Without paper in the photo, the length sets the scale.');
    if (!length) return;
  }
  const done = await trace({box, ...(length && {length})});
  if (done) S.chosen = done.traced[0].id;
  render();
}

function refine() {
  const i = S.project.items.find(i => i.id === S.chosen), {yes, no} = points;
  points = {yes:[], no:[]};
  change(['trace', {photo_id:S.photo, replace:i.id, ...(!i.assumed && {thickness:i.thickness}), profile:i.profile, foreground:yes, background:no, ...i.measured}, 'Changing the outline…']);
}

// The first object without a height, after everything that was typed has reached the server.
export async function withoutHeight() {
  document.activeElement?.blur();
  await queued();
  const item = S.project.items.find(i => i.assumed && i.photo);
  if (item) S.photo = item.photo;
  return item;
}
