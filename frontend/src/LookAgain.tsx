import { useEffect, useState } from 'react'
import { api, message, type Doubt, type SuggestionScore } from './api'

/** One decision at a time that Murph found strong evidence against. It is asked after the decision, so that it cannot lead it. */
export function LookAgain({ pid, stage, when, onOpen }: { pid: string; stage: Doubt['stage']; when: unknown; onOpen: (id: string) => void }) {
  const [list, setList] = useState<Doubt[]>([])
  const [error, setError] = useState('')
  useEffect(() => {
    if (!when) return
    let live = true
    api.doubts(pid).then((d) => live && setList(d), () => {}) // only an extra: the page works without it
    return () => { live = false }
  }, [pid, when])
  const mine = list.filter((d) => d.stage === stage)
  const d = mine[0]
  if (!d) return null
  return (
    <section className="sheet look-again" role="status" aria-label="Look again">
      <p><strong>Are you sure?</strong> {d.title}</p>
      <p>{d.why}</p>
      <div className="row">
        <button onClick={() => onOpen(d.id)}>Look at it again</button>
        <button onClick={() => void api.sureAbout(pid, d.event).then((l) => { setList(l); setError('') }, (e) => setError(message(e)))}>Yes, I am sure</button>
        {mine.length > 1 && <span className="muted">{mine.length - 1} more</span>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}

const ROWS = [['blind', 'Practice, where you answered first'], ['abstracts', 'All abstracts'], ['fulltext', 'Full texts']] as const

/** How often the suggestions were right in this review. */
export function SuggestionScores({ pid, when }: { pid: string; when: unknown }) {
  const [score, setScore] = useState<Record<(typeof ROWS)[number][0], SuggestionScore> | null>(null)
  useEffect(() => {
    let live = true
    api.screeningScore(pid).then((s) => live && setScore(s), () => {})
    return () => { live = false }
  }, [pid, when])
  const rows = ROWS.filter(([id]) => score?.[id].papers)
  if (!score || !rows.length) return null
  return (
    <details className="score">
      <summary>How often was Murph right?</summary>
      {rows.map(([id, name]) => {
        const s = score[id]
        return (
          <div key={id}>
            <h3>{name}<small>{s.papers} {s.papers === 1 ? 'paper' : 'papers'}</small></h3>
            <ul className="plain">
              {s.kept > 0 && <li><strong>Found {s.found} of the {s.kept} papers you kept</strong>{s.found < s.kept && `, so it would have lost ${s.kept - s.found}`}.{s.interval && <span className="muted"> With more papers, the share could lie between {Math.floor(100 * s.interval[0])}% and {Math.ceil(100 * s.interval[1])}%.</span>}</li>}
              {s.out > 0 && <li>Set aside {s.set_aside} of the {s.out} papers you excluded.</li>}
              {s.kappa !== null && <li>Agreement beyond chance (Cohen's kappa): {s.kappa.toFixed(2)}. 1 is full agreement, 0 is no better than guessing.</li>}
            </ul>
          </div>
        )
      })}
      <p className="muted">{score.blind.papers ? 'The practice is the fairest test. In the rest' : 'Here'} you could see the suggestion while deciding, which can make Murph look better than it is. These numbers are also in the file “Statement on the use of AI”.</p>
    </details>
  )
}
