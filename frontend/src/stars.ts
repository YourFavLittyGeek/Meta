export interface Star { id: string; index: number; name: string; topic: number; hollow: boolean; ghost: boolean; mark: boolean; size: number; color: string }
export interface Line { source: string; target: string; kind: 'idea' | 'cites' | 'author'; weight: number }
export interface Topic { name: string; color: string }
interface Sky { stars: Star[]; lines: Line[]; topics: Topic[] }

type P3 = [number, number, number]
/** A star with its place in its group, and where it is on the page now */
interface Spot extends Star { at: P3; phase: number; born: number; x: number; y: number; z: number; r: number; near: number }
interface Group { at: P3; r: number; spin: number }
interface Link { a: Spot; b: Spot; kind: Line['kind']; ghost: boolean }

const INK = '232,238,255'
const EYE = 1500 // how far away you stand
const IDLE = 90_000
const TILT = 0.16
const BELOW = 84 // room for the years and the star at the bottom
const ease = (x: number) => 1 - (1 - x) ** 3
const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(',')
/** The same number between 0 and 1 for the same text, so a paper has the same place each time */
const seeded = (text: string) => {
  let h = 2166136261
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619)
  return () => { h = Math.imul(h ^ (h >>> 15), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); return ((h ^= h >>> 16) >>> 0) / 4294967296 }
}

/** The map in 3D: every topic is a ball of stars. React decides what is on it, and this draws it. */
export class Stars {
  /** The map on the page, for the way to it. While `wait` is on, it stands still and draws nothing. */
  static now: Stars | null = null
  static wait = false
  private canvas = document.createElement('canvas')
  private c = this.canvas.getContext('2d')!
  private w = 0
  private h = 0
  private spots: Spot[] = []
  private byId = new Map<string, Spot>()
  private links: Link[] = []
  private topics: Topic[] = []
  private counts: number[] = []
  private groups: Group[] = []
  private places = new Map<string, P3>()
  private near = new Map<string, Set<string>>()
  private chosen: Spot | null = null
  private hover: Spot | null = null
  private lit: Set<string> | null = null
  private path: string[] = []
  private since = 0
  private view = { yaw: 0, pitch: TILT, zoom: 1, x: 0, y: 0 }
  private goal: typeof this.view | null = null
  private moved = false
  private held: number | null = null // the topic that stays in the middle while the map turns
  private was = { yaw: 0, pitch: TILT }
  private beside = 0 // how much of the left side lies behind the glass sidebar. The papers stay beside it.
  private spin = 1
  private sky: HTMLCanvasElement | null = null
  private painting: Generator<void, HTMLCanvasElement> | null = null // the night, while it is being painted
  private ready = false // drawn once behind the way to it
  private bright = Array.from({ length: 130 }, () => ({ x: Math.random(), y: Math.random(), size: Math.random() ** 3, phase: Math.random() * 6.28, pace: 500 + Math.random() * 1400 }))
  private meteor = { start: 0, x: 0, y: 0, turn: 0 }
  private nextMeteor = performance.now() + 2500
  private glows = new Map<string, HTMLCanvasElement>()
  private fingers = new Map<number, { x: number; y: number }>()
  private frame = 0
  private last = 0
  private touched = performance.now()
  private stops: (() => void)[] = []
  readonly calm = matchMedia('(prefers-reduced-motion: reduce)').matches

  constructor(private el: HTMLElement, private onChoose: (id: string | null) => void) {
    this.canvas.style.cssText = 'display:block;width:100%;height:100%'
    el.append(this.canvas)
    Stars.now = this
    this.listen()
    const size = new ResizeObserver(() => {
      const dpr = Math.min(2, devicePixelRatio || 1) // sharper than this costs time and shows no difference
      const first = !this.w
      this.w = el.clientWidth; this.h = el.clientHeight
      this.beside = Math.max(0, -el.offsetLeft)
      this.canvas.width = this.w * dpr; this.canvas.height = this.h * dpr
      this.sky = this.painting = null
      if (!this.moved) { this.view = this.fitted(); this.goal = null } else if (this.held !== null) {
        if (first) this.view = this.fitted() // asked for before the page had a size: it starts from the whole map and goes in
        this.fly(this.held)
      }
      this.wake()
    })
    size.observe(el)
    const back = () => { if (!document.hidden) this.wake() }
    document.addEventListener('visibilitychange', back)
    this.stops.push(() => size.disconnect(), () => document.removeEventListener('visibilitychange', back))
  }

  // --- What the page can ask for -------------------------------------------------------------------

  show(sky: Sky) {
    const before = this.byId
    const now = performance.now()
    const wait = Math.min(1100, sky.stars.length * 12) // the first ones light up one after the other
    const counts = sky.topics.map((_, k) => sky.stars.filter((s) => s.topic === k).length)
    if (sky.topics.map((t) => t.name).join() !== this.topics.map((t) => t.name).join() || counts.some((n, k) => n > this.counts[k])) {
      this.counts = counts
      this.groups = this.arrange(counts)
      this.places.clear()
      if (this.held !== null) { this.held = null; this.moved = false } // the topics are other ones now
    }
    this.topics = sky.topics
    this.near = new Map()
    for (const l of sky.lines) for (const [a, b] of [[l.source, l.target], [l.target, l.source]]) this.near.set(a, (this.near.get(a) ?? new Set()).add(b))
    this.settle(sky.stars)
    this.spots = sky.stars.map((s) => ({ ...s, at: this.places.get(s.id)!, phase: seeded(s.id)() * 6.28, born: before.get(s.id)?.born ?? now + (before.size ? 0 : Math.random() * wait), x: 0, y: 0, z: 0, r: 0, near: 0 }))
    this.byId = new Map(this.spots.map((s) => [s.id, s]))
    this.links = sky.lines.flatMap((l) => { const [a, b] = [this.byId.get(l.source), this.byId.get(l.target)]; return a && b ? [{ a, b, kind: l.kind, ghost: a.ghost || b.ghost }] : [] })
    this.chosen = (this.chosen && this.byId.get(this.chosen.id)) ?? null
    this.hover = null
    if (!this.moved) this.view = this.fitted()
    this.wake()
  }
  look() { this.wake() }
  /** Where the stars are in the window */
  places_on_page() {
    if (!this.w || !this.h) return []
    this.project()
    const { left, top } = this.canvas.getBoundingClientRect()
    return this.spots.filter((s) => !s.ghost).map((s) => ({ id: s.id, x: left + s.x, y: top + s.y, color: s.color }))
  }
  light_up(found: Set<string> | null) { this.lit = found; this.wake() }
  connect(path: string[]) { this.path = path; this.since = performance.now(); this.wake() }
  all() { this.moved = false; this.held = null; this.go(this.fitted()) }
  /** Goes to one topic, which then stays in the middle. */
  fly(topic: number) {
    const g = this.groups[topic]
    if (!g) return
    this.held = topic
    this.moved = true
    if (!this.w) return
    const view = { yaw: 0, pitch: TILT, zoom: Math.min(5, Math.max(0.3, Math.min(this.w - this.beside, this.h - 190) / (g.r * 2.5))), x: 0, y: 0 }
    const [x, y] = this.middle(topic, view)
    this.go({ ...view, x: -x, y: 6 - y })
  }
  neighbours(of: string) { return this.near.get(of) ?? new Set<string>() }
  choose(star: string | null) {
    this.chosen = (star && this.byId.get(star)) || null
    this.path = []
    this.since = performance.now()
    this.wake()
  }
  /** Where a star is on the page beside the sidebar, after moving it into view if needed. */
  place(star: string, wide: boolean) {
    const s = this.byId.get(star)
    if (!s || !this.w) return null
    this.project()
    const to = wide ? { x: this.beside + (this.w - this.beside) * 0.4, y: this.h / 2 } : { x: this.w / 2, y: this.h * 0.18 } // on a phone the window takes the lower part
    if (wide && s.x > this.beside + 20 && s.y > 20 && s.x < this.w - 20 && s.y < this.h - 20) return { x: s.x - this.beside, y: s.y }
    this.moved = true
    this.go({ ...this.view, x: this.view.x + to.x - s.x, y: this.view.y + to.y - s.y })
    return { x: to.x - this.beside, y: to.y }
  }
  /** The map as it is now. */
  picture() { this.draw(performance.now()); return new Promise<Blob>((done, fail) => this.canvas.toBlob((b) => (b ? done(b) : fail(new Error('The map could not be saved.'))), 'image/png')) }
  close() { if (Stars.now === this) Stars.now = null; cancelAnimationFrame(this.frame); this.stops.forEach((s) => s()); this.canvas.remove() }

  // --- Places --------------------------------------------------------------------------------------

  /** The largest topic in the middle and the others around it, wider than high like the page. */
  private arrange(counts: number[]): Group[] {
    const groups: Group[] = counts.map((n, k) => ({ at: [0, 0, 0], r: Math.max(30, 9 * Math.sqrt(n)), spin: (k % 2 ? -1 : 1) * (0.035 + (k % 3) * 0.012) }))
    const put: Group[] = []
    for (const g of [...groups].sort((a, b) => b.r - a.r)) {
      for (let t = 0; t < 4000; t++) {
        const [a, d] = [t * 0.21, t * 0.32]
        const [x, y] = [Math.cos(a) * d * 1.55, Math.sin(a) * d * 0.85]
        if (put.every((o) => Math.hypot(o.at[0] - x, (o.at[1] - y) * 0.92) > o.r + g.r + 30)) { g.at = [x, y, put.length ? (put.length % 2 ? 1 : -1) * Math.min(110, d * 0.3) : 0]; break }
      }
      put.push(g)
    }
    return groups
  }
  /** Most stars are on the surface of their ball, and papers with similar ideas are pulled together. */
  private settle(stars: Star[]) {
    const fresh: { s: Star; d: number }[] = []
    const reach = Math.max(120, ...this.groups.map((g) => Math.hypot(...g.at) + g.r))
    for (const s of stars) {
      if (this.places.has(s.id)) continue
      const next = seeded(s.id)
      const group = this.groups[s.topic]
      const up = next() * 2 - 1
      const turn = next() * 6.283
      const flat = Math.sqrt(1 - up * up)
      const d = group ? group.r * (next() < 0.7 ? 0.94 + next() * 0.08 : 0.3 + next() * 0.6) : reach * (0.5 + next() * 0.6)
      this.places.set(s.id, [flat * Math.cos(turn) * d, up * d * (group ? 1 : 0.55), flat * Math.sin(turn) * d])
      if (group) fresh.push({ s, d })
    }
    const topic = new Map(stars.map((s) => [s.id, s.topic]))
    for (let i = 0; i < 9; i++) for (const { s, d } of fresh) {
      const p = this.places.get(s.id)!
      for (const n of this.neighbours(s.id)) if (topic.get(n) === s.topic) { const q = this.places.get(n)!; for (const k of [0, 1, 2]) p[k] += (q[k] - p[k]) * 0.018 }
      const long = Math.hypot(...p) || 1
      for (const k of [0, 1, 2]) p[k] *= d / long
    }
  }
  private fitted() {
    const g = this.groups.length ? this.groups : [{ at: [0, 0, 0] as P3, r: 150, spin: 0 }]
    const side = (k: 0 | 1, s: 1 | -1) => s * Math.max(...g.map((x) => s * x.at[k] + x.r))
    const [l, r, t, b] = [side(0, -1), side(0, 1), side(1, -1), side(1, 1)]
    const zoom = Math.min(2.6, Math.max(0.05, Math.min((this.w - this.beside - 70) / (r - l), (this.h - 100 - BELOW) / (b - t)) * 0.95))
    return { yaw: 0, pitch: TILT, zoom, x: (-(l + r) / 2) * zoom, y: (-(t + b) / 2) * zoom + 14 - BELOW / 2 }
  }
  private go(view: typeof this.view) { if (this.calm) this.view = view; else this.goal = view; this.wake() }

  /** Where the middle of a topic is, before the map is moved */
  private middle(topic: number, { yaw, pitch, zoom }: { yaw: number; pitch: number; zoom: number }) {
    const [a, b, d] = this.groups[topic].at
    const x = a * Math.cos(yaw) + d * Math.sin(yaw)
    const z = d * Math.cos(yaw) - a * Math.sin(yaw)
    const f = EYE / Math.max(200, EYE + z * Math.cos(pitch) + b * Math.sin(pitch))
    return [x * f * zoom, (b * Math.cos(pitch) - z * Math.sin(pitch)) * f * zoom]
  }

  private project() {
    if (this.held !== null && !this.goal && (this.was.yaw !== this.view.yaw || this.was.pitch !== this.view.pitch)) {
      const before = this.middle(this.held, { ...this.was, zoom: this.view.zoom })
      const after = this.middle(this.held, this.view)
      this.view.x += before[0] - after[0]
      this.view.y += before[1] - after[1]
    }
    this.was = { yaw: this.view.yaw, pitch: this.view.pitch }
    const { yaw, pitch, zoom, x: px, y: py } = this.view
    const [cy, sy, cp, sp] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)]
    const turn = this.groups.map((g) => { const a = this.turned * g.spin; return [Math.cos(a), Math.sin(a)] })
    const all = Math.max(0.55, Math.min(2.4, Math.sqrt(zoom)))
    for (const s of this.spots) {
      let [x, y, z] = s.at
      const g = this.groups[s.topic]
      if (g) { const [c, n] = turn[s.topic]; [x, z] = [x * c + z * n, z * c - x * n]; x += g.at[0]; y += g.at[1]; z += g.at[2] }
      ;[x, z] = [x * cy + z * sy, z * cy - x * sy]
      ;[y, z] = [y * cp - z * sp, z * cp + y * sp]
      const f = EYE / Math.max(200, EYE + z)
      s.x = (this.w + this.beside) / 2 + px + x * f * zoom
      s.y = this.h / 2 + py + y * f * zoom
      s.z = z
      s.near = Math.max(0, Math.min(1, 0.5 - z / (2 * ((g?.r ?? 300) + 60)))) // 1 in front, 0 behind
      s.r = ((s.hollow ? 1.05 : 1.6) + (s.size - 2.4) * 0.5) * all * f * (0.7 + 0.5 * s.near)
    }
  }
  private turned = 0

  // --- Mouse and touch -----------------------------------------------------------------------------

  private listen() {
    const { el } = this
    const at = (e: MouseEvent) => { const b = el.getBoundingClientRect(); return { x: e.clientX - b.left, y: e.clientY - b.top } }
    let travel = 0
    let pan = false
    const down = (e: PointerEvent) => {
      if (e.button > 2) return
      this.fingers.set(e.pointerId, at(e))
      if (this.fingers.size === 1) travel = 0
      pan = e.button === 2 || e.shiftKey
      el.setPointerCapture(e.pointerId)
      this.goal = null
      this.wake()
    }
    const move = (e: PointerEvent) => {
      const p = at(e)
      const was = this.fingers.get(e.pointerId)
      if (!was) {
        this.hover = this.under(p.x, p.y, 9)
        el.style.cursor = this.hover ? 'pointer' : 'grab'
        return this.wake()
      }
      const [dx, dy] = [p.x - was.x, p.y - was.y]
      travel += Math.abs(dx) + Math.abs(dy)
      const other = [...this.fingers].find(([k]) => k !== e.pointerId)?.[1]
      if (other) { // two fingers: move and zoom
        this.zoom(Math.hypot(p.x - other.x, p.y - other.y) / Math.max(1, Math.hypot(was.x - other.x, was.y - other.y)), (p.x + other.x) / 2, (p.y + other.y) / 2)
        this.view.x += dx / 2; this.view.y += dy / 2
      } else if (travel > 5) {
        this.moved = true
        if (pan) { this.view.x += dx; this.view.y += dy } else {
          this.view.yaw += dx * 0.005
          this.view.pitch = Math.max(-1.3, Math.min(1.3, this.view.pitch + dy * 0.004))
        }
        el.style.cursor = 'grabbing'
      }
      this.fingers.set(e.pointerId, p)
      this.wake()
    }
    const up = (e: PointerEvent) => {
      if (!this.fingers.delete(e.pointerId) || e.type !== 'pointerup' || travel > 5 || e.button === 2) return
      const p = at(e)
      this.onChoose(this.under(p.x, p.y, e.pointerType === 'mouse' ? 9 : 20)?.id ?? null)
    }
    const wheel = (e: WheelEvent) => { e.preventDefault(); const p = at(e); this.goal = null; this.zoom(Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) * 0.004), p.x, p.y); this.wake() }
    const leave = () => { this.hover = null; this.wake() }
    const menu = (e: Event) => e.preventDefault()
    const events: [string, (e: never) => void][] = [['pointerdown', down], ['pointermove', move], ['pointerup', up], ['pointercancel', up], ['wheel', wheel], ['pointerleave', leave], ['contextmenu', menu]]
    for (const [name, run] of events) { el.addEventListener(name, run as EventListener, { passive: false }); this.stops.push(() => el.removeEventListener(name, run as EventListener)) }
  }
  private zoom(by: number, x: number, y: number) {
    const zoom = Math.max(0.08, Math.min(9, this.view.zoom * by))
    const k = zoom / this.view.zoom
    const [mx, my] = [x - (this.w + this.beside) / 2, y - this.h / 2]
    this.view.x = mx - (mx - this.view.x) * k
    this.view.y = my - (my - this.view.y) * k
    this.view.zoom = zoom
    this.moved = true
  }
  private under(x: number, y: number, reach: number) {
    let best: Spot | null = null
    let least = Infinity
    for (const s of this.spots) {
      const d = Math.hypot(s.x - x, s.y - y)
      if (d < Math.max(reach, s.r + 5) && d - s.near * 4 < least) { best = s; least = d - s.near * 4 }
    }
    return best
  }

  // --- Drawing -------------------------------------------------------------------------------------

  private wake() { this.touched = performance.now(); if (!this.frame) { this.last = 0; this.frame = requestAnimationFrame(this.tick) } }
  private tick = (now: number) => {
    // Nobody looks at it, or nothing moves: stop drawing, and save the battery
    if (document.hidden || performance.now() - this.touched > (this.calm ? 400 : IDLE)) { this.frame = 0; return }
    this.frame = requestAnimationFrame(this.tick)
    if (Stars.wait) { // gets ready a little at a time, so that the way to it does not stop when it ends
      this.last = 0
      if (!this.w || !this.spots.length || this.ready) return
      if (this.sky || this.night_for(4)) { this.ready = true; this.draw(performance.now()) }
      return
    }
    const busy = this.fingers.size > 0 || !!this.goal || performance.now() - this.since < 1000
    if (!busy && now - this.last < (this.spots.length > 900 ? 48 : 30)) return
    const dt = this.last ? Math.min(100, now - this.last) : 16
    this.last = now
    if (!this.calm) { // the balls turn slowly, and wait while you look at a paper
      const quiet = Math.max(0, Math.min(1, (IDLE - 3000 - (performance.now() - this.touched)) / 3000))
      this.spin += ((this.chosen || this.hover || this.path.length || this.fingers.size ? 0 : quiet) - this.spin) * Math.min(1, dt / 350)
      this.turned += (dt / 1000) * this.spin
    }
    if (this.goal) {
      const k = 1 - Math.exp(-dt / 130)
      let rest = 0
      for (const key of ['yaw', 'pitch', 'zoom', 'x', 'y'] as const) { const d = this.goal[key] - this.view[key]; this.view[key] += d * k; rest += Math.abs(d) * (key === 'x' || key === 'y' ? 0.02 : 1) }
      if (rest < 0.01) { this.view = this.goal; this.goal = null }
    }
    this.draw(performance.now())
  }

  private draw(now: number) {
    if (!this.w || !this.h) return
    const { c } = this
    this.project()
    const dpr = this.canvas.width / this.w
    c.setTransform(dpr, 0, 0, dpr, 0, 0)
    c.globalAlpha = 1
    this.night(c, now)
    c.globalCompositeOperation = 'lighter'
    this.threads(c)
    for (const s of [...this.spots].sort((a, b) => b.z - a.z)) this.star(c, s, now)
    c.globalCompositeOperation = 'source-over'
    this.way(c, now)
    this.names(c)
    if (this.chosen && !this.calm) this.ring(c, this.chosen, now)
  }

  /** The night behind the map: thousands of small stars and the Milky Way, painted once, then the brighter ones that twinkle. */
  private night(c: CanvasRenderingContext2D, now: number) {
    if (!this.sky) this.night_for(Infinity)
    const wide = this.w
    const shift = (((-this.view.yaw * 0.16 * wide + this.view.x * 0.05) % wide) + wide) % wide // far away, so it moves less
    c.drawImage(this.sky!, shift, 0, wide, this.h)
    c.drawImage(this.sky!, shift - wide, 0, wide, this.h)
    for (const b of this.bright) {
      const x = (b.x * wide + shift * 1.0) % wide
      const y = b.y * this.h
      const on = this.calm ? 0.8 : 0.5 + 0.5 * Math.sin(now / b.pace + b.phase)
      const r = 0.55 + b.size * 0.9
      c.fillStyle = `rgba(${INK},${0.25 + 0.65 * on})`
      c.beginPath(); c.arc(x, y, r, 0, 6.3); c.fill()
      if (b.size > 0.45) { // the brightest have a small cross of light
        const long = (3 + b.size * 5) * (0.5 + 0.5 * on)
        c.strokeStyle = `rgba(${INK},${0.32 * on})`; c.lineWidth = 0.5
        c.beginPath(); c.moveTo(x - long, y); c.lineTo(x + long, y); c.moveTo(x, y - long); c.lineTo(x, y + long); c.stroke()
      }
    }
    if (this.calm) return
    const m = this.meteor
    if (now > this.nextMeteor) { this.meteor = { start: now, x: 0.05 + Math.random() * 0.65, y: Math.random() * 0.35, turn: 0.3 + Math.random() * 0.4 }; this.nextMeteor = now + 7000 + Math.random() * 9000; return }
    const p = (now - m.start) / 1200
    if (!m.start || p >= 1) return
    const [dx, dy] = [Math.cos(m.turn), Math.sin(m.turn)]
    const [x, y] = [m.x * wide + dx * 460 * p, m.y * this.h + dy * 460 * p]
    const a = Math.sin(Math.PI * p)
    const tail = c.createLinearGradient(x - dx * 130, y - dy * 130, x, y)
    tail.addColorStop(0, `rgba(${INK},0)`); tail.addColorStop(1, `rgba(${INK},${0.9 * a})`)
    c.strokeStyle = tail; c.lineWidth = 1.4; c.lineCap = 'round'
    c.beginPath(); c.moveTo(x - dx * 130, y - dy * 130); c.lineTo(x, y); c.stroke()
    c.globalAlpha = a
    c.drawImage(this.glow('#dfe9ff'), x - 9, y - 9, 18, 18)
    c.globalAlpha = 1
  }
  /** Paints the night for so many milliseconds. True once it is finished. */
  private night_for(ms: number) {
    const until = performance.now() + ms
    this.painting ??= this.paint()
    for (;;) {
      const next = this.painting.next()
      if (next.done) { this.sky = next.value; this.painting = null; return true }
      if (performance.now() > until) return false
    }
  }
  private *paint(): Generator<void, HTMLCanvasElement> {
    const dpr = this.canvas.width / this.w
    const sky = document.createElement('canvas')
    sky.width = this.canvas.width; sky.height = this.canvas.height
    const c = sky.getContext('2d')!
    const [w, h] = [this.w, this.h]
    c.scale(dpr, dpr)
    c.fillStyle = '#02040a'; c.fillRect(0, 0, w, h)
    const next = seeded('night')
    const band = (x: number) => h * (0.5 - 0.27 * Math.sin((x / w) * 6.283 + 0.6)) // meets itself at the edges
    const thick = () => (next() + next() + next() + next() - 2) * h * 0.2
    c.globalCompositeOperation = 'lighter'
    for (let i = 0; i < 130; i++) {
      if (i % 8 === 7) yield
      const x = next() * w; const y = band(x) + thick() * 0.75; const r = 50 + next() * 120
      for (const at of [x - w, x, x + w]) {
        if (at < -r || at > w + r) continue
        const g = c.createRadialGradient(at, y, 0, at, y, r)
        g.addColorStop(0, ['rgba(92,108,175,.03)', 'rgba(118,98,170,.025)', 'rgba(150,130,125,.02)'][i % 3]); g.addColorStop(1, 'rgba(0,0,0,0)')
        c.fillStyle = g; c.fillRect(at - r, y - r, 2 * r, 2 * r)
      }
    }
    const colors = ['210,222,255', '255,238,214', '176,202,255', '255,255,255', '255,214,184']
    for (let i = 0; i < (w * h) / 340; i++) {
      if (i % 200 === 199) yield
      const milky = next() < 0.55
      const x = next() * w
      const y = milky ? band(x) + thick() : next() * h
      const big = next() ** 5
      c.fillStyle = `rgba(${colors[Math.floor(next() * 5)]},${(milky ? 0.16 : 0.22) + next() * 0.5 + big * 0.3})`
      c.beginPath(); c.arc(x, y, 0.28 + big * 0.85, 0, 6.3); c.fill()
    }
    return sky
  }

  private grown(s: Spot, now: number) { return this.calm ? 1 : ease(Math.max(0, Math.min(1, (now - s.born) / 800))) }
  private shown(s: Spot) {
    if (this.path.length) return this.path.includes(s.id)
    if (this.lit) return this.lit.has(s.id)
    return !this.chosen || s === this.chosen || this.neighbours(this.chosen.id).has(s.id)
  }
  private bow(a: Spot, b: Spot) { const k = a.topic === b.topic ? 0.05 : 0.13; return [(a.x + b.x) / 2 + (b.y - a.y) * k, (a.y + b.y) / 2 - (b.x - a.x) * k] }

  /** Hair-thin lines, drawn together by colour so that thousands cost little. */
  private threads(c: CanvasRenderingContext2D) {
    const now = performance.now()
    const focus = this.chosen ?? this.hover
    const quiet = this.chosen || this.path.length || this.lit
    const crowd = Math.max(0.35, Math.min(1, 600 / Math.max(1, this.links.length)))
    const sets = new Map<string, Path2D>()
    for (const l of this.links) {
      const { a, b } = l
      if (now < a.born || now < b.born) continue
      if ((a.x < 0 && b.x < 0) || (a.y < 0 && b.y < 0) || (a.x > this.w && b.x > this.w) || (a.y > this.h && b.y > this.h)) continue
      const mine = !!focus && !this.path.length && (a === focus || b === focus)
      const depth = Math.round((a.near + b.near) * 1.5) // four steps
      const key = `${a.color}|${mine ? 'on' : quiet ? 'off' : depth}|${l.ghost ? 1 : 0}|${l.kind === 'cites' ? 1 : 0}`
      let path = sets.get(key)
      if (!path) sets.set(key, (path = new Path2D()))
      const [x, y] = this.bow(a, b)
      path.moveTo(a.x, a.y); path.quadraticCurveTo(x, y, b.x, b.y)
    }
    for (const [key, path] of sets) {
      const [color, how, ghost, cites] = key.split('|')
      const a = how === 'on' ? 0.6 : how === 'off' ? 0.035 : (0.07 + 0.055 * +how + (cites === '1' ? 0.04 : 0)) * crowd
      c.strokeStyle = `rgba(${rgb(color)},${a})`
      c.lineWidth = how === 'on' ? 0.7 : 0.45
      if (ghost === '1') c.setLineDash([2, 3])
      c.stroke(path)
      c.setLineDash([])
    }
  }

  /** A white-hot point in a soft light of its colour */
  private glow(color: string) {
    let g = this.glows.get(color)
    if (!g) {
      g = document.createElement('canvas')
      g.width = g.height = 96
      const c = g.getContext('2d')!
      const v = rgb(color)
      const w = c.createRadialGradient(48, 48, 0, 48, 48, 48)
      for (const [at, a] of [[0, 1], [0.1, 0.9], [0.18, 0.5], [0.36, 0.18], [0.65, 0.05], [1, 0]]) w.addColorStop(at, `rgba(${at === 0 ? '255,255,255' : v},${a})`)
      c.fillStyle = w; c.fillRect(0, 0, 96, 96)
      this.glows.set(color, g)
    }
    return g
  }
  private star(c: CanvasRenderingContext2D, s: Spot, now: number) {
    const grown = this.grown(s, now)
    if (!grown || s.x < -60 || s.y < -60 || s.x > this.w + 60 || s.y > this.h + 60) return
    const front = s === this.hover || s === this.chosen
    const twinkle = this.calm ? 1 : 1 + 0.17 * Math.sin(now / 560 + s.phase * 3) * Math.sin(now / 1430 + s.phase)
    const r = Math.max(0.75, s.r) * grown * (front ? 1.5 : 1)
    c.globalAlpha = (this.shown(s) ? 0.42 + 0.58 * s.near : 0.13) * Math.min(1, grown)
    if (front) c.globalAlpha = 1
    if (s.hollow && !front) c.globalAlpha *= 0.62 // excluded: a faint star
    if (s.ghost) {
      c.strokeStyle = `rgba(${rgb(s.color)},.85)`; c.lineWidth = 0.8
      c.setLineDash([1.6, 1.6])
      c.beginPath(); c.arc(s.x, s.y, r + 1.1, 0, 6.3); c.stroke(); c.setLineDash([])
      if (front) c.drawImage(this.glow(s.color), s.x - r * 5, s.y - r * 5, r * 10, r * 10)
    } else {
      const w = r * 6.2 * twinkle * (front ? 1.25 : 1)
      c.drawImage(this.glow(s.color), s.x - w, s.y - w, 2 * w, 2 * w)
      if (s.size > 5 && !s.hollow && this.shown(s)) { // papers that many others cite shine with a fine cross
        c.strokeStyle = `rgba(${rgb(s.color)},.45)`; c.lineWidth = 0.5
        const long = w * 1.15
        c.beginPath(); c.moveTo(s.x - long, s.y); c.lineTo(s.x + long, s.y); c.moveTo(s.x, s.y - long); c.lineTo(s.x, s.y + long); c.stroke()
      }
    }
    if (s.mark) { c.strokeStyle = 'rgba(255,255,255,.9)'; c.lineWidth = 0.7; c.beginPath(); c.arc(s.x, s.y, r + 3.6, 0, 6.3); c.stroke() }
    c.globalAlpha = 1
  }

  /** The way between two papers, one step after the other */
  private way(c: CanvasRenderingContext2D, now: number) {
    for (let i = 0; i + 1 < this.path.length; i++) {
      const [a, b] = [this.byId.get(this.path[i]), this.byId.get(this.path[i + 1])]
      const p = this.calm ? 1 : ease(Math.max(0, Math.min(1, (now - this.since - i * 350) / 820)))
      if (!a || !b || !p) continue
      const [x, y] = this.bow(a, b)
      c.strokeStyle = `rgba(${rgb(a.color)},.95)`; c.lineWidth = 1.1
      c.beginPath(); c.moveTo(a.x, a.y)
      for (let k = 1; k <= 20; k++) { const t = (p * k) / 20; const w = 1 - t; c.lineTo(w * w * a.x + 2 * w * t * x + t * t * b.x, w * w * a.y + 2 * w * t * y + t * t * b.y) }
      c.stroke()
    }
  }
  private ring(c: CanvasRenderingContext2D, s: Spot, now: number) {
    const p = (now - this.since) / 820
    if (p >= 1) return
    c.strokeStyle = `rgba(${rgb(s.color)},${0.8 * (1 - p)})`; c.lineWidth = 1.2 * (1 - p) + 0.2
    c.beginPath(); c.arc(s.x, s.y, s.r + 42 * ease(p), 0, 6.3); c.stroke()
  }

  private names(c: CanvasRenderingContext2D) {
    const used: number[][] = []
    c.textAlign = 'center'; c.lineJoin = 'round'
    const write = (text: string, x: number, y: number, size: number, color: string, weight = 400) => {
      c.font = `${weight} ${size}px "IBM Plex Sans", sans-serif`
      const half = c.measureText(text).width / 2 + 3
      const box = [x - half, y - size + 1, x + half, y + 3]
      if (used.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) return false
      used.push(box)
      c.lineWidth = 4; c.strokeStyle = 'rgba(2,4,10,.8)'; c.strokeText(text, x, y)
      c.fillStyle = color; c.fillText(text, x, y)
      return true
    }
    const quiet = this.chosen || this.path.length || this.lit
    const topics = () => this.topics.forEach((t, k) => {
      const mine = this.spots.filter((s) => s.topic === k && !s.ghost)
      if (mine.length < 3) return
      const x = mine.reduce((n, s) => n + s.x, 0) / mine.length
      const top = mine.reduce((n, s) => Math.min(n, s.y), Infinity)
      const a = quiet ? 0.4 : 0.95
      if (write(t.name, x, top - 24, 14, `rgba(${rgb(t.color)},${a})`, 500)) write(`${mine.length} papers`, x, top - 7, 12, `rgba(150,161,190,${a})`)
    })
    if (!quiet) topics()
    const close = this.view.zoom > 3
    const weight = (s: Spot) => (s === this.chosen || s === this.hover ? 1000 : s.size + s.near * 3)
    this.spots.filter((s) => s === this.hover || s === this.chosen || ((quiet || (close && s.near > 0.5)) && this.shown(s))).sort((a, b) => weight(b) - weight(a)).slice(0, 60)
      .forEach((s) => write(s.name, s.x, s.y + s.r + 15, 12, '#e6ebfa'))
    if (quiet) topics()
  }
}
