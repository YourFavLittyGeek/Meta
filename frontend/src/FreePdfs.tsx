import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type Job } from './api'
import { Working } from './Working'

const papers = (n: number) => `${n} ${n === 1 ? 'paper' : 'papers'}`

/**
 * Looks for the free PDFs of the papers that passed screening, in a project that is done by hand. It starts by itself
 * for papers nobody has looked for yet, unless that is off in Plugins. Automatic mode does the same after its own screening.
 */
export function FreePdfs({ pid, onFound, revision }: { pid: string; onFound: () => Promise<unknown>; revision?: number }) {
  const [state, setState] = useState<{ fresh: number; tried: number; titles: Record<string, string> } | null>(null)
  const [job, setJob] = useState<Job | null>(null)
  const [found, setFound] = useState<number | null>(null)
  const [error, setError] = useState('')
  const begun = useRef(false) // once for each visit, so that a failed search does not start again and again
  const before = useRef(0)
  const look = useCallback(async () => {
    const { papers: all, job: now } = await api.auto(pid)
    const active = all.filter((p) => p.decision !== 'exclude' && !p.has_pdf)
    const next = {
      fresh: active.filter((p) => p.retrieval === 'not_sought').length, tried: active.filter((p) => p.retrieval === 'sought').length,
      titles: Object.fromEntries(all.map((p) => [p.id, p.title])),
    }
    setState(next)
    setJob(now.running && now.kind === 'pdfs' ? now : null)
    return { ...next, have: all.filter((p) => p.has_pdf).length, busy: now.running }
  }, [pid])
  const start = useCallback(async (again: boolean) => {
    setError('')
    setFound(null)
    try {
      before.current = (await look()).have
      setJob((await api.autoRun(pid, 'pdfs', { again })).job)
    } catch (e) {
      setError(message(e))
    }
  }, [pid, look])
  useEffect(() => {
    let current = true
    void (async () => {
      try {
        const [now, settings] = await Promise.all([look(), api.preferences()])
        if (current && !begun.current && now.fresh > 0 && !now.busy && settings.fulltext_auto) { begun.current = true; await start(false) }
      } catch (e) {
        if (current) setError(message(e))
      }
    })()
    return () => { current = false }
  }, [look, start, revision])

  const running = !!job
  useEffect(() => {
    if (!running) return
    let done = -1
    let asking = false
    const timer = setInterval(async () => {
      if (asking) return // a slow answer must not pile up more questions
      asking = true
      try {
        const now = await api.autoJob(pid)
        if (!now.running) {
          setError(now.error)
          setFound((await look()).have - before.current)
          await onFound()
        } else {
          setJob(now)
          if (now.done !== done) { done = now.done; void onFound() }
        }
      } catch { /* the next look tries again */ }
      asking = false
    }, 1000)
    return () => clearInterval(timer)
  }, [running, pid, look, onFound])

  if (job) return <Working job={job} paper={state?.titles[job.paper]} onStop={() => api.autoStop(pid)} />
  if (!state || (!state.fresh && !state.tried && !error && found === null)) return null
  return (
    <section className="todo">
      {error && <p className="error" role="alert">{error}</p>}
      {found !== null && !error && <p role="status"><strong>{found ? `DALIL found ${found} free ${found === 1 ? 'PDF' : 'PDFs'}` : 'DALIL found no free PDF'}</strong></p>}
      {state.tried > 0 && <p className="muted">For {papers(state.tried)} there is no free PDF. <a href="#/plugins">Plugins</a> has more places to look, such as Unpaywall and your university.</p>}
      <div className="row">
        {state.fresh > 0 && <button onClick={() => void start(false)}>Find free PDFs for {papers(state.fresh)}</button>}
        {state.tried > 0 && <button onClick={() => void start(true)}>Look again</button>}
      </div>
    </section>
  )
}
