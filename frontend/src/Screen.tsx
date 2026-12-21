import { useEffect, useRef, useState } from 'react'
import { api, message, type StudyRecord } from './api'
import { Citation, Criteria, Decide, decisionText, nextOpen, RecordList, Suggestion } from './Records'
import type { ViewProps } from './Workspace'

const todo = (r: StudyRecord) => r.decision === null

export function Screen({ project, itemKey, reviewerId, reload, open, panel, revision }: ViewProps) {
  const [records, setRecords] = useState<StudyRecord[] | null>(null)
  const [error, setError] = useState('')
  const [trail, setTrail] = useState<string[]>([])
  const timer = useRef(0)

  useEffect(() => {
    api.screening(project.id).then(setRecords, (e) => setError(message(e)))
    return () => clearTimeout(timer.current)
  }, [project.id, revision])

  const record = records && (records.find((r) => r.id === itemKey) ?? records.find(todo) ?? records[0])
  const current = record?.id
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])
  const page = useRef<HTMLElement>(null)
  useEffect(() => void page.current?.scrollTo(0, 0), [current])

  const done = records?.filter((r) => !todo(r)).length ?? 0
  const total = records?.length ?? 0
  return (
    <div className="columns with-list">
      {records && total > 0 && <RecordList records={records} current={current ?? null} todo={todo} status={decisionText} onOpen={open} />}
      <main ref={page}>
        {error && <p className="error" role="alert">{error}</p>}
        {records && !total && <div className="blank"><h2>Nothing to screen yet</h2><p>Records appear here once you have searched.</p><a className="button primary" href={`#/p/${project.id}/search`}>Search</a></div>}
        {record && (
          <article className="abstract" key={record.id}>
            <h2>{record.title || 'Untitled'}</h2>
            <Citation record={record} />
            {record.abstract ? record.abstract.split(/\n+/).map((p, i) => <p key={i}>{p}</p>) : <p className="warn">This record has no abstract. If the title isn't enough to exclude it, include it and decide from the full text.</p>}
            <Suggestion record={record} />
            <Decide
              record={record}
              exclusion={project.criteria.exclusion}
              needReason={false}
              blocked={reviewerId ? '' : 'Enter your name in the panel first, so your decisions are recorded under it.'}
              onBack={trail.length ? () => { open(trail[trail.length - 1]); setTrail(trail.slice(0, -1)) } : null}
              onDecide={async (decision, reason, note) => {
                try {
                  const saved = await api.decide(project.id, { study_id: record.id, stage: 'abstract', decision, reason, note, reviewer_id: reviewerId })
                  const updated = records.map((r) => (r.id === saved.id ? saved : r))
                  setRecords(updated)
                  setTrail([...trail, record.id])
                  const next = nextOpen(updated, record.id, todo)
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
            <h2>{done === total ? 'Screening is done' : `${done} of ${total} screened`}</h2>
            <progress max={total} value={done} aria-label="Records screened" />
            {done === total && <a className="button next" href={`#/p/${project.id}/fulltext`}>Next: review full texts</a>}
          </section>
        )}
        <Criteria title="Include if" items={project.criteria.inclusion} />
        {panel}
      </aside>
    </div>
  )
}
