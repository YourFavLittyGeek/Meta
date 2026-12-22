import { useRef, useState } from 'react'
import { api, message, TYPES, type AutoPlan, type AutoVariable } from './api'
import { SetupForm } from './SetupForm'

const KINDS = ['text', 'number', 'whole number', 'yes or no', 'choice']
export const NEW: AutoVariable = { name: '', type: 'text', description: '', unit: '', options: '' }

/** The reviewer checks and changes everything the AI planned. Nothing is saved before that. */
export function PlanForm({ plan, wrote, onChange, onBack }: { plan: AutoPlan; wrote: string; onChange: (p: AutoPlan) => void; onBack: () => void }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const busy = useRef(false)
  const confirm = async () => {
    if (busy.current) return
    busy.current = true
    try {
      const { id } = await api.autoCreate({ title: plan.title, ...plan.setup, outcomes: plan.outcomes, variables: plan.variables })
      if (name.trim()) await api.addReviewer(id, name).catch(() => {}) // can be entered again in the project
      location.hash = `#/p/${id}/auto`
    } catch (e) {
      setError(message(e))
      busy.current = false
    }
  }
  const outcome = (i: number, change: object) => onChange({ ...plan, outcomes: plan.outcomes.map((o, n) => (n === i ? { ...o, ...change } : o)) })
  return (
    <form className="setup" onSubmit={(e) => { e.preventDefault(); void confirm() }}>
      <h1>Check the plan</h1>
      <p className="muted">The AI wrote this from what you typed. Change anything that is wrong: the search and every later step follow it.</p>
      {wrote && <blockquote className="wrote"><strong>You wrote</strong><br />{wrote}</blockquote>}
      <label>Title<input value={plan.title} onChange={(e) => onChange({ ...plan, title: e.target.value })} /></label>
      <SetupForm full automatic value={plan.setup} onChange={(setup) => onChange({ ...plan, setup })} />
      <fieldset>
        <legend>Results to pool</legend>
        <p className="muted">Each one adds the numbers the meta-analysis needs, such as events and total.</p>
        {plan.outcomes.map((o, i) => (
          <div className="row nowrap" key={i}>
            <input aria-label={`Result ${i + 1}`} value={o.name} onChange={(e) => outcome(i, { name: e.target.value })} />
            <select aria-label={`Type of result ${i + 1}`} value={o.type} onChange={(e) => outcome(i, { type: e.target.value })}>
              {Object.entries(TYPES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
            <button type="button" aria-label={`Remove result ${i + 1}`} onClick={() => onChange({ ...plan, outcomes: plan.outcomes.filter((_, n) => n !== i) })}>×</button>
          </div>
        ))}
        <button type="button" className="link same" onClick={() => onChange({ ...plan, outcomes: [...plan.outcomes, { name: '', type: plan.setup.framework === 'cocopop' ? 'proportion' : 'binary' }] })}>Add a result</button>
      </fieldset>
      <fieldset>
        <legend>Other variables to collect</legend>
        <Variables rows={plan.variables} onChange={(variables) => onChange({ ...plan, variables })} />
      </fieldset>
      <label>Your name<input value={name} required autoComplete="name" onChange={(e) => setName(e.target.value)} /><span className="muted">Recorded with everything you confirm. It stays on this computer.</span></label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row"><button className="primary">Confirm the plan</button><button type="button" onClick={onBack}>Back</button></div>
    </form>
  )
}

export function Variables({ rows, onChange }: { rows: AutoVariable[]; onChange: (rows: AutoVariable[]) => void }) {
  const set = (i: number, change: Partial<AutoVariable>) => onChange(rows.map((r, n) => (n === i ? { ...r, ...change } : r)))
  return (
    <>
      {rows.map((r, i) => (
        <div className="variable" key={i}>
          <div className="row nowrap">
            <input aria-label={`Variable ${i + 1}`} placeholder="Name" value={r.name} onChange={(e) => set(i, { name: e.target.value })} />
            <select aria-label={`Type of variable ${i + 1}`} value={r.type} onChange={(e) => set(i, { type: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
            <button type="button" aria-label={`Remove variable ${i + 1}`} onClick={() => onChange(rows.filter((_, n) => n !== i))}>×</button>
          </div>
          <input aria-label={`What to look for, variable ${i + 1}`} placeholder="What to look for" value={r.description} onChange={(e) => set(i, { description: e.target.value })} />
          {r.type === 'choice' && <input aria-label={`Choices of variable ${i + 1}`} placeholder="Choices, separated by commas" value={r.options} onChange={(e) => set(i, { options: e.target.value })} />}
          {['number', 'whole number'].includes(r.type) && <input aria-label={`Unit of variable ${i + 1}`} placeholder="Unit, for example years" value={r.unit} onChange={(e) => set(i, { unit: e.target.value })} />}
        </div>
      ))}
      <button type="button" className="link same" onClick={() => onChange([...rows, NEW])}>Add a variable</button>
    </>
  )
}
