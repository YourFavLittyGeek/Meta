import { useCallback, useEffect, useState } from 'react'
import { api, message, type Project } from './api'
import { DropBox } from './DropBox'

/** Many PDFs at once, from outside a project. DALIL finds the paper of each file. */
export function AddMany({ projects, onAdded, onClose }: { projects: { id: string; title: string }[]; onAdded: () => Promise<unknown>; onClose: () => void }) {
  const [pid, setPid] = useState(projects.length === 1 ? projects[0].id : '')
  const [project, setProject] = useState<Project | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => (pid ? api.project(pid).then(setProject, (e) => setError(message(e))) : Promise.resolve()), [pid])
  useEffect(() => { setProject(null); setError(''); void load() }, [load])
  return (
    <section className="add-many" aria-label="Add PDFs">
      <div className="row nowrap"><h2 className="grow">Add PDFs</h2><button className="link" onClick={onClose}>Close</button></div>
      {projects.length > 1 && <label>Project they belong to<select value={pid} onChange={(e) => setPid(e.target.value)}><option value="">Choose a project</option>{projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>}
      {error && <p className="error" role="alert">{error}</p>}
      {project && <DropBox key={pid} project={project} onAdded={async () => { await load(); await onAdded() }} />}
      {project?.has_records && <p className="muted">Files are matched to papers that passed screening. For any other paper, open it and choose “Add the PDF”.</p>}
    </section>
  )
}
