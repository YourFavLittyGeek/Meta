import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type Project } from './api'
import { Analysis } from './Analysis'
import { Assistant, type Turn } from './Assistant'
import { Auto } from './Auto'
import { AddPdfs } from './DropBox'
import { Extract } from './Extract'
import { FullTextReview } from './FullTextReview'
import { Prisma } from './Prisma'
import { ProtocolView } from './Protocol'
import { RiskOfBias } from './RiskOfBias'
import { Screen } from './Screen'
import { Search } from './Search'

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
  Automatic: 'auto', 'Add PDFs': 'pdfs', Protocol: 'protocol', Search: 'search', Screening: 'screen', 'Full text': 'fulltext', Extraction: 'extract', 'Risk of bias': 'rob', Analysis: 'analysis', PRISMA: 'prisma',
} as const
type View = (typeof VIEWS)[keyof typeof VIEWS]

/** The earliest stage with work left, so a project opens where you stopped. */
function startView(project: Project): View {
  const left = (name: string) => {
    const match = project.stages.find((s) => s.name === name)?.info.match(/^(\d+) of (\d+)/)
    return !!match && Number(match[1]) < Number(match[2])
  }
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
  const reviewerId = reviewer || project.reviewers[0]?.id || ''
  const Current = {
    auto: Auto, pdfs: AddPdfs, protocol: ProtocolView, search: Search, screen: Screen, fulltext: FullTextReview, extract: Extract, rob: RiskOfBias, analysis: Analysis, prisma: Prisma,
  }[known]
  return (
    <div className="workspace">
      <header>
        <h1>{project.title}</h1>
        <span className="muted">{project.ai.local ? 'Everything stays on this computer.' : 'Papers stay on this computer unless you ask the AI.'}</span>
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
            <Assistant
              project={project} view={known} item={itemKey} turns={turns} setTurns={setTurns} unsaved={unsaved}
              onChanged={() => { setRevision((r) => r + 1); void reload() }}
            />
            <Reviewer project={project} id={reviewerId} onPick={setReviewer} reload={reload} />
            {known !== 'auto' && (project.automatic || project.ai.ready) && <a className="button next" href={`#/p/${pid}/auto`}>{project.automatic ? 'Back to automatic mode' : 'Let the AI do the steps'}</a>}
            <nav aria-label="Stages">
              <h2>Stages</h2>
              <ol className="stages">
                {project.stages.map((s) => {
                  const target = VIEWS[s.name as keyof typeof VIEWS]
                  const row = <><span>{s.name}</span><span>{s.info}</span></>
                  return (
                    <li key={s.name}>
                      {target ? <a href={`#/p/${pid}/${target}`} aria-current={target === known ? 'page' : undefined}>{row}</a> : <div>{row}</div>}
                    </li>
                  )
                })}
              </ol>
            </nav>
            <section>
              <h2>Question</h2>
              <dl>{project.elements.map((e) => <div key={e.name}><dt>{e.name}</dt><dd>{e.value || 'Not set'}</dd></div>)}</dl>
            </section>
          </>
        }
      />
    </div>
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
        <p className="muted">Recorded with every decision you make.</p>
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    </section>
  )
}
