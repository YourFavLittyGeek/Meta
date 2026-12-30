import { useEffect, useState } from 'react'
import { pText } from './Analysis'
import { api, message, type BayesData, type FurtherData, type GoshData, type RveData, type TsaData } from './api'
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

/** Trial sequential analysis: whether the studies so far are enough, with boundaries for looking again and again. */
function Sequential({ pid, id, outcome }: { pid: string; id: string; outcome: string }) {
  const [rrr, setRrr] = useState('20')
  const [difference, setDifference] = useState('')
  const [sd, setSd] = useState('')
  const [alpha, setAlpha] = useState('0.05')
  const [power, setPower] = useState('0.8')
  const [query, setQuery] = useState('rrr=20&alpha=0.05&power=0.8')
  const [data, setData] = useState<TsaData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void api.tsa(pid, id, query).then((d) => { setData(d); setError('') }, (e) => setError(message(e))), [pid, id, query])
  const apply = () => setQuery(new URLSearchParams(data?.kind === 'means' ? { difference, sd, alpha, power } : { rrr, alpha, power }).toString())
  const file = (name: string) => api.resultFile(pid, id, `${name}?${query}`)
  if (data?.kind === 'none') return null
  return (
    <details>
      <summary>Trial sequential analysis: is there enough evidence yet?</summary>
      <form className="grade" onSubmit={(e) => { e.preventDefault(); apply() }}>
        <div className="row">
          {data?.kind === 'means' ? (
            <>
              <label>Smallest difference that matters<input inputMode="decimal" value={difference} onChange={(e) => setDifference(e.target.value)} /></label>
              <label>Standard deviation<input inputMode="decimal" value={sd} onChange={(e) => setSd(e.target.value)} /></label>
            </>
          ) : <label>Relative risk reduction to find, %<input inputMode="decimal" value={rrr} onChange={(e) => setRrr(e.target.value)} /></label>}
          <label>Alpha<select value={alpha} onChange={(e) => setAlpha(e.target.value)}><option value="0.05">5%</option><option value="0.01">1%</option></select></label>
          <label>Power<select value={power} onChange={(e) => setPower(e.target.value)}><option value="0.8">80%</option><option value="0.9">90%</option></select></label>
          <div><button className="primary">Calculate</button></div>
        </div>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.problem && <p className="muted">{data.problem}</p>}
      {data?.verdict && (
        <>
          <p><strong>{data.verdict}</strong></p>
          <p className="muted">Required information size {data.required?.toLocaleString()} people: {data.assumed}.</p>
          <Picture code={file('tsa.R')} url={file('tsa.svg')} name={`trial-sequential-${outcome}`} alt="Cumulative Z with the monitoring boundaries" />
          <p className="muted">Choose the effect before you look at the result: the effect you planned to find, or the one that matters to patients. The pooled effect itself makes the required size too small. Z is pooled by inverse variance (DerSimonian-Laird for random effects), as in the TSA software, so it can differ a little from the result above. Studies left out of the analysis add no people, and a cluster trial counts all its people, not its effective size. Boundaries for stopping for futility are not drawn.</p>
        </>
      )}
    </details>
  )
}

/** Bayesian random effects with a half-normal prior for τ, as the R package bayesmeta. */
function Bayesian({ pid, id, outcome }: { pid: string; id: string; outcome: string }) {
  const [scale, setScale] = useState('')
  const [query, setQuery] = useState('')
  const [data, setData] = useState<BayesData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void api.bayes(pid, id, query).then((d) => { setData(d); setError(''); if (!scale && d.scale) setScale(String(d.scale)) }, (e) => setError(message(e))), [pid, id, query]) // eslint-disable-line react-hooks/exhaustive-deps
  const file = (name: string) => api.resultFile(pid, id, `${name}?${query}`)
  const chance = data?.below != null ? Math.round(data.below * 1000) / 10 : null
  return (
    <details>
      <summary>Bayesian random effects</summary>
      <form className="grade" onSubmit={(e) => { e.preventDefault(); setQuery(new URLSearchParams({ scale }).toString()) }}>
        <div className="row">
          <label>Prior for τ: half-normal with scale<input inputMode="decimal" value={scale} placeholder={data?.suggested ? String(data.suggested) : 'in the units of the outcome'} onChange={(e) => setScale(e.target.value)} /></label>
          <div><button className="primary">Calculate</button></div>
        </div>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.problem && <p className="muted">{data.problem}</p>}
      {data?.pooled && (
        <>
          <div className="table" tabIndex={0} role="region" aria-label="Bayesian random effects"><table>
            <tbody>
              <tr><th>Pooled effect (median, 95% credible interval)</th><td>{data.pooled}</td></tr>
              <tr><th>{data.frequentist_name}</th><td>{data.frequentist}</td></tr>
              <tr><th>True effect in a new study (95% credible interval)</th><td>{data.predicted}</td></tr>
              <tr><th>τ, the spread between studies</th><td>{data.tau}</td></tr>
              {chance !== null && <tr><th>Probability that the pooled effect is below {data.null} (posterior)</th><td>{chance > 99.9 ? '> 99.9' : chance < 0.1 ? '< 0.1' : chance}%</td></tr>}
            </tbody>
          </table></div>
          <Picture code={file('bayes.R')} url={file('bayes.svg')} name={`bayesian-${outcome}`} alt="Posterior of the pooled effect and of τ" />
          <p className="muted">The pooled effect has a flat prior. For ratios, a scale of 0.5 on the log scale is weakly informative (Röver 2021), and Murph uses 0.5 for standardised mean differences too. With few studies the prior for τ matters: try 0.25 and 1 too, and report the one you planned.</p>
        </>
      )}
    </details>
  )
}

/** Cluster-robust variance: the effects of one paper as one cluster. */
function RobustVariance({ pid, id, outcome }: { pid: string; id: string; outcome: string }) {
  const [data, setData] = useState<RveData | null>(null)
  useEffect(() => void api.rve(pid, id).then(setData, (e) => setData({ problem: message(e) })), [pid, id])
  if (!data) return null
  return (
    <details>
      <summary>Robust variance estimation</summary>
      {data.problem ? <p className="muted">{data.problem}</p> : (
        <>
          <p>{data.result}, {pText(data.p ?? 1)}, with {data.df?.toFixed(1)} degrees of freedom. {data.effects} effects from {data.clusters} papers.</p>
          {data.few && <p className="warn">Fewer than 4 degrees of freedom: with so few papers this test is not to be trusted.</p>}
          <p className="muted">{data.effects === data.clusters ? 'Each paper gives one effect here, so this only guards against weights of the model that are not quite right.' : 'The standard error holds even if effects from one paper depend on each other, such as comparisons with a shared control group, or if the weights of the model are not quite right.'}{data.inverse_variance ? ' Pooled by inverse variance, so the estimate can differ a little from the Mantel-Haenszel or Peto result.' : ''} CR2 correction and Satterthwaite degrees of freedom, as metafor&apos;s robust() with clubSandwich.</p>
          <div className="row"><a className="button" href={api.resultFile(pid, id, 'rve.R')} download={`robust-variance-${outcome}.R`}>R code</a></div>
        </>
      )}
    </details>
  )
}

/** GOSH plot: the estimate and I² of every subset of the studies. */
function Gosh({ pid, id, outcome }: { pid: string; id: string; outcome: string }) {
  const [data, setData] = useState<GoshData | null>(null)
  const [mark, setMark] = useState('')
  useEffect(() => void api.gosh(pid, id).then(setData, (e) => setData({ problem: message(e), studies: [] })), [pid, id])
  if (!data) return null
  const file = (name: string) => api.resultFile(pid, id, mark ? `${name}?mark=${mark}` : name)
  return (
    <details>
      <summary>GOSH plot: every subset of the studies</summary>
      {data.problem ? <p className="muted">{data.problem}</p> : (
        <>
          <label>Show in orange the subsets with<select value={mark} onChange={(e) => setMark(e.target.value)}>
            <option value="">No study</option>
            {data.studies.map((s, i) => <option key={s + i} value={String(i)}>{s}</option>)}
          </select></label>
          <Picture code={api.resultFile(pid, id, 'gosh.R')} url={file('gosh.svg')} name={`gosh-${outcome}`} alt="Estimate and I² of subsets of the studies" />
          <p className="muted">{data.every ? 'Every subset of two studies or more' : 'About 20,000 subsets drawn at random'}, pooled by fixed effect. Separate clusters, or a cluster that moves when one study is marked, point to a study that pulls the result or the heterogeneity.</p>
        </>
      )}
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
      {part('robust') && <Sequential pid={pid} id={id} outcome={outcome} />}
      {part('robust') && <Bayesian pid={pid} id={id} outcome={outcome} />}
      {part('robust') && <RobustVariance pid={pid} id={id} outcome={outcome} />}
      {part('agree') && <Gosh pid={pid} id={id} outcome={outcome} />}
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
