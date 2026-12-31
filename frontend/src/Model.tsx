import { useEffect, useMemo, useState } from 'react'
import { Grid, useTypedRows, type Row } from './Analysis'
import { api, message, type ModelForm, type ModelResult } from './api'
import { dataFiles, Picture, RCode, SaveMenu } from './Picture'

const EXAMPLES: Record<string, string> = {
  network: 'One row for each group of a study. A study with three treatments has three rows. The same treatment needs the same name everywhere.',
  contrast: 'One row for each comparison. A study with three treatments needs all three comparisons.',
  several: 'One row for each result. The name of the study says which results belong together.',
  dose: 'One row for each dose group. The group that the others are compared with has ratio 1 and no interval.',
}

/** A table to fill in for a network, several results from one study, or dose-response. `from` is a saved run to start from. */
export function NewModel({ pid, from, onDone }: { pid: string; from?: string; onDone: (id: string) => void }) {
  const [forms, setForms] = useState<ModelForm[] | null>(null)
  const [kind, setKind] = useState('')
  const [input, setInput] = useState('')
  const [outcome, setOutcome] = useState('')
  const [options, setOptions] = useState<Record<string, string>>({})
  const [rows, setRows] = useTypedRows(`${pid}-model`)
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    api.modelForms(pid).then(setForms, (e) => setError(message(e)))
    if (from) api.model(pid, from).then((r) => {
      setKind(r.kind); setInput(r.input); setOutcome(r.outcome); setRows([...r.rows, {}])
      setOptions(Object.fromEntries(Object.entries(r.options).map(([k, v]) => [k, String(v)])))
    }, (e) => setError(message(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pid, from])
  const form = forms?.find((f) => f.id === kind) ?? forms?.[0]
  const numbers = form?.inputs.find((i) => i.id === input) ?? form?.inputs[0]
  const treatments = useMemo(() => {
    const seen = new Map<string, string>()
    for (const r of rows) for (const t of [r.treatment, r.against]) if (t?.trim() && !seen.has(t.trim().toLowerCase())) seen.set(t.trim().toLowerCase(), t.trim())
    return [...seen.values()].sort()
  }, [rows])
  if (!form || !numbers) return forms ? <p>Turn on these models in <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'Methods')}>Settings</a>, under Advanced methods.</p> : error ? <p className="error" role="alert">{error}</p> : null

  const set = (k: string, v: string) => setOptions({ ...options, [k]: v })
  const fill = async (name: string) => {
    setError('')
    try {
      const found = (await api.modelRows(pid, form.id, numbers.id, name)).rows
      if (!found.length) return setError('No study has all of these values checked yet.')
      setRows([...found, {}])
      setOutcome(outcome || name)
    } catch (e) {
      setError(message(e))
    }
  }
  const run = async () => {
    setBusy(true)
    setError('')
    try {
      const clean = rows.map((r) => Object.fromEntries(numbers.columns.map((c) => [c.id, /^(study|treatment|against|result)$/.test(c.id) ? r[c.id] ?? '' : (r[c.id] ?? '').replace(/(\d),(?=\d{3}\b)/g, '$1')])))
      onDone((await api.runModel(pid, { kind: form.id, input: numbers.id, outcome, options, rows: clean, checked })).id)
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const contrast = form.id === 'network' && numbers.columns.some((c) => c.id === 'against')
  return (
    <form className="setup wide" onSubmit={(e) => { e.preventDefault(); void run() }}>
      <h2>Other models</h2>
      <section className="sheet">
        {forms!.length > 1 && <div className="seg" role="group" aria-label="Model">{forms!.map((f) => <button type="button" key={f.id} aria-pressed={f.id === form.id} onClick={() => setKind(f.id)}>{f.name}</button>)}</div>}
        <p className="muted">{form.about}</p>
        <div className="pair">
          <label>Outcome<input value={outcome} onChange={(e) => setOutcome(e.target.value)} /></label>
          <label>Numbers<select value={numbers.id} onChange={(e) => setInput(e.target.value)}>{form.inputs.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select></label>
          {form.id === 'network' && <label>Compare with<select value={options.reference ?? ''} onChange={(e) => set('reference', e.target.value)}><option value="">Placebo or control, if there is one</option>{treatments.map((t) => <option key={t}>{t}</option>)}</select></label>}
          {form.id === 'network' && <label>Which is better?<select value={options.better ?? 'lower'} onChange={(e) => set('better', e.target.value)}><option value="lower">A lower value, such as fewer deaths</option><option value="higher">A higher value, such as more recoveries</option></select></label>}
          {form.id === 'network' && <label>Smallest important effect<input inputMode="decimal" value={options.important ?? ''} placeholder={numbers.id === 'MD' || numbers.id === 'DIFF' ? 'such as 0.5' : '1.25'} onChange={(e) => set('important', e.target.value)} /></label>}
          {form.id === 'network' && <label>Reporting bias<select value={options.reporting ?? ''} onChange={(e) => set('reporting', e.target.value)}><option value="">Not judged yet</option><option value="no">Undetected</option><option value="suspected">Suspected</option><option value="strong">Strongly suspected</option></select></label>}
          {form.id === 'network' && <label>Also as a Bayesian model<select value={options.bayes ?? ''} onChange={(e) => set('bayes', e.target.value)}><option value="">No</option><option value="yes">Yes, with ranks</option></select></label>}
          {form.id === 'network' && options.bayes === 'yes' && <label>Scale of the prior for τ<input inputMode="decimal" value={options.prior ?? ''} placeholder={numbers.id === 'MD' || numbers.id === 'DIFF' ? 'required' : '0.5'} onChange={(e) => set('prior', e.target.value)} /></label>}
          {form.id === 'several' && <label>Correlation between results of one study<input inputMode="decimal" value={options.rho ?? '0.6'} onChange={(e) => set('rho', e.target.value)} /></label>}
          {form.id === 'dose' && <label>Shape<select value={options.shape ?? 'line'} onChange={(e) => set('shape', e.target.value)}><option value="line">Straight line</option><option value="curve">Curve (spline with three knots)</option></select></label>}
          {form.id === 'dose' && <label>Unit of the dose<input value={options.unit ?? ''} placeholder="mg per day" onChange={(e) => set('unit', e.target.value)} /></label>}
          {form.id === 'dose' && <label>Show the change for each<input inputMode="decimal" value={options.step ?? ''} placeholder="1" onChange={(e) => set('step', e.target.value)} /></label>}
          {form.id === 'dose' && <label>Compare with the dose<input inputMode="decimal" value={options.reference ?? ''} placeholder="the lowest" onChange={(e) => set('reference', e.target.value)} /></label>}
        </div>
      </section>
      <section className="sheet">
        <h3>Numbers</h3>
        <p className="muted">{EXAMPLES[contrast ? 'contrast' : form.id]} You can paste cells from Excel into the first empty cell.</p>
        {numbers.outcomes.length > 0 && <div className="row"><span className="muted">Fill in from the extraction:</span>{numbers.outcomes.map((o) => <button type="button" key={o} onClick={() => void fill(o)}>{o}</button>)}</div>}
        <Grid columns={numbers.columns} rows={rows} onChange={(r: Row[]) => setRows(r)} />
        <label className="confirm"><input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />I checked these numbers against the papers.</label>
      </section>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row"><button className="primary" disabled={busy || !checked || !outcome.trim()}>{busy ? 'Calculating…' : 'Run the analysis'}</button><a href={`#/p/${pid}/analysis/new`}>Usual analysis</a></div>
    </form>
  )
}

/** One saved run. */
export function ModelView({ pid, id }: { pid: string; id: string }) {
  const [r, setResult] = useState<ModelResult | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void api.model(pid, id).then(setResult, (e) => setError(message(e))), [pid, id])
  if (!r) return error ? <p className="error" role="alert">{error}</p> : null
  const file = (name: string) => api.modelFile(pid, id, name)
  return (
    <article className="result">
      <div><h2>{r.outcome}</h2><p className="muted">{r.name}</p></div>
      <section className="sheet main-result">
        <p className="headline">{r.headline}</p>
        <dl>{r.facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      </section>
      {r.warnings.map((w) => <p key={w} className="warn">{w}</p>)}
      {r.pictures.map((p, i) => <Picture key={p.id} url={file(`${p.id}.svg`)} name={`${p.id}-${r.outcome}`} alt={`${p.name}. ${r.headline}`} data={i === 0 ? dataFiles(file, 'model') : undefined} />)}
      {r.tables.map((t) => (
        <section key={t.title}>
          <h3>{t.title}</h3>
          <div className="table" tabIndex={0} role="region" aria-label={t.title}><table>
            <thead><tr>{t.heads.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
            <tbody>{t.rows.map((row, i) => <tr key={i}>{row.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
          </table></div>
          {t.about && <p className="muted">{t.about}</p>}
          {!!t.why?.length && <details className="judgements"><summary>Why each judgement</summary><ul>{t.why.map(([c, d, w], i) => <li key={i}><strong>{c}, {d.toLowerCase()}:</strong> {w}</li>)}</ul></details>}
        </section>
      ))}
      <div className="row">
        {!r.pictures.length && <SaveMenu name={r.outcome} data={dataFiles(file, 'model')} />}
        <RCode url={file('model.R')} name={`the model of ${r.outcome}`} label="Show R code" round />
        <a className="button" href={`#/p/${pid}/analysis/model~${id}`}>Change and run again</a>
      </div>
    </article>
  )
}
