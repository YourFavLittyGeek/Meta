import { useEffect, useState } from 'react'
import { LESSONS, MADE, one, together, type Effect, type Lesson } from './lessons'

const x = (v: number) => 20 + (Math.log(v / 0.25) / Math.log(2.5 / 0.25)) * 260
const text = (e: Effect) => `${e.at.toFixed(2)} (${e.low.toFixed(2)} to ${e.high.toFixed(2)})`

/** A forest plot to play with: leave studies out and see the diamond change. */
function TryForest() {
  const [out, setOut] = useState<string[]>([])
  const used = MADE.filter((s) => !out.includes(s.name))
  const all = together(used)
  return (
    <figure className="sheet try-forest">
      <figcaption>Try it: leave a study out. The numbers are made up.</figcaption>
      <ul>
        {MADE.map((s) => {
          const e = one(s), on = used.includes(s), half = on ? 3 + 6 * Math.sqrt(e.weight / all.weight) : 3
          return (
            <li key={s.name} data-out={!on || undefined}>
              <label><input type="checkbox" checked={on} disabled={on && used.length === 1} onChange={() => setOut(on ? [...out, s.name] : out.filter((n) => n !== s.name))} />{s.name}</label>
              <svg viewBox="0 0 300 24" aria-hidden="true"><path className="none" d={`M${x(1)} 0V24`} /><path d={`M${x(e.low)} 12H${x(e.high)}`} /><rect x={x(e.at) - half} y={12 - half} width={2 * half} height={2 * half} /></svg>
              <span>{text(e)}</span><small>{on ? `${Math.round((100 * e.weight) / all.weight)}%` : 'left out'}</small>
            </li>
          )
        })}
        <li>
          <b>Together</b>
          <svg viewBox="0 0 300 24" aria-hidden="true"><path className="none" d={`M${x(1)} 0V24`} /><path className="diamond" d={`M${x(all.low)} 12L${x(all.at)} 5L${x(all.high)} 12L${x(all.at)} 19Z`} /></svg>
          <b>{text(all)}</b><small>100%</small>
        </li>
      </ul>
      <p className="muted" role="status">{all.high < 1 ? 'The diamond is clear of the line at 1: less risk with the treatment.' : 'The diamond touches the line at 1: no effect is possible as well.'}</p>
    </figure>
  )
}

function Check({ lesson }: { lesson: Lesson }) {
  const [picked, setPicked] = useState<number | null>(null)
  return (
    <section className="sheet check-yourself">
      <h2>Check yourself</h2>
      <p>{lesson.ask}</p>
      <div className="answers">{lesson.answers.map((a, i) => <button key={a} type="button" aria-pressed={picked === i} onClick={() => setPicked(i)}>{a}</button>)}</div>
      <p role="status">{picked !== null && (picked === lesson.right ? <><b>Right.</b> {lesson.why}</> : <><b>Not this one.</b> Try again.</>)}</p>
    </section>
  )
}

export function LessonsPage({ item }: { item: string | null }) {
  const at = LESSONS.findIndex((l) => l.id === item)
  const lesson = LESSONS[at]
  const next = LESSONS[at + 1]
  useEffect(() => { document.title = `${lesson?.title ?? 'Lessons'} · DALIL`; scrollTo(0, 0) }, [lesson])
  if (!lesson) return (
    <main className="page">
      <h1>Lessons</h1>
      <p className="muted">How a systematic review works, in short pages. Each stage of a project links to its own.</p>
      <ol className="lessons">{LESSONS.map((l, i) => <li key={l.id}><a href={`#/lessons/${l.id}`}><small>{i + 1}</small><span>{l.title}</span>{l.stage && <small>{l.stage}</small>}</a></li>)}</ol>
    </main>
  )
  return (
    <main className="page lesson" key={lesson.id}>
      <a className="next-link" href="#/lessons">‹ All lessons</a>
      <h1>{lesson.title}</h1>
      {lesson.say.map((p) => <p key={p}>{p}</p>)}
      {lesson.id === 'forest' && <TryForest />}
      {lesson.words && <dl>{lesson.words.map(([word, means]) => <div key={word}><dt>{word}</dt><dd>{means}</dd></div>)}</dl>}
      <p><b>A common mistake.</b> {lesson.mistake}</p>
      <Check lesson={lesson} />
      {next && <a className="button" href={`#/lessons/${next.id}`}>Next: {next.title}</a>}
    </main>
  )
}
