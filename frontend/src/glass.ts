const PIECES = '.tools, .sky-find label, .sky-hub, .sky-years'

/** For each point of a rounded box, how far the light bends: most at the edge, and not at all inside */
function shape(w: number, h: number, round: number, edge: number) {
  const canvas = document.createElement('canvas')
  canvas.width = w; canvas.height = h
  const c = canvas.getContext('2d')!
  const image = c.createImageData(w, h)
  const r = Math.min(round, w / 2, h / 2)
  const deep = Math.min(edge, h / 2)
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const [px, py] = [x + 0.5 - w / 2, y + 0.5 - h / 2]
    const [qx, qy] = [Math.abs(px) - w / 2 + r, Math.abs(py) - h / 2 + r]
    const [ax, ay] = [Math.max(qx, 0), Math.max(qy, 0)]
    const far = Math.hypot(ax, ay)
    const inside = r - far - Math.min(Math.max(qx, qy), 0)
    const [nx, ny] = far ? [ax / far, ay / far] : qx > qy ? [1, 0] : [0, 1]
    const k = Math.max(0, 1 - inside / deep) ** 2 * 127
    image.data.set([128 - nx * Math.sign(px) * k, 128 - ny * Math.sign(py) * k, 128, 255], (y * w + x) * 4)
  }
  c.putImageData(image, 0, 0)
  return canvas.toDataURL()
}

/**
 * Bends what lies behind the small pieces of glass at their edges.
 * Only Chromium can do this on a live page, so Windows has it. On a Mac the glass keeps its blur, tint and light edge.
 */
export function bendLight() {
  if (!('userAgentData' in navigator)) return
  const root = document.documentElement
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('aria-hidden', 'true')
  svg.style.cssText = 'position:absolute;width:0;height:0'
  document.body.append(svg)
  const made = new Map<string, string>() // one lens for each size
  let timer = 0
  const bend = () => {
    const glass = root.dataset.glass
    for (const el of document.querySelectorAll<HTMLElement>(PIECES)) {
      const [w, h] = [el.offsetWidth, el.offsetHeight]
      if (!glass || !w || !h) { el.style.removeProperty('--lens'); continue }
      const round = parseFloat(getComputedStyle(el).getPropertyValue('--r')) || 16
      const clear = glass === 'clear'
      const key = [w, h, round, clear].join()
      if (!made.has(key)) {
        if (made.size > 40) { made.clear(); svg.replaceChildren() }
        const id = `lens-${key.replaceAll(',', '-')}`
        svg.insertAdjacentHTML('beforeend', `<filter id="${id}" x="0" y="0" width="${w}" height="${h}" filterUnits="userSpaceOnUse" color-interpolation-filters="sRGB"><feImage href="${shape(w, h, round, clear ? 22 : 14)}" width="${w}" height="${h}" result="m"/><feDisplacementMap in="SourceGraphic" in2="m" scale="${clear ? 70 : 40}" xChannelSelector="R" yChannelSelector="G"/></filter>`)
        made.set(key, `url(#${id})`)
      }
      el.style.setProperty('--lens', made.get(key)!)
    }
  }
  // After things stop moving: the search box grows for a moment when it opens
  const soon = () => { clearTimeout(timer); timer = window.setTimeout(bend, 90) }
  const sizes = new ResizeObserver(soon)
  const seen = new WeakSet<Element>()
  const look = () => {
    if (!root.dataset.glass) return
    for (const el of document.querySelectorAll(PIECES)) if (!seen.has(el)) { seen.add(el); sizes.observe(el) }
  }
  new MutationObserver(look).observe(document.getElementById('root')!, { childList: true, subtree: true })
  new MutationObserver(() => { look(); soon() }).observe(root, { attributeFilter: ['data-glass'] })
}
