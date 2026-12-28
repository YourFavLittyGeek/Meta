import { useState } from 'react'
import { api, message, SOURCES, type KnownPaper } from './api'

export type Checked = { key: string; papers: KnownPaper[] } | null
type Query = { source: string; query: string }

/** Tells whether an earlier answer still belongs to this list and these searches. */
export const checkKey = (text: string, searches: Query[]) => JSON.stringify([text.trim(), searches.map((s) => [s.source, s.query])])

export function KnownPapers({ pid, text, onText, searches, checked, onChecked, children }: {
  pid: string; text: string; onText: (t: string) => void; searches: Query[]; checked: Checked; onChecked: (c: Checked) => void; children?: React.ReactNode
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const key = checkKey(text, searches)
  const run = async () => {
    setBusy(true)
    setError('')
    try {
      onChecked({ key, papers: (await api.checkSearch(pid, text, searches)).papers })
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const current = checked?.key === key ? checked.papers : []
  return (
    <section className="sheet">
      <h3>Test the search first</h3>
      <label>Papers you know belong in the review<textarea rows={3} value={text} placeholder={'10.5334/gh.1211\n37701356'} onChange={(e) => onText(e.target.value)} />
        <span className="muted">3 to 5 papers, one per line: DOI, PubMed number or full title. If the search misses one, it misses others like it.</span></label>
      <div><button type="button" disabled={busy || !text.trim() || !searches.length} onClick={() => void run()}>{busy ? 'Checking…' : 'Check that the search finds them'}</button></div>
      {error && <p className="error" role="alert">{error}</p>}
      {current.length > 0 && <Answer papers={current} />}
      {children}
    </section>
  )
}

function Answer({ papers }: { papers: KnownPaper[] }) {
  return (
    <ul className="options" role="status">
      {papers.map((p) => (
        <li key={p.text}>
          <div>
            <strong>{p.text}</strong>
            <p className={p.status === 'found' ? 'muted' : 'warn'}>{
              p.status === 'found' ? `Found in ${Object.keys(p.sources).filter((s) => p.sources[s] === 'found').map((s) => SOURCES[s]).join(' and ')}`
                : p.status === 'missed' ? 'The search misses this paper.' : 'Not in these databases, or not recognised. Try its DOI. If it is right, search another database too.'}</p>
            {p.status === 'missed' && p.because.map((b) => <p key={b} className="muted">It does not match this part: <code>{b}</code></p>)}
            {p.status === 'missed' && <p className="muted">Add words from its title or abstract to that part{p.because.length ? '' : ' of the search'}, or remove the part.</p>}
          </div>
        </li>
      ))}
    </ul>
  )
}
