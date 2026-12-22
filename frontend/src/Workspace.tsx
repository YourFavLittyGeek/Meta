import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type Project } from './api'
import { Analysis } from './Analysis'
import { Assistant, type Turn } from './Assistant'
import { Auto } from './Auto'
import { Chat } from './Chat'
import { AddPdfs } from './DropBox'
import { Extract } from './Extract'
import { FullTextReview } from './FullTextReview'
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

const VIEWS = {
  Plan: 'chat', Automatic: 'auto', 'Add PDFs': 'pdfs', Protocol: 'protocol', Search: 'search', Screening: 'screen', 'Full text': 'fulltext', Extraction: 'extract', 'Risk of bias': 'rob', Analysis: 'analysis', PRISMA: 'prisma', 'Star map': 'map',
} as const
type View = (typeof VIEWS)[keyof typeof VIEWS]

/** The earliest stage with work left, so a project opens where you stopped. */
function startView(project: Project): View {
  const left = (name: string) => {
    const match = project.stages.find((s) => s.name === name)?.info.match(/^(\d+) of (\d+)/)
    return !!match && Number(match[1]) < Number(match[2])
  }
  if (project.draft) return 'chat'
  if (project.automatic) return 'auto'
  if (!project.has_records) {
    if (project.papers.length || project.field_count) return 'extract'
    return project.stages.some((s) => s.name === 'Analysis' && s.info !== 'Not started') ? 'analysis' : 'search'
  }
  return left('Screening') ? 'screen' : left('Full text') ? 'fulltext' : left('Extraction') || !project.papers.length ? 'extract' : left('Risk of bias') ? 'rob' : 'analysis'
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

  const known = Object.values(VIEWS).find((v) => v === view)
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
  return (
    <div className="workspace">
      <header>
        <h1>{project.title}</h1>
        <span className="muted">{project.ai.local ? 'Everything stays on this computer.' : 'Papers stay on this computer unless you let the online AI read them.'}</span>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <Current
        project={project}
        itemKey={itemKey}
        reviewerId={reviewerId}
        reload={reload}
        open={open}
        revision={revision}
        onUnsaved={setUnsaved}
        panel={
          <>
            <div className="tabs" role="tablist" aria-label="Panel" data-tab={tab}>
              <button role="tab" aria-selected={tab === 'overview'} onClick={() => setTab('overview')}>Overview</button>
              <button role="tab" aria-selected={tab === 'ask'} onClick={() => setTab('ask')}>Ask DALIL</button>
            </div>
            <Assistant
              project={project} view={known} item={itemKey} turns={turns} setTurns={setTurns} unsaved={unsaved}
              onChanged={() => { setRevision((r) => r + 1); void reload() }}
            />
            <Overview project={project} view={known} views={VIEWS} reviewerId={reviewerId} onReviewer={setReviewer} reload={reload} />
          </>
        }
      />
    </div>
  )
}
