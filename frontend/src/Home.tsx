import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { api, message, type AutoPlan, type Framework, type Kind, type Preferences, type Setup } from './api'
import { PlanForm } from './Plan'
import { Logo } from './Logo'
import { anyQuote, QUOTES } from './quotes'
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

const AGREED = 'home-gemini'
const remembered = () => {
  try {
    return localStorage.getItem(AGREED) === '1'
  } catch {
    return false
  }
}

/** A line from a film or series, typed out in the empty box. It makes way as soon as someone writes. */
function Quote() {
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches
  const [n, setN] = useState(anyQuote)
  const [line, source] = QUOTES[n]
  const [shown, setShown] = useState(still ? line.length : 0)
  const done = shown >= line.length
  useEffect(() => {
    if (still) return
    const timer = done ? setTimeout(() => { setShown(0); setN(anyQuote()) }, 14000) : setTimeout(() => setShown(shown + 1), 32)
    return () => clearTimeout(timer)
  }, [still, done, shown])
  return (
    <div className="quote" aria-hidden="true">
      <p>{line.slice(0, shown)}{!done && <span className="caret" />}</p>
      <p className="source" data-on={done || undefined}>{source}</p>
    </div>
  )
}

export function Home() {
  const [error, setError] = useState('')
  const [text, setText] = useState('')
  const [draft, setDraft] = useState<Draft | null>(null)
  const [talk, setTalk] = useState<{ mine: boolean; text: string }[]>([])
  const [plan, setPlan] = useState<AutoPlan | null>(null)
  const [ai, setAi] = useState<Preferences['ai'] | null>(null)
  const [agreed, setAgreed] = useState(remembered)
  const [busy, setBusy] = useState(false)
  const box = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    document.title = 'DALIL'
    api.preferences().then((p) => setAi(p.ai), (e) => setError(message(e)))
  }, [])
  // The box grows with what is written
  useLayoutEffect(() => {
    const b = box.current
    if (!b) return
    b.style.height = 'auto'
    b.style.height = `${b.scrollHeight}px`
  }, [text])
  const agree = (on: boolean) => {
    setAgreed(on)
    try {
      localStorage.setItem(AGREED, on ? '1' : '0')
    } catch {
      // Storage is blocked: the answer lasts until the page is closed
    }
  }
  const alone = !ai?.ready
  const blocked = !!ai && ai.ready && !ai.local && !agreed
  const start = (s: { kind: Kind; framework: Framework; title: string; elements: Record<string, string> }) => setDraft(blank(s.kind, s.framework, s.title, s.elements))
  const everything = [...talk.filter((t) => t.mine).map((t) => t.text), text.trim()].filter(Boolean).join('\n')
  const byHand = async () => {
    try {
      start(await api.suggest(everything))
      setError('')
    } catch (e) {
      setError(message(e))
    }
  }
  const send = async () => {
    const said = text.trim()
    if (!said || busy || !ai || blocked) return
    if (alone) return byHand()
    setBusy(true)
    setError('')
    setTalk([...talk, { mine: true, text: said }])
    setText('')
    try {
      const answer = await api.understand(everything, true)
      if (answer.reply) setTalk((t) => [...t, { mine: false, text: answer.reply! }])
      else if (answer.start) start(answer.start)
      else if (answer.plan) setPlan(answer.plan)
    } catch (e) {
      setError(message(e))
      setTalk(talk)
      setText(said)
    }
    setBusy(false)
    setTimeout(() => box.current?.focus())
  }
  return (
      <main className="home">
        {plan ? (
          <PlanForm plan={plan} wrote={everything} onChange={setPlan} onBack={() => setPlan(null)} />
        ) : draft ? (
          <Confirm draft={draft} onChange={setDraft} onCancel={() => setDraft(null)} />
        ) : (
          <div className="ask-box">
            <h1><Logo /></h1>
            {talk.length > 0 && (
              <ol className="talk" aria-live="polite">
                {talk.map((t, i) => <li key={i} className={t.mine ? 'user' : ''}><p>{t.text}</p></li>)}
                {busy && <li><p className="thinking">Reading it and making a plan</p></li>}
              </ol>
            )}
            <form className="composer" onSubmit={(e) => { e.preventDefault(); void send() }} onClick={(e) => { if (e.target === e.currentTarget) box.current?.focus() }}>
              <div className="write">
                <textarea
                  ref={box} autoFocus rows={talk.length ? 1 : 3} value={text} disabled={busy}
                  aria-label="Your question, and what to collect from each paper"
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send() } }}
                />
                {!text && !talk.length && <Quote />}
              </div>
              <div className="row">
                <span className="grow">
                  {ai?.ready && !ai.local ? <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => agree(e.target.checked)} />Send what I type here to Google Gemini</label>
                    : ai?.ready ? <span className="muted">{ai.model}, on this computer</span>
                    : ai && <a className="muted" href="#/settings">Set up the AI</a>}
                </span>
                <button className="send" aria-label="Send" title="Send" disabled={busy || !text.trim() || !ai || blocked}>
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5M5.500 11.500L12 5l6.500 6.500" /></svg>
                </button>
              </div>
            </form>
            {error && <p className="error" role="alert">{error}</p>}
            {everything && !alone && !busy ? <p className="muted center"><button type="button" className="link" onClick={() => void byHand()}>Set it up myself, without the AI</button></p>
              : !talk.length && <p className="muted center">Write your question and what you want from each paper, all in one go. You confirm every step.</p>}
            {!talk.length && (
              <div className="starters">
                {(Object.keys(START) as Kind[]).map((kind) => <button key={kind} title={START[kind].info} onClick={() => setDraft(blank(kind))}>{START[kind].name}</button>)}
              </div>
            )}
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
