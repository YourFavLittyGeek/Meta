import { useEffect, useRef, useState } from 'react'
import { api, message, type SearchData } from './api'

const n = (count: number | null) => (count === null ? '' : `${count.toLocaleString()} papers`)

/** What the suggested search looks for. Other names for each term come from MeSH, the subject headings of PubMed. */
export function Words({ pid, data, onChange }: { pid: string; data: SearchData; onChange: (d: SearchData) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const asked = useRef(false)
  const w = data.words
  const change = async (what: { narrow?: boolean; skip?: string[] }) => {
    setBusy(true)
    setError('')
    try {
      onChange(await api.searchWords(pid, what))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  useEffect(() => {
    if (!w.wanted || asked.current) return
    asked.current = true // once for each visit, also when it fails
    void change({})
  }, [w.wanted]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!w.blocks.length) return null
  const used = w.blocks.filter((b) => b.used)
  return (
    <section className="sheet" aria-busy={busy}>
      <h3>What the search looks for{w.total !== null && !w.narrow && !busy && <small>{n(w.total)} in PubMed</small>}</h3>
      {busy && <p className="muted" role="status">Looking up other names for your terms, and counting papers…</p>}
      {w.narrow ? <p className="muted">Only your own terms, and all parts of the question together. This misses many papers.</p> : (
        <>
          <p className="muted">A paper has to match every part that is switched on. Fewer parts miss fewer papers, but give you more to screen.</p>
          {w.blocks.map((b) => (
            <label className="option" key={b.part}>
              <span className="grow">{b.part}</span><span className="muted">{n(b.count)}</span>
              <input type="checkbox" role="switch" className="switch" checked={b.used} disabled={busy || (b.used && used.length === 1)} onChange={(e) => void change({ skip: w.blocks.filter((x) => (x.part === b.part ? !e.target.checked : !x.used)).map((x) => x.part) })} />
            </label>
          ))}
          {w.left_out.length > 0 && <p className="muted">Not searched for: {w.left_out.join(', ').toLowerCase()}. Many abstracts do not mention it, so you check it while screening.</p>}
          {w.unknown.length > 0 && <p className="muted">No other names were found for: {w.unknown.join('; ')}. Shorter or more common words may find more.</p>}
        </>
      )}
      {error && <p className="error" role="alert">{error} The search still works with your own terms.</p>}
      <div className="row">
        {error && <button type="button" onClick={() => void change({})}>Try again</button>}
        <button type="button" className="link" disabled={busy} onClick={() => void change({ narrow: !w.narrow })}>{w.narrow ? 'Use the wider search' : 'Use the narrow search of earlier versions'}</button>
      </div>
    </section>
  )
}
