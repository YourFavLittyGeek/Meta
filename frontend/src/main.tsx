import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import './style.css'
import { Bring } from './Bring'
import { bendLight } from './glass'
import { glassSelects } from './select'
import { HistoryPage } from './History'
import { CheckReferences } from './CheckReferences'
import { Home } from './Home'
import { Plugins } from './Plugins'
import { api } from './api'
import { Preparing } from './Preparing'
import { ReferencesPage } from './References'
import { Settings } from './Settings'
import { Sidebar } from './Sidebar'
import { Today } from './Today'
import { Workspace } from './Workspace'

glassSelects()

const GalaxyPage = lazy(() => import('./galaxy/Galaxy').then((m) => ({ default: m.GalaxyPage })))
const LibraryPage = lazy(() => import('./Library').then((m) => ({ default: m.LibraryPage })))

// Lessons were a page of their own before Learn
if (location.hash.startsWith('#/lessons')) location.replace('#/galaxy')

function App() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  // Once after the start: look for papers that came out since the last search, if a month has passed
  useEffect(() => {
    let timer = 0
    const wait = ({ running }: { running: boolean }, began = false) => {
      if (running) timer = window.setTimeout(() => void api.looks().then((now) => wait(now, true), () => {}), 4000)
      else if (began) dispatchEvent(new Event('projects-changed'))
    }
    timer = window.setTimeout(() => void api.startLooks().then((now) => wait(now, now.running), () => {}), 3000)
    return () => clearTimeout(timer)
  }, [])
  const [, area, pid, view, item] = hash.split('/')
  // Choosing New while already on the start page clears what is there
  const [fresh, setFresh] = useState(0)
  return (
    <div className="shell">
      <Preparing />
      <Sidebar area={area === 'p' ? pid : (area ?? '')} view={area === 'p' ? (view ?? '') : ''} item={item ?? null} inProject={(area === 'p' && !!view && view !== 'chat') || area === 'papers' || area === 'galaxy'} onNew={() => setFresh((n) => n + 1)} />
      <div className="stage">
      {area === 'p' && pid ? <Workspace key={pid} pid={pid} view={view ?? null} itemKey={item ?? null} />
        : area === 'settings' ? <Settings /> : area === 'bring' ? <Bring key={pid ?? ''} id={pid ?? null} /> : area === 'plugins' ? <Plugins /> : area === 'galaxy' ? <Suspense fallback={<main />}><GalaxyPage planet={pid ?? null} lesson={view ?? null} more={item ?? null} /></Suspense> : area === 'today' ? <Today /> : area === 'chats' ? <HistoryPage /> : area === 'references' ? <CheckReferences /> : area === 'papers' ? <ReferencesPage item={pid ?? null} /> : area === 'library' ? <Suspense fallback={<main><p className="muted">Loading…</p></main>}><LibraryPage /></Suspense> : <Home key={fresh} />}
      </div>
    </div>
  )
}

// A file dropped beside the drop box would otherwise replace the whole app
for (const event of ['dragover', 'drop']) addEventListener(event, (e) => e.preventDefault())

bendLight()
createRoot(document.getElementById('root')!).render(<App />)
