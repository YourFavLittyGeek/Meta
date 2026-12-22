import Graph from 'graphology'
import louvain from 'graphology-communities-louvain'
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, message, type Library, type LibraryPaper, type StarText } from './api'
import { Marked } from './Evidence'
import { Stars, type Line, type Star, type Topic } from './stars'
import { Upload } from './Upload'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))
const COLORS = ['#dba45c', '#6ea6dc', '#d67f92', '#62b8a2', '#a18fdc', '#c9b458', '#7fb3c9', '#cf8fc4', '#93b86a', '#d98a6a', '#8f9fe0', '#b5a08a']
const DARKER = ['#a5661a', '#2f6fab', '#a8435b', '#1f7f69', '#6450b3', '#857212', '#33788f', '#92458a', '#557d2a', '#a34f2c', '#4457b0', '#77624c']
const GREY = ['#8c8c8c', '#6b7280']
const KINDS = [['idea', 'Similar ideas'], ['cites', 'Citations'], ['author', 'Same authors']] as const
const SAY = { include: 'Included', screened: 'Passed screening', open: 'Not decided', exclude: 'Excluded' }
type Colour = 'topic' | 'project' | 'decision'

const isLight = () => document.documentElement.dataset.theme === 'light'
const short = (p: { author: string; year: number | null; title: string }) => [p.author, p.year].filter(Boolean).join(' ') || p.title.slice(0, 30)
const verdict = (p: LibraryPaper) => (['include', 'screened', 'open'] as const).find((v) => p.in.some((i) => i.verdict === v)) ?? 'exclude'
const disagrees = (p: LibraryPaper) => p.in.some((i) => i.verdict === 'exclude') && p.in.some((i) => i.verdict === 'include' || i.verdict === 'screened')

/** Groups of papers about similar things, each named after the words that stand out in it. */
function topicsOf(data: Library): { of: number[]; names: string[] } {
  const g = new Graph({ type: 'undirected' })
  data.papers.forEach((_, i) => g.addNode(i))
  for (const [a, b, w] of data.ideas) g.mergeEdge(a, b, { weight: w })
  for (const [a, b] of data.cites) if (g.hasEdge(a, b)) g.updateEdgeAttribute(a, b, 'weight', (w) => (w as number) + 0.15); else g.addEdge(a, b, { weight: 0.15 })
  let seed = 7
  const rng = () => (seed = (seed * 16807) % 2147483647) / 2147483647 // the same groups each time
  const found = louvain(g, { getEdgeWeight: 'weight', resolution: 0.8, rng })
  const groups = new Map<number, number[]>()
  data.papers.forEach((_, i) => groups.set(found[i], [...(groups.get(found[i]) ?? []), i]))
  const big = [...groups.values()].filter((m) => m.length >= 3).sort((a, b) => b.length - a.length).slice(0, COLORS.length)
  const of = data.papers.map(() => -1)
  const used = new Set<string>()
  const said = new Map<string, number>()
  for (const p of data.papers) for (const [t] of p.terms) said.set(t, (said.get(t) ?? 0) + 1)
  const names = big.map((mine, k) => {
    const sum = new Map<string, number>()
    for (const i of mine) { of[i] = k; for (const [t] of data.papers[i].terms) sum.set(t, (sum.get(t) ?? 0) + 1) }
    // Said by many papers of the group and by few others
    const best = [...sum].map(([t, n]): [string, number] => [t, (n / mine.length) * (n / said.get(t)!) ** 0.7 * (t.includes(' ') ? 1.35 : 1)]).sort((a, b) => b[1] - a[1]).map(([t]) => t)
    const name = best.find((t) => !used.has(t) && ![...used].some((u) => u.split(' ').some((x) => t.split(' ').includes(x)))) ?? best.find((t) => !used.has(t)) ?? 'Other'
    used.add(name)
    return name[0].toUpperCase() + name.slice(1)
  })
  return { of, names }
}

/** The shortest way from one paper to another along the lines. */
function wayBetween(a: string, b: string, near: (id: string) => Set<string>) {
  const from = new Map<string, string | null>([[a, null]])
  const queue = [a]
  while (queue.length) {
    const at = queue.shift()!
    if (at === b) { const way = [b]; for (let p = from.get(b); p; p = from.get(p)) way.unshift(p); return way }
    for (const n of near(at)) if (!from.has(n)) { from.set(n, at); queue.push(n) }
  }
  return []
}

/** The whole library, or one project of it. */
export function LibraryMap({ pid }: { pid?: string }) {
  const [data, setData] = useState<Library | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [kinds, setKinds] = useState<string[]>(['idea', 'cites'])
  const [colour, setColour] = useState<Colour>('topic')
  const [only, setOnly] = useState<'all' | 'pdf' | 'disagree'>('all')
  const [ghosts, setGhosts] = useState(true)
  const [find, setFind] = useState('')
  const [year, setYear] = useState<number | null>(null)
  const [playing, setPlaying] = useState(false)
  const [chosen, setChosen] = useState<string | null>(null)
  const [from, setFrom] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [reading, setReading] = useState<{ title: string; url: string } | null>(null)
  const [light, setLight] = useState(isLight)
  const box = useRef<HTMLDivElement>(null)
  const stars = useRef<Stars | null>(null)
  const pick = useRef<(id: string | null) => void>(() => {})
  const load = useCallback(() => api.library(pid).then(setData, (e) => setError(message(e))), [pid])
  useEffect(() => { void load() }, [load])
  useEffect(() => {
    const o = new MutationObserver(() => setLight(isLight()))
    o.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => o.disconnect()
  }, [])

  const topics = useMemo(() => (data ? topicsOf(data) : { of: [], names: [] }), [data])
  const palette = light ? DARKER : COLORS
  const grey = GREY[light ? 1 : 0]
  const years = useMemo(() => { const y = data?.papers.map((p) => p.year ?? 0).filter((n) => n > 1900) ?? []; return y.length ? [y.reduce((a, b) => Math.min(a, b)), y.reduce((a, b) => Math.max(a, b))] : [0, 0] }, [data])
  const colourOf = useCallback((i: number) => {
    const p = data!.papers[i]
    if (colour === 'decision') return { include: palette[3], screened: palette[0], open: palette[1], exclude: grey }[verdict(p)]
    const k = colour === 'project' ? data!.projects.findIndex((x) => x.id === p.in[0].project) : topics.of[i]
    return k < 0 ? grey : palette[k % palette.length]
  }, [data, colour, topics, palette, grey])

  const sky = useMemo(() => {
    if (!data) return { stars: [], lines: [], topics: [] as Topic[] }
    const show = data.papers.map((p) => (!year || (p.year ?? 0) <= year) && (only === 'all' || (only === 'pdf' ? !!p.pdf : disagrees(p))))
    const lines: Line[] = []
    const add = (rows: number[][], kind: Line['kind']) => { if (kinds.includes(kind)) for (const [a, b, w] of rows) if (show[a] && show[b]) lines.push({ source: data.papers[a].id, target: data.papers[b].id, kind, weight: w ?? 1 }) }
    add(data.ideas, 'idea'); add(data.cites, 'cites'); add(data.authors, 'author')
    const cited = new Map<number, number>()
    for (const [, b] of data.cites) cited.set(b, (cited.get(b) ?? 0) + 1)
    const list: Star[] = data.papers.flatMap((p, i) => (show[i] ? [{
      id: p.id, index: i, name: short(p), topic: topics.of[i], hollow: verdict(p) === 'exclude', ghost: false, mark: disagrees(p),
      size: 2.4 + Math.min(6, Math.sqrt(cited.get(i) ?? 0) * 1.25), color: colourOf(i),
    }] : []))
    if (ghosts && only === 'all') for (const [n, m] of data.missed.entries()) {
      const by = m.by.filter((i) => show[i])
      if (!by.length || (year && (m.year ?? 0) > year)) continue
      list.push({ id: m.id, index: n, name: short(m), topic: topics.of[by[0]], hollow: false, ghost: true, mark: false, size: 3 + Math.min(4, m.by.length / 3), color: grey })
      for (const i of by) lines.push({ source: data.papers[i].id, target: m.id, kind: 'cites', weight: 1 })
    }
    return { stars: list, lines, topics: topics.names.map((name, k) => ({ name, color: colour === 'topic' ? palette[k] : grey })) }
  }, [data, year, only, kinds, ghosts, topics, colourOf, colour, palette, grey])

  const ready = !!data?.papers.length
  useEffect(() => {
    if (!ready || !box.current) return
    const s = new Stars(box.current, (id) => pick.current(id))
    stars.current = s
    return () => { s.close(); stars.current = null }
  }, [ready])
  useEffect(() => { stars.current?.show(sky) }, [sky, ready])

  const text = find.trim().toLowerCase()
  const matches = useMemo(() => (text.length > 1 ? data?.papers.filter((p) => `${p.title} ${p.author} ${p.year} ${p.terms.map(([t]) => t).join(' ')}`.toLowerCase().includes(text)) ?? [] : []), [text, data])
  useEffect(() => { stars.current?.light_up(text.length > 1 && !chosen ? new Set(matches.map((m) => m.id)) : null) }, [matches, text, chosen])

  const choose = (id: string | null) => {
    if (from && id && id !== from) {
      const way = wayBetween(from, id, (x) => stars.current!.neighbours(x))
      setNote(way.length ? `${way.length - 1} ${way.length === 2 ? 'step' : 'steps'}: ${way.map(nameOf).join(' → ')}` : 'These two papers are not connected by the lines you chose.')
      setFrom(null)
      setChosen(null)
      stars.current?.choose(null)
      stars.current?.connect(way)
      return
    }
    setNote('')
    setFrom(null)
    setChosen(id)
    stars.current?.choose(id)
  }
  pick.current = choose
  const nameOf = (id: string) => { const p = data?.papers.find((x) => x.id === id) ?? data?.missed.find((x) => x.id === id); return p ? short(p) : '' }

  useEffect(() => {
    if (!playing) return
    const t = setInterval(() => setYear((y) => { const next = (y ?? years[1]) + 1; if (next >= years[1]) { setPlaying(false); return null } return next }), 650)
    return () => clearInterval(t)
  }, [playing, years])
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key !== 'Escape') return; if (reading) setReading(null); else pick.current(null) }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [reading])

  const lookUp = async () => {
    setBusy(true); setError('')
    try { setData(await api.findCitations(pid)) } catch (e) { setError(message(e)) }
    setBusy(false)
  }
  const flip = (k: string) => setKinds(kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k])
  const split = data?.papers.filter(disagrees).length ?? 0
  const paper = data?.papers.find((p) => p.id === chosen)
  const ghost = data?.missed.find((m) => m.id === chosen)

  return (
    <div className="library">
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">Drawing the map…</p>}
      {data && !ready && <div className="blank"><h2>No stars yet</h2><p>Papers appear here after your first search. {pid ? <a href={`#/p/${pid}/search`}>Go to the search</a> : <a href="#/">Start a project</a>}</p></div>}
      {ready && data && (
        <>
          <div className="map-bar">
            <input type="search" aria-label="Find a paper or an idea" placeholder="Find a paper or an idea" value={find} onChange={(e) => { setFind(e.target.value); if (chosen) choose(null) }} />
            <div className="row" role="group" aria-label="Lines">{KINDS.map(([k, label]) => <button key={k} aria-pressed={kinds.includes(k)} disabled={k === 'cites' && !data.date} onClick={() => flip(k)}>{label}</button>)}</div>
            <select aria-label="Colour of the stars" value={colour} onChange={(e) => setColour(e.target.value as Colour)}><option value="topic">Colour: topic</option>{!pid && <option value="project">Colour: project</option>}<option value="decision">Colour: decision</option></select>
            <select aria-label="Papers to show" value={only} onChange={(e) => setOnly(e.target.value as typeof only)}><option value="all">All papers ({data.papers.length})</option><option value="pdf">With a PDF ({data.papers.filter((p) => p.pdf).length})</option>{!pid && <option value="disagree">Decided differently ({split})</option>}</select>
            <button onClick={() => { choose(null); stars.current?.all() }}>Show everything</button>
          </div>
          <div className="sky">
            <div className="map" ref={box} role="img" aria-label={`Map of ${data.papers.length} papers. The search box finds the same papers as a list.`} />
            {(from || note) && <p className="map-note" role="status">{from ? `Now press the paper you want to connect with ${nameOf(from)}.` : note} <button className="link" onClick={() => choose(null)}>Close</button></p>}
            {text.length > 1 && !chosen && (
              <div className="map-list"><p className="muted">{matches.length} found</p><ul className="names">{matches.slice(0, 30).map((p) => <li key={p.id}><button className="link" onClick={() => choose(p.id)}>{p.title}</button> <span className="muted">{p.year}</span></li>)}</ul></div>
            )}
            {(paper || ghost) && <Card key={chosen} data={data} paper={paper} ghost={ghost} stars={stars.current} links={stars.current?.neighbours(chosen!).size ?? 0} colour={paper ? colourOf(data.papers.indexOf(paper)) : grey}
              onClose={() => choose(null)} onRead={setReading} onConnect={() => { setFrom(chosen); setChosen(null) }} onChanged={() => void load()} />}
          </div>
          {years[1] > years[0] && (
            <div className="map-time">
              <button aria-label={playing ? 'Stop' : 'Play the years'} onClick={() => { if (!playing && !year) setYear(years[0]); setPlaying(!playing) }}>{playing ? '❚❚' : '▶'}</button>
              <span>{years[0]}</span><input type="range" aria-label="Show papers up to this year" min={years[0]} max={years[1]} value={year ?? years[1]} onChange={(e) => { setPlaying(false); setYear(+e.target.value >= years[1] ? null : +e.target.value) }} /><span>{year ?? years[1]}</span>
            </div>
          )}
          <p className="muted map-help">Filled: in your review or still open. Ring: excluded. {split > 0 && 'Second ring: included in one project, excluded in another. '}{data.missed.length > 0 && <>Dashed: <button className="link same" onClick={() => setGhosts(!ghosts)}>{ghosts ? 'hide' : 'show'} the papers you may have missed</button>.</>}</p>
          <section className="missed">
            <h2>Papers you may have missed</h2>
            {!data.date && <p>DALIL can look up who cites whom, draw those lines, and show papers that many of yours cite but your searches did not find. Only DOIs and PubMed numbers are sent, to OpenAlex.</p>}
            {data.date && !data.missed.length && <p className="muted">No other paper is cited by several of the papers that passed screening.</p>}
            {data.missed.length > 0 && <><p className="muted">Several papers that passed screening cite these, but they are not in {pid ? 'this project' : 'your library'}. Check if they fit your question.</p>
              <ul className="names">{data.missed.map((m) => <li key={m.id}><button className="link" onClick={() => { setGhosts(true); setOnly('all'); setYear(null); setFind(''); box.current?.scrollIntoView({ block: 'nearest' }); setTimeout(() => choose(m.id), 60) }}>{m.title}</button> <span className="muted">{m.year} · cited by {m.by.length}{m.review ? ' · a review' : ''}</span></li>)}</ul></>}
            {data.unknown > 0 && data.date && <p className="muted">OpenAlex does not know {data.unknown} of the papers.</p>}
            {(data.new > 0 || !data.date) && <div><button className={data.date ? undefined : 'primary'} disabled={busy} onClick={() => void lookUp()}>{busy ? 'Looking up the citations…' : data.date ? `Look up ${data.new} new ${data.new === 1 ? 'paper' : 'papers'}` : 'Find the citations'}</button></div>}
          </section>
        </>
      )}
      {reading && <Reader {...reading} onClose={() => setReading(null)} />}
    </div>
  )
}

interface CardProps {
  data: Library; paper?: LibraryPaper; ghost?: Library['missed'][number]; stars: Stars | null; links: number; colour: string
  onClose: () => void; onRead: (r: { title: string; url: string }) => void; onConnect: () => void; onChanged: () => void
}

/** The small window beside a star. */
function Card({ data, paper, ghost, stars, links, colour, onClose, onRead, onConnect, onChanged }: CardProps) {
  const it = (paper ?? ghost)!
  const [texts, setTexts] = useState<StarText | null>(null)
  const [error, setError] = useState('')
  const [to, setTo] = useState(data.projects[0]?.id ?? '')
  const [added, setAdded] = useState(false)
  const card = useRef<HTMLElement>(null)
  const first = paper?.in[0]
  useEffect(() => { api.star(ghost ? { work: ghost.id } : { project: first!.project, id: first!.id }).then(setTexts, (e) => setError(message(e))) }, [ghost, first])
  // It opens beside the star, on the side with more room, and stays inside the map
  useEffect(() => {
    const el = card.current
    const map = el?.parentElement
    const wide = !!map && map.clientWidth > 620
    const at = stars?.place(it.id, wide)
    if (!el || !map || !at) return
    const gap = Math.min(120, map.clientWidth * 0.09)
    const right = at.x + gap + el.offsetWidth < map.clientWidth
    if (wide) {
      el.style.left = `${Math.max(10, right ? at.x + gap : at.x - gap - el.offsetWidth)}px`
      el.style.top = `${Math.max(10, Math.min(map.clientHeight - el.offsetHeight - 10, at.y - 70))}px`
    }
    el.style.transformOrigin = `${right ? '0' : '100%'} 70px`
  }, [it.id, stars, texts])
  const title = (id: string) => data.projects.find((p) => p.id === id)?.title ?? ''
  const at = paper?.in.length ? paper.in : []
  const link = texts?.doi ? `https://doi.org/${encodeURI(texts.doi)}` : texts?.pmid ? `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(texts.pmid)}/` : null
  return (
    <section className="star-card" ref={card} style={{ borderColor: colour }} aria-label={it.title}>
      <button className="link close" aria-label="Close" onClick={onClose}>×</button>
      <h2>{it.title}</h2>
      <p className="muted">{[texts?.authors || it.author, it.year, texts?.journal].filter(Boolean).join(' · ').slice(0, 220)}</p>
      {at.map((i) => <p className="where" key={i.project}><a href={`#/p/${i.project}/screen/${i.id}`}>{title(i.project)}</a> <span className="muted">{SAY[i.verdict]}</span></p>)}
      {ghost && <p className="muted">{ghost.by.length} of your papers cite it, but it is not in your library.</p>}
      <div className="abstract">{error ? <p className="error" role="alert">{error}</p> : !texts ? <p className="muted">Loading…</p> : texts.abstract ? <p><Marked text={texts.abstract} words={texts.keywords} /></p> : <p className="muted">There is no abstract.</p>}</div>
      <div className="row">
        {paper?.pdf && <button className="primary" onClick={() => onRead({ title: it.title, url: api.pdfUrl(paper.pdf!.project, paper.pdf!.key) })}>Read the PDF</button>}
        {paper && !paper.pdf && at.some((i) => i.verdict !== 'exclude') && <Upload label="Add the PDF" pid={(at.find((i) => i.verdict !== 'exclude') ?? at[0]).project} studyId={(at.find((i) => i.verdict !== 'exclude') ?? at[0]).id} onDone={onChanged} />}
        {links > 0 && <button onClick={onConnect}>Connect to…</button>}
        {link && <a className="button" href={link} target="_blank" rel="noreferrer">Website</a>}
      </div>
      {ghost && (added ? <p role="status">Added. It waits for screening in {title(to)}.</p> : (
        <div className="row">
          {data.projects.length > 1 && <select aria-label="Project to add it to" value={to} onChange={(e) => setTo(e.target.value)}>{data.projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}</select>}
          <button className="primary" onClick={async () => { try { await api.addMissed(to, ghost.id); setAdded(true) } catch (e) { setError(message(e)) } }}>Add to {data.projects.length > 1 ? 'this project' : 'the project'}</button>
        </div>
      ))}
    </section>
  )
}

/** The PDF, over the map. Closing it brings back the map as it was. */
function Reader({ title, url, onClose }: { title: string; url: string; onClose: () => void }) {
  const [page, setPage] = useState(1)
  const back = useRef<HTMLButtonElement>(null)
  useEffect(() => { const was = document.activeElement as HTMLElement | null; back.current?.focus(); return () => was?.focus?.() }, [])
  return (
    <div className="reader" role="dialog" aria-modal="true" aria-label={title}>
      <header><strong>{title}</strong><button ref={back} onClick={onClose}>Back to the map</button></header>
      <Suspense fallback={<p className="muted">Opening the PDF…</p>}><PdfPane url={url} page={page} onPage={setPage} quote={null} scanned={false} target={null} onUseQuote={() => {}} /></Suspense>
    </div>
  )
}

export function LibraryPage() {
  useEffect(() => { document.title = 'Library map · DALIL' }, [])
  return <main className="library-page"><h1>Library map</h1><LibraryMap /></main>
}
