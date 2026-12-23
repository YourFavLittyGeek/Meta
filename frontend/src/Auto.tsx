import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, SOURCES, type AutoField, type AutoPaper, type AutoState, type AutoTable, type SearchData, type Project, type StudyRecord, type Verdict } from './api'
import { Marked, Verdicts, Why } from './Evidence'
import { ExportCitations } from './Export'
import { checkKey, KnownPapers, type Checked } from './Known'
import { AbstractPractice, PaperPractice } from './Practice'
import { DropBox } from './DropBox'
import { Upload } from './Upload'
import type { ViewProps } from './Workspace'

type Step = AutoState['step']
const STEPS: Step[] = ['search', 'screen', 'papers', 'values', 'table']

export interface StepProps extends ViewProps {
  state: AutoState
  /** Runs a request that returns the new state, and shows what went wrong */
  act: (call: () => Promise<AutoState>) => Promise<void>
  refresh: () => Promise<void>
  busy: boolean
  agreed: boolean
  consent: React.ReactNode
}

/** The AI does a step, then this page waits until the reviewer has confirmed it. */
export function Auto(props: ViewProps) {
  const { project, itemKey, open, reload, panel, revision, reviewerId } = props
  const [state, setState] = useState<AutoState | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [agreed, setAgreed] = useState(false)
  const pid = project.id
  const take = useCallback((s: AutoState) => {
    setState(s)
    setError('')
  }, [])
  const refresh = useCallback(() => api.auto(pid).then(take, (e) => setError(message(e))), [pid, take])
  useEffect(() => void refresh(), [refresh, revision])

  const running = state?.job.running ?? false
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => void refresh(), 1500)
    return () => {
      clearInterval(timer)
      void reload() // the stages in the panel, once the work has ended
    }
  }, [running, refresh, reload])

  const current = state?.step
  const reached = current ? STEPS.indexOf(current) : -1
  // A step opens when the ones before it are done, and stays open while there is work in it
  const can = (id: Step) => STEPS.indexOf(id) <= reached || (id === 'papers' && !!state?.papers.length) || (id === 'values' && !!state?.papers.some((p) => p.read)) || (id === 'table' && !!state?.papers.some((p) => p.decision === 'include'))
  const asked = STEPS.find((id) => id === itemKey)
  const shown = !state ? undefined : asked && can(asked) ? asked : current
  // The address names the step, so that the stages above show where you are
  useEffect(() => { if (shown && shown !== itemKey) open(shown, true) }, [shown, itemKey, open])
  // When a step is finished, move on to the next one
  const before = useRef(current)
  useEffect(() => {
    if (current && before.current && before.current !== current) open(current, true)
    before.current = current
  }, [current, open])

  const act = async (call: () => Promise<AutoState>) => {
    setBusy(true)
    setError('')
    try {
      take(await call())
      void reload()
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const consent = project.ai.local ? null : (
    <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />Send {shown === 'papers' ? 'the text of these papers' : 'these titles and abstracts'} to {project.ai.name}, an outside service</label>
  )
  const Body = shown && { search: SearchStep, screen: ScreenStep, papers: PapersStep, values: ValuesStep, table: TableStep }[shown]
  return (
    <div className="columns">
      <main>
        <div className="setup wide">
          {(shown === 'values' || shown === 'table') && (
            <div className="seg" role="group" aria-label="Extraction">
              {([['values', 'Check the values'], ['table', 'Finished table']] as const).map(([id, name]) => can(id) ? <a key={id} href={`#/p/${pid}/auto/${id}`} aria-current={shown === id || undefined}>{name}</a> : <span key={id}>{name}</span>)}
            </div>
          )}
          {!project.ai.ready && <p className="warn">Automatic mode needs an AI. <a href="#/settings">Set it up in Settings</a>.</p>}
          {!reviewerId && <p className="warn">Enter your name in the panel first, so what you confirm is recorded under it.</p>}
          {state?.job.running && (
            <section role="status" className="working">
              <h3>{state.job.step || 'Starting'}{state.job.total ? `: ${state.job.done} of ${state.job.total}` : '…'}</h3>
              {state.job.total ? <progress value={state.job.done} max={state.job.total} aria-label={state.job.step} /> : <progress aria-label="Starting" />}
              <div className="row"><span className="muted grow">You can use other pages meanwhile. Keep DALIL open.</span><button onClick={() => void act(() => api.autoStop(pid))}>Stop</button></div>
            </section>
          )}
          {(error || (!running && state?.job.error)) && <p className="error" role="alert">{error || state?.job.error}</p>}
          {!state && !error && <p className="muted">Loading…</p>}
          {state && !running && state.duplicates > 0 && shown !== 'search' && <p className="warn">{state.duplicates} {state.duplicates === 1 ? 'pair of papers looks' : 'pairs of papers look'} like the same study. <a href={`#/p/${pid}/search`}>Check them</a> before you go on, so that no study counts twice.</p>}
          {state && !running && state.known_missing.length > 0 && <p className="warn">{state.known_missing.length === 1 ? 'A paper you named is' : `${state.known_missing.length} papers you named are`} not among the results: {state.known_missing.join('; ')}. <a href={`#/p/${pid}/auto/search`}>Search again</a> with a higher limit or more words before you go on.</p>}
          {state && !running && shown === 'papers' && <Missed pid={project.id} when={state} />}
          {state && !running && ['papers', 'values', 'table'].includes(shown ?? '') && <NewVariables {...props} state={state} act={act} busy={busy} agreed={project.ai.local || agreed} consent={consent} />}
          {state && Body && !(running && shown === 'search') && (
            <Body key={shown} {...props} state={state} act={act} refresh={refresh} busy={busy || running} agreed={project.ai.local || agreed} consent={consent} />
          )}
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}

function SearchStep({ project, act, busy, agreed, consent, state }: StepProps) {
  const [data, setData] = useState<SearchData | null>(null)
  const [rows, setRows] = useState<{ source: string; query: string; limit: number; on: boolean }[]>([])
  const [error, setError] = useState('')
  const [known, setKnown] = useState('')
  const [checked, setChecked] = useState<Checked>(null)
  useEffect(() => {
    api.search(project.id).then((d) => {
      setData(d)
      setKnown((k) => k || d.known.text)
      setRows(d.sources.filter((s) => s.online && ['pubmed', 'openalex'].includes(s.id)).map((s) => ({ source: s.id, query: s.last_query ?? s.in_place ?? s.query, limit: Math.min(200, s.cap ?? 200), on: !!(s.last_query ?? s.query) })))
    }, (e) => setError(message(e)))
  }, [project.id, state.records.length])
  const set = (i: number, change: object) => setRows(rows.map((r, n) => (n === i ? { ...r, ...change } : r)))
  const inPlace = !!data && rows.some((r) => r.query === data.sources.find((s) => s.id === r.source)?.in_place)
  const searches = rows.filter((r) => r.on).map(({ source, query }) => ({ source, query }))
  const key = checkKey(known, searches)
  const missed = checked?.key === key && checked.papers.some((p) => p.status === 'missed')
  // The papers the reviewer knows are tested before anything is fetched. If one is missed, a second click goes on.
  const search = () => act(async () => {
    if (known.trim() && checked?.key !== key) {
      const { papers } = await api.checkSearch(project.id, known, searches)
      setChecked({ key, papers })
      if (papers.some((p) => p.status === 'missed')) throw new Error('The search misses a paper you know. Look at it below, or search anyway.')
    }
    return api.autoRun(project.id, 'search', { consent: agreed, practice: true, searches: rows.filter((r) => r.on) })
  })
  const total = rows.filter((r) => r.on).reduce((n, r) => n + r.limit, 0)
  return (
    <>
      <h2>Check the search</h2>
      <p className="muted">This comes from your plan. Next, DALIL reads the abstracts and suggests what to include.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.runs.map((r) => <p key={r.id}>{SOURCES[r.source]}: {r.found.toLocaleString()} found, {r.saved.toLocaleString()} saved.{r.saved < r.found && <span className="warn"> The rest was not looked at. Raise the limit for a complete review.</span>}</p>)}
      {data && !rows.length && <p className="warn">PubMed and OpenAlex are switched off. Turn one on under <a href="#/plugins">Plugins</a>.</p>}
      {rows.map((r, i) => (
        <section key={r.source}>
          <label className="confirm"><input type="checkbox" checked={r.on} onChange={(e) => set(i, { on: e.target.checked })} /><strong>{SOURCES[r.source]}</strong></label>
          {r.on && <textarea rows={3} aria-label={`${SOURCES[r.source]} search`} value={r.query} onChange={(e) => set(i, { query: e.target.value })} />}
          {r.on && <label className="row">Papers to get, at most<input className="limit" inputMode="numeric" value={r.limit || ''} onChange={(e) => set(i, { limit: parseInt(e.target.value, 10) || 0 })} />{data?.sources.find((s) => s.id === r.source)?.cap && <span className="muted">Up to {data.sources.find((s) => s.id === r.source)!.cap} without a <a href="#/plugins">free key</a></span>}</label>}
        </section>
      ))}
      {data?.place && rows.length > 0 && (
        <label className="confirm"><input type="checkbox" checked={inPlace} onChange={(e) => setRows(rows.map((r) => { const s = data.sources.find((x) => x.id === r.source)!; return { ...r, query: e.target.checked && s.in_place ? s.in_place : s.query } }))} />
          <span>Only papers that name the place ({data.place})<span className="muted"> · Quicker, but it misses papers that name it only in the full text. For a complete review, turn this off and raise the limits.</span></span></label>
      )}
      {rows.length > 0 && <KnownPapers pid={project.id} text={known} onText={setKnown} searches={searches} checked={checked} onChecked={setChecked} />}
      {consent}
      <div><button className="primary" disabled={busy || !agreed || !total || !project.ai.ready} onClick={() => void search()}>{missed ? 'Search anyway' : 'Search'} for up to {total.toLocaleString()} papers</button></div>
    </>
  )
}

const GROUPS = [['uncertain', 'DALIL is unsure'], ['include', 'Suggested to include'], ['exclude', 'Suggested to exclude'], ['none', 'No suggestion']] as const

function ScreenStep(props: StepProps) {
  return props.state.practice.status ? <AbstractPractice {...props} /> : <Suggestions {...props} />
}

function Suggestions({ project, state, act, busy, agreed, consent, reviewerId, onUnsaved }: StepProps) {
  const [changes, setChanges] = useState<Record<string, Verdict>>({})
  const changed = Object.keys(changes).length > 0
  useEffect(() => {
    onUnsaved(changed)
    return () => onUnsaved(false)
  }, [changed, onUnsaved])
  const open = state.records.filter((r) => r.decision === null)
  const choice = (r: StudyRecord) => changes[r.id] ?? r.ai?.decision
  const ready = open.filter(choice)
  const count = (v: Verdict) => ready.filter((r) => choice(r) === v).length
  if (!state.records.length) return <p>The search found nothing. <a href={`#/p/${project.id}/auto/search`}>Change the search</a> and try again.</p>
  if (!open.length) {
    const kept = state.records.filter((r) => r.decision === 'include' || r.decision === 'uncertain').length
    return <><h2>Screening is done</h2><p>{kept} of {state.records.length} papers go on to the full text. To change a decision, use the <a href={`#/p/${project.id}/screen`}>Screening page</a>.{!kept && <> Nothing was included, so there is nothing to read. <a href={`#/p/${project.id}/auto/search`}>Search again</a> with other words.</>}</p></>
  }
  return (
    <>
      <h2>Check DALIL's suggestions</h2>
      <p className="muted">Look through each group and change what is wrong. Papers left as Unsure are kept and read in full. Nothing counts until you confirm.</p>
      {state.waiting > 0 && !busy && (
        <section>
          <p>{state.waiting} papers have no suggestion yet.</p>
          {consent}
          <div><button disabled={!agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'screen', { consent: agreed }))}>Let DALIL read them</button></div>
        </section>
      )}
      {GROUPS.map(([id, name]) => {
        const rows = open.filter((r) => (r.ai?.decision ?? 'none') === id)
        if (!rows.length) return null
        return (
          <section key={id}>
            <h3>{name} ({rows.length})</h3>
            <ul className="options">{rows.map((r) => <Row key={r.id} record={r} project={project} choice={choice(r)} onChoose={(v) => setChanges({ ...changes, [r.id]: v })} />)}</ul>
          </section>
        )
      })}
      <div className="bar">
        <button className="primary" disabled={busy || !reviewerId || !ready.length} onClick={() => void act(async () => {
          const next = await api.autoScreening(project.id, reviewerId, ready.map((r) => ({ id: r.id, decision: choice(r)! })))
          setChanges({})
          return next
        })}>Confirm {ready.length} and get the PDFs</button>
        <span className="muted">{count('include')} include, {count('uncertain')} unsure, {count('exclude')} exclude</span>
      </div>
    </>
  )
}

function Row({ record: r, project, choice, onChoose }: { record: StudyRecord; project: Project; choice: Verdict | undefined; onChoose: (v: Verdict) => void }) {
  const words = project.keywords
  return (
    <li>
      <div>
        <strong><Marked text={r.title || 'Untitled'} words={words} /></strong>
        <p className="muted">{[r.authors[0], r.journal, r.year].filter(Boolean).join(', ')}</p>
        {r.abstract ? <details><summary>Abstract</summary><p><Marked text={r.abstract} words={words} /></p></details> : <p className="muted">No abstract</p>}
      </div>
      <Why record={r} rules={project.criteria.exclusion} words={words} ai choice={choice} />
      <Verdicts label={`Decision for ${r.title}`} value={choice} onChoose={onChoose} />
    </li>
  )
}

/** After screening is the best time to add a paper, before the values are collected. */
function Missed({ pid, when }: { pid: string; when: unknown }) {
  const [count, setCount] = useState(0)
  useEffect(() => { api.missed(pid).then((m) => setCount(m.count), () => {}) }, [pid, when])
  if (!count) return null
  return <section className="ask"><p>{count} {count === 1 ? 'paper' : 'papers'} you may have missed: several of your papers cite {count === 1 ? 'it' : 'them'}, but the search did not find {count === 1 ? 'it' : 'them'}.</p><div><a className="button" href={`#/p/${pid}/map`}>Look at {count === 1 ? 'it' : 'them'} on the map</a></div></section>
}

/** Variables added after papers were read would otherwise stay empty in them. */
function NewVariables({ project, state, act, busy, agreed, consent }: Omit<StepProps, 'refresh'>) {
  const waiting = state.papers.filter((p) => p.new_fields && p.decision !== 'exclude' && p.retrieval !== 'not_retrieved')
  if (!waiting.length || ['fill', 'ready', 'compare'].includes(state.paper_practice.status)) return null
  const most = Math.max(...waiting.map((p) => p.new_fields))
  return (
    <section className="ask">
      <p>{most} {most === 1 ? 'variable has' : 'variables have'} not been looked for in {waiting.length} {waiting.length === 1 ? 'paper that was' : 'papers that were'} already read. Values you confirmed stay as they are.</p>
      {consent}
      <div><button disabled={busy || !agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'read_new', { consent: agreed }))}>Collect {most === 1 ? 'it' : 'them'} from these papers</button></div>
    </section>
  )
}

function PapersStep(props: StepProps) {
  const { project, state, act, refresh, reload, busy, agreed, consent } = props
  const [twice, setTwice] = useState(true)
  const practising = state.paper_practice.status !== '' && state.paper_practice.status !== 'offer'
  const active = state.papers.filter((p) => p.decision !== 'exclude' && p.retrieval !== 'not_retrieved')
  const unsought = active.filter((p) => !p.has_pdf && p.retrieval === 'not_sought')
  const missing = active.filter((p) => !p.has_pdf && p.retrieval !== 'not_sought')
  const have = active.filter((p) => p.has_pdf)
  const unread = have.filter((p) => !p.read)
  const given = state.papers.filter((p) => p.retrieval === 'not_retrieved')
  const searching = busy && state.job.kind === 'pdfs'
  const [needed, setNeeded] = useState(false) // the drop box stays after the last PDF, with what it says
  useEffect(() => { if (missing.length) setNeeded(true) }, [missing.length])
  return (
    <>
      <h2>{active.length ? `${have.length} of ${active.length} papers have a PDF` : 'No papers yet'}</h2>
      {!active.length && <p>Papers come here once you confirm them in <a href={`#/p/${project.id}/auto/screen`}>Screening</a>.</p>}
      {state.paper_practice.status && <PaperPractice {...props} />}
      {(needed || missing.length > 0) && <DropBox project={project} onAdded={async () => { await refresh(); await reload() }} />}
      {missing.length > 0 && (
        <section>
          <h3>Add these yourself ({missing.length})</h3>
          <p className="muted">No free PDF was found. Open the paper, download it with your library or university access, then add it here, or drop many at once in the box above.</p>
          <ul className="options">
            {missing.map((p) => (
              <li key={p.id}>
                <Name paper={p} />
                <div className="row">
                  <Upload label="Add PDF" pid={project.id} studyId={p.id} onDone={() => void refresh()} />
                  <button className="link" disabled={busy} onClick={() => void act(async () => { await api.retrieval(project.id, p.id, 'not_retrieved', 'No full text available'); return api.auto(project.id) })}>I can't get this one</button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {unsought.length > 0 && !searching && (
        <section>
          <p>{unsought.length} papers have not been looked for yet.</p>
          <div><button disabled={busy} onClick={() => void act(() => api.autoRun(project.id, 'pdfs'))}>Find their free PDFs</button></div>
        </section>
      )}
      {have.length > 0 && (
        <section>
          <h3>Ready ({have.length})</h3>
          <ul className="options">
            {have.map((p) => (
              <li key={p.id}>
                <Name paper={p} />
                {p.failed && !p.read && <p className="warn">{p.failed}</p>}
                <p className="row"><a href={`/api/projects/${project.id}/papers/${p.key}/pdf`} target="_blank" rel="noreferrer">Open the PDF</a>{p.failed && !p.read && <a href={`#/p/${project.id}/extract/${p.key}`}>Fill in by hand</a>}<span className="muted">{p.read ? 'Read by DALIL' : 'Not read yet'}</span></p>
              </li>
            ))}
          </ul>
        </section>
      )}
      {given.length > 0 && <p className="muted">{given.length} marked as not available. PRISMA reports them. Adding the PDF on the <a href={`#/p/${project.id}/fulltext`}>Full text page</a> brings one back.</p>}
      {unread.length > 0 && !practising && (
        <div className="bar">
          {!busy && consent}
          {!busy && <label className="confirm"><input type="checkbox" checked={twice} onChange={(e) => setTwice(e.target.checked)} /><span>Read every number twice<span className="muted"> · Safer, but takes longer</span></span></label>}
          <button className="primary" disabled={busy || !agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'read', { consent: agreed, twice }))}>Collect the values from {unread.length} {unread.length === 1 ? 'paper' : 'papers'}</button>
          {unread.length > 1 && <button disabled={busy || !agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'read', { consent: agreed, twice, one: true }))}>Try one paper first</button>}
          {missing.length > 0 && <span className="muted">You can add the missing PDFs later.</span>}
        </div>
      )}
    </>
  )
}

function Name({ paper: p }: { paper: AutoPaper }) {
  const link = p.doi ? `https://doi.org/${encodeURI(p.doi)}` : p.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(p.pmid)}/` : null
  return <div><strong>{p.title || 'Untitled'}</strong> <span className="muted">{p.year}</span>{link && !p.has_pdf && <p><a href={link} target="_blank" rel="noreferrer">Open the paper's page</a></p>}</div>
}

function ValuesStep({ project, state, act, busy, reviewerId }: StepProps) {
  const todo = (p: AutoPaper) => p.verified < state.field_count || p.decision !== 'include'
  const read = state.papers.filter((p) => p.key && p.read && p.decision !== 'exclude' && p.retrieval !== 'not_retrieved')
  const [chosen, setChosen] = useState<string | null>(null)
  const paper = read.find((p) => p.key === chosen) ?? read.find(todo) ?? read[0]
  const [fields, setFields] = useState<AutoField[] | null>(null)
  const [error, setError] = useState('')
  const [reason, setReason] = useState('')
  const [looked, setLooked] = useState<string[]>([])
  const [results, setResults] = useState<string[]>([])
  const key = paper?.key
  useEffect(() => {
    if (!key) return
    let live = true
    setFields(null)
    setError('')
    setReason('')
    setLooked([])
    api.autoValues(project.id, key).then((d) => { if (live) { setFields(d.fields); setResults(d.results) } }, (e) => live && setError(message(e)))
    return () => { live = false }
  }, [project.id, key, paper?.verified])
  if (!paper || !key) return <p>No paper has been read yet.</p>
  const passed = (f: AutoField) => f.ready && (!f.checks.length || looked.includes(f.id))
  const ready = fields?.filter(passed) ?? []
  const left = fields?.filter((f) => !passed(f) && f.status !== 'verified') ?? []
  const next = () => setChosen(read.find((p) => p.key !== key && todo(p))?.key ?? key)
  return (
    <>
      <h2>Check the values</h2>
      <label>Paper {read.indexOf(paper) + 1} of {read.length}, {read.filter((p) => !todo(p)).length} done
        <select value={key} onChange={(e) => setChosen(e.target.value)}>{read.map((p) => <option key={p.key} value={p.key!}>{p.title}{p.year ? ` (${p.year})` : ''}{todo(p) ? '' : ' · done'}</option>)}</select>
      </label>
      <p className="row"><a href={`/api/projects/${project.id}/papers/${key}/pdf`} target="_blank" rel="noreferrer">Open the PDF</a><a href={`#/p/${project.id}/extract/${key}`}>Correct values beside the PDF</a></p>
      <p className="muted">{results.length ? `Also has its own values for: ${results.join(', ')}. Check those beside the PDF.` : 'If the paper reports several groups or time points, add them beside the PDF.'}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!fields && !error && <p className="muted">Loading…</p>}
      {fields && (
        <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
          <thead><tr><th>Variable</th><th>Value</th><th>Quote from the paper</th><th>Status</th></tr></thead>
          <tbody>
            {fields.map((f) => (
              <tr key={f.id}>
                <td>{f.name}</td>
                <td><strong>{f.ready === 'absent' ? 'Not found' : (f.value ?? '')}</strong>{f.value && f.ready !== 'absent' && f.unit ? ` ${f.unit}` : ''}</td>
                <td>{f.quote && f.ready !== 'absent' && <>“{f.quote}” <span className="muted">page {f.page}</span></>}</td>
                <td className={f.status === 'problem' || f.checks.length ? 'warn' : 'muted'}>{f.checks.length > 0 ? <>{f.checks.join(' ')}{f.ready && <label className="confirm"><input type="checkbox" checked={looked.includes(f.id)} onChange={(e) => setLooked(e.target.checked ? [...looked, f.id] : looked.filter((x) => x !== f.id))} />I checked it in the paper</label>}</> : f.status === 'verified' ? 'Confirmed' : f.ready === 'absent' ? 'Look in the paper. Saves as not reported' : f.ready ? (f.read_twice ? 'Quote is on the page. Read twice, same answer' : f.read_once ? 'Quote is on the page. The second reading did not find it' : 'Quote is on the page') : f.note || 'DALIL gave no answer'}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      {fields && left.length > 0 && <p className="warn">{left.length} {left.length === 1 ? 'value needs' : 'values need'} you. <a href={`#/p/${project.id}/extract/${key}`}>Fix them beside the PDF</a>.</p>}
      {fields && todo(paper) && (
        <div className="bar">
          <button className="primary" disabled={busy || !reviewerId || (!ready.length && paper.decision === 'include')} onClick={() => void act(async () => {
            await api.autoConfirm(project.id, key, reviewerId, Object.fromEntries(ready.map((f) => [f.id, f.value])), looked)
            if (!left.length) next()
            return api.auto(project.id)
          })}>{ready.length ? `Include this paper and confirm ${ready.length} ${ready.length === 1 ? 'value' : 'values'}` : 'Include this paper'}</button>
          <form className="row" onSubmit={(e) => { e.preventDefault(); void act(async () => {
            await api.decide(project.id, { study_id: paper.id, stage: 'fulltext', decision: 'exclude', reason, reviewer_id: reviewerId })
            next()
            return api.auto(project.id)
          }) }}>
            {project.criteria.exclusion.length
              ? <select className="auto" aria-label="Reason for excluding" value={reason} onChange={(e) => setReason(e.target.value)}><option value="">Or exclude because…</option>{project.criteria.exclusion.map((c) => <option key={c.code} value={c.code}>{c.text}</option>)}</select>
              : <input className="auto" aria-label="Reason for excluding" placeholder="Or exclude because…" value={reason} onChange={(e) => setReason(e.target.value)} />}
            {reason && <button disabled={busy || !reviewerId}>Exclude</button>}
          </form>
        </div>
      )}
    </>
  )
}

function TableStep({ project, state }: StepProps) {
  const [data, setData] = useState<AutoTable | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.autoTable(project.id).then(setData, (e) => setError(message(e)))
  }, [project.id, state])
  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading…</p>
  if (!data.rows.length) return <><h2>The table is empty</h2><p>Papers appear here once you have confirmed their values.</p></>
  return (
    <>
      <h2>Your confirmed values</h2>
      <p className="muted">{data.rows.filter((r) => !r.result).length} {data.rows.filter((r) => !r.result).length === 1 ? 'paper' : 'papers'}. Only values you confirmed are shown. The Excel file also has the quote, page and status of every value, and what each variable means.</p>
      <div className="table" tabIndex={0} role="region" aria-label="Table"><table>
        <thead><tr><th>Paper</th>{data.fields.map((f) => <th key={f}>{f}</th>)}</tr></thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.result ?? r.key}>
              <td><a href={`#/p/${project.id}/extract/${r.key}`}>{r.author || r.title} {r.year}</a>{r.result && `: ${r.name}`}</td>
              {r.cells.map((c, i) => <td key={i} title={c?.quote ? `“${c.quote}” page ${c.page}` : undefined}>{c ? c.value : ''}</td>)}
            </tr>
          ))}
        </tbody>
      </table></div>
      <div className="row"><a className="button" href={api.extractedFile(project.id, 'xlsx')} download>Download for Excel</a><a className="button" href={api.extractedFile(project.id, 'csv')} download>CSV for R, SPSS or Stata</a><a className="button" href={api.autoTableFile(project.id)} download>CSV with quotes</a>{!project.stages.find((s) => s.name === 'Risk of bias')?.locked && <a className="button primary" href={`#/p/${project.id}/rob`}>Next: judge the risk of bias</a>}</div>
      <section><h3>Send the studies to Zotero or EndNote</h3><ExportCitations pid={project.id} revision={state} /></section>
    </>
  )
}
