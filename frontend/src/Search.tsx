import { useEffect, useState } from 'react'
import { api, message, SOURCES, type RawRecord, type CitationLook, type SearchData } from './api'
import { KnownPapers, type Checked } from './Known'
import { SourceTile } from './Tile'
import { Words } from './Words'
import { Zotero } from './Zotero'
import type { ViewProps } from './Workspace'
import { SaveFiles } from './Picture'

export function Search({ project, reload, panel, revision }: ViewProps) {
  const [data, setData] = useState<SearchData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.search(project.id).then(setData, (e) => setError(message(e)))
  }, [project.id, revision])
  const update = (d: SearchData) => {
    setData(d)
    void reload()
  }
  const screened = !!project.stages.find((s) => s.name === 'Screening')?.done
  return (
    <div className="columns">
      <main>
        <div className="setup wide">
          <h2>Search</h2>
          {data && !data.runs.length && !project.automatic && <p className="muted">Do you have the PDFs already? <a href={`#/p/${project.id}/pdfs`}>Add them</a>, and this project needs no search.</p>}
          {error && <p className="error" role="alert">{error}</p>}
          {!data && !error && <p className="muted">Loading…</p>}
          {data && (
            <>
              {data.duplicates.total > 0 && <Duplicates pid={project.id} data={data} onDone={update} />}
              <Words pid={project.id} data={data} onChange={setData} />
              {data.again.length > 0 && <Again pid={project.id} data={data} onDone={update} />}
              {data.sources.filter((s) => s.online).map((s) => <Source key={s.id} pid={project.id} source={s} last={data.runs.find((r) => r.source === s.id && !r.file && !r.citations)} onDone={update} />)}
              {data.cite && <Citations pid={project.id} onDone={update} />}
              <Known pid={project.id} data={data} />
              <Zotero pid={project.id} onDone={update} />
              <Import pid={project.id} data={data} onDone={update} />
              {data.runs.length > 0 && (
                <section className="sheet">
                  <h3>Searches so far<small>{data.runs.length}</small></h3>
                  <p><SaveFiles what="the search report" files={[{ label: 'Word', url: `/api/projects/${project.id}/search-report.docx` }]} /></p>
                  <ul className="runs">
                    {data.runs.map((r) => (
                      <li key={r.id}>
                        <i className="bead" data-state={r.partial ? 'problem' : 'verified'} />
                        <div><strong>{r.citations ? 'Citations' : SOURCES[r.source]}</strong> {r.file ?? ''} <span className="muted">{new Date(r.date).toLocaleDateString()}</span>
                        <div>{r.file ? `${r.saved.toLocaleString()} records imported` : r.found === 0 ? 'Nothing found. Try fewer words, more synonyms or a wider range of years.' : r.known !== null ? `${r.found.toLocaleString()} found, ${r.saved.toLocaleString()} of them new` : `${r.saved.toLocaleString()} of ${r.found.toLocaleString()} records saved`}</div>
                        {r.partial && <div className="warn">This search is incomplete.{r.error ? ` ${r.error}` : ' Not every record was saved.'}</div>}
                        {r.query && <details><summary>Search used</summary><code>{r.query}</code></details>}
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              )}
            </>
          )}
        </div>
      </main>
      <aside aria-label="Project status">
        {data && data.records > 0 && (
          <section aria-live="polite">
            <h2>{data.studies.toLocaleString()} {screened ? 'studies, all screened' : 'studies to screen'}</h2>
            <p className="muted">{data.records.toLocaleString()} records found, duplicates removed: {(data.records - data.studies).toLocaleString()}.</p>
            <a className="button next" href={`#/p/${project.id}/${screened ? 'fulltext' : 'screen'}`}>{screened ? 'Next: read the full texts' : 'Next: screen the abstracts'}</a>
          </section>
        )}
        {panel}
      </aside>
    </div>
  )
}

function Known({ pid, data }: { pid: string; data: SearchData }) {
  const [text, setText] = useState(data.known.text)
  const [checked, setChecked] = useState<Checked>(null)
  const searches = data.sources.filter((s) => s.online && ['pubmed', 'openalex'].includes(s.id) && (s.last_query ?? s.query)).map((s) => ({ source: s.id, query: s.last_query ?? s.query }))
  if (!searches.length) return null
  return (
    <KnownPapers pid={pid} text={text} onText={setText} searches={searches} checked={checked} onChecked={setChecked}>
      <p className="muted">This tests your last search in each database, or the suggested one if you have not searched yet.</p>
      {data.known.missing.length > 0 && <p className="warn">Not among your records yet: {data.known.missing.join('; ')}</p>}
    </KnownPapers>
  )
}

/** The same searches once more, to bring the review up to date */
function Again({ pid, data, onDone }: { pid: string; data: SearchData; onDone: (d: SearchData) => void }) {
  const [busy, setBusy] = useState('')
  const [said, setSaid] = useState('')
  const [error, setError] = useState('')
  const last = data.runs.filter((r) => data.again.includes(r.source) && !r.file && !r.citations).map((r) => r.date).sort().at(-1)
  const run = async () => {
    setSaid('')
    setError('')
    let fresh = 0
    let now = data
    for (const source of data.again) {
      setBusy(SOURCES[source])
      try {
        now = await api.searchAgain(pid, source)
        fresh += now.runs.find((r) => r.source === source && !r.file && !r.citations)?.saved ?? 0
      } catch (e) {
        setError((all) => `${all} ${SOURCES[source]}: ${message(e)}`.trim())
      }
    }
    setBusy('')
    setSaid(fresh ? `${fresh.toLocaleString()} new ${fresh === 1 ? 'record' : 'records'}. Only these are left to screen, without the duplicates.` : 'Nothing new was found.')
    onDone(now)
  }
  return (
    <section className="sheet">
      <h3>Bring the search up to date{last && <small>last on {new Date(last).toLocaleDateString()}</small>}</h3>
      <div className="row">
        <button disabled={!!busy} onClick={() => void run()}>{busy ? `Searching ${busy}…` : 'Search again'}</button>
        <span className="muted" role="status">{said || `Repeats your last search in ${data.again.map((s) => SOURCES[s]).join(', ')}, and adds only what is new. Your decisions stay.`}</span>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}

/** The reference lists of the papers so far, and the papers that cite them */
function Citations({ pid, onDone }: { pid: string; onDone: (d: SearchData) => void }) {
  const [found, setFound] = useState<CitationLook | null>(null)
  const [ways, setWays] = useState({ back: true, forward: true })
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState('')
  const [error, setError] = useState('')
  const wait = async (work: () => Promise<void>) => {
    setBusy(true)
    setError('')
    setSaid('')
    try {
      await work()
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const add = () => wait(async () => {
    const before = found!
    const d = await api.addCitations(pid, ways)
    setFound(null)
    const saved = d.runs.filter((r) => r.citations).slice(0, Number(ways.back) + Number(ways.forward)).reduce((n, r) => n + r.saved, 0)
    setSaid(saved ? `${saved.toLocaleString()} records added. Those that you had already count as duplicates.` : `Nothing new for these ${before.papers} papers.`)
    onDone(d)
  })
  return (
    <section className="sheet">
      <h3>Follow the citations</h3>
      {!found ? (
        <div className="row">
          <button disabled={busy} onClick={() => void wait(async () => setFound(await api.followCitations(pid)))}>{busy ? 'Looking…' : 'Look for papers'}</button>
          <span className="muted" role="status">{said || 'Finds the papers in the reference lists of your papers, and the papers that cite them. PRISMA counts them apart.'}</span>
        </div>
      ) : (
        <>
          <p className="muted">OpenAlex knows {found.known} of your {found.papers} {found.included ? 'included papers' : 'papers that passed screening'}.</p>
          <label className="confirm"><input type="checkbox" checked={ways.back} onChange={(e) => setWays({ ...ways, back: e.target.checked })} />In their reference lists: {found.back.toLocaleString()}</label>
          <label className="confirm"><input type="checkbox" checked={ways.forward} onChange={(e) => setWays({ ...ways, forward: e.target.checked })} />Papers that cite them: {found.forward.toLocaleString()}</label>
          {found.forward > found.most && ways.forward && <p className="warn">Only the first {found.most.toLocaleString()} citing papers will be saved.</p>}
          <div className="row">
            <button className="primary" disabled={busy || !(ways.back || ways.forward)} onClick={() => void add()}>{busy ? 'Adding…' : 'Add them for screening'}</button>
            <button disabled={busy} onClick={() => setFound(null)}>Cancel</button>
          </div>
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}

function Source({ pid, source, last, onDone }: { pid: string; source: SearchData['sources'][number]; last?: SearchData['runs'][number]; onDone: (d: SearchData) => void }) {
  const [typed, setQuery] = useState<string | null>(null)
  const query = typed ?? source.last_query ?? source.query // follows the protocol until someone types
  const [limit, setLimit] = useState('2000')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async () => {
    setBusy(true)
    setError('')
    try {
      onDone(await api.runSearch(pid, source.id, query, Number(limit)))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <section className="sheet">
      <h3><SourceTile id={source.id} name={SOURCES[source.id]} />{SOURCES[source.id]}{last && <small>{last.saved.toLocaleString()} saved on {new Date(last.date).toLocaleDateString()}</small>}</h3>
      <form onSubmit={(e) => { e.preventDefault(); void run() }}>
        <textarea aria-label={`Search for ${SOURCES[source.id]}`} className="query" rows={4} value={query} placeholder="Fill in the protocol to get a suggested search, or type one" onChange={(e) => setQuery(e.target.value)} />
        <div className="row">
          <button className="primary" disabled={busy || !query.trim()}>{busy ? 'Searching…' : `Search ${SOURCES[source.id]}`}</button>
          <label className="row">Save up to<input className="limit" inputMode="numeric" value={limit} onChange={(e) => setLimit(e.target.value)} />records</label>
          {source.query && query !== source.query && <button type="button" className="link" onClick={() => setQuery(source.query)}>Use the suggested search</button>}
        </div>
        {source.id === 'europepmc' && <p className="muted">Adds preprints and papers that PubMed does not have. The last part, NOT SRC:MED, leaves out what PubMed has. Remove it if you do not search PubMed.</p>}
        {source.id === 'clinicaltrials' && <p className="muted">Finds trials that were never published, which matters for the risk of missing results. The years of the protocol are left out, because a trial is registered long before its paper.</p>}
        {source.cap && <p className="warn">Only the first {source.cap} records are saved without an {SOURCES[source.id]} key. Get a free key at openalex.org and add it in <a href="#/plugins">Plugins</a>.</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    </section>
  )
}

function Import({ pid, data, onDone }: { pid: string; data: SearchData; onDone: (d: SearchData) => void }) {
  const [source, setSource] = useState(data.sources.find((s) => !s.online)?.id ?? 'library')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const query = data.sources.find((s) => s.id === source)?.query
  return (
    <section className="sheet">
      <h3>Import a file</h3>
      <p className="muted">From another database: search on its own site and export the results. From EndNote, Mendeley or the Zotero of another computer: export your collection. RIS, BibTeX, EndNote XML, NBIB, ENW, CSV and Excel files all work, and the XML export of WHO ICTRP.</p>
      <div className="row">
        <select className="auto" aria-label="Where the file came from" value={source} onChange={(e) => { setSource(e.target.value); setCopied(false) }}>
          {data.sources.map((s) => <option key={s.id} value={s.id}>{SOURCES[s.id]}</option>)}
          <option value="library">Zotero, EndNote or Mendeley library</option>
        </select>
        <div className="upload">
          <label className="button">{busy ? 'Importing…' : 'Import a file'}
            <input
              type="file" accept=".ris,.txt,.nbib,.bib,.xml,.enw,.csv,.xlsx" disabled={busy}
              onChange={async (e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (!file) return
                setBusy(true)
                setError('')
                try {
                  onDone(await api.importFile(pid, source, file))
                } catch (x) {
                  setError(message(x))
                }
                setBusy(false)
              }}
            />
          </label>
        </div>
        {query && <button className="link" onClick={() => navigator.clipboard.writeText(query).then(() => setCopied(true), () => setError('The search could not be copied.'))}>{copied ? 'Copied' : `Copy the suggested ${SOURCES[source]} search`}</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}

function Duplicates({ pid, data, onDone }: { pid: string; data: SearchData; onDone: (d: SearchData) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { total, pairs } = data.duplicates
  const pair = pairs[0]
  const settle = async (same: boolean) => {
    setBusy(true)
    setError('')
    try {
      await api.settlePair(pid, pair.a.id, pair.b.id, same)
      onDone(await api.search(pid))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <section className="sheet" data-ask>
      <h3>Possible duplicates<small>{total.toLocaleString()} left</small></h3>
      <p className="muted">Records with the same DOI or PubMed number were joined for you. These look alike, so you decide.</p>
      <div className="versus"><Side record={pair.a} /><Side record={pair.b} /></div>
      <div className="row">
        <button disabled={busy} onClick={() => void settle(true)}>Same study</button>
        <button disabled={busy} onClick={() => void settle(false)}>Different studies</button>
        <span className="muted">Titles match {pair.score}%</span>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}

function Side({ record: r }: { record: RawRecord }) {
  return (
    <div>
      <strong>{r.title}</strong>
      <span className="muted">{[r.authors.slice(0, 3).join(', '), r.journal, r.year].filter(Boolean).join('. ')}</span>
      <span className="muted">{SOURCES[r.source]}{r.doi ? ` · ${r.doi}` : ''}</span>
    </div>
  )
}
