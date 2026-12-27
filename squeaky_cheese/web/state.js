// The insert on the screen: what the server says about it, and what the page adds, such as the object that is chosen.
import {toast} from './lib.js';

export const LABEL = 9;     // height of the label tape in mm
export const USUAL = 7.7;   // the space that the server leaves for a finger if nobody sets another

export const S = {
  project:null,             // null before its first object
  catalog:null,             // the containers
  stage:'start',            // start, size, photo or place
  panel:null,               // bin, adjust, printer or done, drawn over the plan
  chosen:null,              // id of an item
  level:0,                  // the tier on the screen
  photo:null,               // id of the photo on the screen
  solid:false,              // the 3D view instead of the plan
  undo:[],                  // earlier places of the items
  saved:null,               // the answer to the last download
  more:{},                  // answers that take the server a while: bins, parts, ways
};

export const bin = () => S.catalog.bins.find(b => b.id === S.project.bin);
export const view = () => S.project.views[S.level];
export const cutOf = id => view().cuts.find(c => c.item.id === id);
export const shownCut = () => cutOf(S.chosen) ?? view().cuts[0];
export const photoOf = () => S.project?.photos.find(p => p.id === S.photo);
export const faulty = () => S.project.issues.some(i => i.level === 'error');

// Equal objects are one kind, with a number. The server sends equal outlines once, so they are one array.
export function kinds() {
  const found = [];
  for (const i of S.project?.items ?? []) {
    const same = found.find(({item:k}) => ['outline', 'thickness', 'clearance', 'name'].every(key => k[key] === i[key]));
    if (same) same.all.push(i); else found.push({item:i, all:[i]});
  }
  return found;
}

// --- the server ---
let running = 0;
export const busy = () => running > 0;
const post = (name, args) => fetch('api/' + name, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(args)});

// Runs an operation. `working` is shown meanwhile. A fault is shown and thrown.
export async function op(name, args = {}, working) {
  running++;
  if (working) toast(working, true);
  try {
    const answer = await post(name, args), result = await answer.json();
    if (!answer.ok) throw Error(result.error);
    if (working) toast('');
    return result;
  } catch (e) {
    toast(e.message);
    throw e;
  } finally {
    running--;
  }
}
// The same without a message, for what the page asks on its own. Returns undefined after a fault.
export const ask = (name, args = {}) => post(name, args).then(r => r.ok ? r.json() : undefined).catch(() => undefined);

// Reads the project again. Outlines and pockets that several items share come as numbers of a list.
export async function read() {
  const answer = await fetch(`files/${S.project.id}/project.json`);
  if (!answer.ok) return;
  const p = S.project = await answer.json(), byId = {};
  for (const i of p.items) {
    i.outline = p.outlines[i.outline];
    i.seen = p.outlines[i.seen];
    byId[i.id] = i;
  }
  for (const v of p.views) v.cuts = v.cuts.map(c => ({...v.looks[c.look], under:c.under, item:byId[c.item]}));
}

// Where the centre of an item may be at an angle, as rings.
export const places = (item, angle) => fetch(`files/${S.project.id}/places.json?item=${item.id}&angle=${angle}`).then(r => r.ok ? r.json() : []);

// Runs operations on the project one after another, then shows the result. Changes made while others still run wait for them.
// Returns the last result, or nothing after a fault.
let queue = Promise.resolve();
export const queued = () => queue;
export let refresh;
export const onRefresh = f => refresh = f;
export const change = (...ops) => queue = queue.then(async () => {
  let result;
  try {
    for (const [name, args, working] of ops) result = await op(name, {project:S.project.id, ...args}, working);
  } catch { result = undefined; }
  await refresh();
  return result;
});
export const arrange = (keep = false) => change(['arrange', {keep}, 'Laying it out…']);
// After a setting that moves walls, seams or labels, the objects are laid out again if they no longer fit, or if there may be room for more.
export async function settings(args, always) {
  await change(['update_project', args]);
  if (S.project.items.length && (always || S.project.fill || faulty())) await arrange();
}

// --- undo ---
const PLACE = ['x', 'y', 'angle', 'grip'];
export function remember() {
  S.undo = [...S.undo, S.project.items.map(i => Object.fromEntries(['id', ...PLACE].map(k => [k, i[k]])))].slice(-30);
}
export function goBack() {
  const moved = S.undo.pop().filter(old => {
    const now = S.project.items.find(i => i.id === old.id);
    return now && PLACE.some(k => old[k] !== now[k]);
  });
  return change(...moved.map(({id, x, y, angle, grip}) => ['update_item', {item:id, x, y, angle, grip:grip ?? 'auto'}]));
}
