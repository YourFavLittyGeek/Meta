import type { LibraryPaper } from './api'

/** The first pages of up to 48 papers on one large picture, 8 beside each other. The title, author and year are real. The text and the figures only look like a paper. */
export const SHEETS = 48
const W = 512, H = 680
const HUES = ['#4b8fe0', '#e0a23a', '#46b58a', '#d9596c', '#8a6be0']
type Pages = { sheet: HTMLCanvasElement; /** The paper on each page */ cells: string[]; years: [number, number] | null }

/** Painted in small portions with a `pause` between them, so that the page behind keeps moving. */
export async function pagesOf(papers: LibraryPaper[], pause: () => Promise<unknown>): Promise<Pages> {
  let seed = 7
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const dated = papers.filter((p) => (p.year ?? 0) > 1900).sort((a, b) => a.year! - b.year!)
  const from = dated.length ? dated : papers
  const sheet = document.createElement('canvas')
  sheet.width = W * 8
  sheet.height = H * 6
  const c = sheet.getContext('2d')!
  const write = (text: string, y: number, step: number, most: number) => {
    let row = '', n = 0
    for (const word of text.split(/\s+/)) {
      if (row && c.measureText(row + word).width > W - 68) {
        if (++n === most) { c.fillText(`${row.trim()}…`, 34, y, W - 68); return y + step }
        c.fillText(row, 34, y); y += step; row = ''
      }
      row += `${word} `
    }
    c.fillText(row, 34, y, W - 68)
    return y + step
  }
  const paint = (i: number) => {
    const p = from[Math.round((i * (from.length - 1)) / (SHEETS - 1))]
    const age = i / (SHEETS - 1), old = age < .33, night = age > .62 // brown and typed, then printed, then a screen
    const mix = (a: number, b: number) => Math.round(a + (b - a) * Math.min(1, age * 1.5))
    const ink = night ? '#cfe4ff' : age < .5 ? '#3a2612' : '#141a2a', hue = old ? ink : HUES[i % 5]
    const face = old ? '"Courier New", monospace' : age < .66 ? 'Georgia, serif' : '"IBM Plex Sans", sans-serif'
    c.save()
    c.translate((i % 8) * W, (i >> 3) * H)
    c.beginPath(); c.rect(0, 0, W, H); c.clip()
    c.fillStyle = night ? '#0c1a3a' : `rgb(${mix(206, 240)},${mix(176, 238)},${mix(126, 232)})`
    c.fillRect(0, 0, W, H)
    if (age < .6) for (let k = 0; k < 20; k++) { // stains
      const x = rnd() * W, y = rnd() * H, stain = c.createRadialGradient(x, y, 0, x, y, 60 + rnd() * 150)
      stain.addColorStop(0, `rgba(95,55,15,${.13 * (1 - age * 1.6)})`); stain.addColorStop(1, 'rgba(95,55,15,0)')
      c.fillStyle = stain; c.fillRect(0, 0, W, H)
    }
    c.fillStyle = ink
    c.font = `600 15px ${face}`
    c.fillText((p.terms[0]?.[0] ?? '').toUpperCase(), 34, 44, W - 130)
    c.textAlign = 'right'; c.fillText(String(p.year ?? ''), W - 34, 44); c.textAlign = 'left'
    c.fillRect(34, 56, W - 68, age < .5 ? 3 : 1.5)
    c.font = `700 29px ${face}`
    let y = write(p.title, 98, 35, 5)
    c.font = `italic 18px ${face}`
    c.fillText(p.author, 34, y + 4, W - 68)
    y += 30
    const text = (x: number, top: number, wide: number, n: number) => { c.globalAlpha = .42; for (let k = 0; k < n; k++) c.fillRect(x, top + k * 11, wide * (k === n - 1 ? .6 : .93 + rnd() * .07), 4.5); c.globalAlpha = 1 }
    text(34, y, old ? W - 68 : 212, old ? 7 : Math.floor((H - y - 30) / 11))
    const fx = old ? 34 : 268, fy = old ? y + 92 : y, fw = old ? W - 68 : 210, fh = 170
    c.strokeStyle = ink; c.lineWidth = 2
    if (i % 4 === 0) { // a forest plot
      c.strokeRect(fx, fy, fw, fh)
      c.fillStyle = hue
      for (let k = 0; k < 7; k++) { const x = fx + fw * (.3 + rnd() * .35), half = fw * (.06 + rnd() * .13), v = fy + 18 + k * 19; c.fillRect(x - half, v, 2 * half, 2); c.fillRect(x - 5, v - 5, 11, 11) }
      c.fillRect(fx + fw * .5, fy, 1.5, fh)
      c.beginPath(); c.moveTo(fx + fw * .32, fy + 156); c.lineTo(fx + fw * .42, fy + 149); c.lineTo(fx + fw * .52, fy + 156); c.lineTo(fx + fw * .42, fy + 163); c.fill()
    } else if (i % 4 === 1) { // a scan
      c.fillStyle = '#07080c'; c.fillRect(fx, fy, fw, fh)
      c.save(); c.translate(fx + fw / 2, fy + fh / 2)
      const oval = (x: number, rx: number, ry: number, turn: number) => { c.beginPath(); c.ellipse(x, 0, rx, ry, turn, 0, 7); c.fill() }
      for (let k = 9; k > 0; k--) { c.fillStyle = k === 9 ? '#cfd3da' : k === 8 ? '#22252c' : `hsl(${old ? 35 : 215},${old ? 18 : 12}%,${38 + ((k * 37) % 30)}%)`; oval(0, k * 7.4, k * 8.6, 0) }
      c.fillStyle = '#0b0c10'; oval(-10, 6, 20, .25); oval(10, 6, 20, -.25)
      c.restore()
    } else if (i % 4 === 2) { // two survival curves
      c.beginPath(); c.moveTo(fx, fy); c.lineTo(fx, fy + fh); c.lineTo(fx + fw, fy + fh); c.stroke()
      c.lineWidth = 3.5
      for (const drop of [.55, .95]) {
        c.strokeStyle = drop < .9 ? hue : ink
        c.beginPath()
        let v = fy + 8
        c.moveTo(fx, v)
        for (let k = 1; k < 13; k++) { c.lineTo(fx + (fw * k) / 13, v); v = Math.min(fy + fh - 4, v + rnd() * drop * 20); c.lineTo(fx + (fw * k) / 13, v) }
        c.stroke()
      }
    } else for (let k = 0; k < 7; k++) { const high = fh * (.25 + rnd() * .7); c.fillStyle = k % 2 ? ink : hue; c.fillRect(fx + (k * fw) / 7 + 3, fy + fh - high, fw / 7 - 7, high) }
    c.fillStyle = ink
    text(fx, fy + fh + 18, fw, Math.max(0, Math.floor((H - fy - fh - 46) / 11)))
    c.restore()
    return p.id
  }
  const cells: string[] = []
  for (let i = 0; i < SHEETS; i++) { cells.push(paint(i)); if (i % 3 === 2) await pause() }
  return { sheet, cells, years: dated.length ? [dated[0].year!, dated[dated.length - 1].year!] : null }
}
