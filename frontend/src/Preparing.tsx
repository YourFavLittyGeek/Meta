import { useEffect, useState } from 'react'
import { api, message, type LocalAi, type Ready, type ReadyResult } from './api'
import { ChooseAi, DownloadLine } from './ChooseAi'
import { Murph } from './Murph'

const DOTS = { ok: 'verified', warn: 'check', problem: 'check', none: undefined, working: undefined } as const

const SEEN = 'start-screen-seen' // until the window is closed

export function Results({ result }: { result: ReadyResult }) {
  return <ul className="marks tests">{result.checks.map((c) => <li key={c.id} data-ok={c.ok || undefined}><span>{c.name}<span className="sr-only">{c.ok ? ': passed' : ': failed'}</span>{c.why && <small>{c.why}</small>}</span></li>)}</ul>
}

/** The start screen. It comes when there is something to wait for, to know or to choose, and the app can always be opened from it. */
export function Preparing() {
  const [ready, setReady] = useState<Ready | null>(null)
  const [ai, setAi] = useState<LocalAi | null>(null)
  const [closed, setClosed] = useState(() => sessionStorage.getItem(SEEN) === '1')
  const [other, setOther] = useState(false) // another model is wanted after a failed download
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const missing = ready?.missing ?? ''
  const waiting = !ready || ready.running || !!missing
  const open = !closed && (!ready || ready.show)
  const close = () => {
    sessionStorage.setItem(SEEN, '1')
    setClosed(true)
  }
  useEffect(() => {
    if (closed || !waiting) return
    let live = true, timer = 0, was = !!missing
    // One question after the other, so that no old answer comes last
    const look = async () => {
      try {
        let r = await api.ready()
        if (live && was && !r.missing && !r.running) r = await api.changeReady('begin') // the AI is here now: go on as usual
        const local = r.missing ? await api.localAi() : null
        if (!live) return
        was = !!r.missing
        setReady(r)
        if (local) setAi(local)
      } catch {
        if (live && !was) setClosed(true)
      }
      if (live) timer = window.setTimeout(look, 800)
    }
    void look()
    return () => { live = false; clearTimeout(timer) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [closed, waiting])
  useEffect(() => {
    if (!open) return
    const behind = [...document.querySelectorAll<HTMLElement>('.shell > :not(.preparing)')]
    behind.forEach((e) => { e.inert = true })
    return () => behind.forEach((e) => { e.inert = false })
  }, [open])
  if (!open) return null
  if (!ready) return <div className="preparing" /> // so that the app does not show for a moment first

  const change = async (action: 'set_up' | 'cancel', model?: string) => {
    setBusy(true)
    setError('')
    try {
      setAi(await api.changeLocalAi(action, model))
      setOther(action === 'cancel')
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const job = ai?.job
  const loading = !!missing && !!job && (job.running || !!job.error && !!job.model && !other)
  const running = ready.running || !!missing
  const problem = ready.lines.some((l) => l.state === 'problem' || l.state === 'warn')
  const lines = missing ? ready.lines.filter((l) => l.id !== 'model') : ready.lines
  return (
    <div className="preparing" role="dialog" aria-modal="true" aria-labelledby="preparing">
      <div>
        <h1 id="preparing"><Murph size={64} mood={running ? 'thinking' : problem ? 'warning' : 'done'} />{running ? 'Preparing Murph' : problem ? 'Murph can start, but look at this' : 'Murph is ready'}</h1>
        <ul className="steps" aria-live={loading ? 'off' : 'polite'}>
          {lines.map((l) => (
            <li key={l.id} data-state={l.state}>
              <i className="bead" data-state={DOTS[l.state]} />
              <span><strong>{l.name}</strong>{l.text && <span className={l.state === 'problem' ? 'error' : 'muted'}>{l.text}</span>}</span>
            </li>
          ))}
          {loading && <DownloadLine ai={ai!} />}
        </ul>
        {!running && ready.result && ready.result.checks.some((c) => !c.ok) && <Results result={ready.result} />}
        {error && loading && <p className="error" role="alert">{error}</p>}
        {!missing && <p className="muted">{running ? 'The AI is tested once with made-up texts. You can start now, the test goes on by itself.' : 'The AI only suggests. You decide, and everything also works by hand.'}</p>}
        {loading ? <>
          <p className="muted">{job.running ? 'This is needed only once. When it is done, Murph goes on by itself.' : 'What is already downloaded is kept.'}</p>
          <div className="row">
            {job.running ? <button disabled={busy} onClick={() => void change('cancel')}>Stop and choose another AI</button> : <>
              <button className="primary" disabled={busy} onClick={() => void change('set_up', job.model)}>Try again</button>
              <button disabled={busy} onClick={() => setOther(true)}>Choose another AI</button>
            </>}
            <button className="link" onClick={close}>Continue without AI for now</button>
          </div>
        </> : !missing && (
          <div className="row">
            <button className="primary" autoFocus onClick={close}>Open Murph</button>
            {running && ready.lines.some((l) => l.id === 'test') && <button onClick={() => void api.changeReady('stop').then(setReady, () => setClosed(true))}>Stop the test</button>}
          </div>
        )}
      </div>
      {missing && ai && !loading && <ChooseAi ai={ai} gone={missing === 'gone' ? ai.in_use ?? '' : ''} busy={busy} error={error || (job?.model ? '' : job?.error ?? '')} onPick={(m) => void change('set_up', m)} onSkip={close} />}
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
