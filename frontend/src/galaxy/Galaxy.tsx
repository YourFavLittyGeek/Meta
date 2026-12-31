import '@fontsource/michroma/latin-400.css'
import '@fontsource/share-tech-mono/latin-400.css'
import '@fontsource/host-grotesk/latin-300.css'
import '@fontsource/host-grotesk/latin-500.css'
import './galaxy.css'
import './labs/labs.css'
import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type MouseEvent } from 'react'
import { flushSync } from 'react-dom'
import { BoardView } from './boards'
import { labOf } from './labs'
import { LabPage, LabsPage } from './LabPage'
import { PathPage, PathsPage, ProgressPage, ReviewPage, SearchPage } from './Learn'
import { labsFor, MarkOf, nextUp, picture, Tabs, tint, useProgress } from './parts'
import { PATHS } from './paths'
import { PARTS, PLANETS, type Planet } from './planets'
import { answered, complete, due, lastPlace, practised, saw, share } from './progress'
import { lessonsOf, type Beat, type Lesson } from './read'
import { calm, fly, Globe, Meteors, ringInFront } from './sky'
import stars from './art/stars.webp'

const phone = () => matchMedia('(max-width: 860px)').matches

/** Signs flicker and lock into the letters, as if a machine writes the name */
function Written({ text }: { text: string }) {
  const [at, setAt] = useState(calm() ? text.length : 0)
  useEffect(() => {
    if (calm()) return
    let n = 0
    const timer = setInterval(() => { n += 0.34; setAt(n); if (n >= text.length) clearInterval(timer) }, 45)
    return () => clearInterval(timer)
  }, [text])
  const odd = 'アカサタナハマヤラワ0189'
  return <span role="img" aria-label={text}><span aria-hidden="true">{[...text].map((c, i) => (i < at ? c : i < at + 3 ? <i key={i}>{odd[Math.floor(Math.random() * odd.length)]}</i> : ''))}</span></span>
}

// Where each planet stands when all are seen at once: percent of the width, percent of the height, percent of the width as size
const FAR = (() => {
  const wide = (p: Planet) => p.far * (p.id === 'saturn' ? 1.8 : 1) // room for its rings
  const room = (1600 - 130 - PLANETS.reduce((s, p) => s + wide(p), 0)) / 15
  let x = 65
  return PLANETS.map((p, i) => { const at = x + wide(p) / 2; x += wide(p) + room; return [at / 16, 47 + 5 * Math.sin((i / 15) * 6.283), p.far / 16] })
})()

function Sky() {
  const [near, setNear] = useState(phone() ? 1 : 0), [dive, setDive] = useState<CSSProperties | null>(null)
  const view = useRef<HTMLDivElement>(null), { done } = useProgress(), last = lastPlace(), next = nextUp(), again = due().length
  useEffect(() => { document.title = 'Stats Galaxy · Murph' }, [])
  // A mouse wheel moves along the line of planets
  useEffect(() => {
    const el = view.current!
    const wheel = (e: WheelEvent) => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { el.scrollLeft += e.deltaY; e.preventDefault() } }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [])
  // The stars are far behind the planets, so they pass by more slowly
  const back = useRef<HTMLDivElement>(null)
  const slide = () => {
    const el = view.current!
    if (back.current) back.current.style.transform = `translateX(${-el.scrollLeft * 0.35}px)`
    if (!near) return
    // The name of the part follows the planets that you see
    const x = ((el.scrollLeft + el.clientWidth * 0.35) / el.clientHeight) * 1000, here = PLANETS.reduce((a, p) => (Math.abs(p.near[0] - x) < Math.abs(a.near[0] - x) ? p : a)).part
    if (here !== near) setNear(here)
  }
  // Fly into a part, or back out to see all
  const go = (part: number) => {
    if (part === near) return
    const mine = PLANETS.map((p, i) => [p, FAR[i][0]] as const).filter(([p]) => p.part === (part || near)).map(([, x]) => x), mid = mine.reduce((s, x) => s + x, 0) / mine.length
    fly(part > near ? 'in' : 'out', () => {
      flushSync(() => setNear(part))
      const el = view.current
      if (el) { el.scrollLeft = part ? ((Math.min(...PLANETS.filter((p) => p.part === part).map((p) => p.near[0] - p.near[2] / 2)) - 60) / 1000) * el.clientHeight : 0 }
    }, near && part ? [part > near ? 75 : 25, 47] : [mid, 47])
  }
  // One part back or on, with the arrows on the screen or on the keyboard. A phone doesn't show all planets at once.
  const least = phone() ? 1 : 0, step = (by: number) => { const to = near + by; if (!dive && to >= least && to <= PARTS.length) go(to) }
  const keys = useRef(step); keys.current = step
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if ((e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || (e.target as HTMLElement).closest?.('input, textarea, select, [contenteditable]')) return; e.preventDefault(); keys.current(e.key === 'ArrowRight' ? 1 : -1) }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [])
  const nameOf = (part: number) => (part ? PARTS[part - 1][0] : 'All planets')
  const enter = (e: MouseEvent, p: Planet) => {
    if (calm() || e.metaKey || e.ctrlKey) return
    e.preventDefault()
    const box = view.current!.getBoundingClientRect(), it = (e.currentTarget as HTMLElement).querySelector('img')!.getBoundingClientRect(), x = it.left + it.width / 2 - box.left, y = it.top + it.height / 2 - box.top
    const k = (1.7 * Math.max(box.width, box.height)) / it.height
    setDive({ transformOrigin: `${x}px ${y}px`, transform: `translate(${box.width / 2 - x}px, ${box.height / 2 - y}px) scale(${k})` })
    setTimeout(() => { location.hash = `#/galaxy/${p.id}` }, 850)
  }
  return (
    <main className="galaxy g-sky" data-dive={dive ? '' : undefined}>
      <header><h1>Stats Galaxy</h1><p>{near ? <>{PARTS[near - 1][0]}<span>. {PARTS[near - 1][1]}</span></> : `16 planets, ${PLANETS.reduce((n, p) => n + p.lessons, 0)} lessons${done.size ? `, ${done.size} done` : ''}`}</p></header>
      <div className="sky-tools"><Tabs at="" /></div>
      <div className="sky-next">{again > 0 && <a className="pill" href="#/galaxy/review">Review {again} {again === 1 ? 'question' : 'questions'}</a>}<a className="pill lead" href={next.href}>{last ? 'Go on' : 'Start here'}: {next.name}</a></div>
      <div className="g-back" aria-hidden="true"><div ref={back}><img className="stars" src={stars} alt="" /></div></div>
      <Meteors box={view} />
      <div className="line-view" ref={view} data-near={near ? '' : undefined} onScroll={slide}>
        <div className="line-in" style={dive ?? undefined}>
          {PLANETS.map((p, i) => {
            const [x, y, s] = near ? [p.near[0] / 64, p.near[1] / 10, p.near[2] / 64] : FAR[i], grow = p.id === 'saturn' ? 2.5 : 1.2
            const here = [...done].filter((d) => d.startsWith(`${p.id}/`)).length
            return (
              <a key={p.id} className="planet" href={`#/galaxy/${p.id}`} style={{ left: `${x}%`, top: `${y}%`, width: `${s}%`, ...tint(p) }} data-up={(!near && i % 2 === 1) || undefined} onClick={(e) => enter(e, p)}>
                <i className="ball" style={{ width: `${grow * 100}%` }}><img src={picture(p.id)} alt="" /><Globe id={p.id} />{p.id === 'saturn' && <img src={ringInFront} alt="" />}</i>
                <span><b>{p.name}</b><em>{p.topic}</em><small>{here ? `${here} of ${p.lessons} done` : `${p.lessons} lessons`}</small></span>
              </a>
            )
          })}
        </div>
      </div>
      {near > least && <button type="button" className="g-arrow" data-to="back" title={nameOf(near - 1)} aria-label={`Back: ${nameOf(near - 1)}`} onClick={() => step(-1)}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 4 7 12l8 8" /></svg></button>}
      {near < PARTS.length && <button type="button" className="g-arrow" data-to="on" title={nameOf(near + 1)} aria-label={`On: ${nameOf(near + 1)}`} onClick={() => step(1)}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 4 8 8-8 8" /></svg></button>}
      <nav className="parts" aria-label="Parts of the course">
        <button type="button" className="g-all" aria-pressed={!near} onClick={() => go(0)}>All</button>
        {PARTS.map(([book, about], i) => <button key={book} type="button" aria-pressed={near === i + 1} onClick={() => go(i + 1)}><b>{book}</b><span>{about}</span></button>)}
      </nav>
    </main>
  )
}

function useLessons(id: string) {
  const [all, setAll] = useState<Lesson[] | null>(null)
  useEffect(() => { let here = true; setAll(null); lessonsOf(id).then((l) => here && setAll(l), () => here && setAll([])); return () => { here = false } }, [id])
  return all
}

function World({ planet: p }: { planet: Planet }) {
  const all = useLessons(p.id), { done } = useProgress(), labs = labsFor(p.id), first = all?.findIndex((_, i) => !done.has(`${p.id}/${i + 1}`)) ?? 0, start = Math.max(0, first), at = PLANETS.indexOf(p)
  useEffect(() => { document.title = `${p.name}: ${p.topic} · Murph` }, [p])
  return (
    <main className="galaxy world" style={tint(p)}>
      <img className="land" src={picture(`world-${p.id}`)} alt="" />
      <div className="back"><a className="pill" href="#/galaxy">‹ All planets</a></div>
      <div className="title"><h1><Written key={p.id} text={p.name} /></h1><h2>{p.topic}</h2><p>{p.fact}</p></div>
      <section className="list">
        <h2>{p.lessons} lessons</h2><p>{PARTS[p.part - 1][0]}. {PARTS[p.part - 1][1]}</p><p>Most trials and numbers in the lessons are made up, to learn with. They aren’t medical advice.</p>
        <ol>{all?.map((l, i) => <li key={l.title}><a href={`#/galaxy/${p.id}/${i + 1}`} data-next={i === start || undefined}><b>{i + 1}</b><span>{l.title}</span>{i === start && !done.has(`${p.id}/${i + 1}`) && <small>{i ? 'go on here' : 'start here'}</small>}<MarkOf id={`${p.id}/${i + 1}`} /></a></li>)}</ol>
        {labs.length > 0 && <><h2>{labs.length === 1 ? 'Lab' : 'Labs'}</h2><p>Change the numbers yourself.</p><ul>{labs.map((l) => <li key={l.id}><a href={`#/galaxy/lab/${l.id}`}><b aria-hidden="true">◆</b><span>{l.name}</span><MarkOf id={`lab/${l.id}`} /></a></li>)}</ul></>}
        <div className="go"><a className="pill lead" href={`#/galaxy/${p.id}/${start + 1}`}>Start lesson {start + 1}</a>{PLANETS[at + 1] && <a className="quiet-link" href={`#/galaxy/${PLANETS[at + 1].id}`}>Next planet: {PLANETS[at + 1].name}</a>}</div>
      </section>
    </main>
  )
}

/** **Bold** words can be tapped to light up the board again, and (brackets) explain a word */
function Text({ text, onLight }: { text: string; onLight?: () => void }) {
  return <>{text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|\([^()]*\))/).map((s, i) =>
    s.startsWith('**') ? (onLight ? <span key={i} role="button" tabIndex={0} className="point" onClick={onLight} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onLight() } }}>{s.slice(2, -2)}</span> : <b key={i}>{s.slice(2, -2)}</b>)
      : s.startsWith('*') && s.length > 2 ? <em key={i}>{s.slice(1, -1)}</em> : s.startsWith('(') ? <span key={i} className="g-means">{s}</span> : <Fragment key={i}>{s}</Fragment>)}</>
}

/** The answers in an order that is not always the same as in the file, but the same each time */
const mix = (beat: Beat) => { const n = beat.text.length % beat.ask!.length; return [...beat.ask!.slice(n), ...beat.ask!.slice(0, n)] }

function Play({ planet: p, lesson, n, next }: { planet: Planet; lesson: Lesson; n: number; next: string | null }) {
  const beats = useMemo(() => lesson.parts.flatMap((part, part_) => part.beats.map((b, i) => ({ ...b, part: part.name, at: part_, first: i === 0 }))), [lesson])
  const [at, setAt] = useState(0), [light, setLight] = useState(beats[0]?.light ?? ''), [did, setDid] = useState(false), [tried, setTried] = useState<number[]>([])
  const talk = useRef<HTMLDivElement>(null), now = beats[at], end = at === beats.length - 1, right = !!now?.ask && tried.some((i) => mix(now)[i].right)
  const ready = now?.ask ? right : !now?.act || did
  useEffect(() => { talk.current?.scrollTo({ top: 1e6 }) }, [at, tried])
  const id = `${p.id}/${n}`, asks = beats.filter((b) => b.ask), lab = labsFor(p.id, n)[0]
  useEffect(() => { if (end && ready) complete(id, asks.length) }, [end, ready, id, asks.length])
  useEffect(() => { saw(id) }, [id])
  useEffect(() => { if (did) practised(id) }, [did, id])
  if (!now) return null
  const go = (to: number) => { setAt(to); setLight(beats[to].light); setDid(false); setTried([]) }
  const from = beats.findIndex((b) => b.at === now.at), board = now.board
  const boardKey = beats.findIndex((b) => b.board === board)
  return (
    <main className="galaxy g-lesson" style={tint(p)}>
      <img className="land" src={picture(`world-${p.id}`)} alt="" />
      <section className="g-talk">
        <header><a href={`#/galaxy/${p.id}`} aria-label={`Back to ${p.name}`}>‹ {p.name}</a><h1>{n}. {lesson.title}</h1></header>
        <nav className="path" aria-label="Parts of this lesson">{lesson.parts.map((part, i) => <button key={part.name} type="button" title={part.name} aria-label={part.name} aria-current={i === now.at ? 'step' : undefined} data-past={i < now.at || undefined} onClick={() => go(beats.findIndex((b) => b.at === i))} />)}</nav>
        <p className="g-where">{now.part}</p>
        <div className="say" ref={talk} aria-live="polite">
          {beats.slice(from, at + 1).map((b, i) => <div key={from + i} className="msg" data-old={from + i < at || undefined} data-act={b.act || undefined}><Text text={b.text} onLight={b.light ? () => setLight(b.light) : undefined} /></div>)}
          {now.ask && tried.map((i) => { const a = mix(now)[i]; return <Fragment key={i}><div className="msg you">{a.text}</div><div className="msg" data-right={a.right || undefined}><Text text={a.why} /></div></Fragment> })}
        </div>
        <div className="do">
          {now.ask && !right ? mix(now).map((a, i) => <button key={a.text} type="button" className="answer" disabled={tried.includes(i)} onClick={() => { if (!tried.length) answered(`${id}?q${asks.indexOf(now) + 1}`, a.right); setTried([...tried, i]) }}>{a.text}</button>)
            : end ? <>{next ? <a className="pill lead" href={next}>Next lesson</a> : null}{lab && <a className="pill" href={`#/galaxy/lab/${lab.id}`}>Try it in the lab</a>}<a className={next ? 'pill' : 'pill lead'} href={`#/galaxy/${p.id}`}>All lessons of {p.name}</a></>
              : <><button type="button" className={ready ? 'pill lead' : 'pill'} onClick={() => go(at + 1)}>{ready ? (beats[at + 1].at !== now.at ? `Go on: ${beats[at + 1].part}` : 'Next') : 'Skip this'}</button>{at > 0 && <button type="button" className="pill g-plain" onClick={() => go(at - 1)}>Back</button>}</>}
        </div>
      </section>
      <section className="board" aria-label="Board">{board ? <BoardView key={boardKey} board={board} light={light} done={() => { setDid(true); setLight('') }} /> : <p className="hello">{lesson.title}</p>}</section>
    </main>
  )
}

function LessonPage({ planet: p, n }: { planet: Planet; n: number }) {
  const all = useLessons(p.id), lesson = all?.[n - 1], after = PLANETS[PLANETS.indexOf(p) + 1]
  useEffect(() => { if (lesson) document.title = `${lesson.title} · Murph` }, [lesson])
  if (!all) return <main className="galaxy" />
  if (!lesson) return <World planet={p} />
  return <Play key={`${p.id}/${n}`} planet={p} lesson={lesson} n={n} next={n < all.length ? `#/galaxy/${p.id}/${n + 1}` : after ? `#/galaxy/${after.id}` : null} />
}

type Route = { planet: string | null; lesson: string | null; more: string | null }
/** How deep a page lies: all planets, one planet or a list, one lesson or lab */
const deep = (r: Route) => (r.lesson ? 2 : r.planet ? 1 : 0)
export function GalaxyPage({ planet: a, lesson: b, more: c }: Route) {
  const [{ planet, lesson, more }, setShown] = useState<Route>({ planet: a, lesson: b, more: c })
  useEffect(() => { void share(true) }, [])
  // The camera flies in to the next page, and out again on the way back
  useLayoutEffect(() => {
    if (a === planet && b === lesson && c === more) return
    const to = { planet: a, lesson: b, more: c }, change = () => setShown(to)
    if (a === 'lab' && planet === 'lab' && b === lesson) return change() // the next experiment on the same page
    fly(deep(to) < deep({ planet, lesson, more }) ? 'out' : 'in', change)
  }, [a, b, c]) // eslint-disable-line react-hooks/exhaustive-deps
  const p = PLANETS.find((q) => q.id === planet), lab = planet === 'lab' ? labOf(lesson ?? '') : undefined, path = planet === 'paths' ? PATHS.find((q) => q.id === lesson) : undefined
  if (planet === 'lab' && lab) return <LabPage key={lab.id} info={lab} exp={more} />
  if (path) return <PathPage key={path.id} path={path} step={+(more ?? 0)} />
  if (planet === 'labs' || planet === 'lab') return <LabsPage />
  if (planet === 'paths') return <PathsPage />
  if (planet === 'progress') return <ProgressPage />
  if (planet === 'review') return <ReviewPage />
  if (planet === 'search') return <SearchPage />
  return !p ? <Sky /> : lesson ? <LessonPage planet={p} n={+lesson} /> : <World key={p.id} planet={p} />
}
