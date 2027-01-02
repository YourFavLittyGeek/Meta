import { useEffect, useRef } from 'react'
import type { Eye, Glow } from './eye'

/** What Murph is doing. `rest` is a still picture, the others move. */
export type Mood = 'rest' | 'reading' | 'thinking' | 'warning' | 'done'
// How fast the light flows, how much of it, how wide the pupil is, then amber, green, the light around the pupil, and the waves
const MOODS: Record<Mood, number[]> = {
  rest: [.45, .62, 0, 0, 0, 0, 0], reading: [.9, .85, .10, 0, 0, 0, 0], thinking: [2.2, 1, -.10, 0, 0, 1, 0], warning: [.6, .7, 0, .75, 0, 0, 1], done: [.4, .7, .04, 0, 1, 0, 0],
}
const FIRST = { t: 2, flow: 3.3 } // the moment on the still pictures, so that nothing jumps when it starts to move
const BIG = 240 // drawn larger than shown, so that the fine threads stay
const STAYS = 5 // seconds that a warning moves

// One drawing serves every place: a browser allows only a few, and the graphics chip is needed by the AI
let board: { eye: Eye; canvas: HTMLCanvasElement } | null | undefined
let frame = 0, last = 0
const shown = new Set<(dt: number) => void>()
const step = (now: number) => {
  frame = shown.size ? requestAnimationFrame(step) : 0
  if (now - last < 32) return
  const dt = Math.min(.1, (now - last) / 1000)
  last = now
  for (const draw of shown) draw(dt)
}

async function ready() {
  if (board !== undefined) return board
  board = null
  const { Eye } = await import('./eye')
  const canvas = document.createElement('canvas'), turn = Math.PI * 2
  try {
    const eye = new Eye(canvas, true, () => {})
    eye.show(Array.from({ length: 5 }, (_, k) => ({ name: '', papers: 1, from: k * turn / 5, wide: turn / 5 })), BIG / 2 / Math.min(2, devicePixelRatio || 1), false)
    canvas.addEventListener('webglcontextlost', () => { board = null })
    board = { eye, canvas }
  } catch {
    // Without a graphics chip the still picture stays
  }
  return board
}

/** The eye of the start page, small, with coloured light in it: the face of the assistant. */
export function Murph({ mood = 'rest', size = 38 }: { mood?: Mood; size?: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const el = canvas.current
    if (mood === 'rest' || !el || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let live = true, time = 0, now = [...MOODS.rest]
    const at = { ...FIRST }, to = MOODS[mood], draw = (dt: number) => {
      if (!board || document.hidden || !el.parentElement) return // taken off the page between two pictures
      if ((time += dt) > STAYS && mood !== 'thinking' && mood !== 'reading') shown.delete(draw)
      now = now.map((v, i) => v + (to[i] - v) * (1 - Math.exp(-dt * 3.2)))
      const [speed, siri, wide, amber, green, run, pulse] = now, light = document.documentElement.dataset.theme === 'light'
      at.t += dt
      at.flow += dt * speed
      const glow: Glow = { siri, flow: at.flow, amber, green, run, pulse }
      board.eye.portrait(light, at.t, wide + .2 + Math.sin(at.t * .9) * .02, glow)
      const c = el.getContext('2d')!, n = el.width, z = n * 1.2
      c.clearRect(0, 0, n, n)
      c.imageSmoothingQuality = 'high'
      c.filter = light ? 'brightness(1.75) saturate(1.5)' : 'brightness(1.6) saturate(1.2)'
      c.drawImage(board.canvas, (n - z) / 2, (n - z) / 2, z, z)
      el.parentElement.dataset.live = ''
    }
    void ready().then(() => { if (!live) return; shown.add(draw); if (!frame) { last = performance.now(); frame = requestAnimationFrame(step) } })
    return () => { live = false; shown.delete(draw); if (el.parentElement) delete el.parentElement.dataset.live }
  }, [mood])
  return <span className="murph" style={{ width: size, height: size }} aria-hidden="true">{mood !== 'rest' && <canvas ref={canvas} width={size * 2} height={size * 2} />}</span>
}

