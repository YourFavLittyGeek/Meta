import { useEffect, useRef, useState } from 'react'
import { api, message, type Preferences } from './api'
import { Composer } from './Composer'
import { Logo } from './Logo'
import { Scene } from './Scene'
import { anyQuote, QUOTES } from './quotes'
import { GEMINI, projectsChanged, recall, remember } from './store'

const STARTERS: [string, string][] = [
  ['A treatment', 'Does … work for people with …?'],
  ['How common something is', 'How common is … in …?'],
  ['A risk factor', 'Is … linked to …?'],
  ['A test', 'How accurate is … for finding …?'],
  ['I have the papers', 'I have the papers about … and want these values from each: '],
  ['I have the numbers', 'I already have the numbers and want a forest plot of …'],
]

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

/** Sending makes the project and opens it. The conversation goes on there. */
export function Home() {
  const [error, setError] = useState('')
  const [text, setText] = useState('')
  const [ai, setAi] = useState<Preferences['ai'] | null>(null)
  const [agreed, setAgreed] = useState(recall(GEMINI) === '1')
  const [busy, setBusy] = useState(false)
  // Enter came before it is known which AI would read the text. It is sent as soon as that is known, if it may be
  const [early, setEarly] = useState(false)
  const box = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    document.title = 'DALIL'
    api.preferences().then((p) => setAi(p.ai), (e) => { setError(message(e)); setEarly(false) })
  }, [])
  const consent = !!ai?.ready && !ai.local && !agreed
  useEffect(() => {
    if (!ai || !early) return
    setEarly(false)
    if (!consent) void send()
  }, [ai, early])
  const send = async () => {
    setBusy(true)
    setError('')
    try {
      const { id } = await api.startChat(text.trim(), agreed)
      projectsChanged()
      location.hash = `#/p/${id}/chat`
    } catch (e) {
      setError(message(e))
      setBusy(false)
    }
  }
  const begin = (sentence: string) => {
    setText(sentence)
    setTimeout(() => {
      const at = sentence.indexOf('…')
      box.current?.focus()
      box.current?.setSelectionRange(at, at + 1)
    })
  }
  return (
    <main className="home">
      <Scene />
      <div className="ask-box">
        <h1><Logo /></h1>
        <Composer
          box={box} focus rows={3} text={text} onText={setText} onSend={() => (ai ? void send() : setEarly(true))} disabled={busy || early} blocked={consent}
          label="Your question, and what to collect from each paper" behind={<Quote />}
          below={ai?.ready && !ai.local ? <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => { setAgreed(e.target.checked); remember(GEMINI, e.target.checked ? '1' : '0') }} />Send what I type here to Google Gemini</label>
            : ai?.ready ? <span className="muted">{ai.model}, on this computer</span>
            : ai ? <a className="muted" href="#/settings">Set up the AI</a> : ''}
        />
        {error && <p className="error" role="alert">{error}</p>}
        <p className="muted center">Write your question and what you want from each paper, all in one go. You confirm every step.</p>
        <div className="starters">{STARTERS.map(([name, sentence]) => <button key={name} onClick={() => begin(sentence)}>{name}</button>)}</div>
      </div>
    </main>
  )
}
