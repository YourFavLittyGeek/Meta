import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type AdviceData, type AdviceItem, type Project } from './api'
import { Murph } from './Murph'
import { Working } from './Working'

const MODES = [
  ['quiet', 'Quiet', 'No advice. The AI only answers when you ask.'],
  ['advice', 'Advice', 'Tells you what is worth doing. Nothing starts by itself.'],
  ['work', 'Work with me', 'Also reads new PDFs by itself and prepares values and risk of bias as drafts. You check each one.'],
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

/** The pictures on the stops of the slider: asleep, an idea, working */
const MODE_ICONS: Record<string, React.ReactNode> = {
  quiet: <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" />,
  advice: <path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z" />,
  work: <path d="M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8zM18 15l.9 2.1 2.1.9-2.1.9L18 21l-.9-2.1L15 18l2.1-.9z" />,
}
const toSettings = () => { sessionStorage.setItem('settings-tab', 'AI'); location.hash = '#/settings' }

/** Quiet, Advice or Work with me: a slider at the top of the project, with Murph's eye as its thumb */
export function Modes({ project, data, setData }: { project: Project; data: AdviceData | null; setData: (d: AdviceData) => void }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!data) return null
  const at = Math.max(0, MODES.findIndex(([id]) => id === data.mode))
  const choose = async (mode: string, consent = false) => {
    setAsking(false)
    setBusy(true)
    setError('')
    try {
      setData(await api.aiMode(project.id, mode, consent))
      if (mode === 'work') { await api.prepare(project.id, true); setData(await api.advice(project.id)) }
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const pick = (id: string) => {
    if (busy || id === data.mode) return
    if (id === 'work' && !project.ai.ready) return toSettings() // a stop that leads somewhere, not a grey button
    if (id === 'work' && !project.ai.local && !data.agreed) return setAsking(true)
    void choose(id)
  }
  const keys = (e: React.KeyboardEvent) => {
    const step = e.key === 'ArrowRight' || e.key === 'ArrowUp' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowDown' ? -1 : 0
    const next = MODES[at + step]
    if (!step || !next) return
    e.preventDefault()
    pick(next[0])
  }
  const mood = data.job.running ? 'thinking' as const : 'rest' as const
  return (
    <span className="mode-switch" data-mode={data.mode}>
      <span className="ai-slider" role="radiogroup" aria-label="How much Murph does" style={{ '--at': at } as React.CSSProperties} onKeyDown={keys} data-busy={busy || undefined}>
        <span className="ai-fill" aria-hidden="true" />
        <span className="ai-thumb" aria-hidden="true"><Murph size={28} mood={mood} /></span>
        {MODES.map(([id, name, about], i) => {
          const off = id === 'work' && !project.ai.ready
          return (
            <button key={id} type="button" role="radio" aria-checked={i === at} aria-label={name} tabIndex={i === at ? 0 : -1} data-passed={i < at || undefined}
              title={off ? `${about} Set up the AI in Settings first.` : about} onClick={() => pick(id)}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{MODE_ICONS[id]}</svg>
            </button>
          )
        })}
      </span>
      <span className="ai-name" aria-hidden="true">{MODES[at][1]}</span>
      {asking && (
        <span className="ask pop-ask" role="alertdialog" aria-label="Agree to send papers">
          <span>“Work with me” sends the text of papers in this project to {project.ai.name}, an outside service. Murph asks only once for each project on this computer.</span>
          <span className="row"><button className="primary" onClick={() => void choose('work', true)}>Agree and start</button><button onClick={() => setAsking(false)}>Cancel</button></span>
        </span>
      )}
      {error && <span className="error" role="alert">{error}</span>}
    </span>
  )
}

export function Advice({ project, view, item, data, setData, onAsk, reload }: {
  project: Project; view: string; item: string | null; data: AdviceData | null; setData: (d: AdviceData) => void; onAsk: (question: string) => void; reload: () => void
}) {
  const [asking, setAsking] = useState<AdviceItem | 'work' | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  useEffect(() => { setAsking(null); setError(''); setNote('') }, [view, project.id])
  if (!data) return null
  const pid = project.id
  const here = adviceHere(data, view, item)
  const first = here[0] ?? data.items[0]
  const rest = [...here, ...data.items.filter((i) => !here.includes(i))].filter((i) => i !== first)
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
  const choose = (mode: string, consent = false) => act(async () => { setData(await api.aiMode(pid, mode, consent)); if (mode === 'work') { await api.prepare(pid, true); setData(await api.advice(pid)) } })
  const start = (i: AdviceItem, consent: boolean) => act(async () => {
    const { do: job } = i
    if (job?.kind === 'search') {
      setNote((await api.applySuggestion(pid, { type: 'search', source: job.source, query: job.query, from_protocol: true, title: '', detail: '', button: '' }, false)).message)
      reload()
    } else if (job?.kind === 'job') {
      if (consent) await api.aiMode(pid, data.mode, true)
      await api.autoRun(pid, job.what!, { consent: true })
      setData(await api.advice(pid))
    }
  })
  const doIt = (i: AdviceItem) => (i.do?.kind === 'job' && i.do.sends && !data.agreed && !project.ai.local ? setAsking(i) : void start(i, false))
  const say = (how: 'later' | 'never' | 'restore', i?: AdviceItem) => act(async () => setData(await api.sayAdvice(pid, how, i?.id ?? '', i?.text ?? '')))
  const buttons = (i: AdviceItem) => (
    <div className="row">
      {i.do && (i.do.kind === 'open' ? <a className="button primary" href={`#/p/${pid}/${i.do.view}`}>{i.do.label}</a> : <button className="primary" disabled={busy} onClick={() => doIt(i)}>{busy ? 'Working…' : i.do.label}</button>)}
      <button disabled={busy} onClick={() => void say('later', i)}>Not now</button>
    </div>
  )
  const more = (i: AdviceItem) => (
    <p className="links">
      {project.ai.ready && <button className="link" onClick={() => onAsk(`Murph advises: “${i.text}”. ${i.why} What does this mean for my review, and how do I do it?`)}>Explain more</button>}
      <button className="link" disabled={busy} onClick={() => void say('never', i)}>Don't show again</button>
    </p>
  )
  return (
    <section className="advice" aria-label="Advice from Murph">
      {data.job.running ? view !== 'auto' && <Working job={data.job} onStop={() => api.autoStop(pid)} /> : OURS.includes(data.job.kind) && (
        <>
          {data.job.error ? <p className="error" role="alert">{data.job.error}</p> : data.job.failed > 0 && <p className="warn">{data.job.failed} {data.job.failed === 1 ? 'paper' : 'papers'} could not be prepared. Do {data.job.failed === 1 ? 'it' : 'them'} by hand.</p>}
          {data.job.error && data.mode === 'work' && <div><button disabled={busy} onClick={() => void choose('work')}>Try again</button></div>}
        </>
      )}
      {asking && (
        <div className="ask" role="alertdialog" aria-label="Agree to send papers">
          <p>This sends the text of papers in this project to {project.ai.name}, an outside service. Murph asks only once for each project on this computer.</p>
          <div className="row"><button className="primary" disabled={busy} onClick={() => void (asking === 'work' ? choose('work', true) : start(asking, true))}>Agree and start</button><button onClick={() => setAsking(null)}>Cancel</button></div>
        </div>
      )}
      {!asking && first && !data.job.running && (
        <div className="tip" data-must={first.must || undefined}>
          <h3>{first.text}</h3>
          <p className="muted">{!here.length && `${PAGES[first.view]}. `}{first.why}</p>
          {buttons(first)}
          {more(first)}
        </div>
      )}
      {note && <p role="status">{note}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {!data.job.running && rest.length > 0 && (
        <details className="tips">
          <summary>{rest.length} more</summary>
          <ul>
            {rest.map((i) => (
              <li key={i.id}>
                <details><summary>{i.must && <i className="bead" data-state="problem" role="img" aria-label="To fix" />}<span>{i.text}</span>{!here.includes(i) && <small>{PAGES[i.view]}</small>}</summary><p className="muted">{i.why}</p>{buttons(i)}{more(i)}</details>
              </li>
            ))}
          </ul>
        </details>
      )}
      {project.double && data.mode === 'work' && <p className="muted">Two people work independently here, so Murph prepares nothing that could sway them.</p>}
      {data.hidden > 0 && <button className="link" disabled={busy} onClick={() => void say('restore')}>Show {data.hidden} hidden {data.hidden === 1 ? 'tip' : 'tips'} again</button>}
    </section>
  )
}
