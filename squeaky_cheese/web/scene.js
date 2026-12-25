// 3D drawings in the manner of a comic print: flat colour, dots for shade, ink lines.
// One WebGL renderer serves every drawing on the page and copies each picture into its own canvas.
import {INK, RED, PAPER} from './lib.js';

let engine;
const load = () => engine ??= (async () => {
  const [T, {STLLoader}, {LineSegments2}, {LineSegmentsGeometry}, {LineMaterial}] = await Promise.all(['three', './vendor/STLLoader.js', './vendor/LineSegments2.js', './vendor/LineSegmentsGeometry.js', './vendor/LineMaterial.js'].map(m => import(m)));
  const r = new T.WebGLRenderer({antialias:true, alpha:true}), scene = new T.Scene(), cam = new T.OrthographicCamera(); r.setClearColor(0, 0); r.autoClear = false; cam.matrixAutoUpdate = false;
  const line = () => new LineMaterial({color:INK}), files = new Map();
  // Faces turned from the light get larger dots. `floor` is flat colour: the space an insert can fill.
  const face = (base, dot, floor) => new T.ShaderMaterial({uniforms:{base:{value:new T.Color(base)}, dot:{value:new T.Color(dot)}, floor:{value:new T.Color(floor || base)}, isTub:{value:!!floor}, pitch:{value:6}}, polygonOffset:true, polygonOffsetFactor:1.5, polygonOffsetUnits:1.5,
    vertexShader:'varying vec3 n, up; varying float h; void main(){ n = normalMatrix * normal; up = normal; h = position.z; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader:`uniform vec3 base, dot, floor; uniform bool isTub; uniform float pitch; varying vec3 n, up; varying float h;
      void main() {
        vec3 c = base, m = normalize(n), l = vec3(-.62, .62, .48); float light = m.x * l.x + m.y * l.y + m.z * l.z;
        if (isTub && up.z > .9 && abs(h) < .05) c = floor;
        else {
          vec2 p = mat2(.7071, .7071, -.7071, .7071) * gl_FragCoord.xy / pitch;
          float d = length(fract(p) - .5), r = .47 * pow(clamp((.75 - light) / 1.25, 0., 1.), .65), w = .75 / pitch;
          if (r > .1) c = mix(dot, c, smoothstep(r - w, r + w, d));
        }
        gl_FragColor = vec4(c, 1.);
        #include <colorspace_fragment>
      }`});
  const get = url => { if (!files.has(url)) files.set(url, new STLLoader().loadAsync(url).then(g => ({g, e:new LineSegmentsGeometry().fromEdgesGeometry(new T.EdgesGeometry(g, 8))}))); return files.get(url); };
  const spare = document.createElement('canvas');
  return {T, r, scene, cam, spare, async part({url, base, dot, floor, lift, fine}) {
    const {g, e} = await get(url), o = new T.Group(); o.add(new T.Mesh(g, face(base, dot, floor)), new LineSegments2(e, line())); o.userData = {lift:!!lift, line:fine ? .9 : 1.6}; return o; }};
})();

export const PRESETS = {round:{az:.62, el:.62}, above:{az:0, el:Math.PI / 2}, front:{az:0, el:0}};
// A camera direction that several drawings can share, so that turning one turns them all.
export class View {
  constructor(at = PRESETS.round) { Object.assign(this, at); this.figures = new Set(); }
  redraw() { this.wait ??= requestAnimationFrame(() => { this.wait = null; for (const f of this.figures) if (f.seen) f.draw(); }); }
  set(az, el) { cancelAnimationFrame(this.move); this.az = az; this.el = Math.max(0, Math.min(Math.PI / 2, el)); this.redraw(); }
  go(name) { const a = {az:Math.atan2(Math.sin(this.az), Math.cos(this.az)), el:this.el}, b = PRESETS[name]; tween(500, t => { this.az = a.az + (b.az - a.az) * t; this.el = a.el + (b.el - a.el) * t; this.redraw(); }, id => this.move = id, this.move); }
}
export function tween(ms, step, id = () => {}, old) {
  cancelAnimationFrame(old); if (matchMedia('(prefers-reduced-motion: reduce)').matches) return step(1);
  const t0 = performance.now(), tick = now => { const t = Math.min(1, (now - t0) / ms); step(1 - (1 - t) ** 3); if (t < 1) id(requestAnimationFrame(tick)); }; id(requestAnimationFrame(tick));
}

// The parts of a container, in its family's colours.
export const partsOf = (b, f, block) => [{url:`catalog/${b.id}/tub.stl`, base:PAPER, dot:f.field, floor:f.field}, ...(b.holders.length ? [{url:`catalog/${b.id}/holders.stl`, base:RED, dot:'#94130a', fine:true}] : []), ...(block ? [insertPart(block, f)] : [])];
export const insertPart = (url, f) => ({url, base:f.field === INK ? '#d6d4c4' : f.field, dot:INK, lift:true});

// One drawing. `size` is [width, depth, height] in mm, `k` pixels per mm, `rise` the room above for a lifted insert.
export class Figure {
  constructor(box, {view, parts, size, k, rise = 0, labels = true, wheel = false}) {
    Object.assign(this, {box, view, size, k, rise, labels, lift:0, seen:false}); const c = this.canvas = document.createElement('canvas'); box.replaceChildren(c); view.figures.add(this);
    new IntersectionObserver(e => { this.seen = e.at(-1).isIntersecting; if (this.seen) view.redraw(); }, {rootMargin:'150px'}).observe(box);
    let from; c.onpointerdown = e => { from = [e.clientX, e.clientY, view.az, view.el]; this.dragged = false; };
    c.onpointermove = e => { if (!from) return; const dx = e.clientX - from[0], dy = e.clientY - from[1]; if (!this.dragged && Math.hypot(dx, dy) > 4) { this.dragged = true; c.setPointerCapture(e.pointerId); } if (this.dragged) view.set(from[2] - dx * .009, from[3] + (e.pointerType === 'mouse' ? dy * .009 : 0)); };
    c.onpointerup = c.onpointercancel = () => from = null; c.onlostpointercapture = () => from = null;
    c.addEventListener('click', e => { if (this.dragged) { e.preventDefault(); e.stopPropagation(); } });
    if (wheel) c.addEventListener('wheel', e => { e.preventDefault(); this.k = Math.max(.1, Math.min(30, this.k * Math.exp(-e.deltaY * .0012))); view.redraw(); }, {passive:false});
    this.ready = this.show(parts);
  }
  async show(parts) { const E = await load(), made = await Promise.all(parts.map(p => E.part(p))); this.E = E; this.group = new E.T.Group(); this.group.add(...made); this.draw(); }
  draw() {
    if (!this.E) return; const {T, r, scene, cam, spare} = this.E, {box, canvas:c, k, view:{az, el}} = this, [w, d, h] = this.size, dpr = Math.min(devicePixelRatio, 2), tall = h + this.rise;
    const fixed = box.dataset.fill !== undefined, S = Math.ceil(Math.hypot(w, d, tall) * k) + 110, W = fixed ? box.clientWidth : S, H = fixed ? box.clientHeight : S, pw = Math.round(W * dpr), ph = Math.round(H * dpr); if (!W || !H) return;
    const right = new T.Vector3(Math.cos(az), Math.sin(az), 0), back = new T.Vector3(Math.sin(az) * Math.cos(el), -Math.cos(az) * Math.cos(el), Math.sin(el)), up = new T.Vector3().crossVectors(back, right), mid = new T.Vector3(0, 0, tall / 2);
    cam.left = -W / 2 / k; cam.right = W / 2 / k; cam.top = H / 2 / k; cam.bottom = -H / 2 / k; cam.near = 1; cam.far = 9000; cam.updateProjectionMatrix();
    cam.matrix.makeBasis(right, up, back).setPosition(mid.clone().addScaledVector(back, 4000)); cam.matrixWorldNeedsUpdate = true;
    const have = r.domElement; if (have.width < pw || have.height < ph) r.setSize(Math.max(have.width, pw), Math.max(have.height, ph), false);
    for (const o of this.group.children) { o.position.z = o.userData.lift ? this.lift : 0; o.children[0].material.uniforms.pitch.value = 5.2 * dpr; o.children[1].material.linewidth = o.userData.line * dpr; }
    scene.clear(); scene.add(this.group); r.setViewport(0, 0, pw, ph); r.setScissor(0, 0, pw, ph); r.setScissorTest(true); r.clear(); r.render(scene, cam);
    if (c.width !== pw || c.height !== ph) { c.width = pw; c.height = ph; } Object.assign(c.style, {width:W + 'px', height:H + 'px'});
    // The silhouette in solid ink, drawn slightly larger underneath, makes the heavy outer line.
    if (spare.width < pw || spare.height < ph) { spare.width = Math.max(spare.width, pw); spare.height = Math.max(spare.height, ph); } const s = spare.getContext('2d'), g = c.getContext('2d'), y0 = have.height - ph, o = 2.2 * dpr;
    s.globalCompositeOperation = 'copy'; s.drawImage(have, 0, y0, pw, ph, 0, 0, pw, ph); s.globalCompositeOperation = 'source-in'; s.fillStyle = INK; s.fillRect(0, 0, pw, ph);
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, pw, ph); for (let n = 0; n < 12; n++) g.drawImage(spare, 0, 0, pw, ph, o * Math.cos(n * Math.PI / 6), o * Math.sin(n * Math.PI / 6), pw, ph); g.drawImage(have, 0, y0, pw, ph, 0, 0, pw, ph);
    if (this.labels) this.dimensions(g, dpr, (x, y, z) => { const p = new T.Vector3(x, y, z).sub(mid); return [W / 2 + p.dot(right) * k, H / 2 - p.dot(up) * k]; });
  }
  // Width, depth and height, each beside the edge it measures. An edge seen end on gets no label.
  dimensions(g, dpr, at) {
    const [w, d, h] = this.size.map(v => v), num = v => String(+v.toFixed(1)); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.font = '16px "ET Book",Palatino,Georgia,serif'; g.fillStyle = INK; g.textBaseline = 'middle'; g.strokeStyle = PAPER; g.lineWidth = 5; g.lineJoin = 'round';
    const O = at(0, 0, h / 2), put = (a, b, size) => { const l = Math.hypot(b[0] - a[0], b[1] - a[1]); if (l < .35 * size * this.k) return; const text = num(size); const m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; let n = [-(b[1] - a[1]) / l, (b[0] - a[0]) / l]; if ((m[0] - O[0]) * n[0] + (m[1] - O[1]) * n[1] < 0) n = [-n[0], -n[1]];
      g.textAlign = n[0] > .35 ? 'left' : n[0] < -.35 ? 'right' : 'center'; const x = m[0] + n[0] * 13, y = m[1] + n[1] * 18; g.strokeText(text, x, y); g.fillText(text, x, y); };
    const low = (p, q) => p[0][1] + p[1][1] > q[0][1] + q[1][1] ? p : q, flat = Math.sin(this.view.el) < .05;
    put(...low([at(-w / 2, -d / 2, 0), at(w / 2, -d / 2, 0)], [at(-w / 2, d / 2, 0), at(w / 2, d / 2, 0)]), w);
    if (!flat || Math.abs(Math.sin(this.view.az)) > .5) put(...low([at(w / 2, -d / 2, 0), at(w / 2, d / 2, 0)], [at(-w / 2, -d / 2, 0), at(-w / 2, d / 2, 0)]), d);
    const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([x, y]) => [at(x * w / 2, y * d / 2, 0), at(x * w / 2, y * d / 2, h)]); put(...corners.reduce((a, b) => b[0][0] > a[0][0] + .5 ? b : a), h);
  }
  dispose() { this.view.figures.delete(this); }
}
