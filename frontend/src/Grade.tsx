import { useEffect, useState } from 'react'
import { MEASURES } from './Analysis'
import { api, message, type GradeData, type SummaryRow } from './api'
import { SaveFiles } from './Picture'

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
        {!data.saved && (
          <div className="sheet">
            <p>Murph can fill in what the numbers show, by fixed rules. Whether the studies fit your question is for you to say, and you can change everything.</p>
            <div className="row"><button type="button" onClick={() => {
              setStart(data.draft.start || start)
              setRatings(Object.fromEntries(data.down.map((d) => [d.id, data.draft.ratings[d.id] ?? ratings[d.id]])))
            }}>Fill in what the numbers show</button></div>
          </div>
        )}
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

/** The risk without the intervention. The studies give one; another one needs a source. */
function Baseline({ pid, row, reviewerId, onSaved }: { pid: string; row: SummaryRow; reviewerId: string; onSaved: (rows: SummaryRow[]) => void }) {
  const [per, setPer] = useState(row.absolute!.chosen ? String(row.absolute!.per) : '')
  const [source, setSource] = useState('')
  const [error, setError] = useState('')
  const save = (body: object) => {
    setError('')
    api.baseline(pid, row.id, { ...body, reviewer_id: reviewerId }).then(onSaved, (e) => setError(message(e)))
  }
  return (
    <details className="convert">
      <summary>{row.absolute!.words ? 'Use another baseline risk' : 'Give the baseline risk'}</summary>
      <form onSubmit={(e) => { e.preventDefault(); save({ per, source }) }}>
        <label>People in 1,000 with this outcome, without the intervention<input inputMode="decimal" autoComplete="off" value={per} onChange={(e) => setPer(e.target.value)} /></label>
        <label>Where it comes from<input value={source} placeholder="A registry, a large cohort, a guideline" onChange={(e) => setSource(e.target.value)} /></label>
        {!reviewerId && <p className="muted">Enter your name in the panel first, so the choice is recorded under it.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row">
          <button className="primary" disabled={!reviewerId || !per.trim() || !source.trim()}>Save</button>
          {row.absolute!.chosen && <button type="button" disabled={!reviewerId} onClick={() => save({ per: null })}>Back to the risk in the studies</button>}
        </div>
      </form>
    </details>
  )
}

export function Summary({ pid, reviewerId }: { pid: string; reviewerId: string }) {
  const [rows, setRows] = useState<SummaryRow[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.summary(pid).then(setRows, (e) => setError(message(e)))
  }, [pid])
  const risks = rows?.some((r) => r.absolute)
  return (
    <article className="result">
      <h2>Summary of findings</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {rows?.length === 0 && <p>Nothing here yet. Open a saved analysis and rate its certainty.</p>}
      {rows && rows.length > 0 && (
        <>
          <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
            <thead><tr><th>Outcome</th><th>Studies</th><th>People</th><th>Result</th>{risks && <th>For 1,000 people</th>}<th>Certainty</th><th>Reasons</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td><a href={`#/p/${pid}/analysis/${r.id}`}>{r.outcome}</a>{r.outdated.length > 0 && <p className="warn">Out of date. {r.outdated.join(' ')} Run it again.</p>}</td><td>{r.studies}</td><td>{r.people?.toLocaleString() ?? 'Not recorded'}</td>
                  <td>{MEASURES[r.measure]} {r.result}</td>
                  {risks && (
                    <td>
                      {!r.absolute ? 'Does not apply' : (
                        <>
                          {r.absolute.words && <p>Without the intervention: {r.absolute.words.without}<br />With it: {r.absolute.words.with_it}<br /><b>{r.absolute.words.difference}</b>{r.absolute.words.nnt && <><br />Number needed to treat: {r.absolute.words.nnt}</>}</p>}
                          <p className="muted">{r.absolute.source}</p>
                          <Baseline key={`${r.absolute.per} ${r.absolute.chosen}`} pid={pid} row={r} reviewerId={reviewerId} onSaved={setRows} />
                        </>
                      )}
                    </td>
                  )}
                  <td>{r.certainty}</td><td>{r.reasons.map((x) => <p key={x}>{x}</p>)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
          <div className="row save-row"><SaveFiles what="the summary of findings" files={[{ label: 'Word', url: api.summaryDocument(pid), file: 'summary-of-findings.docx', about: 'The table for your paper' }, { label: 'Excel', url: api.summaryFile(pid), file: 'summary-of-findings.xlsx', about: 'Every number in the table' }]} /></div>
        </>
      )}
    </article>
  )
}
