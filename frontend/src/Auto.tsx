import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, SOURCES, type AutoField, type AutoPaper, type AutoState, type AutoTable, type SearchData, type Project, type StudyRecord, type Verdict } from './api'
import { Marked, Verdicts, Why } from './Evidence'
import { ExportCitations } from './Export'
import { checkKey, KnownPapers, type Checked } from './Known'
import { AbstractPractice, PaperPractice } from './Practice'
import { DropBox } from './DropBox'
import { FullTextReview } from './FullTextReview'
import { Working } from './Working'
import { Status } from './Records'
import { LookAgain, SuggestionScores } from './LookAgain'
import { Words } from './Words'
import { SourceTile } from './Tile'
import type { ViewProps } from './Workspace'
import { SaveFiles } from './Picture'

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
    let seen = ''
    let last = Date.now()
    let asking = false
    const look = async () => {
      if (asking) return // a slow answer must not pile up more questions
      asking = true
      try {
        const job = await api.autoJob(pid)
        // Everything else is large, so it is loaded again only when a paper is done, or the work has ended
        const now = `${job.kind} ${job.done}`
        if (!job.running || (seen && now !== seen && (!job.kind.startsWith('screen') || Date.now() - last > 8000))) { last = Date.now(); await refresh() } else setState((s) => s && { ...s, job })
        seen = now
      } catch { /* the next look tries again */ }
      asking = false
    }
    const timer = setInterval(() => void look(), 1000)
    return () => {
      clearInterval(timer)
      void reload() // the stages in the panel, once the work has ended
    }
  }, [running, refresh, reload, pid])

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
  const Body = shown && { search: SearchStep, screen: ScreenStep, papers: null, values: ValuesStep, table: TableStep }[shown]
  const step = state && { ...props, state, act, refresh, busy: busy || running, agreed: project.ai.local || agreed, consent }
  const notices = (
        <>
          {(shown === 'values' || shown === 'table') && (
            <div className="seg" role="group" aria-label="Extraction">
              {([['values', 'Check the values'], ['table', 'Finished table']] as const).map(([id, name]) => can(id) ? <a key={id} href={`#/p/${pid}/auto/${id}`} aria-current={shown === id || undefined}>{name}</a> : <span key={id}>{name}</span>)}
            </div>
          )}
          {!project.ai.ready && <div className="notice"><p>Automatic mode needs an AI. <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>Set it up in Settings</a>.</p></div>}
          {!reviewerId && <div className="notice"><p>Enter your name in the panel first, so what you confirm is recorded under it.</p></div>}
          {state?.job.running && (
            <Working job={state.job} paper={state.papers.find((p) => p.id === state.job.paper)?.title} onStop={() => act(() => api.autoStop(pid))} />
          )}
          {(error || (!running && state?.job.error)) && <p className="error" role="alert">{error || state?.job.error}</p>}
          {!state && !error && <p className="muted">Loading…</p>}
          {state && !running && state.duplicates > 0 && shown !== 'search' && <div className="notice"><p>{state.duplicates} {state.duplicates === 1 ? 'pair of papers looks' : 'pairs of papers look'} like the same study. <a href={`#/p/${pid}/search`}>Check them</a> before you go on, so that no study counts twice.</p></div>}
          {state && !running && state.known_missing.length > 0 && <div className="notice"><p>{state.known_missing.length === 1 ? 'A paper you named is' : `${state.known_missing.length} papers you named are`} not among the results: {state.known_missing.join('; ')}. <a href={`#/p/${pid}/auto/search`}>Search again</a> with a higher limit or more words before you go on.</p></div>}
          {state && !running && shown === 'papers' && <Missed pid={project.id} when={state} />}
          {state && !running && ['papers', 'values', 'table'].includes(shown ?? '') && <NewVariables {...props} state={state} act={act} busy={busy} agreed={project.ai.local || agreed} consent={consent} />}
        </>
  )
  if (step && shown === 'papers') return <PapersStep {...step} notices={notices} />
  return (
    <div className="columns">
      <main>
        <div className="setup wide">
          {notices}
          {step && Body && !(running && shown === 'search') && <Body key={shown} {...step} />}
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
      setKnown((k) => k || d.known.text)
      show(d)
    }, (e) => setError(message(e)))
  }, [project.id, state.records.length])
  const show = (d: SearchData) => {
    setData(d)
    setRows(d.sources.filter((s) => s.online && ['pubmed', 'openalex', 'europepmc'].includes(s.id)).map((s) => ({ source: s.id, query: s.last_query ?? s.in_place ?? s.query, limit: Math.min(200, s.cap ?? 200), on: !!(s.last_query ?? s.query) })))
  }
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
      <p className="muted">This comes from your plan. Next, Murph reads the abstracts and suggests what to include.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data?.runs.map((r) => <p key={r.id}>{SOURCES[r.source]}: {r.found.toLocaleString()} found, {r.saved.toLocaleString()} saved.{r.saved < r.found && <span className="warn"> The rest was not looked at. Raise the limit for a complete review.</span>}</p>)}
      {data && !rows.length && <p className="warn">PubMed and OpenAlex are switched off. Turn one on under <a href="#/plugins">Plugins</a>.</p>}
      {data && rows.length > 0 && <Words pid={project.id} data={data} onChange={show} />}
      {rows.map((r, i) => (
        <section className="sheet" key={r.source}>
          <label className="option"><SourceTile id={r.source} name={SOURCES[r.source]} /><strong className="grow">{SOURCES[r.source]}</strong><input type="checkbox" role="switch" className="switch" checked={r.on} onChange={(e) => set(i, { on: e.target.checked })} /></label>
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

const GROUPS = [['uncertain', 'Murph is unsure'], ['include', 'Suggested to include'], ['exclude', 'Suggested to exclude'], ['none', 'No suggestion']] as const

function ScreenStep(props: StepProps) {
  if (props.project.double) return <TwoDecide {...props} />
  return props.state.practice.status ? <AbstractPractice {...props} /> : <Suggestions {...props} />
}

/** Two people decide independently, so nothing is confirmed in one go here. */
function TwoDecide({ project, state, act, busy, agreed, consent }: StepProps) {
  const open = state.records.filter((r) => r.decision === null).length
  return (
    <>
      <h2>{open ? 'Two reviewers decide' : 'Screening is done'}</h2>
      <p>{open ? `${open} of ${state.records.length} papers still need a decision from one or both reviewers. Each of you judges them alone on the Screening page.` : 'Both reviewers have decided on every paper.'}</p>
      {state.waiting > 0 && !busy && (
        <section className="sheet">
          <p>Murph can suggest a decision for {state.waiting === 1 ? 'one paper' : `${state.waiting} papers`}. It is hidden until you have decided, unless you choose to see it.</p>
          {consent}
          <div><button disabled={!agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'screen', { consent: agreed }))}>Let Murph read {state.waiting === 1 ? 'it' : 'them'}</button></div>
        </section>
      )}
      <div><a className="button primary" href={`#/p/${project.id}/screen`}>Open the Screening page</a></div>
      <Again {...{ project, state, act, busy, agreed, consent }} />
    </>
  )
}

/** Suggestions that no longer fit the rules, or that were made before the reviewer corrected some. */
function Again({ project, state, act, busy, agreed, consent }: Pick<StepProps, 'project' | 'state' | 'act' | 'busy' | 'agreed' | 'consent'>) {
  const { old, corrections, ids } = state.again
  if (!ids || busy) return null
  return (
    <section className="sheet" aria-label="Read again">
      {old > 0 && <p><strong>{old} {old === 1 ? 'suggestion is' : 'suggestions are'} out of date.</strong> You changed the protocol or how much a criterion counts after Murph read {old === 1 ? 'this paper' : 'these papers'}.</p>}
      {corrections > 0 && <p>You decided differently from Murph on {corrections} papers. It can read the others again with your decisions as examples.</p>}
      {consent}
      <div><button disabled={!agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'screen_again', { consent: agreed }))}>Read {ids} {ids === 1 ? 'paper' : 'papers'} again</button></div>
    </section>
  )
}

/** The reviewer judges a random part of what Murph would exclude, before the rest is confirmed in one go. */
function RandomCheck({ project, state, act, busy, reviewerId }: StepProps) {
  const check = state.check
  if (!check?.status) return null
  const share = (x: number) => `${Math.ceil(100 * x)}%`
  if (check.status === 'offer') {
    return (
      <section className="sheet" aria-label="Random check">
        <p><strong>Check some exclusions first.</strong> Murph would exclude {check.others} papers. Judge {check.total} of them yourself, picked at random, to see how often it is wrong. Your decisions count.</p>
        <div><button className="primary" disabled={busy || !reviewerId} onClick={() => void act(() => api.excludeCheck(project.id, { action: 'start' }))}>Check {check.total} papers</button></div>
      </section>
    )
  }
  if (check.status === 'done') {
    return (
      <section className="sheet" aria-label="Random check">
        <p className={check.kept ? 'warn' : undefined}><strong>You kept {check.kept} of the {check.total} papers you checked.</strong> {check.kept ? check.others ? 'So Murph would have lost papers. Go through the other exclusions one by one, or make your rules clearer and let it read them again.' : 'They are saved as you decided.' : 'Murph was right each time.'}</p>
        {check.others > 0 && <p className="muted">This is a sample, not proof: among the other {check.others}, up to about {share(check.most ?? 1)} could still be wrong.</p>}
      </section>
    )
  }
  const r = state.records.find((x) => x.id === check.left[0])
  const done = check.total - check.left.length
  return (
    <section className="sheet" aria-label="Random check">
      <h3>Random check: {done + 1} of {check.total}</h3>
      <progress value={done} max={check.total} aria-label="Papers checked" />
      <p className="muted">Murph would exclude this paper. Its reason is hidden, so that you judge for yourself.</p>
      {r && <article className="practice"><h3><Marked text={r.title || 'Untitled'} words={project.keywords} /></h3><p className="muted">{[r.authors[0], r.journal, r.year].filter(Boolean).join(', ')}</p><p><Marked text={r.abstract ?? 'No abstract'} words={project.keywords} /></p></article>}
      <div className="decide"><Verdicts label="Your decision" value={null} disabled={busy || !reviewerId} onChoose={(v) => void act(() => api.excludeCheck(project.id, { action: 'answer', id: check.left[0], decision: v, reviewer_id: reviewerId }))} /></div>
    </section>
  )
}

function Suggestions(props: StepProps) {
  const { project, state, act, busy, agreed, consent, reviewerId, onUnsaved } = props
  const [changes, setChanges] = useState<Record<string, Verdict>>({})
  const [ahead, setAhead] = useState(false)
  const changed = Object.keys(changes).length > 0
  useEffect(() => {
    onUnsaved(changed)
    return () => onUnsaved(false)
  }, [changed, onUnsaved])
  const open = state.records.filter((r) => r.decision === null)
  const choice = (r: StudyRecord) => changes[r.id] ?? r.ai?.decision
  const ready = open.filter(choice)
  const mayRead = agreed && project.ai.ready && state.field_count > 0
  const count = (v: Verdict) => ready.filter((r) => choice(r) === v).length
  if (!state.records.length) return <p>The search found nothing. <a href={`#/p/${project.id}/auto/search`}>Change the search</a> and try again.</p>
  if (!open.length) {
    const kept = state.records.filter((r) => r.decision === 'include' || r.decision === 'uncertain').length
    return <><h2>Screening is done</h2><p>{kept} of {state.records.length} papers go on to the full text. To change a decision, use the <a href={`#/p/${project.id}/screen`}>Screening page</a>.{!kept && <> Nothing was included, so there is nothing to read. <a href={`#/p/${project.id}/auto/search`}>Search again</a> with other words.</>}</p><LookAgain pid={project.id} stage="abstract" when={state} onOpen={(id) => { location.hash = `#/p/${project.id}/screen/${id}` }} /><SuggestionScores pid={project.id} when={state} /></>
  }
  return (
    <>
      <h2>Check Murph's suggestions</h2>
      <p className="muted">Look through each group and change what is wrong. Papers left as Unsure are kept and read in full. Nothing counts until you confirm.</p>
      {state.waiting > 0 && !busy && (
        <section className="sheet">
          <p>{state.waiting} {state.waiting === 1 ? 'paper has' : 'papers have'} no suggestion yet.</p>
          {consent}
          <div><button disabled={!agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'screen', { consent: agreed }))}>Let Murph read {state.waiting === 1 ? 'it' : 'them'}</button></div>
        </section>
      )}
      <Again {...props} />
      <RandomCheck {...props} />
      {state.check?.status !== 'open' && GROUPS.map(([id, name]) => {
        const rows = open.filter((r) => (r.ai?.decision ?? 'none') === id)
        if (!rows.length) return null
        return (
          <section key={id}>
            <h3 className="group-name"><i className="bead" data-verdict={id === 'none' ? undefined : id} />{name}<small>{rows.length}</small></h3>
            <ul className="options judged">{rows.map((r) => <Row key={r.id} record={r} project={project} choice={choice(r)} onChoose={(v) => setChanges({ ...changes, [r.id]: v })} />)}</ul>
          </section>
        )
      })}
      {state.check?.status !== 'open' && <div className="bar">
        <button className={state.check?.status === 'offer' ? undefined : 'primary'} disabled={busy || !reviewerId || !ready.length} onClick={() => void act(async () => {
          const next = await api.autoScreening(project.id, reviewerId, ready.map((r) => ({ id: r.id, decision: choice(r)! })), ahead && mayRead, agreed)
          setChanges({})
          return next
        })}>Confirm {ready.length}{state.check?.status === 'offer' && ' without the check'} and get the PDFs</button>
        {mayRead && <label className="confirm"><input type="checkbox" checked={ahead} onChange={(e) => setAhead(e.target.checked)} /><span>Then read them right away<span className="muted"> · No waiting later, but it skips the practice papers</span></span></label>}
        <span className="tally">{([['include', 'include'], ['uncertain', 'unsure'], ['exclude', 'exclude']] as const).map(([v, word]) => <span key={v}><i className="bead" data-verdict={v} />{count(v)} {word}</span>)}</span>
      </div>}
    </>
  )
}

function Row({ record: r, project, choice, onChoose }: { record: StudyRecord; project: Project; choice: Verdict | undefined; onChoose: (v: Verdict) => void }) {
  const words = project.keywords
  return (
    <li>
      <div>
        <strong><Marked text={r.title || 'Untitled'} words={words} /></strong>
        <Status record={r} />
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
  return <section className="sheet"><p>{count} {count === 1 ? 'paper' : 'papers'} you may have missed: several of your papers cite {count === 1 ? 'it' : 'them'}, but the search did not find {count === 1 ? 'it' : 'them'}.</p><div><a className="button" href={`#/p/${pid}/map`}>Look at {count === 1 ? 'it' : 'them'} on the map</a></div></section>
}

/** Variables added after papers were read would otherwise stay empty in them. */
function NewVariables({ project, state, act, busy, agreed, consent }: Omit<StepProps, 'refresh'>) {
  const waiting = state.papers.filter((p) => p.new_fields && p.decision !== 'exclude' && p.retrieval !== 'not_retrieved')
  if (!waiting.length || ['fill', 'ready', 'compare'].includes(state.paper_practice.status)) return null
  const most = Math.max(...waiting.map((p) => p.new_fields))
  return (
    <section className="sheet">
      <p>{most} {most === 1 ? 'variable has' : 'variables have'} not been looked for in {waiting.length} {waiting.length === 1 ? 'paper that was' : 'papers that were'} already read. Values you confirmed stay as they are.</p>
      {consent}
      <div><button disabled={busy || !agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'read_new', { consent: agreed }))}>Collect {most === 1 ? 'it' : 'them'} from these papers</button></div>
    </section>
  )
}

/** The same screen as by hand, with what Murph can do for these papers above it. */
function PapersStep(props: StepProps & { notices: React.ReactNode }) {
  const { project, state, act, refresh, reload, busy, agreed, consent, notices } = props
  const [twice, setTwice] = useState(true)
  const [paper, setPaper] = useState<string | null>(null)
  const [many, setMany] = useState(false)
  const practising = state.paper_practice.status !== '' && state.paper_practice.status !== 'offer'
  const active = state.papers.filter((p) => p.decision !== 'exclude' && p.retrieval !== 'not_retrieved')
  const unsought = active.filter((p) => !p.has_pdf && p.retrieval === 'not_sought')
  const have = active.filter((p) => p.has_pdf)
  const missing = active.length - have.length
  const unread = have.filter((p) => !p.read)
  const pick = useCallback((id: string) => setPaper(id), [])
  const top = (
    <>
      {notices}
      {!busy && active.length > 0 && (
        <section className="todo">
          <p><strong>{have.length} of {active.length} papers have a PDF</strong>{have.length > unread.length && <span className="muted"> · {have.length - unread.length} read by Murph</span>}</p>
          {unread.length > 0 && !practising && <>{consent}<label className="confirm"><input type="checkbox" checked={twice} onChange={(e) => setTwice(e.target.checked)} /><span>Read every number twice<span className="muted"> · Safer, but takes longer</span></span></label></>}
          <div className="row">
            {unread.length > 0 && !practising && <button className="primary" disabled={!agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'read', { consent: agreed, twice }))}>Collect the values from {unread.length} {unread.length === 1 ? 'paper' : 'papers'}</button>}
            {unread.length > 1 && !practising && <button disabled={!agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(project.id, 'read', { consent: agreed, twice, one: true }))}>Try one paper first</button>}
            {unsought.length > 0 && <button onClick={() => void act(() => api.autoRun(project.id, 'pdfs'))}>Find {unsought.length} free {unsought.length === 1 ? 'PDF' : 'PDFs'}</button>}
            {missing > 1 && <button aria-expanded={many} onClick={() => setMany(!many)}>Add many PDFs at once</button>}
          </div>
        </section>
      )}
      {many && <DropBox project={project} onAdded={async () => { await refresh(); await reload() }} />}
      {state.paper_practice.status && <PaperPractice {...props} />}
    </>
  )
  return <FullTextReview {...props} itemKey={paper} open={pick} top={top} job={state.job} revision={props.revision + state.papers.filter((p) => p.has_pdf || p.read).length + (state.job.running ? 0 : 0.5)} onChanged={refresh} />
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
      <div>
        <p className="muted">Paper {read.indexOf(paper) + 1} of {read.length}, {read.filter((p) => !todo(p)).length} done</p>
        {read.length > 1 && <div className="beads" role="group" aria-label="Papers">{read.map((p) => <button key={p.key} type="button" title={p.title} aria-label={`${p.title}${todo(p) ? '' : ', done'}`} aria-current={p.key === key || undefined} data-state={todo(p) ? 'check' : 'verified'} onClick={() => setChosen(p.key)} />)}</div>}
        <h3>{paper.title}{paper.year ? ` (${paper.year})` : ''}</h3>
      </div>
      <p className="row"><a href={`/api/projects/${project.id}/papers/${key}/pdf`} target="_blank" rel="noreferrer">Open the PDF</a><a href={`#/p/${project.id}/extract/${key}`}>Correct values beside the PDF</a></p>
      <p className="muted">{results.length ? `Also has its own values for: ${results.join(', ')}. Check those beside the PDF.` : 'If the paper reports several groups or time points, add them beside the PDF.'}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!fields && !error && <p className="muted">Loading…</p>}
      {fields && (
        <div className="table" tabIndex={0} role="region" aria-label="Table"><table className="values">
          <thead><tr><th aria-label="State" /><th>Variable</th><th>Value</th><th>Quote from the paper</th><th>Status</th></tr></thead>
          <tbody>
            {fields.map((f) => (
              <tr key={f.id}>
                <td><i className="bead" data-state={f.status === 'verified' ? 'verified' : passed(f) ? 'check' : 'problem'} /></td>
                <td>{f.name}</td>
                <td><strong>{f.ready === 'absent' ? 'Not found' : (f.value ?? '')}</strong>{f.value && f.ready !== 'absent' && f.unit ? ` ${f.unit}` : ''}</td>
                <td>{f.quote && f.ready !== 'absent' && <>“{f.quote}” <span className="muted">page {f.page}</span></>}</td>
                <td className={f.status === 'problem' || f.checks.length ? 'warn' : 'muted'}>{f.checks.length > 0 ? <>{f.checks.join(' ')}{f.ready && <label className="confirm"><input type="checkbox" checked={looked.includes(f.id)} onChange={(e) => setLooked(e.target.checked ? [...looked, f.id] : looked.filter((x) => x !== f.id))} />I checked it in the paper</label>}</> : f.status === 'verified' ? 'Confirmed' : f.ready === 'absent' ? 'Look in the paper. Saves as not reported' : f.ready ? (f.read_twice ? 'Quote is on the page. Read twice, same answer' : f.read_once ? 'Quote is on the page. The second reading did not find it' : 'Quote is on the page') : f.note || 'Murph gave no answer'}</td>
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
      <div className="row"><SaveFiles what="the extracted values" files={[{ label: 'Excel', url: api.extractedFile(project.id, 'xlsx'), about: 'With the evidence for each value' }, { label: 'CSV', url: api.extractedFile(project.id, 'csv'), about: 'For R, SPSS or Stata' }, { label: 'CSV with quotes', url: api.autoTableFile(project.id), about: 'Each value with the words it came from' }]} />{!project.stages.find((s) => s.name === 'Risk of bias')?.locked && <a className="button primary" href={`#/p/${project.id}/rob`}>Next: judge the risk of bias</a>}</div>
      <section><h3>Send the studies to Zotero or EndNote</h3><ExportCitations pid={project.id} revision={state} /></section>
    </>
  )
}
