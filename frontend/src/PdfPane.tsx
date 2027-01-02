import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { message } from './api'
import type { Mark, Spot } from './Figure'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

interface Size { width: number; height: number }

const MOST_PIXELS = 24_000_000 // larger pictures stay empty in some browsers

/** In parts of the page, so it fits at every zoom */
interface Box {
  left: number
  top: number
  width: number
  height: number
}

const compact = (text: string) => text.normalize('NFKC').replace(/[\s\u00ad\u200b|]/g, '')

/** Some journals name these signs wrong inside the PDF, so the viewer has another character there, or none. The server mends them. */
const SIGNS = /[<>−–×=±≤≥+~δμχ-]/

/** Rectangles covering `quote` in the text layer. Spacing is ignored, as in the server's quote check. */
function findQuote(layer: HTMLElement, quote: string): Box[] {
  const needle = compact(quote).toLowerCase()
  if (!needle) return []
  let text = ''
  const at: { node: Text; offset: number }[] = []
  const walker = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    for (let offset = 0; offset < node.data.length; offset++) {
      for (const ch of compact(node.data[offset])) {
        text += ch.toLowerCase()[0]
        at.push({ node, offset })
      }
    }
  }
  let start = text.indexOf(needle)
  let length = needle.length
  if (start < 0 && SIGNS.test(needle)) {
    const any = [...needle].map((c) => (SIGNS.test(c) ? '.?' : c.replace(/[\\^$.*+?()[\]{}|/]/g, '\\$&'))).join('')
    const hit = new RegExp(any, 's').exec(text)
    if (hit) [start, length] = [hit.index, hit[0].length]
  }
  if (start < 0) return []
  const base = layer.getBoundingClientRect()
  const boxes: Box[] = []
  // One range per text node: a range across nodes would also cover the gaps between columns
  for (let i = start; i < start + length; ) {
    let end = i
    while (end + 1 < start + length && at[end + 1].node === at[i].node) end++
    const range = document.createRange()
    range.setStart(at[i].node, at[i].offset)
    range.setEnd(at[end].node, at[end].offset + 1)
    for (const r of range.getClientRects()) {
      boxes.push({ left: (r.left - base.left) / base.width, top: (r.top - base.top) / base.height, width: r.width / base.width, height: r.height / base.height })
    }
    i = end + 1
  }
  return boxes
}

interface Props {
  url: string
  page: number
  onPage: (page: number) => void
  quote: string | null
  scanned: boolean
  target: string | null
  onUseQuote: (text: string, page: number) => void
  /** Places that were clicked in a figure, in points of their page */
  marks?: Mark[]
  /** When set, a click on a page gives a place instead of selecting text */
  onSpot?: (spot: Spot) => void
  onNudge?: (dx: number, dy: number) => void
  /** More buttons for the bar */
  children?: React.ReactNode
}

const GAP = 8 // between two pages
const layerOf = (node: Node | null) => (node instanceof Element ? node : node?.parentElement)?.closest<HTMLElement>('.textLayer') ?? null

/**
 * Between the words of a PDF there is nothing, and a selection that crosses nothing jumps to the start or end of the page.
 * An empty block that follows the last selected word catches it, as in the viewer that comes with pdf.js.
 */
function steadySelection(root: HTMLElement) {
  let down = false
  let before: Range | null = null
  const rest = () => {
    for (const layer of root.querySelectorAll<HTMLElement>('.textLayer.selecting')) {
      layer.classList.remove('selecting')
      const end = layer.querySelector<HTMLElement>('.endOfContent')
      if (end) { end.removeAttribute('style'); layer.append(end) }
    }
    before = null
  }
  const press = (e: PointerEvent) => { down = true; layerOf(e.target as Node)?.classList.add('selecting') }
  const release = () => { down = false; rest() }
  const change = () => {
    const selection = getSelection()
    if (!down || !selection?.rangeCount) return
    const range = selection.getRangeAt(0)
    for (const layer of root.querySelectorAll<HTMLElement>('.textLayer')) if (range.intersectsNode(layer)) layer.classList.add('selecting')
    const atStart = !!before && (range.compareBoundaryPoints(Range.END_TO_END, before) === 0 || range.compareBoundaryPoints(Range.START_TO_END, before) === 0)
    let word: Node | null = atStart ? range.startContainer : range.endContainer
    if (word.nodeType === Node.TEXT_NODE) word = word.parentNode
    if (!atStart && range.endOffset === 0) {
      do {
        while (word && !word.previousSibling && word !== root) word = word.parentNode
        word = word === root ? null : (word?.previousSibling ?? null)
      } while (word && !word.childNodes.length)
    }
    const layer = layerOf(word)
    const end = layer?.querySelector<HTMLElement>('.endOfContent')
    if (word && layer && end && word !== layer && word !== end && root.contains(layer)) {
      end.style.cssText = `width:${layer.clientWidth}px;height:${layer.clientHeight}px;user-select:text;-webkit-user-select:text`
      word.parentNode!.insertBefore(end, atStart ? word : word.nextSibling)
    }
    before = range.cloneRange()
  }
  root.addEventListener('pointerdown', press)
  addEventListener('pointerup', release)
  addEventListener('pointercancel', release)
  addEventListener('blur', release)
  document.addEventListener('selectionchange', change)
  return () => {
    root.removeEventListener('pointerdown', press)
    removeEventListener('pointerup', release)
    removeEventListener('pointercancel', release)
    removeEventListener('blur', release)
    document.removeEventListener('selectionchange', change)
  }
}

interface PageProps {
  doc: pdfjs.PDFDocumentProxy
  number: number
  size: Size
  scale: number
  near: boolean
  quote: string | null
  found: string
  marks?: Mark[]
  onSpot?: (spot: Spot) => void
  onSize: (number: number, size: Size) => void
  onQuote: (top: number) => void
  onFound: (number: number, top: number) => void
  onError: (text: string) => void
}

/** One page: the picture while it is near, and its text to select, which stays once it is there. */
function Page({ doc, number, size, scale, near, quote, found, marks, onSpot, onSize, onQuote, onFound, onError }: PageProps) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const layer = useRef<HTMLDivElement>(null)
  const [ready, setReady] = useState(false)
  const [boxes, setBoxes] = useState<{ quote: Box[]; found: Box[] }>({ quote: [], found: [] })
  const seen = near || ready

  useEffect(() => {
    if (!near) {
      if (canvas.current) canvas.current.width = canvas.current.height = 0 // gives the memory back
      return
    }
    let live = true
    let task: pdfjs.RenderTask | undefined
    ;(async () => {
      const p = await doc.getPage(number)
      if (!live) return
      const { width, height } = p.getViewport({ scale: 1 })
      onSize(number, { width, height })
      const viewport = p.getViewport({ scale })
      const ratio = Math.min(devicePixelRatio || 1, Math.sqrt(MOST_PIXELS / (viewport.width * viewport.height)))
      // Drawn off screen first, so zooming does not flash white
      const buffer = document.createElement('canvas')
      buffer.width = Math.floor(viewport.width * ratio)
      buffer.height = Math.floor(viewport.height * ratio)
      task = p.render({ canvas: buffer, viewport, transform: [ratio, 0, 0, ratio, 0, 0] })
      await task.promise
      if (!live || !canvas.current) return
      canvas.current.width = buffer.width
      canvas.current.height = buffer.height
      canvas.current.getContext('2d')!.drawImage(buffer, 0, 0)
    })().catch((e) => { if (live && e?.name !== 'RenderingCancelledException') onError(message(e)) })
    return () => { live = false; task?.cancel() }
  }, [doc, number, scale, near, onSize, onError])

  // Placed in parts of the page, so zooming only changes one number and a selection stays
  useEffect(() => {
    if (!seen || ready) return
    let live = true
    let text: pdfjs.TextLayer | undefined
    ;(async () => {
      const p = await doc.getPage(number)
      const content = await p.getTextContent()
      const box = layer.current
      if (!live || !box) return
      box.replaceChildren()
      text = new pdfjs.TextLayer({ textContentSource: content, container: box, viewport: p.getViewport({ scale: 1 }) })
      await text.render()
      if (!live) return
      const end = document.createElement('div')
      end.className = 'endOfContent'
      box.append(end)
      setReady(true)
    })().catch((e) => { if (live && e?.name !== 'AbortException') onError(message(e)) })
    return () => { live = false; text?.cancel() }
  }, [doc, number, seen, ready, onError])

  useEffect(() => {
    if (!ready || !layer.current) return
    const next = { quote: quote ? findQuote(layer.current, quote) : [], found: found ? findQuote(layer.current, found) : [] }
    setBoxes(next)
    if (next.quote.length) onQuote(next.quote[0].top)
    if (next.found.length) onFound(number, next.found[0].top)
  }, [ready, quote, found, number, onQuote, onFound])

  const share = (b: Box) => ({ left: `${b.left * 100}%`, top: `${b.top * 100}%`, width: `${b.width * 100}%`, height: `${b.height * 100}%` })
  return (
    <div className="pdf-page" data-page={number} style={{ width: size.width * scale, height: size.height * scale, '--total-scale-factor': scale } as React.CSSProperties}>
      <canvas ref={canvas} />
      {boxes.quote.map((b, i) => <div key={i} className="mark" style={share(b)} />)}
      {boxes.found.map((b, i) => <div key={`f${i}`} className="mark" data-found style={share(b)} />)}
      <div className="textLayer" ref={layer} />
      {onSpot && (
        <div className="aim" onClick={(e) => {
          const box = e.currentTarget.getBoundingClientRect()
          onSpot({ page: number, x: ((e.clientX - box.left) / box.width) * size.width, y: ((e.clientY - box.top) / box.height) * size.height })
        }} />
      )}
      {!!marks?.length && (
        <svg className="spots" viewBox={`0 0 ${size.width} ${size.height}`} aria-hidden="true">
          {(['first', 'second'] as const).map((tone) => {
            const line = marks.filter((m) => m.tone === tone && !m.label)
            return line.length > 5 && <polyline key={tone} data-tone={tone} points={line.map((m, i) => `${i ? `${m.x},${line[i - 1].y} ` : ''}${m.x},${m.y}`).join(' ')} />
          })}
          {marks.map((m, i) => <path key={i} data-tone={m.tone} d={`M${m.x - 4} ${m.y}h8M${m.x} ${m.y - 4}v8`} />)}
        </svg>
      )}
    </div>
  )
}

export function PdfPane({ url, page, onPage, quote, scanned, target, onUseQuote, marks, onSpot, onNudge, children }: Props) {
  const [doc, setDoc] = useState<pdfjs.PDFDocumentProxy | null>(null)
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState(0)
  const [width, setWidth] = useState(0)
  const [zoom, setZoom] = useState(1)
  const [sizes, setSizes] = useState<Size[]>([])
  const [near, setNear] = useState<ReadonlySet<number>>(new Set())
  const [selected, setSelected] = useState<{ text: string; page: number } | null>(null)
  const [finding, setFinding] = useState(false)
  const [found, setFound] = useState('')
  const [hit, setHit] = useState(0)
  const scroller = useRef<HTMLDivElement>(null)
  const here = useRef(0) // the page in view, to tell a jump from the person's own scrolling
  const tell = useRef(onPage)
  tell.current = onPage

  useEffect(() => {
    setDoc(null)
    setError('')
    setLoaded(0)
    setSizes([])
    setSelected(null)
    setFound('')
    here.current = 0
    const task = pdfjs.getDocument({
      url,
      wasmUrl: '/pdfjs/wasm/',
      cMapUrl: '/pdfjs/cmaps/',
      standardFontDataUrl: '/pdfjs/standard_fonts/',
    })
    let live = true
    task.onProgress = ({ loaded, total }: { loaded: number; total: number }) => { if (live && total) setLoaded(Math.min(1, loaded / total)) }
    task.promise.then(async (d) => {
      const { width, height } = (await d.getPage(1)).getViewport({ scale: 1 })
      if (!live) return
      setSizes(Array.from({ length: d.numPages }, () => ({ width, height }))) // corrected when a page comes near
      setDoc(d)
    }).catch((e) => live && setError(message(e)))
    return () => {
      live = false
      void task.destroy()
    }
  }, [url])

  useEffect(() => {
    const el = scroller.current
    if (!el) return
    let timer = 0
    const observer = new ResizeObserver(() => {
      clearTimeout(timer)
      timer = window.setTimeout(() => setWidth(el.clientWidth), 80)
    })
    observer.observe(el)
    const calm = steadySelection(el)
    return () => {
      clearTimeout(timer)
      observer.disconnect()
      calm()
    }
  }, [])

  const fit = sizes.length && width ? Math.max(0.1, (width - 2) / sizes[0].width) : 0
  const scale = fit * zoom
  const total = doc?.numPages ?? 0
  const sheet = (n: number) => scroller.current?.querySelector<HTMLElement>(`[data-page="${n}"]`) ?? null

  // Only the pages in and beside the view are drawn
  useEffect(() => {
    const el = scroller.current
    if (!doc || !scale || !el) return
    const observer = new IntersectionObserver((entries) => setNear((now) => {
      const next = new Set(now)
      for (const e of entries) {
        const n = Number((e.target as HTMLElement).dataset.page)
        if (e.isIntersecting) next.add(n)
        else next.delete(n)
      }
      return next
    }), { root: el, rootMargin: '60% 0px' })
    for (const p of el.querySelectorAll('[data-page]')) observer.observe(p)
    return () => observer.disconnect()
  }, [doc, !!scale]) // eslint-disable-line

  // Zooming and resizing keep the same line in view
  const was = useRef(0)
  useLayoutEffect(() => {
    const el = scroller.current
    if (el && was.current && scale && was.current !== scale) {
      const by = scale / was.current
      el.scrollTop = el.scrollTop * by
      el.scrollLeft = (el.scrollLeft + el.clientWidth / 2) * by - el.clientWidth / 2
    }
    was.current = scale
  }, [scale])

  const jump = useCallback((n: number, top = 0) => {
    const el = scroller.current
    const p = sheet(n)
    if (!el || !p) return
    here.current = n
    const at = p.offsetTop + top * p.offsetHeight
    if (top && at > el.scrollTop + 20 && at < el.scrollTop + el.clientHeight - 60) return // already to be seen
    el.scrollTop = Math.max(0, at - (top ? 90 : 0))
  }, [])
  useEffect(() => { if (doc && scale && page !== here.current && page >= 1 && page <= total) { shownQuote.current = ''; jump(page) } }, [doc, !!scale, page, total, jump]) // eslint-disable-line
  const scrolled = () => {
    const el = scroller.current
    if (!el || !doc || !here.current) return
    const line = el.scrollTop + el.clientHeight / 3
    let now = 1
    for (const p of el.querySelectorAll<HTMLElement>('[data-page]')) { if (p.offsetTop > line) break; now = Number(p.dataset.page) }
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 2 && el.scrollTop > 0) now = Math.max(now, here.current)
    if (now !== here.current) { here.current = now; tell.current(now) }
  }

  const learn = useCallback((n: number, size: Size) => setSizes((all) => (Math.abs(all[n - 1].width - size.width) + Math.abs(all[n - 1].height - size.height) < 0.5 ? all : all.map((s, i) => (i === n - 1 ? size : s)))), [])
  const marked = useRef(page)
  marked.current = page
  const shownQuote = useRef('')
  const wanted = useRef(quote)
  wanted.current = quote
  const toQuote = useCallback((top: number) => {
    // Scrolling back to a page with a quote must not take over the person's own scrolling
    if (marked.current === here.current && shownQuote.current === wanted.current) return
    shownQuote.current = wanted.current ?? ''
    jump(marked.current, top)
  }, [jump])
  const toFound = useCallback((n: number, top: number) => jump(n, top), [jump])

  useEffect(() => {
    let timer = 0
    const update = () => {
      clearTimeout(timer)
      timer = window.setTimeout(() => { // not at every letter while the mouse moves
        const s = getSelection()
        const from = s && !s.isCollapsed ? layerOf(s.anchorNode) : null
        const inside = from && scroller.current?.contains(from) && from === layerOf(s!.focusNode)
        const text = inside ? s!.toString().normalize('NFKC').replace(/\s+/g, ' ').trim() : ''
        setSelected((now) => (text ? (now?.text === text ? now : { text, page: Number((from!.parentElement as HTMLElement).dataset.page) }) : null))
      }, 120)
    }
    document.addEventListener('selectionchange', update)
    return () => { clearTimeout(timer); document.removeEventListener('selectionchange', update) }
  }, [])

  const size = (by: number) => setZoom((z) => Math.min(4, Math.max(0.5, Math.round((z + by) * 100) / 100)))
  useEffect(() => { // a pinch on the trackpad arrives as a wheel with Ctrl
    const el = scroller.current
    if (!el) return
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return
      e.preventDefault()
      setZoom((z) => Math.min(4, Math.max(0.5, z * Math.exp(-e.deltaY / 200))))
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [])

  return (
    <section className="pdf" aria-label="PDF" data-aim={!!onSpot || undefined} onKeyDown={(e) => {
      const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]
      if (onNudge && way && !(e.target as HTMLElement).closest('input')) { e.preventDefault(); return onNudge((way[0] * (e.shiftKey ? 2 : 0.5)) / scale, (way[1] * (e.shiftKey ? 2 : 0.5)) / scale) }
      if ((e.ctrlKey || e.metaKey) && e.key === 'f') { e.preventDefault(); setFinding(true) }
    }}>
      <div className="pdf-bar">
        <button aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹</button>
        <PageBox page={page} total={total} onPage={onPage} />
        <button aria-label="Next page" disabled={!total || page >= total} onClick={() => onPage(page + 1)}>›</button>
        <span className="grow" />
        <button className="word" aria-expanded={finding} disabled={!doc} onClick={() => { setFinding(!finding); setFound('') }}>Find</button>
        <button aria-label="Zoom out" disabled={zoom <= 0.5} onClick={() => size(-0.15)}>−</button>
        <button className="word" title="Fit the page to the width" aria-label={`Zoom ${Math.round(zoom * 100)}%. Fit to the width`} onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
        <button aria-label="Zoom in" disabled={zoom >= 4} onClick={() => size(0.15)}>+</button>
        {children}
      </div>
      {finding && doc && <Find doc={doc} from={page} onGo={(text, n) => { setFound(text); setHit(n); if (n) jump(n); if (n) tell.current(n) }} onClose={() => { setFinding(false); setFound('') }} />}
      {scanned && <p className="hint">This page has little or no readable text, so it is probably a scan. Type the quote yourself.</p>}
      {!doc && !error && <progress aria-label="Opening the PDF" max={1} value={loaded} />}
      {error && <p className="error" role="alert">The PDF could not be shown: {error}</p>}
      {/* Focusable so the pages can be scrolled from the keyboard */}
      <div className="pdf-scroll" role="region" ref={scroller} tabIndex={0} aria-label={`Page ${page}`} onScroll={scrolled}>
        {doc && scale > 0 && (
          <div className="pdf-pages" style={{ gap: GAP }}>
            {sizes.map((s, i) => (
              <Page
                key={i} doc={doc} number={i + 1} size={s} scale={scale} near={near.has(i + 1)} quote={i + 1 === page ? quote : null} found={i + 1 === hit ? found : ''} marks={marks?.filter((m) => m.page === i + 1)} onSpot={onSpot}
                onSize={learn} onQuote={toQuote} onFound={toFound} onError={setError}
              />
            ))}
          </div>
        )}
      </div>
      {selected && target && (
        <button
          className="primary use-quote"
          onPointerDown={(e) => e.preventDefault()} // keeps the selection
          onClick={() => {
            onUseQuote(selected.text, selected.page)
            getSelection()?.removeAllRanges()
          }}
        >
          Use as the quote for {target}
        </button>
      )}
    </section>
  )
}

/** Looks through the words of every page, one page after another. */
function Find({ doc, from, onGo, onClose }: { doc: pdfjs.PDFDocumentProxy; from: number; onGo: (text: string, page: number) => void; onClose: () => void }) {
  const [text, setText] = useState('')
  const [said, setSaid] = useState('')
  const pages = useRef<Promise<string>[]>([])
  const last = useRef({ text: '', page: 0 })
  const look = async (back: boolean) => {
    const needle = compact(text).toLowerCase()
    if (!needle) return
    const total = doc.numPages
    const again = last.current.text === needle
    const start = again ? last.current.page + (back ? -1 : 1) : from
    for (let i = 0; i < total; i++) {
      const n = ((start - 1 + (back ? -i : i)) % total + total) % total + 1
      pages.current[n] ??= doc.getPage(n).then((p) => p.getTextContent()).then((c) => compact(c.items.map((t) => ('str' in t ? t.str : '')).join('')).toLowerCase())
      if ((await pages.current[n]).includes(needle)) {
        last.current = { text: needle, page: n }
        setSaid(`Page ${n}`)
        return onGo(text, n)
      }
    }
    setSaid('Not found')
    onGo('', 0)
  }
  return (
    <form className="pdf-find" onSubmit={(e) => { e.preventDefault(); void look(false) }} onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }}>
      <input autoFocus type="search" aria-label="Find in this PDF" placeholder="Find in this PDF" value={text} onChange={(e) => { setText(e.target.value); setSaid('') }} />
      <span className="muted" role="status">{said}</span>
      <button type="button" disabled={!text.trim()} onClick={() => void look(true)}>Previous</button><button disabled={!text.trim()}>Next</button><button type="button" className="link" onClick={onClose}>Close</button>
    </form>
  )
}

function PageBox({ page, total, onPage }: { page: number; total: number; onPage: (page: number) => void }) {
  const [text, setText] = useState(String(page))
  useEffect(() => setText(String(page)), [page])
  const go = () => {
    const n = Number(text)
    if (Number.isInteger(n) && n >= 1 && n <= total) onPage(n)
    else setText(String(page))
  }
  return (
    <label className="page-box">
      Page
      <input inputMode="numeric" value={text} onChange={(e) => setText(e.target.value)} onBlur={go} onKeyDown={(e) => e.key === 'Enter' && go()} />
      of {total || '…'}
    </label>
  )
}
