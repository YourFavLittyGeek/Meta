import { useEffect, useState } from 'react'
import { MEASURES } from './Analysis'
import { api, message, type GradeData, type SummaryRow } from './api'

type Ratings = Record<string, { levels: number | null; reason: string }>

const DOWN = [[0, 'No concern'], [-1, 'Serious: lower by 1'], [-2, 'Very serious: lower by 2']] as const

/** Certainty of the evidence for one result. The facts shown come from the analysis; every rating is the reviewer's. */
export function Grade({ pid, id, data, reviewerId, onSaved }: { pid: string; id: string; data: GradeData; reviewerId: string; onSaved: (d: GradeData) => void }) {
  const [start, setStart] = useState(data.saved?.start ?? '')
  const [ratings, setRatings] = useState<Ratings>(() => data.saved?.ratings ?? Object.fromEntries(data.down.map((d) => [d.id, { levels: null, reason: '' }])))
  const [error, setError] = useState('')
  const set = (key: string, change: Partial<Ratings[string]>) => setRatings({ ...ratings, [key]: { ...(ratings[key] ?? { levels: 0, reason: '' }), ...change } })
  const ready = start && data.down.every((d) => ratings[d.id]?.levels !== null)
  return (
    <details open={!!data.saved}>
      <summary>Certainty of the evidence (GRADE){data.saved && `: ${data.saved.certainty}`}</summary>
      <form
        className="grade"
        onSubmit={(e) => {
          e.preventDefault()
          setError('')
          const sent = start === 'high' ? Object.fromEntries(data.down.map((d) => [d.id, ratings[d.id]])) : ratings
          api.grade(pid, id, { start, ratings: sent, reviewer_id: reviewerId }).then(onSaved, (x) => setError(message(x)))
        }}
      >
        <label>Start from
          <select value={start} onChange={(e) => setStart(e.target.value)}>
            <option value="" disabled>Choose</option>
            <option value="high">High{data.comparative ? ' (randomised trials)' : ''}</option>
            <option value="low">Low{data.comparative ? ' (observational studies)' : ''}</option>
          </select>
        </label>
        {data.down.map((d) => (
          <Part key={d.id} name={d.name} hint={d.hint} value={ratings[d.id]} options={DOWN} onChange={(c) => set(d.id, c)} />
        ))}
        {start === 'low' && data.up.map((u) => (
          <Part
            key={u.id} name={u.name} value={ratings[u.id] ?? { levels: 0, reason: '' }} onChange={(c) => set(u.id, c)}
            options={u.most === 2 ? [[0, 'No'], [1, 'Raise by 1'], [2, 'Raise by 2']] : [[0, 'No'], [1, 'Raise by 1']]}
          />
        ))}
        {!reviewerId && <p className="muted">Enter your name in the panel first, so the rating is recorded under it.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row">
          <button className="primary" disabled={!ready || !reviewerId}>Save the rating</button>
          {data.saved && <a href={`#/p/${pid}/analysis/summary`}>Summary of findings</a>}
        </div>
      </form>
    </details>
  )
}

interface PartProps {
  name: string
  hint?: string
  value: { levels: number | null; reason: string }
  options: readonly (readonly [number, string])[]
  onChange: (change: Partial<Ratings[string]>) => void
}

function Part({ name, hint, value, options, onChange }: PartProps) {
  return (
    <div className="part">
      <label>{name}
        <select value={value.levels ?? ''} onChange={(e) => onChange({ levels: Number(e.target.value) })}>
          <option value="" disabled>Choose</option>
          {options.map(([n, text]) => <option key={n} value={n}>{text}</option>)}
        </select>
      </label>
      {hint && <p className="muted">{hint}</p>}
      {!!value.levels && <label>Reason<input value={value.reason} onChange={(e) => onChange({ reason: e.target.value })} /></label>}
    </div>
  )
}

export function Summary({ pid }: { pid: string }) {
  const [rows, setRows] = useState<SummaryRow[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.summary(pid).then(setRows, (e) => setError(message(e)))
  }, [pid])
  return (
    <article className="result">
      <h2>Summary of findings</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {rows?.length === 0 && <p>Nothing here yet. Open a saved analysis and rate its certainty.</p>}
      {rows && rows.length > 0 && (
        <>
          <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
            <thead><tr><th>Outcome</th><th>Studies</th><th>People</th><th>Result</th><th>Certainty</th><th>Reasons</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td><a href={`#/p/${pid}/analysis/${r.id}`}>{r.outcome}</a>{r.outdated.length > 0 && <p className="warn">Out of date. {r.outdated.join(' ')} Run it again.</p>}</td><td>{r.studies}</td><td>{r.people?.toLocaleString() ?? 'Not recorded'}</td>
                  <td>{MEASURES[r.measure]} {r.result}</td><td>{r.certainty}</td><td>{r.reasons.map((x) => <p key={x}>{x}</p>)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
          <div><a className="button" href={api.summaryFile(pid)} download="summary-of-findings.xlsx">Save as Excel</a></div>
        </>
      )}
    </article>
  )
}
