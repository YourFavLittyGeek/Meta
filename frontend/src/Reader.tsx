import { lazy, Suspense, useEffect, useRef, useState } from 'react'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))

/** The PDF, over the page. Closing it brings back the page as it was. */
export function Reader({ title, url, back: name, onClose }: { title: string; url: string; back: string; onClose: () => void }) {
  const [page, setPage] = useState(1)
  const back = useRef<HTMLButtonElement>(null)
  useEffect(() => { const was = document.activeElement as HTMLElement | null; back.current?.focus(); return () => was?.focus?.() }, [])
  return (
    <div className="reader" role="dialog" aria-modal="true" aria-label={title}>
      <header><strong>{title}</strong><button ref={back} onClick={onClose}>{name}</button></header>
      <Suspense fallback={<p className="muted">Opening the PDF…</p>}><PdfPane url={url} page={page} onPage={setPage} quote={null} quotePage={null} scanned={false} target={null} onUseQuote={() => {}} /></Suspense>
    </div>
  )
}
