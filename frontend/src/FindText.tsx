import { useEffect, useRef, useState } from 'react'
import { api, message, type Reference } from './api'

type State = { state: 'waiting' | 'looking' | 'found' | 'none' | 'failed'; text?: string }

/** Looks for the full text of papers, one after the other, and helps with those that are not free. */
export function FullTextFinder({ papers, onChanged, onClose, onRead }: { papers: Reference[]; onChanged: () => Promise<unknown>; onClose: () => void; onRead: (id: string) => void }) {
  const [all] = useState(papers) // the list stays, also when a paper has its PDF
  const [states, setStates] = useState<Record<string, State>>({})
  const [library, setLibrary] = useState('')
  const [running, setRunning] = useState(true)
  const stop = useRef(false)
  const set = (id: string, s: State) => setStates((now) => ({ ...now, [id]: s }))
  useEffect(() => {
    stop.current = false
    api.preferences().then((p) => setLibrary(p.library_link), () => {})
    let current = true
    void (async () => {
      let failures = 0
      for (const p of all) {
        if (stop.current || !current) break
        set(p.id, { state: 'looking' })
        try {
          const r = await api.findPdf(p.id)
          failures = 0
          set(p.id, r.found ? { state: 'found', text: `From ${r.source}${r.version ? `. This is the ${r.version}, not the published paper: compare before you use its numbers` : ''}.` } : { state: 'none', text: r.why })
        } catch (e) {
          set(p.id, { state: 'failed', text: message(e) })
          if (++failures === 3) break // no internet
        }
      }
      if (current) { setRunning(false); await onChanged() }
    })()
    return () => { current = false }
  }, [])
  const take = async (p: Reference) => {
    const was = states[p.id]
    set(p.id, { state: 'looking' })
    try {
      const r = await api.takeDownload(p.id)
      set(p.id, r.found ? { state: 'found', text: `“${r.file}” from your Downloads folder.` } : { state: 'none', text: r.why })
      if (r.found) await onChanged()
    } catch (e) {
      set(p.id, was?.state === 'none' ? { ...was, text: message(e) } : { state: 'failed', text: message(e) })
    }
  }
  const found = all.filter((p) => states[p.id]?.state === 'found').length
  const at = all.filter((p) => ['found', 'none', 'failed'].includes(states[p.id]?.state ?? '')).length
  const link = (p: Reference) => (p.doi ? `https://doi.org/${encodeURI(p.doi)}` : p.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(p.pmid)}/` : '')
  return (
    <section className="box finder" aria-label="Find full text">
      <div className="row">
        <strong className="grow" role="status">{running ? `Looking for full texts: ${at} of ${all.length}` : `${found} of ${all.length} found`}</strong>
        {running && all.length > 1 && <button onClick={() => { stop.current = true }}>Stop</button>}
        <button className="link" onClick={() => { stop.current = true; onClose() }}>Close</button>
      </div>
      {all.length > 1 && <progress max={all.length} value={at} aria-label="Papers looked up" />}
      <ul>
        {all.map((p) => {
          const s = states[p.id]
          return (
            <li key={p.id} data-state={s?.state}>
              {all.length > 1 && <b title={p.title}>{p.title}</b>}
              <span className="muted">{!s || s.state === 'waiting' ? (running ? 'Waiting' : 'Not looked up') : s.state === 'looking' ? 'Looking…' : s.text}</span>
              {s?.state === 'found' && <button className="link" onClick={() => onRead(p.id)}>Read</button>}
              {(s?.state === 'none' || s?.state === 'failed') && (
                <span className="row">
                  {library && p.doi && <a className="button" href={library.replace('{doi}', encodeURIComponent(p.doi))} target="_blank" rel="noreferrer">Open through my library</a>}
                  {link(p) && <a className="button" href={link(p)} target="_blank" rel="noreferrer">Open the publisher's page</a>}
                  <button onClick={() => void take(p)}>I saved it, take it from Downloads</button>
                </span>
              )}
            </li>
          )
        })}
      </ul>
      {!running && found < all.length && !library && <p className="muted">Does your university give you access? Add its link in <a href="#/plugins">Plugins</a>, and papers open through your library.</p>}
    </section>
  )
}
