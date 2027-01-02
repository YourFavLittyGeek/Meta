import { useEffect, useState } from 'react'
import { api, message, SOURCES, type Project, type RawRecord, type CitationLook, type SearchData } from './api'
import { Improve } from './Improve'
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
              {!!data.look?.count && <NewPapers pid={project.id} look={data.look} onDone={update} />}
              {data.again.length > 0 && <Again pid={project.id} data={data} onDone={update} />}
              {data.sources.filter((s) => s.online).map((s) => <Source key={s.id} project={project} source={s} last={data.runs.find((r) => r.source === s.id && !r.file && !r.citations)} onDone={update} />)}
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
                        {r.file && !r.citations ? <RunText pid={project.id} run={r} onDone={update} /> : r.query && <details><summary>Search used</summary><code>{r.query}</code></details>}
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
/** Found by the monthly look. They come in with “Search again”, and only when the reviewer wants them. */
function NewPapers({ pid, look, onDone }: { pid: string; look: NonNullable<SearchData['look']>; onDone: (d: SearchData) => void }) {
  const [error, setError] = useState('')
  const more = look.count - look.titles.length
  return (
    <section className="sheet" aria-label="New papers">
      <h3>{look.count.toLocaleString()} new {look.count === 1 ? 'paper' : 'papers'}<small>looked on {new Date(look.date).toLocaleDateString()}</small></h3>
      <p>Murph repeated your saved search and compared it with what you have. Nothing was added, so your review and its PRISMA numbers are as they were.</p>
      <ul className="new-papers">{look.titles.map((t) => <li key={t}>{t}</li>)}{more > 0 && <li className="muted">and {more.toLocaleString()} more</li>}</ul>
      <div className="row"><button type="button" onClick={() => void api.putLookAside(pid).then(onDone, (e) => setError(message(e)))}>Do not show these again</button><span className="muted">To add them, use “Search again” below. Then screen them like the others.</span></div>
      {look.failed.length > 0 && <p className="warn">Could not look everywhere: {look.failed.map((f) => SOURCES[f.source] ?? f.source).join(', ')}.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}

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

function Source({ project, source, last, onDone }: { project: Project; source: SearchData['sources'][number]; last?: SearchData['runs'][number]; onDone: (d: SearchData) => void }) {
  const pid = project.id
  const [typed, setQuery] = useState<string | null>(null)
  const query = typed ?? source.last_query ?? source.query // follows the protocol until someone types
  const [limit, setLimit] = useState(source.id === 'crossref_search' ? '200' : '2000')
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
        {source.id === 'semantic' && <p className="muted">Here + means and, | means or, and - means not.</p>}
        {source.id === 'crossref_search' && <p className="muted">Crossref puts the best matches first and finds something for almost any words. So save only the first few hundred, and say in your paper that you used it as an extra source.</p>}
        {source.id === 'datacite' && <p className="muted">Finds datasets, theses and reports too, so expect more that does not fit.</p>}
        {source.cap && <p className="warn">Only the first {source.cap} records are saved without an {SOURCES[source.id]} key. Get a free key at openalex.org and add it in <a href="#/plugins">Plugins</a>.</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </form>
      {['pubmed', 'openalex', 'europepmc', 'clinicaltrials', 'semantic', 'arxiv', 'datacite'].includes(source.id) && query.trim() && <Improve key={source.id} project={project} source={source.id} query={query} onUse={setQuery} />}
    </section>
  )
}

/** How to get the results out of each database's own site. Plain words, as the sites name their buttons */
const EXPORT: Record<string, string[]> = {
  pubmed: ['Run your search on PubMed.', 'Choose Send to, then Citation manager, with All results.', 'Choose Create file. You get a .nbib file.'],
  scopus: ['Run your search on Scopus, then tick All.', 'Choose Export and pick RIS or CSV.', 'Tick Citation information, Bibliographical information and Abstract, then Export. If Scopus exports in parts, add each part here.'],
  embase: ['Run your search on Embase, then select all results.', 'Choose Export and pick RIS or CSV, with the full record.', 'Download the file. If Embase exports in parts, add each part here.'],
  wos: ['Run your search on Web of Science.', 'Choose Export and pick Plain text file, Tab delimited file, Excel or RIS.', 'Choose Full record. Web of Science exports in parts, so add each part here. Murph keeps one copy of each paper.'],
  europepmc: ['Run your search on Europe PMC.', 'Choose Export and pick RIS or CSV.', 'Download the file.'],
  openalex: ['Run your search on OpenAlex.', 'Choose Export and pick RIS or CSV.', 'Download the file.'],
  clinicaltrials: ['Run your search on ClinicalTrials.gov.', 'Choose Download and pick CSV, with all studies and all fields.', 'Download the file.'],
  ictrp: ['Run your search on the WHO ICTRP portal.', 'Choose Export results as XML.', 'Download the file.'],
  central: ['Open the Cochrane Library, choose Advanced search, then Search manager.', 'Paste the search, set the years in the date limits, and run it. Open the Trials tab.', 'Select all, choose Export selected citations, and pick RIS.'],
  cinahl: ['Run the search on CINAHL through EBSCOhost, with Boolean/Phrase as the search mode.', 'Choose Share, then Export results, and pick RIS.', 'EBSCOhost exports up to 25,000 records at a time, by email if there are many. Add each file here.'],
  psycinfo: ['Run the search on APA PsycInfo through EBSCOhost or Ovid. The search here is written for EBSCOhost.', 'Choose Export and pick RIS.', 'Download the file. Add each part here if it comes in parts.'],
  lilacs: ['Run the search on the BVS portal (bvsalud.org), which holds LILACS.', 'Choose Export, select all, and pick RIS.', 'Download the file.'],
  scholar: ['Google Scholar has no export of all results, and shows only the first 1,000.', 'Use the free program Publish or Perish with this search, then save the results as RIS or CSV.', 'Or save the papers to My library on Google Scholar and export them as RIS from there.'],
  library: ['In Zotero, right-click the collection and choose Export collection as RIS.', 'In EndNote, choose File, Export, and save as XML.', 'In Mendeley, select the papers and export them as RIS or BibTeX.'],
}
const TAKES_FILES = '.ris,.txt,.nbib,.bib,.xml,.enw,.csv,.xlsx,.xls'
const today = () => new Date().toISOString().slice(0, 10)

/** One button for each database. Each opens its export steps, the search to run there, and the file from it. */
function Import({ pid, data, onDone }: { pid: string; data: SearchData; onDone: (d: SearchData) => void }) {
  const [open, setOpen] = useState<string | null>(null)
  const offered = data.sources.filter((s) => !['semantic', 'arxiv', 'crossref_search', 'datacite'].includes(s.id)) // these have no export of their own
  const sources = [...offered.filter((s) => !s.online), ...offered.filter((s) => s.online), { id: 'library', online: false, query: '' }]
  return (
    <section className="sheet import-sources">
      <h3>Import from a database</h3>
      <p className="muted">For a database that Murph does not search itself, or a search you ran on its own site: search there, export the results, and add the file here.</p>
      <div className="db-tiles" role="list">
        {sources.map((s) => (
          <button key={s.id} type="button" role="listitem" className="db-tile" aria-expanded={open === s.id} onClick={() => setOpen(open === s.id ? null : s.id)}>
            <SourceTile id={s.id} name={SOURCES[s.id]} /><span>{s.id === 'library' ? 'Zotero, EndNote or Mendeley' : SOURCES[s.id]}</span>
          </button>
        ))}
      </div>
      {open && <ImportFrom key={open} pid={pid} source={open} suggested={data.sources.find((s) => s.id === open)?.query ?? ''} onDone={onDone} />}
    </section>
  )
}

function ImportFrom({ pid, source, suggested, onDone }: { pid: string; source: string; suggested: string; onDone: (d: SearchData) => void }) {
  const [query, setQuery] = useState(suggested)
  const [date, setDate] = useState(today())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState('')
  const [copied, setCopied] = useState(false)
  const name = source === 'library' ? 'your reference manager' : SOURCES[source]
  const add = async (files: File[]) => {
    setBusy(true)
    setError('')
    setDone('')
    let n = 0
    try {
      for (const file of files) {
        let d = await api.importFile(pid, source, file)
        if (d.imported && (query.trim() || date)) d = await api.editRun(pid, d.imported, source === 'library' ? '' : query.trim(), date)
        n += d.runs.find((r) => r.id === d.imported)?.saved ?? 0
        onDone(d)
      }
      setDone(`${n.toLocaleString()} ${n === 1 ? 'record' : 'records'} imported from ${name}${files.length > 1 ? `, in ${files.length} files` : ''}.`)
    } catch (x) {
      setError(message(x))
    }
    setBusy(false)
  }
  return (
    <div className="import-from">
      <ol className="export-steps">{(EXPORT[source] ?? EXPORT.library).map((s) => <li key={s}>{s}</li>)}</ol>
      {source !== 'library' && <>
        <label className="search-text">The search you run on {name}<span className="muted">Change it as you like. It is saved with the file, for PRISMA and your methods.</span>
          <textarea rows={4} value={query} placeholder={`Type or paste your ${name} search`} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <div className="row import-tools">
          {suggested && query !== suggested && <button type="button" className="link" onClick={() => setQuery(suggested)}>Use the suggested search</button>}
          <button type="button" className="link" disabled={!query.trim()} onClick={() => void navigator.clipboard.writeText(query).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500) }, () => setError('The search could not be copied.'))}>{copied ? 'Copied' : 'Copy the search'}</button>
          <label className="inline-field"><span>Searched on</span><input type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} /></label>
        </div>
      </>}
      <label className={busy ? 'button' : 'button primary'}>{busy ? 'Importing…' : `Add the file from ${name}`}
        <input type="file" hidden multiple accept={TAKES_FILES} disabled={busy} onChange={(e) => { const f = [...(e.target.files ?? [])]; e.target.value = ''; if (f.length) void add(f) }} />
      </label>
      {done && <p className="done" role="status">{done}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}

/** The search behind an imported file, which can be added or corrected later. */
function RunText({ pid, run, onDone }: { pid: string; run: SearchData['runs'][number]; onDone: (d: SearchData) => void }) {
  const [edit, setEdit] = useState(false)
  const [query, setQuery] = useState(run.query ?? '')
  const [date, setDate] = useState(run.searched || '')
  const [error, setError] = useState('')
  if (!edit) return (
    <div className="run-text">
      {run.query ? <details><summary>Search used{run.searched ? `, on ${run.searched}` : ''}</summary><code>{run.query}</code></details> : <span className="muted">The search behind this file is not recorded yet.</span>}
      <button type="button" className="link" onClick={() => setEdit(true)}>{run.query ? 'Change it' : 'Add the search'}</button>
    </div>
  )
  return (
    <form className="run-text editing" onSubmit={(e) => { e.preventDefault(); void api.editRun(pid, run.id, query, date).then((d) => { onDone(d); setEdit(false) }, (x) => setError(message(x))) }}>
      <textarea rows={3} aria-label="The search, as you ran it" value={query} onChange={(e) => setQuery(e.target.value)} />
      <div className="row"><label className="inline-field"><span>Searched on</span><input type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} /></label><button className="primary">Save</button><button type="button" onClick={() => setEdit(false)}>Cancel</button></div>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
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
