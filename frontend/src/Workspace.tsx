import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type AdviceItem, type Project } from './api'
import { Advice, adviceHere, Modes, useAdvice } from './Advice'
import { Analysis } from './Analysis'
import { Assistant, type Turn } from './Assistant'
import { Auto } from './Auto'
import { Brought, Compare } from './Brought'
import { Chat } from './Chat'
import { AddPdfs } from './DropBox'
import { Extract } from './Extract'
import { Eye, useAi, useTips } from './Eye'
import { Files } from './Files'
import { FinalCheck } from './FinalCheck'
import { FullTextReview } from './FullTextReview'
import { OPEN_CHAT } from './History'
import { Journey, Locked, nextStage, pageOf, stageOf } from './Journey'
import { Overview } from './Panel'
import { Prisma } from './Prisma'
import { ProtocolView } from './Protocol'
import { RiskOfBias } from './RiskOfBias'
import { Screen } from './Screen'
import { Search } from './Search'
import { useMarked } from './seen'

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
  /** Goes up when the eye wants the panel to be seen */
  called: number
}

const VIEWS = ['chat', 'auto', 'pdfs', 'protocol', 'search', 'screen', 'fulltext', 'extract', 'rob', 'analysis', 'prisma', 'map', 'check', 'files', 'brought', 'compare'] as const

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
  const [tab, setTab] = useState<'overview' | 'ask'>('overview')
  // The conversation goes on where it stopped, or the one chosen in Conversations opens
  useEffect(() => {
    let current = true
    const wanted = sessionStorage.getItem(OPEN_CHAT)
    sessionStorage.removeItem(OPEN_CHAT)
    if (wanted) setTab('ask')
    void (async () => {
      const id = wanted ?? (await api.conversations(pid)).find((c) => c.kind === 'assistant')?.id
      if (!id) return
      const saved = await api.conversation(pid, id)
      if (current) { setTurns((now) => (now.length ? now : saved.turns)); setChat((now) => now || saved.id) }
    })().catch(() => {}) // the page works without its history
    return () => { current = false }
  }, [pid])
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
    document.title = `${project.title} · DALIL`
    dispatchEvent(new CustomEvent('project-shown', { detail: project })) // the sidebar shows its stages
  }, [project])

  const [advice, setAdvice] = useAdvice(project, revision, () => refresh())
  const [question, setQuestion] = useState('')
  const known = VIEWS.find((v) => v === view)
  const ai = useAi(project)
  const tips = useTips(project, advice, known ?? '', itemKey)
  const [about, setAbout] = useState<AdviceItem | null>(null)
  const [called, setCalled] = useState(0)
  const [inSight, setInSight] = useState(false) // the chat
  useMarked(pid)
  useEffect(() => setAbout(null), [known])
  useEffect(() => {
    if (!called) return
    const timer = setTimeout(() => { // the page may have to open its panel first
      document.querySelector('.assistant')?.scrollIntoView({ block: innerWidth > 1180 ? 'nearest' : 'start' })
      document.querySelector<HTMLElement>('.assistant textarea')?.focus({ preventScroll: true })
    }, 60)
    return () => clearTimeout(timer)
  }, [called])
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
    auto: Auto, pdfs: AddPdfs, protocol: ProtocolView, search: Search, screen: Screen, fulltext: FullTextReview, extract: Extract, rob: RiskOfBias, analysis: Analysis, prisma: Prisma, map: StarMap, check: FinalCheck, files: Files, brought: Brought, compare: Compare,
  }[known]
  const stage = stageOf(project, known, itemKey)
  // DALIL sends a paper it could not read to its own page, and adding PDFs early does no harm
  const early = known === 'auto' || known === 'pdfs' || (known === 'extract' && !!itemKey && project.automatic)
  const locked = stage?.locked && !early ? stage : null
  // Work in the background must not wipe a form that is being filled in
  const refresh = () => { if (!unsaved) setRevision((r) => r + 1); void reload() }
  const here = adviceHere(advice, known, itemKey).length
  const ask = (tip: AdviceItem | null, explain: boolean) => {
    setAbout(tip)
    setTab('ask')
    setCalled((n) => n + 1)
    if (tip && explain && project.ai.ready && !ai.problem) setQuestion(`DALIL advises: “${tip.text}”. ${tip.why} What does this mean for my review, and how do I do it?`)
  }
  const pinned = tips.find((t) => t.id === about?.id) ?? advice?.items.find((t) => t.id === about?.id) ?? tips.find((t) => t.must) ?? null
  const panel = (
    <>
      <div className="tabs" role="tablist" aria-label="Panel" data-tab={tab}>
        <button role="tab" aria-selected={tab === 'overview'} onClick={() => setTab('overview')}>Overview</button>
        <button role="tab" aria-selected={tab === 'ask'} onClick={() => setTab('ask')}>Ask DALIL</button>
      </div>
      <Assistant
        project={project} view={known} item={itemKey} turns={turns} setTurns={setTurns} chat={chat} setChat={setChat} works={ai} tip={pinned} data={advice} setData={setAdvice} onInSight={setInSight} reload={refresh} unsaved={unsaved} question={question} onAsked={() => setQuestion('')}
        onChanged={() => { setRevision((r) => r + 1); void reload() }}
      />
      <Overview project={project} view={known} item={itemKey} reviewerId={reviewerId} onReviewer={setReviewer} reload={reload}>
        <Advice project={project} view={known} item={itemKey} data={advice} setData={setAdvice} onAsk={(tip) => ask(tip, true)} reload={refresh} />
      </Overview>
    </>
  )
  return (
    <div className="workspace">
      <header>
        <h1>{project.title}</h1>
        <span className="muted">{project.ai.local ? 'Everything stays on this computer.' : 'Papers stay on this computer unless you let the online AI read them.'}</span>
        {!project.draft && <Modes key={project.id} project={project} ai={ai} data={advice} setData={setAdvice} />}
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
        called={called}
      />
      )}
      {!project.draft && <Eye project={project} view={known} item={itemKey} data={advice} setData={setAdvice} tips={tips} ai={ai} away={inSight && tab === 'ask'} onAsk={ask} reload={refresh} />}
    </div>
  )
}
