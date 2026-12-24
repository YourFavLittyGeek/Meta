import { useEffect, useState } from 'react'
import { api, message, SOURCES, type Preferences } from './api'
import { KeyForm } from './KeyForm'
import { SourceTile } from './Tile'

const ABOUT: Record<string, string> = {
  pubmed: 'Free. A key is optional and makes large searches faster.',
  openalex: 'Free. Without a key, only the first 25 records are saved.',
  europepmc: 'Free, no key. Adds preprints and papers that PubMed does not have.',
  scopus: 'Needs a key from Elsevier, usually through your university.',
  wos: 'Needs a key from Clarivate, usually through your university.',
  embase: 'Needs a key from Elsevier, usually through your university.',
}

export function Plugins() {
  const [data, setData] = useState<Preferences | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    document.title = 'Plugins · DALIL'
    api.preferences().then(setData, (e) => setError(message(e)))
  }, [])
  const turn = (id: string, on: boolean) => {
    const before = data
    // The switch moves at once, and back if it could not be saved
    setData((d) => d && { ...d, plugins: d.plugins.map((p) => (p.id === id ? { ...p, on, active: on && (p.has_key || !p.needs_key) } : p)) })
    api.savePreferences({ [`${id}_enabled`]: on }).then((p) => { setData(p); setError('') }, (e) => { setData(before); setError(message(e)) })
  }
  return (
    <main className="page">
      <h1>Plugins</h1>
      <p className="muted">Databases that DALIL can search for you. When one is off, you can still import its results from a file.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {data && (
        <ul className="options plugins">
          {data.plugins.map((p) => (
            <li key={p.id}>
              <label className="option">
                <SourceTile id={p.id} name={SOURCES[p.id]} />
                <div className="grow"><strong>{SOURCES[p.id]}</strong><p className="muted">{ABOUT[p.id]}</p></div>
                <input type="checkbox" role="switch" className="switch" aria-label={`Search ${SOURCES[p.id]}`} checked={p.on} onChange={(e) => turn(p.id, e.target.checked)} />
              </label>
              {p.on && p.takes_key && <KeyForm name={SOURCES[p.id]} setting={`${p.id}_api_key`} has={p.has_key} onSaved={setData} />}
              {p.on && !p.active && <p className="warn">Add a key before you can search here.</p>}
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
