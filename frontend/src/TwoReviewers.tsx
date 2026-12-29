import { useEffect, useState } from 'react'
import { api, message, type Double, type Project } from './api'

/** A project where two people decide without seeing each other's choice. The list of who has decided comes from the server, the choices do not. */
export function TwoReviewers({ project, reload }: { project: Project; reload: () => Promise<unknown> }) {
  const [data, setData] = useState<Double | null>(null)
  const [names, setNames] = useState<[string, string]>([project.reviewers[0]?.name ?? '', project.reviewers[1]?.name ?? ''])
  const [bias, setBias] = useState(true)
  const [values, setValues] = useState(true)
  const [asking, setAsking] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => void api.double(project.id).then(setData, () => undefined), [project])
  const change = (on: boolean) => send({ on, names, bias, values })
  const send = (body: Parameters<typeof api.changeDouble>[1]) => api.changeDouble(project.id, body).then(async (d) => { setData(d); setAsking(false); setError(''); await reload() }, (e) => setError(message(e)))
  if (!data) return null
  return (
    <details className="fold" open={!!data.reviewers}>
      <summary>{data.reviewers ? 'Two reviewers' : 'Screen with two reviewers'}</summary>
      {!data.reviewers ? (
        <form className="two" onSubmit={(e) => { e.preventDefault(); void change(true) }}>
          <p className="muted">Both judge every paper. Neither sees the other's decision before both have decided, and DALIL calculates how far you agree.</p>
          {([0, 1] as const).map((i) => <label key={i} className="small-label">{i ? 'Second reviewer' : 'First reviewer'}<input value={names[i]} maxLength={100} onChange={(e) => setNames(i ? [names[0], e.target.value] : [e.target.value, names[1]])} /></label>)}
          <label className="confirm"><input type="checkbox" checked={bias} onChange={(e) => setBias(e.target.checked)} /> Both also judge the risk of bias</label>
          <label className="confirm"><input type="checkbox" checked={values} onChange={(e) => setValues(e.target.checked)} /> Both also read the values out of the papers. DALIL then suggests none</label>
          {data.decided > 0 && <p className="warn">{data.decided === 1 ? '1 paper was' : `${data.decided} papers were`} already decided by one person. {data.decided === 1 ? 'It stays' : 'They stay'} as decided and {data.decided === 1 ? 'does' : 'do'} not count for the agreement.</p>}
          <div><button disabled={!names[0].trim() || !names[1].trim()}>Use two reviewers</button></div>
        </form>
      ) : (
        <div className="two">
          {data.stages.filter((s) => s.total > 0).map((s) => (
            <div key={s.stage}>
              <h3>{s.name}</h3>
              <ul className="plain">{data.reviewers!.map((r, i) => <li key={r.id}>{r.name}: {s.done[i]} of {s.total} {s.stage === 'bias' ? 'judged' : s.stage === 'values' ? 'entered' : 'decided'}</li>)}</ul>
              {s.both > 0 && <p>Same {s.stage === 'values' ? 'value' : 'decision'} on {s.same} of {s.both}. {s.stage === 'values' ? null : s.kappa === null ? 'Kappa is not defined, because both always gave the same single answer.' : <>Cohen's kappa {s.kappa.toFixed(2)} {s.low !== null && <span className="muted">(95% CI {s.low.toFixed(2)} to {s.high!.toFixed(2)})</span>}</>}</p>}
            </div>
          ))}
          {!data.values && <div><button className="link" onClick={() => void send({ add: 'values' })}>Both also read the values out of the papers from now on</button></div>}
          <p className="muted">There are no passwords, so choose only your own name. A backup file holds all decisions.</p>
          {asking ? <div className="row"><button onClick={() => void change(false)}>Yes, one person decides from now on</button><button onClick={() => setAsking(false)}>Cancel</button><p className="muted">Decisions that wait for the second reviewer then count, and both see them.</p></div>
            : <div><button className="link" onClick={() => setAsking(true)}>Go back to one reviewer</button></div>}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </details>
  )
}
