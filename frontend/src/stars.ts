import ForceGraph from 'force-graph'

export interface Star { id: string; index: number; name: string; topic: number; hollow: boolean; ghost: boolean; mark: boolean; size: number; color: string; x?: number; y?: number; vx?: number; vy?: number; phase?: number }
export interface Line { source: string | Star; target: string | Star; kind: 'idea' | 'cites' | 'author'; weight: number }
export interface Topic { name: string; color: string }
interface Sky { stars: Star[]; lines: Line[]; topics: Topic[] }

const PARTS = 34
const FAR = 46
const MS = 820
const IDLE = 25_000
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
      .linkCanvasObject((l, c) => this.line(l, c)).nodeCanvasObject((n, c) => this.star(n, c)).onRenderFramePost((c, z) => this.top(c, z))
      .onNodeHover((n) => { this.hover = n; el.style.cursor = n ? 'pointer' : '' })
      .onNodeClick((n) => onChoose(n.id)).onBackgroundClick(() => onChoose(null)).cooldownTime(6000)
    g.d3Force('charge')?.strength(-26).distanceMax(320)
    g.d3Force('link')?.distance((l: Line) => ((l.source as Star).topic === (l.target as Star).topic ? 16 : 70)).strength((l: Line) => ((l.source as Star).topic === (l.target as Star).topic ? 0.45 : 0.015))
    let all: Star[] = []
    const home = (a: number) => {
      const n = this.sky.topics.length || 1
      const wide = Math.sqrt(all.length) * (n > 1 ? 8.5 : 0)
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
    on('pointermove', () => this.wake())
    const size = new ResizeObserver(() => { g.width(el.clientWidth).height(el.clientHeight); fit(); this.wake() })
    size.observe(el)
    const theme = new MutationObserver(() => this.theme())
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    // Nobody looks at it: stop drawing, and save the battery
    this.timer = window.setInterval(() => {
      if (!this.asleep && (document.hidden || performance.now() - this.touched > (this.still() ? 7000 : IDLE))) { this.asleep = true; g.pauseAnimation() }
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
    const stars = sky.stars.map((s) => { const b = before.get(s.id); return b ? Object.assign(b, s) : { ...s, phase: Math.random() * 6.28 } })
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
    const at = this.g.graph2ScreenCoords(s.x, s.y!)
    if (at.x < 20 || at.y < 20 || at.x > this.el.clientWidth - 20 || at.y > this.el.clientHeight - 20) {
      this.moved = true
      this.g.centerAt(s.x, s.y!, 0)
      return this.g.graph2ScreenCoords(s.x, s.y!)
    }
    return at
  }
  close() { this.stops.forEach((s) => s()); this.g._destructor() }

  private at(s: Star): [number, number] {
    if (this.still()) return [s.x!, s.y!]
    const t = performance.now() / 2600
    const quiet = Math.max(0, Math.min(1, (IDLE - 3000 - (performance.now() - this.touched)) / 3000))
    return [s.x! + Math.sin(t + s.phase!) * 1.1 * quiet, s.y! + Math.cos(t * 0.8 + s.phase! * 2) * 1.1 * quiet]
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
    const [cx, cy] = [(x + u) / 2 + (v - y) * 0.12, (y + v) / 2 - (u - x) * 0.12]
    const step = this.path.length ? this.path.findIndex((p, i) => (p === a.id && this.path[i + 1] === b.id) || (p === b.id && this.path[i + 1] === a.id)) : -1
    const on = this.path.length ? step >= 0 : !!this.chosen && (a === this.chosen || b === this.chosen)
    const dim = this.chosen || this.path.length || this.lit
    c.lineWidth = 0.55
    c.strokeStyle = alpha(a.color, (dim ? 0.07 : l.kind === 'idea' ? 0.24 : 0.36) * (this.light ? 1.5 : 1))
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
    const r = n.size * pop * (front ? 1.15 : 1)
    c.globalAlpha = this.shown(n) ? 1 : 0.25
    if (!n.ghost && (front || this.sky.stars.length < 1500)) { const w = r * (front ? 4.6 : 3.1); c.drawImage(this.halo(n.color), x - w, y - w, 2 * w, 2 * w) }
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
