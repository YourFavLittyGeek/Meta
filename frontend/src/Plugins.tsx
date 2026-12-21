import { useEffect, useState } from 'react'
import { api, message, SOURCES, type Preferences } from './api'
import { KeyForm } from './KeyForm'

const ABOUT: Record<string, string> = {
  pubmed: 'Free. A key is optional and makes large searches faster.',
  openalex: 'Free. Without a key, only the first 25 records are saved.',
  scopus: 'Needs a key from Elsevier, usually through your university.',
  wos: 'Needs a key from Clarivate, usually through your university.',
  embase: 'Needs a key from Elsevier, usually through your university.',
}

export function Plugins() {
  const [data, setData] = useState<Preferences | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    document.title = 'Plugins · META'
    api.preferences().then(setData, (e) => setError(message(e)))
  }, [])
  const turn = (id: string, on: boolean) => api.savePreferences({ [`${id}_enabled`]: on }).then((p) => { setData(p); setError('') }, (e) => setError(message(e)))
  return (
    <main className="page">
      <h1>Plugins</h1>
      <p className="muted">Databases that META can search for you. When one is off, you can still import its results from a file.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <ul className="options">
          {data.plugins.map((p) => (
            <li key={p.id}>
              <label className="option">
                <div><strong>{SOURCES[p.id]}</strong><p className="muted">{ABOUT[p.id]}</p></div>
                <input type="checkbox" role="switch" className="switch" aria-label={`Search ${SOURCES[p.id]}`} checked={p.on} onChange={(e) => void turn(p.id, e.target.checked)} />
              </label>
              {p.on && <KeyForm name={SOURCES[p.id]} setting={`${p.id}_api_key`} has={p.has_key} onSaved={setData} />}
              {p.on && !p.active && <p className="warn">Add a key before you can search here.</p>}
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
