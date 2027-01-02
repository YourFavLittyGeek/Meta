import { useEffect, useRef, useState } from 'react'
import { api, message, type CheckedReference, type TypedReference } from './api'

const AT_ONCE = 6
const KEEP = 'reference-check'
const STATE = {
  none: { name: 'Not found', about: 'No service knows it. Look for it yourself before you cite it.' },
  near: { name: 'Unsure', about: 'Something similar exists, but it is not the same.' },
  differs: { name: 'Something is wrong', about: 'The paper is real, but a detail is not right.' },
  failed: { name: 'Not checked', about: 'A service did not answer. Check these again.' },
  ok: { name: 'Real', about: 'The paper exists and the details fit.' },
} as const
type State = keyof typeof STATE
const ORDER = Object.keys(STATE) as State[]
interface Saved { text: string; entries: TypedReference[]; results: CheckedReference[]; left: number }

const load = (): Saved => {
  try {
    const was = JSON.parse(localStorage.getItem(KEEP) ?? '') as Saved
    if (Array.isArray(was.entries) && Array.isArray(was.results)) return was
  } catch { /* nothing was kept */ }
  return { text: '', entries: [], results: [], left: 0 }
}

/** A cell of a table for Excel, which must not read it as a formula */
const cell = (v: unknown) => `"${String(v ?? '').replace(/^(?=[=+\-@\t])/, "'").replaceAll('"', '""')}"`

export function CheckReferences() {
  const [now, setNow] = useState(load)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [only, setOnly] = useState<State | 'retracted' | ''>('')
  const [kept, setKept] = useState('')
  const going = useRef(0)
  useEffect(() => { document.title = 'Check references · Murph'; return () => { going.current++ } }, [])
  useEffect(() => { try { localStorage.setItem(KEEP, JSON.stringify(now)) } catch { /* too large or blocked: it lasts until the page is closed */ } }, [now])

  const run = async (entries: TypedReference[], done: CheckedReference[], rest: Partial<Saved> = {}) => {
    const mine = ++going.current
    setBusy(true)
    setError('')
    setKept('')
    let results = done
    setNow((n) => ({ ...n, ...rest, entries, results }))
    try {
      while (results.length < entries.length) {
        const next = await api.checkReferences(entries.slice(results.length, results.length + AT_ONCE))
        if (mine !== going.current) return
        results = [...results, ...next.results]
        setNow((n) => ({ ...n, results }))
      }
    } catch (e) {
      if (mine === going.current) setError(message(e))
    }
    if (mine === going.current) setBusy(false)
  }
  const start = async (read: Promise<{ entries: TypedReference[]; left: number }>) => {
    setBusy(true)
    setError('')
    setOnly('')
    try {
      const { entries, left } = await read
      await run(entries, [], { left })
    } catch (e) {
      setError(message(e))
      setBusy(false)
    }
  }
  const again = async () => { // only those that a service did not answer for
    const wait = now.results.flatMap((r, i) => (r.state === 'failed' ? [i] : []))
    const mine = ++going.current
    setBusy(true)
    setError('')
    try {
      for (let at = 0; at < wait.length; at += AT_ONCE) {
        const some = wait.slice(at, at + AT_ONCE)
        const { results } = await api.checkReferences(some.map((i) => now.entries[i]))
        if (mine !== going.current) return
        setNow((n) => ({ ...n, results: n.results.map((r, i) => (some.includes(i) ? results[some.indexOf(i)] : r)) }))
      }
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const stop = () => { going.current++; setBusy(false) }

  const { entries, results } = now
  const count = (s: State) => results.filter((r) => r.state === s).length
  const retracted = results.filter((r) => r.paper?.retracted && r.state !== 'near').length
  const good = results.flatMap((r) => (r.paper && (r.state === 'ok' || r.state === 'differs') ? [r.paper] : []))
  const rows = results.map((r, i) => ({ r, i })).filter(({ r }) => !only || (only === 'retracted' ? r.paper?.retracted && r.state !== 'near' : r.state === only))
  const save = async () => {
    try {
      const { library } = await api.keepReferences(`Checked references ${new Date().toLocaleDateString()}`, good)
      setKept(library)
    } catch (e) {
      setError(message(e))
    }
  }
  const table = () => {
    const lines = [['Number', 'Result', 'Retracted', 'Your reference', 'What is wrong', 'Found title', 'Authors', 'Year', 'Journal', 'DOI', 'PubMed number'],
      ...results.map((r, i) => [i + 1, STATE[r.state].name, r.paper?.retracted ? 'Yes' : '', entries[i].text, [...r.notes, ...r.differs.map((d) => `${d.what}: you have ${d.here}, found ${d.there}`)].join(' '), r.paper?.title, r.paper?.authors.join('; '), r.paper?.year, r.paper?.journal, r.paper?.doi, r.paper?.pmid])]
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob(['\ufeff', lines.map((l) => l.map(cell).join(',')).join('\r\n')], { type: 'text/csv' }))
    link.download = 'checked-references.csv'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  }

  return (
    <main className="page wide check-refs">
      <h1>Check references</h1>
      <p className="muted">Finds out which references are real. Useful for a list that an AI wrote, or before you send in your own paper.</p>
      <section className="sheet">
        <textarea aria-label="Your references" rows={entries.length ? 4 : 9} value={now.text} disabled={busy} placeholder={'Paste your reference list here, one on each line or with numbers.\n\nA list of DOIs, BibTeX and RIS work too.'} onChange={(e) => setNow({ ...now, text: e.target.value })} />
        <div className="row">
          <button className="primary" disabled={busy || !now.text.trim()} onClick={() => void start(api.readReferences(now.text))}>{busy ? 'Checking…' : 'Check them'}</button>
          <label className={`button${busy ? ' off' : ''}`}>Choose a file<input type="file" hidden disabled={busy} accept=".ris,.txt,.nbib,.bib,.xml,.enw,.csv,.xlsx,.xls" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void start(api.readReferenceFile(f)) }} /></label>
          {entries.length > 0 && !busy && <button className="link" onClick={() => { setNow({ text: '', entries: [], results: [], left: 0 }); setOnly(''); setKept(''); setError('') }}>Clear</button>}
        </div>
        <p className="muted">Each reference is sent to Crossref, DataCite, doi.org, Europe PMC and OpenAlex, which are free lists of papers. Nothing else is sent, and no AI is used.</p>
        {error && <p className="error" role="alert">{error}</p>}
      </section>
      {entries.length > 0 && <>
        {results.length < entries.length && (
          <div className="row nowrap"><progress max={entries.length} value={results.length} aria-label="References checked" /><span className="muted" role="status">{results.length} of {entries.length}</span>
            {busy ? <button onClick={stop}>Stop</button> : <button onClick={() => void run(entries, results)}>Go on</button>}</div>
        )}
        {now.left > 0 && <p className="warn">Only the first {entries.length} are checked. Put the other {now.left} in a second list.</p>}
        {results.length > 0 && <>
          <div className="row outcome" role="group" aria-label="Show only">
            <button aria-pressed={!only} onClick={() => setOnly('')}>All {results.length}</button>
            {ORDER.filter((s) => count(s)).map((s) => <button key={s} aria-pressed={only === s} title={STATE[s].about} onClick={() => setOnly(only === s ? '' : s)}><i className="bead" data-state={s === 'ok' ? 'verified' : s === 'none' ? 'problem' : 'check'} />{STATE[s].name} {count(s)}</button>)}
            {retracted > 0 && <button aria-pressed={only === 'retracted'} onClick={() => setOnly(only === 'retracted' ? '' : 'retracted')}><i className="bead" data-state="problem" />Retracted {retracted}</button>}
          </div>
          {only && only !== 'retracted' && <p className="muted">{STATE[only].about}</p>}
          {count('none') > 0 && (!only || only === 'none') && <p className="warn">“Not found” does not prove that a reference was made up. Books, reports, websites and old or local papers are often in none of these lists.</p>}
          <ol className="checked">
            {rows.map(({ r, i }) => (
              <li key={i} className="sheet" data-state={r.state}>
                <p className="state"><i className="bead" data-state={r.state === 'none' || (r.paper?.retracted && r.state !== 'near') ? 'problem' : r.state === 'ok' ? 'verified' : 'check'} /><strong>{STATE[r.state].name}{r.paper?.retracted && r.state !== 'near' && ', but retracted'}</strong><small>{i + 1}</small></p>
                <p>{entries[i].text}</p>
                {r.paper?.retracted && r.state !== 'near' && <p className="error"><strong>Retracted.</strong> The journal took this paper back. Do not use its results.</p>}
                {r.notes.map((n) => <p className="warn" key={n}>{n}</p>)}
                {r.state !== 'near' && r.differs.map((d) => <p className="warn" key={d.what}>{d.what}: you have “{d.here}”, the paper has “{d.there}”.</p>)}
                {r.failed.length > 0 && <p className="muted">No answer from {r.failed.join(', ')}.</p>}
                {r.paper && r.state !== 'ok' && <p className="found"><span className="muted">{r.state === 'near' ? 'Most similar: ' : 'Correct: '}</span>{r.paper.authors.slice(0, 3).join(', ')}{r.paper.authors.length > 3 && ' et al.'}{r.paper.authors.length > 0 && '. '}{r.paper.title.replace(/\.$/, '')}. {[r.paper.journal, r.paper.year].filter(Boolean).join('. ')}</p>}
                {(r.paper?.doi || r.paper?.pmid) && <p><a href={r.paper.doi ? `https://doi.org/${r.paper.doi}` : `https://pubmed.ncbi.nlm.nih.gov/${r.paper.pmid}/`} target="_blank" rel="noreferrer">{r.state === 'near' ? 'Open the similar paper' : 'Open the paper'}</a></p>}
                {!r.paper && r.state === 'none' && <p><a href={`https://scholar.google.com/scholar?${new URLSearchParams({ q: (entries[i].title || entries[i].text).slice(0, 250) })}`} target="_blank" rel="noreferrer">Look on Google Scholar</a></p>}
              </li>
            ))}
          </ol>
          {!busy && <div className="row">
            {count('failed') > 0 && <button className="primary" onClick={() => void again()}>Check those again</button>}
            {good.length > 0 && !kept && <button onClick={() => void save()}>Save the {good.length} real {good.length === 1 ? 'paper' : 'papers'} in My papers, with correct details</button>}
            <button onClick={table}>Save the result for Excel</button>
          </div>}
          {kept && <p role="status">Saved as a library of its own. <a href="#/papers">Open My papers</a>, where you can export it for Zotero, EndNote or Word.</p>}
        </>}
      </>}
    </main>
  )
}
