import { useEffect, useRef, useState } from 'react'
import { api, message, type AssistantAction, type Project } from './api'

export interface Turn {
  role: 'user' | 'assistant' | 'event'
  text: string
  actions?: (AssistantAction & { state?: 'busy' | 'done' | 'dismissed'; error?: string })[]
}

interface Props {
  project: Project
  view: string
  item: string | null
  turns: Turn[]
  setTurns: React.Dispatch<React.SetStateAction<Turn[]>>
  /** Set while the page has edits that an approved change would overwrite */
  unsaved: boolean
  onChanged: () => void
}

const CONSENT = 'assistant-consent'

/** Answers and suggests. Every change waits for a click on its card. */
export function Assistant({ project, view, item, turns, setTurns, unsaved, onChanged }: Props) {
  const { ai, id: pid } = project
  const [text, setText] = useState('')
  const [waiting, setWaiting] = useState('') // a question held back until the person agrees to send it
  const [agreed, setAgreed] = useState(ai.local || sessionStorage.getItem(CONSENT) === pid)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const list = useRef<HTMLUListElement>(null)
  useEffect(() => {
    const box = list.current
    const last = box?.lastElementChild as HTMLElement | null
    if (!box || !last) return
    // A new answer is read from its first line; anything else shows the end
    box.scrollTop = turns.at(-1)?.role === 'assistant' && !busy ? last.offsetTop - box.offsetTop : box.scrollHeight
  }, [turns.length, busy])

  const send = async (question: string, consent: boolean) => {
    const next: Turn[] = [...turns, { role: 'user', text: question }]
    setText('')
    setWaiting('')
    setError('')
    setBusy(true)
    setTurns(next)
    try {
      const answer = await api.ask(pid, { messages: next.map(({ role, text: t }) => ({ role, text: t })), consent, view, item: view === 'extract' ? item : null })
      setTurns((all) => [...all, { role: 'assistant', text: answer.reply, actions: answer.actions }])
    } catch (e) {
      setTurns(turns)
      setText(question)
      setError(message(e))
    }
    setBusy(false)
  }
  const start = (question: string) => {
    if (busy || waiting || !question.trim()) return
    if (agreed) void send(question.trim(), true)
    else setWaiting(question.trim())
  }

  const mark = (turn: number, index: number, change: object) =>
    setTurns((all) => all.map((t, n) => (n === turn ? { ...t, actions: t.actions?.map((a, i) => (i === index ? { ...a, ...change } : a)) } : t)))
  const approve = async (turn: number, index: number, action: AssistantAction) => {
    if (action.type === 'open') {
      location.hash = `#/p/${pid}/${action.view}`
      return
    }
    if (unsaved && ['set_terms', 'set_years', 'add_rule'].includes(action.type)) {
      mark(turn, index, { error: 'You are editing the protocol. Save or discard your changes first.' })
      return
    }
    mark(turn, index, { state: 'busy', error: '' })
    try {
      let result: string
      if (action.type === 'read_paper') {
        await api.propose(pid, action.key!, true)
        result = 'The proposed values are ready to check on the extraction page.'
      } else {
        const done = await api.applySuggestion(pid, action, true)
        result = done.message
        const { searches } = done
        if (searches) {
          // Search cards that still wait must show, and run, the search from the changed protocol
          setTurns((all) => all.map((t) => ({ ...t, actions: t.actions?.map((a) => {
            const query = a.from_protocol && !a.state && searches[a.source!]
            return query ? { ...a, query, detail: a.detail.replace(a.query!, () => query) } : a
          }) })))
        }
      }
      mark(turn, index, { state: 'done' })
      setTurns((all) => [...all, { role: 'event', text: result }])
      onChanged()
    } catch (e) {
      mark(turn, index, { state: undefined, error: message(e) })
    }
  }

  if (!ai.ready) {
    return (
      <section className="assistant" aria-label="Assistant">
        <h2>Assistant</h2>
        <p className="muted">It needs an AI model. Get a free Gemini key at aistudio.google.com, add it to the .env file as GEMINI_API_KEY, and restart the app. To keep everything on this computer, install Ollama and set LLM_PROVIDER=ollama instead.</p>
      </section>
    )
  }
  const paper = view === 'extract' && project.field_count > 0 && project.papers.find((p) => p.key === item)?.has_pdf
  const prompts = ["What's left to do?", ...(paper ? ['Fill in this paper'] : ['Suggest synonyms for my search'])]
  return (
    <section className="assistant" aria-label="Assistant">
      <div className="assistant-head">
        <h2>Assistant</h2>
        {turns.length > 0 && !busy && <button className="link" onClick={() => { setTurns([]); setError('') }}>Clear</button>}
      </div>
      {turns.length > 0 && (
        <ul className="talk" ref={list} aria-live="polite">
          {turns.map((t, n) => (
            <li key={n} className={t.role === 'user' ? 'user' : t.role === 'assistant' ? 'assistant-reply' : 'muted'}>
              <p>{t.text}</p>
              {t.actions?.map((a, i) => (
                <div className="card" key={i}>
                  <strong>{a.title}</strong>
                  {a.detail && <p>{a.detail}</p>}
                  {a.state === 'done' ? <span className="muted">Done</span> : a.state === 'dismissed' ? <span className="muted">Not used</span> : (
                    <div className="row">
                      <button className="primary" disabled={a.state === 'busy'} onClick={() => void approve(n, i, a)}>{a.state === 'busy' ? 'Working…' : a.button}</button>
                      {a.type !== 'open' && a.state !== 'busy' && (
                        <button onClick={() => { mark(n, i, { state: 'dismissed', error: '' }); setTurns((all) => [...all, { role: 'event', text: `Not used: ${a.title}` }]) }}>No</button>
                      )}
                    </div>
                  )}
                  {a.error && <p className="error" role="alert">{a.error}</p>}
                </div>
              ))}
            </li>
          ))}
          {busy && <li className="muted">Thinking…</li>}
        </ul>
      )}
      {waiting ? (
        <div className="ask">
          <p>This sends your messages, the protocol, your search history, paper titles and saved results to {ai.name}, an outside service. Abstracts and paper texts are not sent unless you approve that separately.</p>
          <div className="row">
            <button className="primary" onClick={() => { sessionStorage.setItem(CONSENT, pid); setAgreed(true); void send(waiting, true) }}>Agree and send</button>
            <button onClick={() => { setText(waiting); setWaiting('') }}>Cancel</button>
          </div>
        </div>
      ) : (
        <>
          {!turns.length && <div className="prompts">{prompts.map((p) => <button key={p} disabled={busy} onClick={() => start(p)}>{p}</button>)}</div>}
          <form onSubmit={(e) => { e.preventDefault(); start(text) }}>
            <textarea
              rows={2} aria-label="Ask the assistant" placeholder="Ask about this project" value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault()
                  start(text)
                }
              }}
            />
            <button disabled={busy || !text.trim()}>Ask</button>
          </form>
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
