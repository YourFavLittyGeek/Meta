import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { api, message, type Library, type Preferences } from './api'
import { isPdf, savePdfs, startWith } from './attach'
import { expand } from './zip'
import { Composer } from './Composer'
import { Logo } from './Logo'
import { switchLibrary } from './Settings'
import { Scene } from './Scene'
import { Thinking } from './Thinking'
import { anyQuote, QUOTES, quotesShown } from './quotes'
import { GEMINI, projectsChanged, recall, remember } from './store'

const EyeView = lazy(() => import('./EyeView'))

const HAS_THEM = /\b(have|got) (?:all |already )*(?:the|my|these|\d+)? ?(?:papers|pdfs|articles|studies)\b/i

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
  const [asks] = useState(!agreed) // once agreed, the box is not shown on later visits
  const [busy, setBusy] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  const [step, setStep] = useState('')
  // Enter came before it is known which AI would read the text. It is sent as soon as that is known, if it may be
  const [early, setEarly] = useState(false)
  const box = useRef<HTMLTextAreaElement>(null)
  // The papers are shown as an eye above the box, a faint one while there are none. Where it cannot be drawn, the page starts with the logo
  const [papers, setPapers] = useState<Library | null>(null)
  const [eye, setEye] = useState(true)
  const [fresh, setFresh] = useState(false) // nothing in here yet
  const drawable = useRef(true)
  useEffect(() => {
    let current = true
    api.library().then((found) => {
      if (!current) return
      const any = found.papers.length > 0
      setEye(drawable.current)
      setFresh(!any && !found.projects.length)
      setPapers(found)
    }, () => { if (current) setEye(false) })
    return () => { current = false }
  }, [])
  useEffect(() => {
    document.title = 'Murph'
    api.preferences().then((p) => setAi(p.ai), (e) => { setError(message(e)); setEarly(false) })
  }, [])
  const consent = !!ai?.ready && !ai.local && !agreed
  useEffect(() => {
    if (!ai || !early) return
    setEarly(false)
    if (!consent || files.length) void send()
  }, [ai, early])
  const send = async () => {
    setBusy(true)
    setError('')
    try {
      const all = await expand(files)
      const pdfs = all.filter(isPdf)
      if (all.length > pdfs.length) return await startWith(text.trim(), all, undefined, setStep) // read on this computer, no AI yet
      if (pdfs.length && !text.trim()) throw new Error('Write what you want to know from these PDFs, then send.')
      if (consent) throw new Error('Agree first that your text goes to Google Gemini.')
      const made = await api.startChat(pdfs.length && !HAS_THEM.test(text) ? `${text.trim()}\nI already have the papers.` : text.trim(), agreed)
      if (made.id && pdfs.length) {
        const left = await savePdfs(made.id, pdfs, true, setStep)
        if (left) sessionStorage.setItem(`pdfs-left-${made.id}`, String(left))
      }
      projectsChanged()
      location.hash = made.import ? `#/bring/${made.import}` : `#/p/${made.id}/chat`
    } catch (e) {
      setError(message(e))
      setBusy(false)
      setStep('')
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
      {eye && papers && <Suspense><EyeView data={papers} onFail={() => { drawable.current = false; setEye(false) }} /></Suspense>}
      <div className="ask-box">
        <h1><Logo /></h1>
        <Composer
          box={box} focus rows={eye ? 2 : 3} text={text} onText={setText} onSend={() => (ai ? void send() : setEarly(true))} disabled={busy || early} blocked={consent && !files.length} files={files} onFiles={setFiles}
          label="Your question, and what to collect from each paper" behind={quotesShown() ? <Quote /> : undefined}
          below={asks && ai?.ready && !ai.local ? <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => { setAgreed(e.target.checked); remember(GEMINI, e.target.checked ? '1' : '0') }} />Send what I type here to Google Gemini</label> : ''}
        />
        {busy && <div className="center-line"><Thinking murph what={step || 'Starting'} /></div>}
        {error && <p className="error" role="alert">{error}</p>}
        {(!eye || fresh) && <p className="muted center">Write your question and what you want from each paper, all in one go. Attach files if you already have some. You confirm every step.</p>}
        {fresh && <p className="center"><button className="link" onClick={() => void switchLibrary(true).catch((e) => setError(message(e)))}>Or look around in an example library first</button></p>}
        <div className="starters"><a className="button" href="#/bring">I already started a review</a>{STARTERS.map(([name, sentence]) => <button key={name} onClick={() => begin(sentence)}>{name}</button>)}</div>
      </div>
    </main>
  )
}
