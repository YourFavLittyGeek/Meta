import { useEffect, useState } from 'react'
import { api, type ProjectSummary } from './api'
import { Icon as Mark } from './Logo'

const ICONS = {
  panel: <><rect x="3" y="4" width="18" height="16" rx="3" /><path d="M9 4v16" /></>,
  add: <><circle cx="12" cy="12" r="9" /><path d="M12 8v8M8 12h8" /></>,
  list: <path d="M4 6l1.5 1.5L8 5M4 12l1.5 1.5L8 11M4 18l1.5 1.5L8 17M12 6h8M12 12h8M12 18h8" />,
  stars: <><circle cx="6" cy="7" r="2.2" /><circle cx="18" cy="6" r="1.8" /><circle cx="13" cy="17" r="2.8" /><path d="M8.2 7l8-.8M7 9l4.6 5.6M17.4 7.7l-3.2 6.7" /></>,
  book: <path d="M5 4h4v16H5zM9 4h4v16H9zM13.500 5l3.800-1 4 15.500-3.800 1z" />,
  plug: <path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4" />,
  sliders: <><path d="M4 7h9M19 7h1M4 17h1M11 17h9" /><circle cx="16" cy="7" r="3" /><circle cx="8" cy="17" r="3" /></>,
}

const Icon = ({ name }: { name: keyof typeof ICONS }) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICONS[name]}</svg>
)

const KEY = 'sidebar'
const saved = () => {
  try {
    return localStorage.getItem(KEY)
  } catch {
    return null
  }
}

/** On every page. Starts open on the start page and as icons inside a project and beside the libraries, until someone chooses. */
export function Sidebar({ area, inProject, onNew }: { area: string; inProject: boolean; onNew: () => void }) {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null)
  const [choice, setChoice] = useState(saved)
  const [over, setOver] = useState(false) // opened inside a project: closes again after a choice
  const phone = matchMedia('(max-width: 760px)').matches
  const small = inProject || phone ? !over : choice === 'small'
  useEffect(() => {
    api.projects().then(setProjects, () => {}) // the page itself reports when DALIL is not running
    setOver(false)
    const again = () => void api.projects().then(setProjects, () => {})
    addEventListener('projects-changed', again)
    return () => removeEventListener('projects-changed', again)
  }, [area])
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
    try {
      localStorage.setItem(KEY, next)
    } catch {
      // Storage is blocked: the choice lasts until the page is closed
    }
  }
  const link = (href: string, icon: keyof typeof ICONS, name: string, here: boolean, onClick?: () => void) => (
    <a href={href} title={small ? name : undefined} aria-label={name} aria-current={here ? 'page' : undefined} onClick={() => { setOver(false); onClick?.() }}><Icon name={icon} /><span>{name}</span></a>
  )
  return (
    <nav className="side" aria-label="Main" data-small={small || undefined} data-over={(inProject && !small) || undefined}>
      <div className="side-top">
        <a className="brand" href="#/" aria-label="DALIL, home" onClick={onNew}><Mark /><strong>DALIL</strong></a>
        <button type="button" aria-expanded={!small} aria-label={small ? 'Open the sidebar' : 'Close the sidebar'} title={small ? 'Open the sidebar' : 'Close the sidebar'} onClick={toggle}><Icon name="panel" /></button>
      </div>
      {link('#/', 'add', 'New project', area === '', onNew)}
      {link('#/today', 'list', 'Today', area === 'today')}
      {link('#/papers', 'book', 'My papers', area === 'papers')}
      {link('#/library', 'stars', 'Library map', area === 'library')}
      {link('#/plugins', 'plug', 'Plugins', area === 'plugins')}
      <div className="side-list">
        <h2>Projects</h2>
        {projects?.length === 0 && <p className="muted">Your projects will be listed here.</p>}
        <ul>{projects?.map((p) => <li key={p.id}><a href={`#/p/${p.id}`} title={p.title} aria-current={p.id === area ? 'page' : undefined}><span>{p.title}</span></a></li>)}</ul>
      </div>
      {link('#/settings', 'sliders', 'Settings', area === 'settings')}
    </nav>
  )
}
