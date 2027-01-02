import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, message, type FullText, type Job } from './api'
import { Marked, Why } from './Evidence'
import { CriteriaCheck } from './CriteriaCheck'
import { LookAgain, SuggestionScores } from './LookAgain'
import { FreePdfs } from './FreePdfs'
import { OwnCheck, OwnCheckPaper, useOwnCheck } from './OwnCheck'
import { Expand } from './icons'
import { Reader } from './Reader'
import { Citation, Decide, decisionText, isSettled, nextOpen, Status } from './Records'
import { Upload } from './Upload'
import type { ViewProps } from './Workspace'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))

const todo = (r: FullText) => ((r.decision === null && !r.mine) || r.decision === 'conflict') && r.retrieval !== 'not_retrieved'
const FILTERS: [string, string, (r: FullText) => boolean][] = [
  ['all', 'All', () => true], ['todo', 'To decide', todo], ['include', 'Included', (r) => r.decision === 'include'], ['uncertain', 'Unsure', (r) => r.decision === 'uncertain'],
  ['exclude', 'Excluded', (r) => r.decision === 'exclude'], ['nopdf', 'Needs PDF', (r) => !r.has_pdf && r.retrieval !== 'not_retrieved' && r.decision !== 'exclude'],
]
const VERDICT: Record<string, string> = { include: 'include', uncertain: 'screened', exclude: 'exclude' }

interface Props extends ViewProps {
  /** Shown above the paper: what Murph is doing, and what it can do */
  top?: React.ReactNode
  job?: Job
  onChanged?: () => Promise<unknown>
}

/** The papers on the left, the abstract and the decision in the middle, the PDF on the right. */
export function FullTextReview({ project, itemKey, reviewerId, reload, open, panel, top, job, onChanged, revision, tips, agreed, preparing, refreshAdvice }: Props) {
  const [records, setRecords] = useState<FullText[] | null>(null)
  const [error, setError] = useState('')
  const [trail, setTrail] = useState<string[]>([])
  const [side, setSide] = useState<'pdf' | 'panel' | null>(reviewerId ? 'pdf' : 'panel')
  const [full, setFull] = useState(false)
  const [target, setTarget] = useState<{ page: number; quote: string } | null>(null)
  const [version, setVersion] = useState(0) // a changed PDF keeps its address
  const load = useCallback(() => api.fulltext(project.id, reviewerId).then((list) => { setRecords(list); setError('') }, (e) => setError(message(e))), [project.id, reviewerId])
  useEffect(() => void load(), [load, revision])
  useEffect(() => {
    if (!full) return
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setFull(false) }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [full])

  const record = records && (records.find((r) => r.id === itemKey) ?? records.find((r) => todo(r) && r.has_pdf) ?? records.find(todo) ?? records[0])
  const current = record?.id
  useEffect(() => setTarget(null), [current])
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])

  const after = useCallback(async () => { await Promise.all([load(), reload(), onChanged?.()]) }, [load, reload, onChanged])
  const own = useOwnCheck(project.id, 'fulltext', reviewerId, records, current, (id) => { open(id); setSide('pdf') }, () => void after())
  const total = records?.length ?? 0
  const left = records?.filter((r) => todo(r) || (r.mine && r.decision === null)).length ?? 0
  const url = record?.has_pdf && record.report ? `${api.pdfUrl(project.id, record.report)}${version ? `?v=${version}` : ''}` : null
  return (
    <div className="desk" data-side={side ?? undefined}>
      {records && total > 0 && <PaperList records={records} current={current ?? null} job={job} onOpen={open} />}
      <main>
        {top ?? <FreePdfs pid={project.id} onFound={after} revision={revision} />}
        {!own.paper && <LookAgain pid={project.id} stage="fulltext" when={records} onOpen={(id) => open(id)} />}
        <OwnCheck own={own} stage="fulltext" offer={total > 0 && !left} onOpen={(id) => open(id)} />
        {error && <p className="error" role="alert">{error}</p>}
        {!records && !error && <p className="muted">Loading…</p>}
        {records && !total && <div className="blank"><h2>No papers to review yet</h2><p>Papers appear here when you include them in screening.</p></div>}
        {record && own.paper && <OwnCheckPaper own={own} record={record} words={project.keywords} fulltext />}
        {record && !own.paper && (
          <article className="paper-review" key={record.id}>
            <div>
              <h2>{record.title || 'Untitled'}</h2>
              <Status record={record} />
              <Citation record={record} />
            </div>
            <div className="row">
              {record.has_pdf ? <>
                {side === 'panel' && <button onClick={() => setSide('pdf')}>Show the PDF</button>}
                <Upload icon label="Change the PDF" pid={project.id} studyId={record.id} onDone={() => { setVersion(Date.now()); void after() }} />
                <span className="muted">{record.read ? 'Read by Murph' : ''}</span>
              </> : record.retrieval === 'retrieved' && <Upload label="Add the PDF" primary pid={project.id} studyId={record.id} onDone={() => { setSide('pdf'); void after() }} />}
            </div>
            {record.failed && !record.read && <p className="warn">{record.failed} <a href={`#/p/${project.id}/extract/${record.report}`}>Fill in the values by hand</a></p>}
            <section className="abstract-box" aria-label="Abstract">
              {record.abstract ? <p><Marked text={record.abstract} words={project.keywords} /></p> : <p className="muted">There is no abstract.</p>}
            </section>
            <CriteriaCheck
              key={`check ${record.id}`} project={project} record={record} waiting={records!.filter((r) => todo(r) && r.has_pdf && (!r.checked || r.checked.old || r.checked.again)).length}
              ai={project.ai.ready && !project.double ? { name: project.ai.name, agreed, preparing: preparing || !!job?.running, onStart: () => { refreshAdvice(); void onChanged?.() } } : null}
              onShow={(at) => { setTarget(at); setSide('pdf') }}
            />
            {record.retrieval === 'retrieved' ? (
              <Decide
                record={record}
                exclusion={project.criteria.exclusion}
                needReason
                blocked={reviewerId ? '' : project.double ? 'Choose your name under Overview first.' : 'Enter your name under Overview first, so your decisions are recorded under it.'}
                onBack={trail.length ? () => { open(trail[trail.length - 1]); setTrail(trail.slice(0, -1)) } : null}
                onDecide={async (decision, reason, note) => {
                  try {
                    const saved = await api.decide(project.id, { study_id: record.id, stage: 'fulltext', decision, reason, note, reviewer_id: reviewerId, settle: isSettled(record) })
                    const updated = records!.map((r) => (r.id === record.id ? { ...r, ...saved } : r))
                    setRecords(updated)
                    setTrail([...trail, record.id])
                    const next = nextOpen(updated, record.id, todo)
                    if (next) open(next.id)
                    void reload()
                    void onChanged?.()
                    return null
                  } catch (e) {
                    return message(e)
                  }
                }}
              />
            ) : (
              <Retrieve pid={project.id} record={record} onDone={async () => { setSide('pdf'); await after() }} />
            )}
            <Why record={record} rules={project.criteria.exclusion} words={project.keywords} ai />
            {!left && <SuggestionScores pid={project.id} when={records} />}
            {!left && <div><a className="button next" href={`#/p/${project.id}/${top ? 'auto/values' : 'extract'}`}>Full-text review is done. Next: extract the values</a></div>}
            {!top && records?.some((r) => todo(r) && !r.has_pdf) && <div><a className="button" href={`#/p/${project.id}/pdfs`}>Add many PDFs at once</a></div>}
          </article>
        )}
      </main>
      {side ? (
        <aside aria-label={side === 'pdf' ? 'PDF' : 'Project status'} data-pdf={side === 'pdf' || undefined}>
          <div className="side-bar">
            <div className="seg" role="group" aria-label="Right side"><button aria-pressed={side === 'pdf'} onClick={() => setSide('pdf')}>PDF</button><button aria-pressed={side === 'panel'} onClick={() => setSide('panel')}>Overview{tips > 0 && <span className="tag" aria-label={`, ${tips} ${tips === 1 ? 'tip' : 'tips'}`}>{tips}</span>}</button></div>
            <span className="grow" />
            {side === 'pdf' && url && <button className="icon" title="Full screen" aria-label="Full screen" onClick={() => setFull(true)}><Expand /></button>}
            <button onClick={() => setSide(null)}>Hide</button>
          </div>
          {side === 'panel' ? panel : url && !full ? <Suspense fallback={<progress aria-label="Opening the PDF" />}><Pages key={url} url={url} target={target} /></Suspense>
            : !full && <div className="blank"><h2>No PDF yet</h2><p>The PDF opens here once you add it.</p></div>}
        </aside>
      ) : <button className="show-side" onClick={() => setSide('pdf')}>Show the PDF or the overview</button>}
      {full && url && <Reader title={record!.title} url={url} back="Back to the papers" onClose={() => setFull(false)} />}
    </div>
  )
}

function Pages({ url, target }: { url: string; target: { page: number; quote: string } | null }) {
  const [page, setPage] = useState(target?.page ?? 1)
  useEffect(() => { if (target) setPage(target.page) }, [target])
  return <PdfPane url={url} page={page} onPage={setPage} quote={target && target.page === page ? target.quote : null} scanned={false} target={null} onUseQuote={() => {}} />
}

function PaperList({ records, current, job, onOpen }: { records: FullText[]; current: string | null; job?: Job; onOpen: (id: string) => void }) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const list = useRef<HTMLUListElement>(null)
  const fits = FILTERS.find(([id]) => id === filter)![2]
  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    return records.filter((r) => fits(r) && words.every((w) => `${r.title} ${r.authors.join(' ')} ${r.year} ${r.abstract}`.toLowerCase().includes(w)))
  }, [records, fits, search])
  useEffect(() => { list.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' }) }, [current])
  const settled = records.filter((r) => !todo(r)).length
  const state = (r: FullText) => {
    if (job?.running && job.kind.includes('read') && job.paper === r.id) return ['live', `Reading ${Math.round(job.share * 100)}%`]
    if (r.retrieval === 'not_retrieved') return ['', 'Not available']
    if (!r.has_pdf) return r.retrieval === 'retrieved' ? ['', 'On paper'] : ['need', 'Needs PDF']
    return r.read ? ['', 'Read by Murph'] : r.failed ? ['need', 'Could not be read'] : ['', 'PDF added']
  }
  return (
    <section className="papers" aria-label="Papers">
      <div aria-live="polite"><p className="muted">{settled} of {records.length} settled</p><progress max={records.length} value={settled} aria-label="Papers settled" /></div>
      <input type="search" aria-label="Search papers" placeholder="Search papers" value={search} onChange={(e) => setSearch(e.target.value)} />
      <div className="chips" role="group" aria-label="Show">{FILTERS.map(([id, name, of]) => <button key={id} aria-pressed={filter === id} onClick={() => setFilter(id)}>{name} {records.filter(of).length}</button>)}</div>
      <ul ref={list}>
        {shown.map((r) => {
          const [kind, text] = state(r)
          return (
            <li key={r.id}>
              <button aria-current={r.id === current || undefined} onClick={() => onOpen(r.id)}>
                <span className="who"><strong className="cut">{[r.authors[0]?.split(',')[0], r.year].filter(Boolean).join(' ') || 'Unknown author'}</strong>{(r.decision || r.mine) && <span className="verdict" data-verdict={r.decision ? VERDICT[r.decision] : undefined}>{decisionText(r)}</span>}</span>
                <span className="cut">{r.title || 'Untitled'}</span>
                <span className="muted" data-kind={kind || undefined}>{text}<Status record={r} short /></span>
              </button>
            </li>
          )
        })}
      </ul>
      {!shown.length && <p className="muted">No paper fits.</p>}
    </section>
  )
}

function Retrieve({ pid, record, onDone }: { pid: string; record: FullText; onDone: () => Promise<unknown> }) {
  const [reason, setReason] = useState(record.retrieval_reason ?? '')
  const [error, setError] = useState('')
  const [library, setLibrary] = useState('')
  useEffect(() => { api.preferences().then((p) => setLibrary(p.library_link), () => {}) }, [])
  const page = record.doi ? `https://doi.org/${encodeURI(record.doi)}` : record.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(record.pmid)}/` : ''
  const save = (status: string, why = '') => api.retrieval(pid, record.id, status, why).then(onDone, (e) => setError(message(e)))
  const missing = record.retrieval === 'not_retrieved'
  return (
    <section className="retrieve">
      <h3>{missing ? `Not retrieved: ${record.retrieval_reason}` : record.retrieval === 'sought' ? 'No free PDF was found. Add it yourself to decide' : 'Add the full text to decide'}</h3>
      <div className="row">
        <Upload label="Add the PDF" primary pid={pid} studyId={record.id} onDone={() => void onDone()} />
        <button onClick={() => void save('retrieved')}>I have it on paper</button>
        {library && record.doi && <a className="button" href={library.replace('{doi}', encodeURIComponent(record.doi))} target="_blank" rel="noreferrer">Open through my library</a>}
        {page && <a className="button" href={page} target="_blank" rel="noreferrer">Open the publisher's page</a>}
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
