import Graph from 'graphology'
import louvain from 'graphology-communities-louvain'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, message, type Library, type LibraryPaper, type StarText } from './api'
import { Marked } from './Evidence'
import { Light, StarMenu, Years, type Group } from './MapControls'
import { Stars, type Line, type Star, type Topic } from './stars'
import { savePicture } from './Picture'
import { Reader } from './Reader'
import { Upload } from './Upload'

const COLORS = ['#6eb4ff', '#ffbe64', '#ff7d9b', '#5fe1be', '#b496ff', '#ffe07a', '#7fdcf0', '#ff9ae0', '#b4e66e', '#ff9b6e', '#9db0ff', '#e6c8a0']
const GREY = '#9aa3b8'
const KINDS = [['idea', 'Similar ideas'], ['cites', 'Citations'], ['author', 'Same authors']] as const
const SAY = { include: 'Included', screened: 'Passed screening', open: 'Not decided', exclude: 'Excluded' }
type Colour = 'topic' | 'project' | 'decision'

const short = (p: { author: string; year: number | null; title: string }) => [p.author, p.year].filter(Boolean).join(' ') || p.title.slice(0, 30)
const count = (n: number) => `${n} ${n === 1 ? 'paper' : 'papers'}`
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
  const [idea, setIdea] = useState(-1)
  const [menu, setMenu] = useState(false)
  const [sheet, setSheet] = useState(false)
  const [reading, setReading] = useState<{ title: string; url: string } | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const stars = useRef<Stars | null>(null)
  const pick = useRef<(id: string | null) => void>(() => {})
  const load = useCallback(() => api.library(pid).then(setData, (e) => setError(message(e))), [pid])
  useEffect(() => { void load() }, [load])

  const topics = useMemo(() => (data ? topicsOf(data) : { of: [], names: [] }), [data])
  const years = useMemo(() => { const y = data?.papers.map((p) => p.year ?? 0).filter((n) => n > 1900) ?? []; return y.length ? [y.reduce((a, b) => Math.min(a, b)), y.reduce((a, b) => Math.max(a, b))] : [0, 0] }, [data])
  const colourOf = useCallback((i: number) => {
    const p = data!.papers[i]
    if (colour === 'decision') return { include: COLORS[3], screened: COLORS[0], open: COLORS[1], exclude: GREY }[verdict(p)]
    const k = colour === 'project' ? data!.projects.findIndex((x) => x.id === p.in[0].project) : topics.of[i]
    return k < 0 ? GREY : COLORS[k % COLORS.length]
  }, [data, colour, topics])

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
      list.push({ id: m.id, index: n, name: short(m), topic: topics.of[by[0]], hollow: false, ghost: true, mark: false, size: 3 + Math.min(4, m.by.length / 3), color: GREY })
      for (const i of by) lines.push({ source: data.papers[i].id, target: m.id, kind: 'cites', weight: 1 })
    }
    return { stars: list, lines, topics: topics.names.map((name, k) => ({ name, color: colour === 'topic' ? COLORS[k] : GREY })) }
  }, [data, year, only, kinds, ghosts, topics, colourOf, colour])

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
  /** One idea fills the map, or all of them */
  const goTo = (k: number) => {
    setIdea(k)
    setFind('')
    choose(null)
    if (k < 0) stars.current?.all()
    else stars.current?.fly(k)
  }
  const nameOf = (id: string) => { const p = data?.papers.find((x) => x.id === id) ?? data?.missed.find((x) => x.id === id); return p ? short(p) : '' }

  useEffect(() => {
    if (!playing) return
    const t = setInterval(() => setYear((y) => { const next = (y ?? years[1]) + 1; if (next >= years[1]) { setPlaying(false); return null } return next }), 650)
    return () => clearInterval(t)
  }, [playing, years])
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key !== 'Escape') return; if (reading) setReading(null); else if (menu) setMenu(false); else if (sheet) setSheet(false); else if (chosen || from || note || find) { setFind(''); pick.current(null) } else goTo(-1) }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  })

  const lookUp = async () => {
    setBusy(true); setError('')
    try { setData(await api.findCitations(pid)) } catch (e) { setError(message(e)) }
    setBusy(false)
  }
  const flip = (k: string) => setKinds(kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k])
  const split = data?.papers.filter(disagrees).length ?? 0
  const paper = data?.papers.find((p) => p.id === chosen)
  const ghost = data?.missed.find((m) => m.id === chosen)

  const ideas = useMemo(() => {
    const counts = topics.names.map(() => 0)
    for (const s of sky.stars) if (!s.ghost && s.topic >= 0) counts[s.topic]++
    return topics.names.map((name, k) => ({ name, color: COLORS[k], count: counts[k] }))
  }, [topics, sky])
  const dated = useMemo(() => data?.papers.flatMap((p, i) => ((p.year ?? 0) > 1900 ? [{ year: p.year!, color: colourOf(i) }] : [])) ?? [], [data, colourOf])
  const groups: Group[] = data ? [
    { name: 'Lines between papers', items: KINDS.map(([k, name]) => ({ name, on: kinds.includes(k) && (k !== 'cites' || !!data.date), off: k === 'cites' && !data.date ? 'Look up the citations first, under Papers you may have missed' : undefined, run: () => flip(k) })) },
    { name: 'Colour', one: true, items: ([['topic', 'Topic'], ['project', 'Project'], ['decision', 'Decision']] as const).filter(([k]) => !pid || k !== 'project').map(([k, name]) => ({ name, on: colour === k, run: () => setColour(k) })) },
    { name: 'Papers', one: true, items: [
      { name: `All papers (${data.papers.length})`, on: only === 'all', run: () => setOnly('all') },
      { name: `With a PDF (${data.papers.filter((p) => p.pdf).length})`, on: only === 'pdf', run: () => setOnly('pdf') },
      ...(!pid && split > 0 ? [{ name: `Decided differently (${split})`, on: only === 'disagree', run: () => setOnly('disagree') }] : []),
    ] },
    { name: 'More', items: [
      ...(data.missed.length ? [{ name: 'Show missed papers on the map', on: ghosts, run: () => setGhosts(!ghosts) }] : []),
      { name: 'Papers you may have missed', run: () => { setMenu(false); choose(null); setSheet(true) } },
      { name: 'Save as a picture', run: () => { setError(''); void stars.current?.picture().then((p) => savePicture(p, 'library-map')).catch((e) => setError(message(e))) } },
    ] },
  ] : []

  return (
    <div className="library sky" data-ready={ready || undefined}>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p className="muted">Drawing the map…</p>}
      {data && !ready && <div className="blank"><h2>No stars yet</h2><p>Papers appear here after your first search. {pid ? <a href={`#/p/${pid}/search`}>Go to the search</a> : <a href="#/">Start a project</a>}</p></div>}
      {ready && data && (
        <>
          <div className="map" ref={box} role="img" aria-label={`Map of ${data.papers.length} papers. The search box finds the same papers as a list.`} onPointerDown={() => setMenu(false)} />
          <div className="sky-find">
            <label><Light /><input type="search" aria-label="Find a paper or an idea" placeholder="Find a paper or an idea" value={find} onChange={(e) => {
              setFind(e.target.value)
              if (chosen) choose(null)
              if (idea >= 0) { setIdea(-1); stars.current?.all() }
            }} /></label>
            {text.length > 1 && !chosen && (
              <ul>
                {topics.names.map((name, k) => name.toLowerCase().includes(text) && <li key={name}><button style={{ color: COLORS[k] }} onClick={() => goTo(k)}><Light color={COLORS[k]} />{name}</button></li>)}
                <li className="count" role="status">{count(matches.length)}</li>
                {matches.slice(0, 30).map((p) => <li key={p.id}><button onClick={() => choose(p.id)}><Light color={colourOf(data.papers.indexOf(p))} /><span>{p.title}</span><small>{p.year}</small></button></li>)}
              </ul>
            )}
          </div>
          <StarMenu ideas={ideas} idea={idea} total={data.papers.length} groups={groups} open={menu} setOpen={setMenu} onIdea={goTo}
            help={`Drag to turn the map, scroll to zoom, and hold Shift to move it. Faint stars are excluded.${split > 0 ? ' White ring: included in one project, excluded in another.' : ''}${data.missed.length > 0 ? ' Dashed: papers you may have missed.' : ''}`} />
          {years[1] > years[0] && <Years papers={dated} from={years[0]} to={years[1]} year={year ?? years[1]} playing={playing}
            onYear={(y) => { setPlaying(false); setYear(y >= years[1] ? null : y) }} onPlay={() => { if (!playing && !year) setYear(years[0]); setPlaying(!playing) }} />}
          {(from || note) && <p className="map-note" role="status">{from ? `Now press the paper you want to connect with ${nameOf(from)}.` : note} <button className="link" onClick={() => choose(null)}>Close</button></p>}
          {sheet && (
            <section className="map-sheet" aria-label="Papers you may have missed">
              <button className="link close" aria-label="Close" onClick={() => setSheet(false)}>×</button>
              <h2>Papers you may have missed</h2>
              {!data.date && <p>DALIL can look up who cites whom, draw those lines, and show papers that many of yours cite but your searches did not find. Only DOIs and PubMed numbers are sent, to OpenAlex.</p>}
              {data.date && !data.missed.length && <p className="muted">No other paper is cited by several of the papers that passed screening.</p>}
              {data.missed.length > 0 && <><p className="muted">Several papers that passed screening cite these, but they are not in {pid ? 'this project' : 'your library'}. Check if they fit your question.</p>
                <ul className="names">{data.missed.map((m) => <li key={m.id}><button className="link" onClick={() => { setSheet(false); setGhosts(true); setOnly('all'); setYear(null); setFind(''); setTimeout(() => choose(m.id), 60) }}>{m.title}</button> <span className="muted">{m.year} · cited by {m.by.length}{m.review ? ' · a review' : ''}</span></li>)}</ul></>}
              {data.unknown > 0 && data.date && <p className="muted">OpenAlex does not know {data.unknown} of the papers.</p>}
              {(data.new > 0 || !data.date) && <div><button className={data.date ? undefined : 'primary'} disabled={busy} onClick={() => void lookUp()}>{busy ? 'Looking up the citations…' : data.date ? `Look up ${data.new} new ${data.new === 1 ? 'paper' : 'papers'}` : 'Find the citations'}</button></div>}
            </section>
          )}
          {(paper || ghost) && <Card key={chosen} data={data} paper={paper} ghost={ghost} stars={stars.current} links={stars.current?.neighbours(chosen!).size ?? 0} colour={paper ? colourOf(data.papers.indexOf(paper)) : GREY}
            onClose={() => choose(null)} onRead={setReading} onConnect={() => { setFrom(chosen); setChosen(null) }} onChanged={() => void load()} />}
        </>
      )}
      {reading && <Reader {...reading} back="Back to the map" onClose={() => setReading(null)} />}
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
  const [added, setAdded] = useState<{ id: string | null; pdf: boolean } | null>(null)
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
  const own = paper?.pdf && at.find((i) => i.project === paper.pdf!.project)
  const home = at.find((i) => i.verdict !== 'exclude') ?? at[0]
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
        {own && <Upload icon keep label="Change the PDF" pid={own.project} studyId={own.id} onDone={onChanged} />}
        {paper && !paper.pdf && <Upload primary keep label="Add the PDF" pid={home!.project} studyId={home!.id} onDone={onChanged} />}
        {links > 0 && <button onClick={onConnect}>Connect to…</button>}
        {link && <a className="button" href={link} target="_blank" rel="noreferrer">Website</a>}
      </div>
      {ghost && (added ? <><p role="status">Added{added.pdf ? ' with its PDF' : ''}. It waits for screening in {title(to)}.</p>{added.id && !added.pdf && <Upload primary keep label="Add its PDF now" pid={to} studyId={added.id} onDone={() => setAdded({ ...added, pdf: true })} />}</> : (
        <div className="row">
          {data.projects.length > 1 && <select aria-label="Project to add it to" value={to} onChange={(e) => setTo(e.target.value)}>{data.projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}</select>}
          <button className="primary" onClick={async () => { try { setAdded({ ...(await api.addMissed(to, ghost.id)), pdf: false }) } catch (e) { setError(message(e)) } }}>Add to {data.projects.length > 1 ? 'this project' : 'the project'}</button>
        </div>
      ))}
    </section>
  )
}

export function LibraryPage() {
  useEffect(() => { document.title = 'Library map · DALIL' }, [])
  return <main className="sky-page" aria-label="Library map"><LibraryMap /></main>
}
