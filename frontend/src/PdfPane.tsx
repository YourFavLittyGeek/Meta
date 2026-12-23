import { useEffect, useRef, useState } from 'react'
import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { message } from './api'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

interface Box {
  left: number
  top: number
  width: number
  height: number
}

const compact = (text: string) => text.normalize('NFKC').replace(/[\s\u00ad\u200b|]/g, '')

/** Rectangles covering `quote` in the text layer. Spacing is ignored, as in the server's quote check. */
function findQuote(layer: HTMLElement, quote: string): Box[] {
  const needle = compact(quote)
  if (!needle) return []
  let text = ''
  const at: { node: Text; offset: number }[] = []
  const walker = document.createTreeWalker(layer, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    for (let offset = 0; offset < node.data.length; offset++) {
      for (const ch of compact(node.data[offset])) {
        text += ch
        at.push({ node, offset })
      }
    }
  }
  const start = text.indexOf(needle)
  if (start < 0) return []
  const base = layer.getBoundingClientRect()
  const boxes: Box[] = []
  // One range per text node: a range across nodes would also cover the gaps between columns
  for (let i = start; i < start + needle.length; ) {
    let end = i
    while (end + 1 < start + needle.length && at[end + 1].node === at[i].node) end++
    const range = document.createRange()
    range.setStart(at[i].node, at[i].offset)
    range.setEnd(at[end].node, at[end].offset + 1)
    for (const r of range.getClientRects()) {
      boxes.push({ left: r.left - base.left, top: r.top - base.top, width: r.width, height: r.height })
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
  /** More buttons for the bar */
  children?: React.ReactNode
}

export function PdfPane({ url, page, onPage, quote, scanned, target, onUseQuote, children }: Props) {
  const [doc, setDoc] = useState<pdfjs.PDFDocumentProxy | null>(null)
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState(0)
  const [width, setWidth] = useState(0)
  const [zoom, setZoom] = useState(1)
  const [rendered, setRendered] = useState(0)
  const [boxes, setBoxes] = useState<Box[]>([])
  const [selected, setSelected] = useState('')
  const scroller = useRef<HTMLDivElement>(null)
  const sheet = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const layer = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setDoc(null)
    setError('')
    setLoaded(0)
    const task = pdfjs.getDocument({
      url,
      wasmUrl: '/pdfjs/wasm/',
      cMapUrl: '/pdfjs/cmaps/',
      standardFontDataUrl: '/pdfjs/standard_fonts/',
    })
    let live = true
    task.onProgress = ({ loaded, total }: { loaded: number; total: number }) => { if (live && total) setLoaded(Math.min(1, loaded / total)) }
    task.promise.then(
      (d) => live && setDoc(d),
      (e) => live && setError(message(e)),
    )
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
    return () => {
      clearTimeout(timer)
      observer.disconnect()
    }
  }, [])

  useEffect(() => {
    if (!doc || !width || page < 1 || page > doc.numPages) return
    let live = true
    let task: pdfjs.RenderTask | undefined
    let text: pdfjs.TextLayer | undefined
    setBoxes([])
    setSelected('')
    ;(async () => {
      const p = await doc.getPage(page)
      if (!live || !canvas.current || !layer.current || !sheet.current) return
      const viewport = p.getViewport({ scale: ((width - 2) / p.getViewport({ scale: 1 }).width) * zoom })
      const ratio = window.devicePixelRatio || 1
      // Draw off screen first, so changing page doesn't flash white
      const buffer = document.createElement('canvas')
      buffer.width = Math.floor(viewport.width * ratio)
      buffer.height = Math.floor(viewport.height * ratio)
      task = p.render({ canvas: buffer, viewport, transform: [ratio, 0, 0, ratio, 0, 0] })
      await task.promise
      const content = await p.getTextContent()
      if (!live) return
      canvas.current.width = buffer.width
      canvas.current.height = buffer.height
      canvas.current.getContext('2d')!.drawImage(buffer, 0, 0)
      sheet.current.style.width = `${viewport.width}px`
      sheet.current.style.height = `${viewport.height}px`
      sheet.current.style.setProperty('--total-scale-factor', String(viewport.scale))
      layer.current.replaceChildren()
      text = new pdfjs.TextLayer({ textContentSource: content, container: layer.current, viewport })
      await text.render()
      if (live) setRendered((n) => n + 1)
    })().catch((e) => {
      if (live && e?.name !== 'RenderingCancelledException') setError(message(e))
    })
    return () => {
      live = false
      task?.cancel()
      text?.cancel()
    }
  }, [doc, page, width, zoom])

  useEffect(() => {
    if (!layer.current || !rendered) return
    const found = quote ? findQuote(layer.current, quote) : []
    setBoxes(found)
    const el = scroller.current
    if (found.length && el) {
      const top = found[0].top
      if (top < el.scrollTop || top > el.scrollTop + el.clientHeight - 60) {
        const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
        el.scrollTo({ top: Math.max(0, top - 120), behavior: calm ? 'auto' : 'smooth' })
      }
    }
  }, [quote, rendered])

  useEffect(() => {
    const update = () => {
      const s = document.getSelection()
      const inside = s && !s.isCollapsed && layer.current?.contains(s.anchorNode) && layer.current.contains(s.focusNode)
      setSelected(inside ? s.toString().trim() : '')
    }
    document.addEventListener('selectionchange', update)
    return () => document.removeEventListener('selectionchange', update)
  }, [])

  const total = doc?.numPages ?? 0
  return (
    <section className="pdf" aria-label="PDF">
      <div className="pdf-bar">
        <button aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹</button>
        <PageBox page={page} total={total} onPage={onPage} />
        <button aria-label="Next page" disabled={!total || page >= total} onClick={() => onPage(page + 1)}>›</button>
        <span className="grow" />
        <button aria-label="Zoom out" disabled={zoom <= 0.5} onClick={() => setZoom(zoom - 0.25)}>−</button>
        <button aria-label="Zoom in" disabled={zoom >= 3} onClick={() => setZoom(zoom + 0.25)}>+</button>
        {children}
      </div>
      {scanned && <p className="hint">This page has little or no readable text, so it is probably a scan. Type the quote yourself.</p>}
      {!doc && !error && <progress aria-label="Opening the PDF" max={1} value={loaded} />}
      {error && <p className="error" role="alert">The PDF could not be shown: {error}</p>}
      {/* Focusable so the page can be scrolled from the keyboard */}
      <div className="pdf-scroll" role="region" ref={scroller} tabIndex={0} aria-label={`Page ${page}`}>
        <div className="sheet" ref={sheet}>
          <canvas ref={canvas} />
          {boxes.map((b, i) => <div key={i} className="mark" style={b} />)}
          <div className="textLayer" ref={layer} />
        </div>
      </div>
      {selected && target && (
        <button
          className="primary use-quote"
          onPointerDown={(e) => e.preventDefault()} // keeps the selection
          onClick={() => {
            onUseQuote(selected, page)
            document.getSelection()?.removeAllRanges()
          }}
        >
          Use as the quote for {target}
        </button>
      )}
    </section>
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
