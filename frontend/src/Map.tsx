import ForceGraph from 'force-graph'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, message, type StarMap } from './api'
import type { ViewProps } from './Workspace'

type Verdict = StarMap['papers'][number]['verdict']
type Kind = StarMap['hubs'][number]['kind']
interface Star { id: string; label: string; kind: 'paper' | Kind; verdict?: Verdict; size: number; x?: number; y?: number }
interface Line { source: string | Star; target: string | Star; cites: boolean }

const VERDICTS: [Verdict, string][] = [['include', 'Included'], ['screened', 'Passed screening'], ['open', 'Not decided'], ['exclude', 'Excluded']]
const KINDS: [Kind, string][] = [['author', 'Authors'], ['word', 'Words'], ['outcome', 'Outcomes'], ['journal', 'Journals']]
const end = (x: string | Star) => (typeof x === 'string' ? x : x.id)

/** Every paper is a star. Lines show who cites whom and what papers share. */
export function StarMapView({ project, open: _, panel }: ViewProps) {
  const [data, setData] = useState<StarMap | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [kinds, setKinds] = useState<Kind[]>(['author'])
  const [cites, setCites] = useState(true)
  const [hidden, setHidden] = useState<Verdict[]>([])
  const [find, setFind] = useState('')
  const [chosen, setChosen] = useState<string | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const graph = useRef<ForceGraph<Star, Line> | null>(null)
  const look = useRef({ hover: null as string | null, chosen: null as string | null, near: new Set<string>(), found: new Set<string>(), searching: false })
  const pid = project.id
  useEffect(() => { api.map(pid).then(setData, (e) => setError(message(e))) }, [pid])

  const { nodes, links, near } = useMemo(() => {
    const papers = data?.papers.filter((p) => !hidden.includes(p.verdict)) ?? []
    const here = new Set(papers.map((p) => p.id))
    const links: Line[] = cites ? (data?.citations?.links ?? []).filter(([a, b]) => here.has(a) && here.has(b)).map(([a, b]) => ({ source: a, target: b, cites: true })) : []
    const hubs: Star[] = []
    for (const h of data?.hubs ?? []) {
      const mine = h.papers.filter((p) => here.has(p))
      if (!kinds.includes(h.kind) || mine.length < 2) continue
      const id = `${h.kind}:${h.name}`
      hubs.push({ id, label: h.name, kind: h.kind, size: 1.5 + Math.sqrt(mine.length) * 0.6 })
      links.push(...mine.map((p) => ({ source: id, target: p, cites: false })))
    }
    const near = new Map<string, Set<string>>()
    const cited = new Map<string, number>()
    for (const l of links) {
      const [a, b] = [end(l.source), end(l.target)]
      near.set(a, (near.get(a) ?? new Set()).add(b))
      near.set(b, (near.get(b) ?? new Set()).add(a))
      if (l.cites) cited.set(b, (cited.get(b) ?? 0) + 1)
    }
    const nodes: Star[] = [...papers.map((p): Star => ({ id: p.id, label: [p.short, p.year].filter(Boolean).join(' ') || p.title.slice(0, 30), kind: 'paper', verdict: p.verdict, size: 2.6 + Math.sqrt(cited.get(p.id) ?? 0) * 1.3 })), ...hubs]
    return { nodes, links, near }
  }, [data, kinds, cites, hidden])

  // The drawing is made once, and then only gets new stars
  const ready = !!data?.papers.length
  useEffect(() => {
    const el = box.current
    if (!ready || !el) return
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    const css = () => getComputedStyle(document.documentElement)
    const color = (name: string) => css().getPropertyValue(name).trim()
    let paint = { ink: '', soft: '', line: '', yes: '', no: '', maybe: '', panel: '' }
    const read = () => { paint = { ink: color('--ink'), soft: color('--soft'), line: `${color('--soft')}48`, yes: color('--yes-ink'), no: color('--no-ink'), maybe: color('--maybe-ink'), panel: color('--panel') } }
    read()
    const g = new ForceGraph<Star, Line>(el)
      .backgroundColor('rgba(0,0,0,0)').nodeId('id').nodeVal((n) => n.size ** 2 / 8).nodeLabel(() => '').autoPauseRedraw(false).minZoom(0.2).maxZoom(8)
      .linkColor((l) => {
        const at = look.current.hover ?? look.current.chosen
        return at && (end(l.source) === at || end(l.target) === at) ? paint.ink : paint.line
      })
      .linkWidth((l) => { const at = look.current.hover ?? look.current.chosen; return at && (end(l.source) === at || end(l.target) === at) ? 1.2 : 0.6 })
      .linkDirectionalArrowLength((l) => (l.cites ? 2.5 : 0)).linkDirectionalArrowRelPos(1)
      .nodeCanvasObject((n, ctx, scale) => {
        const { hover, chosen, near, found, searching } = look.current
        const at = hover ?? chosen
        const lit = searching ? found.has(n.id) : !at || at === n.id || near.has(n.id)
        ctx.globalAlpha = lit ? 1 : 0.15
        ctx.beginPath()
        ctx.arc(n.x!, n.y!, n.size, 0, 2 * Math.PI)
        const fill = n.kind !== 'paper' ? paint.soft : { include: paint.yes, screened: paint.maybe, open: paint.ink, exclude: paint.no }[n.verdict!]
        if (n.kind === 'paper' && n.verdict !== 'exclude') { ctx.fillStyle = fill; ctx.fill() } else { ctx.fillStyle = paint.panel; ctx.fill(); ctx.strokeStyle = fill; ctx.lineWidth = 0.8; ctx.stroke() }
        if (n.id === chosen) { ctx.beginPath(); ctx.arc(n.x!, n.y!, n.size + 2, 0, 2 * Math.PI); ctx.strokeStyle = paint.ink; ctx.lineWidth = 1; ctx.stroke() }
        ctx.globalAlpha = 1
      })
      // Names come last, the most important first, and only where there is room
      .onRenderFramePost((ctx, scale) => {
        const { hover, chosen, near, found, searching } = look.current
        const at = hover ?? chosen
        const weight = (n: Star) => (n.id === at ? 1000 : 0) + (n.verdict === 'include' ? 3 : 0) + n.size
        const wanted = g.graphData().nodes.filter((n) => (searching ? found.has(n.id) : at ? at === n.id || near.has(n.id) : scale > 1.4 || n.size > 5.5))
        const taken: number[][] = []
        ctx.font = `${12 / scale}px "IBM Plex Sans", sans-serif`
        ctx.textAlign = 'center'
        for (const n of wanted.sort((a, b) => weight(b) - weight(a))) {
          const text = n.label.slice(0, 34)
          const half = ctx.measureText(text).width / 2 + 3 / scale
          const y = n.y! + n.size + 13 / scale
          const box = [n.x! - half, y - 12 / scale, n.x! + half, y + 4 / scale]
          if (taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue
          taken.push(box)
          ctx.fillStyle = n.kind === 'paper' ? paint.ink : paint.soft
          ctx.fillText(text, n.x!, y)
        }
      })
      .onNodeHover((n) => { look.current.hover = n?.id ?? null; el.style.cursor = n ? 'pointer' : '' })
      .onNodeClick((n) => setChosen(n.id)).onBackgroundClick(() => setChosen(null))
    g.d3Force('charge')?.strength(-38)
    // A light pull to the middle keeps papers without lines on the map
    let stars: (Star & { vx?: number; vy?: number })[] = []
    const pull = (alpha: number) => { for (const n of stars) { n.vx! -= n.x! * 0.07 * alpha; n.vy! -= n.y! * 0.12 * alpha } }
    pull.initialize = (all: Star[]) => { stars = all }
    g.d3Force('pull', pull)
    if (calm) g.warmupTicks(150).cooldownTicks(1)
    graph.current = g
    // The whole map stays in view while the stars find their places, until someone moves it
    let moved = false
    const stop = () => { moved = true }
    const fit = () => { if (!moved) g.zoomToFit(0, 45) }
    el.addEventListener('pointerdown', stop)
    el.addEventListener('wheel', stop, { passive: true })
    g.onEngineTick(fit).onEngineStop(fit).cooldownTime(6000)
    const size = new ResizeObserver(() => { g.width(el.clientWidth); g.height(el.clientHeight); fit() })
    size.observe(el)
    const theme = new MutationObserver(read)
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => { el.removeEventListener('pointerdown', stop); el.removeEventListener('wheel', stop); size.disconnect(); theme.disconnect(); g._destructor(); graph.current = null }
  }, [ready])

  useEffect(() => {
    const g = graph.current
    if (!g) return
    const before = new Map(g.graphData().nodes.map((n) => [n.id, n]))
    g.graphData({ nodes: nodes.map((n) => { const b = before.get(n.id); return b ? Object.assign(b, n) : { ...n } }), links: links.map((l) => ({ ...l })) })
  }, [nodes, links, ready])

  const text = find.trim().toLowerCase()
  const matches = text.length > 1 ? (data?.papers ?? []).filter((p) => `${p.title} ${p.author} ${p.year}`.toLowerCase().includes(text)) : []
  useEffect(() => {
    const l = look.current
    l.chosen = chosen
    l.searching = text.length > 1
    l.found = new Set(matches.map((m) => m.id))
  })
  // What is next to the star under the pointer has to be known while drawing
  useEffect(() => {
    graph.current?.onNodeHover((n) => {
      look.current.hover = n?.id ?? null
      look.current.near = near.get(n?.id ?? chosen ?? '') ?? new Set()
      if (box.current) box.current.style.cursor = n ? 'pointer' : ''
    })
    look.current.near = near.get(chosen ?? '') ?? new Set()
  }, [near, chosen, ready])

  const load = async () => {
    setBusy(true)
    setError('')
    try { setData(await api.findCitations(pid)) } catch (e) { setError(message(e)) }
    setBusy(false)
  }
  const flip = <T,>(all: T[], x: T) => (all.includes(x) ? all.filter((y) => y !== x) : [...all, x])
  const paper = data?.papers.find((p) => p.id === chosen)
  const hub = data?.hubs.find((h) => `${h.kind}:${h.name}` === chosen)
  const c = data?.citations
  const name = (id: string) => data?.papers.find((p) => p.id === id)
  const list = (ids: string[]) => (
    <ul className="names">{ids.map((id) => name(id)).filter((p) => !!p).map((p) => <li key={p.id}><button className="link" onClick={() => setChosen(p.id)}>{p.title}</button> <span className="muted">{p.year}</span></li>)}</ul>
  )
  const refs = paper && c ? c.links.filter(([a]) => a === paper.id).map(([, b]) => b) : []
  const by = paper && c ? c.links.filter(([, b]) => b === paper.id).map(([a]) => a) : []
  return (
    <div className="columns">
      <main className="map-page">
        {error && <p className="error" role="alert">{error}</p>}
        {!data && !error && <p className="muted">Loading…</p>}
        {data && !data.papers.length && <div className="blank"><h2>No stars yet</h2><p>Papers appear here after your search. <a href={`#/p/${pid}/search`}>Go to the search</a></p></div>}
        {ready && (
          <>
            <div className="map-bar">
              <input type="search" aria-label="Find a paper on the map" placeholder="Find a paper" value={find} onChange={(e) => setFind(e.target.value)} />
              <div className="row" role="group" aria-label="Lines">
                {c && <button aria-pressed={cites} onClick={() => setCites(!cites)}>Citations</button>}
                {KINDS.filter(([k]) => data.hubs.some((h) => h.kind === k)).map(([k, label]) => <button key={k} aria-pressed={kinds.includes(k)} onClick={() => setKinds(flip(kinds, k))}>{label}</button>)}
              </div>
            </div>
            <div className="map" ref={box} role="img" aria-label={`Map of ${nodes.filter((n) => n.kind === 'paper').length} papers with ${links.length} lines. The same papers can be found with the search box.`} />
            <div className="map-key" role="group" aria-label="Papers to show">
              {VERDICTS.map(([v, label]) => {
                const n = data.papers.filter((p) => p.verdict === v).length
                return n > 0 && <button key={v} aria-pressed={!hidden.includes(v)} data-star={v} onClick={() => setHidden(flip(hidden, v))}><i />{label} ({n})</button>
              })}
            </div>
            {text.length > 1 && <section><p className="muted">{matches.length} found</p>{list(matches.slice(0, 12).map((m) => m.id))}</section>}
            {paper && (
              <section className="ask" aria-live="polite">
                <h2>{paper.title}</h2>
                <p className="muted">{[paper.author, paper.year, VERDICTS.find(([v]) => v === paper.verdict)?.[1]].filter(Boolean).join(' · ')}</p>
                <div className="row"><a className="button" href={`#/p/${pid}/screen/${paper.id}`}>Open this paper</a><button onClick={() => setChosen(null)}>Close</button></div>
                {refs.length > 0 && <><h3>It cites</h3>{list(refs)}</>}
                {by.length > 0 && <><h3>Cited by</h3>{list(by)}</>}
              </section>
            )}
            {hub && <section className="ask" aria-live="polite"><h2>{hub.name}</h2><p className="muted">{hub.papers.length} papers share this {hub.kind}{hub.kind === 'author' ? ' name' : ''}</p>{list(hub.papers)}</section>}
            <section>
              <h2>Papers you may have missed</h2>
              {!c && <p>DALIL can look up who cites whom, draw the lines, and show papers that many of yours cite but your search did not find. It sends only the DOIs and PubMed numbers to OpenAlex.</p>}
              {c && !c.missed.length && <p className="muted">No other paper is cited by several of the papers that passed screening.</p>}
              {c && c.missed.length > 0 && (
                <>
                  <p className="muted">Cited by several papers that passed screening, but not in your search results. Check if they fit your question.</p>
                  <ul className="options">{c.missed.map((m) => (
                    <li key={m.title}><strong>{m.title}</strong> <span className="muted">{m.year}</span><p className="muted">Cited by {m.count} of your papers{m.review ? ' · a review' : ''}{m.doi && <> · <a href={`https://doi.org/${encodeURI(m.doi)}`} target="_blank" rel="noreferrer">Open the paper</a></>}</p></li>
                  ))}</ul>
                </>
              )}
              {c && c.unknown > 0 && <p className="muted">OpenAlex does not know {c.unknown} of the papers.</p>}
              <div><button className={c ? undefined : 'primary'} disabled={busy} onClick={() => void load()}>{busy ? 'Looking up the citations…' : c ? (c.new ? `Look again, ${c.new} new papers` : 'Look again') : 'Find the citations'}</button></div>
            </section>
          </>
        )}
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
