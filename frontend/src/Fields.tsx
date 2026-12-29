import { useEffect, useRef, useState } from 'react'
import { Convert, type Converting } from './Convert'
import { Figure, type ReadFigure, type Reading } from './Figure'
import type { Field } from './api'

export interface Draft {
  value: string
  quote: string
  page: number | null
}

const STATUS = { empty: 'No value', check: 'To check', problem: 'Problem', verified: 'Verified', waiting: 'Yours is in', differ: 'You differ' }

export const draftOf = (f: Field): Draft => ({ value: f.value ?? '', quote: f.quote ?? '', page: f.page })

const stateOf = (f: Field) => (f.checks.length || f.status === 'differ' ? 'problem' : f.status === 'waiting' ? 'verified' : f.status)
const wordsOf = (f: Field) => (f.checks.length ? (f.status === 'verified' ? 'Verified, look again' : 'Look again') : STATUS[f.status])

interface Props {
  fields: Field[]
  openId: string | null
  drafts: Record<string, Draft>
  scanned: number[]
  canVerify: boolean
  lastQuote: { label: string; quote: string; page: number } | null
  onOpen: (id: string | null) => void
  onDraft: (field: Field, draft: Draft) => void
  onShow: (page: number) => void
  onConvert: Converting
  reading: Reading | null
  onReading: (r: Reading | null) => void
  onFigure: ReadFigure
  onVerify: (field: Field, draft: Draft, readFromScan: boolean) => Promise<string | null>
}

export function Fields({ fields, openId, ...rest }: Props) {
  const groups = [...new Set(fields.map((f) => f.outcome))]
  const groupOf = (f: Field) => (f.outcome ? `${f.outcome}: ` : '')
  return (
    <section className="fields" aria-label="Values to extract">
      <div className="beads" role="group" aria-label="All values of this paper">
        {fields.map((f) => <button key={f.id} data-state={stateOf(f)} aria-current={f.id === openId || undefined} title={`${groupOf(f)}${f.label}. ${wordsOf(f)}`} aria-label={`${groupOf(f)}${f.label}. ${wordsOf(f)}`} onClick={() => rest.onOpen(f.id)} />)}
      </div>
      {groups.map((outcome) => (
        <div key={outcome} className="group">
          {outcome && <h3 aria-level={2}>{outcome}</h3>}
          <div className="cards">
          {fields.filter((f) => f.outcome === outcome).map((f) => (
            <FieldCard key={f.id} field={f} open={f.id === openId} {...rest} />
          ))}
          </div>
        </div>
      ))}
    </section>
  )
}

function FieldCard({ field, open, drafts, scanned, canVerify, lastQuote, onOpen, onDraft, onShow, onVerify, onConvert, reading, onReading, onFigure }: { field: Field; open: boolean } & Omit<Props, 'fields' | 'openId'>) {
  const draft = drafts[field.id] ?? draftOf(field)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [readFromScan, setRead] = useState(false)
  const card = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (open) card.current?.scrollIntoView({ block: 'nearest' })
  }, [open])
  useEffect(() => setError(''), [draft.value, draft.quote, draft.page])
  useEffect(() => setRead(false), [draft.page])

  const set = (change: Partial<Draft>) => onDraft(field, { ...draft, ...change })
  const submit = async (d: Draft) => {
    setBusy(true)
    setError((await onVerify(field, d, readFromScan)) ?? '')
    setBusy(false)
  }
  const id = `f-${field.id}`
  const options = field.options ?? (field.type === 'boolean' ? ['yes', 'no'] : null)
  const changed = draft.value !== (field.value ?? '') || draft.quote !== (field.quote ?? '') || draft.page !== field.page

  return (
    <div className={`field ${open ? 'open' : ''}`} ref={card}>
      <button className="field-head" aria-expanded={open} onClick={() => onOpen(open ? null : field.id)}>
        <span className="bead" data-state={stateOf(field)} aria-hidden="true" />
        <span className="grow">{field.label}</span>
        <span className="value">{field.value}</span>
        <span className={`status ${stateOf(field)}`}>{wordsOf(field)}</span>
      </button>
      {open && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void submit(draft)
          }}
        >
          {field.description && <p className="muted">{field.description}</p>}
          {field.note && <p className={field.status === 'problem' ? 'warn' : 'muted'}>{field.note}</p>}
          {field.checks.map((c) => <p key={c} className="warn">{c}</p>)}
          {field.read_twice && field.status !== 'verified' && field.value && <p className="muted">Murph read this twice and got the same answer.</p>}
          {field.read_once && <p className="muted">Murph did not find this number in its second reading.</p>}
          {field.opinions.length > 0 && (
            <ul className="plain two-values">
              {field.opinions.map((o) => (
                <li key={o.reviewer}>
                  <div className="row"><strong className="grow">{o.reviewer}: {o.value}</strong><button type="button" onClick={() => { set({ value: o.value, quote: o.quote ?? '', page: o.page }); if (o.page) onShow(o.page) }}>Take this one</button></div>
                  {o.quote && <p className="muted">“{o.quote}” page {o.page}</p>}
                </li>
              ))}
            </ul>
          )}
          <label htmlFor={`${id}-v`}>Value{field.unit ? ` (${field.unit})` : ''}</label>
          {options ? (
            <select id={`${id}-v`} value={draft.value} onChange={(e) => set({ value: e.target.value })}>
              <option value="">Choose</option>
              {[...new Set([...options, ...(draft.value ? [draft.value] : [])])].map((o) => <option key={o}>{o}</option>)}
            </select>
          ) : (
            <input id={`${id}-v`} value={draft.value} autoComplete="off" inputMode={['integer', 'float'].includes(field.type) ? 'decimal' : 'text'} onChange={(e) => set({ value: e.target.value })} />
          )}
          <label htmlFor={`${id}-q`}>Quote from the paper</label>
          <textarea id={`${id}-q`} rows={3} value={draft.quote} placeholder="Select the sentence in the PDF" onChange={(e) => set({ quote: e.target.value })} />
          {!draft.quote && lastQuote && (
            <button type="button" className="link same" onClick={() => { set({ quote: lastQuote.quote, page: lastQuote.page }); onShow(lastQuote.page) }}>Same quote as {lastQuote.label}</button>
          )}
          <div className="row">
            <label htmlFor={`${id}-p`}>Page</label>
            <input
              id={`${id}-p`} className="short" inputMode="numeric" value={draft.page ?? ''}
              onChange={(e) => set({ page: parseInt(e.target.value, 10) || null })}
            />
            {draft.page && <button type="button" className="link" onClick={() => onShow(draft.page!)}>Show page</button>}
          </div>
          {draft.page && scanned.includes(draft.page) && (
            <label className="confirm"><input type="checkbox" checked={readFromScan} onChange={(e) => setRead(e.target.checked)} />I read this on the page. Scans can't be checked automatically.</label>
          )}
          {error && <p className="error" role="alert">{error}</p>}
          <div className="row">
            <button className="primary" disabled={busy || !canVerify || (['verified', 'waiting', 'differ'].includes(field.status) && !changed)}>
              {field.status === 'verified' ? (changed ? 'Save correction' : 'Verified') : field.status === 'differ' ? 'Save what you agreed on' : field.status === 'waiting' ? 'Replace my value' : 'Verify'}
            </button>
            <button type="button" disabled={busy || !canVerify} onClick={() => void submit({ value: 'not reported', quote: '', page: null })}>Not reported</button>
          </div>
          {!canVerify && <p className="muted">Enter your name in the panel first, so the check is recorded under it.</p>}
          {field.convertible && <Convert field={field} n={field.convertible.n} draft={draft} canVerify={canVerify} readFromScan={readFromScan} onConvert={onConvert} />}
          {field.figure && <Figure field={field} n={field.convertible?.n ?? ''} draft={draft} reading={reading} canVerify={canVerify} readFromScan={readFromScan} onReading={onReading} onRead={onFigure} />}
        </form>
      )}
    </div>
  )
}
