import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type Project } from './api'
import { Analysis } from './Analysis'
import { Assistant, type Turn } from './Assistant'
import { Auto } from './Auto'
import { Chat } from './Chat'
import { AddPdfs } from './DropBox'
import { Extract } from './Extract'
import { FullTextReview } from './FullTextReview'
import { Journey, Locked, nextStage, pageOf, stageOf } from './Journey'
import { Overview } from './Panel'
import { Prisma } from './Prisma'
import { ProtocolView } from './Protocol'
import { RiskOfBias } from './RiskOfBias'
import { Screen } from './Screen'
import { Search } from './Search'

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
}

/** The panel on the right can be put away. Extraction needs its room for the PDF, so there it starts closed on smaller screens. */
function usePanel(project: Project | null, view: string | undefined) {
  const key = view === 'extract' ? 'panel-extract' : 'panel'
  const [choices, setChoices] = useState<Record<string, string | null>>(() => {
    try {
      return { panel: localStorage.getItem('panel'), 'panel-extract': localStorage.getItem('panel-extract') }
    } catch {
      return { panel: null, 'panel-extract': null }
    }
  })
  // The fields to extract are added in the panel, so it stays until there are some
  const shown = choices[key] ? choices[key] === 'open' : !(view === 'extract' && !!project?.field_count && matchMedia('(min-width: 1181px) and (max-width: 1599px)').matches)
  const toggle = () => {
    const next = shown ? 'closed' : 'open'
    setChoices((all) => ({ ...all, [key]: next }))
    try {
      localStorage.setItem(key, next)
    } catch {
      // Storage is blocked: the choice lasts until the page is closed
    }
  }
  return [shown, toggle] as const
}

const VIEWS = ['chat', 'auto', 'pdfs', 'protocol', 'search', 'screen', 'fulltext', 'extract', 'rob', 'analysis', 'prisma', 'map'] as const

function startView(project: Project): string {
  if (project.draft) return 'chat'
  if (project.automatic) return 'auto'
  const stage = nextStage(project)
  return stage ? pageOf(project, stage, '').split('/').slice(3).join('/') : 'analysis'
}

export function Workspace({ pid, view, itemKey }: { pid: string; view: string | null; itemKey: string | null }) {
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState('')
  const [reviewer, setReviewer] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [revision, setRevision] = useState(0)
  const [unsaved, setUnsaved] = useState(false)
  const [tab, setTab] = useState<'overview' | 'ask'>('overview')
  const latest = useRef(0)
  const [side, toggleSide] = usePanel(project, VIEWS.find((v) => v === view))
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
    if (project) document.title = `${project.title} · DALIL`
  }, [project])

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
  const reviewerId = reviewer || project.reviewers[0]?.id || ''
  const Current = {
    auto: Auto, pdfs: AddPdfs, protocol: ProtocolView, search: Search, screen: Screen, fulltext: FullTextReview, extract: Extract, rob: RiskOfBias, analysis: Analysis, prisma: Prisma, map: StarMap,
  }[known]
  const stage = stageOf(project, known, itemKey)
  // DALIL sends a paper it could not read to its own page, and adding PDFs early does no harm
  const early = known === 'auto' || known === 'pdfs' || (known === 'extract' && !!itemKey && project.automatic)
  const locked = stage?.locked && !early ? stage : null
  const panel = (
    <>
      <div className="tabs" role="tablist" aria-label="Panel" data-tab={tab}>
        <button role="tab" aria-selected={tab === 'overview'} onClick={() => setTab('overview')}>Overview</button>
        <button role="tab" aria-selected={tab === 'ask'} onClick={() => setTab('ask')}>Ask DALIL</button>
      </div>
      <Assistant
        project={project} view={known} item={itemKey} turns={turns} setTurns={setTurns} unsaved={unsaved}
        onChanged={() => { setRevision((r) => r + 1); void reload() }}
      />
      <Overview project={project} view={known} item={itemKey} reviewerId={reviewerId} onReviewer={setReviewer} reload={reload} />
    </>
  )
  return (
    <div className="workspace" data-panel={side ? undefined : 'closed'}>
      <header>
        <h1 title={project.title}>{project.title}</h1>
        <Journey project={project} view={known} item={itemKey} />
        <button type="button" className="icon panel-toggle" aria-pressed={side} aria-label="Panel" title={side ? 'Hide the panel' : 'Show the panel'} onClick={toggleSide}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M15 4v16" /></svg>
        </button>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {locked ? <div className="columns"><Locked project={project} stage={locked} view={known} /><aside aria-label="Project status">{panel}</aside></div> : (
      <Current
        project={project}
        itemKey={itemKey}
        reviewerId={reviewerId}
        reload={reload}
        open={open}
        revision={revision}
        onUnsaved={setUnsaved}
        panel={panel}
      />
      )}
    </div>
  )
}
