import{a as e,c as t,l as n,o as r,p as i,s as a,u as o}from"./index-C8ShgKdo.js";import{n as s,t as c}from"./topics-CJzT_6oe.js";var l=i(),u=[[.8,.79,.87],[.42,.61,.9],[.54,.59,.78],[.76,.66,.69],[.26,.41,.92]],d=.215,f=24,p=8,m=4200,h=`#version 300 es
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
}`,g=h+`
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
}`,_=h+`
void main() {
  float up = lift[int(strand.w)]; gl_Position = vec4(at(1.), 0, 1);
  float size = (.8 + seed.w * .9 + up * .7) * dotted; gl_PointSize = size + 2.; soft = size; side = 0.;
  glow = (.24 + .36 * seed.z) * (1. + 1.1 * up) * (1. - .4 * any * (1. - up)) * smoothstep(.1, .8, grow);
  color = light > .5 ? tint * .5 : mix(tint, vec3(1.), .35 + .6 * up);
}`,v=e=>`#version 300 es
precision highp float; in vec3 color; in float side, glow, soft; uniform float light; out vec4 o;
void main() { float a = ${e?`smoothstep(.5, .12, length(gl_PointCoord - .5) )`:`smoothstep(soft + .75, soft - .35, abs(side))`} * min(glow, 1.); o = vec4(color * a, a * light); }`,y=`#version 300 es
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
}`,b=`#version 300 es
out vec2 uv; void main() { uv = vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.); gl_Position = vec4(uv, 0, 1); }`,x=[`lift`,`pupil`,`time`,`grow`,`unit`,`light`,`any`,`dotted`,`sector`],S=class{canvas;calm;seen;gl;line;tip;iris;lines;tips;none;store;lift=new Float32Array(p);parts=[];count=0;grow;wide=0;on=-1;clock=0;last=0;woke=0;frame=0;r=1;constructor(e,t,n){this.canvas=e,this.calm=t,this.seen=n;let r=e.getContext(`webgl2`,{alpha:!0,premultipliedAlpha:!0,antialias:!1});if(!r)throw Error(`This computer cannot draw the eye.`);this.gl=r,this.grow=+!!t,this.line=this.program(g,v(!1)),this.tip=this.program(_,v(!0)),this.iris=this.program(b,y),this.store=r.createBuffer(),this.none=r.createVertexArray(),this.lines=this.array(1),this.tips=this.array(0),document.addEventListener(`visibilitychange`,this.look)}close(){cancelAnimationFrame(this.frame),document.removeEventListener(`visibilitychange`,this.look),this.gl.getExtension(`WEBGL_lose_context`)?.loseContext()}show(e,t,n,r=1){let{gl:i}=this;this.r=t,this.parts=e,this.on=-1,this.lift.fill(0),n&&!this.calm&&(this.grow=0);let a=Math.round(2*t*Math.min(2,devicePixelRatio||1));this.canvas.width!==a&&(this.canvas.width=this.canvas.height=a);let o=Math.min(2700,7.8*t+260)*r,s=[],c=11,l=()=>(c=c*48271%0x7fffffff)/0x7fffffff;e.forEach(({from:e,wide:t},n)=>{let r=Math.max(6,Math.round(o*t/(Math.PI*2)));for(let i=0;i<r;i++){let a=(i+l()*.8)/r-.5;s.push(e+t/2+a*(t-.03),a*Math.min(1.6,t),.4+.42*l()**1.3,n,l(),l(),l(),l(),...u[n%u.length])}}),this.count=s.length/11,i.bindBuffer(i.ARRAY_BUFFER,this.store),i.bufferData(i.ARRAY_BUFFER,new Float32Array(s),i.STATIC_DRAW),this.wake()}point(e){e!==this.on&&(this.on=e,this.wake())}wake(){this.woke=performance.now(),!this.frame&&!document.hidden&&(this.last=this.woke,this.frame=requestAnimationFrame(this.step))}picture(){return this.draw(0),this.canvas}look=()=>{document.hidden||this.wake()};step=e=>{let t=Math.max(0,(e-this.last)/1e3),n=Math.min(.05,t),{lift:r,calm:i}=this;this.last=e,this.clock+=n,this.grow=Math.min(1,this.grow+Math.min(.4,t)/1.6);let a=this.grow<1;for(let e=0;e<p;e++){let t=+(this.on===e)-r[e];r[e]+=t*(i?1:Math.min(1,n*7)),Math.abs(t)>.004&&(a=!0)}let o=this.clock,s=i?0:Math.sin(o*.9)*.007+Math.sin(o*1.7+1)*.005+Math.sin(o*.37)*.008+(this.on>=0?.09:0);this.wide+=(s-this.wide)*Math.min(1,n*(s>this.wide?2.2:5)),this.draw(),this.frame=!document.hidden&&(a||!i&&e-this.woke<m)?requestAnimationFrame(this.step):0};draw(e=+(document.documentElement.dataset.theme===`light`)){let{gl:t,canvas:n,lift:r,parts:i,clock:a}=this,o=1-(1-this.grow)**3,s=Math.max(...r),c=d*(1+this.wide),l=2/n.width;t.viewport(0,0,n.width,n.height),t.clearColor(0,0,0,0),t.clear(t.COLOR_BUFFER_BIT),t.enable(t.BLEND),t.blendFunc(t.ONE,t.ONE_MINUS_SRC_ALPHA);for(let{p:i,u}of[this.line,this.tip])t.useProgram(i),t.uniform1fv(u.lift,r),t.uniform1f(u.time,this.calm?0:a),t.uniform1f(u.grow,o),t.uniform1f(u.pupil,c),t.uniform1f(u.unit,l),t.uniform1f(u.light,e),t.uniform1f(u.any,s),t.uniform1f(u.dotted,n.width/(2*this.r)),i===this.line.p?(t.bindVertexArray(this.lines),t.drawArraysInstanced(t.TRIANGLE_STRIP,0,50,this.count)):(t.bindVertexArray(this.tips),t.drawArrays(t.POINTS,0,this.count));let{p:u,u:f}=this.iris,p=i[r.indexOf(s)];t.useProgram(u),t.bindVertexArray(this.none),t.uniform1f(f.pupil,c),t.uniform1f(f.grow,o),t.uniform1f(f.unit,l),t.uniform1f(f.light,e),t.uniform3f(f.sector,p?.from??0,p?.wide??0,p?s:0),t.drawArrays(t.TRIANGLES,0,3),this.seen(this.grow)}program(e,t){let{gl:n}=this,r=n.createProgram();for(let[i,a]of[[n.VERTEX_SHADER,e],[n.FRAGMENT_SHADER,t]]){let e=n.createShader(i);if(n.shaderSource(e,a),n.compileShader(e),!n.getShaderParameter(e,n.COMPILE_STATUS))throw Error(n.getShaderInfoLog(e)??`The eye cannot be drawn.`);n.attachShader(r,e)}return n.linkProgram(r),{p:r,u:Object.fromEntries(x.map(e=>[e,n.getUniformLocation(r,e)]))}}array(e){let{gl:t}=this,n=t.createVertexArray();if(t.bindVertexArray(n),e){let e=[];for(let t=0;t<=f;t++)e.push(t/f,-1,t/f,1);t.bindBuffer(t.ARRAY_BUFFER,t.createBuffer()),t.bufferData(t.ARRAY_BUFFER,new Float32Array(e),t.STATIC_DRAW),t.enableVertexAttribArray(0),t.vertexAttribPointer(0,2,t.FLOAT,!1,0,0)}t.bindBuffer(t.ARRAY_BUFFER,this.store);let r=0;for(let[n,i]of[[1,4],[2,4],[3,3]])t.enableVertexAttribArray(n),t.vertexAttribPointer(n,i,t.FLOAT,!1,44,r),t.vertexAttribDivisor(n,e),r+=i*4;return n}},C=o(),w=Math.PI*2;function T(e,t,n){let r=Math.min(2,devicePixelRatio||1),i=document.createElement(`canvas`),a=i.getContext(`2d`);i.width=innerWidth*r,i.height=innerHeight*r,a.scale(r,r),a.fillStyle=`#04060e`,a.fillRect(0,0,innerWidth,innerHeight),a.drawImage(t,n.left,n.top,n.width,n.height),a.textBaseline=`middle`;let o=document.createTreeWalker(e,NodeFilter.SHOW_TEXT),s=document.createRange();for(let e=o.nextNode();e;e=o.nextNode()){if(e.parentElement.closest(`.total`))continue;let t=getComputedStyle(e.parentElement),n=new Map;for(let t=0;t<e.textContent.length;t++){s.setStart(e,t),s.setEnd(e,t+1);let r=s.getBoundingClientRect(),i=r.top+r.height/2,a=n.get(i);a?a.text+=e.textContent[t]:r.width&&n.set(i,{text:e.textContent[t],x:r.left})}a.font=`${t.fontWeight} ${t.fontSize} ${t.fontFamily}`,a.letterSpacing=t.letterSpacing===`normal`?`0px`:t.letterSpacing,a.fillStyle=`#e8eeff`;for(let[e,r]of n)a.fillText(t.textTransform===`uppercase`?r.text.toUpperCase():r.text,r.x,e)}return i}function E({data:i,onFail:o}){let u=l.useRef(null),d=l.useRef(null),f=l.useRef(null),[p,m]=l.useState(0),[h,g]=l.useState(0),[_,v]=l.useState(-1),y=l.useRef(``),b=p<260?4:7,x=i.papers.length,E=l.useMemo(()=>{let{of:e,names:t}=s(i),n=t.map(()=>0),r=0;for(let t of e)t>=0?n[t]++:r++;let a=t.map((e,t)=>({name:e,papers:n[t],kind:`topic`})).sort((e,t)=>t.papers-e.papers);return i.papers.length?r?[...a,{name:t.length?`Other`:``,papers:r,kind:`other`}]:a:[{name:``,papers:1,kind:`other`}]},[i]);l.useEffect(()=>g(0),[E,b]);let D=l.useMemo(()=>{let e=E.slice(h),t=e.length>b+1?e.slice(b):[],n=t.length?[...e.slice(0,b),{name:`${t.length} more topics`,papers:t.reduce((e,t)=>e+t.papers,0),kind:`more`}]:e,r=n.reduce((e,t)=>e+t.papers,0),i=-Math.PI/2-.06;return n.map(e=>{let t=e.papers/r*w,n={...e,from:i,wide:t,share:e.papers/x*100};return i+=t,n})},[E,h,b,x]),O=x?D.reduce((e,t)=>e+t.papers,0):0;l.useEffect(()=>{let e=u.current;try{f.current=new S(d.current,matchMedia(`(prefers-reduced-motion: reduce)`).matches,t=>{let n=1-(1-t)**3;e.toggleAttribute(`data-shut`,t<.45);for(let t of e.querySelectorAll(`[data-to]`)){let e=Number(t.dataset.to);t.textContent=t.dataset.small??Math.round(e*n).toLocaleString(`en`)}})}catch{return o()}let t=e=>{e.preventDefault(),o()},n=d.current;n.addEventListener(`webglcontextlost`,t);let r=e.closest(`main`),i=r.querySelector(`.ask-box`),a=new ResizeObserver(()=>{let t=r.clientWidth,n=i.getBoundingClientRect().top-r.getBoundingClientRect().top-12-14,a=Math.round(Math.max(90,Math.min(t*.48,n/2)));Object.assign(e.style,{left:`${t/2-a}px`,top:`12px`,width:`${2*a}px`,height:`${2*a}px`}),e.style.setProperty(`--r`,`${a}px`),m(a)});return a.observe(r),a.observe(i),()=>{a.disconnect(),n.removeEventListener(`webglcontextlost`,t),f.current?.close(),f.current=null}},[]),l.useEffect(()=>{if(!p)return;let e=D.map(e=>`${e.name} ${e.papers}`).join();v(-1),f.current?.show(D,p,y.current!==e,x?1:.3),y.current=e},[D,p,x]),l.useEffect(()=>f.current?.point(_),[_]);let k=(e=``)=>{e&&sessionStorage.setItem(c,e),location.hash=`#/library`},A=async()=>{if(!x||!a())return k();let o=location.hash;try{let{fall:a}=await r();if(!u.current||location.hash!==o)return;let s=u.current.getBoundingClientRect();a({papers:i.papers,eye:T(u.current,f.current.picture(),s),x:s.left+p,y:s.top+p,r:p,short:!!t(e),open:k}),n(e,`yes`)}catch{k()}},j=e=>{let t=D[e];t.kind===`more`?g(h+b):k(t.kind===`topic`?t.name:``)},M=e=>{if(f.current?.wake(),!x)return-1;let t=d.current.getBoundingClientRect(),n=e.clientX-t.left-p,r=e.clientY-t.top-p,i=Math.hypot(n,r),a=Math.atan2(r,n);for(;a<(D[0]?.from??0);)a+=w;return i>p||i<p*.215?-1:D.findIndex(e=>a>=e.from&&a<=e.from+e.wide)};return C.jsxs(`div`,{className:`orb`,ref:u,"data-on":_>=0||void 0,"data-shut":!0,children:[C.jsx(`canvas`,{ref:d,"aria-hidden":`true`,style:{cursor:_>=0?`pointer`:void 0},onPointerMove:e=>v(M(e)),onPointerLeave:()=>v(-1),onClick:()=>{_>=0&&j(_)}}),p>0&&D.map((e,t)=>{if(!e.name)return null;let n=e.wide<.5,r=p*(n?t%2?.7:.56:.62),i=e.from+e.wide/2,a=e.share<.95;return C.jsxs(`button`,{"data-on":_===t||void 0,style:{left:p+Math.cos(i)*r,top:p+Math.sin(i)*r,"--r":`${p*(n?.8:1)}px`},"aria-label":`${e.name}, ${e.papers} ${e.papers===1?`paper`:`papers`}${e.kind===`more`?``:`. Open on the library map`}`,onPointerEnter:()=>v(t),onPointerLeave:()=>v(-1),onFocus:()=>v(t),onBlur:()=>v(-1),onClick:()=>j(t),children:[C.jsxs(`b`,{children:[C.jsx(`em`,{"data-to":e.share,"data-small":a?`<1`:void 0,children:a?`<1`:Math.round(e.share)}),C.jsx(`small`,{children:`%`})]}),C.jsx(`span`,{children:e.name}),C.jsxs(`i`,{children:[e.papers.toLocaleString(`en`),` `,e.papers===1?`paper`:`papers`]})]},e.name)}),p>0&&C.jsxs(`button`,{className:`total`,style:{left:p,top:p},onClick:()=>h?g(Math.max(0,h-b)):void A(),onPointerEnter:()=>{x&&a()&&r().catch(()=>{})},"aria-label":h?`Back to the larger topics`:`${x} papers. Open the library map`,children:[C.jsx(`b`,{"data-to":O,"data-long":O>999||void 0,children:O.toLocaleString(`en`)}),C.jsx(`span`,{children:h?`‹ Back`:O===1?`paper`:`papers`})]})]})}export{E as default};