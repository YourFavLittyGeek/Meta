import { useEffect, useRef, useState } from 'react'
import { api, type LocalAi, type Preferences } from './api'
import { gb, Gemini, ModelRow, others, thisComputer, type Model } from './Models'

const NAME = /^[a-z0-9][a-z0-9._-]{0,60}(:[A-Za-z0-9._-]{1,60})?$/ // as on ollama.com/library

/** The window on the start screen when Murph finds no AI. */
export function ChooseAi({ ai, gone, busy, error, onPick, onSkip }: {
  ai: LocalAi | null; gone: string; busy: boolean; error: string; onPick: (model: string) => void; onSkip: () => void
}) {
  const box = useRef<HTMLDialogElement>(null)
  const [search, setSearch] = useState('')
  const [data, setData] = useState<Preferences | null>(null)
  useEffect(() => {
    box.current?.showModal()
    api.preferences().then(setData, () => undefined) // only Gemini needs them
  }, [])
  const here = (m: Model) => !!ai?.installed.includes(m.id)
  const all: Model[] = ai ? [...ai.models, ...others(ai)].filter((m) => !m.id.includes('embed')) : []
  const words = search.toLowerCase().split(/\s+/).filter(Boolean)
  const found = all.filter((m) => words.every((w) => `${m.id} ${m.name}`.toLowerCase().includes(w)))
  const groups: [string, Model[]][] = [
    ['Already on this computer', found.filter(here)],
    ['Best for this computer first', found.filter((m) => !here(m) && m.group !== 'no')],
    ['Too large for this computer', found.filter((m) => !here(m) && m.group === 'no')],
  ]
  const typed = search.trim()
  const another = !!ai && NAME.test(typed) && !all.some((m) => m.id === typed) && (typed.includes(':') || !found.length)
  const unfinished = ai?.unfinished ?? ''
  return (
    <dialog ref={box} className="choose-ai" aria-labelledby="choose-ai" onCancel={(e) => e.preventDefault()}
      onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); setSearch('') } }} // a second Escape would close it, and nothing would open it again
    >
      <header>
        <h2 id="choose-ai">Choose an AI</h2>
        <p className="muted">{gone && `${gone} is not on this computer any more. `}Murph needs one to read and suggest. It runs on this computer, free and private.{ai && ` This computer: ${thisComputer(ai)}.`}</p>
        <input type="search" autoFocus aria-label="Search the AI models" placeholder="Search, for example qwen or google" value={search} onChange={(e) => setSearch(e.target.value)} />
        <p className="sr-only" role="status">{ai && `${found.length} models`}</p>
        {error && <p className="error" role="alert">{error}</p>}
      </header>
      <div className="choose-list" tabIndex={0} role="region" aria-label="AI models">
        {!ai && !error && <p className="muted">Loading…</p>}
        {ai && !ai.can_install && <p className="warn">Install Ollama from <a href="https://ollama.com" target="_blank" rel="noreferrer">ollama.com</a> and start it. You can then download a model here.</p>}
        {unfinished && !typed && (
          <ul className="options"><li><div className="option">
            <div><strong>Your last download is not finished</strong><p className="muted">{unfinished}. It goes on where it stopped.</p></div>
            <button className="primary" disabled={busy} onClick={() => onPick(unfinished)}>Continue</button>
          </div></li></ul>
        )}
        {ai && groups.map(([name, models]) => models.length > 0 && (
          <section key={name}>
            <h3>{name}</h3>
            <ul className="options">
              {models.map((m) => {
                const off = !here(m) && (m.group === 'no' || !ai.can_install)
                return (
                  <ModelRow key={m.id} m={m} ai={ai} off={off}>
                    <button className={m.id === ai.recommended && !unfinished ? 'primary' : undefined} disabled={busy || off} aria-label={`${here(m) ? 'Use' : 'Download'} ${m.id}`} onClick={() => onPick(m.id)}>{here(m) ? 'Use' : 'Download'}</button>
                  </ModelRow>
                )
              })}
            </ul>
          </section>
        ))}
        {another && (
          <ul className="options"><li><div className="option">
            <div><strong>{typed}</strong><p className="muted">Not in Murph's list. Murph can look for this name on <a href="https://ollama.com/library" target="_blank" rel="noreferrer">ollama.com/library</a>.{ai.program_bytes ? ` The program that runs it is ${gb(ai.program_bytes)}.` : ''}</p></div>
            <button disabled={busy || !ai.can_install} aria-label={`Download ${typed}`} onClick={() => onPick(typed)}>Download</button>
          </div></li></ul>
        )}
        {ai && !found.length && !another && <p className="muted">No model has this name.</p>}
        {data && <section><h3>Or online</h3><Gemini data={data} onSaved={setData} /></section>}
      </div>
      <footer><button className="link" onClick={onSkip}>Continue without AI for now</button></footer>
    </dialog>
  )
}

/** The download as a line of the start screen */
export function DownloadLine({ ai }: { ai: LocalAi }) {
  const { job } = ai
  const seen = useRef<{ step: string; since: number; points: [number, number][] }>({ step: '', since: 0, points: [] })
  const [left, setLeft] = useState('')
  useEffect(() => {
    const now = Date.now()
    if (seen.current.step !== job.step) seen.current = { step: job.step, since: now, points: [] }
    const s = seen.current
    // A download that goes on begins with a jump, which says nothing about its speed
    if (now - s.since > 3000 && job.done) s.points = [...s.points.filter(([t]) => now - t < 30000), [now, job.done]]
    const [first] = s.points
    const speed = first && now - first[0] > 5000 ? (job.done - first[1]) / (now - first[0]) : 0
    setLeft(speed > 0 ? timeLeft((job.total - job.done) / speed) : '')
  }, [job.step, job.done, job.total])
  const failed = !job.running && !!job.error
  const percent = job.total ? Math.min(100, Math.floor(job.done / job.total * 100)) : 0
  return (
    <li data-state={failed ? 'problem' : 'working'}>
      <i className="bead" data-state={failed ? 'check' : undefined} />
      <span>
        <strong>Downloading the AI, {job.model}</strong>
        {failed ? <span className="error" role="alert">{job.error}</span> : <>
          {job.total ? <progress value={job.done} max={job.total} aria-label={job.step} /> : <progress aria-label={job.step || 'Starting'} />}
          <span className="muted">{job.step || 'Starting'}{job.total ? `: ${gb(job.done)} of ${gb(job.total)}, ${percent}%${left && `, ${left}`}` : '…'}</span>
        </>}
      </span>
    </li>
  )
}

function timeLeft(ms: number) {
  const minutes = Math.round(ms / 60000)
  if (minutes < 1) return 'less than a minute left'
  if (minutes < 90) return `about ${minutes} minute${minutes > 1 ? 's' : ''} left`
  return `about ${Math.round(minutes / 60)} hours left`
}
