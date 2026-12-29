import { useCallback, useEffect, useState } from 'react'
import { api, message, TYPES, type AnalysisData, type AnalysisCheck, type Dataset, type Result } from './api'
import { Accuracy } from './Accuracy'
import { Further } from './Further'
import { Grade, Summary } from './Grade'
import { ModelView, NewModel } from './Model'
import { Picture } from './Picture'
import { useShows } from './seen'
import type { ViewProps } from './Workspace'

export const MEASURES: Record<string, string> = {
  PLOGIT: 'Proportion', PFT: 'Proportion (Freeman-Tukey)', MEAN: 'Mean', RR: 'Risk ratio', OR: 'Odds ratio', RD: 'Risk difference',
  MD: 'Mean difference', SMD: 'Standardised mean difference', HEDGES_G: "Hedges' g", HR: 'Hazard ratio', IR: 'Incidence rate per 1,000 person-years', IRR: 'Rate ratio', ZCOR: 'Correlation',
  ACCURACY: 'Sensitivity and specificity',
}
const TYPED = 'typed'
const EMPTY = 4

export function Analysis({ project, itemKey, reviewerId, reload, open, panel, revision }: ViewProps) {
  const [data, setData] = useState<AnalysisData | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => api.analysis(project.id).then(setData, (e) => setError(message(e))), [project.id])
  useEffect(() => void load(), [load, revision])
  return (
    <div className="columns">
      <main>
        {error && <p className="error" role="alert">{error}</p>}
        {itemKey === 'summary' ? <Summary pid={project.id} reviewerId={reviewerId} /> : itemKey?.startsWith('mod-') ? <ModelView key={itemKey} pid={project.id} id={itemKey} /> : itemKey?.startsWith('model') ? (
          <NewModel key={itemKey} pid={project.id} from={itemKey.split('~')[1]} onDone={(id) => { void load(); void reload(); open(id) }} />
        ) : itemKey?.startsWith('acc-') ? <Accuracy key={itemKey} pid={project.id} id={itemKey} /> : itemKey && itemKey !== 'new' ? (
          <ResultView key={itemKey} pid={project.id} id={itemKey} reviewerId={reviewerId} />
        ) : (
          data && <NewAnalysis pid={project.id} reviewerId={reviewerId} data={data} onDone={(id) => { void load(); void reload(); open(id) }} />
        )}
      </main>
      <aside aria-label="Project status">
        {data && data.history.length > 0 && (
          <section>
            <h2>Saved analyses</h2>
            <ul className="saved">
              {data.history.map((h) => (
                <li key={h.id}><a href={`#/p/${project.id}/analysis/${h.id}`} aria-current={h.id === itemKey ? 'page' : undefined}><strong>{h.outcome}</strong><span className="muted">{h.measure === 'MODEL' ? '' : `${MEASURES[h.measure]} `}{h.estimate}, {h.studies} studies, {h.fixed ? 'fixed' : 'random'} effects, {new Date(h.date).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</span>{h.outdated && <span className="tag" data-alert>Out of date</span>}</a></li>
              ))}
            </ul>
            {itemKey && itemKey !== 'new' && <a className="button" href={`#/p/${project.id}/analysis/new`}>New analysis</a>}
            {itemKey !== 'summary' && <a href={`#/p/${project.id}/analysis/summary`}>Summary of findings</a>}
          </section>
        )}
        {panel}
      </aside>
    </div>
  )
}

export type Row = Record<string, string>

function NewAnalysis({ pid, reviewerId, data, onDone }: { pid: string; reviewerId: string; data: AnalysisData; onDone: (id: string) => void }) {
  const [from, setFrom] = useState(data.outcomes.length ? '0' : TYPED)
  const typed = from === TYPED
  const [name, setName] = useState('')
  const [typedType, setTypedType] = useState('proportion')
  const outcome = typed ? { name, type: typedType } : data.outcomes[Number(from)]
  const type = data.types.find((t) => t.id === outcome.type)!
  const accuracy = outcome.type === 'accuracy'
  const [measure, setMeasure] = useState('')
  const [model, setModel] = useState('random')
  const [interval, setInterval] = useState('hksj')
  const [zero, setZero] = useState('continuity_0.5')
  const [fixedMethod, setFixedMethod] = useState('MH')
  const [standalone, setStandalone] = useState(false)
  const [choices, setChoices] = useState<Record<string, string[]>>({})
  const [dataset, setDataset] = useState<Dataset | null>(null)
  const [rows, setRows] = useTypedRows(pid)
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [settled, setSettled] = useState(0)
  const [reason, setReason] = useState('')
  const chosen = type.measures.includes(measure) ? measure : type.measures[0]
  const method = outcome.type !== 'binary' || model !== 'fixed' || (fixedMethod === 'PETO' && chosen !== 'OR') ? 'FE' : fixedMethod

  useEffect(() => {
    if (typed) return setDataset(null)
    setError('')
    let live = true
    api.dataset(pid, outcome.name, outcome.type, standalone, choices).then((d) => live && setDataset(d), (e) => live && setError(message(e)))
    return () => {
      live = false
    }
  }, [pid, typed, outcome.name, outcome.type, standalone, choices, settled])

  const filled = rows.filter((r) => Object.values(r).some((v) => v.trim()))
  const clean = filled.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, k === 'label' ? v : v.replace(/(\d),(?=\d{3}\b)/g, '$1')])))
  const asked = {
    outcome: outcome.name, type: outcome.type, measure: chosen, model, fixed_method: method, ci_method: interval, zero_events: zero, standalone, choices, checked, reason, rows: typed ? clean : null,
  }
  useShows({
    choices: { Outcome: outcome.name, Measure: MEASURES[chosen], Model: model === 'fixed' ? 'Fixed effect' : 'Random effects', ...(model === 'random' && { 'Confidence interval': interval === 'hksj' ? 'Hartung-Knapp' : 'Standard' }) },
    ...(!typed && { form: { ...asked, rows: null } }),
  })
  // Looked at while the table is filled in, and once more before it is calculated
  const [look, setLook] = useState<AnalysisCheck | null>(null)
  const [seen, setSeen] = useState('') // the alarms the reviewer has checked. A new one asks again
  const alarms = (c: AnalysisCheck | null) => c?.numbers.filter((n) => n.sure).map((n) => n.text).join('\n') ?? ''
  const looked = JSON.stringify([asked, settled])
  useEffect(() => {
    let live = true
    const t = setTimeout(() => api.checkAnalysis(pid, asked).then((c) => live && setLook(c), () => live && setLook(null)), 400)
    return () => { live = false; clearTimeout(t) }
  }, [pid, looked])
  const take = (use: AnalysisCheck['settings'][number]['use']) => {
    if (use.measure) setMeasure(use.measure)
    if (use.model) setModel(use.model)
    if (use.fixed_method) setFixedMethod(use.fixed_method)
    if (use.interval) setInterval(use.interval)
    if (use.zero) setZero(use.zero)
  }

  const run = async () => {
    setBusy(true)
    setError('')
    try {
      const now = await api.checkAnalysis(pid, asked)
      setLook(now)
      if (alarms(now) && alarms(now) !== seen) {
        setError('Some numbers look wrong. Check them in the papers first, then tick the box above.')
        return setBusy(false)
      }
      const { id } = await api.analyse(pid, asked)
      onDone(id)
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const settle = async (a: string, b: string, same: boolean) => {
    setError('')
    try {
      await api.samePeople(pid, a, b, same, reviewerId)
      setSettled(settled + 1)
    } catch (e) {
      setError(message(e))
    }
  }
  const columns = type.columns.filter((c) => typed || dataset?.rows.some((r) => r[c.id] !== null))
  const verified = dataset?.rows.filter((r) => r.human_verified).length ?? 0
  return (
    <form className="setup wide" onSubmit={(e) => { e.preventDefault(); void run() }}>
      <h2>New analysis</h2>
      {data.models.length > 0 && <p className="muted">For a network of treatments, several results from one study, or dose-response: <a href={`#/p/${pid}/analysis/model`}>other models</a></p>}
      {data.stop && (
        <section className="sheet">
          <h3>This review is planned as: {data.stop.name.toLowerCase()}</h3>
          <p>{data.stop.text}</p>
          <label>If these numbers answer a question of their own, say why this analysis is right for them. It is saved with the result.<textarea rows={2} value={reason} placeholder="for example: only the trials that compare drug A with placebo" onChange={(e) => setReason(e.target.value)} /></label>
        </section>
      )}
      <section className="sheet">
      <h3>What to calculate</h3>
      <div className="pair">
        <label>Numbers
          <select value={from} onChange={(e) => setFrom(e.target.value)}>
            {data.outcomes.map((o, i) => <option key={i} value={i}>{o.name} (extracted)</option>)}
            <option value={TYPED}>Type or paste numbers</option>
          </select>
        </label>
        {typed && <label>Outcome<input value={name} onChange={(e) => setName(e.target.value)} /></label>}
        {typed && <label>Type of result<select value={typedType} onChange={(e) => setTypedType(e.target.value)}>{data.types.map((t) => <option key={t.id} value={t.id}>{TYPES[t.id]}</option>)}</select></label>}
        <label>Measure<select value={chosen} onChange={(e) => setMeasure(e.target.value)}>{type.measures.map((m) => <option key={m} value={m}>{MEASURES[m]}</option>)}</select></label>
        {!accuracy && <div className="field-like"><span id="model">Model</span><div className="seg" role="group" aria-labelledby="model">{[['random', 'Random effects'], ['fixed', 'Fixed effect']].map(([v, n]) => <button type="button" key={v} aria-pressed={model === v} onClick={() => setModel(v)}>{n}</button>)}</div></div>}
        {model === 'random' && chosen !== 'PLOGIT' && !accuracy && <label>Confidence interval<select value={interval} onChange={(e) => setInterval(e.target.value)}><option value="hksj">Hartung-Knapp (safer with few studies)</option><option value="normal">Standard</option></select></label>}
        {outcome.type === 'binary' && model === 'fixed' && <label>Method<select value={method} onChange={(e) => setFixedMethod(e.target.value)}><option value="MH">Mantel-Haenszel (keeps studies with no events in one group)</option>{chosen === 'OR' && <option value="PETO">Peto (for very rare events)</option>}<option value="FE">Inverse variance</option></select></label>}
        {['binary', 'rate', 'rate_ratio'].includes(outcome.type) && method === 'FE' && <label>{outcome.type === 'rate' ? 'Studies with no events' : 'Studies with no events in one group'}<select value={zero} onChange={(e) => setZero(e.target.value)}><option value="continuity_0.5">Keep, and add 0.5 to each count</option><option value="exclude">Leave out (can bias the result)</option></select></label>}
      </div>
      {accuracy && <p className="muted">Sensitivity and specificity are pooled together with the bivariate random-effects model. It needs at least 4 studies.</p>}
      </section>
      <section className="sheet">
      <h3>Numbers{!typed && dataset && dataset.rows.length > 0 && <small>{verified} of {dataset.rows.length} {dataset.rows.length === 1 ? 'study' : 'studies'} checked</small>}</h3>

      {typed ? (
        <>
          {outcome.type.startsWith('rate') && <p>Give the time in person-years. Divide person-months by 12, and person-days by 365.25.</p>}
          <p className="muted">Copy the cells from Excel and paste them into the first empty cell. Subgroup and risk of bias are optional.</p>
          <Grid columns={[{ id: 'label', label: 'Study' }, ...columns]} rows={rows} onChange={setRows} />
          <label className="confirm"><input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />I checked these numbers against the papers.</label>
        </>
      ) : dataset && (
        <>
          {data.standalone > 0 && <label className="confirm"><input type="checkbox" checked={standalone} onChange={(e) => setStandalone(e.target.checked)} />Include {data.standalone} {data.standalone === 1 ? 'paper' : 'papers'} added directly. PRISMA doesn't count these.</label>}
          {dataset.ask.map((q) => (
            <div className="ask-people" key={q.a.id + q.b.id}>
              <p><strong>Do {q.a.label} and {q.b.label} report the same people?</strong> {q.why} People may count only once.</p>
              <div className="row"><button type="button" onClick={() => void settle(q.a.id, q.b.id, true)}>Same people</button><button type="button" onClick={() => void settle(q.a.id, q.b.id, false)}>Different people</button></div>
            </div>
          ))}
          {dataset.trials.map((t) => (
            <div className="row" key={t.used}>
              <label className="row">{t.papers.map((p) => p.label).join(' and ')} report the same people. Use the numbers of
                <select className="auto" value={t.used} onChange={(e) => setChoices({ ...choices, ...Object.fromEntries(t.papers.map((p) => [p.id, p.id === e.target.value ? [] : ['-']])) })}>
                  {t.papers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
                </select>
              </label>
              <button type="button" className="link" onClick={() => void t.papers.filter((p) => p.id !== t.used).reduce((done, p) => done.then(() => settle(t.used, p.id, false)), Promise.resolve())}>They are different people</button>
            </div>
          ))}
          {dataset.papers.map((p) => <Choose key={p.id} paper={p} chosen={choices[p.id] ?? []} onChange={(c) => setChoices({ ...choices, [p.id]: c })} />)}
          {dataset.rows.length ? (
            <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
              <thead><tr><th>Study</th>{columns.map((c) => <th key={c.id}>{c.label}</th>)}<th>Checked</th></tr></thead>
              <tbody>{dataset.rows.map((r) => <tr key={r.study_id}><td>{r.label}</td>{columns.map((c) => <td key={c.id}>{r[c.id] ?? ''}</td>)}<td><span className="yes-no"><i className="bead" data-state={r.human_verified ? 'verified' : undefined} />{r.human_verified ? 'Yes' : 'No'}</span></td></tr>)}</tbody>
            </table></div>
          ) : <p>No included papers yet. Include them in full-text review{data.standalone ? ', or tick the box above' : ''}.</p>}
          {dataset.issues.length > 0 && <ul className="warn issues">{dataset.issues.map((x) => <li key={x}>{x}</li>)}</ul>}
          {dataset.rows.length > verified && <p className="muted">Only the {verified} fully checked {verified === 1 ? 'study is' : 'studies are'} pooled.</p>}
        </>
      )}
      </section>
      {look && look.numbers.length > 0 && (
        <section className="sheet before">
          <h3>Check these numbers first</h3>
          <ul>{look.numbers.map((n) => <li key={n.text} data-sure={n.sure || undefined}>{n.text}</li>)}</ul>
          {alarms(look) && <label className="confirm"><input type="checkbox" checked={seen === alarms(look)} onChange={(e) => { setSeen(e.target.checked ? alarms(look) : ''); setError('') }} />I checked them in the papers, and they are right.</label>}
          <p className="muted">Change a number only when the paper says so, not because it differs from the others.</p>
        </section>
      )}
      {look && look.settings.length > 0 && (
        <section className="sheet before">
          <h3>A better fit for your data</h3>
          <ul>{look.settings.map((s) => <li key={s.text}><strong>{s.text}</strong><p>{s.why}</p><button type="button" onClick={() => take(s.use)}>Use this</button></li>)}</ul>
          <p className="muted">DALIL looks at the data only, never at whether the result is significant. If your protocol names a method, keep it.</p>
        </section>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <div><button className="primary" disabled={busy || (!!data.stop && reason.trim().length < 10) || (!typed && (!verified || !!dataset?.ask.some((q) => q.sure)))}>{busy ? 'Calculating…' : 'Run the analysis'}</button></div>
    </form>
  )
}

/** Which result of a paper to use. Several at once only when no person is in two of them. */
function Choose({ paper, chosen, onChange }: { paper: Dataset['papers'][number]; chosen: string[]; onChange: (ids: string[]) => void }) {
  const groups = paper.results.filter((r) => r.separate)
  const value = chosen.length > 1 ? 'groups' : (chosen[0] ?? '')
  const flip = (id: string) => onChange(chosen.includes(id) ? chosen.filter((c) => c !== id) : [...chosen, id])
  return (
    <div className="row">
      <label className="row">{paper.label} gives several results. Use
        <select className="auto" value={value} onChange={(e) => onChange(e.target.value === 'groups' ? groups.map((g) => g.id) : e.target.value ? [e.target.value] : [])}>
          <option value="">Whole study</option>
          {paper.results.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          {groups.length > 1 && <option value="groups">Several separate groups</option>}
        </select>
      </label>
      {chosen.length > 1 && groups.map((g) => <label key={g.id} className="confirm"><input type="checkbox" checked={chosen.includes(g.id)} onChange={() => flip(g.id)} />{g.name}</label>)}
    </div>
  )
}

/** Typed numbers survive a reload, until they are replaced. */
export function useTypedRows(pid: string): [Row[], (rows: Row[]) => void] {
  const key = `meta-rows-${pid}`
  const [rows, setRows] = useState<Row[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(key) ?? '[]')
      if (Array.isArray(saved) && saved.length) return saved
    } catch { /* unreadable: start empty */ }
    return Array.from({ length: EMPTY }, () => ({}))
  })
  return [rows, (next) => {
    setRows(next)
    try {
      localStorage.setItem(key, JSON.stringify(next))
    } catch { /* storage full or off: the table still works */ }
  }]
}

export function Grid({ columns, rows, onChange }: { columns: { id: string; label: string }[]; rows: Row[]; onChange: (rows: Row[]) => void }) {
  const fill = (at: number, col: number, cells: string[][]) => {
    const next = rows.map((r) => ({ ...r }))
    cells.forEach((line, i) => {
      next[at + i] ??= {}
      line.forEach((cell, j) => {
        const column = columns[col + j]
        if (column) next[at + i][column.id] = cell.trim()
      })
    })
    const last = next[next.length - 1]
    if (Object.values(last).some((v) => v)) next.push({}) // always one empty row to type in
    onChange(next)
  }
  return (
    <div className="table" tabIndex={0} role="region" aria-label="Table"><table className="grid">
      <thead><tr>{columns.map((c) => <th key={c.id}>{c.label}</th>)}<th /></tr></thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>
            {columns.map((c, j) => (
              <td key={c.id}>
                <input
                  aria-label={`${c.label}, row ${i + 1}`} value={row[c.id] ?? ''}
                  onChange={(e) => fill(i, j, [[e.target.value]])}
                  onPaste={(e) => {
                    const text = e.clipboardData.getData('text/plain').replace(/\r/g, '').replace(/\n+$/, '')
                    if (!/[\t\n]/.test(text)) return
                    e.preventDefault()
                    let lines = text.split('\n').map((l) => l.split('\t'))
                    // Skip a header row: words where the first number should be
                    if (j === 0 && lines.length > 1 && lines[0][1] && !/\d/.test(lines[0][1])) lines = lines.slice(1)
                    fill(i, j, lines)
                  }}
                />
              </td>
            ))}
            <td><button type="button" aria-label={`Remove row ${i + 1}`} disabled={rows.length === 1} onClick={() => onChange(rows.filter((_, n) => n !== i))}>×</button></td>
          </tr>
        ))}
      </tbody>
    </table></div>
  )
}

export const pText = (p: number) => (p < 0.001 ? 'p < 0.001' : `p = ${p.toFixed(3)}`)

function ResultView({ pid, id, reviewerId }: { pid: string; id: string; reviewerId: string }) {
  const [r, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.result(pid, id).then(setResult, (e) => setError(message(e)))
  }, [pid, id])
  if (error) return <p className="error" role="alert">{error}</p>
  if (!r) return <p className="muted">Loading…</p>
  const file = (name: string) => api.resultFile(pid, id, name)
  return (
    <article className="result">
      <div>
        <h2>{r.outcome}</h2>
        <p className="muted">{MEASURES[r.measure]}, {r.studies} studies, {r.model[0].toLowerCase() + r.model.slice(1)}{r.hartung_knapp && ', Hartung-Knapp interval'}</p>
      </div>
      {r.outdated.length > 0 && <p className="warn" role="status"><strong>This result is out of date.</strong> {r.outdated.join(' ')} <a href={`#/p/${pid}/analysis/new`}>Run it again</a></p>}
      <section className="sheet main-result">
      <p className="headline">{r.main}</p>
      <dl>
        {r.prediction && <div><dt>Expected in a new setting</dt><dd>{r.prediction} (95% prediction interval)</dd></div>}
        <div><dt>Differences between studies</dt><dd>I² {r.i2.toFixed(0)}%{r.tau2 !== null && `, τ² ${r.tau2.toFixed(3)}`}, {pText(r.q_p)} (Q test)</dd></div>
        {r.p !== null && <div><dt>Test of no effect</dt><dd>{pText(r.p)}</dd></div>}
        {r.fixed && <div><dt>Fixed effect, for comparison</dt><dd>{r.fixed}</dd></div>}
        {r.without_high_risk.map((s) => <div key={s.estimate}><dt>Without high-risk studies</dt><dd>{s.estimate}, {s.studies} studies</dd></div>)}
        <div><dt>Small-study effects</dt><dd>{r.egger_p !== null ? `${pText(r.egger_p)} (Egger's test)` : r.bias_valid ? `Not tested. It needs at least ${r.min_bias_studies} studies.` : 'Not tested. These tests are not valid for one-group results.'}</dd></div>
        {r.trimmed && <div><dt>Trim-and-fill</dt><dd>{r.trimmed.added ? `${r.trimmed.estimate} after adding ${r.trimmed.added} ${r.trimmed.added === 1 ? 'study' : 'studies'} on the ${r.trimmed.side}` : 'No missing studies found'}</dd></div>}
      </dl>
      </section>
      {[...r.excluded.map((x) => `Left out: ${x.label}. ${x.reason}`), ...r.warnings].map((w) => <p key={w} className="warn">{w}</p>)}
      <label className="row">Look of the forest plot
        <select className="auto" value={r.style} onChange={(e) => {
          const style = e.target.value
          api.savePreferences({ forest_style: style }).then(() => setResult({ ...r, style }), (x) => setError(message(x)))
        }}>{r.styles.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
      </label>
      <Picture url={`${file('forest.svg')}?look=${r.style}`} name={`forest-${r.outcome}`} alt={`Forest plot. Pooled result: ${r.main}`} />
      <Grade pid={pid} id={id} data={r.grade} reviewerId={reviewerId} onSaved={(grade) => setResult({ ...r, grade })} />
      {r.subgroups.length > 0 && (
        <section>
          <h3>Subgroups</h3>
          <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
            <thead><tr><th>Subgroup</th><th>Studies</th><th>Result (95% CI)</th></tr></thead>
            <tbody>{r.subgroups.map((g) => <tr key={g.name}><td>{g.name}</td><td>{g.studies}</td><td>{g.estimate}</td></tr>)}</tbody>
          </table></div>
          {r.subgroup_p !== null && <p className="muted">Difference between subgroups: {pText(r.subgroup_p)}</p>}
        </section>
      )}
      <details><summary>Funnel plot</summary><Picture url={file('funnel.svg')} name={`funnel-${r.outcome}`} alt="Funnel plot" /></details>
      {!!r.trimmed?.added && <details><summary>Trim-and-fill plot</summary><Picture url={file('funnel-filled.svg')} name={`trim-and-fill-${r.outcome}`} alt="Funnel plot with the studies that seem to be missing" /></details>}
      <Further pid={pid} id={id} outcome={r.outcome} />
      <div className="row">
        <a className="button" href={file('analysis.xlsx')} download="analysis.xlsx">Save the numbers as Excel</a>
        <a className="button" href={file('analysis.R')} download="analysis.R">Save as R script</a>
        <a href={`#/p/${pid}/files`}>All files of this project</a>
      </div>
    </article>
  )
}
