import { useEffect, useMemo, useRef, useState } from 'react'
import '@fontsource/host-grotesk/latin-300.css'
import '@fontsource/host-grotesk/latin-500.css'
import type { Library } from './api'
import { Eye, HOLE, type Part } from './eye'
import { askAhead, askedAhead, flies, FLOWN, plays } from './flight'
import { recall, remember } from './store'
import { GO_TO, topicsOf } from './topics'

interface Slice extends Part { share: number; kind: 'topic' | 'other' | 'more' }
const TURN = Math.PI * 2

/** The eye and its words as one picture of the size of the window */
function still(orb: HTMLElement, eye: HTMLCanvasElement, b: DOMRect) {
  const sharp = Math.min(2, devicePixelRatio || 1), all = document.createElement('canvas'), c = all.getContext('2d')!
  all.width = innerWidth * sharp
  all.height = innerHeight * sharp
  c.scale(sharp, sharp)
  c.fillStyle = '#04060e'
  c.fillRect(0, 0, innerWidth, innerHeight)
  c.drawImage(eye, b.left, b.top, b.width, b.height)
  c.textBaseline = 'middle'
  const walk = document.createTreeWalker(orb, NodeFilter.SHOW_TEXT), range = document.createRange()
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (n.parentElement!.closest('.total')) continue // the pupil is empty when you fall into it
    const css = getComputedStyle(n.parentElement!), rows = new Map<number, { text: string; x: number }>()
    // The browser breaks the lines, so every letter is asked for its place
    for (let i = 0; i < n.textContent!.length; i++) {
      range.setStart(n, i)
      range.setEnd(n, i + 1)
      const at = range.getBoundingClientRect(), y = at.top + at.height / 2, row = rows.get(y)
      if (row) row.text += n.textContent![i]
      else if (at.width) rows.set(y, { text: n.textContent![i], x: at.left })
    }
    c.font = `${css.fontWeight} ${css.fontSize} ${css.fontFamily}`
    c.letterSpacing = css.letterSpacing === 'normal' ? '0px' : css.letterSpacing
    c.fillStyle = '#e8eeff'
    for (const [y, row] of rows) c.fillText(css.textTransform === 'uppercase' ? row.text.toUpperCase() : row.text, row.x, y)
  }
  return all
}

/** The papers as an eye: the total in the pupil, and a part of the iris for every topic. */
export default function EyeView({ data, onFail }: { data: Library; onFail: () => void }) {
  const orb = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const eye = useRef<Eye | null>(null)
  const [r, setR] = useState(0)
  const [skip, setSkip] = useState(0) // topics already passed with "more topics"
  const [on, setOn] = useState(-1)
  const drawn = useRef('')
  const named = r < 260 ? 4 : 7 // fewer in a small window, so the names keep clear of each other
  const total = data.papers.length

  const all = useMemo(() => {
    const { of, names } = topicsOf(data)
    const counts = names.map(() => 0)
    let other = 0
    for (const k of of) if (k >= 0) counts[k]++; else other++
    const topics = names.map((name, k) => ({ name, papers: counts[k], kind: 'topic' as Slice['kind'] })).sort((a, b) => b.papers - a.papers)
    if (!data.papers.length) return [{ name: '', papers: 1, kind: 'other' as const }] // an empty library: one part, to carry the faint threads
    return other ? [...topics, { name: names.length ? 'Other' : '', papers: other, kind: 'other' as const }] : topics
  }, [data])
  useEffect(() => setSkip(0), [all, named])

  const slices = useMemo<Slice[]>(() => {
    const left = all.slice(skip), rest = left.length > named + 1 ? left.slice(named) : []
    const shown = rest.length ? [...left.slice(0, named), { name: `${rest.length} more topics`, papers: rest.reduce((a, t) => a + t.papers, 0), kind: 'more' as const }] : left
    const sum = shown.reduce((a, t) => a + t.papers, 0)
    let from = -Math.PI / 2 - .06
    return shown.map((t) => { const wide = (t.papers / sum) * TURN, s = { ...t, from, wide, share: (t.papers / total) * 100 }; from += wide; return s })
  }, [all, skip, named, total])
  const inside = total ? slices.reduce((a, s) => a + s.papers, 0) : 0

  useEffect(() => {
    const el = orb.current!
    try {
      eye.current = new Eye(canvas.current!, matchMedia('(prefers-reduced-motion: reduce)').matches, (grown) => {
        const open = 1 - (1 - grown) ** 3
        el.toggleAttribute('data-shut', grown < .45)
        for (const n of el.querySelectorAll<HTMLElement>('[data-to]')) {
          const to = Number(n.dataset.to)
          n.textContent = n.dataset.small ?? Math.round(to * open).toLocaleString('en')
        }
      })
    } catch {
      return onFail()
    }
    const lost = (e: Event) => { e.preventDefault(); onFail() }
    const board = canvas.current!
    board.addEventListener('webglcontextlost', lost)
    // As large as the room above the question box allows
    const home = el.closest('main')!, box = home.querySelector('.ask-box')!
    const fit = () => {
      const w = home.clientWidth, top = 12
      const room = box.getBoundingClientRect().top - home.getBoundingClientRect().top - top - 14
      const next = Math.round(Math.max(90, Math.min(w * .48, room / 2)))
      Object.assign(el.style, { left: `${w / 2 - next}px`, top: `${top}px`, width: `${2 * next}px`, height: `${2 * next}px` })
      el.style.setProperty('--r', `${next}px`)
      setR(next)
    }
    const size = new ResizeObserver(fit)
    size.observe(home)
    size.observe(box)
    return () => { size.disconnect(); board.removeEventListener('webglcontextlost', lost); eye.current?.close(); eye.current = null }
  }, [])

  useEffect(() => {
    if (!r) return
    // It opens again for other topics, but not when only the window changes
    const what = slices.map((s) => `${s.name} ${s.papers}`).join()
    setOn(-1)
    eye.current?.show(slices, r, drawn.current !== what, total ? 1 : .3)
    drawn.current = what
  }, [slices, r, total])
  useEffect(() => eye.current?.point(on), [on])

  const go = (topic = '') => {
    if (topic) sessionStorage.setItem(GO_TO, topic)
    location.hash = '#/library'
  }
  /** Through the pupil: past the papers to the map. Without it, or when it cannot run, the map just opens. */
  const diving = useRef(false)
  const dive = async () => {
    if (diving.current) return
    if (!total || !plays()) return go()
    const here = location.hash
    diving.current = built.current = true
    askAhead()
    eye.current?.call(true)
    try {
      const { fall, prepare } = await flies()
      const scene = await prepare(data.papers)
      if (!orb.current || !eye.current || location.hash !== here) return void askedAhead() // gone to another page meanwhile
      if (!scene) return go() // this computer is too slow for it
      const b = orb.current.getBoundingClientRect()
      fall({ scene, eye: still(orb.current, eye.current!.picture(), b), x: b.left + r, y: b.top + r, r, short: !!recall(FLOWN), open: go, covered: () => eye.current?.rest() })
      remember(FLOWN, 'yes')
    } catch {
      go()
    } finally {
      diving.current = false
      eye.current?.call(false)
    }
  }
  // Built while the pointer comes near, so that nothing has to be built after the click
  const near = () => { if (total && !skip && plays()) { built.current = true; flies().then(({ prepare }) => orb.current && prepare(data.papers)).catch(() => {}) } }
  const built = useRef(false)
  useEffect(() => () => { if (built.current) flies().then(({ forget }) => forget()).catch(() => {}) }, [])
  const open = (k: number) => { const s = slices[k]; if (s.kind === 'more') setSkip(skip + named); else go(s.kind === 'topic' ? s.name : '') }
  const find = (e: React.PointerEvent) => {
    eye.current?.wake()
    if (!total) return -1
    const b = canvas.current!.getBoundingClientRect(), x = e.clientX - b.left - r, y = e.clientY - b.top - r, d = Math.hypot(x, y)
    let a = Math.atan2(y, x)
    while (a < (slices[0]?.from ?? 0)) a += TURN
    return d > r || d < r * HOLE ? -1 : slices.findIndex((s) => a >= s.from && a <= s.from + s.wide)
  }
  return (
    <div className="orb" ref={orb} data-on={on >= 0 || undefined} data-shut onPointerEnter={near} onFocus={near}>
      <canvas ref={canvas} aria-hidden="true" style={{ cursor: on >= 0 ? 'pointer' : undefined }} onPointerMove={(e) => setOn(find(e))} onPointerLeave={() => setOn(-1)} onClick={() => { if (on >= 0) open(on) }} />
      {r > 0 && slices.map((s, k) => {
        if (!s.name) return null
        const thin = s.wide < .5, d = r * (thin ? (k % 2 ? .7 : .56) : .62), mid = s.from + s.wide / 2
        const few = s.share < .95
        return (
          <button key={s.name} data-on={on === k || undefined} style={{ left: r + Math.cos(mid) * d, top: r + Math.sin(mid) * d, '--r': `${r * (thin ? .8 : 1)}px` } as React.CSSProperties}
            aria-label={`${s.name}, ${s.papers} ${s.papers === 1 ? 'paper' : 'papers'}${s.kind === 'more' ? '' : '. Open on the library map'}`}
            onPointerEnter={() => setOn(k)} onPointerLeave={() => setOn(-1)} onFocus={() => setOn(k)} onBlur={() => setOn(-1)} onClick={() => open(k)}>
            <b><em data-to={s.share} data-small={few ? '<1' : undefined}>{few ? '<1' : Math.round(s.share)}</em><small>%</small></b><span>{s.name}</span><i>{s.papers.toLocaleString('en')} {s.papers === 1 ? 'paper' : 'papers'}</i>
          </button>
        )
      })}
      {r > 0 && <button className="total" style={{ left: r, top: r }} onClick={() => (skip ? setSkip(Math.max(0, skip - named)) : void dive())} aria-label={skip ? 'Back to the larger topics' : `${total} papers. Open the library map`}>
        <b data-to={inside} data-long={inside > 999 || undefined}>{inside.toLocaleString('en')}</b><span>{skip ? '‹ Back' : inside === 1 ? 'paper' : 'papers'}</span>
      </button>}
    </div>
  )
}
