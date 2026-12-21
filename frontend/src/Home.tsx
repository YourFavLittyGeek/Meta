import { useEffect, useRef, useState } from 'react'
import { api, message, type Framework, type Kind, type ProjectSummary, type Setup } from './api'
import { SetupForm } from './SetupForm'
import { ThemeButton } from './ThemeButton'

const START: Record<Kind, { name: string; info: string; view: string }> = {
  review: { name: 'Full review', info: 'Search, screen, extract and analyse', view: 'search' },
  extraction: { name: 'Extraction only', info: 'Take values from PDFs you have', view: 'extract' },
  analysis: { name: 'Analysis only', info: 'Pool numbers you already have', view: 'analysis' },
}

const RULES: Record<Framework, Pick<Setup, 'inclusion' | 'exclusion'>> = {
  cocopop: {
    inclusion: [{ text: 'Reports the number with the condition and the number assessed' }],
    exclusion: [{ text: 'Wrong population' }, { text: 'Number with the condition not reported' }, { text: 'Review, editorial or case report' }],
  },
  pico: {
    inclusion: [{ text: 'Compares the intervention with the comparison' }],
    exclusion: [{ text: 'Wrong population' }, { text: 'Wrong intervention or comparison' }, { text: 'Outcome not reported' }, { text: 'Review, editorial or case report' }],
  },
}

interface Draft {
  kind: Kind
  title: string
  setup: Setup
}

const blank = (kind: Kind, framework: Framework = 'cocopop', title = '', elements: Record<string, string> = {}): Draft => ({
  kind, title, setup: { framework, question: title, elements, start_year: '', end_year: '', ...RULES[framework] },
})

export function Home() {
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null)
  const [error, setError] = useState('')
  const [text, setText] = useState('')
  const [draft, setDraft] = useState<Draft | null>(null)
  useEffect(() => {
    document.title = 'META'
    api.projects().then(setProjects, (e) => setError(message(e)))
  }, [])
  const start = async () => {
    if (!text.trim()) return
    try {
      const s = await api.suggest(text)
      setDraft(blank(s.kind, s.framework, s.title, s.elements))
      setError('')
    } catch (e) {
      setError(message(e))
    }
  }
  return (
    <div className="home">
      <nav aria-label="Projects">
        <h2>Projects</h2>
        {projects?.length === 0 && <p className="muted">Your projects will be listed here.</p>}
        <ul>{projects?.map((p) => <li key={p.id}><a href={`#/p/${p.id}`}>{p.title}</a></li>)}</ul>
        <ThemeButton />
      </nav>
      <main>
        {draft ? (
          <Confirm draft={draft} onChange={setDraft} onCancel={() => setDraft(null)} />
        ) : (
          <div className="ask-box">
            <h1>What do you want to work on?</h1>
            <form onSubmit={(e) => { e.preventDefault(); void start() }}>
              <textarea
                autoFocus rows={3} aria-label="What do you want to work on?" value={text}
                placeholder="Prevalence of hypertension among adults in Egypt"
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault()
                    void start()
                  }
                }}
              />
              <button className="primary" disabled={!text.trim()}>Continue</button>
            </form>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="starters">
              {(Object.keys(START) as Kind[]).map((kind) => (
                <button key={kind} onClick={() => setDraft(blank(kind))}><strong>{START[kind].name}</strong><span className="muted">{START[kind].info}</span></button>
              ))}
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

function Confirm({ draft, onChange, onCancel }: { draft: Draft; onChange: (d: Draft) => void; onCancel: () => void }) {
  const [error, setError] = useState('')
  const busy = useRef(false)
  const { kind, setup } = draft
  const create = async () => {
    if (busy.current) return
    busy.current = true
    try {
      const full = kind === 'review'
      const { id } = await api.create({ title: draft.title, ...setup, ...(full ? {} : { inclusion: [], exclusion: [] }) })
      location.hash = `#/p/${id}/${START[kind].view}`
    } catch (e) {
      setError(message(e))
      busy.current = false
    }
  }
  return (
    <form className="setup" onSubmit={(e) => { e.preventDefault(); void create() }}>
      <h1>Check the setup</h1>
      <p className="muted">You can change all of this later, except the title.</p>
      <label>Title<input autoFocus={!draft.title} value={draft.title} onChange={(e) => onChange({ ...draft, title: e.target.value })} /></label>
      <fieldset>
        <legend>Kind of work</legend>
        {(Object.keys(START) as Kind[]).map((k) => (
          <label className="confirm" key={k}><input type="radio" checked={kind === k} onChange={() => onChange({ ...draft, kind: k })} /><span>{START[k].name}<span className="muted"> · {START[k].info}</span></span></label>
        ))}
      </fieldset>
      <SetupForm
        value={setup}
        full={kind === 'review'}
        onChange={(next) => {
          // The suggested rules follow the question type until someone edits them
          const untouched = setup.inclusion === RULES[setup.framework].inclusion && setup.exclusion === RULES[setup.framework].exclusion
          onChange({ ...draft, setup: next.framework !== setup.framework && untouched ? { ...next, ...RULES[next.framework] } : next })
        }}
      />
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row"><button className="primary">Create project</button><button type="button" onClick={onCancel}>Back</button></div>
    </form>
  )
}
