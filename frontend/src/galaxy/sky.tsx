/** What moves: planets that turn, stars that glimmer, shooting stars, and the camera that goes from one page to the next. */
import { useEffect, useRef, type RefObject } from 'react'
import { flushSync } from 'react-dom'

export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches

// ---- Planets that turn ----
// A map of the whole surface is laid around a ball, with the same light as in the still picture below it.
const maps = import.meta.glob<string>('./art/spin/*.webp', { query: '?url', import: 'default', eager: true })
const mapOf = (id: string) => maps[`./art/spin/${id}.webp`]
type Look = { turn: number; from: number; tilt: number; gain: number; air?: [number, number, number]; size?: number }
/** turn: seconds for one full turn, the other way round if negative */
const LOOKS: Record<string, Look> = {
  earth: { turn: 90, from: 0.32, tilt: 0.4, gain: 1.5, air: [0.35, 0.6, 1] }, mercury: { turn: 170, from: 0.4, tilt: 0, gain: 1.5 }, titan: { turn: 130, from: 0.3, tilt: 0.3, gain: 1.2, air: [1, 0.65, 0.2] }, europa: { turn: 110, from: 0.2, tilt: 0.1, gain: 1.25 },
  mars: { turn: 95, from: 0.1, tilt: 0.4, gain: 1.5, air: [1, 0.5, 0.3] }, saturn: { turn: 60, from: 0.2, tilt: 0.42, gain: 1.2, size: 0.4 }, venus: { turn: -160, from: 0.2, tilt: 0.1, gain: 1.2, air: [1, 0.8, 0.4] }, pluto: { turn: 140, from: 0.42, tilt: 0.2, gain: 1.25 },
  jupiter: { turn: 60, from: 0.42, tilt: 0.06, gain: 1.2 }, neptune: { turn: 80, from: 0.3, tilt: 0.45, gain: 1.4, air: [0.3, 0.5, 1] }, uranus: { turn: 90, from: 0.1, tilt: 1.5, gain: 1, air: [0.5, 0.95, 1] }, rimal: { turn: 100, from: 0.1, tilt: 0.4, gain: 1.4, air: [1, 0.6, 0.35] },
  callisto: { turn: 130, from: 0.5, tilt: 0.1, gain: 1.1 }, ganymede: { turn: 120, from: 0.1, tilt: 0.15, gain: 1.3 }, io: { turn: 85, from: 0.6, tilt: 0.1, gain: 1.35 }, ceres: { turn: 75, from: 0.35, tilt: 0.1, gain: 1.2 },
}
const SHADE = `#version 300 es
precision highp float;
uniform sampler2D map; uniform float turn, tilt, gain, lod, edge; uniform vec3 air; in vec2 at; out vec4 colour;
void main() {
  float d = length(at), inside = 1. - smoothstep(1. - edge, 1. + edge * .4, d);
  if (inside <= 0.) { colour = vec4(0.); return; }
  float z = sqrt(max(0., 1. - d * d)), x = at.x * cos(tilt) - at.y * sin(tilt), y = at.x * sin(tilt) + at.y * cos(tilt);
  vec3 c = pow(textureLod(map, vec2(atan(x, z) / 6.2831853 + turn, .5 - asin(clamp(y, -1., 1.)) / 3.1415927), lod).rgb, vec3(2.2));
  float light = smoothstep(-.05, 1., dot(vec3(at, z), vec3(-.74, .40, .52)));
  c = c * light * gain + pow(air, vec3(2.2)) * smoothstep(.8, 1., d) * light * .35;
  c = pow(clamp(c * (2.51 * c + .03) / (c * (2.43 * c + .59) + .14), 0., 1.), vec3(1. / 2.2));
  colour = vec4(c * inside, inside);
}`
type Ball = { id: string; el: HTMLCanvasElement; seen: boolean; map?: WebGLTexture; wide: number }
const balls = new Set<Ball>()
let gl: WebGL2RenderingContext | null = null, place: Record<string, WebGLUniformLocation | null> = {}, frame = 0, last = 0
const textures = new Map<string, { map: WebGLTexture; wide: number }>()

/** One hidden canvas draws all planets, because a browser allows only a few of these at once. False where the computer can't do it: then the still pictures stay. */
function ready() {
  if (gl && !gl.isContextLost()) return true
  textures.clear()
  const c = document.createElement('canvas')
  gl = c.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false })
  if (!gl) return false
  const g = gl, prog = g.createProgram()!
  for (const [kind, text] of [[g.VERTEX_SHADER, '#version 300 es\nin vec2 p; out vec2 at; uniform float room; void main() { at = p * room; gl_Position = vec4(p, 0., 1.); }'], [g.FRAGMENT_SHADER, SHADE]] as [number, string][]) { const s = g.createShader(kind)!; g.shaderSource(s, text); g.compileShader(s); g.attachShader(prog, s) }
  g.bindAttribLocation(prog, 0, 'p'); g.linkProgram(prog)
  if (!g.getProgramParameter(prog, g.LINK_STATUS)) { gl = null; return false }
  g.useProgram(prog); g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW); g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0)
  place = Object.fromEntries(['turn', 'tilt', 'gain', 'lod', 'edge', 'air', 'room'].map((n) => [n, g.getUniformLocation(prog, n)]))
  return true
}
async function wrap(b: Ball) {
  const there = textures.get(b.id)
  if (there) { b.map = there.map; b.wide = there.wide; return }
  const img = new Image(); img.src = mapOf(b.id); await img.decode()
  if (!gl || !balls.has(b)) return
  let t = textures.get(b.id)
  if (!t) {
    const map = gl.createTexture()!
    gl.bindTexture(gl.TEXTURE_2D, map); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img); gl.generateMipmap(gl.TEXTURE_2D)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    textures.set(b.id, t = { map, wide: img.naturalWidth })
  }
  b.map = t.map; b.wide = t.wide
}
const ROOM = 1.02 // the canvas is a little larger than the ball, for a soft edge
function paint(b: Ball, size: number, now: number) {
  if (!gl || !b.map) return
  const look = LOOKS[b.id], big = gl.canvas
  if (b.el.width !== size) b.el.width = b.el.height = size
  if (big.width < size) big.width = big.height = size
  gl.viewport(0, 0, size, size); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.bindTexture(gl.TEXTURE_2D, b.map)
  gl.uniform1f(place.turn, (look.from + now / 1000 / look.turn) % 1); gl.uniform1f(place.tilt, look.tilt); gl.uniform1f(place.gain, look.gain); gl.uniform1f(place.room, ROOM); gl.uniform1f(place.edge, 3 / size); gl.uniform3fv(place.air, look.air ?? [0, 0, 0])
  gl.uniform1f(place.lod, Math.max(0, Math.log2(b.wide / (Math.PI * size))))
  gl.drawArrays(gl.TRIANGLES, 0, 3)
  const to = b.el.getContext('2d')!
  to.clearRect(0, 0, size, size); to.drawImage(big, 0, big.height - size, size, size, 0, 0, size, size)
  b.el.dataset.on = ''
}
function draw(now: number) {
  frame = balls.size ? requestAnimationFrame(draw) : 0
  if (now - last < 30 || document.hidden || !gl || gl.isContextLost()) return // 30 pictures a second are enough for a slow turn
  last = now
  const sharp = Math.min(2, devicePixelRatio)
  for (const b of balls) {
    if (!b.seen || !b.map) continue
    // As sharp as it is large on the screen, also while the camera comes closer. In steps, so that it doesn't start anew at every picture.
    const size = Math.min(1100, Math.ceil((b.el.getBoundingClientRect().width * sharp) / 48) * 48)
    if (size) paint(b, size, now)
  }
}
/** Lies exactly on the ball in the still picture */
export function Globe({ id }: { id: string }) {
  const el = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (calm() || !ready()) return
    const b: Ball = { id, el: el.current!, seen: false, wide: 1024 }, look = new IntersectionObserver(([e]) => { b.seen = e.isIntersecting })
    balls.add(b); look.observe(b.el); wrap(b).catch(() => {})
    if (!frame) frame = requestAnimationFrame(draw)
    return () => { balls.delete(b); look.disconnect() }
  }, [id])
  // In the pictures, the ball is 600 of 720 wide
  return <canvas ref={el} className="globe" aria-hidden="true" style={{ width: `${(LOOKS[id].size ?? 600 / 720) * ROOM * 100}%` }} />
}
export const ringInFront = mapOf('saturn-ring')

// ---- Stars that glimmer, shooting stars, and now and then a meteor ----
type Streak = { x: number; y: number; vx: number; vy: number; age: number; life: number; long: number; wide: number; fire: boolean; sparks: { x: number; y: number; vx: number; vy: number; age: number }[] }
export function Meteors({ box }: { box?: RefObject<HTMLElement | null> }) {
  const el = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const c = el.current!, to = c.getContext('2d')
    if (calm() || !to) return
    const r = Math.random, stars = Array.from({ length: 110 }, () => ({ x: r(), y: r(), size: 0.5 + r() ** 3 * 1.5, speed: 0.4 + r() * 1.6, from: r() * 7, warm: r() > 0.75 }))
    const flying: Streak[] = []
    let id = 0, before = 0, next = 1200, fire = 6000, W = 0, H = 0
    const fit = () => { const k = Math.min(2, devicePixelRatio); W = c.clientWidth; H = c.clientHeight; c.width = W * k; c.height = H * k; to.setTransform(k, 0, 0, k, 0, 0) }
    const watch = new ResizeObserver(fit); watch.observe(c); fit()
    const start = (fire: boolean) => {
      const left = r() > 0.35, a = (fire ? 0.2 : 0.3) + r() * 0.35, v = fire ? 0.2 + r() * 0.08 : 0.65 + r() * 0.5
      flying.push({ x: left ? r() * W * 0.65 : W * (0.35 + r() * 0.65), y: r() * H * (fire ? 0.25 : 0.55), vx: Math.cos(a) * v * (left ? 1 : -1), vy: Math.sin(a) * v, age: 0, life: fire ? 3400 : 700 + r() * 700, long: fire ? 190 : 90 + r() * 130, wide: fire ? 3 : 1 + r(), fire, sparks: [] })
    }
    const step = (now: number) => {
      id = requestAnimationFrame(step)
      const dt = Math.min(50, now - before); before = now
      if (document.hidden) return
      to.clearRect(0, 0, W, H)
      const move = box?.current ? -new DOMMatrixReadOnly(getComputedStyle(box.current).transform).m41 : 0
      for (const s of stars) { const g = 0.5 + 0.5 * Math.sin(now / 1000 * s.speed + s.from); to.globalAlpha = 0.12 + 0.75 * g * g; to.fillStyle = s.warm ? '#ffdcb4' : '#dcebff'; to.beginPath(); to.arc((((s.x * W - move) % W) + W) % W, s.y * H, s.size, 0, 6.3); to.fill() }
      if ((next -= dt) < 0) { start(false); if (r() > 0.75) start(false); next = 1600 + r() * 3800 }
      if ((fire -= dt) < 0) { start(true); fire = 15000 + r() * 14000 }
      to.lineCap = 'round'
      for (let i = flying.length - 1; i >= 0; i--) {
        const m = flying[i]; m.age += dt; m.x += m.vx * dt; m.y += m.vy * dt
        if (m.age > m.life) { flying.splice(i, 1); continue }
        const v = Math.hypot(m.vx, m.vy), show = Math.sin(Math.PI * (m.age / m.life)) ** 0.7, long = m.long * Math.min(1, m.age / 250), tx = m.x - (m.vx / v) * long, ty = m.y - (m.vy / v) * long
        const line = (w: number, near: string, far: string) => { const g = to.createLinearGradient(m.x, m.y, tx, ty); g.addColorStop(0, near); g.addColorStop(1, far); to.strokeStyle = g; to.lineWidth = w; to.beginPath(); to.moveTo(m.x, m.y); to.lineTo(tx, ty); to.stroke() }
        to.globalAlpha = show
        if (m.fire) {
          line(m.wide * 3.6, 'rgb(255 120 40 / .3)', 'rgb(255 60 10 / 0)'); line(m.wide, 'rgb(255 226 170 / .95)', 'rgb(255 110 30 / 0)')
          const g = to.createRadialGradient(m.x, m.y, 0, m.x, m.y, 20); g.addColorStop(0, 'rgb(255 246 220 / .95)'); g.addColorStop(0.16, 'rgb(255 190 100 / .6)'); g.addColorStop(1, 'rgb(255 90 20 / 0)'); to.fillStyle = g; to.beginPath(); to.arc(m.x, m.y, 20, 0, 6.3); to.fill()
          if (r() < dt / 45) m.sparks.push({ x: m.x, y: m.y, vx: m.vx * 0.35 + (r() - 0.5) * 0.03, vy: m.vy * 0.35 + (r() - 0.4) * 0.03, age: 0 })
          for (const p of m.sparks) { p.age += dt; p.x += p.vx * dt; p.y += p.vy * dt; const k = 1 - p.age / 900; if (k > 0) { to.globalAlpha = show * k; to.fillStyle = '#ffb066'; to.beginPath(); to.arc(p.x, p.y, 1.3 * k + 0.3, 0, 6.3); to.fill() } }
        } else line(m.wide, 'rgb(255 255 255 / .95)', 'rgb(170 205 255 / 0)')
      }
      to.globalAlpha = 1
    }
    id = requestAnimationFrame((t) => { before = t; step(t) })
    return () => { cancelAnimationFrame(id); watch.disconnect() }
  }, [box])
  return <canvas ref={el} className="meteors" aria-hidden="true" />
}

// ---- The camera ----
export const EASE = 'cubic-bezier(.62, 0, .18, 1)'
const now = () => document.querySelector<HTMLElement>('.g-now')
/** The ball of a planet on the screen: its middle and its radius */
function discOf(planet: string, box: DOMRect) {
  const r = now()?.querySelector(`.planet[href$="/${planet}"] .globe`)?.getBoundingClientRect()
  return r && r.width ? { x: r.left + r.width / 2 - box.left, y: r.top + r.height / 2 - box.top, r: r.width / 2 / ROOM } : null
}
/** A still copy of the page, so that the old one can leave while the new one comes */
function copyOf(from: HTMLElement, sharp?: string) {
  for (const b of balls) if (b.id === sharp && b.map) paint(b, 1100, performance.now())
  const ghost = document.createElement('div'), old = from.firstElementChild
  ghost.className = 'g-ghost'; ghost.inert = true; ghost.setAttribute('aria-hidden', 'true')
  if (!old) return ghost
  const copy = old.cloneNode(true) as HTMLElement, a = [old, ...old.querySelectorAll('*')], b = [copy, ...copy.querySelectorAll('*')]
  ghost.append(copy); from.parentElement!.append(ghost)
  a.forEach((el, i) => {
    const to = b[i] as HTMLElement
    if (el instanceof HTMLCanvasElement && el.width) (to as HTMLCanvasElement).getContext('2d')!.drawImage(el, 0, 0)
    if (el.scrollTop || el.scrollLeft) { to.scrollTop = el.scrollTop; to.scrollLeft = el.scrollLeft }
    if (el.matches('.stars, .land, .line-in, .planet, .g-back, .g-back > div')) to.style.transform = getComputedStyle(el).transform
  })
  return ghost
}
let hit = { x: 0, y: 0, at: -1e9 }, leaving: (() => void) | null = null
if (typeof addEventListener === 'function') addEventListener('pointerdown', (e) => { hit = { x: e.clientX, y: e.clientY, at: performance.now() } }, true)
export type Way = { go: 'in' | 'out' | 'left' | 'right'; planet?: string }
/** Changes the page in one movement. Left and right pull the pages past like a tape. In and out fly through a planet, or just closer and further away. */
export function travel(way: Way, change: () => void) {
  const page = now()
  leaving?.()
  if (!page || calm() || document.hidden || !page.animate) return change()
  const box = page.getBoundingClientRect(), before = way.planet && way.go === 'in' ? discOf(way.planet, box) : null, ghost = copyOf(page, way.planet)
  flushSync(change)
  const disc = before ?? (way.planet && way.go === 'out' ? discOf(way.planet, box) : null), moves: Animation[] = []
  const run = (el: Element, frames: Keyframe[], duration: number, easing = EASE) => { const m = el.animate(frames, { duration, easing, fill: 'both' }); moves.push(m) }
  const lands = [ghost, page].map((x) => x.querySelector<HTMLImageElement>('.galaxy > .land')), side = way.go === 'left' ? -1 : 1
  if (way.go === 'left' || way.go === 'right') {
    if (lands[0] && lands[1] && lands[0].src === lands[1].src) {
      // The same sky or landscape stays, and only what stands in front of it moves
      const t = lands[0].style.transform
      if (t && t !== 'none') lands[1].animate([{ transform: t }, { transform: 'none', offset: 1 }], { duration: 9000, easing: 'ease-in-out' })
      lands[0].remove(); ghost.classList.add('g-clear')
      for (const [root, from, to] of [[ghost, 0, -side], [page, side, 0]] as [Element, number, number][]) for (const el of root.firstElementChild!.children) if (!el.matches('.land, .meteors')) run(el, [{ transform: `translateX(${from * box.width}px)` }, { transform: `translateX(${to * box.width}px)` }], 850)
    } else {
      run(ghost, [{ transform: 'none' }, { transform: `translateX(${-side * 100}%)` }], 950); run(page, [{ transform: `translateX(${side * 100}%)` }, { transform: 'none' }], 950)
    }
  } else if (disc) {
    // The ball grows until it fills the screen, and its surface turns into the landscape
    const cx = box.width / 2, cy = box.height / 2, k = (Math.hypot(cx, cy) * 1.06) / disc.r, big = `translate(${cx - disc.x}px, ${cy - disc.y}px) scale(${k})`, small = `circle(${disc.r}px at ${disc.x}px ${disc.y}px)`, full = `circle(${disc.r * k}px at ${cx}px ${cy}px)`
    const sky = way.go === 'in' ? ghost : page, land = way.go === 'in' ? page : ghost, turn = (f: Keyframe[]) => (way.go === 'in' ? f : f.reverse())
    sky.style.transformOrigin = `${disc.x}px ${disc.y}px`; sky.style.zIndex = '0'; land.style.zIndex = '1'
    if (way.go === 'in') ghost.classList.add('g-bare')
    // First only the pictures, then the words
    for (const el of land.querySelectorAll('.world > :not(.land)')) run(el, way.go === 'in' ? [{ opacity: 0 }, { opacity: 0, offset: 0.62 }, { opacity: 1 }] : [{ opacity: 1 }, { opacity: 0, offset: 0.22 }, { opacity: 0 }], 1350, 'linear')
    if (way.go === 'out') for (const el of page.querySelectorAll('.g-sky > :is(header, .sky-tools, .sky-next, .parts, .g-arrow), .planet span')) run(el, [{ opacity: 0 }, { opacity: 0, offset: 0.7 }, { opacity: 1 }], 1350, 'linear')
    run(sky, turn([{ transform: 'none' }, { transform: big }]), 1350)
    run(land, turn([{ clipPath: small }, { clipPath: full }]), 1350)
    run(land, way.go === 'in' ? [{ opacity: 0, offset: 0 }, { opacity: 0, offset: 0.18 }, { opacity: 1, offset: 0.6 }, { opacity: 1, offset: 1 }] : [{ opacity: 1, offset: 0 }, { opacity: 1, offset: 0.4 }, { opacity: 0, offset: 0.85 }, { opacity: 0, offset: 1 }], 1350, 'linear')
  } else {
    const fresh = performance.now() - hit.at < 1500 && hit.x >= box.left, at = way.go === 'in' && fresh ? `${hit.x - box.left}px ${hit.y - box.top}px` : '50% 45%', near = way.go === 'in'
    ghost.style.transformOrigin = page.style.transformOrigin = at; ghost.style.zIndex = '1'
    run(ghost, [{ transform: 'none', opacity: 1 }, { opacity: 0, offset: 0.75 }, { transform: `scale(${near ? 1.45 : 0.78})`, opacity: 0 }], 850); run(page, [{ transform: `scale(${near ? 0.84 : 1.2})` }, { transform: 'none' }], 850)
  }
  const end = () => { if (leaving !== end) return; leaving = null; moves.forEach((m) => m.cancel()); ghost.remove(); page.style.transformOrigin = page.style.zIndex = '' }
  leaving = end
  Promise.all(moves.map((m) => m.finished)).then(end, () => {})
}
