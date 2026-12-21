import { useEffect, useRef, useState } from 'react'
import { api, message, type AutoPlan, type Framework, type Kind, type Preferences, type Setup } from './api'
import { PlanForm } from './Plan'
import { SetupForm } from './SetupForm'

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
  const [error, setError] = useState('')
  const [text, setText] = useState('')
  const [draft, setDraft] = useState<Draft | null>(null)
  const [wanted, setWanted] = useState('')
  const [plan, setPlan] = useState<AutoPlan | null>(null)
  const [ai, setAi] = useState<Preferences['ai'] | null>(null)
  const [agreed, setAgreed] = useState(false)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    document.title = 'META'
    api.preferences().then((p) => setAi(p.ai), () => {})
  }, [])
  const automatic = async () => {
    if (!text.trim() || busy || !ai?.ready || !(ai.local || agreed)) return
    setBusy(true)
    setError('')
    try {
      setPlan(await api.autoPlan(text, wanted, true))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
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
      <main className="home">
        {plan ? (
          <PlanForm plan={plan} onChange={setPlan} onBack={() => setPlan(null)} />
        ) : draft ? (
          <Confirm draft={draft} onChange={setDraft} onCancel={() => setDraft(null)} />
        ) : (
          <div className="ask-box">
            <h1>What do you want to work on?</h1>
            <form onSubmit={(e) => { e.preventDefault(); void automatic() }}>
              <textarea
                autoFocus rows={2} aria-label="What do you want to work on?" value={text} disabled={busy}
                placeholder="Prevalence of hypertension among adults in Egypt"
                onChange={(e) => setText(e.target.value)}
              />
              <label className="wanted">What to collect from each paper
                <textarea rows={3} value={wanted} disabled={busy} placeholder="Sample size, number with hypertension, mean age, region, how blood pressure was measured" onChange={(e) => setWanted(e.target.value)} />
              </label>
              {ai?.ready && !ai.local && (
                <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />Send my question to Google Gemini, an outside service</label>
              )}
              <div className="row">
                <button type="button" disabled={busy || !text.trim()} onClick={() => void start()}>Do it myself</button>
                {ai && !ai.ready ? <a className="button primary" href="#/settings">Set up the AI to do it for you</a>
                  : <button className="primary" disabled={busy || !text.trim() || !ai || !(ai.local || agreed)}>{busy ? 'Making a plan…' : 'Let the AI do it'}</button>}
              </div>
            </form>
            <p className="muted">The AI searches, screens, gets the free PDFs and collects the values. You confirm each step.</p>
            {error && <p className="error" role="alert">{error}</p>}
            <div className="starters">
              {(Object.keys(START) as Kind[]).map((kind) => (
                <button key={kind} onClick={() => setDraft(blank(kind))}><strong>{START[kind].name}</strong><span className="muted">{START[kind].info}</span></button>
              ))}
            </div>
          </div>
        )}
      </main>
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
