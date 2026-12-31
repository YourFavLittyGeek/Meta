import { useCallback, useEffect, useState } from 'react'
import { api, message, type AccuracyResult } from './api'
import { dataFiles, Picture, RCode } from './Picture'

/** One saved run of the bivariate model. */
export function Accuracy({ pid, id }: { pid: string; id: string }) {
  const [r, setResult] = useState<AccuracyResult | null>(null)
  const [error, setError] = useState('')
  const [share, setShare] = useState('')
  const load = useCallback((prevalence = '') => api.accuracy(pid, id, prevalence).then((d) => { setResult(d); setError('') }, (e) => setError(message(e))), [pid, id])
  useEffect(() => void load(), [load])
  if (!r) return error ? <p className="error" role="alert">{error}</p> : null
  const file = (name: string) => api.accuracyFile(pid, id, name)
  const p = r.per_thousand
  return (
    <article className="result">
      <div>
      <h2>{r.outcome}</h2>
      <p className="muted">Accuracy of a test, {r.studies} studies, bivariate random-effects model. {r.people[0].toLocaleString()} people with the disease and {r.people[1].toLocaleString()} without it</p>
      </div>
      {r.outdated.length > 0 && <p className="warn">Out of date. {r.outdated.join(' ')} Run it again.</p>}
      <section className="sheet main-result">
        <dl>
          <div><dt>Sensitivity</dt><dd>{r.sensitivity}</dd></div>
          <div><dt>Specificity</dt><dd>{r.specificity}</dd></div>
          <div><dt>Likelihood ratio, positive result</dt><dd>{r.positive_ratio}</dd></div>
          <div><dt>Likelihood ratio, negative result</dt><dd>{r.negative_ratio}</dd></div>
          <div><dt>Diagnostic odds ratio</dt><dd>{r.odds_ratio}</dd></div>
          <div><dt>Deeks' test for missing small studies</dt><dd>{r.deeks?.p != null ? `${r.deeks.p < 0.1 ? 'Asymmetry' : 'No asymmetry'}, ${r.deeks.p < 0.001 ? 'p < 0.001' : `p = ${r.deeks.p.toFixed(3)}`}. Below 0.10 counts as a sign.` : r.deeks?.note ?? 'Not shown.'}</dd></div>
          <div><dt>Differences between studies</dt><dd>Standard deviation {r.sd[0].toFixed(2)} for sensitivity and {r.sd[1].toFixed(2)} for specificity, on the logit scale{r.correlation !== null && `. Correlation ${r.correlation.toFixed(2)}`}</dd></div>
        </dl>
      </section>
      <p className="warn">No biostatistician has reviewed this method in Murph yet. Ask one before you publish.</p>
      {[...r.excluded.map((x) => `Left out: ${x.label}. ${x.reason}`), ...r.warnings].map((w) => <p key={w} className="warn">{w}</p>)}
      <Picture url={file('sroc.svg')} name={`sroc-${r.outcome}`} alt={`Summary ROC plot. Sensitivity ${r.sensitivity}, specificity ${r.specificity}`} data={dataFiles(file, 'accuracy')} />
      <Picture url={file('forest.svg')} name={`forest-${r.outcome}`} alt="Forest plot of sensitivity and specificity" />
      <section className="sheet">
        <h3>What this means for 1,000 people</h3>
        <form className="row" onSubmit={(e) => { e.preventDefault(); void load(share) }}>
          <label>How many of 100 people like these have the disease?<input inputMode="decimal" value={share} onChange={(e) => setShare(e.target.value)} /></label>
          <button disabled={!share.trim()}>Show</button>
        </form>
        {error && <p className="error" role="alert">{error}</p>}
        {p && (
          <div className="table" tabIndex={0} role="region" aria-label="Results for 1,000 people"><table>
            <thead><tr><th></th><th>With the disease</th><th>Without it</th></tr></thead>
            <tbody>
              <tr><td>Positive test</td><td>{p.true_positive} found</td><td>{p.false_positive} wrongly alarmed</td></tr>
              <tr><td>Negative test</td><td>{p.false_negative} missed</td><td>{p.true_negative} rightly cleared</td></tr>
            </tbody>
          </table></div>
        )}
      </section>
      <div className="row">
        <RCode url={file('accuracy.R')} name={`the accuracy of ${r.outcome}`} label="Show R code" round />
        <a href={`#/p/${pid}/files`}>All files of this project</a>
      </div>
    </article>
  )
}
