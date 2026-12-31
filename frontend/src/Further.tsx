import { useEffect, useState } from 'react'
import { pText } from './Analysis'
import { api, message, type BayesData, type FragilityData, type FurtherData, type GoshData, type RveData, type TsaData } from './api'
import { Picture, RCode, SaveFiles } from './Picture'
import { Controls, Pills, Stepper, Verdict } from './Controls'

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
  const [rrr, setRrr] = useState<number | null>(20)
  const [difference, setDifference] = useState<number | null>(null)
  const [sd, setSd] = useState<number | null>(null)
  const [alpha, setAlpha] = useState<'0.05' | '0.01'>('0.05')
  const [power, setPower] = useState<'0.8' | '0.9'>('0.8')
  const [data, setData] = useState<TsaData | null>(null)
  const [error, setError] = useState('')
  const means = data?.kind === 'means'
  const query = new URLSearchParams(means ? { ...(difference !== null && { difference: String(difference) }), ...(sd !== null && { sd: String(sd) }), alpha, power } : { rrr: String(rrr ?? 20), alpha, power }).toString()
  // Every change counts at once: no button to press
  useEffect(() => void api.tsa(pid, id, query).then((d) => { setData(d); setError('') }, (e) => setError(message(e))), [pid, id, query])
  const file = (name: string) => api.resultFile(pid, id, `${name}?${query}`)
  if (data?.kind === 'none') return null
  const tone = !data?.verdict ? 'muted' : data.crossed ? 'good' : data.reached ? 'info' : 'warn'
  return (
    <details>
      <summary>Trial sequential analysis: is there enough evidence yet?</summary>
      <Controls>
        {means ? (
          <>
            <Stepper label="Smallest difference that matters" value={difference} step={0.5} min={0.1} max={1000} onChange={setDifference} />
            <Stepper label="Standard deviation" value={sd} step={0.5} min={0.1} max={1000} onChange={setSd} />
          </>
        ) : <Stepper label="Relative risk reduction to find" value={rrr} step={5} min={5} max={90} unit="%" onChange={setRrr} />}
        <Pills label="Alpha" value={alpha} options={[['0.05', '5%'], ['0.01', '1%']]} onChange={setAlpha} />
        <Pills label="Power" value={power} options={[['0.8', '80%'], ['0.9', '90%']]} onChange={setPower} />
      </Controls>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.problem && <p className="muted">{data.problem}</p>}
      {data?.verdict && (
        <>
          <div className="verdict-lead" data-tone={tone}>{data.verdict}</div>
          <div className="verdicts-grid">
            <Verdict title="Required information size" tone="info" value={<>{data.required?.toLocaleString()} <small>people</small></>}>{data.assumed}.</Verdict>
            <Verdict title="People so far" tone={data.reached ? 'good' : 'warn'} verdict={data.reached ? 'Reached' : `${Math.round(100 * (data.people ?? 0) / (data.required || 1))}%`} value={<>{data.people?.toLocaleString()} <small>people</small></>} />
          </div>
          <Picture code={file('tsa.R')} url={file('tsa.svg')} name={`trial-sequential-${outcome}`} alt="Cumulative Z with the monitoring boundaries" />
          <p className="muted">Choose the effect before you look at the result: the effect you planned to find, or the one that matters to patients. The pooled effect itself makes the required size too small. Z is pooled by inverse variance (DerSimonian-Laird for random effects), as in the TSA software, so it can differ a little from the result above. Studies left out of the analysis add no people, and a cluster trial counts all its people, not its effective size. Boundaries for stopping for futility are not drawn.</p>
        </>
      )}
    </details>
  )
}

/** Bayesian random effects with a half-normal prior for τ, as the R package bayesmeta. */
function Bayesian({ pid, id, outcome }: { pid: string; id: string; outcome: string }) {
  const [scale, setScale] = useState<number | null>(null)
  const [data, setData] = useState<BayesData | null>(null)
  const [error, setError] = useState('')
  const query = scale === null ? '' : new URLSearchParams({ scale: String(scale) }).toString()
  useEffect(() => void api.bayes(pid, id, query).then((d) => { setData(d); setError('') }, (e) => setError(message(e))), [pid, id, query])
  const file = (name: string) => api.resultFile(pid, id, `${name}?${query}`)
  const chance = data?.below != null ? Math.round(data.below * 1000) / 10 : null
  const shownScale = scale ?? data?.scale ?? null
  const presets: [string, string][] = data?.suggested ? [['0.25', '0.25'], ['0.5', '0.5'], ['1', '1']] : []
  return (
    <details>
      <summary>Bayesian random effects</summary>
      <Controls>
        {presets.length > 0 && <Pills label="Prior for τ (half-normal scale)" value={String(shownScale ?? '') as string} options={presets} onChange={(v) => setScale(Number(v))} />}
        <Stepper label={presets.length ? 'Or your own scale' : 'Prior for τ (half-normal scale)'} value={shownScale} step={0.05} min={0.01} max={100} onChange={setScale} />
      </Controls>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.problem && <p className="muted">{data.problem}</p>}
      {data?.pooled && (
        <>
          <div className="verdicts-grid">
            <Verdict title="Pooled effect" tone="info" verdict="95% credible interval" value={data.pooled}>Median of the posterior. {data.frequentist_name}: {data.frequentist}.</Verdict>
            {chance !== null && <Verdict title={`Chance it is below ${data.null}`} tone={chance >= 95 || chance <= 5 ? 'good' : 'warn'} verdict="posterior" value={`${chance > 99.9 ? '> 99.9' : chance < 0.1 ? '< 0.1' : chance}%`}>For the pooled effect.</Verdict>}
            <Verdict title="True effect in a new study" tone="muted" value={data.predicted}>95% credible interval.</Verdict>
            <Verdict title="τ, the spread between studies" tone="muted" value={data.tau}>Median and 95% credible interval.</Verdict>
          </div>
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
          <div className="verdicts-grid">
            <Verdict title="Pooled, robust 95% CI" tone={data.few ? 'warn' : (data.p ?? 1) < 0.05 ? 'good' : 'info'} verdict={pText(data.p ?? 1)} value={data.result}>{data.df?.toFixed(1)} degrees of freedom. {data.effects} effects from {data.clusters} papers.</Verdict>
          </div>
          {data.few && <p className="warn">Fewer than 4 degrees of freedom: with so few papers this test is not to be trusted.</p>}
          <p className="muted">{data.effects === data.clusters ? 'Each paper gives one effect here, so this only guards against weights of the model that are not quite right.' : 'The standard error holds even if effects from one paper depend on each other, such as comparisons with a shared control group, or if the weights of the model are not quite right.'}{data.inverse_variance ? ' Pooled by inverse variance, so the estimate can differ a little from the Mantel-Haenszel or Peto result.' : ''} CR2 correction and Satterthwaite degrees of freedom, as metafor&apos;s robust() with clubSandwich.</p>
          <div className="row save-row"><RCode url={api.resultFile(pid, id, 'rve.R')} name={`robust-variance-${outcome}`} round /></div>
        </>
      )}
    </details>
  )
}

/** How few people with the other outcome would change the conclusion. Worked out only when it is opened, as it takes some seconds. */
function Fragile({ pid, id }: { pid: string; id: string }) {
  const [data, setData] = useState<FragilityData | null>(null)
  const [asked, setAsked] = useState(false)
  useEffect(() => { if (asked) void api.fragility(pid, id).then(setData, (e) => setData({ problem: message(e) })) }, [pid, id, asked])
  return (
    <details onToggle={(e) => { if ((e.target as HTMLDetailsElement).open) setAsked(true) }}>
      <summary>Fragility index: how many people decide it?</summary>
      {!data ? <p className="muted">{asked ? 'Working it out…' : ''}</p> : data.problem ? <p className="muted">{data.problem}</p> : (
        <>
          <div className="verdicts-grid">
            <Verdict title="Fragility index" tone={data.index !== null && data.index !== undefined && data.index <= 3 ? 'warn' : 'info'} value={data.index ?? `more than ${data.changes?.length ?? 0}`}>{data.verdict}</Verdict>
            {data.quotient != null && <Verdict title="Fragility quotient" tone="info" value={`${(data.quotient * 100).toFixed(2)}%`}>Of the {data.people?.toLocaleString()} people in these studies.</Verdict>}
          </div>
          {!!data.changes?.length && (
            <div className="table" tabIndex={0} role="region" aria-label="The changes, one by one"><table>
              <thead><tr><th>Step</th><th>Study</th><th>Group</th><th>Events after</th></tr></thead>
              <tbody>{data.changes.slice(0, 30).map((c, i) => <tr key={i}><td>{i + 1}</td><td>{c.study}</td><td>{c.group}</td><td>{c.events}</td></tr>)}</tbody>
            </table></div>
          )}
          <p className="muted">One person at a time gets the other outcome, in the group and study that moves the p value most, with the same model as the analysis (Atal 2019). A small number means a few people decide the result. It says nothing about bias.</p>
        </>
      )}
    </details>
  )
}

/** GOSH plot: the estimate and I² of every subset of the studies. */
function Gosh({ pid, id, outcome }: { pid: string; id: string; outcome: string }) {
  const [data, setData] = useState<GoshData | null>(null)
  const [mark, setMark] = useState<number | null>(null)
  useEffect(() => void api.gosh(pid, id).then(setData, (e) => setData({ problem: message(e), studies: [] })), [pid, id])
  if (!data) return null
  const file = (name: string) => api.resultFile(pid, id, mark !== null ? `${name}?mark=${mark}` : name)
  return (
    <details>
      <summary>GOSH plot: every subset of the studies</summary>
      {data.problem ? <p className="muted">{data.problem}</p> : (
        <>
          <label className="inline-field"><span>Show in orange the subsets with</span>
            <select data-sheet value={mark ?? ''} onChange={(e) => setMark(e.target.value === '' ? null : Number(e.target.value))}>
              <option value="">No study</option>
              {data.studies.map((name, i) => <option key={i} value={i}>{name}</option>)}
            </select>
          </label>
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
      {part('robust') && <Fragile pid={pid} id={id} />}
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
                <thead><tr><th>Covariate</th><th>{r.scale}</th><th>p</th>{r.permutation && <th>p, shuffled</th>}</tr></thead>
                <tbody>{r.rows.map((x) => <tr key={x.name}><td>{x.name}</td><td>{x.estimate}</td><td>{pText(x.p)}</td>{r.permutation && <td>{x.p_shuffled != null ? pText(x.p_shuffled) : ''}</td>}</tr>)}</tbody>
              </table></div>
              <p className="muted">For a number, this is the change for each unit more.</p>
              <p>{r.studies} studies. All covariates together: {pText(r.p)}. {r.r2 !== null && `They explain ${r.r2.toFixed(0)}% of the variance between studies. `}Remaining τ² {r.tau2.toFixed(3)}, {pText(r.q_p)} (Q test).</p>
              {r.permutation && <p className="muted">Permutation test: {pText(r.permutation.p)} for all covariates together, from {r.permutation.exact ? `every one of the ${r.permutation.shuffles.toLocaleString()} orders of the studies` : `${r.permutation.shuffles.toLocaleString()} shuffles of the studies`}. It guards against chance findings when the studies are few (Higgins and Thompson 2004).</p>}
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
      {!!something && <div className="row save-row"><SaveFiles what="these results" files={[{ label: 'Excel', url: file('further.xlsx') }]} /></div>}
    </>
  )
}
