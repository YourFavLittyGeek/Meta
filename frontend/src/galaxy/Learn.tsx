/** Pathways, progress, review and search */
import { useEffect, useMemo, useState } from 'react'
import { BoardView } from './boards'
import { LABS, labOf } from './labs'
import { Question, Rich, type Ask } from './labs/kit'
import { PATHS, type Path } from './paths'
import { PLANETS, PLOTS } from './planets'
import { complete, due, level, LEVELS, practised, saw, wrong, type Level } from './progress'
import { lessonsOf, type Beat, type Lesson } from './read'
import { Mark, nextUp, Page, placeOf, useInView, useProgress } from './parts'

export function PathsPage() {
  const { done } = useProgress()
  return <Page at="paths" title="Pathways" sub="A pathway follows one research project from the first question to the last sentence. You decide at every step."><ul className="g-tiles">{PATHS.map((p) => { const n = p.steps.filter((_, i) => done.has(`path/${p.id}/${i + 1}`)).length; return <li key={p.id} style={{ '--t': p.tint } as React.CSSProperties}><a href={`#/galaxy/paths/${p.id}`}><small>{p.who}</small><h2>{p.name}</h2><p>{p.story}</p><span className="g-foot"><i className="g-bar"><i style={{ width: `${(100 * n) / p.steps.length}%` }} /></i>{n} of {p.steps.length} steps</span></a></li> })}</ul></Page>
}
export function PathPage({ path: p, step }: { path: Path; step: number }) {
  const { done } = useProgress(), first = p.steps.findIndex((_, i) => !done.has(`path/${p.id}/${i + 1}`)), n = p.steps[step - 1] ? step : Math.max(0, first) + 1, s = p.steps[n - 1], id = `path/${p.id}/${n}`, [right, setRight] = useState(0), steps = useInView(id)
  useEffect(() => { saw(id); setRight(0) }, [id])
  const ok = () => { practised(id); const now = right + 1; setRight(now); if (now >= s.ask.length) complete(id, s.ask.length) }
  return (
    <Page at="paths" title={p.name} sub={p.story} crumbs={[['Pathways', '#/galaxy/paths']]}>
      <div className="path-page" style={{ '--t': p.tint } as React.CSSProperties}>
        <nav aria-label="Steps of this pathway" ref={steps}><ol>{p.steps.map((q, i) => <li key={q.name}><a href={`#/galaxy/paths/${p.id}/${i + 1}`} aria-current={i + 1 === n ? 'step' : undefined}><Mark is={level(`path/${p.id}/${i + 1}`)} /><span>{i + 1}. {q.name}</span></a></li>)}</ol></nav>
        <article key={id}>
          <h2>{n}. {s.name}</h2>
          {s.text.map((t) => <p key={t}><Rich text={t} /></p>)}
          {s.data && <div className="lab-table"><table><caption>{s.data.title} (made up)</caption><thead><tr>{s.data.head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{s.data.rows.map((r) => <tr key={r[0]}>{r.map((c, i) => (i ? <td key={i}>{c}</td> : <th key={i} scope="row">{c}</th>))}</tr>)}</tbody></table></div>}
          {s.ask.map((a) => <Question key={a.id} ask={a} id={`${id}?${a.id}`} onRight={ok} />)}
          <section className="path-links"><h3>Do it, or read about it</h3><ul>{s.links.map((l) => { const [a, b, c] = l.split('/'), at = a === 'lab' ? { href: `#/galaxy/lab/${b}${c ? `/${c}` : ''}`, name: `${labOf(b)!.name}${c ? `: ${labOf(b)!.experiments.find(([e]) => e === c)![1]}` : ''}`, kind: 'Lab' } : placeOf(l)!; return <li key={l}><a href={at.href}><small>{at.kind}</small>{at.name}</a></li> })}</ul></section>
          <div className="g-go">{n < p.steps.length ? <a className={done.has(id) ? 'pill lead' : 'pill'} href={`#/galaxy/paths/${p.id}/${n + 1}`}>Next step: {p.steps[n].name}</a> : <a className="pill lead" href="#/galaxy/paths">All pathways</a>}{n > 1 && <a className="pill g-plain" href={`#/galaxy/paths/${p.id}/${n - 1}`}>Back</a>}</div>
        </article>
      </div>
    </Page>
  )
}

const ORDER: Level[] = ['understood', 'completed', 'practised', 'viewed', 'new']
export function ProgressPage() {
  const { done, notes: n } = useProgress(), ids = (p: { id: string; lessons: number }) => Array.from({ length: p.lessons }, (_, i) => `${p.id}/${i + 1}`), all = PLANETS.flatMap(ids), again = due(n), bad = wrong(n), next = nextUp(), total = all.filter((x) => done.has(x)).length, asked = Object.values(n.asked), ok = asked.filter((t) => t.ok).length
  const weak = [...new Set(bad.map((q) => q.split('?')[0]))].map(placeOf).filter((x) => x !== null)
  return (
    <Page at="progress" title="My progress" sub={total || asked.length ? `${total} of ${all.length} lessons done.` : 'Nothing here yet. Open a lesson, and it will show up.'}>
      <div className="g-cards2">
        <section><h2>Next</h2><p>{again.length ? `${again.length} ${again.length === 1 ? 'question is' : 'questions are'} waiting for you.` : 'Go on where you stopped.'}</p><div className="g-go">{again.length > 0 && <a className="pill lead" href="#/galaxy/review">Review now</a>}<a className={again.length ? 'pill' : 'pill lead'} href={next.href}>{next.name}</a></div></section>
        <section><h2>Questions</h2>{asked.length ? <><p>{ok} of {asked.length} right at the first try, the last time you were asked.</p>{weak.length > 0 && <><p>Look at these again:</p><ul>{weak.slice(0, 6).map((w) => <li key={w.href}><a href={w.href}>{w.name}</a></li>)}</ul></>}</> : <p>When you answer a question wrong, it comes back here a day later, then after 3, 7 and 21 days.</p>}</section>
      </div>
      <ul className="g-legend">{ORDER.map((l) => <li key={l}><Mark is={l} /><b>{LEVELS[l][0]}</b> {LEVELS[l][1]}</li>)}</ul>
      <h2 className="g-h">Planets</h2>
      <ul className="g-rows">{PLANETS.map((p) => { const lv = ids(p).map((x) => level(x, n, done)), d = lv.filter((x) => x === 'completed' || x === 'understood').length; return <li key={p.id} style={{ '--t': p.tint } as React.CSSProperties}><a href={`#/galaxy/${p.id}`}><b>{p.name}</b><small>{p.topic}</small></a><span className="g-marks">{lv.map((l, i) => <a key={i} href={`#/galaxy/${p.id}/${i + 1}`} aria-label={`Lesson ${i + 1}: ${LEVELS[l][0]}`}><Mark is={l} /></a>)}</span><em>{d}/{p.lessons}</em></li> })}</ul>
      <h2 className="g-h">Labs and pathways</h2>
      <ul className="g-rows">{LABS.map((l) => <li key={l.id}><a href={`#/galaxy/lab/${l.id}`}><b>{l.name}</b><small>Lab</small></a><span className="g-marks"><Mark is={level(`lab/${l.id}`, n, done)} /></span><em>{LEVELS[level(`lab/${l.id}`, n, done)][0]}</em></li>)}{PATHS.map((p) => <li key={p.id}><a href={`#/galaxy/paths/${p.id}`}><b>{p.name}</b><small>Pathway</small></a><span className="g-marks">{p.steps.map((_, i) => <Mark key={i} is={level(`path/${p.id}/${i + 1}`, n, done)} />)}</span><em>{p.steps.filter((_, i) => done.has(`path/${p.id}/${i + 1}`)).length}/{p.steps.length}</em></li>)}</ul>
      <p className="g-sub">Your progress stays on this computer: in this browser, and in a small file beside your Murph library. It isn’t sent anywhere.</p>
    </Page>
  )
}

type Card = { id: string; ask: Ask; beat?: Beat }
/** Finds a question again by its id */
async function find(id: string): Promise<Card | null> {
  const [place, q] = id.split('?'), [a, b, c] = place.split('/')
  if (a === 'lab') { const l = labOf(b); if (!l) return null; const { lab } = await l.load(), ask = Object.values(lab.experiments).flatMap((e) => e.ask).find((x) => x.id === q); return ask ? { id, ask } : null }
  if (a === 'path') { const ask = PATHS.find((p) => p.id === b)?.steps[+c - 1]?.ask.find((x) => x.id === q); return ask ? { id, ask } : null }
  const beat = (await lessonsOf(a))[+b - 1]?.parts.flatMap((p) => p.beats).filter((x) => x.ask)[+q.slice(1) - 1]
  return beat ? { id, beat, ask: { id: q, q: beat.text, a: beat.ask!.map((x) => [x.text, x.right, x.why]) } } : null
}
export function ReviewPage() {
  const [cards, setCards] = useState<Card[] | null>(null), [at, setAt] = useState(0), [ok, setOk] = useState(false), c = cards?.[at], from = c && placeOf(c.id.split('?')[0])
  useEffect(() => { let here = true; Promise.all(due().slice(0, 20).map((q) => find(q).catch(() => null))).then((l) => here && setCards(l.filter((x) => x !== null))); return () => { here = false } }, [])
  return (
    <Page at="progress" title="Review" crumbs={[['My progress', '#/galaxy/progress']]} sub={cards?.length && c ? `Question ${at + 1} of ${cards.length}` : undefined}>
      {!cards ? <p className="g-empty" role="status">Looking for your questions…</p> : !c ? <div className="g-empty"><p>{cards.length ? 'All done for today. What you got wrong will come back soon.' : 'Nothing to review. Questions that you answer wrong come here.'}</p><a className="pill lead" href={nextUp().href}>Go on: {nextUp().name}</a></div>
        : <div className="g-review" key={c.id}>{c.beat?.board && <div className="board"><BoardView board={c.beat.board} light="" done={() => {}} /></div>}<div><Question ask={c.ask} id={c.id} plain onRight={() => setOk(true)} /><div className="g-go">{ok && <button type="button" className="pill lead" onClick={() => { setOk(false); setAt(at + 1) }}>{at + 1 < cards.length ? 'Next question' : 'Finish'}</button>}<a className="quiet-link" href={from!.href}>Read it again: {from!.name}</a></div></div></div>}
    </Page>
  )
}

type Hit = { href: string; name: string; where: string; line: string; score: number }
const plain = (s: string) => s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
export function SearchPage() {
  const [q, setQ] = useState(''), [books, setBooks] = useState<[string, string, Lesson[]][] | null>(null)
  useEffect(() => { let here = true; void Promise.all(PLANETS.map(async (p) => [p.id, p.name, await lessonsOf(p.id).catch(() => [])] as [string, string, Lesson[]])).then((b) => here && setBooks(b)); return () => { here = false } }, [])
  const index = useMemo(() => {
    const out: { href: string; name: string; where: string; title: string; text: string; raw: string }[] = []
    const put = (href: string, name: string, where: string, raw: string, extra = '') => out.push({ href, name, where, title: plain(name), text: plain(`${raw} ${extra}`), raw })
    books?.forEach(([id, planet, lessons]) => lessons.forEach((l, i) => put(`#/galaxy/${id}/${i + 1}`, l.title, `${planet}, lesson ${i + 1}`, l.parts.flatMap((p) => p.beats.map((b) => b.text)).join(' ').replace(/\*/g, ''))))
    LABS.forEach((l) => { put(`#/galaxy/lab/${l.id}`, l.name, 'Lab', l.goal, l.words); l.experiments.forEach(([e, n]) => put(`#/galaxy/lab/${l.id}/${e}`, n, `Lab: ${l.name}`, l.goal)) })
    PATHS.forEach((p) => p.steps.forEach((s, i) => put(`#/galaxy/paths/${p.id}/${i + 1}`, s.name, `Pathway: ${p.name}`, s.text.join(' ').replace(/\*/g, ''))))
    PLOTS.forEach(([name, id, n]) => put(`#/galaxy/${id}/${n}`, name, 'How to read a plot', ''))
    return out
  }, [books])
  const words = plain(q).split(/\s+/).filter(Boolean)
  const hits: Hit[] = !words.length ? [] : index.flatMap((x) => {
    if (!words.every((w) => x.title.includes(w) || x.text.includes(w))) return []
    const score = words.reduce((s, w) => s + (x.title === w ? 12 : x.title.startsWith(w) ? 8 : x.title.includes(w) ? 6 : 0) + Math.min(4, x.text.split(w).length - 1), 0), i = plain(x.raw).indexOf(words[0]), from = Math.max(0, i - 50)
    return [{ href: x.href, name: x.name, where: x.where, score, line: i < 0 ? x.raw.slice(0, 120) : `${from ? '…' : ''}${x.raw.slice(from, i + 90)}…` }]
  }).sort((a, b) => b.score - a.score).slice(0, 25)
  return (
    <Page at="search" title="Search">
      <input className="g-search" type="search" autoFocus aria-label="Search lessons, labs, pathways and plots" placeholder="Try: p-value, I², funnel plot…" value={q} onChange={(e) => setQ(e.target.value)} />
      <p className="g-sub" role="status">{!books ? 'Opening the books…' : words.length ? (hits.length ? `${hits.length}${hits.length === 25 ? ' best' : ''} ${hits.length === 1 ? 'place' : 'places'}` : `Nothing found for “${q}”. Try another word, or a shorter one.`) : 'Or choose the figure that you have in front of you:'}</p>
      {words.length ? <ul className="g-hits">{hits.map((h) => <li key={h.href + h.name}><a href={h.href}><b>{h.name}</b><small>{h.where}</small><span>{h.line}</span></a></li>)}</ul> : <ul className="g-hits" data-short>{PLOTS.map(([name, id, n]) => <li key={name}><a href={`#/galaxy/${id}/${n}`}><b>{name}</b><small>{placeOf(`${id}/${n}`)!.name}</small></a></li>)}</ul>}
    </Page>
  )
}
