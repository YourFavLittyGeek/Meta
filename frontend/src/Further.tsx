import { useEffect, useState } from 'react'
import { pText } from './Analysis'
import { api, message, type FurtherData } from './api'
import { Picture } from './Picture'

function Sheet({ title, heads, rows, problem, children }: { title: string; heads: string[]; rows: (string | number)[][]; problem: string; children?: React.ReactNode }) {
  return (
    <details>
      <summary>{title}</summary>
      {problem && <p className="muted">{problem}</p>}
      {rows.length > 0 && (
        <div className="table" tabIndex={0} role="region" aria-label={title}><table>
          <thead><tr>{heads.map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, n) => <td key={n}>{c}</td>)}</tr>)}</tbody>
        </table></div>
      )}
      {children}
    </details>
  )
}

/** The advanced methods that are turned on in Settings. */
export function Further({ pid, id, outcome, only }: { pid: string; id: string; outcome: string; only?: 'agree' | 'robust' | 'small' }) {
  const [data, setData] = useState<FurtherData | null>(null)
  const [error, setError] = useState('')
  const [picked, setPicked] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  useEffect(() => void api.further(pid, id).then(setData, (e) => setError(message(e))), [pid, id])
  if (!data) return error ? <p className="error" role="alert">{error}</p> : null
  // On the result page each tab shows its own part: agreement, robustness or small studies
  const part = (p: 'agree' | 'robust' | 'small') => !only || only === p
  const tests = part('small') ? data.small_study : null, influence = part('agree') ? data.influence : null
  const cumulative = part('robust') ? data.cumulative : null, regression = part('agree') ? data.regression : null
  const plots = part('agree') ? data.plots : []
  const file = (name: string) => api.resultFile(pid, id, name)
  const run = () => {
    setBusy(true)
    setError('')
    api.regression(pid, id, picked).then((d) => { setData(d); setPicked([]) }, (e) => setError(message(e))).finally(() => setBusy(false))
  }
  const marked = influence?.rows.filter((r) => r.marked).map((r) => r.label) ?? []
  const something = tests?.rows.length || influence?.rows.length || cumulative?.rows.length || regression?.saved.length
  return (
    <>
      {tests && (
        <Sheet title="More tests for small-study effects" heads={['Test', 'p']} rows={tests.rows.map((t) => [t.name, pText(t.p)])} problem={tests.problem}>
          <Picture code={file('contour.R')} url={file('contour.svg')} name={`contour-funnel-${outcome}`} alt="Funnel plot with areas of significance" />
          <p className="muted">If studies seem to be missing in the white area only, unpublished studies are a likely reason. If they are missing elsewhere, look for other reasons.</p>
        </Sheet>
      )}
      {influence && (
        <Sheet
          title="Influence of single studies" problem={influence.problem} heads={['Study', 'Distance from the others', 'DFFITS', "Cook's distance", 'τ² without it', 'Weight']}
          rows={influence.rows.map((r) => [r.marked ? `${r.label} (stands out)` : r.label, r.residual.toFixed(2), r.dffits.toFixed(2), r.cook.toFixed(2), r.tau2_without.toFixed(3), `${r.weight.toFixed(1)}%`])}
        >
          {influence.rows.length > 0 && <Picture code={file('influence.R')} url={file('influence.svg')} name={`influence-${outcome}`} alt="Cook's distance of each study" />}
          {influence.rows.length > 0 && <p>{marked.length ? `Check ${marked.join(', ')} for mistakes, and for people or methods that differ. Do not leave a study out only because it stands out.` : 'No study stands out.'}</p>}
        </Sheet>
      )}
      {cumulative && (
        <Sheet title="Cumulative result, by year" problem={cumulative.problem} heads={['Year', 'Study added', 'Studies', 'Result (95% CI)']} rows={cumulative.rows.map((r) => [r.year, r.label, r.studies, r.result])}>
          {cumulative.rows.length > 0 && <Picture code={file('cumulative.R')} url={file('cumulative.svg')} name={`cumulative-${outcome}`} alt="The pooled result after each year of publication" />}
        </Sheet>
      )}
      {regression && (
        <details open={regression.saved.length > 0}>
          <summary>Meta-regression</summary>
          {regression.offered.length === 0 ? <p className="muted">There is nothing to use yet. It needs a confirmed value, such as the mean age, that differs between at least 3 studies.</p> : (
            <form className="grade" onSubmit={(e) => { e.preventDefault(); run() }}>
              <fieldset>
                <legend>What may explain why the results differ?</legend>
                {regression.offered.map((o) => <label key={o.id} className="confirm"><input type="checkbox" checked={picked.includes(o.id)} disabled={!picked.includes(o.id) && picked.length === 3} onChange={(e) => setPicked(e.target.checked ? [...picked, o.id] : picked.filter((x) => x !== o.id))} />{o.name}, {o.studies} studies</label>)}
              </fieldset>
              <p className="muted">Choose few, and only those you planned. All studies are compared as whole groups, so a link found here may not hold for single people.</p>
              <div><button className="primary" disabled={busy || !picked.length}>{busy ? 'Calculating…' : 'Calculate and save'}</button></div>
            </form>
          )}
          {error && <p className="error" role="alert">{error}</p>}
          {regression.saved.map((r) => (
            <section key={r.id}>
              <h3>{r.names.join(' and ')}</h3>
              {r.outdated && <p className="warn">Out of date: a value of these covariates changed. Calculate it again.</p>}
              <div className="table" tabIndex={0} role="region" aria-label={`Meta-regression: ${r.names.join(', ')}`}><table>
                <thead><tr><th>Covariate</th><th>{r.scale}</th><th>p</th></tr></thead>
                <tbody>{r.rows.map((x) => <tr key={x.name}><td>{x.name}</td><td>{x.estimate}</td><td>{pText(x.p)}</td></tr>)}</tbody>
              </table></div>
              <p className="muted">For a number, this is the change for each unit more.</p>
              <p>{r.studies} studies. All covariates together: {pText(r.p)}. {r.r2 !== null && `They explain ${r.r2.toFixed(0)}% of the variance between studies. `}Remaining τ² {r.tau2.toFixed(3)}, {pText(r.q_p)} (Q test).</p>
              {r.warnings.map((w) => <p key={w} className="warn">{w}</p>)}
              {r.bubble && <Picture url={file(`regression/${r.id}/bubble.svg`)} name={`meta-regression-${outcome}`} alt={`Meta-regression on ${r.names[0]}`} />}
            </section>
          ))}
        </details>
      )}
      {plots.map((p) => (
        <details key={p.id}><summary>{p.name}</summary>
          <Picture code={file(`${p.id}.R`)} url={file(`${p.id}.svg`)} name={`${p.id}-${outcome}`} alt={p.name} />
          <p className="muted">{p.about}</p>
        </details>
      ))}
      {!!something && <div><a className="button" href={file('further.xlsx')} download>Save these as Excel</a></div>}
    </>
  )
}
