import * as T from 'three'
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js'
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
import type { LibraryPaper } from './api'
import { pagesOf, SHEETS } from './pages'
import { Stars } from './stars'

/**
 * The way from the eye to the library map: into the pupil, past your papers from the oldest to the newest,
 * and out of the light, where every page becomes a star of the map. It lies over the whole window and is
 * gone afterwards. The scene has its own clock in seconds, from START to END. The short way runs it faster.
 */
export interface Start { scene: Built; /** The eye as it looks now, as large as the window */ eye: HTMLCanvasElement; x: number; y: number; r: number; short: boolean; open: () => void; /** The page behind is out of sight and can stop drawing */ covered: () => void }

const START = 1.25, END = 15.6
const LAND = 12 // from here on the map has to be there
const LEN = 205 // how long the hall is
const WALL = 2.1 // how far the walls stand back for the large pages
const SHORT = 6 // seconds
const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x))
const smooth = (a: number, b: number, x: number) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k) }
const depth = (t: number) => { const x = clamp((t - 3) / 9.6); return LEN * .93 * (x < .5 ? 1.72 * x * x + .14 * x : 1 - 1.72 * (1 - x) ** 2 - .14 * (1 - x)) }

/** How fast the short way runs: quick through the years, slow while the pages find their places */
const pace = (s: number) => 1.6 + 2.4 * smooth(0, .6, s) - 3.15 * smooth(2.4, 4.45, s)
const WHOLE = Array.from({ length: 600 }, (_, i) => pace((i + .5) * SHORT / 600) * SHORT / 600).reduce((a, b) => a + b)

const PAGE = `attribute vec4 m0,m1,m2,m3,cell,goal;attribute vec3 tint;uniform float t,fold,asp;varying vec2 u,q;varying vec4 c;varying float dep,f,lost,lum;varying vec3 tn;
void main(){
  lost=0.;lum=goal.w;u=uv;c=cell;tn=tint;q=position.xy;
  mat4 m=mat4(m0,m1,m2,m3);vec3 p=position;p.z+=sin(p.y*4.+t*1.3+cell.w*6.28)*.025;
  vec4 v=viewMatrix*m*vec4(p,1.);dep=-v.z;vec4 o=projectionMatrix*v;
  f=smoothstep(0.,1.,clamp(fold*1.7-goal.z*.7,0.,1.));
  if(f>0.){ // on the way to its star: from the hall to a place on the screen
    vec4 mid=projectionMatrix*viewMatrix*m*vec4(0.,0.,0.,1.);bool seen=mid.w>.6;
    if(!seen){lost=1.;dep=3.;}
    vec2 a=seen?mid.xy/mid.w:vec2(cos(goal.z*40.),sin(goal.z*40.))*.03,off=seen?o.xy/max(o.w,.05)-a:vec2(0.);
    float sw=(1.-f)*f*2.2;vec2 b=mat2(cos(sw),sin(sw),-sin(sw),cos(sw))*mix(a,goal.xy,f);
    off=clamp(off,-.8,.8)*pow(1.-f,1.6)+vec2(position.x/.75/asp,position.y)*(.022+.03*goal.z*goal.z)*(lost>.5?smoothstep(0.,.25,f):f);
    o=vec4(b+off,0.,1.);
  }
  gl_Position=o;
}`
const PAPER = `uniform sampler2D atlas;uniform float see;varying vec2 u,q;varying vec4 c;varying float dep,f,lost,lum;varying vec3 tn;
void main(){
  vec2 s=vec2(gl_FrontFacing?u.x:1.-u.x,1.-u.y);vec3 k=texture2D(atlas,(c.xy+clamp(s,.004,.996))/vec2(8.,6.)).rgb;
  float e=max(abs(q.x)/.375,abs(q.y)/.5),far=exp(-dep*.032);vec3 warm=mix(vec3(1.,.62,.25),vec3(.5,.74,1.),c.z);
  k*=mix(warm,vec3(1.),.62)*(.10+.62*far)*lum*smoothstep(.2,2.4,dep);
  k+=warm*smoothstep(.975,1.,e)*.8*(.2+far)+warm*.12*(1.-far)*exp(-dep*.008);
  float g=length(vec2(q.x/.75,q.y))*2.,st=exp(-g*g*9.)+.9*exp(-g*g*60.);
  k=mix(k,(tn*.9+.25)*1.5,max(f*f,lost));
  float a=see*smoothstep(150.,60.,dep);a=mix(a,see*st*smoothstep(1.,.8,g),max(lost,smoothstep(.55,.95,f)));
  if(a<.03)discard;gl_FragColor=vec4(k,a);
}`
const FLAT = `varying vec2 u;void main(){u=uv;gl_Position=vec4(position.xy,0.,1.);}`
/** The picture on top: the eye that opens, light bent around the pupil, and the light at the end */
const LENS = `varying vec2 u;uniform sampler2D tDiffuse,eye;uniform vec2 c;uniform float r0,fall,eyeA,white,t,blur,hole,asp;
float h(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+1.),f.x),f.y);}
void main(){
  vec3 s=vec3(0.);
  for(int i=0;i<10;i++){vec2 q=(u-.5)*(1.-blur*(float(i)+h(u*917.+t)*.9)/10.);s+=vec3(texture2D(tDiffuse,.5+q*(1.+.048*blur)).r,texture2D(tDiffuse,.5+q).g,texture2D(tDiffuse,.5+q*(1.-.048*blur)).b);}
  s/=10.;
  if(eyeA>0.){
    vec2 a=vec2(asp,1.),d=(u-mix(c,vec2(.5),smoothstep(0.,.55,fall)))*a;
    float r=length(d),z=exp(fall*fall*3.1),rs=r0*.215*z,ang=atan(d.y,d.x),rr=max(r-hole*rs*rs*.55/max(r,.001),0.)/z,tw=hole*1.1*exp(-r/(rs*2.4))+hole*fall*.9;
    vec3 e=texture2D(eye,c+vec2(cos(ang+tw),sin(ang+tw))*rr/a).rgb*mix(1.,1.-smoothstep(r0*.98,r0*1.12,rr),smoothstep(.04,.3,fall));
    float x=r/rs,dop=.55+.75*(.5+.5*cos(ang-2.6));vec2 w=vec2(cos(ang),sin(ang));
    float str=.45+.9*ns(w*2.6+vec2(t*.9,x*5.))*ns(w*1.7+vec2(x*22.,-t*1.3)),ra=(x-1.06)/.035,rb=(x-1.3)/.17,ring=exp(-ra*ra)*1.7+exp(-rb*rb)*str*1.15;
    vec2 dt=mat2(cos(.22),sin(.22),-sin(.22),cos(.22))*d/rs;float py=dt.y/(.045+.02*abs(dt.x));
    float plane=exp(-py*py)*smoothstep(1.02,1.25,abs(dt.x))*(1.-smoothstep(1.3,3.3,abs(dt.x)))*(.4+.8*ns(vec2(dt.x*9.-t*4.,dt.y*30.)));
    vec3 glow=mix(vec3(1.,.55,.2),vec3(1.,.9,.72),clamp(ring,0.,1.))*(ring+plane*1.3)*dop*hole;
    e=e*mix(1.,smoothstep(.98,1.04,x),hole)+glow;
    s=mix(s,mix(e,s+glow,(1.-smoothstep(.9,1.,x))*smoothstep(.62,.98,fall)),eyeA);
  }
  vec2 w=(u-.5)*vec2(asp,1.);float d2=length(w);
  s+=white*(vec3(.75,.87,1.)*.02/(d2*d2+.012)+vec3(.8,.9,1.)*.1*pow(max(0.,1.-abs(w.y)*22.),2.)*exp(-abs(w.x)*2.2));
  s*=1.-.35*smoothstep(.45,1.05,d2)*step(.001,fall);s+=(h(u*vec2(1280.,720.)+t)-.5)*.022*step(.001,fall);
  gl_FragColor=vec4(s,1.);
}`

interface Sheet { x: number; y: number; z: number; ry: number; rx: number; rz: number; s: number; big?: boolean }

const SLOW = 14 // milliseconds for one picture. What takes longer is drawn coarser from the start
const HOPELESS = 60 // even the coarsest picture takes this long, so the map opens without the way to it
const pause = () => new Promise((go) => setTimeout(go))
const later = (work: () => void) => { if ('requestIdleCallback' in window) requestIdleCallback(work, { timeout: 3000 }); else setTimeout(work, 1200) }

type Built = NonNullable<Awaited<ReturnType<typeof build>>>
let under = false // only one at a time
let made: { of: LibraryPaper[]; built: ReturnType<typeof build> } | null = null

/** Builds the scene before it is needed, in portions, so that the eye keeps moving. Null when this computer is too slow for it. */
export function prepare(papers: LibraryPaper[]) {
  if (made?.of !== papers) { forget(); made = { of: papers, built: build(papers) } }
  return made!.built
}
/** Gives the memory of the graphics chip back when nobody went in */
export function forget() {
  made?.built.then((b) => b && !b.used && b.dispose(), () => {})
  made = null
}

async function build(papers: LibraryPaper[]) {
  let seed = 5
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const w = innerWidth, h = innerHeight
  const canvas = document.createElement('canvas')
  // Throws without WebGL, before anything is on the page. Then the map simply opens
  const gl = new T.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' })
  gl.outputColorSpace = T.LinearSRGBColorSpace

  const { sheet, cells, years } = await pagesOf(papers, pause)
  const atlas = new T.CanvasTexture(sheet)
  Object.assign(atlas, { anisotropy: 8, flipY: false, colorSpace: T.NoColorSpace })
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(70, w / h, .05, 400)

  // --- The pages: two walls, the large ones in front, and some loose ones
  const all: Sheet[] = []
  for (const side of [-1, 1]) for (let row = -3; row < 4; row++) for (let k = 0; k < 63; k++) for (let d = 0; d < 2; d++) if (rnd() > .13 + d * .35) all.push({ x: side * (3.1 + WALL + d * 2.4 + rnd() * .25), y: row * 2.75 + (rnd() - .5) * .12, z: -k * 3.25 - rnd() * .5, ry: -side * (1.12 + rnd() * .16), rx: 0, rz: (rnd() - .5) * .03, s: 2.15 })
  for (let k = 0; k < 25; k++) { const side = k % 2 ? 1 : -1; all.push({ x: side * (2.35 + rnd() * .35), y: (rnd() - .5) * .8, z: -6 - k * 7.9, ry: -side * (.5 + rnd() * .12), rx: 0, rz: side * (rnd() - .5) * .1, s: 3.1, big: true }) }
  for (let k = 0; k < 110; k++) { const a = rnd() * 6.28, q = 1.5 + rnd() * 2.6; all.push({ x: Math.cos(a) * q, y: (Math.sin(a) > 0 ? 1 : -1) * (2.6 + rnd() * 3), z: -rnd() * LEN, ry: rnd() * 6, rx: rnd() * 2 - 1, rz: rnd() * 6, s: .5 + rnd() * .5 }) }
  const shape = new T.InstancedBufferGeometry(), plane = new T.PlaneGeometry(.75, 1, 1, 8)
  shape.index = plane.index
  shape.attributes.position = plane.attributes.position
  shape.attributes.uv = plane.attributes.uv
  const spots = new Float32Array(all.length * 16), cell = new Float32Array(all.length * 4), goal = new Float32Array(all.length * 4), tint = new Float32Array(all.length * 3).fill(1)
  const m = new T.Matrix4()
  const paperOf = all.map((p, i) => {
    m.compose(new T.Vector3(p.x, p.y, p.z), new T.Quaternion().setFromEuler(new T.Euler(p.rx, p.ry, p.rz)), new T.Vector3(p.s, p.s, p.s)).toArray(spots, i * 16)
    const n = Math.round(clamp((-p.z / LEN) * (SHEETS - 1) + (p.big ? 0 : (rnd() - .5) * 3), 0, SHEETS - 1))
    cell.set([n % 8, n >> 3, n / (SHEETS - 1), rnd()], i * 4)
    goal.set([0, 0, rnd(), p.big ? 1 : .62], i * 4)
    return p.big ? cells[n] : ''
  })
  for (let k = 0; k < 4; k++) shape.setAttribute(`m${k}`, new T.InstancedBufferAttribute(Float32Array.from({ length: all.length * 4 }, (_, i) => spots[(i >> 2) * 16 + k * 4 + (i & 3)]), 4))
  const goals = new T.InstancedBufferAttribute(goal, 4), tints = new T.InstancedBufferAttribute(tint, 3)
  shape.setAttribute('cell', new T.InstancedBufferAttribute(cell, 4))
  shape.setAttribute('goal', goals)
  shape.setAttribute('tint', tints)
  shape.instanceCount = all.length
  const U = { atlas: { value: atlas }, t: { value: 0 }, fold: { value: 0 }, see: { value: 0 }, asp: { value: w / h } }
  const pages = new T.Mesh(shape, new T.ShaderMaterial({ uniforms: U, side: T.DoubleSide, transparent: true, vertexShader: PAGE, fragmentShader: PAPER }))
  pages.frustumCulled = false
  scene.add(pages)

  // --- The lines of light along the walls, from amber to blue
  const at: number[] = [], colour: number[] = []
  const line = (k: number, dim: number) => [1 - .5 * k, .6 + .14 * k, .24 + .76 * k].map((v) => v * dim)
  for (const side of [-1, 1]) {
    for (let row = -4; row < 4; row++) for (const far of [2.75, 3.6, 5.6]) for (let k = 0; k < 21; k++) {
      at.push(side * (far + WALL), row * 2.75 + 1.37, -k * 10, side * (far + WALL), row * 2.75 + 1.37, -k * 10 - 10)
      colour.push(...line(k / 21, far < 3 ? .75 : .3), ...line((k + 1) / 21, far < 3 ? .75 : .3))
    }
    for (let k = 0; k < 63; k++) { at.push(side * (2.75 + WALL), -10, -k * 3.25 + 1.6, side * (2.75 + WALL), 10, -k * 3.25 + 1.6); colour.push(...line(k / 63, .35), ...line(k / 63, .35)) }
  }
  const lines = new T.BufferGeometry()
  lines.setAttribute('position', new T.Float32BufferAttribute(at, 3))
  lines.setAttribute('color', new T.Float32BufferAttribute(colour, 3))
  const light = new T.LineBasicMaterial({ vertexColors: true, transparent: true, blending: T.AdditiveBlending, depthWrite: false })
  scene.add(new T.LineSegments(lines, light))

  await pause()
  const target = new T.WebGLRenderTarget(w, h, { samples: 4, type: T.HalfFloatType })
  const composer = new EffectComposer(gl, target)
  const bloom = new UnrealBloomPass(new T.Vector2(w / 2, h / 2), .5, .55, .72)
  const lens = new ShaderPass({ uniforms: { tDiffuse: { value: null }, eye: { value: null as T.Texture | null }, c: { value: new T.Vector2(.5, .5) }, r0: { value: .4 }, fall: { value: 0 }, eyeA: { value: 1 }, white: { value: 0 }, t: { value: 0 }, blur: { value: 0 }, hole: { value: 0 }, asp: { value: w / h } }, vertexShader: FLAT, fragmentShader: LENS })
  composer.addPass(new RenderPass(scene, camera))
  composer.addPass(bloom)
  composer.addPass(lens)
  const dispose = () => {
    shape.dispose(); plane.dispose(); lines.dispose(); atlas.dispose(); light.dispose()
    ;(pages.material as T.Material).dispose()
    bloom.dispose(); lens.dispose(); composer.dispose(); target.dispose(); gl.dispose(); gl.forceContextLoss()
  }
  const built = { gl, canvas, scene, camera, composer, bloom, lens, U, light, all, paperOf, goal, tint, goals, tints, years, rnd, dispose, sharp: Math.min(1.5, devicePixelRatio || 1), used: false }

  try {
    // The graphics chip translates the programs beside the page. Without this, the first picture stops everything for up to a second
    const passes = new T.Scene()
    for (const m of [bloom.materialHighPassFilter, ...bloom.separableBlurMaterials, bloom.compositeMaterial, bloom.blendMaterial, lens.material]) passes.add(new T.Mesh(plane, m))
    await gl.compileAsync(scene, camera)
    await gl.compileAsync(passes, camera)
    await pause()
    gl.initTexture(atlas)
    await pause()
    // Drawn where nobody sees it: once to load everything, then to learn how long one picture takes
    fitTo(built)
    U.see.value = light.opacity = 1
    const one = new Uint8Array(4), raw = gl.getContext()
    const time = () => { const t = performance.now(); composer.render(); raw.readPixels(0, 0, 1, 1, raw.RGBA, raw.UNSIGNED_BYTE, one); return performance.now() - t }
    time()
    let takes = Infinity
    for (let i = 0; i < 3; i++) { await pause(); takes = Math.min(takes, time()) }
    if (takes * (.6 / built.sharp) ** 2 > HOPELESS) { dispose(); return null }
    if (takes > SLOW) { built.sharp = Math.max(.6, built.sharp * Math.sqrt(SLOW / takes)); fitTo(built); time() }
  } catch (e) {
    dispose()
    throw e
  }
  return built
}

function fitTo({ gl, composer, camera, U, lens, sharp }: Pick<Built, 'gl' | 'composer' | 'camera' | 'U' | 'lens' | 'sharp'>) {
  const w = innerWidth, h = innerHeight
  composer.setPixelRatio(sharp)
  gl.setPixelRatio(sharp)
  gl.setSize(w, h, false)
  composer.setSize(w, h)
  camera.aspect = U.asp.value = lens.uniforms.asp.value = w / h
  camera.updateProjectionMatrix()
}

export function fall({ scene: built, eye, x, y, r, short, open, covered }: Start) {
  if (under || built.used) return
  under = built.used = true
  made = null
  const { canvas, camera, composer, bloom, lens, U, light, all, paperOf, goal, tint, goals, tints, years, rnd } = built
  let w = innerWidth, h = innerHeight
  const picture = new T.CanvasTexture(eye)
  picture.colorSpace = T.NoColorSpace
  lens.uniforms.eye.value = picture
  lens.uniforms.c.value.set(x / w, 1 - y / h)
  lens.uniforms.r0.value = r / h

  // --- On the page
  const box = document.createElement('div'), year = document.createElement('b'), bar = document.createElement('i'), foot = document.createElement('div')
  box.className = 'fall'
  box.setAttribute('aria-hidden', 'true')
  foot.append(year, bar)
  box.append(canvas, foot)
  if (!short) { const hint = document.createElement('small'); hint.textContent = 'Click or press a key to skip'; box.append(hint) }
  document.body.append(box)

  const fit = () => { w = innerWidth; h = innerHeight; fitTo(built) }
  if (canvas.width !== Math.floor(w * built.sharp) || canvas.height !== Math.floor(h * built.sharp)) fit() // the window changed since it was built

  const began = performance.now()
  let hidden = false, opened = false, landing = false, over = false, frame = 0, t = START, gone = 0, waited = 0, last = 0, drawn = 0, flow = 1
  const times: number[] = []
  const map = () => { if (!opened) { opened = true; Stars.wait = true; open() } }
  const end = (ms = 0) => {
    if (over) return
    over = true
    map()
    Stars.wait = false
    Stars.now?.look()
    removeEventListener('keydown', skip, true)
    removeEventListener('pointerdown', skip, true)
    removeEventListener('resize', fit)
    removeEventListener('hashchange', left)
    box.style.transition = `opacity ${ms}ms`
    box.style.opacity = '0'
    setTimeout(() => {
      cancelAnimationFrame(frame)
      box.remove()
      under = false
      later(() => { picture.dispose(); built.dispose() }) // takes a moment, and the map has just begun to move
    }, ms)
  }
  const skip = (e: Event) => {
    if (e instanceof KeyboardEvent && (e.repeat || ['Shift', 'Control', 'Alt', 'Meta'].includes(e.key))) return
    e.preventDefault()
    e.stopPropagation()
    if (performance.now() - began > 400) end(260) // the second half of a double click does not count
  }
  const left = () => { if (!location.hash.startsWith('#/library')) end() }
  addEventListener('keydown', skip, true)
  addEventListener('pointerdown', skip, true)
  addEventListener('resize', fit)
  addEventListener('hashchange', left)
  canvas.addEventListener('webglcontextlost', () => end())

  /** Every page gets a star, the large ones the star of their own paper. The map is on the page already, so the places are the real ones. */
  let order: number[] = []
  const aim = () => {
    const stars = Stars.now?.places_on_page() ?? []
    if (!stars.length) return false
    if (order.length !== stars.length) { order = stars.map((_, i) => i); for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [order[i], order[j]] = [order[j], order[i]] } }
    const own = new Map(stars.map((s) => [s.id, s]))
    for (let i = 0; i < all.length; i++) {
      const s = own.get(paperOf[i]) ?? stars[order[i % order.length]]
      goal[i * 4] = (s.x / w) * 2 - 1
      goal[i * 4 + 1] = 1 - (s.y / h) * 2
      for (let k = 0; k < 3; k++) tint[i * 3 + k] = parseInt(s.color.slice(1 + 2 * k, 3 + 2 * k), 16) / 255
    }
    goals.needsUpdate = tints.needsUpdate = true
    return true
  }

  const draw = () => {
    const z = depth(t), speed = (depth(t + .04) - depth(t - .04)) / .08, u = lens.uniforms
    u.fall.value = t < 1.35 ? 0 : clamp(smooth(1.35, 4.3, t) * .35 + .65 * clamp((t - 1.35) / 2.95) ** 1.8)
    u.hole.value = smooth(1.4, 2.5, t)
    u.eyeA.value = 1 - smooth(4, 4.6, t)
    u.t.value = U.t.value = t
    u.blur.value = clamp(speed / 700, 0, .075) * .55 * (1 - smooth(12, 12.8, t))
    u.white.value = smooth(9.6, 12.5, t) * .75 * (1 - smooth(13, 14.2, t))
    U.see.value = smooth(2.6, 3.8, t)
    U.fold.value = clamp((t - 12.1) / 2.3)
    light.opacity = smooth(3, 4, t) * (1 - smooth(11.8, 12.8, t))
    bloom.strength = .42 * smooth(1.4, 2.4, t) * (1 - smooth(14, 15.2, t))
    camera.position.set(Math.sin(t * .8) * .35, Math.sin(t * .55 + 1) * .5, 2 - z)
    camera.rotation.set(Math.sin(t * .5) * .03, Math.sin(t * .8 + 1.2) * .05, Math.sin(t * .45) * .07)
    composer.render()
    box.style.opacity = String(clamp((t - START) / (short ? .5 : .3)) * (1 - smooth(13.9, END, t)))
    foot.style.opacity = String(years ? smooth(4.3, 5, t) * (1 - smooth(11.9, 12.6, t)) : 0)
    if (years) year.textContent = String(Math.round(years[0] + (years[1] - years[0]) * clamp((z + 6) / (LEN * .93))))
    bar.style.setProperty('--at', String(clamp(z / (LEN * .93))))
  }
  const step = (now: number) => {
    frame = requestAnimationFrame(step)
    const passed = last ? now - last : 0, dt = Math.min(.05, passed / 1000) // after a hiccup it goes on where it was
    last = now
    if (over) return
    // A computer that cannot keep up gets a coarser picture, and if that does not help, the map
    if (document.hidden) times.length = 0
    else if (++drawn > 2) times.push(passed)
    if (times.length > 7) times.shift()
    const usual = times.length < 5 ? 0 : [...times].sort((a, b) => a - b)[times.length >> 1] // the middle one, so that one hiccup does not count
    if (usual > 120 || (usual > 84 && built.sharp <= .6)) return end(260)
    if (usual > 42 && built.sharp > .6) { built.sharp = Math.max(.6, built.sharp * .6); drawn = 0; times.length = 0; fit() }
    if (!hidden && t > START + .55) { hidden = true; covered() }
    if (t >= 2.2) map()
    // While the map is not there yet, it glides on more slowly instead of standing still
    const there = t < LAND - 1.5 || aim()
    flow += ((there ? 1 : clamp((LAND - t) / 1.5, .02)) - flow) * Math.min(1, dt * 6)
    if (!there && t > LAND - .4) { waited += dt; if (waited > 4) return end(260) }
    if (t >= 13.7 && !landing) { landing = true; Stars.wait = false; Stars.now?.look() }
    gone += dt * flow
    t += dt * flow * (short ? pace(Math.min(SHORT, gone)) * (END - START) / WHOLE : 1)
    if (!there) t = Math.min(t, LAND)
    if (t >= END) return end()
    draw()
  }
  frame = requestAnimationFrame(step)
}
