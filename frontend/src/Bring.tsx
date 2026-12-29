import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type Bringing, type BringChange, type BringColumn, type Preferences, type ZoteroCollection } from './api'
import { Composer } from './Composer'
import { FRAMEWORKS } from './frameworks'
import { Thinking } from './Thinking'
import { GEMINI, projectsChanged, recall, remember } from './store'

const STAGES: [string, string, string][] = [
  ['papers', 'I have papers from my own searches', 'You screen them here. Nothing is searched again.'],
  ['decisions', 'I have papers with decisions', 'You go on with the full texts or the data.'],
  ['final', 'I have the final papers and their data', 'You go on with the risk of bias and the analysis.'],
]
const MEANS: [string, string][] = [['include', 'Included'], ['exclude', 'Excluded'], ['not_retrieved', 'Full text not found'], ['open', 'Not decided yet']]
const COUNTS: [string, string][] = [['duplicates', 'Duplicates removed'], ['excluded_abstract', 'Excluded by title and abstract'], ['not_retrieved', 'Full texts not found'], ['excluded_fulltext', 'Excluded by full text']]
const some = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

/** PDFs wait here until their papers are in the project. They are never sent anywhere */
const waiting = new Map<string, File[]>()

/** Goes on with a review that was started outside DALIL. Everything can be said in the chat or set on the page. */
export function Bring({ id }: { id: string | null }) {
  const [data, setData] = useState<Bringing | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [pdfs, setPdfs] = useState<File[]>((id && waiting.get(id)) || [])
  const begun = useRef(false)
  useEffect(() => { document.title = 'Continue a review · DALIL' }, [])
  useEffect(() => {
    setError('')
    if (!id) {
      if (begun.current) return
      begun.current = true
      void api.startBring({}).then((r) => location.replace(`#/bring/${r.id}`), (e) => setError(message(e)))
      return
    }
    setPdfs(waiting.get(id) ?? [])
    void api.bring(id).then((d) => { if (d.made) location.replace(`#/p/${d.made.pid}/brought`); else setData(d) }, (e) => setError(message(e)))
  }, [id])

  const run = useCallback(async (what: string, call: () => Promise<Bringing>) => {
    setBusy(what)
    setError('')
    try {
      setData(await call())
      return true
    } catch (e) {
      setError(message(e))
      return false
    } finally {
      setBusy('')
    }
  }, [])
  const change = (...changes: BringChange[]) => run('Saving', () => api.changeBring(id!, changes))

  const take = async (files: File[]) => {
    const own = files.filter((f) => /\.pdf$/i.test(f.name))
    if (own.length) {
      const all = [...pdfs, ...own.filter((f) => !pdfs.some((p) => p.name === f.name && p.size === f.size))]
      waiting.set(id!, all)
      setPdfs(all)
    }
    const wrong: string[] = []
    for (const file of files.filter((f) => !own.includes(f))) {
      setBusy(`Reading ${file.name}`)
      try {
        setData(await api.bringFile(id!, file))
      } catch (e) {
        wrong.push(`${file.name}: ${message(e)}`)
      }
    }
    setBusy('')
    setError(wrong.join(' '))
  }

  const finish = async (name: string) => {
    setBusy('Bringing it in')
    setError('')
    try {
      const { pid } = await api.confirmBring(id!, name)
      projectsChanged()
      let left = 0
      for (const [n, file] of pdfs.entries()) {
        setBusy(`Adding PDF ${n + 1} of ${pdfs.length}`)
        try {
          const found = await api.matchPdf(pid, file)
          if (found.status === 'match' && found.study_id) await api.upload(pid, file, found.study_id)
          else if (found.status !== 'stored' && found.status !== 'has_pdf') left++
        } catch {
          left++
        }
      }
      waiting.delete(id!)
      if (left) sessionStorage.setItem(`pdfs-left-${pid}`, String(left))
      location.hash = `#/p/${pid}/brought`
    } catch (e) {
      setError(message(e))
      setBusy('')
    }
  }

  if (!data) return <main className="page">{error ? <><p className="error" role="alert">{error}</p><p><a className="button" href="#/bring">Start a new import</a></p></> : <p className="muted">Loading…</p>}</main>
  const s = data.summary
  return (
    <div className="columns bring">
      <main>
        <div className="setup wide" aria-busy={!!busy}>
          <div className="intro">
            <h1>{data.project ? `Bring work into “${data.project.title}”` : 'Continue a review you already started'}</h1>
            <p className="muted">Add everything you have. DALIL sorts it, and nothing is saved before you agree.</p>
          </div>
          <Files data={data} pdfs={pdfs} busy={busy} onTake={(f) => void take(f)} onChange={change} onZotero={(c) => run('Asking Zotero', () => api.bringZotero(id!, c))} onDropPdfs={() => { waiting.delete(id!); setPdfs([]) }} />
          {error && <p className="error" role="alert">{error}</p>}
          {data.files.length > 0 && (
            <section className="sheet">
              <h2>How far did you get?</h2>
              <div role="radiogroup" aria-label="How far did you get?" className="far">
                {STAGES.map(([value, title, why]) => (
                  <label key={value} className="option row nowrap"><input type="radio" name="stage" checked={data.stage === value} onChange={() => void change({ do: 'stage', value })} /><span><b>{title}</b><small className="muted">{why}</small></span></label>
                ))}
              </div>
            </section>
          )}
          <Issues data={data} onChange={change} onLookUp={() => run('Looking them up', () => api.lookUpBring(id!))} busy={!!busy} />
          {data.stage !== 'papers' && data.words.length > 0 && (
            <section className="sheet">
              <h2>Your words for decisions</h2>
              <ul className="lines">{data.words.map((w) => (
                <li key={w.word}><span className="grow">“{w.word}”<small className="muted">{some(w.papers, 'paper')}</small></span>
                  <select aria-label={`What ${w.word} means`} value={w.means ?? ''} onChange={(e) => void change({ do: 'word', name: w.word, value: e.target.value })}>{!w.means && <option value="">Choose</option>}{MEANS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></li>
              ))}</ul>
            </section>
          )}
          {data.stage !== 'papers' && data.arms.length > 0 && (
            <section className="sheet">
              <h2>Your two groups</h2>
              <ul className="lines">{data.arms.map((a) => (
                <li key={a.word}><span className="grow">“{a.word}”</span><select aria-label={`Which group ${a.word} is`} value={a.side} onChange={(e) => void change({ do: 'arm', name: a.word, value: e.target.value })}><option value="treat">Treatment</option><option value="control">Control</option></select></li>
              ))}</ul>
            </section>
          )}
          {!data.project && <Design key={JSON.stringify(data.design)} data={data} onChange={change} />}
          {data.files.length > 0 && <Before searches={data.searches} counts={data.counts} onSave={(searches, counts) => change(
            ...data.searches.filter((x) => !searches.some((y) => y.source.toLowerCase() === x.source.toLowerCase())).map((x) => ({ do: 'search', name: x.source, value: 'remove' })),
            ...searches.map((x) => ({ do: 'search', name: x.source, date: x.date, text: x.query, count: x.found })), ...COUNTS.map(([name]) => ({ do: 'count', name, count: counts[name] ?? null })),
          )} />}
          {data.files.length > 0 && <Finish data={data} pdfs={pdfs.length} busy={busy} onFinish={finish} sentence={
            data.stage === 'papers' ? `${some(s.papers, 'paper')} to screen` : [
              s.included && `${s.included.toLocaleString()} included`, s.excluded_fulltext && `${s.excluded_fulltext.toLocaleString()} excluded by full text`, s.excluded_abstract && `${s.excluded_abstract.toLocaleString()} excluded by title and abstract`,
              s.not_retrieved && `${s.not_retrieved.toLocaleString()} not found`, s.to_read && `${s.to_read.toLocaleString()} to read`, s.open && `${s.open.toLocaleString()} to screen`, s.values && some(s.values, 'value'),
            ].filter(Boolean).join(', ')
          } />}
        </div>
      </main>
      <aside aria-label="Ask DALIL"><Talk id={id!} data={data} setData={setData} busy={!!busy} onFinish={finish} /></aside>
    </div>
  )
}

type Change = (...changes: BringChange[]) => Promise<boolean>

function Files({ data, pdfs, busy, onTake, onChange, onZotero, onDropPdfs }: { data: Bringing; pdfs: File[]; busy: string; onTake: (f: File[]) => void; onChange: Change; onZotero: (c: ZoteroCollection) => Promise<boolean>; onDropPdfs: () => void }) {
  const [over, setOver] = useState(false)
  const [list, setList] = useState<ZoteroCollection[] | null>(null)
  const [error, setError] = useState('')
  return (
    <section className="sheet">
      <h2>Your files</h2>
      <label className="drop" data-over={over || undefined} onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); if (!busy) onTake([...e.dataTransfer.files]) }}>
        <strong>{busy || 'Drop your files here, or click to choose'}</strong>
        <span className="muted">Excel, CSV, RIS, EndNote (XML), BibTeX, your protocol in Word, and PDFs</span>
        <input type="file" multiple disabled={!!busy} accept=".xlsx,.xlsm,.csv,.tsv,.ris,.txt,.nbib,.bib,.xml,.enw,.docx,.md,.pdf" onChange={(e) => { const f = [...(e.target.files ?? [])]; e.target.value = ''; if (f.length) onTake(f) }} />
      </label>
      <div className="row">
        {list ? (
          <select aria-label="Zotero collection" value="" onChange={(e) => { const c = list.find((x) => `${x.library}/${x.key}` === e.target.value); if (c) void onZotero(c).then((ok) => { if (ok) setList(null) }) }}>
            <option value="">Choose a collection</option>{list.map((c) => <option key={`${c.library}/${c.key}`} value={`${c.library}/${c.key}`}>{c.path}</option>)}
          </select>
        ) : <button type="button" disabled={!!busy} onClick={() => void api.zotero().then((r) => { setList(r.collections); setError('') }, (e) => setError(message(e)))}>From Zotero on this computer</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {(data.files.length > 0 || data.design.file || pdfs.length > 0) && (
        <ul className="lines">
          {data.files.map((f) => <File key={f.id} file={f} data={data} onChange={onChange} />)}
          {data.design.file && <li><span className="grow">{data.design.file}<small className="muted">Your design. Look at it below.</small></span></li>}
          {pdfs.length > 0 && <li><span className="grow">{some(pdfs.length, 'PDF')}<small className="muted">Matched to their papers after you bring everything in</small></span><button type="button" className="quiet" onClick={onDropPdfs}>Leave out</button></li>}
        </ul>
      )}
    </section>
  )
}

function File({ file: f, data, onChange }: { file: Bringing['files'][number]; data: Bringing; onChange: Change }) {
  const [query, setQuery] = useState(f.query)
  const unsure = f.sheets.some((s) => s.used && s.columns.some((c) => c.unsure))
  return (
    <li className="file">
      <div className="row nowrap"><span className="grow">{f.name}<small className="muted">{some(f.sheets.reduce((n, s) => n + (s.used ? s.rows : 0), 0), 'row')}{f.sheets.length > 1 ? ` in ${some(f.sheets.filter((s) => s.used).length, 'sheet')}` : ''}</small></span><button type="button" className="quiet" onClick={() => void onChange({ do: 'remove', file: f.id })}>Leave out</button></div>
      <details open={!f.references && unsure}>
        <summary>{f.references ? 'What is in this file' : `What the columns mean${unsure ? '. Please check' : ''}`}</summary>
        <div className="about-file">
          <div className="pair">
            <label>This file holds<select value={f.search ? 'search' : 'data'} onChange={(e) => void onChange({ do: 'file', file: f.id, search: e.target.value === 'search' })}><option value="search">Results of a search</option><option value="data">Papers I chose, or their data</option></select></label>
            {f.search ? <label>Database<select value={f.source} onChange={(e) => void onChange({ do: 'file', file: f.id, source: e.target.value })}>{Object.entries(data.sources).map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>
              : <label>Every paper in it was<select value={f.every} onChange={(e) => void onChange({ do: 'file', file: f.id, every: e.target.value })}><option value="">Not the same for all</option><option value="include">Included</option><option value="exclude">Excluded</option></select></label>}
          </div>
          {f.search && <div className="pair">
            <label>Date of the search<input type="date" value={f.date} onChange={(e) => { if (!e.target.value || e.target.value > '1950') void onChange({ do: 'file', file: f.id, date: e.target.value }) }} /></label>
            <label>Search words<input value={query} placeholder="For your methods section" onChange={(e) => setQuery(e.target.value)} onBlur={() => { if (query !== f.query) void onChange({ do: 'file', file: f.id, query }) }} /></label>
          </div>}
          {!f.references && f.sheets.map((s, n) => (
            <div key={n}>
              {f.sheets.length > 1 && <label className="row confirm"><input type="checkbox" checked={s.used} onChange={(e) => void onChange({ do: 'sheet', file: f.id, sheet: n, value: e.target.checked })} />Sheet “{s.name}”, {some(s.rows, 'row')}</label>}
              {s.used && <table className="means"><thead><tr><th>In your file</th><th>First value</th><th>In DALIL</th></tr></thead><tbody>
                {s.columns.map((c, i) => <Column key={`${i}${JSON.stringify(c)}`} column={c} data={data} onRole={(role) => void onChange({ do: 'column', file: f.id, sheet: n, column: i, ...role })} />)}
              </tbody></table>}
            </div>
          ))}
        </div>
      </details>
    </li>
  )
}

function Column({ column: c, data, onRole }: { column: BringColumn; data: Bringing; onRole: (role: BringChange) => void }) {
  const [outcome, setOutcome] = useState(c.outcome ?? '')
  const value = c.role === 'result' ? `result|${c.what}|${c.side}` : c.role
  const sided = Object.entries(data.whats).filter(([w]) => !['hr', 'low', 'high', 'r', 'tp', 'fp', 'fn', 'tn', 'hr_ci'].includes(w))
  const pick = (v: string) => {
    const [role, what, side] = v.split('|')
    onRole(role === 'result' ? { role, what, side, outcome } : { role })
  }
  return (
    <tr data-unsure={c.unsure || undefined}>
      <td>{c.name}</td><td className="muted">{c.example}</td>
      <td>
        <select aria-label={`What ${c.name} is`} value={value} onChange={(e) => pick(e.target.value)}>
          <option value="variable">{c.unsure ? 'Something else to keep. Is that right?' : 'Something else to keep'}</option><option value="skip">Leave it out</option>
          <optgroup label="About the paper">{Object.entries(data.roles).map(([v, t]) => <option key={v} value={v}>{t}</option>)}</optgroup>
          <optgroup label="Treatment group">{sided.map(([w, t]) => <option key={w} value={`result|${w}|treat`}>{t}, treatment</option>)}</optgroup>
          <optgroup label="Control group">{sided.map(([w, t]) => <option key={w} value={`result|${w}|control`}>{t}, control</option>)}</optgroup>
          <optgroup label="One group, or both together">{Object.entries(data.whats).map(([w, t]) => <option key={w} value={`result|${w}|`}>{t}</option>)}</optgroup>
        </select>
        {c.role === 'result' && <input aria-label={`Outcome of ${c.name}`} value={outcome} placeholder={c.what === 'total' ? 'For every outcome' : data.outcomes[0]?.name || 'Name of the outcome'} onChange={(e) => setOutcome(e.target.value)} onBlur={() => { if (outcome !== c.outcome) onRole({ role: 'result', what: c.what, side: c.side, outcome }) }} />}
      </td>
    </tr>
  )
}

function Issues({ data, onChange, onLookUp, busy }: { data: Bringing; onChange: Change; onLookUp: () => void; busy: boolean }) {
  if (!data.issues.length) return null
  const must = data.issues.some((i) => i.sure)
  return (
    <section className="sheet" id="look-first" data-ask={must || undefined}>
      <h2>{must ? 'Look at these first' : 'Good to know'}</h2>
      <ul className="lines">
        {data.issues.map((i, n) => (
          <li key={n} className="issue"><span className="bead" data-state={i.sure ? 'check' : i.done ? 'verified' : undefined} />
            <div className="grow"><b>{i.text}</b><p className="muted">{i.why}</p>
              {i.options && <div className="row">{i.options.map((o) => <button key={o.row} type="button" disabled={busy} onClick={() => void onChange({ do: 'pick', paper: i.paper, value: o.row })}>{o.text}</button>)}</div>}
              {i.kind === 'wrong' && <label className="confirm"><input type="checkbox" checked={!!i.done} onChange={(e) => void onChange({ do: 'checked', name: i.id, value: e.target.checked })} />I checked it in the paper, and it is right</label>}
              {i.kind === 'rest' && <div className="row"><button type="button" aria-pressed={data.rest === 'open'} onClick={() => void onChange({ do: 'rest', value: 'open' })}>Screen them here</button><button type="button" onClick={() => void onChange({ do: 'rest', value: 'exclude' })}>They were excluded</button></div>}
              {i.lookup && <button type="button" disabled={busy} onClick={onLookUp}>Look them up</button>}
            </div></li>
        ))}
      </ul>
      {data.more > 0 && <p className="muted">And {data.more} more.</p>}
      {data.rest === 'exclude' && <p className="muted">Papers without a decision count as excluded by title and abstract. <button type="button" className="link" onClick={() => void onChange({ do: 'rest', value: 'open' })}>Screen them here instead</button></p>}
    </section>
  )
}

function Design({ data, onChange }: { data: Bringing; onChange: Change }) {
  const d = data.design
  const [now, setNow] = useState<Record<string, string>>({ title: d.title, question: d.question, inclusion: d.inclusion.join('\n'), exclusion: d.exclusion.join('\n'), start_year: String(d.start_year ?? ''), end_year: String(d.end_year ?? ''), ...Object.fromEntries(d.elements.map((e) => [e.field, e.value])) })
  const was = useRef(now)
  const input = (name: string, label: string, rows = 0) => {
    const props = { value: now[name] ?? '', onChange: (e: { target: { value: string } }) => setNow({ ...now, [name]: e.target.value }), onBlur: () => { if (now[name] !== was.current[name]) void onChange({ do: 'design', name, value: now[name] }) } }
    return <label key={name}>{label}{rows ? <textarea rows={rows} {...props} /> : <input {...props} />}</label>
  }
  const empty = !d.title && !d.question && !d.elements.some((e) => e.value)
  return (
    <section className="sheet">
      <h2>Your design{empty && <small>Not given yet</small>}</h2>
      <p className="muted">Add your protocol as a Word file, write it in the chat, or fill it in here. You can also do this later.</p>
      <details open={!empty}>
        <summary>{empty ? 'Fill it in' : 'What DALIL understood'}</summary>
        <div className="about-file">
          {input('title', 'Title')}{input('question', 'Question', 2)}
          <label>Kind of question<select value={d.framework} onChange={(e) => void onChange({ do: 'design', name: 'framework', value: e.target.value })}>{FRAMEWORKS.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
          {d.elements.map((e) => input(e.field, e.label))}
          {input('inclusion', 'Include a paper if, one rule on each line', 3)}{input('exclusion', 'Exclude a paper if, one rule on each line', 3)}
          <div className="pair">{input('start_year', 'From year')}{input('end_year', 'To year')}</div>
        </div>
      </details>
    </section>
  )
}

export interface Searched { source: string; date: string; query: string; found: number | null }

/** The part of PRISMA that happened before the review came to DALIL. */
export function Before({ searches, counts, onSave, open }: { searches: Searched[]; counts: Record<string, number>; onSave: (s: Searched[], c: Record<string, number | null>) => Promise<unknown>; open?: boolean }) {
  const blank = { source: '', date: '', query: '', found: null }
  const start = JSON.stringify([searches, counts])
  const [rows, setRows] = useState<Searched[]>(searches.length ? searches : [blank])
  const [numbers, setNumbers] = useState<Record<string, number | null>>(counts)
  const [busy, setBusy] = useState(false)
  useEffect(() => { setRows(searches.length ? searches : [blank]); setNumbers(counts) }, [start])
  const set = (n: number, next: Partial<Searched>) => setRows(rows.map((r, i) => (i === n ? { ...r, ...next } : r)))
  const number = (v: string) => (v.trim() && Number.isFinite(Number(v)) ? Math.max(0, Math.round(Number(v))) : null)
  const changed = JSON.stringify([rows.filter((r) => r.source.trim()), COUNTS.map(([k]) => numbers[k] ?? null)]) !== JSON.stringify([searches, COUNTS.map(([k]) => counts[k] ?? null)])
  return (
    <section className="sheet">
      <h2>What you did before, for PRISMA</h2>
      <p className="muted">Only if you know it. Write the numbers of the whole review. DALIL never guesses them.</p>
      <details open={open || searches.length > 0 || Object.keys(counts).length > 0}>
        <summary>Searches and numbers</summary>
        <form className="about-file" onSubmit={(e) => { e.preventDefault(); setBusy(true); void onSave(rows.filter((r) => r.source.trim()), numbers).finally(() => setBusy(false)) }}>
          {rows.map((r, n) => (
            <div className="before-row" key={n}>
              <label>Database<input value={r.source} list="databases" onChange={(e) => set(n, { source: e.target.value })} /></label>
              <label>Date<input type="date" value={r.date} onChange={(e) => set(n, { date: e.target.value })} /></label>
              <label>Papers found<input inputMode="numeric" value={r.found ?? ''} onChange={(e) => set(n, { found: number(e.target.value) })} /></label>
            </div>
          ))}
          <datalist id="databases">{['PubMed', 'Embase', 'Scopus', 'Web of Science', 'Cochrane Library', 'CINAHL', 'PsycINFO', 'Europe PMC', 'ClinicalTrials.gov'].map((x) => <option key={x} value={x} />)}</datalist>
          <div><button type="button" onClick={() => setRows([...rows, blank])}>Add a database</button></div>
          <div className="pair">{COUNTS.map(([k, label]) => <label key={k}>{label}<input inputMode="numeric" value={numbers[k] ?? ''} onChange={(e) => setNumbers({ ...numbers, [k]: number(e.target.value) })} /></label>)}</div>
          <div><button disabled={busy || !changed}>{busy ? 'Saving…' : 'Save these numbers'}</button></div>
        </form>
      </details>
    </section>
  )
}

function Finish({ data, pdfs, sentence, busy, onFinish }: { data: Bringing; pdfs: number; sentence: string; busy: string; onFinish: (name: string) => Promise<void> }) {
  const [name, setName] = useState(data.name)
  useEffect(() => { if (data.name) setName(data.name) }, [data.name])
  const must = data.issues.filter((i) => i.sure).length
  return (
    <form className="save-bar" onSubmit={(e) => { e.preventDefault(); void onFinish(name.trim()) }}>
      <p><b>{some(data.summary.papers, 'paper')}</b>{sentence && data.stage !== 'papers' ? `: ${sentence}` : ' to screen'}{pdfs ? `, and ${some(pdfs, 'PDF')}` : ''}</p>
      {data.need_name && <label>Your name, recorded with every decision<input value={name} autoComplete="name" onChange={(e) => setName(e.target.value)} /></label>}
      <div className="row"><button className="primary" disabled={!!busy || !data.ready || (data.need_name && !name.trim())}>{busy || 'Bring it in'}</button>
        <span className="muted">{must ? <button type="button" className="link" onClick={() => document.getElementById('look-first')?.scrollIntoView({ block: 'start', behavior: 'smooth' })}>First settle {some(must, 'point')}</button> : data.project ? 'It is added to this project. What you decided in DALIL stays.' : 'It becomes a new project. You can undo it.'}</span></div>
    </form>
  )
}

function Talk({ id, data, setData, busy, onFinish }: { id: string; data: Bringing; setData: (d: Bringing) => void; busy: boolean; onFinish: (name: string) => Promise<void> }) {
  const [text, setText] = useState('')
  const [sent, setSent] = useState('')
  const [error, setError] = useState('')
  const [ai, setAi] = useState<Preferences['ai'] | null>(null)
  const [agreed, setAgreed] = useState(recall(GEMINI) === '1')
  const box = useRef<HTMLTextAreaElement>(null)
  const list = useRef<HTMLUListElement>(null)
  useEffect(() => void api.preferences().then((p) => setAi(p.ai), () => {}), [])
  useEffect(() => { if (list.current) list.current.scrollTop = list.current.scrollHeight }, [data.messages.length, sent])
  const ask = !!ai?.ready && !ai.local && !agreed
  const send = async () => {
    const said = text.trim()
    setText('')
    setSent(said)
    setError('')
    try {
      setData(await api.sayBring(id, said, agreed))
    } catch (e) {
      setText(said)
      setError(message(e))
    }
    setSent('')
  }
  const last = data.messages.length - 1
  return (
    <section className="assistant" aria-label="Ask DALIL">
      <div className="assistant-head"><h2 className="grow">Ask DALIL</h2></div>
      <ul className="talk" ref={list} aria-live="polite">
        {!data.messages.length && <li className="assistant-reply"><p>Write everything here if you like. Paste your table, tell me your design, your searches and your decisions, for example:</p>
          <ul className="changes said"><li>Smith 2019: excluded, wrong population</li><li>I searched PubMed on 2024-05-03 and found 320 results</li><li>“FU” is the follow-up in months</li><li>Bring it in</li></ul></li>}
        {data.messages.map((m, n) => (
          <li key={n} className={m.role === 'user' ? 'user' : 'assistant-reply'}><p>{m.text}</p>
            {!!m.changes?.length && <ul className="changes">{m.changes.map((c) => <li key={c}>{c}</li>)}</ul>}
            {m.finish && n === last && data.ready && <button className="primary" disabled={busy || (data.need_name && !data.name)} onClick={() => void onFinish(data.name)}>Bring it in</button>}
            {m.finish && n === last && data.need_name && !data.name && <p className="muted">First tell me your name, for example “I am Kim Lee”.</p>}
          </li>
        ))}
        {sent && <><li className="user"><p>{sent.length > 600 ? `${sent.slice(0, 600)}…` : sent}</p></li><li><Thinking /></li></>}
      </ul>
      {error && <p className="error" role="alert">{error}</p>}
      {ask && <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => { setAgreed(e.target.checked); remember(GEMINI, e.target.checked ? '1' : '0') }} />Send what I write here, the names of my columns, their first values and the names of papers with a problem to Google Gemini</label>}
      <Composer box={box} text={text} onText={setText} onSend={() => void send()} disabled={!!sent || busy} label="Your message" placeholder="Write, or paste a table" />
    </section>
  )
}
