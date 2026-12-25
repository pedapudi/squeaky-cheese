// Shared by the catalog and the insert designer.
export const $ = s => document.querySelector(s);
export const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;'}[c]));
export const path = rings => rings.map(r => 'M' + r.map(p => p[0].toFixed(2) + ' ' + p[1].toFixed(2)).join('L') + 'Z').join('');
export const mm = v => String(+(+v).toFixed(1)).replace('-', '−');
export const el = (tag, attrs, parent) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent?.append(e); return e; };

// Flat colour fields, one per family. A pocket is drawn in `cut` with contour lines in the field's colour.
export const FAMILIES = {
  'Organizer bins': {field:'#f7b500', on:'#111', cut:'#111', scale:1.4, note:'The loose bins that come inside the organizers. The first inserts were designed for these.'},
  'Drawers': {field:'#1546b0', on:'#fffff8', cut:'#111', scale:.62, note:'One drawer each. The separators slide between paired fins on all four walls.'},
  'Organizers': {field:'#00734f', on:'#fffff8', cut:'#111', scale:.62, note:'The cases themselves, with the loose bins taken out.'},
  'Tool boxes': {field:'#111', on:'#fffff8', cut:'#fffff8', scale:.36, note:'Large interiors. Only rounded sizes are published, so measure before printing.'},
};
export const RED = '#dd2a1b', INK = '#111';

// The interior seen from the side: floor, lean, rim. Returns SVG path data with z up.
const profile = (t, half = t.width / 2) => { const a = half - t.bevel_run, r = t.bevel_rise; return `M${-half} ${t.height}L${-half} ${r}L${-a} 0L${a} 0L${half} ${r}L${half} ${t.height}`; };
// The same outline cut off at height h, closed, moved in by g.
const filled = (t, h, g = 0) => { const half = t.width / 2 - g, a = half - t.bevel_run, r = Math.min(t.bevel_rise, h), at = t.bevel_rise ? half - t.bevel_run * (1 - r / t.bevel_rise) : half; return `M${-at} ${h}L${-at} ${r}L${-a} 0L${a} 0L${at} ${r}L${at} ${h}Z`; };
export const holderRects = (holders, side) => holders.map(([, p, s]) => `<rect x="${p[0]}" y="${p[side ? 2 : 1]}" width="${s[0]}" height="${s[side ? 2 : 1]}"/>`).join('');

// Side view: the space for an insert up to height h in colour, holders in red, walls and floor as a line.
let clips = 0;
export const sideView = (t, holders, h, colour, line, gap = 0, inside = '') => { const id = 'c' + ++clips; return `<clipPath id="${id}"><path d="${filled(t, t.height)}"/></clipPath><path d="${filled(t, h, gap)}" fill="${colour}"/><g fill="${RED}" clip-path="url(#${id})">${holderRects(holders, true)}</g>${inside}<path d="${profile(t)}" ${line}/>`; };

let three;
const load = () => three ??= Promise.all([import('three'), import('/web/vendor/OrbitControls.js'), import('/web/vendor/STLLoader.js')]);
// An orbiting view of STL files: await (await viewer(box)).show([{url, color}], size, keepCamera)
export async function viewer(box) {
  const [T, {OrbitControls}, {STLLoader}] = await load();
  const r = new T.WebGLRenderer({antialias:true}), scene = new T.Scene(), cam = new T.PerspectiveCamera(28, 1, 1, 9000), group = new T.Group();
  scene.background = new T.Color('#fffff8'); cam.up.set(0, 0, 1); scene.add(group, new T.HemisphereLight('#fff', '#b9b7aa', 2.6)); const sun = new T.DirectionalLight('#fff', 1.5); sun.position.set(-1, -2, 3); scene.add(sun);
  box.replaceChildren(r.domElement); const ctl = new OrbitControls(cam, r.domElement);
  const paint = () => { const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return; r.setPixelRatio(devicePixelRatio); r.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix(); r.render(scene, cam); };
  ctl.addEventListener('change', paint); const ro = new ResizeObserver(paint); ro.observe(box);
  let turn = 0;
  return {paint, dispose() { ro.disconnect(); r.dispose(); }, async show(parts, size, keep) {
    const mine = ++turn, meshes = await Promise.all(parts.map(p => new STLLoader().loadAsync(p.url))); if (mine !== turn) return;
    for (const old of group.children) { old.geometry.dispose(); old.material.dispose(); } group.clear();
    meshes.forEach((g, n) => { g.computeVertexNormals(); group.add(new T.Mesh(g, new T.MeshLambertMaterial({color:parts[n].color, flatShading:true, polygonOffset:true, polygonOffsetFactor:1, polygonOffsetUnits:1})), new T.LineSegments(new T.EdgesGeometry(g, 25), new T.LineBasicMaterial({color:parts[n].line || INK}))); });
    if (!keep) { const s = Math.hypot(...size) * 1.15; cam.position.set(-s * .75, -s * 1.25, s * 1.35); ctl.target.set(0, 0, size[2] / 3); ctl.update(); } paint();
  }};
}
