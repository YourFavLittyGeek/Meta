import{a as e,c as t}from"./index-5eFCmKLj.js";import{n,t as r}from"./topics-DcnHeXrS.js";var i=t(),a=[[.8,.79,.87],[.42,.61,.9],[.54,.59,.78],[.76,.66,.69],[.26,.41,.92]],o=.215,s=24,c=8,l=4200,u=`#version 300 es
precision highp float;
layout(location=0) in vec2 corner; layout(location=1) in vec4 strand; layout(location=2) in vec4 seed; layout(location=3) in vec3 tint;
uniform float lift[8], pupil, time, grow, unit, light, any; uniform float dotted;
out vec3 color; out float side, glow; out float soft;
float bend(float q) {
  float a = strand.x, p = strand.y;
  // Neighbours lean the same way, so the threads fall in locks; at the edges of a topic they cross over
  float lock = sin(a * 4. + 1.7) * .17 + sin(a * 9. + 4.) * .07 + sin(a * 2.3 + time * .22) * .035;
  float own = (seed.x - .5) * .30 + sin(time * .55 + seed.y * 6.28) * .012;
  return a + (p * .16 + p * lift[int(strand.w)] * .12 + lock) * pow(q, 1.6) + own * q * q;
}
vec2 at(float t) {
  float up = lift[int(strand.w)], hole = pupil * (.25 + .75 * grow);
  float end = mix(hole, strand.z * (1. + .15 * up) * (1. - .02 * any * (1. - up)), grow);
  float rr = mix(hole, end, t), ang = bend((rr - pupil) / .8);
  return vec2(cos(ang), -sin(ang)) * rr;
}`,d=u+`
void main() {
  float up = lift[int(strand.w)], t = corner.x; vec2 a = at(t), b = at(t + .02), n = normalize(b - a); n = vec2(-n.y, n.x);
  float wide = 1.05; side = corner.y * wide; soft = .3;
  gl_Position = vec4(a + n * side * unit, 0, 1);
  float d = length(a) - pupil;
  float body = mix(.04, .235, smoothstep(0., .34, d)) * mix(1., .75, smoothstep(.3, .7, d));
  float root = exp(-max(d, 0.) * 62.);
  float quiet = 1. - .3 * any * (1. - up);
  glow = (body * (1. + .65 * up) * (.25 + 1.5 * seed.z * seed.z) + root * (.03 + .02 * up)) * quiet;
  color = light > .5 ? tint * .5 : mix(tint, vec3(.86, .92, 1.), clamp(root * .85 + up * .28, 0., 1.));
  if (light > .5) glow = min(1., glow * 1.9);
}`,f=u+`
void main() {
  float up = lift[int(strand.w)]; gl_Position = vec4(at(1.), 0, 1);
  float size = (.8 + seed.w * .9 + up * .7) * dotted; gl_PointSize = size + 2.; soft = size; side = 0.;
  glow = (.24 + .36 * seed.z) * (1. + 1.1 * up) * (1. - .4 * any * (1. - up)) * smoothstep(.1, .8, grow);
  color = light > .5 ? tint * .5 : mix(tint, vec3(1.), .35 + .6 * up);
}`,p=e=>`#version 300 es
precision highp float; in vec3 color; in float side, glow, soft; uniform float light; out vec4 o;
void main() { float a = ${e?`smoothstep(.5, .12, length(gl_PointCoord - .5) )`:`smoothstep(soft + .75, soft - .35, abs(side))`} * min(glow, 1.); o = vec4(color * a, a * light); }`,m=`#version 300 es
precision highp float; in vec2 uv; uniform float pupil, grow, unit, light; uniform vec3 sector; out vec4 o;
float hash(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y), mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }
vec2 turn(vec2 p, float a) { return mat2(cos(a), sin(a), -sin(a), cos(a)) * p; }
// Pale threads that run along the radius: thin ridges in the noise around the circle
float threads(vec2 dir, float many, float along, float thin) { float n = noise(vec3(dir * many, along)); return pow(1. - abs(2. * n - 1.), thin); }
// The web of the iris: cells side by side around the circle. Gives the distance to the nearest thread, and the cell's own number.
vec2 web(float a, float v, float many) {
  vec2 p = vec2(a / 6.2831853 * many, v), c = floor(p), best = vec2(0), near = vec2(0); float d = 9., line = 9., id = 0.;
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 g = c + vec2(x, y); vec3 k = vec3(mod(g.x, many), g.y, 7.); vec2 q = g + .5 + .8 * (vec2(hash(k + .37), hash(k + 11.73)) - .5) - p; float l = dot(q, q); if (l < d) { d = l; near = q; best = g; id = hash(k + 5.1); } }
  for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) { vec2 g = c + vec2(x, y); if (g == best) continue; vec3 k = vec3(mod(g.x, many), g.y, 7.); vec2 q = g + .5 + .8 * (vec2(hash(k + .37), hash(k + 11.73)) - .5) - p; line = min(line, dot(.5 * (near + q), normalize(q - near))); }
  return vec2(line, id);
}
void main() {
  float d = length(uv); if (d > .64) { o = vec4(0); return; }
  vec2 dir = uv / max(d, 1e-4); float a = atan(uv.y, uv.x), size = pupil * (.25 + .75 * grow), px = unit;
  float edge = size * (1. + .014 * (noise(vec3(dir * 1.5, 3.)) - .5) + .012 * (noise(vec3(dir * 8., 9.)) - .5));
  // Where a point lies in the tissue, 0 at the pupil and 1 at the far end. The tissue stretches when the pupil moves.
  float t = (d - edge) / (.60 - edge), hole = 1. - smoothstep(-px, px * 1.5, d - edge);
  // The fibres lie straight by the pupil and wander further out
  float loose = smoothstep(.12, .6, t), bend = (noise(vec3(dir * 4., t * 3.)) - .5) * (.07 + .05 * loose) + (noise(vec3(dir * 13., t * 7.)) - .5) * (.006 + .022 * loose);
  vec2 lean = turn(dir, bend);
  float broad = noise(vec3(lean * 11., t * 1.6)), big = threads(lean, 15., t * 2.2, 5.), mid = threads(lean, 32., t * 3. + 5., 4.), fine = threads(lean, 68., t * 4. + 9., 2.5);
  float fibre = .16 + .30 * broad + .26 * big + .30 * mid + .22 * fine;
  // Dark folds between bundles, near the pupil
  fibre *= 1. - .55 * smoothstep(.62, .78, noise(vec3(dir * 17., 20.))) * (1. - smoothstep(.15, .42, t));
  // Two sizes of web, bent so that no thread is straight
  float sway = (noise(vec3(dir * 5., t * 3. + 30.)) - .5) * .10, v = (t - .37) / .19 + (noise(vec3(dir * 2.6, 40.)) - .5) * 1.1 + 4.;
  vec2 cell = web(a + sway, v, 21.), small = web(a + sway * 1.4 + .3, v * 1.7 + 3., 38.);
  float belt = smoothstep(3.55, 4.05, v) * (1. - smoothstep(5.0, 5.9, v)) * (1. - light); // on white the hollows would be holes
  float cord = 1. - smoothstep(.0, .10, cell.x), cord2 = (1. - smoothstep(.0, .12, small.x)) * step(.45, cell.y);
  float hollow = step(.36, cell.y) * smoothstep(.05, .20, cell.x) * belt, hollow2 = step(.62, small.y) * smoothstep(.07, .22, small.x) * belt;
  fibre *= 1. - .5 * hollow; fibre *= 1. - .5 * hollow2 * (1. - hollow);
  float cords = max(cord, cord2 * .55) * belt * (.25 + 1.0 * broad * (.4 + mid));
  // Daylight falls from the left: blue there, grey and brown on the other side
  float sun = smoothstep(-.75, .95, dot(dir, normalize(vec2(-1., .25))) + (noise(vec3(dir * 3., t * 3. + 60.)) - .5) * .7);
  vec3 low = mix(vec3(.255, .235, .245), vec3(.21, .275, .37), sun), high = mix(vec3(.60, .59, .62), vec3(.60, .74, .88), sun);
  vec3 c = mix(low * .28, low, smoothstep(.05, .5, fibre)); c = mix(c, high, smoothstep(.42, 1.15, fibre)); c += high * cords * .27; c *= .82 + .42 * sun;
  // The deep shade by the pupil
  float shade = smoothstep(.015, .20, t); c = mix(vec3(.010, .012, .020), c, shade);
  // It frays out into the threads of the papers
  float cover = (1. - smoothstep(.42, .92, t)) * mix(1., smoothstep(.22, .62, fibre + cords * .4), smoothstep(.16, .52, t)) * smoothstep(.1, .6, grow);
  float glowing = 0.; if (sector.z > .001) { float b = mod(-a - sector.x, 6.2831853); glowing = sector.z * smoothstep(0., .05, b) * (1. - smoothstep(sector.y - .05, sector.y, b)); }
  c *= 1. + .55 * glowing * shade;
  c *= mix(1., .72, light);
  // The pupil itself is an opening: flat black, nothing shines in it
  c = mix(c, vec3(.002, .003, .006), hole); cover = max(cover, hole);
  o = vec4(c * cover, cover);
}`,h=`#version 300 es
out vec2 uv; void main() { uv = vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.); gl_Position = vec4(uv, 0, 1); }`,g=[`lift`,`pupil`,`time`,`grow`,`unit`,`light`,`any`,`dotted`,`sector`],_=class{canvas;calm;seen;gl;line;tip;iris;lines;tips;none;store;lift=new Float32Array(c);parts=[];count=0;grow;wide=0;on=-1;clock=0;last=0;woke=0;frame=0;r=1;constructor(e,t,n){this.canvas=e,this.calm=t,this.seen=n;let r=e.getContext(`webgl2`,{alpha:!0,premultipliedAlpha:!0,antialias:!1});if(!r)throw Error(`This computer cannot draw the eye.`);this.gl=r,this.grow=+!!t,this.line=this.program(d,p(!1)),this.tip=this.program(f,p(!0)),this.iris=this.program(h,m),this.store=r.createBuffer(),this.none=r.createVertexArray(),this.lines=this.array(1),this.tips=this.array(0),document.addEventListener(`visibilitychange`,this.look)}close(){cancelAnimationFrame(this.frame),document.removeEventListener(`visibilitychange`,this.look),this.gl.getExtension(`WEBGL_lose_context`)?.loseContext()}show(e,t,n){let{gl:r}=this;this.r=t,this.parts=e,this.on=-1,this.lift.fill(0),n&&!this.calm&&(this.grow=0);let i=Math.round(2*t*Math.min(2,devicePixelRatio||1));this.canvas.width!==i&&(this.canvas.width=this.canvas.height=i);let o=Math.min(2700,7.8*t+260),s=[],c=11,l=()=>(c=c*48271%0x7fffffff)/0x7fffffff;e.forEach(({from:e,wide:t},n)=>{let r=Math.max(6,Math.round(o*t/(Math.PI*2)));for(let i=0;i<r;i++){let o=(i+l()*.8)/r-.5;s.push(e+t/2+o*(t-.03),o*Math.min(1.6,t),.4+.42*l()**1.3,n,l(),l(),l(),l(),...a[n%a.length])}}),this.count=s.length/11,r.bindBuffer(r.ARRAY_BUFFER,this.store),r.bufferData(r.ARRAY_BUFFER,new Float32Array(s),r.STATIC_DRAW),this.wake()}point(e){e!==this.on&&(this.on=e,this.wake())}wake(){this.woke=performance.now(),!this.frame&&!document.hidden&&(this.last=this.woke,this.frame=requestAnimationFrame(this.step))}look=()=>{document.hidden||this.wake()};step=e=>{let t=Math.max(0,(e-this.last)/1e3),n=Math.min(.05,t),{lift:r,calm:i}=this;this.last=e,this.clock+=n,this.grow=Math.min(1,this.grow+Math.min(.4,t)/1.6);let a=this.grow<1;for(let e=0;e<c;e++){let t=+(this.on===e)-r[e];r[e]+=t*(i?1:Math.min(1,n*7)),Math.abs(t)>.004&&(a=!0)}let o=this.clock,s=i?0:Math.sin(o*.9)*.007+Math.sin(o*1.7+1)*.005+Math.sin(o*.37)*.008+(this.on>=0?.09:0);this.wide+=(s-this.wide)*Math.min(1,n*(s>this.wide?2.2:5)),this.draw(),this.frame=!document.hidden&&(a||!i&&e-this.woke<l)?requestAnimationFrame(this.step):0};draw(){let{gl:e,canvas:t,lift:n,parts:r,clock:i}=this,a=+(document.documentElement.dataset.theme===`light`),s=1-(1-this.grow)**3,c=Math.max(...n),l=o*(1+this.wide),u=2/t.width;e.viewport(0,0,t.width,t.height),e.clearColor(0,0,0,0),e.clear(e.COLOR_BUFFER_BIT),e.enable(e.BLEND),e.blendFunc(e.ONE,e.ONE_MINUS_SRC_ALPHA);for(let{p:r,u:o}of[this.line,this.tip])e.useProgram(r),e.uniform1fv(o.lift,n),e.uniform1f(o.time,this.calm?0:i),e.uniform1f(o.grow,s),e.uniform1f(o.pupil,l),e.uniform1f(o.unit,u),e.uniform1f(o.light,a),e.uniform1f(o.any,c),e.uniform1f(o.dotted,t.width/(2*this.r)),r===this.line.p?(e.bindVertexArray(this.lines),e.drawArraysInstanced(e.TRIANGLE_STRIP,0,50,this.count)):(e.bindVertexArray(this.tips),e.drawArrays(e.POINTS,0,this.count));let{p:d,u:f}=this.iris,p=r[n.indexOf(c)];e.useProgram(d),e.bindVertexArray(this.none),e.uniform1f(f.pupil,l),e.uniform1f(f.grow,s),e.uniform1f(f.unit,u),e.uniform1f(f.light,a),e.uniform3f(f.sector,p?.from??0,p?.wide??0,p?c:0),e.drawArrays(e.TRIANGLES,0,3),this.seen(this.grow)}program(e,t){let{gl:n}=this,r=n.createProgram();for(let[i,a]of[[n.VERTEX_SHADER,e],[n.FRAGMENT_SHADER,t]]){let e=n.createShader(i);if(n.shaderSource(e,a),n.compileShader(e),!n.getShaderParameter(e,n.COMPILE_STATUS))throw Error(n.getShaderInfoLog(e)??`The eye cannot be drawn.`);n.attachShader(r,e)}return n.linkProgram(r),{p:r,u:Object.fromEntries(g.map(e=>[e,n.getUniformLocation(r,e)]))}}array(e){let{gl:t}=this,n=t.createVertexArray();if(t.bindVertexArray(n),e){let e=[];for(let t=0;t<=s;t++)e.push(t/s,-1,t/s,1);t.bindBuffer(t.ARRAY_BUFFER,t.createBuffer()),t.bufferData(t.ARRAY_BUFFER,new Float32Array(e),t.STATIC_DRAW),t.enableVertexAttribArray(0),t.vertexAttribPointer(0,2,t.FLOAT,!1,0,0)}t.bindBuffer(t.ARRAY_BUFFER,this.store);let r=0;for(let[n,i]of[[1,4],[2,4],[3,3]])t.enableVertexAttribArray(n),t.vertexAttribPointer(n,i,t.FLOAT,!1,44,r),t.vertexAttribDivisor(n,e),r+=i*4;return n}},v=e(),y=Math.PI*2;function b({data:e,onFail:t}){let a=i.useRef(null),o=i.useRef(null),s=i.useRef(null),[c,l]=i.useState(0),[u,d]=i.useState(0),[f,p]=i.useState(-1),m=i.useRef(``),h=c<260?4:7,g=e.papers.length,b=i.useMemo(()=>{let{of:t,names:r}=n(e),i=r.map(()=>0),a=0;for(let e of t)e>=0?i[e]++:a++;let o=r.map((e,t)=>({name:e,papers:i[t],kind:`topic`})).sort((e,t)=>t.papers-e.papers);return a?[...o,{name:r.length?`Other`:``,papers:a,kind:`other`}]:o},[e]);i.useEffect(()=>d(0),[b,h]);let x=i.useMemo(()=>{let e=b.slice(u),t=e.length>h+1?e.slice(h):[],n=t.length?[...e.slice(0,h),{name:`${t.length} more topics`,papers:t.reduce((e,t)=>e+t.papers,0),kind:`more`}]:e,r=n.reduce((e,t)=>e+t.papers,0),i=-Math.PI/2-.06;return n.map(e=>{let t=e.papers/r*y,n={...e,from:i,wide:t,share:e.papers/g*100};return i+=t,n})},[b,u,h,g]),S=x.reduce((e,t)=>e+t.papers,0);i.useEffect(()=>{let e=a.current;try{s.current=new _(o.current,matchMedia(`(prefers-reduced-motion: reduce)`).matches,t=>{let n=1-(1-t)**3;e.toggleAttribute(`data-shut`,t<.45);for(let t of e.querySelectorAll(`[data-to]`)){let e=Number(t.dataset.to);t.textContent=t.dataset.small??Math.round(e*n).toLocaleString(`en`)}})}catch{return t()}let n=e=>{e.preventDefault(),t()},r=o.current;r.addEventListener(`webglcontextlost`,n);let i=e.closest(`main`),c=i.querySelector(`.ask-box`),u=new ResizeObserver(()=>{let t=i.clientWidth,n=c.getBoundingClientRect().top-i.getBoundingClientRect().top-12-14,r=Math.round(Math.max(90,Math.min(t*.48,n/2)));Object.assign(e.style,{left:`${t/2-r}px`,top:`12px`,width:`${2*r}px`,height:`${2*r}px`}),e.style.setProperty(`--r`,`${r}px`),l(r)});return u.observe(i),u.observe(c),()=>{u.disconnect(),r.removeEventListener(`webglcontextlost`,n),s.current?.close(),s.current=null}},[]),i.useEffect(()=>{if(!c)return;let e=x.map(e=>`${e.name} ${e.papers}`).join();p(-1),s.current?.show(x,c,m.current!==e),m.current=e},[x,c]),i.useEffect(()=>s.current?.point(f),[f]);let C=(e=``)=>{e&&sessionStorage.setItem(r,e),location.hash=`#/library`},w=e=>{let t=x[e];t.kind===`more`?d(u+h):C(t.kind===`topic`?t.name:``)},T=e=>{s.current?.wake();let t=o.current.getBoundingClientRect(),n=e.clientX-t.left-c,r=e.clientY-t.top-c,i=Math.hypot(n,r),a=Math.atan2(r,n);for(;a<(x[0]?.from??0);)a+=y;return i>c||i<c*.215?-1:x.findIndex(e=>a>=e.from&&a<=e.from+e.wide)};return v.jsxs(`div`,{className:`orb`,ref:a,"data-on":f>=0||void 0,"data-shut":!0,children:[v.jsx(`canvas`,{ref:o,"aria-hidden":`true`,style:{cursor:f>=0?`pointer`:void 0},onPointerMove:e=>p(T(e)),onPointerLeave:()=>p(-1),onClick:()=>{f>=0&&w(f)}}),c>0&&x.map((e,t)=>{if(!e.name)return null;let n=e.wide<.5,r=c*(n?t%2?.7:.56:.62),i=e.from+e.wide/2,a=e.share<.95;return v.jsxs(`button`,{"data-on":f===t||void 0,style:{left:c+Math.cos(i)*r,top:c+Math.sin(i)*r,"--r":`${c*(n?.8:1)}px`},"aria-label":`${e.name}, ${e.papers} ${e.papers===1?`paper`:`papers`}${e.kind===`more`?``:`. Open on the library map`}`,onPointerEnter:()=>p(t),onPointerLeave:()=>p(-1),onFocus:()=>p(t),onBlur:()=>p(-1),onClick:()=>w(t),children:[v.jsxs(`b`,{children:[v.jsx(`em`,{"data-to":e.share,"data-small":a?`<1`:void 0,children:a?`<1`:Math.round(e.share)}),v.jsx(`small`,{children:`%`})]}),v.jsx(`span`,{children:e.name}),v.jsxs(`i`,{children:[e.papers.toLocaleString(`en`),` `,e.papers===1?`paper`:`papers`]})]},e.name)}),c>0&&v.jsxs(`button`,{className:`total`,style:{left:c,top:c},onClick:()=>u?d(Math.max(0,u-h)):C(),"aria-label":u?`Back to the larger topics`:`${g} papers. Open the library map`,children:[v.jsx(`b`,{"data-to":S,"data-long":S>999||void 0,children:S.toLocaleString(`en`)}),v.jsx(`span`,{children:u?`‹ Back`:S===1?`paper`:`papers`})]})]})}export{b as default};