import { useEffect, useState } from 'react'
import { api, message, type Ready, type ReadyResult } from './api'
import { Murph } from './Murph'

const DOTS = { ok: 'verified', warn: 'check', problem: 'check', none: undefined, working: undefined } as const

const SEEN = 'start-screen-seen' // until the window is closed

export function Results({ result }: { result: ReadyResult }) {
  return <ul className="marks tests">{result.checks.map((c) => <li key={c.id} data-ok={c.ok || undefined}><span>{c.name}<span className="sr-only">{c.ok ? ': passed' : ': failed'}</span>{c.why && <small>{c.why}</small>}</span></li>)}</ul>
}

/** The start screen. It comes only when there is something to wait for or to know, and it never locks the app. */
export function Preparing() {
  const [ready, setReady] = useState<Ready | null>(null)
  const [closed, setClosed] = useState(() => sessionStorage.getItem(SEEN) === '1')
  const close = () => {
    sessionStorage.setItem(SEEN, '1')
    setClosed(true)
  }
  const running = ready?.running ?? true
  useEffect(() => {
    if (closed || !running) return
    let live = true
    const look = () => api.ready().then((r) => live && setReady(r), () => live && setClosed(true))
    void look()
    const timer = setInterval(look, 800)
    return () => { live = false; clearInterval(timer) }
  }, [closed, running])
  if (closed || !ready?.show) return null
  const problem = ready.lines.some((l) => l.state === 'problem' || l.state === 'warn')
  return (
    <div className="preparing" role="dialog" aria-modal="true" aria-labelledby="preparing">
      <div>
        <h1 id="preparing"><Murph size={64} mood={running ? 'thinking' : problem ? 'warning' : 'done'} />{running ? 'Preparing Murph' : problem ? 'Murph can start, but look at this' : 'Murph is ready'}</h1>
        <ul className="steps" aria-live="polite">
          {ready.lines.map((l) => (
            <li key={l.id} data-state={l.state}>
              <i className="bead" data-state={DOTS[l.state]} />
              <span><strong>{l.name}</strong>{l.text && <span className={l.state === 'problem' ? 'error' : 'muted'}>{l.text}</span>}</span>
            </li>
          ))}
        </ul>
        {!running && ready.result && ready.result.checks.some((c) => !c.ok) && <Results result={ready.result} />}
        <p className="muted">{running ? 'The AI is tested once with made-up texts. You can start now, the test goes on by itself.' : 'The AI only suggests. You decide, and everything also works by hand.'}</p>
        <div className="row">
          <button className="primary" autoFocus onClick={close}>Open Murph</button>
          {running && ready.lines.some((l) => l.id === 'test') && <button onClick={() => void api.changeReady('stop').then(setReady, () => setClosed(true))}>Stop the test</button>}
        </div>
      </div>
    </div>
  )
}

/** In Settings: what this model did in the tests on this computer. */
export function ModelTest() {
  const [ready, setReady] = useState<Ready | null>(null)
  const [error, setError] = useState('')
  const running = ready?.running ?? false
  useEffect(() => {
    let live = true
    const look = () => api.ready().then((r) => live && setReady(r), (e) => live && setError(message(e)))
    void look()
    const timer = setInterval(look, running ? 1000 : 5000)
    return () => { live = false; clearInterval(timer) }
  }, [running])
  if (!ready?.can_test) return null
  const { result } = ready
  const step = ready.lines.find((l) => l.state === 'working')
  return (
    <ul className="options">
      <li>
        <div className="option">
          <div>
            <strong>Test of the AI</strong>
            <p className="muted">{result ? `${result.model}: ${result.checks.filter((c) => c.ok).length} of ${result.checks.length} passed on ${new Date(result.date).toLocaleDateString()}, in ${result.seconds} seconds.` : 'Six small tests with made-up texts. Your papers are not used.'}</p>
          </div>
          <button disabled={running} onClick={() => { setError(''); api.changeReady('test', true).then(setReady, (e) => setError(message(e))) }}>{running ? 'Testing…' : result ? 'Test again' : ready.local ? 'Test it' : 'Send the made-up texts and test it'}</button>
        </div>
        {running && step && <p role="status">{step.name}{step.text && `: ${step.text}`}</p>}
        {!running && result && <Results result={result} />}
        {error && <p className="error" role="alert">{error}</p>}
      </li>
    </ul>
  )
}
