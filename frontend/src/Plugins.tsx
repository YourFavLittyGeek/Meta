import { useEffect, useState } from 'react'
import { api, message, SOURCES, type Preferences } from './api'
import { KeyForm } from './KeyForm'
import { SourceTile } from './Tile'

const ABOUT: Record<string, string> = {
  pubmed: 'Free. A key is optional and makes large searches faster.',
  openalex: 'Free. Without a key, only the first 25 records are saved.',
  europepmc: 'Free, no key. Adds preprints and papers that PubMed does not have.',
  clinicaltrials: 'Free, no key. Trials that were registered, also those that were never published.',
  semantic: 'Free. Papers from all fields. It is often busy; its free key, added under Full text below, helps.',
  arxiv: 'Free, no key. Preprints in physics, mathematics, computer science and statistics. Little medicine.',
  crossref_search: 'Free, no key. Papers from nearly all publishers. It puts the best matches first instead of searching word for word, so use it as an extra, not as one of your main databases.',
  datacite: 'Free, no key. Datasets, theses, reports and preprints, which the other databases often miss.',
  scopus: 'Needs a key from Elsevier, usually through your university.',
  wos: 'Needs a key from Clarivate, usually through your university.',
  embase: 'Needs a key from Elsevier, usually through your university.',
}

const FULL: Record<string, { name: string; about: string; get?: string }> = {
  unpaywall: { name: 'Unpaywall', about: 'Free. Knows legal copies of over 40 million papers. It asks for your email address with each question, and nobody else gets it.' },
  semanticscholar: { name: 'Semantic Scholar', about: 'Free. A key is optional and makes many papers faster.', get: 'https://www.semanticscholar.org/product/api' },
  core: { name: 'CORE', about: 'Copies kept by universities. Needs a free key.', get: 'https://core.ac.uk/services/api' },
  crossref: { name: 'Crossref', about: 'Free, no key. Links that the publishers give themselves.' },
  preprints: { name: 'arXiv, medRxiv and bioRxiv', about: 'Free, no key. For papers that are preprints themselves.' },
  elsevier: { name: 'Elsevier', about: 'ScienceDirect papers that your university pays for. Needs a key, and mostly works only on the university network.', get: 'https://dev.elsevier.com' },
  wiley: { name: 'Wiley', about: 'Wiley papers that your university pays for. Needs a key.', get: 'https://onlinelibrary.wiley.com/library-info/resources/text-and-datamining' },
}

/** One line of text that is saved as a setting, and shown again */
function Line({ label, setting, value, placeholder, onSaved }: { label: string; setting: string; value?: string; placeholder: string; onSaved: (p: Preferences) => void }) {
  const [text, setText] = useState(value ?? '')
  const [error, setError] = useState('')
  const save = (v: string) => api.savePreferences({ [setting]: v }).then((p) => { setText(value === undefined ? '' : v); setError(''); onSaved(p) }, (e) => setError(message(e)))
  return (
    <>
      <form onSubmit={(e) => { e.preventDefault(); void save(text.trim()) }}><input className="grow" spellCheck={false} aria-label={label} placeholder={placeholder} value={text} onChange={(e) => setText(e.target.value)} /><button disabled={!text.trim() || text === value}>Save</button>{!!value && <button type="button" onClick={() => void save('')}>Remove</button>}</form>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

export function Plugins() {
  const [data, setData] = useState<Preferences | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    document.title = 'Plugins · Murph'
    api.preferences().then(setData, (e) => setError(message(e)))
  }, [])
  const turnFull = (id: string, on: boolean) => {
    const before = data
    setData((d) => d && { ...d, fulltext: d.fulltext.map((p) => (p.id === id ? { ...p, on } : p)) })
    api.savePreferences({ [`${id}_enabled`]: on }).then((p) => { setData(p); setError('') }, (e) => { setData(before); setError(message(e)) })
  }
  const turn = (id: string, on: boolean) => {
    const before = data
    // The switch moves at once, and back if it could not be saved
    setData((d) => d && { ...d, plugins: d.plugins.map((p) => (p.id === id ? { ...p, on, active: on && (p.has_key || !p.needs_key) } : p)) })
    api.savePreferences({ [`${id}_enabled`]: on }).then((p) => { setData(p); setError('') }, (e) => { setData(before); setError(message(e)) })
  }
  return (
    <main className="page">
      <h1>Plugins</h1>
      <h2>Search</h2>
      <p className="muted">Databases that Murph can search for you. When one is off, you can still import its results from a file.</p>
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
      {data && <>
        <h2>New papers</h2>
        <ul className="options plugins">
          <li>
            <label className="option">
              <div className="grow"><strong>Look for new papers every month</strong><p className="muted">When you open Murph and your last search is more than 30 days old, it repeats your saved searches in the same databases. It only tells you what is new. Nothing is added until you press “Search again” in the project.</p></div>
              <input type="checkbox" role="switch" className="switch" aria-label="Look for new papers every month" checked={data.search_monthly} onChange={(e) => api.savePreferences({ search_monthly: e.target.checked }).then(setData, (x) => setError(message(x)))} />
            </label>
          </li>
        </ul>
        <h2>Full text</h2>
        <p className="muted">Where Murph looks for the PDF of a paper, in My papers and in your projects. It always starts with PubMed Central and OpenAlex, which are free. Only the DOI or PubMed number of the paper is sent.</p>
        <ul className="options plugins">
          <li>
            <label className="option">
              <div className="grow"><strong>Find PDFs by itself</strong><p className="muted">When you open Full text after screening, Murph looks for the free PDFs right away. When this is off, it waits until you press the button. Automatic mode always looks when you confirm its screening.</p></div>
              <input type="checkbox" role="switch" className="switch" aria-label="Find PDFs by itself" checked={data.fulltext_auto} onChange={(e) => api.savePreferences({ fulltext_auto: e.target.checked }).then(setData, (x) => setError(message(x)))} />
            </label>
          </li>
          <li>
            <div className="option"><div className="grow"><strong>Your university library</strong><p className="muted">Opens papers that are not free in your browser, through your library's login. Your library's website shows its link, often under “off-campus access”. Write {'{doi}'} where the DOI goes.</p></div></div>
            <Line label="Link of your library" setting="library_link" value={data.library_link} placeholder="https://login.proxy.example.edu/login?url=https://doi.org/{doi}" onSaved={setData} />
          </li>
          {data.fulltext.map((p) => (
            <li key={p.id}>
              <label className="option">
                <div className="grow"><strong>{FULL[p.id].name}</strong><p className="muted">{FULL[p.id].about}{FULL[p.id].get && <> <a href={FULL[p.id].get} target="_blank" rel="noreferrer">Get a key</a></>}</p></div>
                <input type="checkbox" role="switch" className="switch" aria-label={`Look in ${FULL[p.id].name}`} checked={p.on} onChange={(e) => turnFull(p.id, e.target.checked)} />
              </label>
              {p.on && p.takes === 'key' && <KeyForm name={FULL[p.id].name} setting={`${p.id}_api_key`} has={p.has} onSaved={setData} />}
              {p.on && p.takes === 'email' && (p.has ? <div className="row"><span className="muted">Your email address is saved.</span><button onClick={() => void api.savePreferences({ unpaywall_email: '' }).then(setData, (e) => setError(message(e)))}>Remove</button></div>
                : <Line label="Email address for Unpaywall" setting="unpaywall_email" placeholder="Your email address" onSaved={setData} />)}
              {p.on && p.needs && !p.has && <p className="muted">Not used until you add {p.takes === 'email' ? 'an email address' : 'a key'}.</p>}
            </li>
          ))}
        </ul>
      </>}
    </main>
  )
}
