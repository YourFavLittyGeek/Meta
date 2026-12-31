/** Small parts that several pages of the Stats Galaxy share */
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { LABS, labOf } from './labs'
import { PATHS } from './paths'
import { PLANETS, type Planet } from './planets'
import { Meteors } from './sky'
import { finished, lastPlace, level, LEVELS, notes, onProgress, type Level } from './progress'

const art = import.meta.glob<string>('./art/*.webp', { query: '?url', import: 'default', eager: true })
export const picture = (name: string) => art[`./art/${name}.webp`]
export const tint = (p: Planet) => ({ '--t': p.tint }) as CSSProperties
export const planetOf = (id: string) => PLANETS.find((p) => p.id === id)!

/** Draws again when something was learned, here or in another window */
export function useProgress() { const [, again] = useState(0); useEffect(() => onProgress(() => again((n) => n + 1)), []); return { done: finished(), notes: notes() } }

/** Where an entry of the progress lives, and what it is called */
export function placeOf(id: string): { href: string; name: string; kind: string } | null {
  const [a, b, c] = id.split('/')
  if (a === 'lab') { const l = labOf(b); return l ? { href: `#/galaxy/lab/${b}`, name: l.name, kind: 'Lab' } : null }
  if (a === 'path') { const p = PATHS.find((q) => q.id === b); return p?.steps[+c - 1] ? { href: `#/galaxy/paths/${b}/${c}`, name: `${p.name}, step ${c}`, kind: 'Pathway' } : null }
  const p = PLANETS.find((q) => q.id === a)
  return p && +b >= 1 && +b <= p.lessons ? { href: `#/galaxy/${a}/${b}`, name: `${p.name}, lesson ${b}`, kind: 'Lesson' } : null
}
/** What to do next: the open one, or the first lesson that isn't done */
export function nextUp(): { href: string; name: string } {
  const done = finished(), last = lastPlace(), here = last && !done.has(last) ? placeOf(last) : null
  if (here) return here
  const all = PLANETS.flatMap((p) => Array.from({ length: p.lessons }, (_, i) => `${p.id}/${i + 1}`)), from = Math.max(0, all.indexOf(last))
  const id = [...all.slice(from), ...all.slice(0, from)].find((x) => !done.has(x))
  return id ? placeOf(id)! : { href: '#/galaxy/labs', name: 'the labs' }
}
export const labsFor = (planet: string, lesson?: number) => LABS.filter((l) => (lesson ? l.lessons.some(([p, n]) => p === planet && n === lesson) : l.planet === planet || l.lessons.some(([p]) => p === planet)))

/** A small sign with a shape for each level, so that it doesn't depend on colour */
export function Mark({ is }: { is: Level }) {
  return <svg className="g-mark" data-level={is} viewBox="0 0 16 16" role="img" aria-label={LEVELS[is][0]}><title>{LEVELS[is][0]}</title><circle cx="8" cy="8" r="6.5" />{is === 'viewed' && <circle className="in" cx="8" cy="8" r="2" />}{is === 'practised' && <path className="in" d="M8 1.5a6.5 6.5 0 0 1 0 13Z" />}{(is === 'completed' || is === 'understood') && <path className="tick" d="M4.8 8.2 7.2 10.6 11.4 5.8" />}</svg>
}
export const MarkOf = ({ id }: { id: string }) => <Mark is={level(id)} />

const TABS: [string, string, string][] = [['', 'Planets', '#/galaxy'], ['labs', 'Labs', '#/galaxy/labs'], ['paths', 'Pathways', '#/galaxy/paths'], ['progress', 'My progress', '#/galaxy/progress'], ['search', 'Search', '#/galaxy/search']]
/** On a phone, a row of steps is wider than the screen: bring the open one into view, without moving the page. */
export function useInView(on: unknown) {
  const box = useRef<HTMLElement>(null)
  useEffect(() => { const el = box.current?.querySelector<HTMLElement>('[aria-current]'), row = el?.closest<HTMLElement>('ol, nav'); if (el && row) row.scrollLeft += el.getBoundingClientRect().left - row.getBoundingClientRect().left - (row.clientWidth - el.offsetWidth) / 2 }, [on])
  return box
}
export const Tabs = ({ at }: { at: string }) => <nav className="g-tabs" aria-label="Stats Galaxy">{TABS.map(([id, name, href]) => <a key={id} href={href} aria-current={at === id ? 'page' : undefined}>{name}</a>)}</nav>

/** A page that scrolls, with the sky or a planet behind it */
export function Page({ at, title, sub, land, planet, children, crumbs }: { at: string; title: string; sub?: ReactNode; land?: string; planet?: Planet; children: ReactNode; crumbs?: [string, string][] }) {
  useEffect(() => { document.title = `${title} · Murph` }, [title])
  return (
    <main className="galaxy g-page" style={planet ? tint(planet) : undefined}>
      <img className={land ? 'land' : 'land g-drift'} src={picture(land ?? 'stars')} alt="" />
      {!land && <Meteors />}
      <div className="g-scroll"><div className="g-in">
        <Tabs at={at} />
        {crumbs && <nav className="g-crumbs" aria-label="Where you are">{crumbs.map(([n, h]) => <a key={h} href={h}>{n}</a>)}<span aria-current="page">{title}</span></nav>}
        <h1>{title}</h1>{sub && <p className="g-sub">{sub}</p>}
        {children}
      </div></div>
    </main>
  )
}
