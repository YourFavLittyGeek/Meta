import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type Project } from './api'
import { Advice, adviceHere, Modes, useAdvice } from './Advice'
import { Analysis } from './Analysis'
import { Assistant, type Turn } from './Assistant'
import { AskPapers } from './AskPapers'
import { Auto } from './Auto'
import { Brought, Compare } from './Brought'
import { Chat } from './Chat'
import { AddPdfs } from './DropBox'
import { Extract } from './Extract'
import { Files } from './Files'
import { FinalCheck } from './FinalCheck'
import { FullTextReview } from './FullTextReview'
import { ASK, ASK_ABOUT, OPEN_CHAT } from './History'
import { Journey, Locked, nextStage, pageOf, stageOf } from './Journey'
import { Murph, type Mood } from './Murph'
import { Overview } from './Panel'
import { Numbers } from './Numbers'
import { Prisma } from './Prisma'
import { ProtocolView } from './Protocol'
import { RiskOfBias } from './RiskOfBias'
import { Screen } from './Screen'
import { Search } from './Search'
import { Working } from './Working'

const LibraryMap = lazy(() => import('./Library').then((m) => ({ default: m.LibraryMap })))
const StarMap = ({ project, panel }: ViewProps) => (
  <div className="columns"><main className="map-page"><Suspense fallback={<p className="muted">Loading…</p>}><LibraryMap pid={project.id} /></Suspense></main><aside aria-label="Project status">{panel}</aside></div>
)

export interface ViewProps {
  project: Project
  itemKey: string | null
  reviewerId: string
  reload: () => Promise<unknown>
  open: (key: string, replace?: boolean) => void
  panel: React.ReactNode
  /** Goes up when the assistant changed something, so the page loads it again */
  revision: number
  onUnsaved: (unsaved: boolean) => void
  /** How many pieces of advice wait for this page, for places where the panel is out of sight */
  tips: number
  /** The AI may read the papers of this project without asking again */
  agreed: boolean
  /** The AI is preparing something now */
  preparing: boolean
  /** Look again at once, after the page started the AI */
  refreshAdvice: () => void
}

const VIEWS = ['chat', 'auto', 'pdfs', 'protocol', 'search', 'screen', 'fulltext', 'extract', 'rob', 'analysis', 'prisma', 'map', 'numbers', 'check', 'files', 'brought', 'compare', 'ask'] as const

function startView(project: Project): string {
  if (project.draft) return 'chat'
  if (project.automatic) return 'auto'
  const stage = nextStage(project)
  return stage ? pageOf(project, stage, '').split('/').slice(3).join('/') : 'analysis'
}

export function Workspace({ pid, view, itemKey }: { pid: string; view: string | null; itemKey: string | null }) {
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState('')
  const [reviewer, choose] = useState(() => sessionStorage.getItem(`reviewer-${pid}`) ?? '')
  const setReviewer = (id: string) => { sessionStorage.setItem(`reviewer-${pid}`, id); choose(id) }
  const [turns, setTurns] = useState<Turn[]>([])
  const [chat, setChat] = useState('')
  const [revision, setRevision] = useState(0)
  const [unsaved, setUnsaved] = useState(false)
  const [question, setQuestion] = useState('')
  const [docked, setOpen] = useState(false) // the dock of Murph shows the conversation
  // The conversation goes on where it stopped, or the one chosen in Conversations opens
  useEffect(() => {
    let current = true
    const wanted = sessionStorage.getItem(OPEN_CHAT)
    sessionStorage.removeItem(OPEN_CHAT)
    if (wanted) setOpen(true)
    void (async () => {
      const id = wanted ?? (await api.conversations(pid)).find((c) => c.kind === 'assistant')?.id
      if (!id) return
      const saved = await api.conversation(pid, id)
      if (current) { setTurns((now) => (now.length ? now : saved.turns)); setChat((now) => now || saved.id) }
    })().catch(() => {}) // the page works without its history
    return () => { current = false }
  }, [pid])
  // The button for Murph shows the conversation, also when the panel is below the page or was scrolled away
  const [asked, setAsked] = useState(0)
  useEffect(() => {
    const show = () => { setOpen(true); setAsked((n) => n + 1) }
    const about = (e: Event) => { setQuestion((e as CustomEvent<string>).detail); setOpen(true) }
    addEventListener(ASK, show)
    addEventListener(ASK_ABOUT, about)
    return () => { removeEventListener(ASK, show); removeEventListener(ASK_ABOUT, about) }
  }, [])
  useEffect(() => {
    if (!asked) return
    const box = document.querySelector<HTMLElement>('.murph-dock .assistant'), notice = box?.querySelector('.noticed:last-child')
    box?.scrollIntoView({ block: 'nearest' })
    notice?.scrollIntoView({ block: 'nearest' })
    box?.querySelector('textarea')?.focus({ preventScroll: true })
  }, [asked])
  const latest = useRef(0)
  const reload = useCallback(async () => {
    const call = ++latest.current
    try {
      const p = await api.project(pid)
      if (call !== latest.current) return // a newer request is on its way
      setProject(p)
      setError('')
    } catch (e) {
      setError(message(e))
    }
  }, [pid])
  useEffect(() => void reload(), [reload])
  useEffect(() => {
    if (!project) return
    document.title = `${project.title} · Murph`
    dispatchEvent(new CustomEvent('project-shown', { detail: project })) // the sidebar shows its stages
  }, [project])

  const [advice, setAdvice] = useAdvice(project, revision, () => refresh())
  const known = VIEWS.find((v) => v === view)
  useEffect(() => {
    if (project && !known) location.replace(`#/p/${pid}/${startView(project)}`)
  }, [project, known, pid])
  const open = useCallback(
    (key: string, replace = false) => {
      const hash = `#/p/${pid}/${known}/${key}`
      if (replace) location.replace(hash)
      else location.hash = hash
    },
    [pid, known],
  )

  if (error && !project) return <main className="page"><p className="error" role="alert">{error}</p></main>
  if (!project || !known) return <main className="page"><p className="muted">Loading…</p></main>
  if (known === 'chat') return <Chat project={project} reload={reload} />
  // With two reviewers nobody is chosen for them, or one would decide under the name of the other
  const listed = project.reviewers.some((r) => r.id === reviewer) ? reviewer : ''
  const reviewerId = project.double ? (project.double.includes(listed) ? listed : '') : listed || project.reviewers[0]?.id || ''
  const Current = {
    auto: Auto, pdfs: AddPdfs, protocol: ProtocolView, search: Search, screen: Screen, fulltext: FullTextReview, extract: Extract, rob: RiskOfBias, analysis: Analysis, prisma: Prisma, map: StarMap, numbers: Numbers, check: FinalCheck, files: Files, brought: Brought, compare: Compare, ask: AskPapers,
  }[known]
  const stage = stageOf(project, known, itemKey)
  // Murph sends a paper it could not read to its own page, and adding PDFs early does no harm
  const early = known === 'auto' || known === 'pdfs' || (known === 'extract' && !!itemKey && project.automatic)
  const locked = stage?.locked && !early ? stage : null
  // Work in the background must not wipe a form that is being filled in
  const refresh = () => { if (!unsaved) setRevision((r) => r + 1); void reload() }
  const here = adviceHere(advice, known, itemKey).length
  const noticed = advice?.job.running ? 'thinking' as const : advice?.items.some((i) => i.must) ? 'warning' as const : 'rest' as const
  const first = adviceHere(advice, known, itemKey)[0] ?? advice?.items[0]
  const panel = (
    <Overview project={project} view={known} item={itemKey} reviewerId={reviewerId} onReviewer={setReviewer} reload={reload}>
      {advice?.job.running && known !== 'auto' && <Working job={advice.job} onStop={() => api.autoStop(pid)} />}
    </Overview>
  )
  const tipCount = advice?.items.length ?? 0
  const tipText = first && !advice?.job.running ? first.text : ''
  // One Murph for every page: a bar at the bottom that opens the conversation in place
  const dock = !project.draft && (<>
    {docked && <div className="dock-scrim" aria-hidden="true" onClick={() => setOpen(false)} />}
    <div className="murph-dock" data-open={docked || undefined}>
      {docked ? (
        <div className="dock-sheet" role="dialog" aria-label="Murph" onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false) }}>
          <button className="dock-close" aria-label="Close Murph" onClick={() => setOpen(false)}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg></button>
          <Assistant
            project={project} view={known} item={itemKey} turns={turns} setTurns={setTurns} chat={chat} setChat={setChat} unsaved={unsaved} question={question} onAsked={() => setQuestion('')}
            onChanged={() => { setRevision((r) => r + 1); void reload() }}
            noticed={noticed}
            notice={<Advice project={project} view={known} item={itemKey} data={advice} setData={setAdvice} onAsk={(q) => { setQuestion(q); setOpen(true) }} reload={refresh} />}
          />
        </div>
      ) : (
        <DockBar tip={tipText} must={!!first?.must} tips={tipCount} here={here} mood={noticed} onOpen={() => setOpen(true)} />
      )}
    </div>
  </>)
  return (
    <div className="workspace">
      <header>
        <h1>{project.title}</h1>
        <span className="muted">{project.ai.local ? 'Everything stays on this computer.' : 'Papers stay on this computer unless you let the online AI read them.'}</span>
        {!project.draft && <Modes key={project.id} project={project} data={advice} setData={setAdvice} />}
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <Journey project={project} view={known} item={itemKey} />
      {locked ? <div className="columns"><Locked project={project} stage={locked} view={known} /><aside aria-label="Project status">{panel}</aside></div> : (
      <Current
        project={project}
        itemKey={itemKey}
        reviewerId={reviewerId}
        reload={reload}
        open={open}
        revision={revision}
        onUnsaved={setUnsaved}
        tips={here}
        agreed={project.ai.local || !!advice?.agreed}
        preparing={!!advice?.job.running}
        refreshAdvice={() => void api.advice(pid).then(setAdvice, () => {})}
        panel={panel}
      />
      )}
      {dock}
    </div>
  )
}


const seenTips = new Set<string>()

/** Murph at the bottom of the page. A new tip shows in the bar for a few seconds; then the bar shrinks to the orb with a count, so it
 *  never sits on the page's text. Pointing at the orb, or tabbing to it, shows the tip again. */
function DockBar({ tip, must, tips, here, mood, onOpen }: { tip: string; must: boolean; tips: number; here: number; mood: Mood; onOpen: () => void }) {
  const [fresh, setFresh] = useState(() => !!tip && !seenTips.has(tip))
  const [peek, setPeek] = useState(false)
  useEffect(() => {
    if (!tip || seenTips.has(tip)) { setFresh(false); return }
    setFresh(true)
    const timer = setTimeout(() => { seenTips.add(tip); setFresh(false) }, 6000)
    return () => clearTimeout(timer)
  }, [tip])
  const small = !fresh && !peek
  return (
    <button className="dock-bar" data-small={small || undefined} data-must={must || undefined} title={small ? tip || 'Ask Murph' : undefined}
      aria-label={here ? `Ask Murph, ${here} ${here === 1 ? 'tip' : 'tips'} for this page` : 'Ask Murph'}
      onMouseEnter={() => setPeek(true)} onMouseLeave={() => setPeek(false)} onFocus={() => setPeek(true)} onBlur={() => setPeek(false)}
      onClick={() => { if (tip) seenTips.add(tip); onOpen() }}>
      <Murph size={32} mood={mood} />
      <span className="dock-text">{tip || 'Ask Murph about this page'}</span>
      {tips > 0 && <small className="dock-tips">{tips}{small ? '' : tips === 1 ? ' tip' : ' tips'}</small>}
    </button>
  )
}
