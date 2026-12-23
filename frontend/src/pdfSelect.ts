export interface Box {
  left: number
  top: number
  width: number
  height: number
}

/** Rectangles over the text of a range. One range per text node: a range across nodes would also cover the gaps between columns. */
export function textBoxes(layer: HTMLElement, range: Range): Box[] {
  const base = layer.getBoundingClientRect()
  const boxes: Box[] = []
  const walker = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT)
  if (range.startContainer.nodeType === Node.TEXT_NODE && layer.contains(range.startContainer)) walker.currentNode = range.startContainer
  else walker.nextNode()
  for (let node: Node | null = walker.currentNode; node; node = walker.nextNode()) {
    if (node.nodeType !== Node.TEXT_NODE || !range.intersectsNode(node)) {
      if (range.comparePoint(node, 0) > 0) break
      continue
    }
    const part = document.createRange()
    part.selectNodeContents(node)
    if (node === range.startContainer) part.setStart(node, range.startOffset)
    if (node === range.endContainer) part.setEnd(node, range.endOffset)
    if (part.collapsed) continue
    for (const r of part.getClientRects()) {
      if (r.width) boxes.push({ left: r.left - base.left, top: r.top - base.top, width: r.width, height: r.height })
    }
  }
  return boxes
}

interface Word {
  node: Text
  rect: DOMRect
}

/** The letter boundary nearest to `x` in a piece of text. */
function offsetAt({ node }: Word, x: number): number {
  const rtl = node.parentElement?.dir === 'rtl'
  const range = document.createRange()
  for (let i = 0; i < node.length; i++) {
    range.setStart(node, i)
    range.setEnd(node, i + 1)
    const r = range.getBoundingClientRect()
    const middle = r.left + r.width / 2
    if (rtl ? x > middle : x < middle) return i
  }
  return node.length
}

const middle = (r: DOMRect) => r.top + r.height / 2

/** The place in the text that is meant by a point: on the nearest line and, during a drag, in the column where it began. */
function snap(words: Word[], x: number, y: number, from?: { word: Word; x: number }): { word: Word; offset: number } | null {
  let pool = words
  if (from) {
    // The column starts where the line of the first letter does
    const { rect } = from.word
    let column = rect.left
    const line = words.filter((w) => Math.abs(middle(w.rect) - middle(rect)) < rect.height / 2)
    for (const w of line.sort((a, b) => b.rect.left - a.rect.left)) {
      if (w.rect.left < column && column - w.rect.right < rect.height * 1.2) column = w.rect.left
    }
    // Text further right that the pointer has not reached, and text of a column further left, are not meant
    const near = words.filter((w) => w.rect.left <= Math.max(x, from.x) && w.rect.right >= Math.min(x, column))
    if (near.length) pool = near
  }
  const down = (r: DOMRect) => Math.max(r.top - y, y - r.bottom, 0)
  const across = (r: DOMRect) => Math.max(r.left - x, x - r.right, 0)
  let line: Word | null = null
  for (const w of pool) if (!line || down(w.rect) < down(line.rect)) line = w
  if (!line) return null
  let best = line
  for (const w of pool) {
    if (Math.abs(middle(w.rect) - middle(line.rect)) < line.rect.height / 2 && across(w.rect) < across(best.rect)) best = w
  }
  return { word: best, offset: offsetAt(best, x) }
}

/**
 * Selecting with the mouse, also over blank paper, where the browser loses its place and picks up text from elsewhere.
 *
 * Only the two ends are chosen here. The order of the text between them stays the PDF's own, so a row of a table is
 * selected as a row, and what is selected is what the server finds in the paper. Double clicks, keys and touch stay
 * with the browser.
 */
export function selectByMouse(scroller: HTMLElement, pages: HTMLElement): () => void {
  const stop = new AbortController()
  const { signal } = stop
  let from: { node: Text; x: number } | null = null
  let point = { x: 0, y: 0 }
  let words: Word[] = []
  let measuredAt = ''
  let frame = 0

  const measure = () => {
    const { left, top, width } = pages.getBoundingClientRect()
    const box = scroller.getBoundingClientRect()
    // Only pages in view can be pointed at. The one where the drag began is needed for its column.
    const layers = [...pages.querySelectorAll<HTMLElement>('.textLayer')].filter((layer) => {
      const r = layer.getBoundingClientRect()
      return (r.bottom > box.top && r.top < box.bottom) || (from && layer.contains(from.node))
    })
    const at = [left, top, width, ...layers.map((l) => `${l.parentElement?.dataset.page}:${l.childElementCount}`)].join()
    if (words.length && at === measuredAt) return
    measuredAt = at
    words = []
    for (const layer of layers) {
      const walker = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT)
      for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
        if (node.data.trim() && node.parentElement) words.push({ node, rect: node.parentElement.getBoundingClientRect() })
      }
    }
  }
  const locate = (target: Element | null) => {
    measure()
    const { x, y } = point
    const word = words.find((w) => w.node.parentElement === target)
    if (word) return { word, offset: offsetAt(word, x) }
    const start = from && words.find((w) => w.node === from!.node)
    return snap(words, x, y, start && from ? { word: start, x: from.x } : undefined)
  }
  const finish = () => {
    from = null
    words = []
    cancelAnimationFrame(frame)
    frame = 0
  }
  const step = () => {
    frame = 0
    if (!from) return
    if (!from.node.isConnected) return finish() // another paper came
    const box = scroller.getBoundingClientRect()
    const beyond = (at: number, low: number, high: number) => (at < low ? at - low : at > high ? at - high : 0)
    const dy = beyond(point.y, box.top, box.top + scroller.clientHeight)
    const dx = beyond(point.x, box.left, box.left + scroller.clientWidth)
    const before = scroller.scrollTop + scroller.scrollLeft
    if (dy) scroller.scrollTop += Math.sign(dy) * Math.min(24, 2 + Math.abs(dy) / 5)
    if (dx) scroller.scrollLeft += Math.sign(dx) * Math.min(24, 2 + Math.abs(dx) / 5)
    const to = locate(document.elementFromPoint(point.x, point.y))
    if (to) document.getSelection()?.extend(to.word.node, to.offset)
    if (scroller.scrollTop + scroller.scrollLeft !== before) frame = requestAnimationFrame(step)
  }

  scroller.addEventListener('mousedown', (e) => {
    finish()
    if (e.target instanceof Element && e.target.closest('button')) return
    const box = scroller.getBoundingClientRect()
    const onScrollbar = e.clientX > box.left + scroller.clientLeft + scroller.clientWidth || e.clientY > box.top + scroller.clientTop + scroller.clientHeight
    if (e.button !== 0 || e.shiftKey || e.ctrlKey || e.detail > 1 || onScrollbar) return
    point = { x: e.clientX, y: e.clientY }
    const at = locate(e.target as Element)
    if (!at) return
    e.preventDefault() // from here the browser would move the end by itself
    scroller.focus({ preventScroll: true })
    document.getSelection()?.collapse(at.word.node, at.offset)
    from = { node: at.word.node, x: e.clientX }
  }, { signal })
  document.addEventListener('mousemove', (e) => {
    if (!from) return
    if (!(e.buttons & 1)) return finish()
    point = { x: e.clientX, y: e.clientY }
    frame ||= requestAnimationFrame(step)
  }, { signal })
  document.addEventListener('mouseup', () => {
    if (from && frame) {
      cancelAnimationFrame(frame)
      step()
    }
    finish()
  }, { signal })
  return () => {
    stop.abort()
    finish()
  }
}
