import { useEffect, useState } from 'react'
import type { Project } from './api'
import { Check } from './Panel'

export type Stage = Project['stages'][number]
const BY_HAND: Record<string, string> = { Protocol: 'protocol', Search: 'search', Screening: 'screen', 'Full text': 'fulltext', Extraction: 'extract', 'Risk of bias': 'rob', Analysis: 'analysis', PRISMA: 'prisma' }
const WITH_DALIL: Record<string, string> = { Search: 'auto/search', Screening: 'auto/screen', 'Full text': 'auto/papers', Extraction: 'auto/values' }
const AUTO_STEP: Record<string, string> = { search: 'Search', screen: 'Screening', papers: 'Full text', values: 'Extraction', table: 'Extraction' }

/** The stage a page belongs to. The star map and the files belong to none. */
export function stageOf(project: Project, view: string, item: string | null): Stage | undefined {
  const name = view === 'auto' ? AUTO_STEP[item ?? ''] : view === 'pdfs' ? (project.has_records ? 'Full text' : 'Extraction') : Object.keys(BY_HAND).find((n) => BY_HAND[n] === view)
  return project.stages.find((s) => s.name === name)
}

/** Four stages have two pages, with DALIL and by hand. You stay on the side you are on. */
export function pageOf(project: Project, stage: Stage, view: string) {
  const byHand = ['search', 'screen', 'fulltext', 'extract', 'pdfs'].includes(view)
  const auto = view === 'auto' || (project.automatic && !byHand)
  return `#/p/${project.id}/${(auto && !stage.unused && WITH_DALIL[stage.name]) || BY_HAND[stage.name]}`
}

/** The first stage with work left, so a project opens where you stopped. */
export const nextStage = (project: Project) => project.stages.find((s) => !s.done && !s.locked && !s.unused)

/** The way of the review, on every page of a project. Points become a line once a stage is done. */
export function Journey({ project, view, item }: { project: Project; view: string; item: string | null }) {
  const [asked, setAsked] = useState('')
  const here = stageOf(project, view, item)?.name
  useEffect(() => setAsked(''), [view, item, project])
  const why = project.stages.find((s) => s.name === asked)
  const now = nextStage(project)
  return (
    <nav className="journey" aria-label="Stages of the review">
      <ol>
        {project.stages.map((s, i) => {
          const inside = <><span className="dot">{s.done ? <Check /> : s.unused ? '–' : i + 1}</span><span className="name">{s.name}</span></>
          const passed = i > 0 && (project.stages[i - 1].done || project.stages[i - 1].unused) && (!s.locked || s.unused)
          return (
            <li key={s.name} data-done={s.done || undefined} data-locked={!!s.locked || undefined} data-passed={passed || undefined} data-now={s === now || undefined} data-here={s.name === here || undefined}>
              {s.locked ? <button type="button" aria-disabled="true" title={s.locked} aria-label={`${s.name}, locked. ${s.locked}`} onClick={() => setAsked(asked === s.name ? '' : s.name)}>{inside}</button>
                : <a href={pageOf(project, s, view)} title={s.info} aria-current={s.name === here ? 'step' : undefined}>{inside}</a>}
            </li>
          )
        })}
      </ol>
      <p className="journey-note" role="status">{why?.locked && <>{why.name}: {why.locked[0].toLowerCase() + why.locked.slice(1)}.{!why.unused && now && <> {now.name} is at {now.info.toLowerCase()}. <a href={pageOf(project, now, view)}>Go there</a></>}</>}</p>
    </nav>
  )
}

/** Shown when a page is opened by its address before its turn. */
export function Locked({ project, stage, view }: { project: Project; stage: Stage; view: string }) {
  const now = nextStage(project)
  return (
    <main><div className="blank">
      <h2>{stage.name} is not open yet</h2>
      <p>{stage.locked}.{!stage.unused && ' Each stage builds on the one before it.'}</p>
      {now && <a className="button primary" href={pageOf(project, now, view)}>Go to {now.name}</a>}
    </div></main>
  )
}

const DONE_WHEN: Record<string, string> = {
  Protocol: 'the question and the rules are saved', Search: 'at least one record is found', Screening: 'every record has a decision',
  'Full text': 'every paper is decided on, or marked as not available', Extraction: 'every value of every paper is checked',
  'Risk of bias': 'every paper is judged', Analysis: 'one result is saved. A review without a meta-analysis can go straight to PRISMA',
}

/** What this stage needs, and what opens after it. */
export function Now({ project, view, item }: { project: Project; view: string; item: string | null }) {
  const stage = stageOf(project, view, item) ?? nextStage(project)
  if (!stage) return null
  const auto = view === 'auto' || (project.automatic && !!WITH_DALIL[stage.name] && !Object.values(BY_HAND).includes(view))
  const at = project.stages.indexOf(stage)
  const after = project.stages.slice(at + 1).find((s) => !s.unused)
  const rule = auto && stage.name === 'Full text' ? 'every paper has its PDF, or is marked as not available' : DONE_WHEN[stage.name]
  const both = !!WITH_DALIL[stage.name] && !stage.unused && !stage.locked && (project.automatic || project.ai.ready) && ['auto', 'search', 'screen', 'fulltext', 'extract'].includes(view)
  return (
    <section className="now">
      <h2>{stage.name}</h2>
      <p className="muted">Stage {at + 1} of {project.stages.length} · {stage.info}</p>
      {!stage.done && !stage.unused && rule && <p>Done when {rule}.</p>}
      {['protocol', 'auto', 'analysis'].includes(view) && stage.done && after && !after.locked && <a className="button" href={pageOf(project, after, view)}>Next stage: {after.name}</a>}
      {both && (
        <div className="seg" role="group" aria-label="How to do this stage">
          <a href={`#/p/${project.id}/${project.automatic ? WITH_DALIL[stage.name] : 'auto'}`} aria-current={view === 'auto' || undefined}>With DALIL</a>
          <a href={`#/p/${project.id}/${BY_HAND[stage.name]}`} aria-current={view !== 'auto' || undefined}>By hand</a>
        </div>
      )}
      {view !== 'files' && <a className="next-link" href={`#/p/${project.id}/files`}>Pictures and Excel files</a>}
      {view !== 'map' && project.has_records && <a className="next-link" href={`#/p/${project.id}/map`}>Star map of the papers</a>}
    </section>
  )
}
