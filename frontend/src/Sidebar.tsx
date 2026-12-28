import { useEffect, useMemo, useState } from 'react'
import { api, type Preferences, type ListedProject, type Project } from './api'
import { filesOpen, nextStage, pageOf, stageOf } from './Journey'
import { Icon as Mark } from './Logo'
import { ProjectMenu } from './ProjectMenu'
import { switchLibrary } from './Settings'
import { Tile } from './Tile'

const ICONS = {
  panel: <><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" /></>,
  add: <><circle cx="12" cy="12" r="9" /><path d="M12 8v8M8 12h8" /></>,
  list: <path d="M4 6l1.5 1.5L8 5M4 12l1.5 1.5L8 11M4 18l1.5 1.5L8 17M12 6h8M12 12h8M12 18h8" />,
  stars: <><circle cx="6" cy="7" r="2.2" /><circle cx="18" cy="6" r="1.8" /><circle cx="13" cy="17" r="2.8" /><path d="M8.2 7l8-.8M7 9l4.6 5.6M17.4 7.7l-3.2 6.7" /></>,
  book: <path d="M5 4h4v16H5zM9 4h4v16H9zM13.500 5l3.800-1 4 15.500-3.800 1z" />,
  plug: <path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4" />,
  talk: <path d="M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-7l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z" />,
  box: <path d="M4 5h16v4H4zM5.500 9v10h13V9M10 13h4" />,
  bin: <path d="M5 7h14M10 7V4.500h4V7M7 7l1 13h8l1-13" />,
  down: <path d="m7 10 5 5 5-5" />,
  chip: <><rect x="6" y="6" width="12" height="12" rx="2.500" /><path d="M10 3v3M14 3v3M10 18v3M14 18v3M3 10h3M3 14h3M18 10h3M18 14h3" /></>,
  cloud: <path d="M7 18a4 4 0 0 1-.500-8 5.500 5.500 0 0 1 10.700 1.200A3.500 3.500 0 0 1 17 18z" />,
  Protocol: <path d="M7 3.500h7l4 4v13H7zM14 3.500v4h4M10 12h5M10 16h5" />,
  Search: <><circle cx="11" cy="11" r="6" /><path d="m15.500 15.500 4.500 4.500" /></>,
  Screening: <path d="M4 5h16l-6 7.500V19l-4-2v-4.500z" />,
  'Full text': <path d="M12 6.500C10 5 7 4.500 4 5v13c3-.500 6 0 8 1.500 2-1.500 5-2 8-1.500V5c-3-.500-6 0-8 1.500zM12 6.500v13" />,
  Extraction: <><rect x="4" y="5" width="16" height="14" rx="2" /><path d="M4 10h16M10 10v9" /></>,
  'Risk of bias': <path d="M12 3.500l7 2.500v5.500c0 4.500-3 7.500-7 9-4-1.500-7-4.500-7-9V6zM9 12l2 2 4-4" />,
  Analysis: <path d="M12 4v16M5 8h8M9 12h9M7 16h6" />,
  PRISMA: <><rect x="8" y="3.500" width="8" height="5" rx="1.200" /><rect x="3.500" y="15.500" width="7" height="5" rx="1.200" /><rect x="13.500" y="15.500" width="7" height="5" rx="1.200" /><path d="M12 8.500v3.500M7 15.500V12h10v3.500" /></>,
  Files: <path d="M12 4v10M8 10.500l4 4 4-4M5 19.500h14" />,
  sliders: <><path d="M4 7h9M19 7h1M4 17h1M11 17h9" /><circle cx="16" cy="7" r="3" /><circle cx="8" cy="17" r="3" /></>,
}

const Icon = ({ name }: { name: keyof typeof ICONS }) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[name]}</svg>
)

const KEY = 'sidebar'
const FOLDED = 'sidebar-folded'
const saved = (key: string) => {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

const keep = (key: string, value: string) => {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Storage is blocked: the choice lasts until the page is closed
  }
}

/** "6 of 13 records" as 6/13 */
const short = (info: string) => {
  const m = info.match(/^([\d,]+) of ([\d,]+)/)
  return m ? `${m[1]}/${m[2]}` : (info.match(/^\d[\d,]*(?= )/)?.[0] ?? '')
}

/** The stages of the open project, as branches under its name */
function Tree({ project, view, item, onGo }: { project: Project; view: string; item: string | null; onGo: () => void }) {
  const here = view === 'files' ? 'Files' : stageOf(project, view, item)?.name
  const now = nextStage(project)
  const rows = [
    ...project.stages.map((s) => ({ name: s.name, href: pageOf(project, s, view), wait: s.locked, state: s.again ? 'again' : s.done ? 'done' : s === now ? 'now' : undefined, count: s.unused ? '' : short(s.info) })),
    { name: 'Files', href: `#/p/${project.id}/files`, wait: filesOpen(project) ? null : 'Finish Analysis first', state: undefined, count: '' },
  ]
  return (
    <ul className="tree" aria-label={`Stages of ${project.title}`}>
      {rows.map((r) => {
        const inside = <><Icon name={r.name as keyof typeof ICONS} /><span>{r.name}</span>{r.count && <small>{r.count}</small>}</>
        return <li key={r.name} data-state={r.state}>{r.wait ? <span className="closed" title={r.wait}>{inside}</span> : <a href={r.href} aria-current={r.name === here ? 'page' : undefined} onClick={onGo}>{inside}</a>}</li>
      })}
    </ul>
  )
}

/** On every page. Starts open on the start page and as icons inside a project and beside the libraries, until someone chooses. */
export function Sidebar({ area, view, item, inProject, onNew }: { area: string; view: string; item: string | null; inProject: boolean; onNew: () => void }) {
  const [every, setEvery] = useState<ListedProject[] | null>(null)
  const projects = useMemo(() => every?.filter((p) => p.state === 'active') ?? null, [every])
  const [shelf, setShelf] = useState<'' | 'archived' | 'trashed'>('')
  const [choice, setChoice] = useState(() => saved(KEY))
  const [folded, setFolded] = useState(() => saved(FOLDED) === '1')
  const [shown, setShown] = useState<Project | null>(null) // the project that is open, as its page has it
  const [needs, setNeeds] = useState<Record<string, number>>({})
  const [ai, setAi] = useState<Preferences['ai'] | null>(null)
  const [example, setExample] = useState(false)
  const [over, setOver] = useState(false) // opened inside a project: closes again after a choice
  const phone = matchMedia('(max-width: 760px)').matches
  const small = inProject || phone ? !over : choice === 'small'
  useEffect(() => {
    api.everyProject().then(setEvery, () => {}) // the page itself reports when DALIL is not running
    setOver(false)
    const again = () => void api.everyProject().then(setEvery, () => {})
    addEventListener('projects-changed', again)
    return () => removeEventListener('projects-changed', again)
  }, [area])
  useEffect(() => {
    const show = (e: Event) => setShown((e as CustomEvent<Project>).detail)
    const ask = () => void api.preferences().then((p) => { setAi(p.ai); setExample(p.example) }, () => {})
    ask()
    addEventListener('project-shown', show)
    addEventListener('ai-changed', ask)
    return () => { removeEventListener('project-shown', show); removeEventListener('ai-changed', ask) }
  }, [])
  // What waits for the reviewer, counted while the sidebar is open: one project at a time, and not in the way of the page
  useEffect(() => {
    if (small || !projects) return
    let current = true
    const timer = setTimeout(async () => {
      const next: Record<string, number> = {}
      for (const p of projects) {
        const today = await api.today(p.id).catch(() => null)
        if (!current) return
        if (today) next[p.id] = today.items.length
      }
      setNeeds(next)
    }, 500)
    return () => { current = false; clearTimeout(timer) }
  }, [small, projects])
  useEffect(() => {
    if (!over) return
    const close = (e: KeyboardEvent) => e.key === 'Escape' && setOver(false)
    addEventListener('keydown', close)
    return () => removeEventListener('keydown', close)
  }, [over])
  const toggle = () => {
    if (inProject || phone) return setOver(!over)
    const next = small ? 'open' : 'small'
    setChoice(next)
    keep(KEY, next)
  }
  const link = (href: string, icon: keyof typeof ICONS, name: string, here: boolean, onClick?: () => void, count = 0) => (
    <a href={href} title={small ? name : undefined} aria-label={name} aria-current={here ? 'page' : undefined} onClick={() => { setOver(false); onClick?.() }}><Icon name={icon} /><span>{name}</span>{count > 0 && <small>{count}</small>}</a>
  )
  const open = shown?.id === area ? shown : null
  const parts = open?.stages.filter((s) => !s.unused) ?? []
  const done = parts.filter((s) => s.done).length
  const share = parts.length ? done / parts.length : 0
  const waiting = projects?.reduce((n, p) => n + (needs[p.id] ?? 0), 0) ?? 0
  return (
    <nav className="side" aria-label="Main" data-small={small || undefined} data-over={(inProject && !small) || undefined}>
      <div className="side-top">
        <a className="brand" href="#/" aria-label="DALIL, home" onClick={onNew}><Mark /><strong>DALIL</strong></a>
        <button type="button" aria-expanded={!small} aria-label={small ? 'Open the sidebar' : 'Close the sidebar'} title={small ? 'Open the sidebar' : 'Close the sidebar'} onClick={toggle}><Icon name="panel" /></button>
      </div>
      <a className="new" href="#/" title={small ? 'New project' : undefined} aria-label="New project" aria-current={area === '' ? 'page' : undefined} onClick={() => { setOver(false); onNew() }}><Icon name="add" /><span>New project</span></a>
      {link('#/today', 'list', 'Today', area === 'today', undefined, waiting)}
      {link('#/papers', 'book', 'My papers', area === 'papers')}
      {link('#/chats', 'talk', 'Conversations', area === 'chats')}
      {link('#/library', 'stars', 'Library map', area === 'library')}
      {link('#/plugins', 'plug', 'Plugins', area === 'plugins')}
      <div className="side-list">
        <h2><button type="button" aria-expanded={!folded} onClick={() => { setFolded(!folded); keep(FOLDED, folded ? '' : '1') }}>Projects<Icon name="down" />{!!projects?.length && <small>{projects.length}</small>}</button></h2>
        {projects?.length === 0 && <p className="muted">Your projects will be listed here.</p>}
        <ul className="projects">{projects?.filter((p) => !folded || p.id === area).map((p) => (
          <li key={p.id} data-open={p.id === area || undefined}>
            <div className="line-of">
              <a href={`#/p/${p.id}`} title={p.title} aria-label={needs[p.id] ? `${p.title}, something waits for you` : p.title} aria-current={p.id === area ? 'true' : undefined}><Tile id={p.id} title={p.title} /><span>{p.title}</span>{!!needs[p.id] && <small title="Waits for you">{needs[p.id]}</small>}</a>
              {!small && <ProjectMenu key={p.title} project={p} here={p.id === area} />}
            </div>
            {!small && open && p.id === area && !open.draft && <Tree project={open} view={view} item={item} onGo={() => setOver(false)} />}
          </li>
        ))}</ul>
        {!small && (['archived', 'trashed'] as const).map((state) => {
          const there = every?.filter((p) => p.state === state) ?? []
          return there.length > 0 && (
            <div className="shelf" key={state}>
              <button type="button" aria-expanded={shelf === state} onClick={() => setShelf(shelf === state ? '' : state)}><Icon name={state === 'archived' ? 'box' : 'bin'} /><span>{state === 'archived' ? 'Archive' : 'Trash'}</span><small>{there.length}</small></button>
              {shelf === state && <ul className="projects">{there.map((p) => (
                <li key={p.id}><div className="line-of">
                  {state === 'archived' ? <a href={`#/p/${p.id}`} title={p.title}><Tile id={p.id} title={p.title} /><span>{p.title}</span></a> : <span className="gone" title={p.title}><Tile id={p.id} title={p.title} /><span>{p.title}</span></span>}
                  <ProjectMenu key={p.title} project={p} here={p.id === area} />
                </div></li>
              ))}</ul>}
            </div>
          )
        })}
      </div>
      {!small && open && !open.draft && (
        <div className="side-card">
          <svg className="ring" width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="10" pathLength="100" /><circle cx="13" cy="13" r="10" pathLength="100" strokeDasharray={`${share * 100} 100`} /></svg>
          <span>{done === parts.length ? 'All stages done' : 'Stages done'}</span><small>{done} of {parts.length}</small>
        </div>
      )}
      {example && (
        <button type="button" className="side-card ai example" title="Back to my projects" onClick={() => void switchLibrary(false)}>
          <Icon name="stars" /><span><b>Example, all made up</b><em>Back to my projects</em></span>
        </button>
      )}
      {link('#/settings', 'sliders', 'Settings', area === 'settings')}
      {!small && ai && (
        <a className="side-card ai" href="#/settings" onClick={() => setOver(false)}>
          <i className="tile" data-tone={ai.local ? 2 : 3}><Icon name={ai.local ? 'chip' : 'cloud'} /></i>
          <span><b>{!ai.ready ? 'No AI chosen' : ai.provider === 'gemini' ? 'Google Gemini' : ai.model}</b><em>{!ai.ready ? 'Choose one in Settings' : ai.local ? 'AI on this computer' : ai.provider === 'gemini' ? 'Online AI' : 'AI on another computer'}</em></span>
        </a>
      )}
    </nav>
  )
}
