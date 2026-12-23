import { useCallback, useEffect, useMemo, useState } from 'react'
import { AddMany } from './AddMany'
import { api, message, type Reference, type References, type StarText } from './api'
import { Marked } from './Evidence'
import { Reader } from './Reader'
import { Upload } from './Upload'

const SAY = { include: 'Included', screened: 'Passed screening', added: 'Added by you', open: 'Not decided', exclude: 'Excluded' }
type Verdict = keyof typeof SAY
const ORDER = Object.keys(SAY) as Verdict[]
const COLUMNS = [['title', 'Title'], ['author', 'Authors'], ['year', 'Year'], ['journal', 'Journal'], ['verdict', 'Decision'], ['pdf', 'PDF']] as const
type Column = (typeof COLUMNS)[number][0]
const AT_ONCE = 200

/** The furthest a paper got in any project */
const verdict = (p: Reference): Verdict => ORDER.find((v) => p.in.some((i) => i.verdict === v)) ?? 'open'
const people = (a: string[]) => (a.length > 3 ? `${a.slice(0, 3).join(', ')} et al.` : a.join(', '))
const cite = (p: Reference) => [people(p.authors), p.year && `(${p.year})`, p.title.replace(/\.$/, ''), p.journal, p.doi && `https://doi.org/${p.doi}`].filter(Boolean).join('. ').replace('. (', ' (')

/** Every paper of every project, like a reference manager. */
export function ReferencesPage({ item }: { item: string | null }) {
  const [data, setData] = useState<References | null>(null)
  const [error, setError] = useState('')
  const [find, setFind] = useState('')
  const [project, setProject] = useState('')
  const [only, setOnly] = useState<'' | Verdict>('')
  const [pdf, setPdf] = useState<'' | 'with' | 'without'>('')
  const [sort, setSort] = useState<{ by: Column; down: boolean }>({ by: 'verdict', down: false })
  const [most, setMost] = useState(AT_ONCE)
  const [adding, setAdding] = useState(false)
  const [reading, setReading] = useState<Reference | null>(null)
  const load = useCallback(() => api.references().then((d) => { setData(d); setError('') }, (e) => setError(message(e))), [])
  useEffect(() => { document.title = 'My papers · DALIL'; void load() }, [load])
  useEffect(() => setMost(AT_ONCE), [find, project, only, pdf])
  const open = (id: string | null) => { location.hash = id ? `#/papers/${id}` : '#/papers' }
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key !== 'Escape') return; if (reading) setReading(null); else if (item) open(null) }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [reading, item])

  const rows = useMemo(() => {
    const words = find.trim().toLowerCase().split(/\s+/).filter(Boolean)
    // Inside one project, its own decision counts
    const seen = (p: Reference) => (project ? { ...p, in: p.in.filter((i) => i.project === project) } : p)
    const of = { title: (p: Reference) => p.title.toLowerCase(), author: (p: Reference) => (p.authors[0] ?? '\uffff').toLowerCase(), year: (p: Reference) => -(p.year ?? 0), journal: (p: Reference) => (p.journal || '\uffff').toLowerCase(), verdict: (p: Reference) => ORDER.indexOf(verdict(p)), pdf: (p: Reference) => (p.pdf ? 0 : 1) }[sort.by]
    return (data?.papers ?? []).map((all) => ({ all, p: seen(all) }))
      .filter(({ p }) => p.in.length && (!only || verdict(p) === only) && (!pdf || !!p.pdf === (pdf === 'with')))
      .filter(({ p }) => { const text = `${p.title} ${p.authors.join(' ')} ${p.year} ${p.journal} ${p.doi} ${p.pmid}`.toLowerCase(); return words.every((w) => text.includes(w)) })
      .map((r) => ({ ...r, key: of(r.p) }))
      .sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0) * (sort.down ? -1 : 1))
  }, [data, find, project, only, pdf, sort])
  const chosen = data?.papers.find((p) => p.id === item)
  const name = (id: string) => data?.projects.find((p) => p.id === id)?.title ?? ''

  return (
    <main className="library-page">
      <div className="row"><h1 className="grow">My papers</h1>{data && data.projects.length > 0 && <button className="primary" aria-expanded={adding} onClick={() => setAdding(!adding)}>Add PDFs</button>}</div>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">Collecting your papers…</p>}
      {adding && data && <AddMany projects={data.projects} onAdded={load} onClose={() => setAdding(false)} />}
      {data && !data.papers.length && <div className="blank"><h2>No papers yet</h2><p>Every paper you find or add in a project is listed here.</p><a className="button primary" href="#/">Start a project</a></div>}
      {data && data.papers.length > 0 && (
        <>
          <div className="map-bar">
            <input type="search" aria-label="Find a paper" placeholder="Title, author, journal, year or DOI" value={find} onChange={(e) => setFind(e.target.value)} />
            <select aria-label="Project" value={project} onChange={(e) => setProject(e.target.value)}><option value="">All projects</option>{data.projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}</select>
            <select aria-label="Decision" value={only} onChange={(e) => setOnly(e.target.value as typeof only)}><option value="">Any decision</option>{ORDER.map((v) => <option key={v} value={v}>{SAY[v]}</option>)}</select>
            <select aria-label="PDF" value={pdf} onChange={(e) => setPdf(e.target.value as typeof pdf)}><option value="">With or without PDF</option><option value="with">With a PDF</option><option value="without">Without a PDF</option></select>
            <span className="muted" role="status">{rows.length.toLocaleString()} {rows.length === 1 ? 'paper' : 'papers'}</span>
          </div>
          <div className="refs" data-open={!!chosen || undefined}>
            <div className="table" tabIndex={0} role="region" aria-label="Papers">
              <table>
                <thead><tr>{COLUMNS.map(([id, label]) => <th key={id} data-col={id} aria-sort={sort.by === id ? (sort.down ? 'descending' : 'ascending') : undefined}><button onClick={() => setSort({ by: id, down: sort.by === id && !sort.down })}>{label}<span aria-hidden="true">{sort.by === id ? (sort.down ? ' ↓' : ' ↑') : ''}</span></button></th>)}</tr></thead>
                <tbody>
                  {rows.slice(0, most).map(({ all, p }) => (
                    <tr key={p.id} aria-selected={p.id === item} onClick={() => open(p.id === item ? null : p.id)}>
                      <td data-col="title"><a href={`#/papers/${p.id}`} onClick={(e) => e.stopPropagation()}>{p.title}</a></td>
                      <td data-col="author">{people(p.authors)}</td><td data-col="year">{p.year}</td><td data-col="journal">{p.journal}</td>
                      <td data-col="verdict"><span className="verdict" data-verdict={verdict(p)}>{SAY[verdict(p)]}</span></td>
                      <td data-col="pdf">{p.pdf ? <button className="link" onClick={(e) => { e.stopPropagation(); setReading(all) }}>Read</button> : <span className="muted">None</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!rows.length && <p className="muted empty">No paper fits these choices.</p>}
              {rows.length > most && <button onClick={() => setMost(most + AT_ONCE)}>Show {Math.min(AT_ONCE, rows.length - most)} more</button>}
            </div>
            {chosen && <Details key={chosen.id} paper={chosen} name={name} onRead={() => setReading(chosen)} onClose={() => open(null)} onChanged={() => void load()} />}
          </div>
        </>
      )}
      {reading?.pdf && <Reader title={reading.title} url={api.pdfUrl(reading.pdf.project, reading.pdf.key)} back="Back to my papers" onClose={() => setReading(null)} />}
    </main>
  )
}

function Details({ paper: p, name, onRead, onClose, onChanged }: { paper: Reference; name: (id: string) => string; onRead: () => void; onClose: () => void; onChanged: () => void }) {
  const [texts, setTexts] = useState<StarText | null>(null)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)
  const studies = p.in.filter((i) => i.id)
  const [to, setTo] = useState((studies.find((i) => i.verdict !== 'exclude') ?? studies[0])?.project ?? '')
  const first = studies[0]
  const project = first?.project
  const study = first?.id
  useEffect(() => { if (project && study) api.star({ project, id: study }).then(setTexts, (e) => setError(message(e))) }, [project, study])
  const home = studies.find((i) => i.project === to)
  const own = studies.find((i) => i.project === p.pdf?.project)
  return (
    <section className="ref-card" aria-label={p.title}>
      <button className="link close" aria-label="Close" onClick={onClose}>×</button>
      <h2>{p.title}</h2>
      {p.authors.length > 0 && <p>{p.authors.join(', ')}</p>}
      <p className="muted">{[p.journal, p.year].filter(Boolean).join(', ')}</p>
      <div className="row">
        {p.pdf ? <><button className="primary" onClick={onRead}>Read the PDF</button>{own && <Upload icon keep label="Change the PDF" pid={own.project} studyId={own.id} onDone={onChanged} />}</>
          : home && <>
            {studies.length > 1 && <select aria-label="Project to keep the PDF in" value={to} onChange={(e) => setTo(e.target.value)}>{studies.map((i) => <option key={i.project} value={i.project}>{name(i.project)}</option>)}</select>}
            <Upload primary keep label="Add the PDF" pid={home.project} studyId={home.id} onDone={onChanged} />
          </>}
        <button onClick={() => void navigator.clipboard.writeText(cite(p)).then(() => setCopied(true), () => setError('The browser did not allow copying.'))}>{copied ? 'Copied' : 'Copy reference'}</button>
      </div>
      {(p.doi || p.pmid) && <dl>
        {p.doi && <div><dt>DOI</dt><dd><a href={`https://doi.org/${encodeURI(p.doi)}`} target="_blank" rel="noreferrer">{p.doi}</a></dd></div>}
        {p.pmid && <div><dt>PubMed</dt><dd><a href={`https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(p.pmid)}/`} target="_blank" rel="noreferrer">{p.pmid}</a></dd></div>}
      </dl>}
      <h3>Projects</h3>
      <ul>{p.in.map((i) => <li key={i.project + (i.id ?? i.key)}><a href={`#/p/${i.project}${i.id ? '' : `/extract/${i.key}`}`}>{name(i.project)}</a> <span className="verdict" data-verdict={i.verdict}>{SAY[i.verdict]}</span></li>)}</ul>
      {error && <p className="error" role="alert">{error}</p>}
      {study && <><h3>Abstract</h3>{!texts ? !error && <p className="muted">Loading…</p> : texts.abstract ? <p><Marked text={texts.abstract} words={texts.keywords} /></p> : <p className="muted">There is no abstract.</p>}</>}
    </section>
  )
}
