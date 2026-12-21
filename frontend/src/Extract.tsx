import { lazy, Suspense, useEffect, useState } from 'react'
import { api, message, TYPES, type Field, type Paper, type PaperData, type Project } from './api'
import { draftOf, Fields, type Draft } from './Fields'
import { NEW, Variables } from './Plan'
import { Upload } from './Upload'
import type { ViewProps } from './Workspace'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))

const unchecked = (fields: Field[], after = -1) =>
  [...fields.slice(after + 1), ...fields.slice(0, after + 1)].find((f) => f.status !== 'verified')

export function Extract(props: ViewProps) {
  const { project, itemKey, open } = props
  const { papers, field_count } = project
  const paper = papers.find((p) => p.key === itemKey) ?? papers.find((p) => p.has_pdf && p.verified < field_count) ?? papers[0] ?? null
  // Keep the paper that was opened: the default choice changes once its values are verified
  const current = paper?.key
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])
  const index = paper ? papers.indexOf(paper) : -1
  const nextPaper = [...papers.slice(index + 1), ...papers.slice(0, Math.max(index, 0))].find((p) => p.verified < field_count)
  return <PaperView key={current ?? 'none'} {...props} paper={paper} go={open} nextPaper={nextPaper?.key ?? null} />
}


interface PaperProps extends ViewProps {
  paper: Paper | null
  go: (key: string) => void
  nextPaper: string | null
}

function PaperView({ project, paper, reviewerId, reload, go, nextPaper, panel, revision }: PaperProps) {
  const [data, setData] = useState<PaperData | null>(null)
  const [error, setError] = useState('')
  const [openId, setOpenId] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const [lastQuote, setLastQuote] = useState<{ label: string; quote: string; page: number } | null>(null)
  const pid = project.id
  const key = paper?.has_pdf ? paper.key : null

  const show = (field: Field | undefined, draft?: Draft) => {
    setOpenId(field?.id ?? null)
    const target = draft?.page ?? field?.page
    if (target) setPage(target)
  }

  // Reloads when fields are added, as well as on opening the paper
  useEffect(() => {
    if (!key) return
    let live = true
    api.paper(pid, key).then(
      (d) => {
        if (!live) return
        setData(d)
        show(unchecked(d.fields))
      },
      (e) => live && setError(message(e)),
    )
    return () => {
      live = false
    }
  }, [pid, key, project.field_count, revision])

  const unsaved = Object.keys(drafts).length > 0
  useEffect(() => {
    if (!unsaved) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    addEventListener('beforeunload', warn)
    return () => removeEventListener('beforeunload', warn)
  }, [unsaved])

  const leave = (next: string) => {
    if (!unsaved || confirm('You have changes that are not verified yet. Leave this paper and lose them?')) go(next)
  }

  const verify = async (field: Field, draft: Draft, read_from_scan: boolean) => {
    try {
      const updated = await api.verify(pid, key!, { field_id: field.id, reviewer_id: reviewerId, ...draft, read_from_scan })
      setData(updated)
      if (draft.quote && draft.page) setLastQuote({ label: field.label, quote: draft.quote, page: draft.page })
      setDrafts(({ [field.id]: _, ...others }) => others)
      const next = unchecked(updated.fields, updated.fields.findIndex((f) => f.id === field.id))
      show(next, next && drafts[next.id])
      void reload()
      return null
    } catch (e) {
      return message(e)
    }
  }

  const fields = data?.fields ?? []
  const open = fields.find((f) => f.id === openId)
  const draft = open && (drafts[open.id] ?? draftOf(open))
  const done = fields.filter((f) => f.status === 'verified').length
  const next = unchecked(fields)

  return (
    <div className="columns">
      <main>
        <div className="paper-bar">
          {paper && (
            <label>
              <span className="muted">Paper {project.papers.indexOf(paper) + 1} of {project.papers.length}</span>
              <select value={paper.key} onChange={(e) => leave(e.target.value)}>
                {project.papers.map((p) => (
                  <option key={p.key} value={p.key}>
                    {p.title}{p.year ? ` (${p.year})` : ''}{!p.has_pdf ? ' · needs PDF' : project.field_count && p.verified === project.field_count ? ' · done' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
          <Upload label={paper ? 'Add another paper' : 'Add a paper'} pid={pid} studyId={null} onDone={async (k) => { await reload(); leave(k) }} />
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {!paper && <div className="blank"><h2>No papers yet</h2><p>Add a PDF to extract from it now. Papers from your search appear here once they pass abstract screening.</p></div>}
        {paper && !paper.has_pdf && (
          <div className="blank">
            <h2>This paper has no PDF yet</h2>
            <p>{paper.retrieval === 'not_retrieved' ? 'It is marked as not retrieved. Adding a PDF changes that.' : 'Add it to start extracting.'}</p>
            <Upload label="Add the PDF" primary pid={pid} studyId={paper.study_id} onDone={async (k) => { await reload(); go(k) }} />
          </div>
        )}
        {paper && key && (
          <div className="split">
            <Suspense fallback={<section className="pdf" />}>
              <PdfPane
                url={api.pdfUrl(pid, key)}
                page={page}
                onPage={setPage}
                quote={draft && draft.page === page ? draft.quote : null}
                scanned={!!data?.scanned_pages.includes(page)}
                target={open?.label ?? null}
                onUseQuote={(quote, p) => {
                  if (!open || !draft) return
                  const numbers = quote.match(/\d[\d,]*(?:\.\d+)?/g) ?? []
                  const only = ['integer', 'float'].includes(open.type) && numbers.length === 1 ? numbers[0].replace(/,/g, '') : ''
                  setDrafts((d) => ({ ...d, [open.id]: { value: draft.value || only, quote, page: p } }))
                }}
              />
            </Suspense>
            {data && !fields.length && <div className="blank"><h2>Nothing to extract yet</h2><p>Add an outcome or your own variables in the panel. They appear here for every paper.</p></div>}
            {data && fields.length > 0 && (
              <Fields
                fields={fields} openId={openId} drafts={drafts} scanned={data.scanned_pages} canVerify={!!reviewerId} lastQuote={lastQuote}
                onOpen={(id) => { const f = fields.find((x) => x.id === id); show(f, f && drafts[f.id]) }}
                onDraft={(f, d) => setDrafts((all) => ({ ...all, [f.id]: d }))}
                onShow={setPage}
                onVerify={verify}
              />
            )}
          </div>
        )}
      </main>
      <aside aria-label="Project status">
        {data && fields.length > 0 && key && (
          <section aria-live="polite">
            <h2>{done === fields.length ? 'This paper is done' : `${done} of ${fields.length} values verified`}</h2>
            <progress max={fields.length} value={done} aria-label="Values verified" />
            {next ? (
              <button className="next" onClick={() => show(next, drafts[next.id])}>Next: {next.value ? 'check' : 'find'} {next.name}</button>
            ) : nextPaper ? (
              <button className="next" onClick={() => leave(nextPaper)}>Next: open {project.papers.find((p) => p.key === nextPaper)?.title}</button>
            ) : (
              <a className="button next" href={`#/p/${pid}/rob`}>Next: judge the risk of bias</a>
            )}
            {next && <Propose project={project} paperKey={key} onDone={(d) => { setData(d); show(unchecked(d.fields)); void reload() }} />}
          </section>
        )}
        {panel}
        <AddFields project={project} reload={reload} />
        <AddVariables project={project} reload={reload} />
      </aside>
    </div>
  )
}

function Propose({ project, paperKey, onDone }: { project: Project; paperKey: string; onDone: (d: PaperData) => void }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async () => {
    setAsking(false)
    setBusy(true)
    setError('')
    try {
      onDone(await api.propose(project.id, paperKey, true))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <>
      {!asking && <button disabled={busy} onClick={() => (project.ai.local ? void run() : setAsking(true))}>{busy ? 'Reading the paper…' : 'Ask the AI to propose values'}</button>}
      {asking && (
        <div className="ask">
          <p>This sends the text of this paper to {project.ai.name}, an outside service. You still check every value.</p>
          <div className="row"><button className="primary" onClick={() => void run()}>Send this paper</button><button onClick={() => setAsking(false)}>Cancel</button></div>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

function AddFields({ project, reload }: { project: Project; reload: () => Promise<unknown> }) {
  const [outcome, setOutcome] = useState('')
  const [type, setType] = useState(project.elements[0]?.name === 'Condition' ? 'proportion' : 'binary')
  const [error, setError] = useState('')
  const labels = project.outcome_types.find((t) => t.id === type)?.labels ?? []
  return (
    <details open={project.field_count === 0}>
      <summary>Add an outcome</summary>
      <form onSubmit={(e) => { e.preventDefault(); setError(''); api.addFields(project.id, outcome, type).then(() => { setOutcome(''); return reload() }, (x) => setError(message(x))) }}>
        <label htmlFor="outcome">Outcome</label>
        <input id="outcome" value={outcome} placeholder="Mortality at 12 months" onChange={(e) => setOutcome(e.target.value)} />
        <label htmlFor="outcome-type">Type of result</label>
        <select id="outcome-type" value={type} onChange={(e) => setType(e.target.value)}>
          {project.outcome_types.map((t) => <option key={t.id} value={t.id}>{TYPES[t.id] ?? t.id}</option>)}
        </select>
        <p className="muted">Adds to every paper: {labels.join('; ')}</p>
        {error && <p className="error" role="alert">{error}</p>}
        <button>Add</button>
      </form>
    </details>
  )
}

/** Anything else to collect, in the reviewer's own words. */
function AddVariables({ project, reload }: { project: Project; reload: () => Promise<unknown> }) {
  const [rows, setRows] = useState([NEW])
  const [error, setError] = useState('')
  return (
    <details>
      <summary>Add your own variables</summary>
      <form className="own" onSubmit={(e) => { e.preventDefault(); setError(''); api.addVariables(project.id, rows).then(() => { setRows([NEW]); return reload() }, (x) => setError(message(x))) }}>
        <Variables rows={rows} onChange={setRows} />
        {error && <p className="error" role="alert">{error}</p>}
        <button disabled={!rows.some((r) => r.name.trim())}>Add to every paper</button>
      </form>
    </details>
  )
}
