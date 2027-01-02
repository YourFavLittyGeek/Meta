import { useEffect, useState } from 'react'
import { api, message, type Level, type Weight } from './api'

export const LEVEL: Record<Level, string> = { must: 'Must', important: 'Important', nice: 'Nice to have' }

/** How much each criterion counts for what Murph suggests. Saved at once. */
export function Weights({ pid, when }: { pid: string; when: unknown }) {
  const [list, setList] = useState<Weight[]>([])
  const [error, setError] = useState('')
  useEffect(() => void api.weights(pid).then(setList, (e) => setError(message(e))), [pid, when])
  if (!list.length && !error) return null
  const set = (key: string, level: Level) => api.setWeight(pid, key, level).then((l) => { setList(l); setError('') }, (e) => setError(message(e)))
  return (
    <section className="sheet weights" aria-label="How much each criterion counts">
      <h3>How much each criterion counts</h3>
      <p className="muted">Murph uses this for its suggestions. You still decide on every paper.</p>
      <ul>
        {list.map((w) => (
          <li key={w.key}>
            <span><strong>{w.kind === 'part' ? w.name : w.kind === 'include' ? 'Include' : 'Exclude'}</strong> {w.text}</span>
            <div className="seg" role="group" aria-label={`${w.name}: ${w.text}`}>
              {(Object.keys(LEVEL) as Level[]).map((l) => <button type="button" key={l} aria-pressed={w.level === l} onClick={() => w.level !== l && void set(w.key, l)}>{LEVEL[l]}</button>)}
            </div>
          </li>
        ))}
      </ul>
      <details>
        <summary>What do these mean?</summary>
        <p><strong>Must</strong>: if the paper clearly goes against it and Murph's own opinion agrees, Murph suggests Exclude. If the paper doesn't mention it, Murph asks you to look.</p>
        <p><strong>Important</strong>: if the paper clearly goes against it, Murph asks you to look. It never excludes a paper for this alone.</p>
        <p><strong>Nice to have</strong>: it is shown, but changes nothing.</p>
        <p>There are no points to add up, because a study of children must not come in just because everything else fits.</p>
      </details>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
