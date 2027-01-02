import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { AllValues, OPEN_VALUE } from './AllValues'
import { api, message, TYPES, type Field, type FieldList, type Paper, type PaperData, type Project } from './api'
import type { Calculated, Converting } from './Convert'
import { Thinking } from './Thinking'
import { click, marksIn, nudge, type FigureAnswer, type ReadFigure, type Reading, type Spot } from './Figure'
import { draftOf, Fields, type Draft } from './Fields'
import { NEW, Variables } from './Plan'
import { Upload } from './Upload'
import type { ViewProps } from './Workspace'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))

/** Confirmed, or entered by this person and hidden until the second one has entered theirs */
const done = (f: Field) => f.status === 'verified' || f.status === 'waiting'
const unchecked = (fields: Field[], after = -1) =>
  [...fields.slice(after + 1), ...fields.slice(0, after + 1)].find((f) => !done(f))

export function Extract(props: ViewProps) {
  const { project, itemKey, open } = props
  const { papers, field_count } = project
  const open_ = (p: Paper) => Math.max(p.verified, p.entered[props.reviewerId] ?? 0) < field_count
  const [table, setTable] = useState(() => sessionStorage.getItem('values-table') === '1')
  const look = (all: boolean) => { sessionStorage.setItem('values-table', all ? '1' : '0'); setTable(all) }
  const paper = papers.find((p) => p.key === itemKey) ?? papers.find((p) => p.has_pdf && open_(p)) ?? papers.find((p) => p.has_pdf) ?? papers[0] ?? null
  // Keep the paper that was opened: the default choice changes once its values are verified
  const current = paper?.key
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])
  const index = paper ? papers.indexOf(paper) : -1
  const nextPaper = [...papers.slice(index + 1), ...papers.slice(0, Math.max(index, 0))].find(open_)
  const views = (
    <div className="seg" role="group" aria-label="What to show">
      <button aria-pressed={!table} onClick={() => look(false)}>One paper</button>
      <button aria-pressed={table} onClick={() => look(true)}>All values</button>
    </div>
  )
  if (table) return (
    <div className="columns">
      <main>
        {views}
        <AllValues project={project} reload={props.reload} onOpen={(key) => { look(false); open(key) }} />
      </main>
      <aside aria-label="Project status">
        {props.panel}
        <AddFields project={project} reload={props.reload} />
        <AddVariables project={project} reload={props.reload} />
        <YourVariables project={project} reload={props.reload} />
        {project.field_count > 0 && <p className="muted">All values as a file: <a href={api.extractedFile(project.id, 'xlsx')} download>Excel with evidence</a>, <a href={api.extractedFile(project.id, 'csv')} download>CSV for R</a></p>}
      </aside>
    </div>
  )
  return <PaperView key={current ?? 'none'} {...props} paper={paper} go={open} nextPaper={nextPaper?.key ?? null} views={views} />
}


interface PaperProps extends ViewProps {
  paper: Paper | null
  go: (key: string) => void
  nextPaper: string | null
  views: React.ReactNode
}

function PaperView({ project, paper, reviewerId, reload, go, nextPaper, panel, revision, views }: PaperProps) {
  const [data, setData] = useState<PaperData | null>(null)
  const [error, setError] = useState('')
  const [openId, setOpenId] = useState<string | null>(null)
  const [page, setPage] = useState(1)
  // A value opened from the table of all values: its result and its field
  const [odd, setOdd] = useState<PaperData['odd_numbers'][number] | null>(null)
  const [wanted] = useState<{ key: string; result: string | null; field: string } | null>(() => { const w = JSON.parse(sessionStorage.getItem(OPEN_VALUE) ?? 'null'); return w?.key === paper?.key ? w : null })
  const asked = useRef(wanted?.field ?? '')
  const [result, setResult] = useState<string | null>(wanted?.result ?? null)
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const [lastQuote, setLastQuote] = useState<{ label: string; quote: string; page: number } | null>(null)
  const [reading, setReading] = useState<Reading | null>(null)
  const [lastSpot, setLastSpot] = useState<Spot | null>(null)
  const busy = useRef<string | null>(null)
  const pid = project.id
  const key = paper?.has_pdf ? paper.key : null

  const show = (field: Field | undefined, draft?: Draft) => {
    setOdd(null)
    setOpenId(field?.id ?? null)
    const target = draft?.page ?? field?.page
    if (target) setPage(target)
  }

  // Reloads when fields are added, as well as on opening the paper
  useEffect(() => {
    if (!key) return
    let live = true
    api.paper(pid, key, result, reviewerId).then(
      (d) => {
        if (!live) return
        setData(d)
        // When the AI finishes in the background, the field that someone is working on stays open
        if (!busy.current || !d.fields.some((f) => f.id === busy.current)) show(d.fields.find((f) => f.id === asked.current) ?? unchecked(d.fields))
        asked.current = ''
        sessionStorage.removeItem(OPEN_VALUE)
      },
      (e) => live && setError(message(e)),
    )
    return () => {
      live = false
    }
  }, [pid, key, result, project.field_count, project.double_values, reviewerId, revision])

  const unsaved = Object.keys(drafts).length > 0
  busy.current = unsaved ? openId : null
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
      const updated = await api.verify(pid, key!, result, { field_id: field.id, reviewer_id: reviewerId, ...draft, read_from_scan })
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

  const convert: Converting = async (field, body, save) => {
    const sent = { field_id: field.id, reviewer_id: reviewerId, ...body, save }
    if (!save) return api.convert<Calculated>(pid, key!, result, sent)
    const updated = await api.convert<PaperData>(pid, key!, result, sent)
    setData(updated)
    setDrafts(({ [field.id]: _, ...others }) => others)
    show(unchecked(updated.fields, updated.fields.findIndex((f) => f.id === field.id)))
    void reload()
    return null
  }

  const readFigure: ReadFigure = async (field, body, save) => {
    const sent = { field_id: field.id, reviewer_id: reviewerId, ...body, save }
    if (!save) return api.figure<FigureAnswer>(pid, key!, result, sent)
    const updated = await api.figure<PaperData>(pid, key!, result, sent)
    setData(updated)
    setDrafts(({ [field.id]: _, ...others }) => others)
    // The axis stays, because the other group is mostly in the same figure
    setReading((r) => (r && r.kind !== 'curves' ? { ...r, spots: Object.fromEntries(Object.entries(r.spots).filter(([k]) => /^y\d$/.test(k))), at: r.kind === 'bars' ? 'mean' : r.whiskers ? 'min' : 'q1' } : null))
    const next = unchecked(updated.fields, updated.fields.findIndex((f) => f.id === field.id))
    setOpenId(next?.id ?? null)
    void reload()
    return null
  }

  const showResult = (id: string | null) => {
    if (id === result || (unsaved && !confirm('You have changes that are not verified yet. Leave this result and lose them?'))) return
    setDrafts({})
    setError('')
    setResult(id)
  }

  const fields = data?.fields ?? []
  const open = fields.find((f) => f.id === openId)
  const draft = open && (drafts[open.id] ?? draftOf(open))
  const count = fields.filter(done).length
  const waiting = fields.some((f) => f.status === 'waiting')
  const next = unchecked(fields)
  const measuring = reading && open?.figure && (reading.kind === 'curves') === (open.figure === 'curves') ? reading : null

  return (
    <div className="columns">
      <main>
        {views}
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
          <a className="button" href={`#/p/${pid}/pdfs`}>Add many PDFs</a>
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
        {paper && key && data && fields.length > 0 && (
          <Results key={key} project={project} paperKey={key} data={data} result={result} onShow={showResult}
            onChanged={(id) => { setDrafts({}); setResult(id); void api.paper(pid, key, id, reviewerId).then((d) => { setData(d); show(unchecked(d.fields)) }, (e) => setError(message(e))) }} />
        )}
        {paper && !!data?.orders.length && <p className="warn">This paper contains text that gives orders to an AI: “{data.orders[0]}”. Murph is told not to follow it, but check every value with care.</p>}
        {paper && !!data?.odd_numbers.length && (
          <details className="odd-numbers">
            <summary className="warn">Some printed numbers in this paper do not fit together ({data.odd_numbers.length})</summary>
            <p className="muted">Murph calculated them again. This is no proof of a mistake: missing people, weights or a special test can explain it. Look before you use these numbers.</p>
            <ul>{data.odd_numbers.map((n) => <li key={n.text + n.page}>{n.text} <button type="button" className="link" onClick={() => { setOdd(n); setPage(n.page) }}>Page {n.page}</button></li>)}</ul>
          </details>
        )}
        {paper && key && (
          <div className="split">
            <Suspense fallback={<section className="pdf" />}>
              <PdfPane
                url={api.pdfUrl(pid, key)}
                page={page}
                onPage={setPage}
                quote={odd?.page === page ? odd.quote : draft && draft.page === page ? draft.quote : null}
                scanned={!!data?.scanned_pages.includes(page)}
                target={open?.label ?? null}
                marks={measuring ? marksIn(measuring) : undefined}
                onSpot={measuring?.at ? (spot) => { setReading(click(measuring, spot)); setLastSpot(spot) } : undefined}
                onNudge={measuring && lastSpot ? (dx, dy) => { const moved = nudge(measuring, lastSpot, dx, dy); setReading(moved.reading); setLastSpot(moved.last) } : undefined}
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
                onConvert={convert}
                reading={reading}
                onReading={setReading}
                onFigure={readFigure}
              />
            )}
          </div>
        )}
      </main>
      <aside aria-label="Project status">
        {data && fields.length > 0 && key && (
          <section aria-live="polite">
            <h2>{count === fields.length ? (waiting ? 'Your part of this paper is done' : result ? 'This result is done' : 'This paper is done') : `${count} of ${fields.length} values ${project.double_values ? 'done' : 'verified'}`}</h2>
            <progress max={fields.length} value={count} aria-label="Values verified" />
            {next ? (
              <button className="next" onClick={() => show(next, drafts[next.id])}>Next: {next.value ? 'check' : 'find'} {next.name}</button>
            ) : nextPaper ? (
              <button className="next" onClick={() => leave(nextPaper)}>Next: open {project.papers.find((p) => p.key === nextPaper)?.title}</button>
            ) : (
              <a className="button next" href={`#/p/${pid}/rob`}>Next: judge the risk of bias</a>
            )}
            {project.double_values && <p className="muted">Two people read the values. You see each other's only once both have entered one, and Murph suggests nothing until then.</p>}
            {next && !project.double_values && <Propose key={result} project={project} paperKey={key} result={result} onDone={(d) => { setData(d); show(unchecked(d.fields)); void reload() }} />}
          </section>
        )}
        {panel}
        <AddFields project={project} reload={reload} />
        <AddVariables project={project} reload={reload} />
        <YourVariables project={project} reload={reload} />
        {project.field_count > 0 && <p className="muted">All values as a file: <a href={api.extractedFile(pid, 'xlsx')} download>Excel with evidence</a>, <a href={api.extractedFile(pid, 'csv')} download>CSV for R</a></p>}
      </aside>
    </div>
  )
}

function Propose({ project, paperKey, result, onDone }: { project: Project; paperKey: string; result: string | null; onDone: (d: PaperData) => void }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async () => {
    setAsking(false)
    setBusy(true)
    setError('')
    try {
      onDone(await api.propose(project.id, paperKey, result, true))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <>
      {!asking && <button disabled={busy} onClick={() => (project.ai.local ? void run() : setAsking(true))}>{busy ? 'Reading the paper…' : 'Ask Murph to propose values'}</button>}
      {busy && <Thinking murph what="Reading the paper" />}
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

/** Another group, time point or subgroup of the same paper has its own values. */
function Results({ project, paperKey, data, result, onShow, onChanged }: {
  project: Project; paperKey: string; data: PaperData; result: string | null; onShow: (id: string | null) => void; onChanged: (id: string | null) => void
}) {
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [separate, setSeparate] = useState(true)
  const [asking, setAsking] = useState(false)
  const [found, setFound] = useState<{ name: string; separate: boolean; quote: string; page: number }[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const pid = project.id
  const act = async (work: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const add = (n: string, s: boolean, go: boolean) => act(async () => {
    const { id } = await api.addResult(pid, paperKey, n, s)
    setFound((all) => all && all.filter((g) => g.name !== n))
    setName('')
    if (go) setAdding(false)
    onChanged(go ? id : result)
  })
  const find = () => act(async () => { setAsking(false); setFound((await api.findResults(pid, paperKey, true)).groups) })
  const shown = data.results.find((r) => r.id === result)
  return (
    <section className="results" aria-label="Results of this paper">
      <div className="row">
        <button aria-pressed={!result} onClick={() => onShow(null)}>Whole study</button>
        {data.results.map((r) => <button key={r.id} aria-pressed={r.id === result} onClick={() => onShow(r.id)}>{r.name}</button>)}
        <button className="link" aria-expanded={adding} onClick={() => setAdding(!adding)}>{adding ? 'Close' : 'Add a group or time point'}</button>
      </div>
      {shown && (
        <p className="muted row">{shown.separate ? 'A group of its own.' : 'The same people as another result.'} Fill in only what the paper gives for {shown.name}.
          <button className="link" disabled={busy} onClick={() => confirm(`Remove ${shown.name} from this paper? Its values will no longer be used.`) && void act(async () => { await api.removeResult(pid, paperKey, shown.id); onChanged(null) })}>Remove it</button></p>
      )}
      {adding && (
        <div className="ask">
          <form className="row" onSubmit={(e) => { e.preventDefault(); void add(name, separate, true) }}>
            <input className="grow" aria-label="Name of the group or time point" placeholder="For example: Men, or 12 months" value={name} onChange={(e) => setName(e.target.value)} />
            <select className="auto" aria-label="Who is in it" value={separate ? 'yes' : 'no'} onChange={(e) => setSeparate(e.target.value === 'yes')}>
              <option value="yes">A group of its own, such as men</option><option value="no">The same people, such as a later time</option>
            </select>
            <button className="primary" disabled={busy || !name.trim()}>Add</button>
          </form>
          {project.ai.ready && !asking && <div><button disabled={busy} onClick={() => (project.ai.local ? void find() : setAsking(true))}>{busy ? 'Working…' : 'Let Murph look for them'}</button>{busy && !found && <Thinking murph />}</div>}
          {asking && <><p>This sends the text of this paper to {project.ai.name}, an outside service.</p><div className="row"><button className="primary" onClick={() => void find()}>Send this paper</button><button onClick={() => setAsking(false)}>Cancel</button></div></>}
          {found?.length === 0 && <p>Murph found no {data.results.length ? 'other ' : ''}groups with their own numbers.</p>}
          {found?.map((g) => (
            <div key={g.name} className="row nowrap"><div className="grow"><strong>{g.name}</strong> <span className="muted">{g.separate ? 'its own group' : 'same people'}</span><p className="muted">“{g.quote}” page {g.page}</p></div><button disabled={busy} onClick={() => void add(g.name, g.separate, false)}>Add</button></div>
          ))}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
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

/** Every variable of the project. What is removed is kept with its values, so that it can come back. */
function YourVariables({ project, reload }: { project: Project; reload: () => Promise<unknown> }) {
  const [open, setOpen] = useState(false)
  const [list, setList] = useState<FieldList | null>(null)
  const [naming, setNaming] = useState<{ id: string; name: string } | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { if (open) api.fields(project.id).then(setList, (e) => setError(message(e))) }, [open, project.id, project.field_count])
  const change = async (id: string, body: Parameters<typeof api.changeField>[2]) => {
    setError('')
    try {
      setList(await api.changeField(project.id, id, body))
      setNaming(null)
      await reload()
    } catch (e) {
      setError(message(e))
    }
  }
  return (
    <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Rename or remove variables</summary>
      <ul className="your-variables">
        {list?.fields.map((f) => (
          <li key={f.id}>
            {naming?.id === f.id ? (
              <form className="row nowrap" onSubmit={(e) => { e.preventDefault(); void change(f.id, { name: naming.name }) }}>
                <input autoFocus aria-label={`New name of ${f.name}`} value={naming.name} onChange={(e) => setNaming({ id: f.id, name: e.target.value })} />
                <button disabled={!naming.name.trim() || naming.name.trim() === f.name}>Save</button>
                <button type="button" onClick={() => setNaming(null)}>Cancel</button>
              </form>
            ) : (
              <><span>{f.name}{f.unit && <small className="muted"> {f.unit}</small>}</span>
                {f.own && <button className="link" aria-label={`Rename ${f.name}`} onClick={() => setNaming({ id: f.id, name: f.name })}>Rename</button>}
                <button className="link" aria-label={`Remove ${f.name}`} onClick={() => void change(f.id, { remove: true })}>Remove</button></>
            )}
          </li>
        ))}
      </ul>
      {!!list?.removed.length && <><p className="muted">Removed. Their values are kept.</p><ul className="your-variables">{list.removed.map((f) => <li key={f.id}><span>{f.name}</span><button className="link" aria-label={`Put back ${f.name}`} onClick={() => void change(f.id, { back: true })}>Put back</button></li>)}</ul></>}
      {error && <p className="error" role="alert">{error}</p>}
    </details>
  )
}
