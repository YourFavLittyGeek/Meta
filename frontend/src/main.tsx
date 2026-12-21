import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import './style.css'
import { api, message, type ProjectSummary } from './api'
import { Workspace } from './Workspace'

function App() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  const [, area, pid, view, item] = hash.split('/')
  return area === 'p' && pid ? <Workspace key={pid} pid={pid} view={view ?? null} itemKey={item ?? null} /> : <Projects />
}

function Projects() {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    document.title = 'META'
    api.projects().then(setProjects, (e) => setError(message(e)))
  }, [])
  return (
    <main className="page">
      <h1>Projects</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {projects?.length === 0 && <p>No projects yet. Create one in the original app, then reload this page.</p>}
      <ul className="projects">
        {projects?.map((p) => <li key={p.id}><a href={`#/p/${p.id}`}><strong>{p.title}</strong>{p.question && <span className="muted">{p.question}</span>}</a></li>)}
      </ul>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
