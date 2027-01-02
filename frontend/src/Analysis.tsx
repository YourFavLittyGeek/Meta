import { useCallback, useEffect, useState } from 'react'
import { api, message, TYPES, type AnalysisData, type AnalysisCheck, type Dataset, type Result } from './api'
import { Accuracy } from './Accuracy'
import { Further } from './Further'
import { Verdict as Card } from './Controls'
import { Grade, Summary } from './Grade'
import { askAbout } from './History'
import { ModelView, NewModel } from './Model'
import { Murph } from './Murph'
import { dataFiles, Picture, RCode } from './Picture'
import type { ViewProps } from './Workspace'

export const MEASURES: Record<string, string> = {
  PLOGIT: 'Proportion', PFT: 'Proportion (Freeman-Tukey)', MEAN: 'Mean', RR: 'Risk ratio', OR: 'Odds ratio', RD: 'Risk difference',
  MD: 'Mean difference', SMD: 'Standardised mean difference', HEDGES_G: "Hedges' g", HR: 'Hazard ratio', IR: 'Incidence rate per 1,000 person-years', IRR: 'Rate ratio', ZCOR: 'Correlation', ROM: 'Ratio of means',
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
          <ResultView key={itemKey} pid={project.id} id={itemKey} reviewerId={reviewerId} asks={project.ai.ready} />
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
  const [borrow, setBorrow] = useState('')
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
  const [step, setStep] = useState(0)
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
    outcome: outcome.name, type: outcome.type, measure: chosen, model, fixed_method: method, ci_method: interval, zero_events: zero, borrow_sd: outcome.type === 'continuous' ? borrow : '', standalone, choices, checked, reason, rows: typed ? clean : null,
  }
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
        setError('Some numbers look wrong. Check them in the papers first, then tick the box in step 2.')
        setStep(1)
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
  const issues = (dataset?.ask.length ?? 0) + (dataset?.issues.length ?? 0) + (look?.numbers.length ?? 0)
  const ready = typed ? filled.length > 0 : verified > 0
  const blocked = busy || (!!data.stop && reason.trim().length < 10) || (!typed && (!verified || !!dataset?.ask.some((q) => q.sure)))
  const steps = [
    ['Numbers', typed ? `${filled.length} ${filled.length === 1 ? 'row' : 'rows'} typed` : dataset ? `${verified} of ${dataset.rows.length} checked` : 'Pick an outcome'],
    ['Murph checks', issues ? `${issues} ${issues === 1 ? 'thing' : 'things'} to look at` : 'Nothing to look at'],
    ['Method', look?.settings.length ? 'Murph suggests a fit' : MEASURES[chosen]],
  ]
  const settingsForm = (
    <div className="pair">
      <label>Measure<select value={chosen} onChange={(e) => setMeasure(e.target.value)}>{type.measures.map((m) => <option key={m} value={m}>{MEASURES[m]}</option>)}</select></label>
      {!accuracy && <div className="field-like"><span id="model">Model</span><div className="seg" role="group" aria-labelledby="model">{[['random', 'Random effects'], ['fixed', 'Fixed effect']].map(([v, n]) => <button type="button" key={v} aria-pressed={model === v} onClick={() => setModel(v)}>{n}</button>)}</div></div>}
      {model === 'random' && chosen !== 'PLOGIT' && !accuracy && <label>Confidence interval<select value={interval} onChange={(e) => setInterval(e.target.value)}><option value="hksj">Hartung-Knapp (safer with few studies)</option><option value="normal">Standard</option></select></label>}
      {outcome.type === 'binary' && model === 'fixed' && <label>Method<select value={method} onChange={(e) => setFixedMethod(e.target.value)}><option value="MH">Mantel-Haenszel (keeps studies with no events in one group)</option>{chosen === 'OR' && <option value="PETO">Peto (for very rare events)</option>}<option value="FE">Inverse variance</option></select></label>}
      {outcome.type === 'continuous' && <label>Studies without an SD<select value={borrow} onChange={(e) => setBorrow(e.target.value)}><option value="">Leave out</option><option value="pooled">Borrow the pooled SD of the other studies</option><option value="largest">Borrow the largest SD of the other studies (cautious)</option></select></label>}
      {['binary', 'rate', 'rate_ratio'].includes(outcome.type) && method === 'FE' && <label>{outcome.type === 'rate' ? 'Studies with no events' : 'Studies with no events in one group'}<select value={zero} onChange={(e) => setZero(e.target.value)}><option value="continuity_0.5">Keep, and add 0.5 to each count</option><option value="exclude">Leave out (can bias the result)</option></select></label>}
    </div>
  )
  const summary = `${MEASURES[chosen]}${accuracy ? '' : `, ${model === 'random' ? 'random effects' : 'fixed effect'}`}${model === 'random' && chosen !== 'PLOGIT' && !accuracy ? (interval === 'hksj' ? ', Hartung-Knapp interval' : ', standard interval') : ''}`
  return (
    <form className="setup wide steps-form" onSubmit={(e) => { e.preventDefault(); if (step < 2) setStep(step + 1); else void run() }}>
      <h2>New analysis</h2>
      <ol className="analysis-steps" aria-label="Steps">
        {steps.map(([name, about], i) => (
          <li key={name}><button type="button" aria-current={i === step ? 'step' : undefined} data-done={i < step || undefined} onClick={() => setStep(i)}><span className="dot">{i + 1}</span><span><b>{name}</b><small>{about}</small></span></button></li>
        ))}
      </ol>

      {step === 0 && (
        <section className="sheet">
          <h3>Which numbers?{!typed && dataset && dataset.rows.length > 0 && <small>{verified} of {dataset.rows.length} {dataset.rows.length === 1 ? 'study' : 'studies'} checked</small>}</h3>
          <div className="choices" role="radiogroup" aria-label="Numbers">
            {data.outcomes.map((o, i) => (
              <button type="button" role="radio" key={i} aria-checked={from === String(i)} onClick={() => setFrom(String(i))}><b>{o.name}</b><small>{TYPES[o.type] ?? o.type}, extracted</small></button>
            ))}
            <button type="button" role="radio" className="typed" aria-checked={typed} onClick={() => setFrom(TYPED)}><b>Type or paste numbers</b><small>From Excel, or by hand</small></button>
          </div>
          {data.models.length > 0 && <p className="muted">For a network of treatments, several results from one study, or dose-response: <a href={`#/p/${pid}/analysis/model`}>other models</a></p>}
          {typed ? (
            <>
              <div className="pair">
                <label>Outcome<input value={name} onChange={(e) => setName(e.target.value)} /></label>
                <label>Type of result<select value={typedType} onChange={(e) => setTypedType(e.target.value)}>{data.types.map((t) => <option key={t.id} value={t.id}>{TYPES[t.id]}</option>)}</select></label>
              </div>
              {outcome.type.startsWith('rate') && <p>Give the time in person-years. Divide person-months by 12, and person-days by 365.25.</p>}
              <p className="muted">Copy the cells from Excel and paste them into the first empty cell. Subgroup and risk of bias are optional.</p>
              <Grid columns={[{ id: 'label', label: 'Study' }, ...columns]} rows={rows} onChange={setRows} />
              <label className="confirm"><input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />I checked these numbers against the papers.</label>
            </>
          ) : dataset && (
            <>
              {data.standalone > 0 && <label className="confirm"><input type="checkbox" checked={standalone} onChange={(e) => setStandalone(e.target.checked)} />Include {data.standalone} {data.standalone === 1 ? 'paper' : 'papers'} added directly. PRISMA doesn't count these.</label>}
              {dataset.papers.map((p) => <Choose key={p.id} paper={p} chosen={choices[p.id] ?? []} onChange={(c) => setChoices({ ...choices, [p.id]: c })} />)}
              {dataset.rows.length ? (
                <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
                  <thead><tr><th>Study</th>{columns.map((c) => <th key={c.id}>{c.label}</th>)}<th>Checked</th></tr></thead>
                  <tbody>{dataset.rows.map((r) => <tr key={r.study_id}><td>{r.label}</td>{columns.map((c) => <td key={c.id}>{r[c.id] ?? ''}</td>)}<td><span className="yes-no"><i className="bead" data-state={r.human_verified ? 'verified' : undefined} />{r.human_verified ? 'Yes' : 'No'}</span></td></tr>)}</tbody>
                </table></div>
              ) : <p>No included papers yet. Include them in full-text review{data.standalone ? ', or tick the box above' : ''}.</p>}
              {dataset.rows.length > verified && <p className="muted">Only the {verified} fully checked {verified === 1 ? 'study is' : 'studies are'} pooled. Check the others in Extraction to add them.</p>}
            </>
          )}
        </section>
      )}

      {step === 1 && (
        <section className="sheet before">
          <h3>Murph checked the numbers</h3>
          <p className="muted">These come before any setting, so nothing is chosen on wrong data.</p>
          {!issues && <p className="all-clear">The numbers look consistent.</p>}
          {dataset?.ask.map((q) => (
            <div className="ask-people" key={q.a.id + q.b.id}>
              <p><strong>Do {q.a.label} and {q.b.label} report the same people?</strong> {q.why} People may count only once.</p>
              <div className="row"><button type="button" onClick={() => void settle(q.a.id, q.b.id, true)}>Same people</button><button type="button" onClick={() => void settle(q.a.id, q.b.id, false)}>Different people</button></div>
            </div>
          ))}
          {dataset?.trials.map((t) => (
            <div className="row" key={t.used}>
              <label className="row">{t.papers.map((p) => p.label).join(' and ')} report the same people. Use the numbers of
                <select className="auto" value={t.used} onChange={(e) => setChoices({ ...choices, ...Object.fromEntries(t.papers.map((p) => [p.id, p.id === e.target.value ? [] : ['-']])) })}>
                  {t.papers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
                </select>
              </label>
              <button type="button" className="link" onClick={() => void t.papers.filter((p) => p.id !== t.used).reduce((done, p) => done.then(() => settle(t.used, p.id, false)), Promise.resolve())}>They are different people</button>
            </div>
          ))}
          {!!dataset?.issues.length && <ul className="warn issues">{dataset.issues.map((x) => <li key={x}>{x}</li>)}</ul>}
          {look && look.numbers.length > 0 && (
            <>
              <ul>{look.numbers.map((n) => <li key={n.text} data-sure={n.sure || undefined}>{n.text}</li>)}</ul>
              {alarms(look) && <label className="confirm"><input type="checkbox" checked={seen === alarms(look)} onChange={(e) => { setSeen(e.target.checked ? alarms(look) : ''); setError('') }} />I checked them in the papers, and they are right.</label>}
              <p className="muted">Change a number only when the paper says so, not because it differs from the others.</p>
            </>
          )}
        </section>
      )}

      {step === 2 && (
        <>
          {data.stop && (
            <section className="sheet">
              <h3>This review is planned as: {data.stop.name.toLowerCase()}</h3>
              <p>{data.stop.text}</p>
              <label>If these numbers answer a question of their own, say why this analysis is right for them. It is saved with the result.<textarea rows={2} value={reason} placeholder="for example: only the trials that compare drug A with placebo" onChange={(e) => setReason(e.target.value)} /></label>
            </section>
          )}
          <section className="sheet suggest">
            <h3><Murph size={28} />{look?.settings.length ? 'Murph suggests' : 'How to pool them'}</h3>
            {look?.settings.length ? (
              <ul>{look.settings.map((x) => <li key={x.text}><strong>{x.text}</strong><p>{x.why}</p><button type="button" className="primary" onClick={() => take(x.use)}>Use this</button></li>)}</ul>
            ) : <p className="headline">{summary}</p>}
            <p className="muted">Murph looks at the data only, never at whether the result is significant. If your protocol names a method, keep it.</p>
            {accuracy && <p className="muted">Sensitivity and specificity are pooled together with the bivariate random-effects model. It needs at least 4 studies.</p>}
            <details className="fold" open={!!look?.settings.length}>
              <summary>Change settings <span className="muted">{summary}</span></summary>
              {settingsForm}
            </details>
          </section>
        </>
      )}

      {error && <p className="error" role="alert">{error}</p>}
      <div className="step-nav">
        <button type="button" disabled={step === 0} onClick={() => setStep(step - 1)}>Back</button>
        {step < 2 ? <button type="submit" className="primary" disabled={step === 0 && !ready}>Next</button> : <button type="submit" className="primary" disabled={blocked}>{busy ? 'Calculating…' : 'Run the analysis'}</button>}
      </div>
    </form>
  )
}

/** Which result of a paper to use. Several at once when no person is in two of them, or, for arms of one trial
 * that share a group, combined into one or with the shared group split (Cochrane Handbook 23.3.4). */
function Choose({ paper, chosen, onChange }: { paper: Dataset['papers'][number]; chosen: string[]; onChange: (ids: string[]) => void }) {
  const groups = paper.results.filter((r) => r.separate)
  const arms = paper.results.filter((r) => !r.separate)
  const how = chosen.find((c) => c.startsWith('='))?.slice(1)
  const picked = chosen.filter((c) => !c.startsWith('='))
  const value = how ?? (picked.length > 1 ? 'groups' : (picked[0] ?? ''))
  const pick = (v: string) => onChange(v === 'groups' ? groups.map((g) => g.id) : v === 'combine' || v === 'split' ? [...arms.map((a) => a.id), `=${v}`] : v ? [v] : [])
  const flip = (id: string) => {
    const next = picked.includes(id) ? picked.filter((c) => c !== id) : [...picked, id]
    onChange(how ? [...next, `=${how}`] : next)
  }
  const ticks = how ? arms : picked.length > 1 ? groups : []
  return (
    <div className="choose-result">
      <label className="row">{paper.label} gives several results. Use
        <select className="auto" value={value} onChange={(e) => pick(e.target.value)}>
          <option value="">Whole study</option>
          {paper.results.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          {groups.length > 1 && <option value="groups">Several separate groups</option>}
          {arms.length > 1 && <option value="combine">Arms combined, the shared group once (recommended)</option>}
          {arms.length > 1 && <option value="split">Each arm, with the shared group split</option>}
        </select>
      </label>
      {arms.length > 1 && !how && (
        <p className="muted multi-arm-hint">
          <Murph size={22} /> {arms.map((a) => a.name).join(', ')} look like arms of one trial compared with the same group. Combine the arms, as the Cochrane Handbook recommends, or split the shared group, or use one, so nobody counts twice.
        </p>
      )}
      {how && <p className="muted">{how === 'combine' ? 'The chosen arms become one group, compared once with the shared group. Means and SDs are pooled with the Cochrane formula.' : 'Each arm is its own comparison, and the shared group is divided among them, rounded to whole people. The comparisons still depend on each other, so the Cochrane Handbook prefers combining, or a network analysis.'}</p>}
      {ticks.length > 1 && <div className="row">{ticks.map((g) => <label key={g.id} className="confirm"><input type="checkbox" checked={picked.includes(g.id)} onChange={() => flip(g.id)} />{g.name}</label>)}</div>}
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

/** The checks for missing studies as cards: each with its verdict, the number that matters and what it means. */
function SmallStudies({ r }: { r: Result }) {
  const b = r.more_bias
  const flagged: string[] = [], tested: string[] = []
  if (r.egger_p !== null) { tested.push('Egger'); if (r.egger_p < 0.1) flagged.push("Egger's test") }
  if (b?.begg_p != null) { tested.push('Begg'); if (b.begg_p < 0.1) flagged.push("Begg's test") }
  if (b?.selection) { tested.push('selection'); if (b.selection.p < 0.05) flagged.push('the selection model') }
  if (r.trimmed) { tested.push('trim'); if (r.trimmed.added) flagged.push('trim-and-fill') }
  const lead = !tested.length ? null : flagged.length ? `${flagged.length} of ${tested.length} checks ${flagged.length === 1 ? 'suggests' : 'suggest'} missing studies: ${flagged.join(', ')}.` : `None of the ${tested.length} checks suggests missing studies.`
  const egger = r.egger_p !== null ? (r.egger_p < 0.1 ? 'warn' : 'good') : 'muted'
  return (
    <>
      {lead && <div className="verdict-lead" data-tone={flagged.length ? 'warn' : 'good'}>{lead}</div>}
      <div className="verdicts-grid">
        <Card title="Egger's test" tone={egger} verdict={r.egger_p === null ? 'Not tested' : r.egger_p < 0.1 ? 'Asymmetry' : 'No asymmetry'} value={r.egger_p !== null ? pText(r.egger_p) : undefined}>
          {r.egger_p !== null ? 'Regression of the effect on its standard error. Below 0.10 counts as a sign.' : r.bias_valid ? `It needs at least ${r.min_bias_studies} studies.` : 'These tests are not valid for one-group results.'}
        </Card>
        {b?.begg_p != null && (
          <Card title="Begg's test" tone={b.begg_p < 0.1 ? 'warn' : 'good'} verdict={b.begg_p < 0.1 ? 'Asymmetry' : 'No asymmetry'} value={pText(b.begg_p)}>Rank correlation, Kendall's tau {b.begg_tau?.toFixed(3)}. It has less power than Egger's test.</Card>
        )}
        {r.trimmed && (
          <Card title="Trim-and-fill" tone={r.trimmed.added ? 'warn' : 'good'} verdict={r.trimmed.added ? `${r.trimmed.added} ${r.trimmed.added === 1 ? 'study' : 'studies'} added` : 'None missing'} value={r.trimmed.added ? r.trimmed.estimate : undefined}>
            {r.trimmed.added ? `The result with the studies that seem to be missing on the ${r.trimmed.side}.` : 'The funnel looks complete.'}
          </Card>
        )}
        {b && (
          <Card title="Selection model" tone={!b.selection ? 'muted' : b.selection.p < 0.05 ? 'warn' : 'good'} verdict={!b.selection ? 'Not fitted' : b.selection.p < 0.05 ? 'Selection likely' : 'No clear selection'} value={b.selection?.estimate}>
            {b.selection ? `If every study had been published. Studies with p of 0.025 or more seem ${b.selection.delta.toFixed(2)} times as likely to be published, ${pText(b.selection.p)} (Vevea and Hedges).` : b.selection_note}
          </Card>
        )}
        {b && (
          <Card title={b.use_peese ? 'PEESE' : 'PET'} tone="info" verdict="Adjusted effect" value={b.use_peese ? b.peese : b.pet}>
            The effect of a study with no sampling error. {b.use_peese ? `PET found an effect (${pText(b.pet_p)}), so PEESE is used.` : `PET found no effect (${pText(b.pet_p)}), so PET is used. PEESE: ${b.peese}.`}
          </Card>
        )}
        {b?.p_curve && (
          <Card title="p-curve" tone={b.p_curve.p_skew == null ? 'muted' : skewed(b.p_curve) ? 'good' : 'warn'}
            verdict={b.p_curve.p_skew == null ? 'Not shown' : skewed(b.p_curve) ? 'Real effect likely' : b.p_curve.p_flat! < 0.05 ? 'Little evidence' : 'Unclear'} value={b.p_curve.p_skew != null ? pText(b.p_curve.p_skew) : undefined}>
            {b.p_curve.note ?? `Of ${b.p_curve.k} significant results, are the p values bunched near 0, as with a real effect? Flatter than with 33% power: ${pText(b.p_curve.p_flat!)}.`}
          </Card>
        )}
        {b?.p_uniform && (
          <Card title="p-uniform" tone={b.p_uniform.estimate ? 'info' : 'muted'} verdict={b.p_uniform.estimate ? 'Adjusted effect' : 'Not shown'} value={b.p_uniform.estimate}>
            {b.p_uniform.note ?? `From the ${b.p_uniform.k} significant results only, the effect that fits them if only significant ones were published. Test of no effect: ${pText(b.p_uniform.p!)}.`}
          </Card>
        )}
        {b?.copas && (
          <Card title="Copas selection model" tone="info" verdict={b.copas.rows ? 'If small studies went missing' : 'Not shown'} value={b.copas.rows?.length ? b.copas.rows[b.copas.rows.length - 1].estimate : undefined}>
            {b.copas.note ?? <>The effect if the least precise study had each chance of being published, and the studies that would then be missing.{b.copas.against && ' The model fits best if small studies with smaller effects were published more often, which is unusual.'}
              <table className="copas-table"><tbody>{b.copas.rows!.map((row) => <tr key={row.published}><td>{Math.round(row.published * 100)}%</td><td>{row.estimate}</td><td className="muted">{row.missing} missing</td></tr>)}</tbody></table>
              {!!b.copas.left?.length && <p className="muted">The model could not be fitted at {b.copas.left.map((c) => `${c}%`).join(', ')}.</p>}</>}
          </Card>
        )}
        {b && (
          <Card title="Fail-safe N" tone="muted" verdict="Not relied on" value={<>{b.fail_safe_n} <small>studies</small></>}>With no effect, they would make the result not significant (Rosenthal). The Cochrane Handbook advises against relying on it.</Card>
        )}
      </div>
    </>
  )
}

/** The rule of the p-curve app (4.06): the half curve below .05, or the full and the half curve both below .10 */
const skewed = (c: { p_skew?: number; p_skew_half?: number | null }) => (c.p_skew_half ?? 1) < 0.05 || ((c.p_skew ?? 1) < 0.1 && (c.p_skew_half ?? 1) < 0.1)

const TABS = [['forest', 'Forest plot'], ['agree', 'Agreement'], ['robust', 'Robustness'], ['small', 'Small studies'], ['sure', 'Certainty']] as const
type Tab = (typeof TABS)[number][0]

/** One question about the result, answered in a word: it opens the tab that shows why */
function Verdict({ q, verdict, detail, tone, on, onOpen }: { q: string; verdict: string; detail: string; tone: 'good' | 'mid' | 'bad' | 'none'; on: boolean; onOpen: () => void }) {
  return (
    <button type="button" className="result-card" data-tone={tone} aria-pressed={on} onClick={onOpen}>
      <span className="muted">{q}</span>
      <b><i aria-hidden="true" />{verdict}</b>
      <small>{detail}</small>
    </button>
  )
}

function ResultView({ pid, id, reviewerId, asks }: { pid: string; id: string; reviewerId: string; asks: boolean }) {
  const [r, setResult] = useState<Result | null>(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState<Tab>('forest')
  const [sideError, setSideError] = useState('')
  useEffect(() => {
    api.result(pid, id).then(setResult, (e) => setError(message(e)))
  }, [pid, id])
  if (error) return <p className="error" role="alert">{error}</p>
  if (!r) return <p className="muted">Loading…</p>
  const file = (name: string) => api.resultFile(pid, id, name)
  const robust = r.robust ?? { leave_one_out: false, sensitivity: false, low: null, high: null, flips: [] }
  const certainty = r.grade.saved?.certainty
  const agree = r.i2 < 25 ? ['Closely', 'good'] : r.i2 < 50 ? ['Fairly well', 'mid'] : r.i2 < 75 ? ['Not well', 'bad'] : ['Poorly', 'bad']
  const holds = !robust.leave_one_out ? ['Not tested', 'none', 'Leaving out one study needs 3 studies'] : robust.flips.length
    ? ['Not fully', 'bad', `Without ${robust.flips[0]} the conclusion changes`] : ['Yes', 'good', `Leave one out: ${robust.low} to ${robust.high}`]
  const missing = !r.bias_valid ? ['Not tested', 'none', 'Not valid for one-group results'] : r.egger_p === null ? ['Not tested', 'none', `It needs at least ${r.min_bias_studies} studies`]
    : r.egger_p < 0.1 ? ['Possibly', 'bad', `Egger ${pText(r.egger_p)}`] : ['No sign', 'good', `Egger ${pText(r.egger_p)}`]
  const ask = (q: string) => askAbout(`About the analysis of ${r.outcome}: ${q}`)
  return (
    <article className="result">
      <div>
        <h2>{r.outcome}</h2>
        <p className="muted">{MEASURES[r.measure]}, {r.studies} studies, {r.model[0].toLowerCase() + r.model.slice(1)}{r.hartung_knapp && ', Hartung-Knapp interval'}</p>
      </div>
      {r.outdated.length > 0 && <p className="warn" role="status"><strong>This result is out of date.</strong> {r.outdated.join(' ')} <a href={`#/p/${pid}/analysis/new`}>Run it again</a></p>}
      <section className="sheet main-result">
        <p className="headline">{r.main}</p>
        {r.prediction && <p className="muted">Expected in a new setting: {r.prediction} (95% prediction interval){r.p !== null && `. Test of no effect: ${pText(r.p)}`}</p>}
        {!r.prediction && r.p !== null && <p className="muted">Test of no effect: {pText(r.p)}</p>}
      </section>
      <div className="verdicts-row">
        <Verdict q="Do the studies agree?" verdict={agree[0]} tone={agree[1] as 'good'} detail={`I² ${r.i2.toFixed(0)}%, Q test ${pText(r.q_p)}`} on={tab === 'agree'} onOpen={() => setTab('agree')} />
        <Verdict q="Does it hold up?" verdict={holds[0]} tone={holds[1] as 'good'} detail={holds[2]} on={tab === 'robust'} onOpen={() => setTab('robust')} />
        <Verdict q="Studies missing?" verdict={missing[0]} tone={missing[1] as 'good'} detail={missing[2]} on={tab === 'small'} onOpen={() => setTab('small')} />
        <Verdict q="How sure are we?" verdict={certainty ? certainty[0].toUpperCase() + certainty.slice(1) : 'Not rated'} tone={!certainty ? 'none' : /high/i.test(certainty) ? 'good' : /moderate/i.test(certainty) ? 'mid' : 'bad'} detail={certainty ? 'GRADE certainty' : 'Rate it with GRADE'} on={tab === 'sure'} onOpen={() => setTab('sure')} />
      </div>
      {[...r.excluded.map((x) => `Left out: ${x.label}. ${x.reason}`), ...r.warnings].map((w) => <p key={w} className="warn">{w}</p>)}

      <div className="seg result-tabs" role="tablist" aria-label="Result">
        {TABS.map(([t, name]) => <button type="button" role="tab" key={t} aria-selected={tab === t} aria-pressed={tab === t} onClick={() => setTab(t)}>{name}</button>)}
      </div>

      {tab === 'forest' && (
        <section className="tab-body">
          <label className="inline-field"><span>Style</span>
            <select value={r.style} onChange={(e) => { const style = e.target.value; api.savePreferences({ forest_style: style }).then(() => setResult({ ...r, style }), (x) => setError(message(x))) }}>
              {r.styles.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
          </label>
          {r.has_sides && (
            <label className="inline-field"><span>Is more of “{r.outcome}” good or bad?</span>
              <select value={r.better ?? ''} onChange={(e) => { setSideError(''); api.setDirection(pid, id, e.target.value || null, reviewerId).then(({ better }) => setResult({ ...r, better }), (x) => setSideError(message(x))) }}>
                <option value="">Not said yet</option><option value="more">Good, like recovery</option><option value="less">Bad, like death</option>
              </select>
            </label>
          )}
          {sideError && <p className="error" role="alert">{sideError}</p>}
          {r.has_sides && !r.better && r.style !== 'dalil' && <p className="muted">Until you choose, the plot says only which side is lower or higher, not which treatment is better.</p>}
          <Picture url={`${file('forest.svg')}?look=${r.style}&better=${r.better ?? ''}`} name={`forest-${r.outcome}`} alt={`Forest plot. Pooled result: ${r.main}`} data={dataFiles(file, 'analysis')} code={file('forest.R')} />
          {r.style === 'dalil' || <p className="muted">The Murph look also shows each study's risk of bias beside the plot.</p>}
          {r.subgroups.length > 0 && (
            <>
              <h3>Subgroups</h3>
              <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
                <thead><tr><th>Subgroup</th><th>Studies</th><th>Result (95% CI)</th></tr></thead>
                <tbody>{r.subgroups.map((g) => <tr key={g.name}><td>{g.name}</td><td>{g.studies}</td><td>{g.estimate}</td></tr>)}</tbody>
              </table></div>
              {r.subgroup_p !== null && <p className="muted">Difference between subgroups: {pText(r.subgroup_p)}</p>}
            </>
          )}
        </section>
      )}

      {tab === 'agree' && (
        <section className="tab-body">
          <dl>
            <div><dt>Differences between studies</dt><dd>I² {r.i2.toFixed(0)}%{r.tau2 !== null && `, τ² ${r.tau2.toFixed(3)}`}, {pText(r.q_p)} (Q test)</dd></div>
            {r.spread_ci && <div><dt>How sure the spread is</dt><dd>I² 95% CI {r.spread_ci.i2[0].toFixed(0)}% to {r.spread_ci.i2[1].toFixed(0)}%, τ² {r.spread_ci.tau2[0].toFixed(3)} to {r.spread_ci.tau2[1].toFixed(3)}, H² {r.spread_ci.h2[0].toFixed(2)} to {r.spread_ci.h2[1].toFixed(2)} (Q-profile method)</dd></div>}
            {r.prediction && <div><dt>Expected in a new setting</dt><dd>{r.prediction} (95% prediction interval)</dd></div>}
          </dl>
          {r.spread_ci && r.studies < 10 && <p className="muted">With {r.studies} studies the interval of I² is wide, so the spread is uncertain: read I² with its interval.</p>}
          <Further pid={pid} id={id} outcome={r.outcome} only="agree" />
        </section>
      )}

      {tab === 'robust' && (
        <section className="tab-body">
          <dl>
            {r.fixed && <div><dt>Fixed effect, for comparison</dt><dd>{r.fixed}</dd></div>}
            {r.without_high_risk.map((x) => <div key={x.estimate}><dt>Without high-risk studies</dt><dd>{x.estimate}, {x.studies} studies</dd></div>)}
          </dl>
          {robust.leave_one_out && <><h3>Leave one out</h3><Picture url={file('leave-one-out.svg')} code={file('leave-one-out.R')} name={`leave-one-out-${r.outcome}`} alt={`Leave one out. Results from ${robust.low} to ${robust.high}`} />
            <p className={robust.flips.length ? 'warn' : 'muted'}>{robust.flips.length ? `Without ${robust.flips.join(', ')}, the test of no effect gives the other answer. Check that study first.` : 'No single study changes the conclusion.'}</p></>}
          {robust.sensitivity && <><h3>Other ways of pooling</h3><Picture url={file('sensitivity.svg')} code={file('sensitivity.R')} name={`sensitivity-${r.outcome}`} alt="The main result beside the same studies pooled in other ways" /></>}
          {!robust.leave_one_out && !robust.sensitivity && <p className="muted">With so few studies there is nothing to compare yet.</p>}
          <Further pid={pid} id={id} outcome={r.outcome} only="robust" />
        </section>
      )}

      {tab === 'small' && (
        <section className="tab-body">
          <SmallStudies r={r} />
          <Picture url={file('funnel.svg')} code={file('funnel.R')} name={`funnel-${r.outcome}`} alt="Funnel plot" />
          {!!r.trimmed?.added && <><h3>Trim-and-fill</h3><Picture url={file('funnel-filled.svg')} code={file('funnel-filled.R')} name={`trim-and-fill-${r.outcome}`} alt="Funnel plot with the studies that seem to be missing" /></>}
          <Further pid={pid} id={id} outcome={r.outcome} only="small" />
        </section>
      )}

      {tab === 'sure' && (
        <section className="tab-body">
          <Grade pid={pid} id={id} data={r.grade} reviewerId={reviewerId} onSaved={(grade) => setResult({ ...r, grade })} />
        </section>
      )}

      {asks && (
        <div className="ask-row">
          <Murph size={30} />
          <span className="muted">Ask about this result</span>
          <button type="button" onClick={() => ask('write the results paragraph for my manuscript.')}>Write the results paragraph</button>
          <button type="button" onClick={() => ask('explain what the heterogeneity and the prediction interval mean here.')}>Explain the spread</button>
          <button type="button" onClick={() => ask('which study should I check first, and why?')}>Which study to check?</button>
        </div>
      )}
      <div className="row">
        <RCode url={file('analysis.R')} name={`the analysis of ${r.outcome}`} label="Show R code for all the math" round />
        <a href={`#/p/${pid}/files`}>All files of this project</a>
      </div>
    </article>
  )
}
