import { useEffect, useRef, useState } from 'react'
import { message, TYPES, type AutoVariable, type Plan, type PlanCheck, type Rule, type SentencePart } from './api'
import { SETS } from './sets'
import { framework, FRAMEWORKS } from './frameworks'
import { recall, remember } from './store'

const KINDS = ['text', 'number', 'whole number', 'yes or no', 'choice']
export const NEW: AutoVariable = { name: '', type: 'text', description: '', unit: '', options: '', when: '', who: '' }
const words = (text: string) => text.split(',').map((t) => t.trim()).filter(Boolean)
const GOALS: Record<Plan['goal'], [string, string]> = {
  review: ['Search for the papers', 'Start the search'], extraction: ['Use papers I already have', 'Add my papers'], analysis: ['Enter numbers I already have', 'Enter my numbers'],
}

interface Props {
  pid: string
  plan: Plan
  check: PlanCheck
  sentence: SentencePart[]
  locked: boolean
  closed: boolean
  needName: boolean
  onChange: (p: Plan) => void
  onFramework: (id: string) => void
  onConfirm: (name: string) => Promise<void>
}

/** The plan. Everything on it can be changed where it stands. */
export function PlanCard({ pid, plan, check, sentence, locked, closed, needName, onChange, onFramework, onConfirm }: Props) {
  const about = framework(plan.framework)
  const [name, setName] = useState(recall('reviewer-name'))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState<number | null>(null)
  const card = useRef<HTMLElement>(null)
  const set = (change: Partial<Plan>) => onChange({ ...plan, ...change })
  const show = (field: string) => card.current?.querySelector<HTMLElement>(`[data-field="${field}"] .add`)?.click()
  const confirm = async () => {
    setBusy(true)
    setError('')
    try {
      if (needName) remember('reviewer-name', name.trim())
      await onConfirm(needName ? name.trim() : '')
    } catch (e) {
      setError(message(e))
      setBusy(false)
    }
  }
  const editing = open !== null ? plan.variables[open] : undefined
  const change = (v: Partial<AutoVariable>) => set({ variables: plan.variables.map((r, n) => (n === open ? { ...r, ...v } : r)) })
  return (
    <section className="plan" ref={card} aria-label="The plan" inert={locked || undefined}>
      <div>
        <FrameworkMenu id={plan.framework} onPick={onFramework} />
        <p className="sentence">{sentence.map((s, i) => s.field ? <button key={i} type="button" data-missing={s.missing || undefined} title={`Change ${s.text}`} onClick={() => show(s.field!)}>{s.text}<sup>{s.letter}</sup></button> : <span key={i}>{s.text}</span>)}</p>
      </div>
      {!closed && plan.goal !== 'analysis' && <Ready plan={plan} check={check} onOpen={(field) => set({ open: [...plan.open, field] })} onFill={show} />}
      {check.stop && <p className="notice">{check.stop}</p>}
      <div className="parts">
        {about.elements.map((e) => (
          <div className="part-row" key={e.field} data-field={e.field}>
            <b aria-hidden="true">{e.letter}</b>
            <span>{e.label}{!about.searched.includes(e.field) && plan.goal === 'review' && <small>Not in the search</small>}</span>
            <Chips label={e.label} items={words(plan.elements[e.field] ?? '')} onChange={(items) => set({ elements: { ...plan.elements, [e.field]: items.join(', ') } })} />
          </div>
        ))}
        {plan.goal === 'review' && (
          <div className="part-row">
            <b />
            <span>Published</span>
            <div className="years">
              <Year label="Published from" none="any year" value={plan.start_year} onChange={(start_year) => set({ start_year })} /> to <Year label="Published to" none="now" value={plan.end_year} onChange={(end_year) => set({ end_year })} />
            </div>
          </div>
        )}
      </div>
      {plan.goal !== 'analysis' && (
        <div className="rules">
          <Rules title="Include if" kind="yes" rows={plan.inclusion} onChange={(inclusion) => set({ inclusion })} />
          <Rules title="Exclude if" kind="no" rows={plan.exclusion} onChange={(exclusion) => set({ exclusion })} />
        </div>
      )}
      {check.pools ? (
        <div>
          <h3 aria-level={2}>Results to pool</h3>
          {plan.outcomes.map((o, i) => {
            const outcome = (c: object) => set({ outcomes: plan.outcomes.map((r, n) => (n === i ? { ...r, ...c } : r)) })
            return (
              <div className="pool" key={i}>
                <input className="inline" aria-label={`Result ${i + 1}`} value={o.name} onChange={(e) => outcome({ name: e.target.value })} />
                <select aria-label={`Type of result ${i + 1}`} value={o.type} onChange={(e) => outcome({ type: e.target.value })}>{Object.entries(TYPES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
                <button className="x" aria-label={`Remove ${o.name}`} onClick={() => set({ outcomes: plan.outcomes.filter((_, n) => n !== i) })}>×</button>
              </div>
            )
          })}
          <Adder label="Add a result" onAdd={(n) => set({ outcomes: [...plan.outcomes, { name: n, type: about.single ? 'proportion' : 'binary' }] })} />
        </div>
      ) : !check.stop && <p className="muted">Studies of this kind are described and compared, not pooled into one number.</p>}
      {plan.goal !== 'analysis' && (
        <div>
          <h3 aria-level={2}>Collected from each paper <span className="muted">Click one to change it</span></h3>
          <Chips label="variable" items={plan.variables.map((v) => v.name)} current={open} onOpen={(i) => setOpen(open === i ? null : i)} onChange={(names) => {
            setOpen(null)
            set({ variables: names.map((n) => plan.variables.find((v) => v.name === n) ?? { ...NEW, name: n }) })
          }} />
          <Sets taken={plan.variables} onAdd={(rows) => set({ variables: [...plan.variables, ...rows] })} />
          {editing && (
            <div className="editor">
              <div className="pair"><label>Name<input value={editing.name} onChange={(e) => change({ name: e.target.value })} /></label>
                <label>Type<select value={editing.type} onChange={(e) => change({ type: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label></div>
              <label>What to look for<input value={editing.description} onChange={(e) => change({ description: e.target.value })} /></label>
              {editing.type === 'choice' && <label>Choices, with commas between them<input value={editing.options} onChange={(e) => change({ options: e.target.value })} /></label>}
              {['number', 'whole number'].includes(editing.type) && <label>Unit<input placeholder="for example years" value={editing.unit} onChange={(e) => change({ unit: e.target.value })} /></label>}
              <Where row={editing} onChange={change} />
              <div><button onClick={() => setOpen(null)}>Done</button></div>
            </div>
          )}
        </div>
      )}
      {closed ? <p className="muted">You confirmed this plan. Changes are made in the <a href={`#/p/${pid}/protocol`}>protocol</a>, which keeps every version.</p> : (
        <form className="end" onSubmit={(e) => { e.preventDefault(); void confirm() }}>
          <div className="pair">
            <label>Next<select value={plan.goal} onChange={(e) => set({ goal: e.target.value as Plan['goal'] })}>{Object.entries(GOALS).map(([id, [label]]) => <option key={id} value={id}>{label}</option>)}</select></label>
            {needName && <label>Your name, recorded with your decisions<input required autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} /></label>}
          </div>
          <div className="row"><button className="primary" disabled={busy}>{GOALS[plan.goal][1]}</button><span className="muted">{plan.goal === 'review' ? 'Next you check the search. Nothing is searched before that.' : 'You can change the plan later in the protocol.'}</span></div>
          {error && <p className="error" role="alert">{error}</p>}
        </form>
      )}
    </section>
  )
}

/** Whether the plan is complete. Worked out by rules, so it does not depend on the AI. */
function Ready({ plan, check, onOpen, onFill }: { plan: Plan; check: PlanCheck; onOpen: (field: string) => void; onFill: (field: string) => void }) {
  const search = plan.goal === 'review'
  const clash = check.points.filter((p) => p.state === 'conflict')
  const missing = search ? check.points.filter((p) => p.state === 'missing' && p.required) : []
  const open = check.points.filter((p) => p.state === 'open').map((p) => p.label.toLowerCase())
  const stops = clash.length + missing.length
  return (
    <section className="ready" aria-label="Is the plan complete?" aria-live="polite">
      <p><i className="bead" data-state={stops ? 'check' : 'verified'} /><strong>{stops ? (search ? 'Not ready to search' : 'Not ready') : search ? 'Ready to search' : 'Ready'}</strong>
        <span className="muted">{[clash.length && `${clash.length} ${clash.length === 1 ? 'contradiction' : 'contradictions'}`, missing.length && `${missing.length} of ${check.essential} essential points open`, !stops && 'All essential points are settled'].filter(Boolean).join(', ')}</span></p>
      {clash.map((p) => <p className="error" key={p.text}>{p.text} Change one of them below.</p>)}
      {missing.map((p) => (
        <div className="row" key={p.field}><span className="grow">{p.label} is not set.</span>
          <button type="button" onClick={() => onFill(p.field)}>Fill it in</button><button type="button" onClick={() => onOpen(p.field)}>Any {p.label.toLowerCase()}</button></div>
      ))}
      {check.points.filter((p) => p.state === 'suggested').map((p) => <p className="muted" key={p.label}>{p.label}: {p.text}.</p>)}
      {(open.length > 0 || check.added > 0) && <p className="muted">{open.length > 0 && `Left open: ${open.join(', ')}. `}{check.added > 0 && `DALIL suggested ${check.added} of the rules below. Going on approves them.`}</p>}
    </section>
  )
}

function FrameworkMenu({ id, onPick }: { id: string; onPick: (id: string) => void }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: Event) => { if (e instanceof KeyboardEvent ? e.key === 'Escape' : !box.current?.contains(e.target as Node)) setOpen(false) }
    addEventListener('pointerdown', close)
    addEventListener('keydown', close)
    return () => { removeEventListener('pointerdown', close); removeEventListener('keydown', close) }
  }, [open])
  const now = framework(id)
  return (
    <div className="framework" ref={box}>
      <button type="button" className="pick" aria-expanded={open} aria-label={`${now.name}. Change the framework`} onClick={() => setOpen(!open)}>{now.name}<svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M2.500 4.500L6 8l3.500-3.500" /></svg></button>
      <span className="muted">{now.about}</span>
      {open && <ul className="menu">{FRAMEWORKS.map((f) => <li key={f.id}><button type="button" aria-current={f.id === id || undefined} onClick={() => { setOpen(false); if (f.id !== id) onPick(f.id) }}><b>{f.name}</b><span>{f.ask}</span></button></li>)}</ul>}
    </div>
  )
}

interface ChipsProps {
  label: string
  items: string[]
  onChange: (items: string[]) => void
  onOpen?: (index: number) => void
  current?: number | null
}

export function Chips({ label, items, onChange, onOpen, current }: ChipsProps) {
  return (
    <div className="chips">
      {items.map((t, i) => (
        <span className="chip" key={`${t}${i}`} data-current={current === i || undefined}>
          {onOpen ? <button type="button" onClick={() => onOpen(i)}>{t}</button> : t}
          <button type="button" className="x" aria-label={`Remove ${t}`} onClick={() => onChange(items.filter((_, n) => n !== i))}>×</button>
        </span>
      ))}
      <Adder label="Add" about={label} onAdd={(text) => {
        const now = items.map((t) => t.toLowerCase())
        const fresh = words(text).filter((t, i, all) => !now.includes(t.toLowerCase()) && all.indexOf(t) === i)
        if (fresh.length) onChange([...items, ...fresh])
      }} />
    </div>
  )
}

/** A dashed chip that turns into a text box. Enter adds and stays, so several can be typed in a row. */
export function Adder({ label, about, onAdd }: { label: string; about?: string; onAdd: (text: string) => void }) {
  const [text, setText] = useState<string | null>(null)
  const add = (stay: boolean) => {
    if (text?.trim()) onAdd(text.trim())
    setText(stay && text?.trim() ? '' : null)
  }
  if (text === null) return <button type="button" className="add" aria-label={about ? `${label}: ${about}` : undefined} onClick={() => setText('')}>+ {label}</button>
  return <input className="adding" autoFocus aria-label={about ? `${label}: ${about}` : label} value={text} onChange={(e) => setText(e.target.value)} onBlur={() => add(false)} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(true) } else if (e.key === 'Escape') setText(null) }} />
}

function Year({ label, none, value, onChange }: { label: string; none: string; value: number | null; onChange: (y: number | null) => void }) {
  const [text, setText] = useState(value ? String(value) : '')
  useEffect(() => setText(value ? String(value) : ''), [value])
  return <input className="year" aria-label={label} inputMode="numeric" maxLength={4} placeholder={none} value={text} onChange={(e) => {
    const t = e.target.value.replace(/\D/g, '')
    setText(t)
    if (!t || t.length === 4) onChange(t ? Number(t) : null)
  }} onBlur={() => setText(value ? String(value) : '')} />
}

function Rules({ title, kind, rows, onChange }: { title: string; kind: 'yes' | 'no'; rows: Rule[]; onChange: (rows: Rule[]) => void }) {
  return (
    <div>
      <h3 aria-level={2}>{title}</h3>
      <ul className={`marks ${kind}`}>
        {rows.map((r, i) => (
          <li key={i}>
            <textarea className="inline" rows={1} aria-label={`${title}, rule ${i + 1}`} value={r.text} aria-describedby={r.added ? `by-dalil-${kind}-${i}` : undefined} onChange={(e) => onChange(rows.map((x, n) => (n === i ? { text: e.target.value.replace(/\n/g, ' ') } : x)))} />
            {r.added && <small className="by-dalil" id={`by-dalil-${kind}-${i}`} title="You did not write this. Change or remove it if it is not right.">suggested</small>}
            <button type="button" className="x" aria-label={`Remove ${r.text}`} onClick={() => onChange(rows.filter((_, n) => n !== i))}>×</button>
          </li>
        ))}
      </ul>
      <Adder label="Add a rule" about={title} onAdd={(text) => onChange([...rows, { text }])} />
    </div>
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
          <Where row={r} onChange={(c) => set(i, c)} />
        </div>
      ))}
      <button type="button" className="link same" onClick={() => onChange([...rows, NEW])}>Add a variable</button>
      <Sets taken={rows} onAdd={(more) => onChange([...rows.filter((r) => r.name.trim()), ...more])} />
    </>
  )
}

const WHO = [['', 'Whole study'], ['each group', 'Treatment and control, separately'], ['treatment group', 'Treatment group only'], ['control group', 'Control group only']]

/** Papers give the same measure for several groups and times. This says which one is meant. */
function Where({ row, onChange }: { row: AutoVariable; onChange: (c: Partial<AutoVariable>) => void }) {
  return (
    <div className="pair">
      <label>For whom<select value={row.who ?? ''} onChange={(e) => onChange({ who: e.target.value })}>{WHO.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
      <label>Time point<input placeholder="for example 12 weeks" value={row.when ?? ''} onChange={(e) => onChange({ when: e.target.value })} /></label>
    </div>
  )
}

function Sets({ taken, onAdd }: { taken: AutoVariable[]; onAdd: (rows: AutoVariable[]) => void }) {
  const names = taken.map((t) => t.name.toLowerCase())
  const left = SETS.map((s) => ({ ...s, rows: s.rows.filter((r) => !names.includes(r.name.toLowerCase())) })).filter((s) => s.rows.length)
  if (!left.length) return null
  return (
    <div className="sets">
      <span className="muted">Ready-made sets:</span>
      {left.map((s) => <button type="button" className="add" key={s.name} title={s.rows.map((r) => r.name).join(', ')} onClick={() => onAdd(s.rows)}>+ {s.name}</button>)}
    </div>
  )
}
