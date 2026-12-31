import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type Bringing, type BringChange, type BringColumn, type Preferences, type ZoteroCollection } from './api'
import { fresh, giveFiles, isPdf, savePdfs, waiting } from './attach'
import { Composer } from './Composer'
import { FRAMEWORKS } from './frameworks'
import { Murph } from './Murph'
import { Thinking } from './Thinking'
import { projectsChanged, recall, remember } from './store'

const STAGES: [string, string, string][] = [
  ['papers', 'I have papers from my own searches', 'You screen them here. Nothing is searched again.'],
  ['decisions', 'I have papers with decisions', 'You go on with the full texts or the data.'],
  ['final', 'I have the final papers and their data', 'You go on with the risk of bias and the analysis.'],
]
const MEANS: [string, string][] = [['include', 'Included'], ['exclude', 'Excluded'], ['not_retrieved', 'Full text not found'], ['open', 'Not decided yet']]
const COUNTS: [string, string][] = [['duplicates', 'Duplicates removed'], ['excluded_abstract', 'Excluded by title and abstract'], ['not_retrieved', 'Full texts not found'], ['excluded_fulltext', 'Excluded by full text']]
/** Agreed for more than the home page asks: column names and first values too */
export const IMPORT_AI = 'import-gemini'
const some = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

/** Goes on with a review that was started outside Murph, as a conversation. Files, words and clicks all lead to the same import. */
export function Bring({ id }: { id: string | null }) {
  const [data, setData] = useState<Bringing | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [thinking, setThinking] = useState(false)
  const [text, setText] = useState('')
  const [sent, setSent] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [ai, setAi] = useState<Preferences['ai'] | null>(null)
  const [agreed, setAgreed] = useState(recall(IMPORT_AI) === '1')
  const [look, setLook] = useState(false) // files the AI has not seen yet
  const begun = useRef(false)
  const box = useRef<HTMLTextAreaElement>(null)
  const page = useRef<HTMLElement>(null)
  useEffect(() => { document.title = 'Continue a review · Murph'; void api.preferences().then((p) => setAi(p.ai), () => {}) }, [])
  useEffect(() => {
    setError('')
    if (!id) {
      if (begun.current) return
      begun.current = true
      void api.startBring({}).then((r) => location.replace(`#/bring/${r.id}`), (e) => setError(message(e)))
      return
    }
    if (fresh.has(id)) { setError(fresh.get(id)!); fresh.delete(id); setLook(true) }
    void api.bring(id).then((d) => { if (d.made) location.replace(`#/p/${d.made.pid}/brought`); else setData(d) }, (e) => setError(message(e)))
  }, [id])
  const may = !!ai?.ready && (ai.local || agreed)
  const hasFiles = !!data?.files.length || !!data?.design.file
  useEffect(() => { // the AI looks at new files without being asked, once it may
    if (!look || !may || !hasFiles || thinking || busy) return
    setLook(false)
    setThinking(true)
    void api.lookBring(id!).then(setData, (e) => setError(message(e))).finally(() => setThinking(false))
  }, [look, may, hasFiles, thinking, busy, id])

  // A new answer is read from its first line
  const count = data?.messages.length ?? 0
  useEffect(() => {
    const view = page.current, last = view?.querySelector<HTMLElement>('[data-last]')
    if (view && last) view.scrollTo({ top: thinking || sent ? view.scrollHeight : Math.max(0, last.offsetTop - 70), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }, [count, sent, thinking])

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

  const send = async () => {
    const said = text.trim(), given = files
    setText('')
    setFiles([])
    setSent(said || given.map((f) => f.name).join(', '))
    setError('')
    try {
      if (given.length) {
        const got = await giveFiles(id!, given, setBusy)
        const wrong = fresh.get(id!) ?? ''
        fresh.delete(id!)
        setData(await api.bring(id!))
        if (wrong) setError(wrong)
        if (got.some((f) => !isPdf(f)) && !said) setLook(true)
      }
      if (said) setData(await api.sayBring(id!, said, may))
    } catch (e) {
      setText(said)
      setError(message(e))
    }
    setBusy('')
    setSent('')
  }
  const finish = async (name: string) => {
    setBusy('Bringing it in')
    setError('')
    try {
      const { pid } = await api.confirmBring(id!, name)
      projectsChanged()
      const left = await savePdfs(pid, waiting.get(id!) ?? [], false, setBusy)
      waiting.delete(id!)
      if (left) sessionStorage.setItem(`pdfs-left-${pid}`, String(left))
      location.hash = `#/p/${pid}/brought`
    } catch (e) {
      setError(message(e))
      setBusy('')
    }
  }

  if (!data) return <main className="page">{error ? <><p className="error" role="alert">{error}</p><p><a className="button" href="#/bring">Start a new import</a></p></> : <p className="muted">Loading…</p>}</main>
  const s = data.summary, last = data.messages.length - 1, pdfs = (id && waiting.get(id)) || []
  const some_ = data.files.length > 0
  return (
    <main className="chat bring" ref={page}>
      <div className="chat-top"><h1>{data.project ? `Bring work into “${data.project.title}”` : 'Continue a review you already started'}</h1><span className="muted state"><i className="bead" data-state="check" />Nothing is saved yet</span></div>
      <div className="chat-col" aria-live="polite">
        {!data.messages.length && <div className="ai" data-last><Murph /><div>
          <p>Attach what you have with the paper clip, or drop it into the box below: Excel, RIS, EndNote (XML), your protocol in Word, and PDFs. You can also paste a table. Tell me the rest in your own words, for example:</p>
          <ul className="changes said"><li>Smith 2019: excluded, wrong population</li><li>I searched PubMed on 2024-05-03 and found 320 results</li><li>“FU” is the follow-up in months</li><li>Bring it in</li></ul>
        </div></div>}
        {data.messages.map((m, n) => m.role === 'user' ? (
          <div className="me" key={n}>{!!m.files?.length && <ul className="attached">{m.files.map((f) => <li key={f}><span>{f}</span></li>)}</ul>}{m.text}</div>
        ) : (
          <div className="ai" key={n} data-last={n === last || undefined}><Murph mood={n === last && !sent && !thinking && data.issues.some((i) => i.sure) ? 'warning' : 'rest'} /><div>
            <p>{m.text}</p>
            {!!m.changes?.length && <ul className="changes">{m.changes.map((c) => <li key={c}>{c}</li>)}</ul>}
          </div></div>
        ))}
        {sent && <><p className="me">{sent.length > 600 ? `${sent.slice(0, 600)}…` : sent}</p><div className="ai" data-last><Murph mood={busy ? 'reading' : 'thinking'} /><Thinking what={busy || undefined} /></div></>}
        {!sent && thinking && <div className="ai" data-last><Murph mood="thinking" /><Thinking what="Looking at your files" /></div>}
        {!sent && !thinking && !data.files.length && <div className="ai"><span /><div><Zotero busy={!!busy} onZotero={(c) => run('Asking Zotero', () => api.bringZotero(id!, c)).then((ok) => { if (ok) setLook(true); return ok })} /></div></div>}
        {error && <p className="error" role="alert">{error}</p>}
        {!sent && !thinking && (some_ || !!data.design.file) && <div className="ai plan-row"><span /><div className="setup wide" aria-busy={!!busy}>
          <Issues data={data} onChange={change} onLookUp={() => run('Looking them up', () => api.lookUpBring(id!))} busy={!!busy} />
          <details className="sheet all" key={String(some_)}>
            <summary>See and change what I understood</summary>
            <div className="about-file">
              {some_ && <Stage data={data} onChange={change} />}
              <Files data={data} pdfs={pdfs} onChange={change} onDropPdfs={() => { waiting.delete(id!); setData({ ...data }) }} />
              <Words data={data} onChange={change} />
              {!data.project && <Design key={JSON.stringify(data.design)} data={data} onChange={change} />}
              {some_ && <Before searches={data.searches} counts={data.counts} onSave={(searches, counts) => change(
                ...data.searches.filter((x) => !searches.some((y) => y.source.toLowerCase() === x.source.toLowerCase())).map((x) => ({ do: 'search', name: x.source, value: 'remove' })),
                ...searches.map((x) => ({ do: 'search', name: x.source, date: x.date, text: x.query, count: x.found })), ...COUNTS.map(([name]) => ({ do: 'count', name, count: counts[name] ?? null })),
              )} />}
            </div>
          </details>
          {some_ && <Finish data={data} pdfs={pdfs.length} busy={busy} onFinish={finish} sentence={
            data.stage === 'papers' ? `${some(s.papers, 'paper')} to screen` : [
              s.included && `${s.included.toLocaleString()} included`, s.excluded_fulltext && `${s.excluded_fulltext.toLocaleString()} excluded by full text`, s.excluded_abstract && `${s.excluded_abstract.toLocaleString()} excluded by title and abstract`,
              s.not_retrieved && `${s.not_retrieved.toLocaleString()} not found`, s.to_read && `${s.to_read.toLocaleString()} to read`, s.open && `${s.open.toLocaleString()} to screen`, s.values && some(s.values, 'value'), s.judged && some(s.judged, 'risk of bias judgement'),
            ].filter(Boolean).join(', ')
          } />}
        </div></div>}
      </div>
      <div className="dock">
        {!!ai?.ready && !ai.local && !agreed && <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => { setAgreed(e.target.checked); remember(IMPORT_AI, e.target.checked ? '1' : '0'); if (e.target.checked && hasFiles) setLook(true) }} />Let Google Gemini help: send what I write here, my design, the names of my columns with their first values, and the names of papers with a problem</label>}
        <Composer box={box} focus text={text} onText={setText} files={files} onFiles={setFiles} onSend={() => void send()} disabled={!!sent || !!busy || thinking} label="Your message" placeholder={some_ ? 'Tell me what to change, or “bring it in”' : 'Attach files, paste a table, or write'} />
      </div>
    </main>
  )
}

export function Stage({ data, onChange }: { data: Bringing; onChange: Change }) {
  return (
    <section>
      <h2>How far did you get?</h2>
      <div role="radiogroup" aria-label="How far did you get?" className="far">
        {STAGES.map(([value, title, why]) => (
          <label key={value} className="option row nowrap"><input type="radio" name="stage" checked={data.stage === value} onChange={() => void onChange({ do: 'stage', value })} /><span><b>{title}</b><small className="muted">{why}</small></span></label>
        ))}
      </div>
    </section>
  )
}

export function Words({ data, onChange }: { data: Bringing; onChange: Change }) {
  if (data.stage === 'papers') return null
  return (
    <>
      {data.words.length > 0 && <section>
        <h2>Your words for decisions</h2>
        <ul className="lines">{data.words.map((w) => (
          <li key={w.word}><span className="grow">“{w.word}”<small className="muted">{some(w.papers, 'paper')}</small></span>
            <select aria-label={`What ${w.word} means`} value={w.means ?? ''} onChange={(e) => void onChange({ do: 'word', name: w.word, value: e.target.value })}>{!w.means && <option value="">Choose</option>}{MEANS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></li>
        ))}</ul>
      </section>}
      {data.arms.length > 0 && <section>
        <h2>Your two groups</h2>
        <ul className="lines">{data.arms.map((a) => (
          <li key={a.word}><span className="grow">“{a.word}”</span><select aria-label={`Which group ${a.word} is`} value={a.side} onChange={(e) => void onChange({ do: 'arm', name: a.word, value: e.target.value })}><option value="treat">Treatment</option><option value="control">Control</option></select></li>
        ))}</ul>
      </section>}
    </>
  )
}

function Zotero({ busy, onZotero }: { busy: boolean; onZotero: (c: ZoteroCollection) => Promise<boolean> }) {
  const [list, setList] = useState<ZoteroCollection[] | null>(null)
  const [error, setError] = useState('')
  return (
    <>
      {list ? (
        <select aria-label="Zotero collection" value="" onChange={(e) => { const c = list.find((x) => `${x.library}/${x.key}` === e.target.value); if (c) void onZotero(c).then((ok) => { if (ok) setList(null) }) }}>
          <option value="">Choose a collection</option>{list.map((c) => <option key={`${c.library}/${c.key}`} value={`${c.library}/${c.key}`}>{c.path}</option>)}
        </select>
      ) : <button type="button" disabled={busy} onClick={() => void api.zotero().then((r) => { setList(r.collections); setError('') }, (e) => setError(message(e)))}>Take papers from Zotero on this computer</button>}
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

export type Change = (...changes: BringChange[]) => Promise<boolean>

function Files({ data, pdfs, onChange, onDropPdfs }: { data: Bringing; pdfs: File[]; onChange: Change; onDropPdfs: () => void }) {
  return (
    <section>
      <h2>Your files</h2>
      <ul className="lines">
        {data.files.map((f) => <File key={f.id} file={f} data={data} onChange={onChange} />)}
        {data.design.file && <li><span className="grow">{data.design.file}<small className="muted">Your design. Look at it below.</small></span></li>}
        {pdfs.length > 0 && <li><span className="grow">{some(pdfs.length, 'PDF')}<small className="muted">Matched to their papers after you bring everything in. Until then they wait in this window.</small></span><button type="button" className="quiet" onClick={onDropPdfs}>Leave out</button></li>}
      </ul>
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
          <BiasTool file={f} onChange={onChange} />
          {f.search && <div className="pair">
            <label>Date of the search<input type="date" value={f.date} onChange={(e) => { if (!e.target.value || e.target.value > '1950') void onChange({ do: 'file', file: f.id, date: e.target.value }) }} /></label>
            <label>Search words<input value={query} placeholder="For your methods section" onChange={(e) => setQuery(e.target.value)} onBlur={() => { if (query !== f.query) void onChange({ do: 'file', file: f.id, query }) }} /></label>
          </div>}
          {!f.references && f.sheets.map((s, n) => (
            <div key={n}>
              {f.sheets.length > 1 && <label className="row confirm"><input type="checkbox" checked={s.used} onChange={(e) => void onChange({ do: 'sheet', file: f.id, sheet: n, value: e.target.checked })} />Sheet “{s.name}”, {some(s.rows, 'row')}</label>}
              {s.used && <table className="means"><thead><tr><th>In your file</th><th>First value</th><th>In Murph</th></tr></thead><tbody>
                {s.columns.map((c, i) => <Column key={`${i}${JSON.stringify(c)}`} column={c} data={data} onRole={(role) => void onChange({ do: 'column', file: f.id, sheet: n, column: i, ...role })} />)}
              </tbody></table>}
            </div>
          ))}
        </div>
      </details>
    </li>
  )
}

/** Which tool a table of risk of bias was made with. Murph guesses it from the parts and the words. */
export function BiasTool({ file: f, onChange }: { file: Bringing['files'][number]; onChange: Change }) {
  if (!f.bias) return null
  const choices = Object.entries(f.bias.choices)
  return (
    <label className="bias-tool">Risk of bias judged with
      <select value={f.bias.tool} onChange={(e) => void onChange({ do: 'file', file: f.id, bias: e.target.value })}>
        {!f.bias.tool && <option value="">Choose the tool</option>}
        {choices.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
      </select>
      {f.bias.old ? <small className="muted">These were judged with Cochrane's first tool (RoB 1), which Murph does not have. Judge them again with RoB 2.</small>
        : !choices.length && <small className="muted">No tool in Murph has {f.bias.parts} parts. Leave a column out, or judge these in Murph.</small>}
    </label>
  )
}

export function Column({ column: c, data, onRole }: { column: BringColumn; data: Bringing; onRole: (role: BringChange) => void }) {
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

export function Issues({ data, onChange, onLookUp, busy }: { data: Bringing; onChange: Change; onLookUp: () => void; busy: boolean }) {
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

/** Nothing is known yet about what the review asks */
const noDesign = ({ design: d }: Bringing) => !d.question && !d.elements.some((e) => e.value)

function Design({ data, onChange }: { data: Bringing; onChange: Change }) {
  const d = data.design
  const [now, setNow] = useState<Record<string, string>>({ title: d.title, question: d.question, inclusion: d.inclusion.join('\n'), exclusion: d.exclusion.join('\n'), start_year: String(d.start_year ?? ''), end_year: String(d.end_year ?? ''), ...Object.fromEntries(d.elements.map((e) => [e.field, e.value])) })
  const was = useRef(now)
  const input = (name: string, label: string, rows = 0) => {
    const props = { value: now[name] ?? '', onChange: (e: { target: { value: string } }) => setNow({ ...now, [name]: e.target.value }), onBlur: () => { if (now[name] !== was.current[name]) void onChange({ do: 'design', name, value: now[name] }) } }
    return <label key={name}>{label}{rows ? <textarea rows={rows} {...props} /> : <input {...props} />}</label>
  }
  const empty = noDesign(data)
  return (
    <section>
      <h2>Your design{empty && <small>Not given yet</small>}</h2>
      <p className="muted">Attach your protocol as a Word file, write it in the chat, or fill it in here. You can also do this later.</p>
      <details open={!empty}>
        <summary>{empty ? 'Fill it in' : 'What Murph understood'}</summary>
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

/** The part of PRISMA that happened before the review came to Murph. */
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
      <p className="muted">Only if you know it. Write the numbers of the whole review. Murph never guesses them.</p>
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

export function Finish({ data, pdfs, sentence, busy, onFinish }: { data: Bringing; pdfs: number; sentence: string; busy: string; onFinish: (name: string) => Promise<void> }) {
  const [name, setName] = useState(data.name)
  useEffect(() => { if (data.name) setName(data.name) }, [data.name])
  const must = data.issues.filter((i) => i.sure).length
  return (
    <form className="save-bar" onSubmit={(e) => { e.preventDefault(); void onFinish(name.trim()) }}>
      <p><b>{some(data.summary.papers, 'paper')}</b>{sentence && data.stage !== 'papers' ? `: ${sentence}` : ' to screen'}{pdfs ? `, and ${some(pdfs, 'PDF')}` : ''}</p>
      {data.need_name && <label>Your name, recorded with every decision<input value={name} autoComplete="name" onChange={(e) => setName(e.target.value)} /></label>}
      {!data.project && noDesign(data) && <p className="warn">Your question is still missing. The project will be named after your file. Write the question in the chat, or fill it in under “Your design”.</p>}
      <div className="row"><button className="primary" disabled={!!busy || !data.ready || (data.need_name && !name.trim())}>{busy || 'Bring it in'}</button>
        <span className="muted">{must ? <button type="button" className="link" onClick={() => document.getElementById('look-first')?.scrollIntoView({ block: 'start', behavior: 'smooth' })}>First settle {some(must, 'point')}</button> : data.project ? 'It is added to this project. What you decided in Murph stays.' : 'It becomes a new project. You can undo it.'}</span></div>
    </form>
  )
}
