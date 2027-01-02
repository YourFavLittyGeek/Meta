import { useEffect, useState } from 'react'
import { api, message, type Protocol } from './api'
import { SetupForm } from './SetupForm'
import { Weights } from './Weights'
import type { ViewProps } from './Workspace'
import { SaveFiles } from './Picture'

export function ProtocolView({ project, reload, panel, revision, onUnsaved }: ViewProps) {
  const [saved, setSaved] = useState<Protocol | null>(null)
  const [draft, setDraft] = useState<Protocol | null>(null)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const show = (p: Protocol) => {
    setSaved(p)
    setDraft(p)
    setNote('')
    setError('')
  }
  useEffect(() => {
    api.protocol(project.id).then(show, (e) => setError(message(e)))
  }, [project.id, revision])
  const changed = !!draft && JSON.stringify(draft) !== JSON.stringify(saved)
  useEffect(() => {
    onUnsaved(changed)
    return () => onUnsaved(false)
  }, [changed, onUnsaved])
  return (
    <div className="columns">
      <main>
        {draft && (
          <form className="setup" onSubmit={(e) => { e.preventDefault(); api.saveProtocol(project.id, { ...draft, note }).then((p) => { show(p); void reload() }, (x) => setError(message(x))) }}>
            <h2>Protocol</h2>
            <SetupForm value={draft} onChange={(next) => setDraft({ ...draft, ...next })}>
              <label>Research question<textarea rows={2} value={draft.question} onChange={(e) => setDraft({ ...draft, question: e.target.value })} /></label>
            </SetupForm>
            {changed && (
              <div className="save-bar">
                {project.has_records && <p className="muted">Your searches and screening decisions stay as they are. If this change affects them, run the search again and recheck the records.</p>}
                <div className="row"><input className="grow" aria-label="Why does it change?" placeholder="Why does it change?" value={note} onChange={(e) => setNote(e.target.value)} /><button className="primary">Save as a new version</button><button type="button" onClick={() => saved && show(saved)}>Discard</button></div>
              </div>
            )}
          </form>
        )}
        {saved && !changed && <div className="setup"><Weights pid={project.id} when={saved} /></div>}
        {error && <p className="error" role="alert">{error}</p>}
      </main>
      <aside aria-label="Project status">
        {saved && (
          <section>
            <p><SaveFiles what="the protocol" files={[{ label: 'Word', url: `/api/projects/${project.id}/protocol.docx` }]} /></p>
            <p className="muted">In the order of PRISMA-P, with a plan for the analysis and texts for PROSPERO. What only you know is marked.</p>
            <h2>Versions</h2>
            <ul className="criteria">{saved.versions.map((v) => <li key={v.number}><b>{v.number}</b> {v.note} <span className="muted">{new Date(v.date).toLocaleDateString()}</span></li>)}</ul>
          </section>
        )}
        {panel}
      </aside>
    </div>
  )
}
