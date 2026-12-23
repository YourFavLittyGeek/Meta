import { useState } from 'react'
import { api, message, type Keywords, type Project } from './api'
import { ExportCitations } from './Export'
import { Chips } from './Plan'

export const Check = () => <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" role="img" aria-label="Done"><path d="M2.500 6.500L5 9l4.500-6" /></svg>

interface Props {
  project: Project
  view: string
  views: Record<string, string>
  reviewerId: string
  onReviewer: (id: string) => void
  reload: () => Promise<unknown>
}

/** Where the project stands, what it asks, and what can be taken out of it. */
export function Overview({ project, view, views, reviewerId, onReviewer, reload }: Props) {
  const pid = project.id
  const screening = view === 'screen' || view === 'auto' || view === 'fulltext'
  const { inclusion, exclusion } = project.criteria
  return (
    <>
      <Reviewer project={project} id={reviewerId} onPick={onReviewer} reload={reload} />
      <nav aria-label="Stages">
        <ol className="stepper">
          {project.stages.map((s, i) => (
            <li key={s.name} data-done={s.done || undefined}>
              <a href={`#/p/${pid}/${views[s.name]}`} aria-current={views[s.name] === view ? 'page' : undefined}>
                <span className="dot">{s.done ? <Check /> : i + 1}</span><span>{s.name}</span><small>{s.info}</small>
              </a>
            </li>
          ))}
        </ol>
        {view !== 'auto' && (project.automatic || project.ai.ready) && <a className="next-link" href={`#/p/${pid}/auto`}>{project.automatic ? 'Back to automatic mode' : 'Let DALIL do the steps'}</a>}
        {view !== 'map' && project.has_records && <a className="next-link" href={`#/p/${pid}/map`}>Star map of the papers</a>}
      </nav>
      <details className="fold" open>
        <summary>Question <span className="tag">{project.framework}</span></summary>
        <dl className="letters">{project.elements.map((e, i) => <div key={i}><dt><b aria-hidden="true">{e.letter}</b><span>{e.name}</span></dt><dd>{e.value || <span className="muted">Not set</span>}</dd></div>)}</dl>
        <p className="links"><a href={`#/p/${pid}/protocol`}>Change it</a>{project.planned && <a href={`#/p/${pid}/chat`}>How it was planned</a>}</p>
      </details>
      {inclusion.length + exclusion.length > 0 && (
        <details className="fold" open={screening}>
          <summary>Rules</summary>
          <ul className="marks yes">{inclusion.map((c) => <li key={c.code}>{c.text}</li>)}</ul>
          <ul className="marks no">{exclusion.map((c) => <li key={c.code}>{c.text}</li>)}</ul>
        </details>
      )}
      {screening && <details className="fold"><summary>Coloured words</summary><Words pid={pid} words={project.keywords} reload={reload} /></details>}
      {project.has_records && <Fold title="Export citations"><ExportCitations pid={pid} revision={project} /></Fold>}
    </>
  )
}

/** Closed until needed, so its content loads only then. */
function Fold({ title, children }: { title: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false)
  return <details className="fold" onToggle={(e) => setOpen(e.currentTarget.open)}><summary>{title}</summary>{open && children}</details>
}

function Words({ pid, words, reload }: { pid: string; words: Keywords; reload: () => Promise<unknown> }) {
  const [error, setError] = useState('')
  const change = async (side: keyof Keywords, next: string[]) => {
    const now = words[side]
    setError('')
    try {
      for (const w of now.filter((x) => !next.includes(x))) await api.changeKeyword(pid, side, w, false)
      for (const w of next.filter((x) => !now.includes(x))) await api.changeKeyword(pid, side, w, true)
      await reload()
    } catch (e) {
      setError(message(e))
    }
  }
  return (
    <>
      <p className="muted">They only help your eye. No paper is decided by a word.</p>
      <div className="words" data-side="include"><h3>For including</h3><Chips label="word for including" items={words.include} onChange={(n) => void change('include', n)} /></div>
      <div className="words" data-side="exclude"><h3>Against</h3><Chips label="word against" items={words.exclude} onChange={(n) => void change('exclude', n)} /></div>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

function Reviewer({ project, id, onPick, reload }: { project: Project; id: string; onPick: (id: string) => void; reload: () => Promise<unknown> }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  if (project.reviewers.length > 1) return <label className="small-label">Checked by<select value={id} onChange={(e) => onPick(e.target.value)}>{project.reviewers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
  if (project.reviewers.length === 1) return null
  return (
    <form className="ask" onSubmit={(e) => { e.preventDefault(); api.addReviewer(project.id, name).then(reload, (x) => setError(message(x))) }}>
      <label htmlFor="reviewer">Your name</label>
      <div className="row"><input id="reviewer" className="grow" value={name} onChange={(e) => setName(e.target.value)} /><button className="primary">Save</button></div>
      <p className="muted">Recorded with every decision you make.</p>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  )
}
