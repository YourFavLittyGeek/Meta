import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api, message, type ListedProject } from './api'
import { projectsChanged } from './store'

const LABEL = { archive: 'Archive', unarchive: 'Take out of the archive', trash: 'Move to the trash', restore: 'Restore' } as const

/** Three dots on a project in the sidebar, with everything that can be done with it. */
export function ProjectMenu({ project: p, here }: { project: ListedProject; here: boolean }) {
  const [at, setAt] = useState<{ top: number; left: number } | null>(null)
  const [doing, setDoing] = useState<'' | 'rename' | 'delete'>('')
  const [name, setName] = useState(p.title)
  const [error, setError] = useState('')
  const dots = useRef<HTMLButtonElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const close = () => { setAt(null); dots.current?.focus() }
  useEffect(() => {
    if (!at) return
    box.current?.querySelector<HTMLElement>('button, a')?.focus()
    const away = (e: Event) => { if (!box.current?.contains(e.target as Node) && !dots.current?.contains(e.target as Node)) setAt(null) }
    const scrolled = () => setAt(null)
    addEventListener('pointerdown', away)
    addEventListener('scroll', scrolled, true)
    addEventListener('resize', scrolled)
    return () => { removeEventListener('pointerdown', away); removeEventListener('scroll', scrolled, true); removeEventListener('resize', scrolled) }
  }, [at])
  useEffect(() => { if (doing) dialog.current?.showModal() }, [doing])
  const run = (action: Parameters<typeof api.changeProject>[1], value?: string) =>
    api.changeProject(p.id, action, value).then(() => {
      setDoing('')
      setAt(null)
      if (here && (action === 'trash' || action === 'delete')) location.hash = '#/'
      if (here && action === 'rename') location.reload() // the open page shows the name in many places
      projectsChanged()
    }, (e) => setError(message(e)))
  const toggle = () => {
    if (at) return setAt(null)
    const r = dots.current!.getBoundingClientRect()
    setError('')
    setAt({ top: Math.min(r.bottom + 4, innerHeight - 250), left: Math.min(r.left, innerWidth - 220) })
  }
  const move = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') { e.stopPropagation(); return close() }
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    e.preventDefault()
    const all = [...box.current!.querySelectorAll<HTMLElement>('button, a')]
    all[(all.indexOf(document.activeElement as HTMLElement) + (e.key === 'ArrowDown' ? 1 : -1) + all.length) % all.length]?.focus()
  }
  const item = (action: keyof typeof LABEL) => <button role="menuitem" onClick={() => void run(action)}>{LABEL[action]}</button>
  return (
    <>
      <button ref={dots} type="button" className="dots-button" aria-haspopup="menu" aria-expanded={!!at} aria-label={`Options for ${p.title}`} title="Options" onClick={toggle}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="5" r="1.8" /><circle cx="12" cy="12" r="1.8" /><circle cx="12" cy="19" r="1.8" /></svg>
      </button>
      {at && createPortal(
        <div ref={box} className="pop" role="menu" aria-label={p.title} style={at} onKeyDown={move}>
          {p.state !== 'trashed' && <>
            <button role="menuitem" onClick={() => { setName(p.title); setAt(null); setDoing('rename') }}>Rename</button>
            <a role="menuitem" href={`#/p/${p.id}/protocol`} onClick={() => setAt(null)}>Project settings</a>
            <button role="menuitem" onClick={() => void api.startBring({ pid: p.id }).then((r) => { setAt(null); location.hash = `#/bring/${r.id}` }, (e) => setError(message(e)))}>Bring in outside work</button>
            <a role="menuitem" href={`#/p/${p.id}/files`} onClick={() => setAt(null)}>Export files</a>
            <a role="menuitem" href={api.backupUrl(p.id)} download onClick={() => setAt(null)}>Save a backup</a>
            {item(p.state === 'archived' ? 'unarchive' : 'archive')}
            {item('trash')}
          </>}
          {p.state === 'trashed' && <>{item('restore')}<button role="menuitem" className="danger" onClick={() => { setAt(null); setDoing('delete') }}>Delete forever…</button></>}
          {error && <p className="error" role="alert">{error}</p>}
        </div>, document.body,
      )}
      {doing && createPortal(
        <dialog ref={dialog} className="ask-dialog" onClose={() => { setDoing(''); dots.current?.focus() }}>
          <form onSubmit={(e) => { e.preventDefault(); void run(doing, doing === 'rename' ? name : p.title) }}>
            {doing === 'rename' ? <label>Name of the project<input autoFocus maxLength={200} value={name} onChange={(e) => setName(e.target.value)} /></label> : <>
              <h2>Delete “{p.title}” forever?</h2>
              <p>Its search results, decisions, extracted values, conversations and PDFs are erased from this computer. Nobody can bring them back. Papers in your own libraries stay.</p>
            </>}
            {error && <p className="error" role="alert">{error}</p>}
            <div className="row to-end">
              <button type="button" onClick={() => dialog.current?.close()}>Cancel</button>
              <button className={doing === 'rename' ? 'primary' : 'danger-button'} disabled={doing === 'rename' && !name.trim()}>{doing === 'rename' ? 'Save' : 'Delete forever'}</button>
            </div>
          </form>
        </dialog>, document.body,
      )}
    </>
  )
}
