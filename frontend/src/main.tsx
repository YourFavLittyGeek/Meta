import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import './style.css'
import { Home } from './Home'
import { Workspace } from './Workspace'

function App() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    addEventListener('hashchange', update)
    return () => removeEventListener('hashchange', update)
  }, [])
  const [, area, pid, view, item] = hash.split('/')
  return area === 'p' && pid ? <Workspace key={pid} pid={pid} view={view ?? null} itemKey={item ?? null} /> : <Home />
}

createRoot(document.getElementById('root')!).render(<App />)
