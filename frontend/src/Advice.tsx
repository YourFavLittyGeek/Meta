import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type AdviceData, type AdviceItem, type Project } from './api'
import { lessonOf } from './lessons'
import { Working } from './Working'

const MODES = [
  ['quiet', 'Quiet', 'No advice. The AI only answers when you ask.'],
  ['advice', 'Advice', 'Tells you what is worth doing. Nothing starts by itself.'],
  ['work', 'Work with me', 'Also reads new PDFs by itself, prepares values and risk of bias as drafts, and reads through the review after each stage. You check everything.'],
] as const
const PAGES: Record<string, string> = {
  protocol: 'Protocol', search: 'Search', screen: 'Screening', fulltext: 'Full text', extract: 'Extraction', rob: 'Risk of bias', analysis: 'Analysis', prisma: 'PRISMA', files: 'Files', check: 'Final check',
}
const OURS = ['fill', 'bias', 'prepare', 'review'] // work that this panel starts and reports on
const AUTO: Record<string, string> = { search: 'search', screen: 'screen', papers: 'fulltext', values: 'extract', table: 'extract' }

/** The page that advice belongs to, also in automatic mode */
export const adviceHere = (data: AdviceData | null, view: string, item: string | null) => {
  const page = view === 'auto' ? AUTO[item ?? ''] ?? '' : view === 'pdfs' ? 'fulltext' : view
  return data?.items.filter((i) => i.view === page) ?? []
}

/** Loads the advice again after every change, and lets the AI start in the mode “Work with me”. */
export function useAdvice(project: Project | null, revision: number, onDone: () => void) {
  const [data, setData] = useState<AdviceData | null>(null)
  const pid = project?.id
  const done = useRef(onDone)
  done.current = onDone
  const load = useCallback(async () => {
    if (!pid || project?.draft) return
    const now = await api.advice(pid)
    setData(now)
    if (now.mode === 'work' && !now.job.running && (await api.prepare(pid)).started) setData(await api.advice(pid))
  }, [pid, project, revision])
  // After quick decisions it looks once, at the end. The page works without advice
  const first = useRef(true)
  useEffect(() => {
    const timer = setTimeout(() => { first.current = false; void load().catch(() => {}) }, first.current ? 0 : 700)
    return () => clearTimeout(timer)
  }, [load])
  const busy = data?.job.running
  useEffect(() => {
    if (!busy || !pid) return
    let live = true
    const timer = setInterval(() => void api.advice(pid).then((d) => { if (live) { setData(d); if (!d.job.running) done.current() } }, () => {}), 2000)
    return () => { live = false; clearInterval(timer) }
  }, [busy, pid])
  return [data, setData] as const
}

/** Quiet, Advice or Work with me: at the top of the project, where it is seen */
export function Modes({ project, ai, data, setData }: { project: Project; ai: { ready: boolean; problem: string }; data: AdviceData | null; setData: (d: AdviceData) => void }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('') // what the mode that was just pressed does
  useEffect(() => { if (!note) return; const t = setTimeout(() => setNote(''), 9000); return () => clearTimeout(t) }, [note])
  if (!data) return null
  const blocked = !project.ai.ready ? 'This needs an AI. Set it up first.' : ai.problem
  const choose = async (mode: string, consent = false) => {
    setAsking(false)
    setNote('')
    setBusy(true)
    setError('')
    try {
      setData(await api.aiMode(project.id, mode, consent))
      if (mode === 'work') { await api.prepare(project.id, true); setData(await api.advice(project.id)) }
      setNote(MODES.find(([id]) => id === mode)![2])
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <span className="mode-switch">
      <span className="seg" role="group" aria-label="How much DALIL does">
        {MODES.map(([id, name, about]) => (
          <button key={id} aria-pressed={data.mode === id} title={about} disabled={busy} data-blocked={(id === 'work' && !!blocked) || undefined}
            onClick={() => (id === 'work' && blocked ? setNote(blocked) : id === 'work' && !project.ai.local && !data.agreed ? setAsking(true) : void choose(id))}>{name}</button>
        ))}
      </span>
      {asking && (
        <span className="ask pop-ask" role="alertdialog" aria-label="Agree to send papers">
          <span>This sends the text of papers in this project to {project.ai.name}, an outside service. DALIL asks only once for each project on this computer.</span>
          <span className="row"><button className="primary" onClick={() => void choose('work', true)}>Agree and start</button><button onClick={() => setAsking(false)}>Cancel</button></span>
        </span>
      )}
      {(note || error) && !asking && (
        <span className="ask pop-ask" role={error ? 'alert' : 'status'}>
          <span>{error || note}</span>
          {(error || note === blocked) && <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>Open Settings</a>}
        </span>
      )}
    </span>
  )
}

/** What the buttons of a tip do, the same in the panel, in the eye and in the chat. */
function useActs(project: Project, data: AdviceData | null, setData: (d: AdviceData) => void, reload: () => void) {
  const [asking, setAsking] = useState<AdviceItem | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const pid = project.id
  const act = async (work: () => Promise<unknown>) => {
    setBusy(true)
    setError('')
    try {
      await work()
      setAsking(null)
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const start = (i: AdviceItem, consent: boolean) => act(async () => {
    const { do: job } = i
    if (job?.kind === 'search') {
      setNote((await api.applySuggestion(pid, { type: 'search', source: job.source, query: job.query, from_protocol: true, title: '', detail: '', button: '' }, false)).message)
      reload()
    } else if (job?.kind === 'job') {
      if (consent) await api.aiMode(pid, data!.mode, true)
      await api.autoRun(pid, job.what!, { consent: true })
      setData(await api.advice(pid))
    }
  })
  const doIt = (i: AdviceItem) => (i.do?.kind === 'job' && i.do.sends && !data!.agreed && !project.ai.local ? setAsking(i) : void start(i, false))
  const say = (how: 'later' | 'never' | 'restore', i?: AdviceItem) => act(async () => setData(await api.sayAdvice(pid, how, i?.id ?? '', i?.text ?? '')))
  return { asking, setAsking, busy, error, setError, note, setNote, act, start, doIt, say }
}
type Acts = ReturnType<typeof useActs>

const Buttons = ({ pid, tip: i, acts, onDone }: { pid: string; tip: AdviceItem; acts: Acts; onDone?: () => void }) => (
  <div className="row">
    {i.do && (i.do.kind === 'open' ? <a className="button primary" href={`#/p/${pid}/${i.do.view}`} onClick={onDone}>{i.do.label}</a> : <button className="primary" disabled={acts.busy} onClick={() => acts.doIt(i)}>{acts.busy ? 'Working…' : i.do.label}</button>)}
    <button disabled={acts.busy} onClick={() => void acts.say('later', i).then(onDone)}>Not now</button>
  </div>
)
const More = ({ tip: i, acts, onMore, onDone }: { tip: AdviceItem; acts: Acts; onMore?: () => void; onDone?: () => void }) => (
  <p className="links">
    {onMore && <button className="link" onClick={onMore}>Tell me more</button>}
    <button className="link" disabled={acts.busy} onClick={() => void acts.say('never', i).then(onDone)}>Don't show again</button>
  </p>
)
const Agree = ({ project, acts }: { project: Project; acts: Acts }) => (
  <div className="ask" role="alertdialog" aria-label="Agree to send papers">
    <p>This sends the text of papers in this project to {project.ai.name}, an outside service. DALIL asks only once for each project on this computer.</p>
    <div className="row"><button className="primary" disabled={acts.busy} onClick={() => void acts.start(acts.asking!, true)}>Agree and start</button><button onClick={() => acts.setAsking(null)}>Cancel</button></div>
  </div>
)

/** One tip with its buttons, in the eye and in the chat */
export function Tip({ project, tip, data, setData, reload, here, onMore, onDone, lesson }: {
  project: Project; tip: AdviceItem; data: AdviceData; setData: (d: AdviceData) => void; reload: () => void; here: string; onMore?: () => void; onDone?: () => void; lesson?: boolean
}) {
  const acts = useActs(project, data, setData, reload)
  const learn = lesson && lessonOf(PAGES[tip.view])
  if (acts.asking) return <Agree project={project} acts={acts} />
  return (
    <div className="tip" data-must={tip.must || undefined}>
      <h3>{tip.text}</h3>
      <p className="muted">{tip.view !== here && !tip.ai && PAGES[tip.view] && `${PAGES[tip.view]}. `}{tip.why}</p>
      {acts.note ? <p role="status">{acts.note}</p> : <Buttons pid={project.id} tip={tip} acts={acts} onDone={onDone} />}
      <More tip={tip} acts={acts} onMore={onMore} onDone={onDone} />
      {learn && <p><a href={`#/lessons/${learn.id}`}>Lesson: {learn.title}</a></p>}
      {acts.error && <p className="error" role="alert">{acts.error}</p>}
    </div>
  )
}

export function Advice({ project, view, item, data, setData, onAsk, reload }: {
  project: Project; view: string; item: string | null; data: AdviceData | null; setData: (d: AdviceData) => void; onAsk: (tip: AdviceItem) => void; reload: () => void
}) {
  const acts = useActs(project, data, setData, reload)
  const { asking, busy, error, note, act, say } = acts
  useEffect(() => { acts.setAsking(null); acts.setError(''); acts.setNote('') }, [view, project.id])
  if (!data) return null
  const pid = project.id
  const here = adviceHere(data, view, item)
  const first = here[0] ?? data.items[0]
  const rest = [...here, ...data.items.filter((i) => !here.includes(i))].filter((i) => i !== first)
  const again = () => act(async () => { await api.prepare(pid, true); setData(await api.advice(pid)) })
  return (
    <section className="advice" aria-label="Advice from DALIL">
      {data.job.running ? view !== 'auto' && <Working job={data.job} onStop={() => api.autoStop(pid)} /> : OURS.includes(data.job.kind) && (
        <>
          {data.job.error ? <p className="error" role="alert">{data.job.error}</p> : data.job.failed > 0 && <p className="warn">{data.job.failed} {data.job.failed === 1 ? 'paper' : 'papers'} could not be prepared. Do {data.job.failed === 1 ? 'it' : 'them'} by hand.</p>}
          {data.job.error && data.mode === 'work' && <div><button disabled={busy} onClick={() => void again()}>Try again</button></div>}
        </>
      )}
      {asking && <Agree project={project} acts={acts} />}
      {!asking && first && (
        <div className="tip" data-must={first.must || undefined}>
          <h3>{first.text}</h3>
          <p className="muted">{!here.length && PAGES[first.view] && `${PAGES[first.view]}. `}{first.why}</p>
          <Buttons pid={pid} tip={first} acts={acts} />
          <More tip={first} acts={acts} onMore={() => onAsk(first)} />
        </div>
      )}
      {note && <p role="status">{note}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {rest.length > 0 && (
        <details className="tips">
          <summary>{rest.length} more</summary>
          <ul>
            {rest.map((i) => (
              <li key={i.id}>
                <details><summary>{i.must && <i className="bead" data-state="problem" role="img" aria-label="To fix" />}<span>{i.text}</span>{!here.includes(i) && <small>{i.ai ? 'Idea of the AI' : PAGES[i.view]}</small>}</summary><p className="muted">{i.why}</p><Buttons pid={pid} tip={i} acts={acts} /><More tip={i} acts={acts} onMore={() => onAsk(i)} /></details>
              </li>
            ))}
          </ul>
        </details>
      )}
      {project.double && data.mode === 'work' && <p className="muted">Two people work independently here, so DALIL prepares nothing that could sway them.</p>}
      {data.hidden > 0 && <button className="link" disabled={busy} onClick={() => void say('restore')}>Show {data.hidden} hidden {data.hidden === 1 ? 'tip' : 'tips'} again</button>}
    </section>
  )
}
