import { useCallback, useEffect, useState } from 'react'
import { api, message, type Today as Needs } from './api'
import { Tile } from './Tile'

/** What needs you, in every project. The project you worked on last comes first. */
export function Today() {
  const [rows, setRows] = useState<Needs[]>([])
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const load = useCallback(async () => {
    try {
      const projects = await api.projects()
      const next: Needs[] = []
      for (const p of projects) {
        next.push(await api.today(p.id)) // one by one, so that a large project does not hold up the rest
        const sorted = [...next].sort((a, b) => b.changed.localeCompare(a.changed))
        setRows((old) => (old.length >= projects.length && next.length < projects.length ? old : sorted))
      }
      if (!projects.length) setRows([])
      setError('')
    } catch (e) {
      setError(message(e))
    }
    setLoaded(true)
  }, [])
  useEffect(() => {
    document.title = 'Today · DALIL'
    void load()
    addEventListener('focus', load)
    addEventListener('projects-changed', load)
    return () => { removeEventListener('focus', load); removeEventListener('projects-changed', load) }
  }, [load])
  const working = rows.some((r) => r.working)
  useEffect(() => {
    if (!working || !loaded) return
    const timer = setInterval(() => void load(), 5000)
    return () => clearInterval(timer)
  }, [working, loaded, load])

  const active = rows.filter((r) => r.items.length || r.working)
  const quiet = rows.filter((r) => !r.items.length && !r.working)
  const todo = active.reduce((n, r) => n + r.items.length, 0)
  return (
    <main className="page today">
      <div className="today-top"><h1>Today</h1>{loaded && todo > 0 && <p className="muted">{todo} {todo === 1 ? 'thing needs' : 'things need'} you{active.length > 1 && `, in ${active.length} projects`}</p>}</div>
      {error && <p className="error" role="alert">{error}</p>}
      {!loaded && <p className="muted">Looking at your projects…</p>}
      {loaded && !error && !rows.length && <p>You have no projects yet. <a href="#/">Start one</a>.</p>}
      {loaded && rows.length > 0 && !active.length && <p>Nothing needs you now.</p>}
      {active.map((r) => (
        <section className="sheet" key={r.id} aria-label={r.title}>
          <h2><Tile id={r.id} title={r.title} /><a href={`#/p/${r.id}`}>{r.title}</a>{r.items.length > 0 && <small>{r.items.length}</small>}</h2>
          {r.working && (
            <div role="status">
              <p className="muted">DALIL is working. {r.working.step}{r.working.total ? `: ${r.working.done} of ${r.working.total}` : '…'}</p>
              <progress {...(r.working.total ? { value: r.working.done, max: r.working.total } : {})} aria-label={r.working.step || 'Starting'} />
            </div>
          )}
          {r.items.length > 0 && (
            <ul className="tasks">
              {r.items.map((i) => <li key={i.text}><a href={`#/p/${r.id}/${i.view}`}><i className="bead" data-state={i.problem ? 'problem' : 'check'} /><span className={i.problem ? 'grow warn' : 'grow'}>{i.text}</span><span aria-hidden="true">→</span></a></li>)}
            </ul>
          )}
        </section>
      ))}
      {quiet.length > 0 && active.length > 0 && (
        <section>
          <h2>Nothing to do</h2>
          <ul className="quiet">{quiet.map((r) => <li key={r.id}><Tile id={r.id} title={r.title} /><a href={`#/p/${r.id}`}>{r.title}</a></li>)}</ul>
        </section>
      )}
    </main>
  )
}
