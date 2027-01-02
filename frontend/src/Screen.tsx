import { useEffect, useMemo, useRef, useState } from 'react'
import { api, message, type StudyRecord } from './api'
import { Marked, Why } from './Evidence'
import { Citation, Decide, decisionText, isSettled, nextOpen, RecordList, Status } from './Records'
import { LookAgain, SuggestionScores } from './LookAgain'
import { OwnCheck, OwnCheckPaper, useOwnCheck } from './OwnCheck'
import { recall, remember } from './store'
import type { ViewProps } from './Workspace'

const BLIND = 'screen-blind'
const LIKELY = 'screen-likely'
const LEARN = 20 // decisions until the order is made again
const todo = (r: StudyRecord) => (r.decision === null && !r.mine) || r.decision === 'conflict'

export function Screen({ project, itemKey, reviewerId, reload, open, panel, revision }: ViewProps) {
  const [all, setRecords] = useState<StudyRecord[] | null>(null)
  const [error, setError] = useState('')
  const [decided, setDecided] = useState(0)
  const [trail, setTrail] = useState<string[]>([])
  const [blind, setBlind] = useState(recall(BLIND) === '1' || !!project.double)
  const words = project.keywords
  const [likely, setLikely] = useState(recall(LIKELY) === '1')
  const [order, setOrder] = useState<{ ids: string[]; learned: number } | null>(null)
  const timer = useRef(0)

  useEffect(() => {
    api.screening(project.id, reviewerId).then(setRecords, (e) => setError(message(e)))
    return () => clearTimeout(timer.current)
  }, [project.id, revision, reviewerId])

  const round = Math.floor(decided / LEARN)
  const any = !!all?.length
  useEffect(() => {
    if (!likely || !any) return setOrder(null)
    api.likelyFirst(project.id, reviewerId).then(setOrder, (e) => setError(message(e)))
  }, [project.id, reviewerId, likely, any, round, revision])
  const records = useMemo(() => {
    if (!all || !order) return all
    const place = new Map(order.ids.map((id, i) => [id, i]))
    return [...all].sort((a, b) => (place.get(a.id) ?? Infinity) - (place.get(b.id) ?? Infinity) || 0)
  }, [all, order])

  const jump = useRef(false) // to the top of the new order, once, when it is turned on
  useEffect(() => {
    const top = jump.current && order && records?.find(todo)
    if (!top) return
    jump.current = false
    open(top.id, true)
  }, [order, records, open])

  const record = records && (records.find((r) => r.id === itemKey) ?? records.find(todo) ?? records[0])
  const current = record?.id
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])
  const own = useOwnCheck(project.id, 'abstract', reviewerId, records, current, open, () => { void api.screening(project.id, reviewerId).then(setRecords, (e) => setError(message(e))); void reload() })
  const page = useRef<HTMLElement>(null)
  useEffect(() => void page.current?.scrollTo(0, 0), [current])

  const done = records?.filter((r) => !todo(r)).length ?? 0
  const total = records?.length ?? 0
  const waiting = records?.filter((r) => r.mine && r.decision === null).length ?? 0
  return (
    <div className="columns with-list">
      {records && total > 0 && <RecordList records={records} current={current ?? null} todo={todo} status={decisionText} onOpen={open} />}
      <main ref={page}>
        {!own.paper && <LookAgain pid={project.id} stage="abstract" when={records} onOpen={(id) => open(id)} />}
        <OwnCheck own={own} stage="abstract" offer={done === total && !waiting} onOpen={(id) => open(id)} />
        {error && <p className="error" role="alert">{error}</p>}
        {records && !total && <div className="blank"><h2>Nothing to screen yet</h2><p>Records appear here once you have searched.</p><a className="button primary" href={`#/p/${project.id}/search`}>Search</a></div>}
        {record && own.paper && <OwnCheckPaper own={own} record={record} words={words} />}
        {record && !own.paper && (
          <article className="abstract" key={record.id}>
            <h2><Marked text={record.title || 'Untitled'} words={words} /></h2>
            <Status record={record} />
            <Citation record={record} />
            {record.abstract ? record.abstract.split(/\n+/).map((p, i) => <p key={i}><Marked text={p} words={words} /></p>) : <p className="warn">This record has no abstract. If the title isn't enough to exclude it, include it and decide from the full text.</p>}
            <Why record={record} rules={project.criteria.exclusion} words={words} ai={!blind || record.decision !== null} />
            {record.ai && record.decision === null && <label className="confirm muted"><input type="checkbox" checked={blind} onChange={(e) => { setBlind(e.target.checked); remember(BLIND, e.target.checked ? '1' : '') }} />Hide what Murph says until I have decided</label>}
            <Decide
              record={record}
              exclusion={project.criteria.exclusion}
              needReason={false}
              blocked={reviewerId ? '' : project.double ? 'Choose your name in the panel first.' : 'Enter your name in the panel first, so your decisions are recorded under it.'}
              onBack={trail.length ? () => { open(trail[trail.length - 1]); setTrail(trail.slice(0, -1)) } : null}
              onDecide={async (decision, reason, note) => {
                try {
                  const saved = await api.decide(project.id, { study_id: record.id, stage: 'abstract', decision, reason, note, reviewer_id: reviewerId, settle: isSettled(record) })
                  const updated = records.map((r) => (r.id === saved.id ? { ...r, ...saved } : r))
                  setRecords(updated)
                  setTrail([...trail, record.id])
                  setDecided(decided + 1)
                  const next = order ? updated.find(todo) : nextOpen(updated, record.id, todo) // from the top, which changes as Murph learns
                  if (next) open(next.id)
                  clearTimeout(timer.current)
                  timer.current = window.setTimeout(() => void reload(), 700) // once per burst of decisions
                  return null
                } catch (e) {
                  return message(e)
                }
              }}
            />
          </article>
        )}
      </main>
      <aside aria-label="Project status">
        {total > 0 && (
          <section aria-live="polite">
            <h2>{done < total ? `${done} of ${total} screened` : waiting ? 'You are done' : 'Screening is done'}</h2>
            <progress max={total} value={done} aria-label="Records screened" />
            {done < total && (
              <label className="confirm"><input type="checkbox" checked={likely} onChange={(e) => { jump.current = e.target.checked; setLikely(e.target.checked); remember(LIKELY, e.target.checked ? '1' : '') }} />Show the most likely papers first</label>
            )}
            {done < total && likely && <p className="muted">Sorted by {order?.learned ? 'your decisions and the protocol' : 'the words of your protocol'}, on this computer. It is only an order: papers at the end can be right too, so decide on every one.</p>}
            {done === total && waiting > 0 && <p className="muted">{waiting} {waiting === 1 ? 'paper waits' : 'papers wait'} for the other reviewer.</p>}
            {done === total && !waiting && <SuggestionScores pid={project.id} when={records} />}
            {done === total && !waiting && <a className="button next" href={`#/p/${project.id}/fulltext`}>Next: review full texts</a>}
          </section>
        )}
        {panel}
      </aside>
    </div>
  )
}
