import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { api, message, type FullText } from './api'
import { Why } from './Evidence'
import { Citation, Decide, decisionText, nextOpen, RecordList } from './Records'
import { Upload } from './Upload'
import type { ViewProps } from './Workspace'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))

const todo = (r: FullText) => r.decision === null && r.retrieval !== 'not_retrieved'
const status = (r: FullText) =>
  decisionText(r) || (r.retrieval === 'not_retrieved' ? 'Not retrieved' : r.retrieval === 'retrieved' ? 'To decide' : 'Needs PDF')

export function FullTextReview({ project, itemKey, reviewerId, reload, open, panel }: ViewProps) {
  const [records, setRecords] = useState<FullText[] | null>(null)
  const [error, setError] = useState('')
  const [trail, setTrail] = useState<string[]>([])
  const load = useCallback(async () => {
    try {
      const list = await api.fulltext(project.id)
      setRecords(list)
      return list
    } catch (e) {
      setError(message(e))
      return null
    }
  }, [project.id])
  useEffect(() => void load(), [load])

  const record = records && (records.find((r) => r.id === itemKey) ?? records.find((r) => todo(r) && r.has_pdf) ?? records.find(todo) ?? records[0])
  const current = record?.id
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])

  const refresh = async () => {
    void reload()
    return load()
  }
  const total = records?.length ?? 0
  const left = records?.filter(todo).length ?? 0
  return (
    <div className="columns with-list">
      {records && total > 0 && <RecordList records={records} current={current ?? null} todo={todo} status={status} onOpen={open} />}
      <main>
        {error && <p className="error" role="alert">{error}</p>}
        {records && !total && <div className="blank"><h2>No papers to review yet</h2><p>Papers appear here when you include them in screening.</p></div>}
        {record && (
          <div className="paper-review" key={record.id}>
            <div>
              <h2>{record.title || 'Untitled'}</h2>
              <Citation record={record} />
            </div>
            {record.decision && <Why record={record} rules={project.criteria.exclusion} words={project.keywords} ai />}
            {record.retrieval === 'retrieved' ? (
              <Decide
                record={record}
                exclusion={project.criteria.exclusion}
                needReason
                blocked={reviewerId ? '' : 'Enter your name in the panel first, so your decisions are recorded under it.'}
                onBack={trail.length ? () => { open(trail[trail.length - 1]); setTrail(trail.slice(0, -1)) } : null}
                onDecide={async (decision, reason, note) => {
                  try {
                    await api.decide(project.id, { study_id: record.id, stage: 'fulltext', decision, reason, note, reviewer_id: reviewerId })
                    const updated = await refresh()
                    setTrail([...trail, record.id])
                    const next = updated && nextOpen(updated, record.id, todo)
                    if (next) open(next.id)
                    return null
                  } catch (e) {
                    return message(e)
                  }
                }}
              />
            ) : (
              <Retrieve pid={project.id} record={record} onDone={refresh} />
            )}
            {record.has_pdf && record.report ? (
              <Suspense fallback={<section className="pdf" />}><Reader url={api.pdfUrl(project.id, record.report)} /></Suspense>
            ) : (
              record.retrieval === 'retrieved' && <Upload label="Add the PDF" pid={project.id} studyId={record.id} onDone={() => void refresh()} />
            )}
          </div>
        )}
      </main>
      <aside aria-label="Project status">
        {total > 0 && (
          <section aria-live="polite">
            <h2>{left ? `${total - left} of ${total} papers settled` : 'Full-text review is done'}</h2>
            <progress max={total} value={total - left} aria-label="Papers settled" />
            {!left && <a className="button next" href={`#/p/${project.id}/extract`}>Next: extract the values</a>}
          </section>
        )}
        {records?.some((r) => todo(r) && !r.has_pdf) && <a className="button next" href={`#/p/${project.id}/pdfs`}>Add many PDFs at once</a>}
        {panel}
      </aside>
    </div>
  )
}

function Reader({ url }: { url: string }) {
  const [page, setPage] = useState(1)
  return <PdfPane url={url} page={page} onPage={setPage} quote={null} scanned={false} target={null} onUseQuote={() => {}} />
}

function Retrieve({ pid, record, onDone }: { pid: string; record: FullText; onDone: () => Promise<unknown> }) {
  const [reason, setReason] = useState(record.retrieval_reason ?? '')
  const [error, setError] = useState('')
  const save = (status: string, why = '') => api.retrieval(pid, record.id, status, why).then(onDone, (e) => setError(message(e)))
  const missing = record.retrieval === 'not_retrieved'
  return (
    <section className="retrieve">
      <h3>{missing ? `Not retrieved: ${record.retrieval_reason}` : 'Add the full text to decide'}</h3>
      <div className="row">
        <Upload label="Add the PDF" primary pid={pid} studyId={record.id} onDone={() => void onDone()} />
        <button onClick={() => void save('retrieved')}>I have it on paper</button>
      </div>
      {!missing && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); void save('not_retrieved', reason) }}>
          <input className="grow" aria-label="Why it could not be retrieved" placeholder="Couldn't get it? Say why, for example: no library access" value={reason} onChange={(e) => setReason(e.target.value)} />
          <button>Mark as not retrieved</button>
        </form>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
