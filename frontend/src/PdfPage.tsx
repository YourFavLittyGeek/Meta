import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import * as pdfjs from 'pdfjs-dist'
import { message } from './api'
import type { Hit } from './pdfFind'
import { type Box, textBoxes } from './pdfSelect'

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
  const end = at[start + needle.length - 1]
  const range = document.createRange()
  range.setStart(at[start].node, at[start].offset)
  range.setEnd(end.node, end.offset + 1)
  return textBoxes(layer, range)
}

function hitBoxes(layer: HTMLElement, divs: HTMLElement[], hit: Hit): Box[] {
  return hit.pieces.flatMap(({ item, from, to }) => {
    const node = divs[item]?.firstChild
    if (!(node instanceof Text)) return []
    const range = document.createRange()
    range.setStart(node, Math.min(from, node.length))
    range.setEnd(node, Math.min(to + 1, node.length))
    return textBoxes(layer, range)
  })
}

/** Browsers refuse or slow down on larger pictures. A page zoomed further in is drawn a little softer. */
const MAX_PIXELS = 16_000_000

interface Props {
  doc: pdfjs.PDFDocumentProxy
  number: number
  scale: number
  top: number
  width: number
  height: number
  quote: string | null
  hits: Hit[]
  hit: Hit | null
  selected: Box[] | undefined
  /** Where on the page the quote or the search result is, once it is known */
  onPlace: (kind: 'quote' | 'hit', page: number, box: Box) => void
  onError: (text: string) => void
}

/** One page: the picture, the text over it, and the marks between them. */
export function PdfPage({ doc, number, scale, top, width, height, quote, hits, hit, selected, onPlace, onError }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const layer = useRef<HTMLDivElement>(null)
  const [divs, setDivs] = useState<HTMLElement[] | null>(null)
  const [marks, setMarks] = useState<{ quote: Box[]; hits: Box[]; hit: Box[] }>({ quote: [], hits: [], hit: [] })
  const tell = useRef({ onPlace, onError })
  tell.current = { onPlace, onError }

  useEffect(() => {
    let live = true
    let task: pdfjs.RenderTask | undefined
    ;(async () => {
      const page = await doc.getPage(number)
      if (!live) return
      const viewport = page.getViewport({ scale })
      const ratio = Math.min(window.devicePixelRatio || 1, Math.sqrt(MAX_PIXELS / (viewport.width * viewport.height)))
      // Draw off screen first, so zooming doesn't flash white
      const buffer = document.createElement('canvas')
      buffer.width = Math.floor(viewport.width * ratio)
      buffer.height = Math.floor(viewport.height * ratio)
      task = page.render({ canvas: buffer, viewport, transform: [ratio, 0, 0, ratio, 0, 0] })
      await task.promise
      if (!live || !canvas.current) return
      canvas.current.width = buffer.width
      canvas.current.height = buffer.height
      canvas.current.getContext('2d')!.drawImage(buffer, 0, 0)
    })().catch((e) => {
      if (live && e?.name !== 'RenderingCancelledException') tell.current.onError(message(e))
    })
    return () => {
      live = false
      task?.cancel()
    }
  }, [doc, number, scale])

  // The text follows the zoom by itself, so it is placed only once and a selection in it stays
  useEffect(() => {
    let live = true
    let text: pdfjs.TextLayer | undefined
    ;(async () => {
      const page = await doc.getPage(number)
      const content = await page.getTextContent()
      if (!live || !layer.current) return
      layer.current.replaceChildren()
      text = new pdfjs.TextLayer({ textContentSource: content, container: layer.current, viewport: page.getViewport({ scale: 1 }) })
      await text.render()
      if (live) setDivs(text.textDivs)
    })().catch((e) => {
      if (live && e?.name !== 'AbortException') tell.current.onError(message(e))
    })
    return () => {
      live = false
      text?.cancel()
    }
  }, [doc, number])

  useLayoutEffect(() => {
    const el = layer.current
    if (!el || !divs) return
    const found = {
      quote: quote ? findQuote(el, quote) : [],
      hits: hits.filter((h) => h !== hit).flatMap((h) => hitBoxes(el, divs, h)),
      hit: hit ? hitBoxes(el, divs, hit) : [],
    }
    setMarks(found)
    if (found.quote.length) tell.current.onPlace('quote', number, found.quote[0])
    if (found.hit.length) tell.current.onPlace('hit', number, found.hit[0])
  }, [divs, quote, hits, hit, number, scale])

  const draw = (boxes: Box[] | undefined, kind = '') => !!boxes?.length && <div className={`pdf-marks ${kind}`}>{boxes.map((b, i) => <div key={i} style={b} />)}</div>
  return (
    <div className="sheet" data-page={number} style={{ top, width, height, '--total-scale-factor': scale } as React.CSSProperties}>
      <canvas ref={canvas} />
      {draw(marks.hits, 'pdf-hits')}
      {draw(marks.quote)}
      {draw(marks.hit, 'pdf-hit')}
      {draw(selected, 'pdf-selected')}
      <div className="textLayer" ref={layer} />
    </div>
  )
}
