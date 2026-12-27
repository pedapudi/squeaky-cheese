// Pictures of the Packout products, drawn from their outside sizes in cm. The space that the insert fills is yellow.
// One projection for all: fronts keep their true shape, and depth runs up and to the right.
export const icon = (() => {
  const INK='#111', PAPER='#fffdf5', LIT='#f7b500', GREY='#cfcabb';
  const at = (x,y,z) => [x+.36*y, -(z+.42*y)].map(v=>+v.toFixed(2));
  let box, clips=0;
  const face = (pts, fill, extra='') => { const q=pts.map(p=>at(...p)); for (const [x,y] of q) box=[Math.min(box[0],x),Math.min(box[1],y),Math.max(box[2],x),Math.max(box[3],y)]; return `<path d="M${q.map(p=>p.join(' ')).join('L')}Z" fill="${fill}" ${extra}/>`; };
  const line = (pts, extra='') => face(pts,'none',extra).replace('Z"','"');
  const front = (x,y,z,w,h,fill,e) => face([[x,y,z],[x+w,y,z],[x+w,y,z+h],[x,y,z+h]],fill,e);
  const side = (x,y,z,d,h,fill,e) => face([[x,y,z],[x,y+d,z],[x,y+d,z+h],[x,y,z+h]],fill,e);
  const flat = (x,y,z,w,d,fill,e) => face([[x,y,z],[x+w,y,z],[x+w,y+d,z],[x,y+d,z]],fill,e);
  const solid = (x,y,z,w,d,h,top=PAPER) => front(x,y,z,w,h,PAPER)+side(x+w,y,z,d,h,PAPER)+side(x+w,y,z,d,h,'url(#shade)')+flat(x,y,z+h,w,d,top);
  // An opening in a top at height z, with the inside walls and the floor that show through it
  const hole = (x,y,z,w,d,deep,lit) => { const id='o'+ ++clips, q=[[x,y,z],[x+w,y,z],[x+w,y+d,z],[x,y+d,z]].map(p=>at(...p).join(' ')).join('L'), f=z-deep, keep=box;
    const inside=front(x,y+d,f,w,deep,lit?LIT:PAPER)+side(x,y,f,d,deep,lit?LIT:PAPER)+(lit?side(x,y,f,d,deep,'url(#shade)'):'')+flat(x,y,f,w,d,lit?LIT:PAPER); box=keep;
    return `<clipPath id="${id}"><path d="M${q}Z"/></clipPath><g clip-path="url(#${id})">${inside}</g>`+flat(x,y,z,w,d,'none'); };
  const thin='stroke-width="1"', pads=(x,y,z,w,d,nx,ny)=>{ let s=''; for (let i=0;i<nx;i++) for (let j=0;j<ny;j++) s+=flat(x+w*(i+.2)/nx,y+d*(j+.2)/ny,z,w*.6/nx,d*.6/ny,'none',`stroke="${PAPER}" ${thin}`); return s; };
  const latch=(x,z,h)=>front(x,0,z,3.4,h,INK), grip=(x,z,w)=>front(x,0,z,w,2.2,INK);
  const wheel=(x,y,r)=>{ const ring=(x,r)=>Array.from({length:28},(_,k)=>[x,y+r*Math.cos(k*Math.PI/14),r+r*Math.sin(k*Math.PI/14)+(R-r)]), R=r; return face(ring(x,r),INK)+face(ring(x+3,r),INK)+face(ring(x+3,r*.5),PAPER)+face(ring(x+3,r*.16),INK); };

  const drawers = (heights, out) => { const W=56.4,D=41.4,H=36.3,pull=25, total=heights.reduce((a,b)=>a+b), room=26.5; let s=solid(0,0,0,W,D,H-5)+front(-.6,-.6,H-5,W+1.2,5,INK)+side(W+.6,-.6,H-5,D+1.2,5,INK)+flat(-.6,-.6,H,W+1.2,D+1.2,INK)+pads(2,2,H,W-4,D-4,4,3), z=H-6.2, last='';
    heights.forEach((h,k)=>{ const t=room*h/total, y=k===out?-pull:0, f=front(4,y,z-t+.8,W-8,t-.8,PAPER)+front(W/2-9,y,z-Math.min(3.6,t*.55),18,1.5,INK); z-=t;
      if (k===out) last=side(W-4,-pull,z+.8,pull,t-.8,PAPER)+side(W-4,-pull,z+.8,pull,t-.8,'url(#shade)')+flat(4,-pull,z+t,W-8,pull,PAPER)+hole(6,-pull+2,z+t,W-12,pull-2,t-1.6,true)+f; else s+=f; });
    return s+last; };
  const organizer = (W,D,H,cells,lit,deep) => solid(0,0,0,W,D,H)+[...cells.keys()].sort((a,b)=>cells[b][1]-cells[a][1]).map(k=>hole(...cells[k].slice(0,2),H,...cells[k].slice(2),deep,k===lit)).join('')+(W>30?[W*.2,W*.8-3.4]:[1.6,W-5]).map(x=>latch(x,H*.35,H*.5)).join('')+grip(W/2-4,H*.3,8);
  const bins=[[2.3,24.4,20.3,10.1],[2.3,14.2,10,10],[12.6,14.2,10,10],[2.3,4,10,10],[12.6,4,10,10]], half=[2.3,24.4,10.1,10.1];
  const toolbox = (W,D,H,{lid=true,wheels=0,wall=2.2,deep=H-2,two=true,crate=false,bar=false}={}) => { const up=D*.62; let s='';
    if (lid) s+=face([[0,D,H],[W,D,H],[W,D+3,H+up],[0,D+3,H+up]],INK)+face([[W,D,H],[W+2.4,D+3,H+1],[W+2.4,D+6,H+up],[W,D+3,H+up]],INK)+[.08,.38,.68].map(k=>face([[W*k,D+.6,H+up*.2],[W*(k+.24),D+.6,H+up*.2],[W*(k+.24),D+2.4,H+up*.84],[W*k,D+2.4,H+up*.84]],'none',`stroke="${PAPER}" ${thin}`)).join('');
    if (bar) s+=line([[0,D*.86,H*.75],[-20,D*.86,H*.86],[-20,D*.14,H*.86],[0,D*.14,H*.75]],'stroke-width="3.5"');
    s+=solid(0,0,0,W,D,H)+hole(wall,wall,H,W-2*wall,D-2*wall,deep,true);
    if (crate) s+=front(W/2-7,0,H*.68,14,H*.17,INK)+[.12,.3,.7,.88].map(k=>line([[W*k,0,0],[W*k,0,H*.6]],thin)).join('')+line([[0,0,H*.6],[W,0,H*.6],[W,D,H*.6]],thin);
    else s+=(two?[W*.2,W*.8-3.4]:[W/2-1.7]).map(x=>latch(x,H-Math.min(8,H*.5),Math.min(7,H*.42))).join('')+(two?grip(W/2-6,Math.max(1.5,H*.25),12):grip(W/2-3,H*.12,6));
    if (wheels) s+=wheel(W,D-wheels*.7,wheels);
    return s; };
  const PICTURES = {
    'low-profile-small':[()=>organizer(24.9,41.1,6.4,bins.map(([x,y,w,d])=>[x,y+1,w,d]),3,4.3)], 'low-profile-large':[()=>organizer(24.9,41.1,6.4,bins.map(([x,y,w,d])=>[x,y+1,w,d]),0,4.3)], 'low-profile-large-half':[()=>organizer(24.9,41.1,6.4,[...bins,half].map(([x,y,w,d])=>[x,y+1,w,d]),5,4.3)],
    'organizer-small':[()=>organizer(24.9,38.6,11.7,bins,3,9.6)], 'organizer-large':[()=>organizer(24.9,38.6,11.7,bins,0,9.6)], 'organizer-large-half':[()=>organizer(24.9,38.6,11.7,[...bins,half],5,9.6)],
    'drawer-4':[()=>drawers([5.8,5.8,5.8,5.8],1),()=>drawers([5.8,5.8,12.7],1)], 'drawer-3':[()=>drawers([7.6,7.6,7.6],1)], 'drawer-2':[()=>drawers([12.7,12.7],1),()=>drawers([5.8,5.8,12.7],2)],
    'low-profile-half':[()=>organizer(50,41.4,6.4,[[2.3,5,21.8,30.5],[25.9,5,21.8,30.5]],0,4.3)], 'organizer-half':[()=>organizer(50,38.6,11.7,[[2.3,4,21.8,30.5],[25.9,4,21.8,30.5]],0,9.6)],
    'deep-organizer-front':[()=>organizer(50,38.6,17.8,[[2.2,4,45.7,20.2],[2.2,24.8,45.7,9]],0,15)], 'deep-organizer-back':[()=>organizer(50,38.6,17.8,[[2.2,4,45.7,20.2],[2.2,24.8,45.7,9]],1,15)],
    'tool-case':[()=>toolbox(52.6,38.6,11.5)], 'tool-box':[()=>toolbox(56.1,41.1,12.5)], 'large-tool-box':[()=>toolbox(56.1,41.1,23.5)], 'xl-tool-box':[()=>toolbox(55.4,41.1,37),()=>toolbox(56.1,44,37,{wheels:11.5})],
    'compact-tool-box':[()=>toolbox(24.9,41.1,28,{two:false})], 'crate':[()=>toolbox(47.5,38.9,25.1,{lid:false,crate:true})], 'rolling-tool-chest':[()=>toolbox(90,58,33,{wheels:11.5,bar:true,wall:3})],
  };
  // An arrow for a size, and pictures of the two ways to add an object
  const arrow = (p,q,head=1.5) => { const [a,b]=[at(...p),at(...q)], t=Math.atan2(b[1]-a[1],b[0]-a[0]), tip=([x,y],t)=>`M${x-head*Math.cos(t-.5)} ${y-head*Math.sin(t-.5)}L${x} ${y}L${x-head*Math.cos(t+.5)} ${y-head*Math.sin(t+.5)}`; line([p,q]); return `<path d="M${a.join(' ')}L${b.join(' ')}${tip(b,t)}${tip(a,t+Math.PI)}" fill="none" stroke-width="2"/>`; };
  // A body between two equal faces: its silhouette is the convex hull of both
  const body = (a,b) => { const p=[...a,...b].map(q=>[q,at(...q)]).sort((m,n)=>m[1][0]-n[1][0]||m[1][1]-n[1][1]), half=l=>l.reduce((h,q)=>{ while(h.length>1&&(h.at(-1)[1][0]-h.at(-2)[1][0])*(q[1][1]-h.at(-2)[1][1])-(h.at(-1)[1][1]-h.at(-2)[1][1])*(q[1][0]-h.at(-2)[1][0])<=0) h.pop(); return [...h,q]; },[]).slice(0,-1); return face([...half(p),...half(p.reverse())].map(q=>q[0]),PAPER)+face(b,PAPER); };
  const ring = (n,r,f) => Array.from({length:n},(_,k)=>f(r*Math.cos(2*Math.PI*k/n),r*Math.sin(2*Math.PI*k/n)));
  const block = (w,d,h,o=2.2) => solid(0,0,0,w,d,h)+arrow([0,0,-o],[w,0,-o])+arrow([w+o,0,0],[w+o,d,0])+arrow([-o,0,0],[-o,0,h]);
  const upright = (n,o=2.2) => { const R=n===6?7:6.5, up=z=>ring(n,R,(x,y)=>[x+R,y+R,z]), low=n===6?R-R*Math.sqrt(3)/2:0; let s=body(up(0),up(7)); if (n===6) s+=[3,4,5,0].map(k=>line([up(0)[k],up(7)[k]])).join('');
    const [a,b]=n===6?[[R,low,7],[R,2*R-low,7]]:[[0,R,7],[2*R,R,7]]; return s+arrow(a,b)+arrow([-o-1.5,0,0],[-o-1.5,0,7]); };
  const photo = tool => { const c=[14,10.8], z=25, eye=[c[0],c[1],z]; let s=flat(0,0,0,28,21.6,PAPER)+face(tool.map(([x,y])=>[c[0]+x/10,c[1]+y/10,0]),INK,'stroke-width="1"');
    for (const p of [[0,21.6,0],[28,21.6,0],[0,0,0],[28,0,0]]) s+=line([eye,p],'stroke-width="1.3" stroke-dasharray="3 3"');
    return s+solid(c[0]-7.5,c[1]-4.5,z,15,9,1.1,INK)+flat(c[0]-6.6,c[1]-3.7,z+1.1,13.2,7.4,LIT); };
  const tall = round => flat(-3,-2,0,19,10,PAPER)+(round?body(ring(48,3,(x,z)=>[x+4,6,z+3]),ring(48,3,(x,z)=>[x+4,0,z+3])):solid(0,0,0,9,5,6))+arrow([13,1,0],[13,1,6],1.7);
  // Printers by how they are built, at the size of their print volume, which is yellow
  const post=(x,y,z,h,t=1.6)=>solid(x,y,z,t,t,h,INK);
  const room=(x,y,z,w,d,h)=>solid(x,y,z,w,d,h,LIT)+front(x,y,z,w,h,LIT);
  const head=(x,y,z)=>front(x,y,z,4.6,4,INK)+face([[x+1.4,y,z],[x+3.2,y,z],[x+2.3,y,z-1.4]],INK);
  const printers = {
    closed:([w,d,h])=>{ const W=w+9,D=d+8,H=h+15; return solid(0,0,0,W,D,H,INK)+pads(3,3,H,W-6,D-6,2,1)+front(3,0,6,W-6,H-11,INK)+front(4.5,0,7.5,w,h,LIT)+front(4.5,0,7.5,w,1.4,PAPER)+front(4.5,0,7.5+h-3,w,1,INK)+head(4.5+w*.6,0,7.5+h-7)+front(W-7,0,H-3.6,5,2,LIT); },
    frame:([w,d,h])=>{ const W=w+7,D=d+7,H=h+9; return flat(0,0,0,W,D,PAPER)+post(0,D-1.6,0,H)+room(3.5,3.5,3,w,d,h)+post(W-1.6,D-1.6,0,H)+post(0,0,0,H)+front(0,0,0,W,3,PAPER)+front(0,0,H-3,W,3,INK)+face([[0,0,H],[0,D,H],[W,D,H],[W,0,H],[W-2,2,H],[W-2,D-2,H],[2,D-2,H],[2,2,H]],INK)+post(W-1.6,0,0,H)+head(W*.55,0,H-7); },
    slinger:([w,d,h])=>{ const W=w+12; return solid(3,2,0,W-6,d-4,3)+post(0,d*.5,0,h+9,2.2)+solid(6,0,4.5,w,d,1,INK)+room(6,0,5.5,w,d,h-6)+post(W-2.2,d*.5,0,h+9,2.2)+front(0,d*.5,h+6.5,W,2.4,INK)+head(W*.55,d*.5,h+2.4); },
    arm:([w,d,h])=>{ return solid(-3,3,0,w+3,d-6,3)+solid(0,0,4.5,w,d,1,INK)+room(0,0,5.5,w,d,h-5)+post(-6,d*.5,0,h+8,3.4)+front(-6,d*.5,h+4,w*.85,2.4,INK)+head(w*.5,d*.5,h); } };
  // The insert with one feature in yellow, or without it
  const insert = (what,on) => { const W=20,D=14,H=5, tool=[[3,4],[9,4],[9,5.6],[17,5.6],[17,8.4],[9,8.4],[9,10],[3,10]]; let s='';
    if (what==='tiers') return solid(0,0,0,W,D,3.4)+(on?[[0,0],[W-1.4,0],[W-1.4,D-1.4],[0,D-1.4]].map(([x,y])=>solid(x,y,3.4,1.4,1.4,2)).join(''):'')+flat(3,3,3.4,14,8,INK)+(on?solid(0,0,7.6,W,D,3.4,LIT)+flat(3,3,11,14,8,INK):'');
    s=solid(0,0,0,W,D,H)+face(tool.map(p=>[...p,H]),INK);
    if (what==='labels'&&on) s+=flat(1.4,.9,H,W-2.8,2.2,LIT)+flat(1.4,D-3.1,H,W-2.8,2.2,LIT)+[1.9,D-2.1].map(y=>line([[3,y,H],[11,y,H]],'stroke-width="2"')).join('');
    if (what==='notches'&&on) s+=face([[7,0,0],[13,0,0],[13,0,H],[13,2.6,H],[7,2.6,H],[7,0,H]],LIT)+face([[7,D,H],[13,D,H],[13,D-2.2,H],[7,D-2.2,H]],LIT);
    if (what==='slot'&&on) s+=flat(11,2.2,H,3,9.6,LIT)+face([[9,5.6,H],[17,5.6,H],[17,8.4,H],[9,8.4,H]],INK,'opacity=".55"');
    if (what==='smooth') s=solid(0,0,0,W,D,H,on?LIT:PAPER)+(on?line([[2.4,D-2,H],[6.5,D-2,H]],'stroke-width="2"')+line([[2,D-3.4,H],[4.2,D-3.4,H]],'stroke-width="2"'):Array.from({length:12},(_,k)=>line([[0,1+k*1.08,H],[W,1+k*1.08,H]],thin)).join(''))+face(tool.map(p=>[...p,H]),INK);
    return s; };
  // A nozzle over the wall that it prints, all sizes at one scale. The lines are as wide as the nozzle and half as high.
  const nozzle = mm => { const k=5.2, w=mm*k, h=w/2, n=Math.floor(8/h), y=n*h; let s=''; box=[-8,-y-13,8,.8];
    for (let i=0;i<n;i++) s+=[-1,0].map(j=>`<rect x="${j*w}" y="${-(i+1)*h}" width="${w}" height="${h}" rx="${h/2}" fill="${LIT}" stroke-width="1.2"/>`).join('');
    return s+`<path d="M${-w/2-.7} ${-y-.3}H${w/2+.7}L4.2 ${-y-4.6}V${-y-6}H5.6V${-y-11}H-5.6V${-y-6}H-4.2V${-y-4.6}Z" fill="${PAPER}"/><path d="M${-w/2} ${-y-.3}V${-y-3.6}L-1.6 ${-y-5.4}V${-y-11}H1.6V${-y-5.4}L${w/2} ${-y-3.6}V${-y-.3}Z" fill="${LIT}"/><path d="M-8 0H8" stroke-width="2.4"/>`; };
  // A simple body as it stands: a box, or a cylinder or hexagon that is upright or lies along x. Sizes in cm.
  const standing = (shape,upright,w,d,h) => { if (shape==='rectangle') return solid(0,0,0,w,d,h); const n=shape==='circle'?64:6, r=(upright?w:h)/2/(n===6?Math.sqrt(3)/2:1);
    return upright ? body(ring(n,r,(x,y)=>[x,y,0]),ring(n,r,(x,y)=>[x,y,h])) : body(ring(n,r,(y,z)=>[0,z,y]),ring(n,r,(y,z)=>[w,z,y])); };
  // scale: pixels for one cm
  const picture = (id, scale=1.6) => PICTURES[id].map(draw => render(draw, scale)).join('');
  const render = (draw, scale) => { const shade='shade'+ ++clips; box=[1e9,1e9,-1e9,-1e9]; const s=draw().replaceAll('#shade','#'+shade), m=2/scale, [x0,y0,x1,y1]=box; return `<svg class="product" width="${((x1-x0+2*m)*scale).toFixed(0)}" height="${((y1-y0+2*m)*scale).toFixed(0)}" viewBox="${x0-m} ${y0-m} ${x1-x0+2*m} ${y1-y0+2*m}" aria-hidden="true"><defs><pattern id="${shade}" width="${3.2/scale}" height="${3.2/scale}" patternUnits="userSpaceOnUse"><circle cx="${1.6/scale}" cy="${1.6/scale}" r="${.62/scale}" fill="${INK}"/></pattern></defs><g stroke="${INK}" stroke-width="1.6" stroke-linejoin="round">${s}</g></svg>`; };
  return Object.assign(picture, {photo:(tool,scale)=>render(()=>photo(tool),scale), size:scale=>render(()=>block(17,10,6),scale), tall:(round,scale)=>render(()=>tall(round),scale), shape:(k,scale)=>render(()=>k==='box'?block(17,10,6):upright(k==='round'?64:6),scale), printer:(kind,size,scale)=>render(()=>printers[kind](size.map(v=>v/10)),scale), insert:(what,on,scale)=>render(()=>insert(what,on),scale), nozzle:(mm,scale)=>render(()=>nozzle(mm),scale), standing:(shape,upright,size,px)=>render(()=>standing(shape,upright,...size),px/(Math.max(size[0]+.36*size[1],size[2]+.42*size[1])||1)), at});
})();
