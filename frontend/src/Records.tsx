import { useEffect, useMemo, useRef, useState } from 'react'
import type { Criterion, StudyRecord, Verdict } from './api'
import { Verdicts } from './Evidence'
import { useShows } from './seen'

const DECISION = { include: 'Included', exclude: 'Excluded', uncertain: 'Unsure', conflict: 'Disagreement' }

export const decisionText = (r: StudyRecord) => (r.decision ? DECISION[r.decision] : r.mine ? 'Waits for the other' : '')

/** Records left to decide, starting after the current one. */
export function nextOpen<T extends StudyRecord>(records: T[], id: string | null, open: (r: T) => boolean): T | undefined {
  const at = records.findIndex((r) => r.id === id)
  return [...records.slice(at + 1), ...records.slice(0, at + 1)].find(open)
}

interface ListProps<T> {
  records: T[]
  current: string | null
  todo: (r: T) => boolean
  status: (r: T) => string
  onOpen: (id: string) => void
}

export function RecordList<T extends StudyRecord>({ records, current, todo, status, onOpen }: ListProps<T>) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const list = useRef<HTMLUListElement>(null)
  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    return records.filter(
      (r) =>
        (filter === 'all' || (filter === 'todo' ? todo(r) : r.decision === filter)) &&
        words.every((w) => `${r.title} ${r.authors.join(' ')} ${r.year} ${r.abstract}`.toLowerCase().includes(w)),
    )
  }, [records, filter, search, todo])
  useEffect(() => {
    list.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' })
  }, [current])
  useShows({ filter: [filter !== 'all' && { todo: 'To decide', include: 'Included', uncertain: 'Unsure', exclude: 'Excluded', conflict: 'Disagreement' }[filter], search && `“${search}”`].filter(Boolean).join(', ') })
  const count = (value: string) => records.filter((r) => (value === 'todo' ? todo(r) : r.decision === value)).length
  return (
    <section className="records" aria-label="Records">
      <input type="search" aria-label="Search records" placeholder="Search" value={search} onChange={(e) => setSearch(e.target.value)} />
      <div className="chips" role="group" aria-label="Show">
        {[['all', 'All'], ['todo', 'To decide'], ...Object.entries(DECISION)].map(([value, name]) =>
          value === 'conflict' && !count(value) ? null : <button key={value} aria-pressed={filter === value} onClick={() => setFilter(value)}>{name} {value === 'all' ? records.length : count(value)}</button>,
        )}
      </div>
      <ul ref={list}>
        {shown.map((r) => (
          <li key={r.id}>
            <button aria-current={r.id === current || undefined} onClick={() => onOpen(r.id)}>
              <i className="bead" data-verdict={r.decision ?? undefined} />
              <span className="record-title">{r.title || 'Untitled'}</span>
              <span className="muted">{[r.authors[0]?.split(',')[0], r.year, status(r)].filter(Boolean).join(' · ')}<Status record={r} short /></span>
            </button>
          </li>
        ))}
      </ul>
      {!shown.length && <p className="muted">No records match.</p>}
    </section>
  )
}

/** A retracted paper and a preprint are told apart from the others. Neither is decided by it. */
export function Status({ record: r, short }: { record: StudyRecord; short?: boolean }) {
  if (!r.retracted?.length && !r.preprint && !r.orders?.length && !r.trial) return null
  return (
    <span className="tags">
      {!!r.retracted?.length && <span className="tag" data-alert>Retracted{!short && `, according to ${r.retracted.join(' and ')}`}</span>}
      {!!r.orders?.length && <span className="tag" data-alert title={r.orders.join('\n')}>{short ? 'Speaks to an AI' : `Contains text that gives orders to an AI: “${r.orders[0]}”. Judge this paper yourself.`}</span>}
      {r.trial && <span className="tag" title="From a register of trials, not a paper">{short ? 'Registered trial' : ['Registered trial', r.trial.status, r.trial.results ? 'results posted' : 'no results posted'].filter(Boolean).join(' · ')}</span>}
      {r.preprint && <span className="tag" title="No journal has checked it yet">{short ? 'Preprint' : 'Preprint, not checked by a journal yet'}</span>}
    </span>
  )
}

export function Citation({ record: r }: { record: StudyRecord }) {
  const authors = r.authors.length > 4 ? `${r.authors.slice(0, 3).join(', ')} and ${r.authors.length - 3} more` : r.authors.join(', ')
  return (
    <div className="citation muted">
      <p>{[authors, r.journal, r.year].filter(Boolean).join('. ')}</p>
      <p className="row">
        {r.doi && <a href={`https://doi.org/${encodeURI(r.doi)}`} target="_blank" rel="noreferrer">Open by DOI</a>}
        {r.trial?.url && <a href={r.trial.url} target="_blank" rel="noreferrer">Open {r.trial.id}</a>}
        {r.pmid && <a href={`https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(r.pmid)}/`} target="_blank" rel="noreferrer">Open in PubMed</a>}
      </p>
    </div>
  )
}

/** A decision on this record ends a disagreement, or replaces the one that ended it. */
export const isSettled = (r: StudyRecord) => r.decision === 'conflict' || r.final

interface DecideProps {
  record: StudyRecord
  exclusion: Criterion[]
  needReason: boolean
  blocked: string
  onDecide: (decision: Verdict, reason: string | null, note: string) => Promise<string | null>
  onBack: (() => void) | null
}

/** Decision buttons with keyboard shortcuts: I, U, E, and 1 to 9 for exclusion reasons. */
export function Decide({ record, exclusion, needReason, blocked, onDecide, onBack }: DecideProps) {
  const [error, setError] = useState('')
  const [note, setNote] = useState(record.decision === 'conflict' ? '' : (record.note ?? '')) // the note of one reviewer is not that of the final decision
  const [own, setOwn] = useState(exclusion.length ? '' : (record.reason ?? ''))
  const busy = useRef(false)
  const decide = async (decision: Verdict, reason: string | null = null) => {
    if (busy.current || blocked) return
    busy.current = true
    setError((await onDecide(decision, reason, note)) ?? '')
    busy.current = false
  }
  const freeReason = needReason && !exclusion.length
  const settling = isSettled(record)

  const keys = useRef<(e: KeyboardEvent) => void>(() => {})
  keys.current = (e) => {
    const typing = (e.target as HTMLElement).closest?.('input, textarea, select')
    if (typing || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return
    const key = e.key.toLowerCase()
    const reason = exclusion[Number(key) - 1]
    if (key === 'i') void decide('include')
    else if (key === 'u' && !settling) void decide('uncertain')
    else if (key === 'e' && !needReason) void decide('exclude')
    else if (key === 'b' && onBack) onBack()
    else if (reason && Number(key) <= 9) void decide('exclude', reason.code)
    else return
    e.preventDefault()
  }
  useEffect(() => {
    const listen = (e: KeyboardEvent) => keys.current(e)
    addEventListener('keydown', listen)
    return () => removeEventListener('keydown', listen)
  }, [])

  const pressed = (d: Verdict, reason?: string) => record.decision === d && (reason === undefined || record.reason === reason)
  return (
    <section className="decide" aria-label="Decision">
      {record.mine && record.decision === null && <p className="muted">Your decision is saved. It opens together with the one of the other reviewer. Until then you can decide again, and the new decision counts.</p>}
      {settling && (
        <div className="opinions">
          <p className={record.final ? 'muted' : 'warn'}>{record.final ? 'The reviewers disagreed, and it was settled. A new choice here replaces the final one.' : 'The reviewers disagree. Talk it over, then choose here. Your choice ends the disagreement, and both decisions stay in the history.'}</p>
          <ul>{record.opinions.map((o, i) => (
            <li key={i}><strong>{o.reviewer}</strong>: {DECISION[o.decision]}{o.reason && `, ${exclusion.find((c) => c.code === o.reason)?.text ?? o.reason}`}{o.note && <span className="muted"> “{o.note}”</span>}</li>
          ))}</ul>
        </div>
      )}
      <div className="row">
        <Verdicts keys label={settling ? 'Final decision' : 'Decision'} value={record.decision} disabled={!!blocked} only={settling ? (needReason ? ['include'] : ['include', 'exclude']) : needReason ? ['include', 'uncertain'] : undefined} onChoose={(v) => void decide(v)} />
        {onBack && <button className="link" onClick={onBack}>Back to the last one <kbd>B</kbd></button>}
      </div>
      {exclusion.length > 0 && (
        <div className="reasons">
          <span className="muted">Reason to exclude:</span>
          {exclusion.map((c, i) => (
            <button key={c.code} disabled={!!blocked} aria-pressed={pressed('exclude', c.code)} onClick={() => void decide('exclude', c.code)}>
              {i < 9 && <kbd>{i + 1}</kbd>}<span>{c.text}</span>
            </button>
          ))}
        </div>
      )}
      {freeReason && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); void decide('exclude', own) }}>
          <input className="grow" aria-label="Reason for excluding" placeholder="Reason for excluding" value={own} onChange={(e) => setOwn(e.target.value)} />
          <button disabled={!!blocked}>Exclude</button>
        </form>
      )}
      <input aria-label="Note" placeholder="Note (optional), saved with your decision" value={note} onChange={(e) => setNote(e.target.value)} />
      {blocked && <p className="muted">{blocked}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
