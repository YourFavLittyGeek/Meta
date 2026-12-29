import { useState, type ReactNode } from 'react'
import { api, type References } from './api'
import { same, within, type Run, type Scope } from './References'
import { recall, remember } from './store'

const INSIDE = ' / '
const ICON = {
  all: <path d="M5 4h4v16H5zM9 4h4v16H9zM13.500 5l3.800-1 4 15.500-3.800 1z" />, folder: <path d="M3.500 6.500h6l2 2.500h9v10h-17z" />, search: <><circle cx="11" cy="11" r="6" /><path d="m15.500 15.500 4.500 4.500" /></>,
  tag: <path d="M4 4h8l8 8-8 8-8-8zM8 8h.010" />, twins: <><rect x="4" y="4" width="11" height="13" rx="2" /><path d="M9 20h9a2 2 0 0 0 2-2V8" /></>, bin: <path d="M5 7h14M10 7V4.500h4V7M7 7l1 13h8l1-13" />,
  project: <><rect x="4" y="5" width="16" height="14" rx="2" /><path d="M4 10h16M10 10v9" /></>, loose: <path d="M7 3.500h7l4 4v13H7zM14 3.500v4h4" />,
}
const Icon = ({ name }: { name: keyof typeof ICON }) => <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICON[name]}</svg>

/** A branch that opens and closes, and stays as it was left */
function Branch({ id, label, icon, count, start = true, children }: { id: string; label: string; icon: keyof typeof ICON; count?: number; start?: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(() => { const was = recall(`tree-${id}`); return was ? was === '1' : start })
  return (
    <li>
      <button className="lib branch" aria-expanded={open} onClick={() => { setOpen(!open); remember(`tree-${id}`, open ? '0' : '1') }}><i className="turn" aria-hidden="true" /><Icon name={icon} /><span>{label}</span>{!!count && <small>{count.toLocaleString()}</small>}</button>
      {open && <ul>{children}</ul>}
    </li>
  )
}

/** Projects, libraries, saved searches and tags, as one tree */
export function LibraryTree({ data, scope, tags, tag, go, onTag, onSearch, run }: { data: References; scope: Scope; tags: [string, number][]; tag: string; go: (s: Scope) => void; onTag: (t: string) => void; onSearch: (look: Record<string, string>) => void; run: Run }) {
  const [adding, setAdding] = useState<string | null>(null) // the library that the new one goes into
  const [name, setName] = useState('')
  const lib = (s: Scope, label: string, icon: keyof typeof ICON, counted = true) => (
    <button className="lib" aria-current={same(s, scope) ? 'true' : undefined} title={label} onClick={() => go(s)}><Icon name={icon} /><span>{label}</span>{counted && <small>{data.papers.filter((p) => within(p, s)).length.toLocaleString()}</small>}</button>
  )
  const form = (inside: string) => adding === inside && (
    <li><form onSubmit={(e) => {
      e.preventDefault()
      const full = inside + name.trim()
      void run(async () => { go({ kind: 'own', id: (await api.changeLibrary({ action: 'create', name: full })).id }); return `“${full}” is ready.` }).then((ok) => ok && setAdding(null))
    }}>
      <input autoFocus aria-label={inside ? `Name of the library inside ${inside.slice(0, -INSIDE.length)}` : 'Name of the new library'} placeholder="Name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Escape' && setAdding(null)} />
      <div className="row"><button className="primary" disabled={!name.trim()}>Create</button><button type="button" className="link" onClick={() => setAdding(null)}>Cancel</button></div>
    </form></li>
  )
  const start = (inside: string) => { setName(''); setAdding(inside) }
  /** "Heart / Trials" is shown as Trials inside Heart, when there is a Heart */
  const parent = (l: { id: string; name: string }) => data.libraries.filter((o) => o.id !== l.id && l.name.startsWith(o.name + INSIDE)).reduce((best, o) => (o.name.length > best.length ? o.name : best), '')
  const libraries = (inside: string): ReactNode => data.libraries.filter((l) => parent(l) === (inside && inside.slice(0, -INSIDE.length)))
    .map((l) => {
      const own = l.name + INSIDE
      const more = data.libraries.some((o) => o.name.startsWith(own))
      return (
        <li key={l.id}>
          <div className="line-of">{lib({ kind: 'own', id: l.id }, l.name.slice(inside.length), 'folder')}<button className="dots-button" aria-label={`New library inside ${l.name}`} title="New library inside this one" onClick={() => start(own)}>+</button></div>
          {(more || adding === own) && <ul>{form(own)}{libraries(own)}</ul>}
        </li>
      )
    })
  const [active, old] = [data.projects.filter((p) => !p.archived), data.projects.filter((p) => p.archived)]
  return (
    <nav className="libs" aria-label="Libraries">
      <ul>
        <li>{lib({ kind: 'all' }, 'All papers', 'all')}</li>
        <Branch id="projects" label="Projects" icon="project" count={active.length}>
          {active.map((p) => <li key={p.id}>{lib({ kind: 'project', id: p.id }, p.title, 'folder')}</li>)}
          {!active.length && <li className="muted">Each project gets a library.</li>}
          {old.length > 0 && <Branch id="archive" label="Archive" icon="folder" count={old.length} start={false}>{old.map((p) => <li key={p.id}>{lib({ kind: 'project', id: p.id }, p.title, 'folder')}</li>)}</Branch>}
        </Branch>
        <Branch id="own" label="My libraries" icon="all" count={data.libraries.length}>
          {libraries('')}
          {form('')}
          {adding === null && <li><button className="lib add" onClick={() => start('')}>+ New library</button></li>}
        </Branch>
        {data.searches.length > 0 && <Branch id="searches" label="Saved searches" icon="search" count={data.searches.length}>
          {data.searches.map((s) => <li key={s.id}><div className="line-of"><button className="lib" title={s.name} onClick={() => onSearch(s.look)}><Icon name="search" /><span>{s.name}</span></button><button className="dots-button" aria-label={`Remove the search ${s.name}`} title="Remove" onClick={() => void run(async () => { await api.removeSearch(s.id); return `The search “${s.name}” is removed.` })}>×</button></div></li>)}
        </Branch>}
        {tags.length > 0 && <Branch id="tags" label="Tags" icon="tag" count={tags.length}>
          {tags.map(([t, n]) => <li key={t}><button className="lib tag-line" aria-pressed={t === tag} onClick={() => onTag(t)}><Icon name="tag" /><span>{t}</span><small>{n}</small></button></li>)}
        </Branch>}
        <li>{lib({ kind: 'loose' }, 'In no library', 'loose')}</li>
        <li>{lib({ kind: 'duplicates' }, 'Duplicates', 'twins', false)}</li>
        <li>{lib({ kind: 'trash' }, 'Trash', 'bin')}</li>
      </ul>
    </nav>
  )
}
