import { useEffect, useState } from 'react'
import { api, message, type ScreeningResult, type ScreeningTest as Test } from './api'

const share = (part: number, of: number) => `${Math.round((100 * part) / Math.max(of, 1))}%`
const time = (seconds: number) => (seconds < 90 ? `${Math.max(1, Math.round(seconds))} s` : seconds < 5400 ? `${Math.round(seconds / 60)} min` : `${(seconds / 3600).toFixed(1)} h`)
const name = (id: string) => (id === 'gemini' ? 'Google Gemini' : id)

function Details({ r }: { r: ScreeningResult }) {
  return (
    <details>
      <summary>{name(r.id)}: more</summary>
      <p>Tested on {new Date(r.date).toLocaleDateString()} with {r.model} and Murph {r.app}. With other papers, the share it finds may lie between {share(r.interval[0], 1)} and {share(r.interval[1], 1)}.</p>
      <ul>
        {r.reviews.map((v) => <li key={v.name}>{v.name}: found {v.included + v.unsure} of {v.right}{v.unsure > 0 && `, ${v.unsure} of them as “not sure”`}. Set aside {v.set_aside} of {v.wrong} wrong ones{v.none > 0 && `. No usable answer for ${v.none}`}.</li>)}
      </ul>
      {r.fulltext && <><p>Invented full texts, each with a trap: kept {r.fulltext.kept} of {r.fulltext.good} right ones ({r.fulltext.included} as “include”), set aside {r.fulltext.set_aside} of {r.fulltext.bad} wrong ones.</p><ul>{r.fulltext.papers.filter((p) => p.said !== p.right).map((p) => <li key={p.name}>{p.name}: right is {p.right}, it said {p.said === 'uncertain' ? 'unsure' : p.said === 'none' ? 'nothing usable' : p.said}.</li>)}</ul></>}
      {r.lost.length > 0 && <><p>Right papers it would have excluded:</p><ul>{r.lost.map((p) => <li key={p.pmid}><span><a href={`https://pubmed.ncbi.nlm.nih.gov/${p.pmid}/`} target="_blank" rel="noreferrer">{p.title}</a> {p.why[0]}</span></li>)}</ul></>}
    </details>
  )
}

/** In Settings: how many of the right papers each AI finds, in reviews whose authors have already decided. */
export function ScreeningTest() {
  const [test, setTest] = useState<Test | null>(null)
  const [error, setError] = useState('')
  const [picked, setPicked] = useState('')
  const [busy, setBusy] = useState(false)
  const running = test?.running ?? false
  useEffect(() => {
    let live = true
    const look = () => api.screeningTest().then((t) => live && setTest(t), (e) => live && setError(message(e)))
    void look()
    const timer = setInterval(look, running ? 1500 : 5000)
    return () => { live = false; clearInterval(timer) }
  }, [running])
  const all = [...(test?.models ?? []), ...(test?.gemini ? ['gemini'] : [])]
  if (!test || (!all.length && !test.results.length)) return null
  const model = all.includes(picked) ? picked : (all[0] ?? '')
  const act = async (action: 'start' | 'stop') => {
    const sent = model === 'gemini' || !test.local
    if (action === 'start' && sent && !confirm(`The test sends ${test.papers} published abstracts from PubMed and ${test.fulltexts} invented texts to ${model === 'gemini' ? 'Google' : 'the computer that runs your AI'}, and counts towards the limit of your plan. Nothing from your projects is sent. Go on?`)) return
    setBusy(true)
    setError('')
    try {
      setTest(await api.changeScreeningTest(action, model, sent))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const right = test.reviews.reduce((n, r) => n + r.right, 0)
  return (
    <ul className="options screening-test">
      <li>
        <strong>Test on real reviews</strong>
        <p className="muted">Which AI finds the right papers? It screens {test.papers} abstracts of three published reviews the way it screens yours. Their authors included {right} and rejected {test.papers - right}. Then it checks {test.fulltexts} short invented full texts. You can go on working: your own work goes first.</p>
        {!running && all.length > 0 && (
          <form onSubmit={(e) => { e.preventDefault(); void act('start') }}>
            <select className="grow" aria-label="AI to test" value={model} onChange={(e) => setPicked(e.target.value)}>{all.map((m) => <option key={m} value={m}>{name(m)}</option>)}</select>
            <button disabled={busy}>{test.started[model] ? `Go on after ${test.started[model]} of ${test.papers}` : test.results.some((r) => r.id === model) ? 'Test again' : 'Start the test'}</button>
          </form>
        )}
        {running && (
          <>
            <div role="status">
              <p>{name(test.model)}: {test.stopping ? 'stopping…' : test.waiting ? 'waiting until your own work is done' : `${test.step}${test.total ? `, ${test.done} of ${test.total}` : ''}`}{!test.stopping && !test.waiting && test.left !== null && test.left > 0 && `, about ${time(test.left)} left`}</p>
            </div>
            {test.total ? <progress value={test.done} max={test.total} aria-label="Test on real reviews" /> : <progress aria-label="Test on real reviews" />}
            <div className="row"><button disabled={busy || test.stopping} onClick={() => void act('stop')}>Stop</button><span className="muted">You can go on later from here.</span></div>
          </>
        )}
        {(error || test.error) && <p className="error" role="alert">{error || test.error}</p>}
      </li>
      {test.results.length > 0 && (
        <li>
          <div className="table" tabIndex={0} role="region" aria-label="Results on real reviews"><table>
            <thead><tr><th>AI</th><th>Right papers found</th><th>Wrong ones set aside</th><th>Time</th></tr></thead>
            <tbody>
              {test.results.map((r) => (
                <tr key={r.id}>
                  <td>{name(r.id)}{r.old && <><br /><span className="warn">Older instructions, test again</span></>}</td>
                  <td><strong>{r.found} of {r.right}</strong> ({share(r.found, r.right)})</td>
                  <td>{r.set_aside} of {r.wrong} ({share(r.set_aside, r.wrong)})</td>
                  <td>{time(r.seconds)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
          <p className="muted">The most right papers found comes first. A paper also counts as found when the AI is not sure, because Murph then asks you. A few papers more or less can be chance.</p>
          {test.results.map((r) => <Details key={r.id} r={r} />)}
          <details>
            <summary>What this test can and cannot tell</summary>
            <p>The authors decided with the full text, the AI only sees the abstract, so 100% is not expected. An AI may have seen these papers when it was trained, and in your own review it can do better or worse. Keep checking what it excludes.</p>
            <p>The papers were drawn at random from those with an abstract in PubMed, and papers that were rejected only after the full text are left out. In a real search, far more papers are wrong than here. The rules are in our words. The decisions come from <a href={test.source} target="_blank" rel="noreferrer">SYNERGY+</a>, which is free for everyone to use (CC0).</p>
            <ul>{test.reviews.map((r) => <li key={r.doi}><span><a href={`https://doi.org/${r.doi}`} target="_blank" rel="noreferrer">{r.cite}</a>: {r.name}</span></li>)}</ul>
          </details>
        </li>
      )}
    </ul>
  )
}
