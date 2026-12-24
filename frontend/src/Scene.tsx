import { useEffect, useRef } from 'react'

type Rgb = [number, number, number]
const DARK: { strips: [Rgb, Rgb][]; dots: string; points: string } = { strips: [[[240, 150, 42], [196, 62, 40]], [[38, 150, 150], [226, 160, 74]]], dots: '255 214 150', points: '255 236 206' }
const LIGHT: typeof DARK = { strips: [[[246, 190, 108], [240, 150, 120]], [[120, 176, 214], [246, 206, 140]]], dots: '176 104 20', points: '120 66 0' }
const MOVES_FOR = 4200 // then it rests: the graphics chip is needed by the AI on this computer

const SMALL = 7

/** Light that finds its way between points, which stand for papers. Drawn here, so there is no picture to download. */
export function Scene() {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = ref.current
    const paint = canvas?.getContext('2d')
    const small = document.createElement('canvas')
    const soft = small.getContext('2d')
    if (!canvas || !paint || !soft) return
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    let frame = 0
    const wave = (x: number, n: number, t: number) => n === 0
      ? 0.6 + 0.2 * Math.sin(x * 5.1 + 0.7 + t * 0.5) + 0.05 * Math.sin(x * 11 - t * 0.7)
      : 0.5 + 0.24 * Math.sin(x * 4.1 + 3.5 - t * 0.4) + 0.04 * Math.sin(x * 9 + t * 0.6)
    const draw = (t: number) => {
      const { clientWidth: w, clientHeight: h } = canvas
      if (!w || !h) return
      const light = document.documentElement.dataset.theme === 'light'
      const { strips, dots, points } = light ? LIGHT : DARK
      const ratio = Math.min(devicePixelRatio, 2)
      if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
        canvas.width = Math.round(w * ratio)
        canvas.height = Math.round(h * ratio)
      }
      small.width = Math.ceil(w / SMALL)
      small.height = Math.ceil(h / SMALL)
      const [sw, sh] = [small.width, small.height]
      soft.globalCompositeOperation = light ? 'multiply' : 'lighter'
      strips.forEach(([from, to], n) => {
        for (let x = 0; x < sw; x++) {
          const at = x / sw
          const [r, g, b] = from.map((c, i) => Math.round(c + (to[i] - c) * at))
          const y = wave(at, n, t) * sh
          const strength = (light ? 0.5 : 0.62) * (0.35 + 0.65 * Math.sin(Math.PI * Math.min(1, at * 1.05)) ** 1.5) * (n ? 0.7 : 1)
          const fall = soft.createLinearGradient(0, y - sh * 0.07, 0, y + sh * 0.42)
          fall.addColorStop(0, `rgb(${r} ${g} ${b} / 0)`)
          fall.addColorStop(0.135, `rgb(${r} ${g} ${b} / ${strength})`)
          fall.addColorStop(0.2, `rgb(${r} ${g} ${b} / ${strength * 0.42})`)
          fall.addColorStop(0.5, `rgb(${r} ${g} ${b} / ${strength * 0.12})`)
          fall.addColorStop(1, `rgb(${r} ${g} ${b} / 0)`)
          soft.fillStyle = fall
          soft.fillRect(x, y - sh * 0.07, 1, sh * 0.49)
        }
      })
      paint.setTransform(ratio, 0, 0, ratio, 0, 0)
      paint.clearRect(0, 0, w, h)
      paint.imageSmoothingQuality = 'high' // drawn small and stretched, which makes it soft in every browser
      paint.drawImage(small, 0, 0, w, h)
      // Fine print dots, strongest where the light is
      const data = soft.getImageData(0, 0, sw, sh).data
      paint.fillStyle = `rgb(${dots})`
      for (let y = 5; y < h; y += 9) for (let x = 5; x < w; x += 9) {
        const bright = data[(Math.floor(y / SMALL) * sw + Math.floor(x / SMALL)) * 4 + 3] / 255
        if (bright < 0.06) continue
        paint.globalAlpha = Math.min(0.5, bright * 0.75)
        paint.beginPath()
        paint.arc(x, y, 0.5 + bright * 0.9, 0, 7)
        paint.fill()
      }
      for (let i = 0; i < 26; i++) {
        const at = ((i * 0.381966) % 1) * 0.96 + 0.02
        const y = wave(at, i % 2, t) * h + ((i * 37) % 23 - 11) * 1.4
        if (Math.abs(at * w - w / 2) < 370 && Math.abs(y - h / 2) < 260) continue // not among the words
        paint.fillStyle = `rgb(${points})`
        paint.globalAlpha = 0.45 + (i % 4) * 0.14
        paint.beginPath()
        paint.arc(at * w, y, 1.1 + (i % 3) * 0.6, 0, 7)
        paint.fill()
      }
      paint.globalAlpha = 1
    }
    const end = 2.6
    let now = still ? end : 0
    if (still) draw(end)
    else {
      const begin = performance.now()
      const step = (time: number) => {
        const part = Math.min(1, Math.max(0, (time - begin) / MOVES_FOR))
        now = end * (1 - (1 - part) ** 3)
        draw(now)
        if (part < 1) frame = requestAnimationFrame(step)
      }
      frame = requestAnimationFrame(step)
    }
    const size = new ResizeObserver(() => draw(now))
    size.observe(canvas)
    const theme = new MutationObserver(() => draw(now))
    theme.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    return () => { cancelAnimationFrame(frame); size.disconnect(); theme.disconnect() }
  }, [])
  return <canvas ref={ref} className="scene" aria-hidden="true" />
}
