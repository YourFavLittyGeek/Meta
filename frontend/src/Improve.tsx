import { useRef, useState } from 'react'
import { api, message, SOURCES, type Project, type SearchStep } from './api'

const MOST = 4 // steps after the first count
const SIZE = { few: 'Too few', fine: 'A good size', many: 'Too many to read' }

/** Counts what a search finds, changes it and counts again. Nothing is fetched, and the person chooses which search to keep. */
export function Improve({ project, source, query, onUse }: { project: Project; source: string; query: string; onUse: (query: string) => void }) {
  const [steps, setSteps] = useState<SearchStep[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [said, setSaid] = useState('')
  const [agreed, setAgreed] = useState(false)
  const going = useRef(false)
  const cloud = project.ai.ready && !project.ai.local

  const look = async (so: SearchStep[], most: number) => {
    going.current = true
    setBusy(true)
    setError('')
    setSaid('')
    let all = so
    try {
      while (going.current && all.length < most) {
        const last = all.at(-1)
        if (last && last.size === 'fine' && so.length < all.length) break // arrived
        const next = await api.searchStep(project.id, { source, query: all.length ? undefined : query, tried: all.map(({ query: q, count }) => ({ query: q, count })), consent: agreed })
        if (!going.current) break
        if (next.done) { setSaid('Murph found no better change. You can change the words yourself.'); break }
        all = [...all, next]
        setSteps(all)
      }
    } catch (e) {
      setError(message(e))
    }
    going.current = false
    setBusy(false)
  }
  const stop = () => { going.current = false; setBusy(false) }
  const changed = steps.length > 0 && !steps.some((s) => s.query.trim() === query.trim())

  return (
    <div className="improve">
      {!steps.length && !busy && <div className="row"><button type="button" onClick={() => void look([], MOST + 1)}>Test and improve this search</button><span className="muted">Counts the papers, and changes the words step by step if there are too few or too many.</span></div>}
      {cloud && !busy && <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />Let {project.ai.name}, an outside service, help. It gets your question and the searches. Without it, Murph uses simple rules.</label>}
      {steps.length > 0 && (
        <ol className="rounds">
          {steps.map((s, i) => (
            <li key={s.query}>
              <p><strong>{s.count.toLocaleString()} {s.count === 1 ? 'paper' : 'papers'}</strong> <span className="verdict" data-verdict={s.size === 'fine' ? 'include' : 'uncertain'}>{SIZE[s.size]}</span>
                {s.known > 0 && <span className={s.missed ? 'warn' : 'muted'}> {s.missed ? `Misses ${s.missed} of the ${s.known} papers you know` : `Finds all ${s.known} papers you know`}</span>}</p>
              <p className="muted">{i === 0 ? 'Your search, as it is now.' : `${s.by === 'ai' ? 'Changed by the AI' : 'Changed by a rule'}: ${s.why}`}</p>
              <details open={i === steps.length - 1 && i > 0}><summary>Search</summary><code>{s.query}</code></details>
              {i > 0 && (s.query.trim() === query.trim() ? <p className="muted">This is the search above.</p> : <button type="button" disabled={busy} onClick={() => onUse(s.query)}>Use this search</button>)}
            </li>
          ))}
        </ol>
      )}
      {busy && <div className="row"><span className="muted" role="status">{steps.length ? 'Trying a change…' : `Counting in ${SOURCES[source]}…`}</span><button type="button" onClick={stop}>Stop</button></div>}
      {steps.length > 0 && !busy && (
        <div className="row">
          {steps.length <= MOST && !said && <button type="button" onClick={() => void look(steps, steps.length + 1)}>Try another change</button>}
          <button type="button" className="link" onClick={() => { setSteps([]); setSaid(''); setError('') }}>{changed ? 'Start again with the search above' : 'Close'}</button>
        </div>
      )}
      {steps.length > 1 && !busy && <p className="muted">A good size does not mean a good search. Read the words before you use it: a change can lose papers. Nothing was saved yet.</p>}
      {said && <p className="muted" role="status">{said}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
