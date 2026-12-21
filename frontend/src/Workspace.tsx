import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { api, message, type Field, type PaperData, type Project } from './api'
import { draftOf, Fields, type Draft } from './Fields'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))

const unchecked = (fields: Field[], after = -1) =>
  [...fields.slice(after + 1), ...fields.slice(0, after + 1)].find((f) => f.status !== 'verified')

export function Workspace({ pid, paperKey }: { pid: string; paperKey: string | null }) {
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState('')
  const [reviewer, setReviewer] = useState('')
  const reload = useCallback(
    () => api.project(pid).then((p) => (setProject(p), setError('')), (e) => setError(message(e))),
    [pid],
  )
  useEffect(() => void reload(), [reload])
  useEffect(() => {
    if (project) document.title = `${project.title} · META`
  }, [project])

  const paper = project && (project.papers.find((p) => p.key === paperKey) ?? project.papers.find((p) => p.has_pdf && p.verified < project.field_count) ?? project.papers[0])
  const go = (key: string) => (location.hash = `#/p/${pid}/${key}`)
  // Keep the paper that was opened: the default choice changes once its values are verified
  const current = paper?.key
  useEffect(() => {
    if (current && current !== paperKey) location.replace(`#/p/${pid}/${current}`)
  }, [current, paperKey, pid])
  const reviewerId = reviewer || project?.reviewers[0]?.id || ''

  if (error && !project) return <main className="page"><a href="#/">All projects</a><p className="error" role="alert">{error}</p></main>
  if (!project) return <main className="page"><p className="muted">Loading…</p></main>
  const index = paper ? project.papers.indexOf(paper) : -1
  return (
    <div className="workspace">
      <header>
        <a href="#/">All projects</a>
        <h1>{project.title}</h1>
        <span className="muted">{project.ai.local ? 'Everything stays on this computer.' : 'Papers stay on this computer unless you ask the AI.'}</span>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <PaperView
        key={paper?.key ?? 'none'}
        project={project}
        paper={paper ?? null}
        reviewerId={reviewerId}
        reload={reload}
        go={go}
        nextPaper={[...project.papers.slice(index + 1), ...project.papers.slice(0, Math.max(index, 0))].find((p) => p.verified < project.field_count)?.key ?? null}
        panel={
          <>
            <Reviewer project={project} id={reviewerId} onPick={setReviewer} reload={reload} />
            <section>
              <h2>Stages</h2>
              <ol className="stages">
                {project.stages.map((s) => (
                  <li key={s.name} aria-current={s.name === 'Extraction' ? 'step' : undefined}><span>{s.name}</span><span>{s.info}</span></li>
                ))}
              </ol>
            </section>
            <section>
              <h2>Question</h2>
              <dl>{project.elements.map((e) => <div key={e.name}><dt>{e.name}</dt><dd>{e.value || 'Not set'}</dd></div>)}</dl>
            </section>
            <AddFields project={project} reload={reload} />
          </>
        }
      />
    </div>
  )
}

interface ViewProps {
  project: Project
  paper: Project['papers'][number] | null
  reviewerId: string
  reload: () => Promise<unknown>
  go: (key: string) => void
  nextPaper: string | null
  panel: React.ReactNode
}

function PaperView({ project, paper, reviewerId, reload, go, nextPaper, panel }: ViewProps) {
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
  }, [pid, key, project.field_count])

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
            {data && !fields.length && <div className="blank"><h2>Nothing to extract yet</h2><p>Name an outcome under "Add an outcome" in the panel. The values it needs are added here.</p></div>}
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
              <p>Every paper is done. Run the analysis in the original app.</p>
            )}
            {next && <Propose project={project} paperKey={key} onDone={(d) => { setData(d); show(unchecked(d.fields)); void reload() }} />}
          </section>
        )}
        {panel}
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
          <p>This sends the text of this paper to {project.ai.provider === 'gemini' ? 'Google Gemini' : project.ai.provider}, an outside service. You still check every value.</p>
          <div className="row"><button className="primary" onClick={() => void run()}>Send this paper</button><button onClick={() => setAsking(false)}>Cancel</button></div>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

function Reviewer({ project, id, onPick, reload }: { project: Project; id: string; onPick: (id: string) => void; reload: () => Promise<unknown> }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  if (project.reviewers.length > 1) {
    return <section><label>Checked by<select value={id} onChange={(e) => onPick(e.target.value)}>{project.reviewers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></section>
  }
  if (project.reviewers.length === 1) return null
  return (
    <section>
      <form onSubmit={(e) => { e.preventDefault(); api.addReviewer(project.id, name).then(reload, (x) => setError(message(x))) }}>
        <label htmlFor="reviewer">Your name</label>
        <div className="row"><input id="reviewer" className="grow" value={name} onChange={(e) => setName(e.target.value)} /><button className="primary">Save</button></div>
        <p className="muted">Recorded with every value you verify.</p>
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    </section>
  )
}

function AddFields({ project, reload }: { project: Project; reload: () => Promise<unknown> }) {
  const [outcome, setOutcome] = useState('')
  const [type, setType] = useState(project.elements[0]?.name === 'Condition' ? 'proportion' : 'binary')
  const [error, setError] = useState('')
  const labels = project.outcome_types.find((t) => t.id === type)?.labels ?? []
  const NAMES: Record<string, string> = {
    proportion: 'Proportion, one group', single_mean: 'Mean, one group', binary: 'Events, two groups',
    continuous: 'Means, two groups', time_to_event: 'Hazard ratio',
  }
  return (
    <details open={project.field_count === 0}>
      <summary>Add an outcome</summary>
      <form onSubmit={(e) => { e.preventDefault(); setError(''); api.addFields(project.id, outcome, type).then(() => { setOutcome(''); return reload() }, (x) => setError(message(x))) }}>
        <label htmlFor="outcome">Outcome</label>
        <input id="outcome" value={outcome} placeholder="Mortality at 12 months" onChange={(e) => setOutcome(e.target.value)} />
        <label htmlFor="outcome-type">Type of result</label>
        <select id="outcome-type" value={type} onChange={(e) => setType(e.target.value)}>
          {project.outcome_types.map((t) => <option key={t.id} value={t.id}>{NAMES[t.id] ?? t.id}</option>)}
        </select>
        <p className="muted">Adds to every paper: {labels.join('; ')}</p>
        {error && <p className="error" role="alert">{error}</p>}
        <button>Add</button>
      </form>
    </details>
  )
}

function Upload({ label, primary, pid, studyId, onDone }: { label: string; primary?: boolean; pid: string; studyId: string | null; onDone: (key: string) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return (
    <div className="upload">
      <label className={`button ${primary ? 'primary' : ''}`}>
        {busy ? 'Saving…' : label}
        <input
          type="file" accept="application/pdf,.pdf" disabled={busy}
          onChange={async (e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (!file) return
            setBusy(true)
            setError('')
            try {
              onDone((await api.upload(pid, file, studyId)).key)
            } catch (x) {
              setError(message(x))
            }
            setBusy(false)
          }}
        />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
