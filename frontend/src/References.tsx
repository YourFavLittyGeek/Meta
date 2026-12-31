import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { AddMany } from './AddMany'
import { api, message, type CiteStyle, type Reference, type References, type ReferenceText } from './api'
import { Marked } from './Evidence'
import { Files } from './Export'
import { FullTextFinder } from './FindText'
import { Duplicates } from './Duplicates'
import { EditReference } from './EditReference'
import { IconMenu, ToolIcon } from './IconMenu'
import { LibraryTree } from './LibraryTree'
import { Reader } from './Reader'
import { recall, remember } from './store'
import { Upload } from './Upload'
import { SaveFiles } from './Picture'

const SAY = { include: 'Included', screened: 'Passed screening', added: 'Added by you', open: 'Not decided', exclude: 'Excluded' }
type Verdict = keyof typeof SAY
const ORDER = Object.keys(SAY) as Verdict[]
const AT_ONCE = 200
const MOST_IN_LINK = 400 // the address of a download cannot be longer
const REST = [['kind', 'Kind'], ['volume', 'Volume'], ['number', 'Issue'], ['pages', 'Pages'], ['editors', 'Editors'], ['publisher', 'Publisher'], ['place', 'Place'], ['issn', 'ISSN'], ['isbn', 'ISBN'], ['keywords', 'Keywords']] as const

const COLUMNS = { title: 'Title', author: 'Author', year: 'Year', journal: 'Journal', verdict: 'Decision', tags: 'Tags', pdf: 'PDF', added: 'Added', doi: 'DOI', pmid: 'PubMed' }
export type Column = keyof typeof COLUMNS
const USUAL: Column[] = ['title', 'author', 'year', 'journal', 'verdict', 'tags', 'pdf']
const savedColumns = (): Column[] => { const all = recall('paper-columns').split(',').filter((c): c is Column => c in COLUMNS); return all.includes('title') ? all : USUAL }

/** The papers shown: all, those of a project, one of the user's own libraries, the duplicates or the trash */
export type Scope = { kind: 'all' | 'loose' | 'duplicates' | 'trash' } | { kind: 'project' | 'own'; id: string }
export const within = (p: Reference, s: Scope) => {
  if (s.kind === 'trash') return p.trashed
  if (p.trashed) return false
  return s.kind === 'project' ? p.in.some((i) => i.project === s.id) : s.kind === 'own' ? p.libraries.includes(s.id) : s.kind === 'loose' ? !p.in.length && !p.libraries.length : true
}
export const same = (a: Scope, b: Scope) => a.kind === b.kind && ('id' in a ? a.id : '') === ('id' in b ? b.id : '')

/** The furthest a paper got in any project. None when it is in no project. */
const verdict = (p: Reference): Verdict | null => (p.in.length ? (ORDER.find((v) => p.in.some((i) => i.verdict === v)) ?? 'open') : null)
const count = (n: number) => `${n.toLocaleString()} ${n === 1 ? 'paper' : 'papers'}`
const added = (r: { added: number; already: number }, where: string) => `${count(r.added)} added to “${where}”.${r.already ? ` ${r.already.toLocaleString()} ${r.already === 1 ? 'was' : 'were'} already there.` : ''}`

const STYLES: Record<CiteStyle, string> = { vancouver: 'Vancouver', ama: 'AMA', apa: 'APA', harvard: 'Harvard' }
const savedStyle = (): CiteStyle => { const s = recall('cite-style'); return s in STYLES ? (s as CiteStyle) : 'vancouver' }
function StylePick({ value, onChange }: { value: CiteStyle; onChange: (s: CiteStyle) => void }) {
  return <select className="auto" aria-label="Reference style" value={value} onChange={(e) => { const s = e.target.value as CiteStyle; onChange(s); remember('cite-style', s) }}>{Object.entries(STYLES).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select>
}

function Copy({ text, label }: { text: string; label: string }) {
  const [said, setSaid] = useState('')
  useEffect(() => setSaid(''), [text])
  return <button onClick={() => void navigator.clipboard.writeText(text).then(() => setSaid('Copied'), () => setSaid('Select the text and copy it'))}>{said || label}</button>
}

const VIEW_WORDS = { all: 'All papers', loose: 'In no library', duplicates: 'Duplicates', trash: 'Trash' } as const
const day = (iso: string) => (iso ? new Date(iso).toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' }) : '')

/** The reference manager: projects and libraries as a tree, the papers as a list, and one paper beside it. */
export function ReferencesPage({ item }: { item: string | null }) {
  const [data, setData] = useState<References | null>(null)
  const [error, setError] = useState('')
  const [said, setSaid] = useState('')
  const [scope, setScope] = useState<Scope>({ kind: 'all' })
  const [tag, setTag] = useState('')
  const [find, setFind] = useState('')
  const [only, setOnly] = useState<'' | Verdict>('')
  const [pdf, setPdf] = useState<'' | 'with' | 'without'>('')
  const [sort, setSort] = useState<{ by: Column; down: boolean }>({ by: 'added', down: true })
  const [columns, setColumns] = useState(savedColumns)
  const [most, setMost] = useState(AT_ONCE)
  const [adding, setAdding] = useState<Adding>('')
  const [picks, setPicks] = useState<ReadonlySet<string>>(new Set())
  const [reading, setReading] = useState<Reference | null>(null)
  const [finding, setFinding] = useState<Reference[] | null>(null)
  const [naming, setNaming] = useState<string | null>(null)
  const list = useRef<HTMLTableSectionElement>(null)
  const load = useCallback(() => api.references().then((d) => { setData(d); setError('') }, (e) => setError(message(e))), [])
  useEffect(() => { document.title = 'My papers · Murph'; void load() }, [load])
  useEffect(() => setMost(AT_ONCE), [find, scope, tag, only, pdf])
  const open = (id: string | null) => { location.hash = id ? `#/papers/${id}` : '#/papers' }
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key !== 'Escape') return; if (reading) setReading(null); else if (item) open(null) }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [reading, item])
  const inProject = scope.kind === 'project'

  const go = (s: Scope) => { setScope(s); setPicks(new Set()); setAdding(''); setSaid(''); setError(''); setNaming(null); if (s.kind !== 'project') setOnly(''); if (item) open(null) }
  /** Do something, say how it went, and show the new state */
  const run = async (work: () => Promise<string>) => {
    setError('')
    setSaid('')
    try {
      const text = await work()
      await load()
      setSaid(text)
      return true
    } catch (e) {
      setError(message(e))
      return false
    }
  }

  const by = sort.by === 'verdict' && !inProject ? 'added' : sort.by
  const rows = useMemo(() => {
    const words = find.trim().toLowerCase().split(/\s+/).filter(Boolean)
    // Inside one project, its own decision counts
    const seen = (p: Reference) => (scope.kind === 'project' ? { ...p, in: p.in.filter((i) => i.project === scope.id) } : p)
    const of: Record<Column, (p: Reference) => string | number> = {
      title: (p) => p.title.toLowerCase(), author: (p) => (p.authors[0] ?? '').toLowerCase(), year: (p) => p.year ?? 0, journal: (p) => (p.journal ?? '').toLowerCase(),
      verdict: (p) => { const v = verdict(p); return v ? ORDER.indexOf(v) + 1 : 0 }, pdf: (p) => (p.pdf ? 1 : 0), tags: (p) => p.tags.join(' ').toLowerCase(), added: (p) => p.added, doi: (p) => p.doi ?? '', pmid: (p) => Number(p.pmid ?? 0),
    }
    return (data?.papers ?? []).filter((p) => within(p, scope) && (!tag || p.tags.includes(tag))).map((all) => ({ all, p: seen(all) }))
      .filter(({ p }) => (!only || verdict(p) === only) && (!pdf || !!p.pdf === (pdf === 'with')))
      .filter(({ p }) => { const text = `${p.title} ${p.authors.join(' ')} ${p.year} ${p.journal} ${p.doi} ${p.pmid} ${p.tags.join(' ')} ${p.note}`.toLowerCase(); return words.every((w) => text.includes(w)) })
      .map((r) => ({ ...r, key: of[by](r.p) }))
      // What is missing stays at the end, whichever way the list runs
      .sort((a, b) => (a.key === b.key ? 0 : !a.key ? 1 : !b.key ? -1 : (a.key < b.key ? -1 : 1) * (sort.down ? -1 : 1)))
  }, [data, find, scope, tag, only, pdf, by, sort.down])
  const tags = useMemo(() => {
    const n = new Map<string, number>()
    for (const p of data?.papers ?? []) if (!p.trashed) for (const t of p.tags) n.set(t, (n.get(t) ?? 0) + 1)
    return [...n].sort((a, b) => a[0].localeCompare(b[0]))
  }, [data])
  useEffect(() => { if (tag && data && !tags.some(([t]) => t === tag)) setTag('') }, [tag, tags, data])

  if (!data) return <main className="library-page"><h1>My papers</h1>{error ? <p className="error" role="alert">{error}</p> : <p className="muted">Collecting your papers…</p>}</main>
  const chosen = data.papers.find((p) => p.id === item)
  const picked = rows.filter((r) => picks.has(r.p.id)).map((r) => r.all) // never one that is hidden
  const name = (id: string) => data.projects.find((p) => p.id === id)?.title ?? data.libraries.find((l) => l.id === id)?.name ?? ''
  const title = 'id' in scope ? name(scope.id) : VIEW_WORDS[scope.kind]
  const total = data.papers.filter((p) => within(p, scope)).length
  const pick = (id: string, on: boolean) => setPicks((now) => { const next = new Set(now); if (on) next.add(id); else next.delete(id); return next })
  const shown = rows.slice(0, most)
  const lacking = rows.filter((r) => !r.all.pdf).map((r) => r.all)
  const seenColumns = columns.filter((c) => c !== 'verdict' || inProject)
  const choose = (c: Column, on: boolean) => { const next = (Object.keys(COLUMNS) as Column[]).filter((k) => (k === c ? on : columns.includes(k))); setColumns(next); remember('paper-columns', next.join(',')) }
  const order = (c: Column) => setSort((now) => (now.by === c ? { by: c, down: !now.down } : { by: c, down: ['year', 'added', 'pdf', 'pmid'].includes(c) }))
  const look = { words: find.trim(), tag, only, pdf, ...('id' in scope ? { [scope.kind]: scope.id } : {}) }
  const filtered = !!(find.trim() || tag || only || pdf)
  const cell = (c: Column, p: Reference, all: Reference) => {
    if (c === 'title') return <a href={`#/papers/${p.id}`} title={p.title} onClick={(e) => e.stopPropagation()}>{p.title}</a>
    if (c === 'verdict') { const v = verdict(p); return v && <span className="verdict" data-verdict={v}>{SAY[v]}</span> }
    if (c === 'pdf') return p.pdf ? <button className="link" onClick={(e) => { e.stopPropagation(); setReading(all) }}>Read</button> : <span className="muted">–</span>
    if (c === 'tags') return p.tags.map((t) => <span className="tag" key={t}>{t}</span>)
    if (c === 'author') return <span title={p.authors.join('; ')}>{p.authors.length > 1 ? `${p.authors[0]} et al.` : p.authors[0]}</span>
    if (c === 'added') return day(p.added)
    return <span title={String(p[c] ?? '')}>{p[c]}</span>
  }
  /** The arrow keys go through the list, as in any reference manager */
  const step = (e: React.KeyboardEvent, n: number) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
    e.preventDefault()
    const next = shown[n + (e.key === 'ArrowDown' ? 1 : -1)]
    if (!next) return
    open(next.p.id)
    ;(list.current?.children[n + (e.key === 'ArrowDown' ? 1 : -1)] as HTMLElement | undefined)?.querySelector<HTMLElement>('a')?.focus()
  }

  return (
    <div className="my-papers" data-open={!!chosen || undefined}>
      <LibraryTree
        data={data} scope={scope} tags={tags} tag={tag} go={go} onTag={(t) => setTag(t === tag ? '' : t)} run={run}
        onSearch={(l) => { go(l.project ? { kind: 'project', id: l.project } : l.own ? { kind: 'own', id: l.own } : { kind: 'all' }); setFind(l.words ?? ''); setTag(l.tag ?? ''); setOnly((l.only ?? '') as typeof only); setPdf((l.pdf ?? '') as typeof pdf) }}
      />
      <main>
        <Head key={`${scope.kind}${'id' in scope ? scope.id : ''}`} scope={scope} title={title} total={total} adding={adding} setAdding={setAdding} run={run} go={go} shown={rows.length}>
          {total > 0 && scope.kind !== 'duplicates' && <>
            <label className="quiet-find"><ToolIcon name="find" /><input type="search" aria-label="Find a paper" placeholder="Find" title="Title, author, journal, tag or note" value={find} onChange={(e) => setFind(e.target.value)} /></label>
            {lacking.length > 0 && scope.kind !== 'trash' && <button className="find-pdfs" title="Looks for a free full text of each paper listed that has none" onClick={() => setFinding(lacking)}>Find free PDFs ({lacking.length.toLocaleString()})</button>}
            {tag && <button className="tag-on" onClick={() => setTag('')} aria-label={`Stop showing only the tag ${tag}`}>{tag} ×</button>}
            {filtered && <button className="tool" aria-label="Save this search" title="Save this search" aria-expanded={naming !== null} onClick={() => setNaming(naming === null ? find.trim() || tag || title : null)}><ToolIcon name="save" /></button>}
            <IconMenu icon="filter" label="Filter" on={!!(only || pdf)}>
              {inProject && <><h2>Decision</h2>{(['', ...ORDER] as const).map((v) => <label key={v}><input type="radio" name="decision" checked={only === v} onChange={() => setOnly(v)} />{v ? SAY[v] : 'Any'}</label>)}</>}
              <h2>PDF</h2>{([['', 'Any'], ['with', 'With a PDF'], ['without', 'Without a PDF']] as const).map(([v, label]) => <label key={v}><input type="radio" name="pdf" checked={pdf === v} onChange={() => setPdf(v)} />{label}</label>)}
            </IconMenu>
            <IconMenu icon="columns" label="Columns">{(Object.keys(COLUMNS) as Column[]).filter((c) => c !== 'title' && (c !== 'verdict' || inProject)).map((c) => <label key={c}><input type="checkbox" checked={columns.includes(c)} onChange={(e) => choose(c, e.target.checked)} />{COLUMNS[c]}</label>)}</IconMenu>
          </>}
        </Head>
        {naming !== null && <form className="row nowrap naming" onSubmit={(e) => { e.preventDefault(); void run(async () => { await api.saveSearch(naming, look); return `The search “${naming.trim()}” is saved on the left.` }).then((ok) => ok && setNaming(null)) }}>
          <input autoFocus aria-label="Name of the search" maxLength={80} value={naming} onChange={(e) => setNaming(e.target.value)} onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); setNaming(null) } }} /><button className="primary" disabled={!naming.trim()}>Save</button><button type="button" className="link" onClick={() => setNaming(null)}>Cancel</button>
        </form>}
        <p className="muted said" role="status">{said}</p>
        {error && <p className="error" role="alert">{error}</p>}
        {adding && <AddPanel way={adding} setWay={setAdding} scope={scope} title={title} projects={data.projects} run={run} onAdded={load} />}
        {finding && <FullTextFinder key={finding.map((p) => p.id).join()} papers={finding} onChanged={load} onClose={() => setFinding(null)} onRead={(id) => setReading(data.papers.find((p) => p.id === id) ?? null)} />}
        {scope.kind === 'duplicates' ? <Duplicates papers={data.papers} name={name} run={run} /> : <>
        {!total && (scope.kind === 'own'
          ? <div className="blank"><h2>This library is empty</h2><p>Add papers by DOI or PubMed number, import a file from Zotero, EndNote or Mendeley, or copy papers here from another library.</p></div>
          : scope.kind === 'trash' ? <p className="muted">The trash is empty.</p> : scope.kind === 'loose' ? <p className="muted">Every paper is in a project or a library.</p>
          : <div className="blank"><h2>No papers yet</h2><p>Every paper you find or add in a project is listed here. You can also add your own.</p><div className="row"><button className="primary" onClick={() => setAdding('numbers')}>Add by DOI or PubMed number</button><a className="button" href={inProject ? `#/p/${(scope as { id: string }).id}` : '#/'}>{inProject ? 'Open the project' : 'Start a project'}</a></div></div>)}
        {total > 0 && (
          <>
            {picked.length > 0 && <Picked papers={picked} data={data} scope={scope} tags={tags.map(([t]) => t)} name={name} run={run} onFind={setFinding} onClear={() => setPicks(new Set())} />}
            <div className="table refs" tabIndex={0} role="region" aria-label="Papers">
              <table>
                <thead><tr>
                  <th><input type="checkbox" aria-label="Choose all papers in this list" checked={rows.length > 0 && picked.length === rows.length} onChange={(e) => setPicks(new Set(e.target.checked ? rows.map((r) => r.p.id) : []))} /></th>
                  {seenColumns.map((c) => <th key={c} data-col={c} aria-sort={by === c ? (sort.down ? 'descending' : 'ascending') : undefined}><button onClick={() => order(c)}>{COLUMNS[c]}{by === c && <span aria-hidden="true">{sort.down ? ' ↓' : ' ↑'}</span>}</button></th>)}
                </tr></thead>
                <tbody ref={list}>
                  {shown.map(({ all, p }, n) => (
                    <tr key={p.id} aria-selected={p.id === item} onClick={() => open(p.id === item ? null : p.id)} onKeyDown={(e) => step(e, n)}>
                      <td onClick={(e) => e.stopPropagation()}><input type="checkbox" aria-label={`Choose ${p.title}`} checked={picks.has(p.id)} onChange={(e) => pick(p.id, e.target.checked)} /></td>
                      {seenColumns.map((c) => <td key={c} data-col={c}>{cell(c, p, all)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
              {!rows.length && <p className="muted empty">No paper fits these choices.</p>}
              {rows.length > most && <button onClick={() => setMost(most + AT_ONCE)}>Show {Math.min(AT_ONCE, rows.length - most)} more</button>}
            </div>
          </>
        )}
        </>}
      </main>
      {chosen && <Details key={chosen.id} paper={chosen} name={name} tags={tags.map(([t]) => t)} onRead={() => setReading(chosen)} onClose={() => open(null)} onChanged={load} />}
      {reading?.pdf && <Reader title={reading.title} url={api.referencePdf(reading.pdf)} back="Back to my papers" onClose={() => setReading(null)} />}
    </div>
  )
}

type Adding = '' | 'numbers' | 'pdfs' | 'file'

/** One place to add papers: by their numbers, as PDFs, or from another reference manager */
function AddPanel({ way, setWay, scope, title, projects, run, onAdded }: { way: Adding; setWay: (w: Adding) => void; scope: Scope; title: string; projects: References['projects']; run: Run; onAdded: () => Promise<unknown> }) {
  const [busy, setBusy] = useState(false)
  const id = 'id' in scope ? scope.id : ''
  const ways: [Adding, string][] = [['numbers', 'DOI or PubMed number']]
  if (scope.kind !== 'own' && projects.length) ways.push(['pdfs', 'PDFs'])
  if (scope.kind !== 'project') ways.push(['file', 'From Zotero, EndNote or a file'])
  return (
    <section className="add-panel" aria-label="Add papers">
      <div className="ways">
        {ways.map(([w, label]) => <button key={w} aria-pressed={way === w} onClick={() => setWay(w)}>{label}</button>)}
        <span className="grow" />
        <button className="link" aria-label="Close" onClick={() => setWay('')}>×</button>
      </div>
      {way === 'numbers' && <AddNumbers scope={scope} title={title} run={run} onClose={() => setWay('')} />}
      {way === 'pdfs' && <AddMany projects={scope.kind === 'project' ? projects.filter((p) => p.id === id) : projects} onAdded={onAdded} />}
      {way === 'file' && (
        <label className="drop">
          <strong>{busy ? 'Reading the file…' : 'Choose a file to import'}</strong>
          <span className="muted">RIS, BibTeX, PubMed, EndNote XML, CSV or Excel</span>
          <input type="file" disabled={busy} accept=".ris,.txt,.nbib,.bib,.xml,.enw,.csv,.xlsx" onChange={async (e) => {
            const chosen = e.target.files?.[0]
            e.target.value = ''
            if (!chosen) return
            setBusy(true)
            await run(async () => added(await api.importToLibrary(id, chosen), scope.kind === 'own' ? title : 'My papers'))
            setBusy(false)
          }} />
        </label>
      )}
    </section>
  )
}

/** Papers by their numbers: pasted DOIs, PubMed numbers or links */
function AddNumbers({ scope, title, run, onClose }: { scope: Scope; title: string; run: Run; onClose: () => void }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [missing, setMissing] = useState<string[]>([])
  const to = scope.kind === 'own' ? { library: scope.id } : scope.kind === 'project' ? { project: scope.id } : {}
  const add = async () => {
    setBusy(true)
    setMissing([])
    await run(async () => {
      const r = await api.addNumbers(text, to)
      setMissing(r.missing)
      setText(r.missing.join('\n'))
      if (!r.missing.length) onClose()
      return added(r, 'id' in scope ? title : 'My papers')
    })
    setBusy(false)
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); void add() }}>
      <div className="row nowrap">
        <textarea className="grow" autoFocus rows={Math.min(6, text.split('\n').length)} aria-label="DOIs, PubMed numbers or links" placeholder="Paste DOIs, PubMed numbers or links, as many as you like" value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!busy && text.trim()) void add() } }} />
        <button className="primary" disabled={busy || !text.trim()}>{busy ? 'Looking up…' : 'Add'}</button>
      </div>
      {scope.kind === 'project' && <p className="muted">They become new papers to screen in this project, and PRISMA counts them.</p>}
      {missing.length > 0 && <p className="warn">Not found: {missing.join(', ')}. Check the numbers.</p>}
    </form>
  )
}

export type Run = (work: () => Promise<string>) => Promise<boolean>

/** The name of the library and what can be done with the whole of it */
function Head({ scope, title, total, adding, setAdding, run, go, shown, children }: { scope: Scope; title: string; total: number; adding: Adding; setAdding: (what: Adding) => void; run: Run; go: (s: Scope) => void; shown: number; children: ReactNode }) {
  const [doing, setDoing] = useState<'' | 'rename' | 'duplicate' | 'delete' | 'export'>('')
  const [name, setName] = useState('')
  const start = (what: typeof doing) => { setName(what === 'duplicate' ? `${title} copy`.slice(0, 120) : title); setDoing(doing === what ? '' : what) }
  const own = scope.kind === 'own'
  const id = 'id' in scope ? scope.id : ''
  const papers = own || scope.kind === 'project' || scope.kind === 'all'
  const project = scope.kind === 'project'
  const save = () => run(async () => {
    const made = await api.changeLibrary({ action: doing as 'rename' | 'duplicate', id, name, project })
    if (doing === 'duplicate') go({ kind: 'own', id: made.id })
    else if (project) dispatchEvent(new Event('projects-changed'))
    return doing === 'duplicate' ? `“${name.trim()}” is ready.` : 'The name is saved.'
  }).then((ok) => ok && setDoing(''))
  return (
    <>
      <div className="papers-bar">
        <h1 title={title}>{title}</h1>
        {scope.kind !== 'duplicates' && <small role="status">{shown !== total ? `${shown.toLocaleString()} of ${total.toLocaleString()}` : total.toLocaleString()}</small>}
        <span className="grow" />
        <div className="tools">
        {children}
        {papers && total > 0 && <button className="tool" aria-label="Export" title="Export" aria-expanded={doing === 'export'} onClick={() => start('export')}><ToolIcon name="export" /></button>}
        {project && <a className="button tool" href={`#/p/${id}`} aria-label="Open the project" title="Open the project"><ToolIcon name="open" /></a>}
        {id && <IconMenu icon="more" label="More">
          <button onClick={() => start('rename')}>Rename</button>
          <button onClick={() => start('duplicate')}>Duplicate</button>
          {own && <button className="danger" onClick={() => start('delete')}>Delete the library</button>}
        </IconMenu>}
        {papers && <button className="tool primary" aria-label="Add papers" title="Add papers" aria-expanded={!!adding} onClick={() => setAdding(adding ? '' : 'numbers')}><ToolIcon name="add" /></button>}
        </div>
      </div>
      {scope.kind === 'trash' && total > 0 && <p className="muted">Restore these papers, or delete them for good.</p>}
      {(doing === 'rename' || doing === 'duplicate') && (
        <form className="box" onSubmit={(e) => { e.preventDefault(); void save() }}>
          <label>{doing === 'rename' ? 'New name' : 'Name of the copy'}<input autoFocus maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></label>
          {project && <p className="muted">{doing === 'rename' ? 'The project gets this name too.' : 'The copy is one of your own libraries. The project does not change.'}</p>}
          <div className="row"><button className="primary" disabled={!name.trim()}>{doing === 'rename' ? 'Save' : 'Duplicate'}</button><button type="button" className="link" onClick={() => setDoing('')}>Cancel</button></div>
        </form>
      )}
      {doing === 'delete' && (
        <div className="box">
          <p>Delete the library “{title}”? Its papers are not deleted: you still find them under All papers.</p>
          <div className="row"><button className="primary" onClick={() => void run(async () => { await api.changeLibrary({ action: 'delete', id }); go({ kind: 'all' }); return `“${title}” is deleted.` })}>Delete the library</button><button className="link" onClick={() => setDoing('')}>Keep it</button></div>
        </div>
      )}
      {doing === 'export' && <div className="box export"><p>{count(total)}, with tags and notes</p><Files plain href={(f) => api.referencesFile(f, own ? { library: id } : project ? { project: id } : {})} /></div>}
    </>
  )
}

/** What can be done with the ticked papers */
function Picked({ papers, data, scope, tags, name, run, onFind, onClear }: { papers: Reference[]; data: References; scope: Scope; tags: string[]; name: (id: string) => string; run: Run; onFind: (papers: Reference[]) => void; onClear: () => void }) {
  const [doing, setDoing] = useState<'' | 'file' | 'tag' | 'cite' | 'export' | 'remove' | 'delete'>('')
  const [to, setTo] = useState('')
  const [tag, setTag] = useState('')
  const [style, setStyle] = useState(savedStyle)
  const [text, setText] = useState('')
  const [how, setHow] = useState<'list' | 'numbered' | 'in_text'>('list')
  const [error, setError] = useState('')
  const key = papers.map((p) => p.id).join(',')
  const ids = key.split(',')
  const from = scope.kind === 'own' ? scope.id : undefined
  const loose = papers.every((p) => !p.in.length)
  const toProject = data.projects.some((p) => p.id === to)
  useEffect(() => {
    if (doing !== 'cite') return
    let current = true
    api.cite(key.split(','), style, { [how]: true }).then((r) => { if (current) { setText(r.text); setError('') } }, (e) => { if (current) setError(message(e)) })
    return () => { current = false }
  }, [doing, key, style, how])
  const missing = papers.filter((p) => !p.pdf)
  if (scope.kind === 'trash') return (
    <section className="box picked" aria-label="Chosen papers">
      <div className="act"><strong role="status">{count(papers.length)} chosen</strong>
        <button className="primary" onClick={() => void run(async () => { await api.filePapers({ action: 'restore', ids }); onClear(); return `${count(ids.length)} restored.` })}>Restore</button>
        <button onClick={() => setDoing('delete')}>Delete forever</button><button className="link" onClick={onClear}>Clear</button></div>
      {doing === 'delete' && <Sure text={`Delete ${count(papers.length)} for good, with tags, notes and PDFs? This cannot be undone.`} label="Delete forever" onYes={() => run(async () => { await api.filePapers({ action: 'delete', ids }); onClear(); return `${count(ids.length)} deleted.` })} onNo={() => setDoing('')} />}
    </section>
  )
  const button = (what: typeof doing, label: string) => <button aria-expanded={doing === what} onClick={() => setDoing(doing === what ? '' : what)}>{label}</button>
  const file = (action: 'copy' | 'move') => run(async () => added(await api.filePapers({ action, ids, from, to, to_project: toProject }), name(to))).then((ok) => { if (ok) { setDoing(''); setTo(''); if (action === 'move') onClear() } })
  const mark = (on: boolean) => run(async () => { await api.saveReference(ids, { tag, on }); return on ? `“${tag.trim()}” is on ${count(ids.length)}.` : `“${tag.trim()}” is taken off.` }).then((ok) => ok && setTag(''))
  return (
    <section className="box picked" aria-label="Chosen papers">
      <div className="act">
        <strong role="status">{count(papers.length)} chosen</strong>
        {button('file', from ? 'Copy or move' : 'Copy to')}{button('tag', 'Tag')}{button('cite', 'References')}{button('export', 'Export')}
        {from && button('remove', 'Take out')}
        {missing.length > 0 && <button onClick={() => { onFind(missing); onClear() }}>Find full text</button>}
        {loose && <button onClick={() => void run(async () => { await api.filePapers({ action: 'trash', ids }); onClear(); return `${count(ids.length)} moved to the trash.` })}>Move to the trash</button>}
        <button className="link" onClick={onClear}>Clear</button>
      </div>
      {doing === 'file' && <>
        <div className="act">
          <select aria-label="Library to put them in" value={to} onChange={(e) => setTo(e.target.value)}>
            <option value="">Choose a library</option>
            {data.libraries.some((l) => l.id !== from) && <optgroup label="My libraries">{data.libraries.filter((l) => l.id !== from).map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</optgroup>}
            <optgroup label="Projects">{data.projects.filter((p) => !p.archived).filter((p) => scope.kind !== 'project' || p.id !== scope.id).map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}</optgroup>
          </select>
          <button className="primary" disabled={!to} onClick={() => void file('copy')}>Copy</button>
          {from && <button disabled={!to} onClick={() => void file('move')}>Move</button>}
        </div>
        {toProject ? <p className="warn">They become new papers to screen in “{name(to)}”, and PRISMA counts them as records from a reference library. This cannot be undone.</p>
          : !data.libraries.length && <p className="muted">Make a library with “New library” on the left to collect papers of your own.</p>}
      </>}
      {doing === 'tag' && (
        <form className="act" onSubmit={(e) => { e.preventDefault(); void mark(true) }}>
          <input autoFocus aria-label="Tag" placeholder="Tag, for example: key trial" list="known-tags" maxLength={60} value={tag} onChange={(e) => setTag(e.target.value)} />
          <datalist id="known-tags">{tags.map((t) => <option key={t} value={t} />)}</datalist>
          <button className="primary" disabled={!tag.trim()}>Add the tag</button><button type="button" disabled={!tag.trim()} onClick={() => void mark(false)}>Take it off</button>
        </form>
      )}
      {doing === 'cite' && <>
        <div className="act"><StylePick value={style} onChange={setStyle} /><select className="auto" aria-label="As" value={how} onChange={(e) => setHow(e.target.value as typeof how)}><option value="list">List</option><option value="numbered">Numbered list</option><option value="in_text">Citation in the text</option></select><Copy text={text} label="Copy" /></div>
        {error ? <p className="error" role="alert">{error}</p> : <textarea readOnly aria-label="References" rows={Math.min(8, papers.length * 2 + 1)} value={text} />}
      </>}
      {doing === 'export' && (papers.length > MOST_IN_LINK ? <p className="muted">Choose at most {MOST_IN_LINK} papers, or export the whole library with the button at the top.</p>
        : <div className="export"><Files plain href={(f) => api.referencesFile(f, { ids: key })} />{papers.some((p) => p.pdf) && <SaveFiles what="their PDFs" files={[{ label: 'a ZIP of PDFs, named by author, year and title', url: api.pdfsFile(ids) }]} />}</div>)}
      {doing === 'remove' && <Sure text={`Take ${count(papers.length)} out of “${name(from!)}”? They stay under All papers.`} label="Take out" onYes={() => run(async () => { await api.filePapers({ action: 'remove', ids, from }); onClear(); return `${count(ids.length)} taken out.` })} onNo={() => setDoing('')} />}
    </section>
  )
}

const Sure = ({ text, label, onYes, onNo }: { text: string; label: string; onYes: () => void; onNo: () => void }) => (
  <><p>{text}</p><div className="act"><button className="primary" onClick={onYes}>{label}</button><button className="link" onClick={onNo}>Cancel</button></div></>
)

const Fact = ({ name, children }: { name: string; children: ReactNode }) => <div><dt>{name}</dt><dd>{children}</dd></div>

function Details({ paper: p, name, tags, onRead, onClose, onChanged }: { paper: Reference; name: (id: string) => string; tags: string[]; onRead: () => void; onClose: () => void; onChanged: () => Promise<unknown> }) {
  const [texts, setTexts] = useState<ReferenceText | null>(null)
  const [error, setError] = useState('')
  const [style, setStyle] = useState(savedStyle)
  const [tag, setTag] = useState('')
  const [note, setNote] = useState(p.note)
  const [editing, setEditing] = useState(false)
  const [finding, setFinding] = useState(false)
  const studies = p.in.filter((i) => i.id)
  const [to, setTo] = useState((studies.find((i) => i.verdict !== 'exclude') ?? studies[0])?.project ?? '')
  useEffect(() => { api.reference(p.id).then(setTexts, (e) => setError(message(e))) }, [p])
  const home = studies.find((i) => i.project === to)
  const own = studies.find((i) => i.project === p.pdf?.project)
  const save = (change: Parameters<typeof api.saveReference>[1]) => { setError(''); return api.saveReference([p.id], change).then(onChanged).then(() => true, (e) => { setError(message(e)); return false }) }
  if (editing && texts) return <section className="ref-card" aria-label={`Edit ${p.title}`}><EditReference paper={p} texts={texts} onDone={async (saved) => { if (saved) await onChanged(); setEditing(false) }} /></section>
  return (
    <section className="ref-card" aria-label={p.title}>
      <button className="link close" aria-label="Close" onClick={onClose}>×</button>
      <h2>{p.title}</h2>
      {p.authors.length > 0 && <p>{p.authors.join('; ')}</p>}
      <p className="muted">{[p.journal, p.year].filter(Boolean).join(', ')}</p>
      <div className="row">
        {p.pdf ? <><button className="primary" onClick={onRead}>Read the PDF</button>{own ? <Upload icon keep label="Change the PDF" pid={own.project} studyId={own.id} onDone={() => void onChanged()} /> : !p.in.length && <OwnPdf id={p.id} label="Change the PDF" onDone={onChanged} />}</>
          : !p.trashed && <>
            <button className="primary" aria-expanded={finding} onClick={() => setFinding(!finding)}>Find full text</button>
            {studies.length > 1 && <select className="auto" aria-label="Project to keep the PDF in" value={to} onChange={(e) => setTo(e.target.value)}>{studies.map((i) => <option key={i.project} value={i.project}>{name(i.project)}</option>)}</select>}
            {home ? <Upload keep label="Add the PDF" pid={home.project} studyId={home.id} onDone={() => void onChanged()} /> : !p.in.length && <OwnPdf id={p.id} label="Add the PDF" onDone={onChanged} />}
          </>}
        <button disabled={!texts} onClick={() => setEditing(true)}>Edit</button>
      </div>
      {finding && <FullTextFinder papers={[p]} onChanged={onChanged} onClose={() => setFinding(false)} onRead={onRead} />}
      {p.edited && <p className="muted">You corrected this reference.{p.in.length > 0 && ' The project keeps the record as it was found.'} <button className="link" onClick={() => void api.editReference(p.id, { undo: true }).then(onChanged, (e) => setError(message(e)))}>Undo</button></p>}
      {error && <p className="error" role="alert">{error}</p>}
      <h3>Tags</h3>
      {p.tags.length > 0 && <div className="tags">{p.tags.map((t) => <span className="tag" key={t}>{t}<button aria-label={`Take off the tag ${t}`} onClick={() => void save({ tag: t, on: false })}>×</button></span>)}</div>}
      <form className="row nowrap" onSubmit={(e) => { e.preventDefault(); if (tag.trim()) void save({ tag, on: true }).then((ok) => ok && setTag('')) }}>
        <input className="grow" aria-label="New tag" placeholder="Add a tag" list="all-tags" maxLength={60} value={tag} onChange={(e) => setTag(e.target.value)} />
        <datalist id="all-tags">{tags.map((t) => <option key={t} value={t} />)}</datalist>
        <button aria-label="Add the tag" disabled={!tag.trim()}>+</button>
      </form>
      <h3><label htmlFor="note">Note</label></h3>
      <textarea id="note" rows={3} placeholder="Your own note. It never changes a decision." value={note} onChange={(e) => setNote(e.target.value)} />
      {note.trim() !== p.note && <div className="row"><button className="primary" onClick={() => void save({ note })}>Save the note</button></div>}
      <h3>Libraries</h3>
      <ul>
        {p.in.map((i) => <li key={i.project + (i.id ?? i.key)}><a href={`#/p/${i.project}${i.id ? '' : `/extract/${i.key}`}`}>{name(i.project)}</a> <span className="verdict" data-verdict={i.verdict}>{SAY[i.verdict]}</span></li>)}
        {p.libraries.map((l) => <li key={l}>{name(l)}</li>)}
        {!p.in.length && !p.libraries.length && <li className="muted">In no library</li>}
      </ul>
      <h3>Reference</h3>
      {texts && <><p>{texts.references[style]}</p><div className="row"><StylePick value={style} onChange={setStyle} /><Copy text={texts.references[style]} label="Copy" /></div></>}
      <dl>
        {p.doi && <Fact name="DOI"><a href={`https://doi.org/${encodeURI(p.doi)}`} target="_blank" rel="noreferrer">{p.doi}</a></Fact>}
        {p.pmid && <Fact name="PubMed"><a href={`https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(p.pmid)}/`} target="_blank" rel="noreferrer">{p.pmid}</a></Fact>}
        {texts && REST.filter(([k]) => texts.details[k]).map(([k, label]) => <Fact key={k} name={label}>{texts.details[k]}</Fact>)}
      </dl>
      <h3>Abstract</h3>
      {!texts ? !error && <p className="muted">Loading…</p> : texts.abstract ? <p><Marked text={texts.abstract} words={texts.keywords} /></p> : <p className="muted">There is no abstract.</p>}
    </section>
  )
}

/** The PDF of a paper that is in no project */
function OwnPdf({ id, label, onDone }: { id: string; label: string; onDone: () => Promise<unknown> }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return (
    <div className="upload">
      <label className="button" data-busy={busy || undefined}>{busy ? 'Saving…' : label}
        <input type="file" accept="application/pdf,.pdf" disabled={busy} onChange={async (e) => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (!file) return
          setBusy(true)
          setError('')
          try { await api.ownPdf(id, file); await onDone() } catch (x) { setError(message(x)) }
          setBusy(false)
        }} />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
