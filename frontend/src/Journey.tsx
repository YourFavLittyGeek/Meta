import { useEffect, useState } from 'react'
import type { Project } from './api'
import { Save } from './icons'
import { Check } from './Panel'

export type Stage = Project['stages'][number]
/** What to read in Learn for each stage */
const LESSON: Record<string, [string, string] | undefined> = {
  Protocol: ['mercury/1', 'ask a good question (PICO)'], Search: ['titan/1', 'find the studies'], Screening: ['europa/2', 'titles and abstracts'], 'Full text': ['europa/3', 'full text and reasons'],
  Extraction: ['europa/6', 'the extraction table'], 'Risk of bias': ['pluto/1', 'what bias is'], Analysis: ['jupiter/4', 'read a forest plot'], PRISMA: ['ceres/6', 'PRISMA 2020'],
}

const BY_HAND: Record<string, string> = { Protocol: 'protocol', Search: 'search', Screening: 'screen', 'Full text': 'fulltext', Extraction: 'extract', 'Risk of bias': 'rob', Analysis: 'analysis', PRISMA: 'prisma' }
const WITH_MURPH: Record<string, string> = { Search: 'auto/search', Screening: 'auto/screen', 'Full text': 'auto/papers', Extraction: 'auto/values' }
const AUTO_STEP: Record<string, string> = { search: 'Search', screen: 'Screening', papers: 'Full text', values: 'Extraction', table: 'Extraction' }

/** The stage a page belongs to. The star map and the files belong to none. */
export function stageOf(project: Project, view: string, item: string | null): Stage | undefined {
  const name = view === 'auto' ? AUTO_STEP[item ?? ''] : view === 'pdfs' ? (project.has_records ? 'Full text' : 'Extraction') : Object.keys(BY_HAND).find((n) => BY_HAND[n] === view)
  return project.stages.find((s) => s.name === name)
}

/** Four stages have two pages, with Murph and by hand. You stay on the side you are on. */
export function pageOf(project: Project, stage: Stage, view: string) {
  const byHand = ['search', 'screen', 'fulltext', 'extract', 'pdfs'].includes(view)
  const auto = view === 'auto' || (project.automatic && !byHand)
  return `#/p/${project.id}/${(auto && !stage.unused && WITH_MURPH[stage.name]) || BY_HAND[stage.name]}`
}

/** The first stage with work left, so a project opens where you stopped. */
export const nextStage = (project: Project) => project.stages.find((s) => !s.done && !s.locked && !s.unused)

/** The files come last: once a result is saved, or once the review can go to PRISMA without one. */
export const filesOpen = (project: Project) => project.stages.some((s) => (s.name === 'Analysis' && s.done) || (s.name === 'PRISMA' && !s.locked && !s.unused))
const FILES_WAIT = 'Finish Analysis first'

/** The way of the review, on every page of a project. Points become a line once a stage is done. */
export function Journey({ project, view, item }: { project: Project; view: string; item: string | null }) {
  const [asked, setAsked] = useState('')
  const here = stageOf(project, view, item)?.name
  useEffect(() => setAsked(''), [view, item, project])
  const why = asked === 'Files' ? { name: 'Files', locked: FILES_WAIT, unused: false } : project.stages.find((s) => s.name === asked)
  const ready = filesOpen(project)
  const now = nextStage(project)
  return (
    <nav className="journey" aria-label="Stages of the review">
      <ol>
        {project.stages.map((s, i) => {
          const inside = <><span className="dot">{s.again ? '!' : s.done ? <Check /> : s.unused ? '–' : i + 1}</span><span className="name">{s.name}</span></>
          const passed = i > 0 && (project.stages[i - 1].done || project.stages[i - 1].unused) && (!s.locked || s.unused)
          return (
            <li key={s.name} data-done={(s.done && !s.again) || undefined} data-again={!!s.again || undefined} data-locked={!!s.locked || undefined} data-passed={passed || undefined} data-now={s === now || undefined} data-here={s.name === here || undefined}>
              {s.locked ? <button type="button" aria-disabled="true" title={s.locked} aria-label={`${s.name}, locked. ${s.locked}`} onClick={() => setAsked(asked === s.name ? '' : s.name)}>{inside}</button>
                : <a href={pageOf(project, s, view)} title={s.again ? `Check again. ${s.again}` : s.info} aria-label={s.again ? `${s.name}, check again. ${s.again}` : undefined} aria-current={s.name === here ? 'step' : undefined}>{inside}</a>}
            </li>
          )
        })}
        <li data-locked={!ready || undefined} data-here={view === 'files' || undefined}>
          {ready ? <a href={`#/p/${project.id}/files`} title="Pictures and Excel files" aria-current={view === 'files' ? 'step' : undefined}><span className="dot"><Save /></span><span className="name">Files</span></a>
            : <button type="button" aria-disabled="true" title={FILES_WAIT} aria-label={`Files, locked. ${FILES_WAIT}`} onClick={() => setAsked(asked === 'Files' ? '' : 'Files')}><span className="dot"><Save /></span><span className="name">Files</span></button>}
        </li>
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
  if (view === 'files') return <section className="now"><h2>Files</h2><p className="muted">The last step, after the analysis and PRISMA.</p><a className="button" href={`#/p/${project.id}/check`}>Final check before you publish</a></section>
  if (view === 'check') return <section className="now"><h2>Final check</h2><p className="muted">Look here before you publish, and whenever you like.</p>{filesOpen(project) && <a className="button" href={`#/p/${project.id}/files`}>Save the files</a>}</section>
  const stage = stageOf(project, view, item) ?? nextStage(project)
  if (!stage) return null
  const auto = view === 'auto' || (project.automatic && !!WITH_MURPH[stage.name] && !Object.values(BY_HAND).includes(view))
  const at = project.stages.indexOf(stage)
  const lesson = LESSON[stage.name]
  const after = project.stages.slice(at + 1).find((s) => !s.unused)
  const rule = auto && stage.name === 'Full text' ? 'every paper has its PDF, or is marked as not available' : DONE_WHEN[stage.name]
  const both = !!WITH_MURPH[stage.name] && !stage.unused && !stage.locked && (project.automatic || project.ai.ready) && ['auto', 'search', 'screen', 'fulltext', 'extract'].includes(view)
  return (
    <section className="now">
      <h2>{stage.name}</h2>
      <p className="muted">Stage {at + 1} of {project.stages.length} · {stage.info}</p>
      {stage.again && <p className="warn">Check this again. {stage.again} <a href={`#/p/${project.id}/check`}>What to do</a></p>}
      {!stage.done && !stage.unused && rule && <p>Done when {rule}.</p>}
      {['protocol', 'auto', 'analysis'].includes(view) && stage.done && after && !after.locked && <a className="button" href={pageOf(project, after, view)}>Next stage: {after.name}</a>}
      {both && (
        <div className="seg" role="group" aria-label="How to do this stage">
          <a href={`#/p/${project.id}/${project.automatic ? WITH_MURPH[stage.name] : 'auto'}`} aria-current={view === 'auto' || undefined}>With Murph</a>
          <a href={`#/p/${project.id}/${BY_HAND[stage.name]}`} aria-current={view !== 'auto' || undefined}>By hand</a>
        </div>
      )}
      {['analysis', 'prisma'].includes(view) && filesOpen(project) && <a className="button" href={`#/p/${project.id}/files`}>Last step: save the files</a>}
      <a className="next-link" href={`#/p/${project.id}/check`}>Final check</a>
      {lesson && <a className="next-link" href={`#/galaxy/${lesson[0]}`}>Learn: {lesson[1]}</a>}
      {view !== 'ask' && project.papers.some((p) => p.has_pdf) && <a className="next-link" href={`#/p/${project.id}/ask`}>Ask all your papers</a>}
      {view !== 'map' && project.has_records && <a className="next-link" href={`#/p/${project.id}/map`}>Star map of the papers</a>}
      {view !== 'numbers' && project.has_records && <a className="next-link" href={`#/p/${project.id}/numbers`}>Numbers about your papers</a>}
    </section>
  )
}
