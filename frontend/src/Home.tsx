import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { api, message, type Library, type Preferences } from './api'
import { Composer } from './Composer'
import { Logo } from './Logo'
import { switchLibrary } from './Settings'
import { Scene } from './Scene'
import { anyQuote, QUOTES } from './quotes'
import { GEMINI, projectsChanged, recall, remember } from './store'

const EyeView = lazy(() => import('./EyeView'))
const HAS_PAPERS = 'has-papers' // so that the page does not jump from one form to the other when it opens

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
  // With papers in the library, they are shown as an eye above the box. Without, the page starts with the logo
  const [papers, setPapers] = useState<Library | null>(null)
  const [projects, setProjects] = useState<Library['projects']>([])
  const [which, setWhich] = useState('')
  const [eye, setEye] = useState(recall(HAS_PAPERS) === '1')
  const [fresh, setFresh] = useState(false) // nothing in here yet
  const drawable = useRef(true)
  useEffect(() => {
    let current = true
    api.library(which || undefined).then((found) => {
      if (!current) return
      if (!which) {
        const any = found.papers.length > 0
        remember(HAS_PAPERS, any ? '1' : '')
        setEye(any && drawable.current)
        setFresh(!any && !found.projects.length)
        setProjects(found.projects)
      }
      setPapers(found)
    }, () => { if (current && !which) setEye(false) })
    return () => { current = false }
  }, [which])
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
    <main className="home" data-eye={eye || undefined}>
      {!eye && <Scene />}
      {eye && !!papers?.papers.length && <Suspense><EyeView data={papers} pid={which} onFail={() => { drawable.current = false; setEye(false) }} /></Suspense>}
      {eye && projects.length > 1 && (
        <div className="which" role="group" aria-label="Papers shown">
          {[{ id: '', title: 'All papers' }, ...projects].map((p) => <button key={p.id} title={p.title} aria-pressed={which === p.id} onClick={() => setWhich(p.id)}>{p.title}</button>)}
        </div>
      )}
      {eye && papers?.papers.length === 0 && <p className="muted center no-papers">This project has no papers yet.</p>}
      <div className="ask-box">
        <h1><Logo /></h1>
        <Composer
          box={box} focus rows={eye ? 1 : 3} text={text} onText={setText} onSend={() => (ai ? void send() : setEarly(true))} disabled={busy || early} blocked={consent}
          label="Your question, and what to collect from each paper" placeholder={eye ? 'What do you want to find out?' : undefined} behind={eye ? undefined : <Quote />}
          below={ai?.ready && !ai.local ? <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => { setAgreed(e.target.checked); remember(GEMINI, e.target.checked ? '1' : '0') }} />Send what I type here to Google Gemini</label>
            : ai?.ready ? <span className="muted">{ai.model}, on this computer</span>
            : ai ? <a className="muted" href="#/settings">Set up the AI</a> : ''}
        />
        {error && <p className="error" role="alert">{error}</p>}
        {!eye && <p className="muted center">Write your question and what you want from each paper, all in one go. You confirm every step.</p>}
        {fresh && <p className="center"><button className="link" onClick={() => void switchLibrary(true).catch((e) => setError(message(e)))}>Or look around in an example library first</button></p>}
        <div className="starters">{STARTERS.map(([name, sentence]) => <button key={name} onClick={() => begin(sentence)}>{name}</button>)}</div>
      </div>
    </main>
  )
}
