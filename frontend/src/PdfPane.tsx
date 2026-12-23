import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { message } from './api'
import { Finder, type Hit } from './pdfFind'
import { PdfPage } from './PdfPage'
import { type Box, selectByMouse, textBoxes } from './pdfSelect'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

/** Space between two pages */
const GAP = 12
const NO_HITS: Hit[] = []

interface Props {
  url: string
  page: number
  /** Also called when another page is scrolled into view */
  onPage: (page: number) => void
  quote: string | null
  quotePage: number | null
  scanned: boolean
  target: string | null
  onUseQuote: (text: string, page: number) => void
}

interface Size {
  width: number
  height: number
}

/** The page that is being read: the last one that begins above the upper third of the window. */
function pageAt(places: { top: number; height: number }[], top: number, view: number): number {
  let page = 1
  places.forEach((p, i) => { if (p.top <= top + Math.min(view * 0.35, p.height / 2)) page = i + 1 })
  return page
}

export function PdfPane({ url, page, onPage, quote, quotePage, scanned, target, onUseQuote }: Props) {
  const [doc, setDoc] = useState<pdfjs.PDFDocumentProxy | null>(null)
  const [sizes, setSizes] = useState<Size[]>([])
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState(0)
  const [width, setWidth] = useState(0)
  const [zoom, setZoom] = useState(1)
  const [view, setView] = useState({ top: 0, height: 0 })
  const [selected, setSelected] = useState<{ text: string; boxes: Map<number, Box[]> } | null>(null)
  const [finding, setFinding] = useState(false)
  const [found, setFound] = useState<{ hits: Hit[]; at: number; readable: boolean } | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const sheets = useRef<HTMLDivElement>(null)
  /** The page the parent knows from scrolling, so that hearing it back doesn't scroll again */
  const told = useRef(0)
  /** Where the pane itself scrolled to: at the end of a paper another page can be nearer to the top than the one asked for */
  const sent = useRef(-1)
  /** What still has to be scrolled to once its page is there */
  const wanted = useRef<{ quote: boolean; hit: boolean; key: string; for: Hit | null }>({ quote: false, hit: false, key: '', for: null })
  const tellPage = useRef(onPage)
  tellPage.current = onPage

  useEffect(() => {
    setDoc(null)
    setSizes([])
    setError('')
    setLoaded(0)
    setSelected(null)
    setFound(null)
    told.current = 0
    const task = pdfjs.getDocument({
      url,
      wasmUrl: '/pdfjs/wasm/',
      cMapUrl: '/pdfjs/cmaps/',
      standardFontDataUrl: '/pdfjs/standard_fonts/',
    })
    let live = true
    task.onProgress = ({ loaded, total }: { loaded: number; total: number }) => { if (live && total) setLoaded(Math.min(1, loaded / total)) }
    ;(async () => {
      const d = await task.promise
      const size = async (n: number) => {
        const { width, height } = (await d.getPage(n)).getViewport({ scale: 1 })
        return { width, height }
      }
      // Pages usually have one size, so the first page can be shown before the others are measured
      const first = await size(1)
      if (!live) return
      setSizes(Array.from({ length: d.numPages }, () => first))
      setDoc(d)
      const all = await Promise.all(Array.from({ length: d.numPages }, (_, i) => size(i + 1)))
      if (live && all.some((s) => s.width !== first.width || s.height !== first.height)) setSizes(all)
    })().catch((e) => live && setError(message(e)))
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
      timer = window.setTimeout(() => {
        setWidth(el.clientWidth)
        setView({ top: el.scrollTop, height: el.clientHeight })
      }, 80)
    })
    observer.observe(el)
    return () => {
      clearTimeout(timer)
      observer.disconnect()
    }
  }, [])

  const places = useMemo(() => {
    let top = 0
    return width ? sizes.map((s) => {
      const scale = ((width - 2) / s.width) * zoom
      const place = { top, scale, width: s.width * scale, height: s.height * scale }
      top += place.height + GAP
      return place
    }) : []
  }, [sizes, width, zoom])
  const last = places.at(-1)
  const tall = last ? last.top + last.height : 0

  const scrollTo = useCallback((top: number, left?: number) => {
    const el = scroller.current
    if (!el) return
    el.scrollTop = Math.max(0, top)
    if (left !== undefined) el.scrollLeft = Math.max(0, left)
    sent.current = el.scrollTop
    setView({ top: el.scrollTop, height: el.clientHeight })
  }, [])

  // Zooming, or a new width, keeps the same place of the paper at the top
  const before = useRef(places)
  useLayoutEffect(() => {
    const was = before.current
    before.current = places
    const el = scroller.current
    if (!el || !was.length || was.length !== places.length || was === places) return
    const i = Math.max(0, was.filter((p) => p.top <= el.scrollTop).length - 1)
    scrollTo(places[i].top + ((el.scrollTop - was[i].top) / was[i].height) * places[i].height)
  }, [places, scrollTo])

  // Another page was asked for
  const ready = places.length > 0
  useLayoutEffect(() => {
    if (!ready || told.current === page) return
    told.current = page
    const place = before.current[page - 1]
    if (place) scrollTo(place.top)
  }, [page, ready, scrollTo])

  const onScroll = () => {
    const el = scroller.current!
    setView({ top: el.scrollTop, height: el.clientHeight })
    if (!ready || Math.abs(el.scrollTop - sent.current) < 2) return
    sent.current = -1
    const atEnd = el.scrollTop > 0 && el.scrollTop + el.clientHeight >= el.scrollHeight - 2
    const now = atEnd ? places.length : pageAt(places, el.scrollTop, el.clientHeight)
    if (now === told.current) return
    told.current = now
    tellPage.current(now)
  }

  const readSelection = useCallback(() => {
    const s = document.getSelection()
    const root = sheets.current
    if (!s || s.isCollapsed || !s.rangeCount || !root?.contains(s.anchorNode)) return setSelected(null)
    const range = s.getRangeAt(0)
    const boxes = new Map<number, Box[]>()
    for (const layer of root.querySelectorAll<HTMLElement>('.textLayer')) {
      if (!range.intersectsNode(layer)) continue
      const on = textBoxes(layer, range)
      if (on.length) boxes.set(Number(layer.parentElement!.dataset.page), on)
    }
    const text = s.toString().trim()
    setSelected(text && boxes.size ? { text, boxes } : null)
  }, [])
  useEffect(() => {
    document.addEventListener('selectionchange', readSelection)
    const stop = selectByMouse(scroller.current!, sheets.current!)
    return () => {
      stop()
      document.removeEventListener('selectionchange', readSelection)
    }
  }, [readSelection])
  useLayoutEffect(readSelection, [places, readSelection])

  // The pages near the window are drawn. Those with selected text stay, or the browser would lose the selection.
  const picked = selected ? [...selected.boxes.keys()] : []
  const [firstPicked, lastPicked] = [Math.min(...picked), Math.max(...picked)]
  const shown = places.flatMap((p, i) => {
    const near = p.top < view.top + view.height * 1.75 && p.top + p.height > view.top - view.height * 0.75
    return near || (i + 1 >= firstPicked && i + 1 <= lastPicked) ? [i + 1] : []
  })

  // Noted while rendering, because the pages report their places before the effects of the pane run
  const hit = found?.hits[found.at] ?? null
  const key = `${doc?.fingerprints[0]} ${quotePage} ${quote}`
  if (wanted.current.key !== key) Object.assign(wanted.current, { key, quote: !!quote })
  if (wanted.current.for !== hit) Object.assign(wanted.current, { for: hit, hit: !!hit })
  useLayoutEffect(() => {
    const place = hit && before.current[hit.page - 1]
    if (!place || !scroller.current) return
    const { scrollTop, clientHeight } = scroller.current
    // Bring the page near, so that it is drawn. The exact place comes from the page.
    if (place.top > scrollTop + clientHeight || place.top + place.height < scrollTop) scrollTo(place.top)
    if (told.current !== hit.page) {
      told.current = hit.page
      tellPage.current(hit.page)
    }
  }, [hit, scrollTo])

  const onPlace = (kind: 'quote' | 'hit', on: number, box: Box) => {
    const el = scroller.current
    const place = places[on - 1]
    if (!el || !place || !wanted.current[kind]) return
    wanted.current[kind] = false
    if (on === page) told.current = on // the page itself needs no scrolling any more
    const top = place.top + box.top
    const across = box.left < el.scrollLeft || box.left + box.width > el.scrollLeft + el.clientWidth
    if (top < el.scrollTop || top > el.scrollTop + el.clientHeight - 60 || across) scrollTo(top - 120, across ? box.left - 60 : undefined)
  }

  const total = places.length ? doc?.numPages ?? 0 : 0
  const byPage = useMemo(() => {
    const pages = new Map<number, Hit[]>()
    for (const h of found?.hits ?? NO_HITS) pages.set(h.page, [...(pages.get(h.page) ?? []), h])
    return pages
  }, [found?.hits])
  const onePage = selected?.boxes.size === 1

  // Beside the end of the selected text, or above its beginning when there is no room below
  const [dragging, setDragging] = useState(false)
  useEffect(() => {
    const stop = () => setDragging(false)
    addEventListener('pointerup', stop)
    addEventListener('pointercancel', stop)
    return () => {
      removeEventListener('pointerup', stop)
      removeEventListener('pointercancel', stop)
    }
  }, [])
  const beside = () => {
    const last = selected!.boxes.get(lastPicked)!
    const first = selected!.boxes.get(firstPicked)!
    const end = places[lastPicked - 1].top + Math.max(...last.map((b) => b.top + b.height)) + 8
    const start = places[firstPicked - 1].top + Math.min(...first.map((b) => b.top)) - 52
    const low = view.top + view.height - 56
    const left = Math.min(...last.map((b) => b.left))
    return { top: end <= low ? end : start >= view.top ? start : low, left: Math.max(8, Math.min(left, width - 330)) }
  }
  return (
    <section className="pdf" aria-label="PDF">
      <div className="pdf-bar">
        <div className="tools">
        <button aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹</button>
        <PageBox page={page} total={total} onPage={onPage} />
        <button aria-label="Next page" disabled={!total || page >= total} onClick={() => onPage(page + 1)}>›</button>
        </div>
        <span className="grow" />
        <button className="pdf-find" aria-expanded={finding} disabled={!doc} onClick={() => setFinding(!finding)}>Find</button>
        <div className="tools" role="group" aria-label="Zoom">
        <button aria-label="Zoom out" disabled={zoom <= 0.5} onClick={() => setZoom(zoom - 0.25)}>−</button>
        <span className="zoom">{Math.round(zoom * 100)}%</span>
        <button aria-label="Zoom in" disabled={zoom >= 3} onClick={() => setZoom(zoom + 0.25)}>+</button>
        </div>
      </div>
      <FindBar doc={doc} open={finding} onOpen={setFinding} page={page} found={found} onFound={setFound} />
      {scanned && <p className="hint">This page has little or no readable text, so it is probably a scan. Type the quote yourself.</p>}
      {!doc && !error && <progress aria-label="Opening the PDF" max={1} value={loaded} />}
      {error && <p className="error" role="alert">The PDF could not be shown: {error}</p>}
      {/* Focusable so the pages can be scrolled from the keyboard */}
      <div className="pdf-scroll" role="region" ref={scroller} tabIndex={0} aria-label={`Page ${page}`} onScroll={onScroll} onPointerDown={(e) => setDragging(!(e.target as Element).closest('button'))}>
        <div className="sheets" ref={sheets} style={{ height: tall, width: Math.max(0, ...places.map((p) => p.width)) }}>
          {doc && shown.map((n) => (
            <PdfPage
              key={`${doc.fingerprints[0]}-${n}`} doc={doc} number={n} {...places[n - 1]}
              quote={n === quotePage ? quote : null} hits={byPage.get(n) ?? NO_HITS} hit={hit?.page === n ? hit : null}
              selected={selected?.boxes.get(n)} onPlace={onPlace} onError={setError}
            />
          ))}
          {selected && target && !dragging && places[lastPicked - 1] && (
            <button
              className="primary use-quote"
              style={beside()}
              disabled={!onePage}
              onPointerDown={(e) => e.preventDefault()} // keeps the selection
              onClick={() => {
                onUseQuote(selected.text, picked[0])
                document.getSelection()?.removeAllRanges()
              }}
            >
              {onePage ? `Use as the quote for ${target}` : 'A quote has to be on one page'}
            </button>
          )}
        </div>
      </div>
    </section>
  )
}

interface FindProps {
  doc: pdfjs.PDFDocumentProxy | null
  open: boolean
  onOpen: (open: boolean) => void
  page: number
  found: { hits: Hit[]; at: number; readable: boolean } | null
  onFound: (found: FindProps['found']) => void
}

function FindBar({ doc, open, onOpen, page, found, onFound }: FindProps) {
  const [query, setQuery] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const finder = useMemo(() => doc && new Finder(doc), [doc])
  const now = useRef(page)
  now.current = page

  // The browser's own search would only see the pages that are drawn
  useEffect(() => {
    const listen = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== 'f') return
      e.preventDefault()
      onOpen(true)
      input.current?.select()
    }
    addEventListener('keydown', listen)
    return () => removeEventListener('keydown', listen)
  }, [onOpen])
  useEffect(() => { if (open) input.current?.select() }, [open])

  useEffect(() => {
    if (!open || !finder || !query.trim()) return onFound(null)
    let live = true
    const timer = setTimeout(() => {
      finder.find(query, () => live).then((r) => {
        if (!live || !r) return
        // Begin with the page that is open
        onFound({ ...r, at: Math.max(0, r.hits.findIndex((h) => h.page >= now.current)) })
      }, () => live && onFound({ hits: [], at: 0, readable: true }))
    }, 200)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [finder, query, open, onFound])

  if (!open) return null
  const count = found?.hits.length ?? 0
  const go = (by: number) => { if (found && count) onFound({ ...found, at: (found.at + by + count) % count }) }
  return (
    <div className="pdf-bar" role="search">
      <input
        ref={input} className="grow" aria-label="Find in this paper" placeholder="Find in this paper" value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') { e.preventDefault(); go(e.shiftKey ? -1 : 1) }
          if (e.key === 'Escape') { e.stopPropagation(); onOpen(false) }
        }}
      />
      <span className="pdf-count" role="status">{!query.trim() || !found ? '' : count ? `${found.at + 1} of ${count}` : found.readable ? 'Not found' : 'No text: this is a scan'}</span>
      <button aria-label="Previous result" disabled={!count} onClick={() => go(-1)}>‹</button>
      <button aria-label="Next result" disabled={!count} onClick={() => go(1)}>›</button>
      <button aria-label="Close search" onClick={() => onOpen(false)}>×</button>
    </div>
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
