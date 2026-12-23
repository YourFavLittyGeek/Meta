import ForceGraph from 'force-graph'

export interface Star { id: string; index: number; name: string; topic: number; hollow: boolean; ghost: boolean; mark: boolean; size: number; color: string; x?: number; y?: number; vx?: number; vy?: number; phase?: number; at?: [number, number]; born?: number; glow?: number }
export interface Line { source: string | Star; target: string | Star; kind: 'idea' | 'cites' | 'author'; weight: number }
export interface Topic { name: string; color: string }
interface Sky { stars: Star[]; lines: Line[]; topics: Topic[] }

const PARTS = 34
const FAR = 46
const MS = 820
const IDLE = 90_000
const DUST = 170
const id = (x: string | Star) => (typeof x === 'string' ? x : x.id)
const ease = (x: number) => 1 - (1 - x) ** 3
const alpha = (hex: string, a: number, up = 0, to = 255) => {
  const v = [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - up) + to * up))
  return `rgba(${v.join(',')},${a})`
}

/** The moving map. React decides what is on it, and this draws it. */
export class Stars {
  private g: ForceGraph<Star, Line>
  private sky: Sky = { stars: [], lines: [], topics: [] }
  private near = new Map<string, Set<string>>()
  private chosen: Star | null = null
  private hover: Star | null = null
  private lit: Set<string> | null = null
  private path: string[] = []
  private since = 0
  /** Points of light on their way along a line */
  private lights: { line: Line; from: boolean; start: number; ms: number }[] = []
  private dust = Array.from({ length: DUST }, () => ({ x: Math.random(), y: Math.random(), far: 0.15 + Math.random() * 0.85, phase: Math.random() * 6.28 }))
  private meteor = { start: 0, x: 0, y: 0, turn: 0 }
  private nextMeteor = performance.now() + 4000
  private mouse: { x: number; y: number } | null = null
  private sparks: { a: number; d: number; s: number; w: number }[] = []
  private halos = new Map<string, HTMLCanvasElement>()
  private light = false
  private font = '"IBM Plex Sans", sans-serif'
  private moved = false
  private touched = performance.now()
  private asleep = false
  private timer = 0
  private stops: (() => void)[] = []
  readonly calm = matchMedia('(prefers-reduced-motion: reduce)').matches

  constructor(private el: HTMLElement, onChoose: (id: string | null) => void) {
    const g = new ForceGraph<Star, Line>(el)
    this.g = g
    g.backgroundColor('rgba(0,0,0,0)').nodeId('id').nodeLabel(() => '').autoPauseRedraw(false).minZoom(0.1).maxZoom(9).nodeVal((n) => n.size ** 2 / 7).enableNodeDrag(false)
      .linkCanvasObject((l, c) => this.line(l, c)).nodeCanvasObject((n, c) => this.star(n, c)).onRenderFramePre((c, z) => this.before(c, z)).nodePointerAreaPaint((n, color, c) => { const [x, y] = this.at(n); c.fillStyle = color; c.beginPath(); c.arc(x, y, n.size + 2, 0, 7); c.fill() })
      .onRenderFramePost((c, z) => this.top(c, z))
      .onNodeHover((n) => { this.hover = n; el.style.cursor = n ? 'pointer' : '' })
      .onNodeClick((n) => onChoose(n.id)).onBackgroundClick(() => onChoose(null)).cooldownTime(6000)
    g.d3Force('charge')?.strength(-26).distanceMax(320)
    g.d3Force('link')?.distance((l: Line) => ((l.source as Star).topic === (l.target as Star).topic ? 16 : 70)).strength((l: Line) => ((l.source as Star).topic === (l.target as Star).topic ? 0.45 : 0.015))
    let all: Star[] = []
    const home = (a: number) => {
      const n = this.sky.topics.length || 1
      const wide = Math.sqrt(all.length) * (n > 1 ? 6.8 : 0)
      for (const s of all) {
        const turn = (s.topic / n) * 2 * Math.PI
        const far = s.topic < 0 ? 0 : wide * (n > 7 && s.topic % 2 ? 0.55 : 1)
        s.vx! += (Math.cos(turn) * far * 1.6 - s.x!) * 0.05 * a
        s.vy! += (Math.sin(turn) * far - s.y!) * 0.06 * a
      }
    }
    home.initialize = (n: Star[]) => { all = n }
    g.d3Force('home', home)
    const fit = () => { if (!this.moved) g.zoomToFit(0, 60) }
    g.onEngineTick(fit).onEngineStop(fit)
    const on = <K extends keyof HTMLElementEventMap>(name: K, run: () => void) => {
      el.addEventListener(name, run, { passive: true })
      this.stops.push(() => el.removeEventListener(name, run))
    }
    on('pointerdown', () => { this.moved = true; this.wake() })
    on('wheel', () => { this.moved = true; this.wake() })
    const move = (e: PointerEvent) => { const b = el.getBoundingClientRect(); this.mouse = e.pointerType === 'mouse' ? { x: e.clientX - b.left, y: e.clientY - b.top } : null; this.wake() }
    const leave = () => { this.mouse = null }
    el.addEventListener('pointermove', move, { passive: true })
    el.addEventListener('pointerleave', leave)
    this.stops.push(() => el.removeEventListener('pointermove', move), () => el.removeEventListener('pointerleave', leave))
    const size = new ResizeObserver(() => { g.width(el.clientWidth).height(el.clientHeight); fit(); this.wake() })
    size.observe(el)
    const theme = new MutationObserver(() => this.theme())
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    // Nobody looks at it: stop drawing, and save the battery
    this.timer = window.setInterval(() => {
      if (!this.asleep && (document.hidden || performance.now() - this.touched > (this.calm ? 7000 : IDLE))) { this.asleep = true; g.pauseAnimation() }
    }, 1000)
    const back = () => { if (!document.hidden) this.wake() }
    document.addEventListener('visibilitychange', back)
    this.stops.push(() => size.disconnect(), () => theme.disconnect(), () => clearInterval(this.timer), () => document.removeEventListener('visibilitychange', back))
    this.theme()
  }

  /** With very many stars, or when the computer asks for less motion, they do not drift. */
  private still() { return this.calm || this.sky.stars.length > 900 }
  private wake() {
    this.touched = performance.now()
    if (this.asleep) { this.asleep = false; this.g.resumeAnimation() }
  }
  private theme() { this.light = document.documentElement.dataset.theme === 'light'; this.halos.clear(); this.wake() }

  show(sky: Sky) {
    const before = new Map(this.sky.stars.map((s) => [s.id, s]))
    // A star keeps its place when others come or go
    const now = performance.now()
    const wait = Math.min(1100, sky.stars.length * 12) // the first ones light up one after the other
    const stars = sky.stars.map((s) => { const b = before.get(s.id); return b ? Object.assign(b, s) : { ...s, phase: Math.random() * 6.28, born: now + (before.size ? 0 : Math.random() * wait) } })
    this.lights = []
    this.sky = { ...sky, stars }
    this.near = new Map()
    for (const l of sky.lines) for (const [a, b] of [[id(l.source), id(l.target)], [id(l.target), id(l.source)]]) this.near.set(a, (this.near.get(a) ?? new Set()).add(b))
    this.g.graphData({ nodes: stars, links: sky.lines.map((l) => ({ ...l, source: id(l.source), target: id(l.target) })) })
    this.wake()
  }
  recolor(color: (s: Star) => string) { for (const s of this.sky.stars) s.color = color(s); this.wake() }
  light_up(found: Set<string> | null) { this.lit = found; this.wake() }
  connect(path: string[]) { this.path = path; this.since = performance.now(); this.wake() }
  all() { this.moved = false; this.g.zoomToFit(this.calm ? 0 : 500, 60); this.wake() }
  neighbours(of: string) { return this.near.get(of) ?? new Set<string>() }

  choose(star: string | null) {
    this.chosen = this.sky.stars.find((s) => s.id === star) ?? null
    this.path = []
    this.since = performance.now()
    this.sparks = Array.from({ length: PARTS }, (_, i) => ({ a: (i / PARTS) * 6.28 + Math.random() * 0.3, d: 0.45 + Math.random() * 0.75, s: 0.5 + Math.random() * 0.9, w: Math.random() * 0.5 }))
    this.wake()
  }
  /** Where a star is on the page, after moving it into view if needed. */
  place(star: string, wide: boolean) {
    const s = this.sky.stars.find((x) => x.id === star)
    if (!s || s.x === undefined) return null
    if (!wide) { // the window takes the lower part, so the star goes above it
      this.moved = true
      this.g.centerAt(s.x, s.y! + (this.el.clientHeight * 0.32) / this.g.zoom(), this.calm ? 0 : 400)
      return { x: this.el.clientWidth / 2, y: 0 }
    }
    const at = this.g.graph2ScreenCoords(...this.at(s))
    if (at.x < 20 || at.y < 20 || at.x > this.el.clientWidth - 20 || at.y > this.el.clientHeight - 20) {
      this.moved = true
      this.g.centerAt(s.x, s.y!, 0)
      return this.g.graph2ScreenCoords(s.x, s.y!)
    }
    return at
  }
  close() { this.stops.forEach((s) => s()); this.g._destructor() }

  private at(s: Star): [number, number] { return s.at ?? [s.x!, s.y!] }

  /** Once for each picture: where every star is now, and the sky behind them. */
  private before(c: CanvasRenderingContext2D, z: number) {
    const now = performance.now()
    this.move(now, z)
    if (this.calm) return
    const { width, height } = c.canvas
    const dpr = width / Math.max(1, this.el.clientWidth)
    const { x: cx, y: cy } = this.g.centerAt()
    c.save()
    c.setTransform(1, 0, 0, 1, 0, 0)
    const ink = this.light ? '70,95,150' : '205,218,255'
    for (const d of this.dust) { // the far ones move less than the near ones when the map moves
      const wrap = (v: number) => ((v % 1) + 1) % 1
      const x = wrap(d.x - (cx * z * d.far * 0.14) / this.el.clientWidth + now * 0.0000016 * d.far) * width
      const y = wrap(d.y - (cy * z * d.far * 0.14) / this.el.clientHeight) * height
      c.fillStyle = `rgba(${ink},${(this.light ? 0.4 : 0.7) * d.far * (0.55 + 0.45 * Math.sin(now / 900 + d.phase))})`
      c.beginPath(); c.arc(x, y, (0.5 + d.far * 0.9) * dpr, 0, 7); c.fill()
    }
    const m = this.meteor
    if (now > this.nextMeteor) { Object.assign(m, { start: now, x: 0.1 + Math.random() * 0.6, y: Math.random() * 0.4, turn: 0.35 + Math.random() * 0.4 }); this.nextMeteor = now + 7000 + Math.random() * 9000 }
    const p = (now - m.start) / 1100
    if (m.start && p < 1) {
      const [dx, dy] = [Math.cos(m.turn) * dpr, Math.sin(m.turn) * dpr]
      const [x, y] = [m.x * width + dx * 420 * p, m.y * height + dy * 420 * p]
      const tail = c.createLinearGradient(x - dx * 90, y - dy * 90, x, y)
      tail.addColorStop(0, `rgba(${ink},0)`)
      tail.addColorStop(1, `rgba(${ink},${0.75 * Math.sin(Math.PI * p)})`)
      c.strokeStyle = tail; c.lineWidth = 1.5 * dpr; c.beginPath(); c.moveTo(x - dx * 90, y - dy * 90); c.lineTo(x, y); c.stroke()
    }
    c.restore()
  }

  /** Topics sway around their middle, stars float, and the ones near the pointer lean towards it. */
  private move(now: number, z: number) {
    if (this.still()) { for (const s of this.sky.stars) s.at = undefined; return }
    const quiet = Math.max(0, Math.min(1, (IDLE - 3000 - (now - this.touched)) / 3000)) // comes to rest before it sleeps
    const middle = new Map<number, [number, number, number]>()
    for (const s of this.sky.stars) if (s.x !== undefined) { const m = middle.get(s.topic) ?? [0, 0, 0]; m[0] += s.x; m[1] += s.y!; m[2]++; middle.set(s.topic, m) }
    const mouse = this.mouse && this.g.screen2GraphCoords(this.mouse.x, this.mouse.y)
    const reach = 90 / z
    const t = now / 1000
    for (const s of this.sky.stars) {
      if (s.x === undefined) continue
      const [mx, my, n] = middle.get(s.topic)!
      const [ox, oy] = [mx / n, my / n]
      const turn = Math.sin(t * 0.22 + s.topic * 1.7) * 0.11 * quiet
      const breath = 1 + Math.sin(t * 0.5 + s.topic) * 0.025 * quiet
      const [dx, dy] = [(s.x - ox) * breath, (s.y! - oy) * breath]
      let x = ox + dx * Math.cos(turn) - dy * Math.sin(turn) + Math.sin(t * 0.7 + s.phase!) * 1.8 * quiet
      let y = oy + dx * Math.sin(turn) + dy * Math.cos(turn) + Math.cos(t * 0.55 + s.phase! * 2) * 1.8 * quiet
      const near = mouse ? Math.max(0, 1 - Math.hypot(mouse.x - x, mouse.y - y) / reach) : 0
      s.glow = (s.glow ?? 0) + (near - (s.glow ?? 0)) * 0.12
      if (mouse) { x += (mouse.x - x) * s.glow * 0.14; y += (mouse.y - y) * s.glow * 0.14 }
      s.at = [x, y]
    }
  }
  /** 0 before a star lights up, a little over 1 as it does, then 1 */
  private grown(s: Star) {
    if (this.calm || !s.born) return 1
    const p = Math.max(0, Math.min(1, (performance.now() - s.born) / 700))
    return p === 0 ? 0 : 1 + 2.2 * (p - 1) ** 3 + 1.2 * (p - 1) ** 2
  }
  /** Lights run along the lines, and only along those of the star you look at. */
  private run(c: CanvasRenderingContext2D) {
    if (this.calm) return
    const now = performance.now()
    const { links } = this.g.graphData() as { links: Line[] }
    const focus = this.chosen ?? this.hover
    const ends = (l: Line) => [l.source as Star, l.target as Star]
    const fits = (l: Line) => {
      const [a, b] = ends(l)
      if (this.path.length) { const [i, j] = [this.path.indexOf(a.id), this.path.indexOf(b.id)]; return i >= 0 && j >= 0 && Math.abs(i - j) === 1 }
      return focus ? a === focus || b === focus : !this.lit || (this.lit.has(a.id) && this.lit.has(b.id))
    }
    this.lights = this.lights.filter((p) => now - p.start < p.ms && fits(p.line))
    const most = focus || this.path.length ? 14 : Math.min(34, 4 + links.length / 7)
    if (links.length && this.lights.length < most && Math.random() < 0.35) {
      const pool = focus || this.path.length || this.lit ? links.filter(fits) : links
      const line = pool[Math.floor(Math.random() * pool.length)]
      if (line) this.lights.push({ line, from: focus ? line.source === focus : line.kind === 'cites' || Math.random() < 0.5, start: now, ms: 1300 + Math.random() * 1300 })
    }
    for (const p of this.lights) {
      const [a, b] = ends(p.line)
      if (a?.x === undefined || b?.x === undefined || this.grown(a) < 1 || this.grown(b) < 1) continue
      const t = (now - p.start) / p.ms
      const color = (p.from ? a : b).color
      for (let i = 0; i < 5; i++) { // a head and a short tail
        const [x, y] = this.along(a, b, p.from ? Math.max(0, t - i * 0.025) : Math.min(1, 1 - t + i * 0.025))
        c.fillStyle = alpha(color, Math.sin(Math.PI * t) * (1 - i / 5), 0.45, this.light ? 0 : 255)
        c.beginPath(); c.arc(x, y, 1.15 - i * 0.17, 0, 7); c.fill()
      }
    }
  }
  private bend(a: Star, b: Star) {
    const [[x, y], [u, v]] = [this.at(a), this.at(b)]
    return [(x + u) / 2 + (v - y) * 0.12, (y + v) / 2 - (u - x) * 0.12]
  }
  private along(a: Star, b: Star, t: number) {
    const [[x, y], [cx, cy], [u, v]] = [this.at(a), this.bend(a, b), this.at(b)]
    const w = 1 - t
    return [w * w * x + 2 * w * t * cx + t * t * u, w * w * y + 2 * w * t * cy + t * t * v]
  }
  private shown(s: Star) {
    if (this.path.length) return this.path.includes(s.id)
    if (this.lit) return this.lit.has(s.id)
    return !this.chosen || s === this.chosen || this.neighbours(this.chosen.id).has(s.id)
  }
  private halo(color: string) {
    let c = this.halos.get(color)
    if (!c) {
      c = document.createElement('canvas')
      c.width = c.height = 64
      const x = c.getContext('2d')!
      const w = x.createRadialGradient(32, 32, 7, 32, 32, 32)
      w.addColorStop(0, alpha(color, this.light ? 0.2 : 0.36))
      w.addColorStop(1, alpha(color, 0))
      x.fillStyle = w
      x.fillRect(0, 0, 64, 64)
      this.halos.set(color, c)
    }
    return c
  }

  private line(l: Line, c: CanvasRenderingContext2D) {
    const a = l.source as Star
    const b = l.target as Star
    if (a?.x === undefined || b?.x === undefined) return // its ends have no place yet
    const [x, y] = this.at(a)
    const [u, v] = this.at(b)
    const [cx, cy] = this.bend(a, b)
    const shown = Math.min(1, this.grown(a), this.grown(b))
    if (!shown) return
    const looked = !this.chosen && !this.path.length && (a === this.hover || b === this.hover)
    const step = this.path.length ? this.path.findIndex((p, i) => (p === a.id && this.path[i + 1] === b.id) || (p === b.id && this.path[i + 1] === a.id)) : -1
    const on = this.path.length ? step >= 0 : !!this.chosen && (a === this.chosen || b === this.chosen)
    const dim = this.chosen || this.path.length || this.lit
    c.lineWidth = looked ? 0.9 : 0.55
    c.strokeStyle = alpha(a.color, (looked ? 0.62 : dim ? 0.07 : l.kind === 'idea' ? 0.24 : 0.36) * (this.light ? 1.5 : 1) * shown)
    if (a.ghost || b.ghost) c.setLineDash([2, 2])
    c.beginPath(); c.moveTo(x, y); c.quadraticCurveTo(cx, cy, u, v); c.stroke()
    c.setLineDash([])
    if (!on) return
    const from = step >= 0 ? this.path[step] : this.chosen!.id
    const [sx, sy, ex, ey] = from === a.id ? [x, y, u, v] : [u, v, x, y]
    const p = this.calm ? 1 : ease(Math.max(0, Math.min(1, (performance.now() - this.since - Math.max(0, step) * 350) / MS)))
    c.strokeStyle = alpha(from === a.id ? a.color : b.color, 0.95, 0.25, this.light ? 0 : 255)
    c.lineWidth = step >= 0 ? 1.5 : 0.9
    c.beginPath(); c.moveTo(sx, sy)
    for (let i = 1; i <= 16; i++) { const t = (p * i) / 16; const w = 1 - t; c.lineTo(w * w * sx + 2 * w * t * cx + t * t * ex, w * w * sy + 2 * w * t * cy + t * t * ey) }
    c.stroke()
  }

  private star(n: Star, c: CanvasRenderingContext2D) {
    const [x, y] = this.at(n)
    const front = n === this.hover || n === this.chosen
    const pop = n === this.chosen && !this.calm ? 1 + 0.45 * Math.max(0, 1 - (performance.now() - this.since) / 300) : 1
    const grown = this.grown(n)
    if (!grown) return
    const r = n.size * pop * grown * (1 + 0.3 * (n.glow ?? 0)) * (front ? 1.15 : 1)
    const twinkle = this.calm ? 1 : 1 + 0.16 * Math.sin(performance.now() / 620 + n.phase! * 3) + 0.5 * (n.glow ?? 0)
    c.globalAlpha = this.shown(n) ? 1 : 0.25
    if (!n.ghost && (front || this.sky.stars.length < 1500)) { const w = r * (front ? 4.6 : 3.1) * twinkle; c.drawImage(this.halo(n.color), x - w, y - w, 2 * w, 2 * w) }
    c.beginPath(); c.arc(x, y, r, 0, 7)
    if (n.hollow || n.ghost) {
      c.fillStyle = this.light ? '#ffffff' : '#000000'; c.fill()
      if (n.ghost) c.setLineDash([1.4, 1.4])
      c.strokeStyle = alpha(n.color, n.ghost ? 0.75 : 0.9); c.lineWidth = 0.8; c.stroke(); c.setLineDash([])
    } else { c.fillStyle = alpha(n.color, 1, front ? 0.3 : 0, this.light ? 0 : 255); c.fill() }
    if (n.mark) { c.beginPath(); c.arc(x, y, r + 1.8, 0, 7); c.strokeStyle = this.light ? '#0f1a33' : '#ffffff'; c.lineWidth = 0.7; c.stroke() }
    c.globalAlpha = 1
  }

  /** Names and the burst come last, so nothing covers them. */
  private top(c: CanvasRenderingContext2D, z: number) {
    this.run(c)
    const used: number[][] = []
    const write = (text: string, x: number, y: number, size: number, color: string, weight = 400) => {
      c.font = `${weight} ${size / z}px ${this.font}`
      const half = c.measureText(text).width / 2 + 3 / z
      const box = [x - half, y - size / z, x + half, y + 4 / z]
      if (used.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) return
      used.push(box)
      c.lineWidth = 4 / z
      c.strokeStyle = this.light ? '#ffffff' : '#000000'
      c.strokeText(text, x, y)
      c.fillStyle = color
      c.fillText(text, x, y)
    }
    c.textAlign = 'center'
    c.lineJoin = 'round'
    const dim = this.chosen || this.path.length || this.lit
    const names = this.sky.stars.filter((s) => s.x !== undefined && (this.path.length ? this.path.includes(s.id) : this.lit ? this.lit.has(s.id) : this.chosen ? s === this.chosen || this.neighbours(this.chosen.id).has(s.id) : s === this.hover || z > 2.6))
    const ink = this.light ? '#0f1a33' : '#e4e4e4'
    const weight = (s: Star) => (s === this.chosen || s === this.hover ? 1000 : s.size)
    if (!dim) this.topicNames(write)
    for (const s of names.sort((a, b) => weight(b) - weight(a)).slice(0, 80)) { const [x, y] = this.at(s); write(s.name, x, y + s.size + 13 / z, 12, ink) }
    if (dim) this.topicNames(write, 0.4)
    if (!this.chosen || this.calm || this.path.length) return
    const p = (performance.now() - this.since) / MS
    if (p >= 1) return
    const s = this.chosen
    const [x, y] = this.at(s)
    const o = ease(p)
    const to = this.light ? 0 : 255
    c.strokeStyle = alpha(s.color, 0.85 * (1 - p), 0.3, to)
    c.lineWidth = 1.8 * (1 - p) + 0.2
    c.beginPath(); c.arc(x, y, s.size + FAR * 0.7 * o, 0, 7); c.stroke()
    for (const k of this.sparks) {
      const d = s.size + FAR * k.d * o
      c.fillStyle = alpha(s.color, 1 - p, k.w, to)
      c.beginPath(); c.arc(x + Math.cos(k.a) * d, y + Math.sin(k.a) * d, k.s * (1 - p * 0.7), 0, 7); c.fill()
    }
  }
  private topicNames(write: (t: string, x: number, y: number, s: number, c: string, w: number) => void, a = 1) {
    this.sky.topics.forEach((t, k) => {
      const mine = this.sky.stars.filter((s) => s.topic === k && !s.ghost && s.x !== undefined)
      if (mine.length < 3) return
      const x = mine.reduce((sum, s) => sum + s.x!, 0) / mine.length
      const y = mine.map((s) => s.y!).sort((p, q) => p - q)[Math.floor(mine.length * 0.04)]
      write(t.name, x, y - 7, 14, alpha(t.color, a), 500)
    })
  }
}
