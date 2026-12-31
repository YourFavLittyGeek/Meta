import { useCallback, useEffect, useRef, useState } from 'react'
import { api, message, type ChatState, type Plan, type Project } from './api'
import { isPdf, savePdfs, startWith } from './attach'
import { expand } from './zip'
import { Composer } from './Composer'
import { framework } from './frameworks'
import { ASK } from './History'
import { Murph } from './Murph'
import { PlanCard } from './Plan'
import { Thinking } from './Thinking'
import { GEMINI, projectsChanged, recall, remember } from './store'

const OPEN = /^(any|all|at any|everyone|everywhere|anywhere)\b/i

/** Text from the AI, where **this** is bold. */
const Rich = ({ text }: { text: string }) => <p>{text.split(/\*\*(.+?)\*\*/).map((t, i) => (i % 2 ? <b key={i}>{t}</b> : t))}</p>

/** Planning a review as a conversation. The project exists already; its plan counts once it is confirmed. */
export function Chat({ project, reload }: { project: Project; reload: () => Promise<unknown> }) {
  const pid = project.id
  const { ai } = project
  const [chat, setChat] = useState<ChatState | null>(null)
  const [text, setText] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [at, setAt] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [agreed, setAgreed] = useState(ai.local || recall(GEMINI) === '1')
  const box = useRef<HTMLTextAreaElement>(null)
  const page = useRef<HTMLElement>(null)
  const title = useRef('')

  const take = useCallback((c: ChatState) => {
    setChat(c)
    setError('')
    if (title.current && title.current !== c.title) { // the AI found a name
      projectsChanged()
      void reload()
    }
    title.current = c.title
  }, [reload])
  useEffect(() => void api.chat(pid).then((c) => {
    take(c)
    const left = Number(sessionStorage.getItem(`pdfs-left-${pid}`)) // from the home page
    sessionStorage.removeItem(`pdfs-left-${pid}`)
    if (left) setError(`${left} ${left === 1 ? 'PDF' : 'PDFs'} could not be added. Attach ${left === 1 ? 'it' : 'them'} again here.`)
  }, (e) => setError(message(e))), [pid, take])
  const working = chat?.working ?? false
  useEffect(() => {
    if (!working) return
    const timer = setInterval(() => void api.chat(pid).then(take, (e) => setError(message(e))), 900)
    return () => clearInterval(timer)
  }, [working, pid, take])

  // A new answer is read from its first line
  const count = chat?.messages.length ?? 0
  useEffect(() => {
    setAt(0)
    setAnswers({})
    const view = page.current
    const last = view?.querySelector<HTMLElement>('[data-last]')
    if (last && view) view.scrollTo({ top: working ? view.scrollHeight : last.offsetTop - 90, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }, [count, working])

  // Changes by hand are saved a moment after the last one
  const waiting = useRef<{ timer: number; plan: Plan } | null>(null)
  const save = useCallback(async () => {
    const w = waiting.current
    if (!w) return
    clearTimeout(w.timer)
    waiting.current = null
    const saved = await api.sendChat(pid, { plan: w.plan })
    if (!waiting.current) setChat((c) => c && { ...saved, plan: c.plan && { ...c.plan, design: saved.plan?.design ?? c.plan.design } }) // what is typed stays, also a name that is empty for a moment
  }, [pid])
  useEffect(() => () => void save().catch(() => {}), [save])
  const edit = (plan: Plan) => {
    setChat((c) => c && { ...c, plan })
    if (waiting.current) clearTimeout(waiting.current.timer)
    waiting.current = { plan, timer: window.setTimeout(() => void save().catch((e) => setError(message(e))), 500) }
  }

  const act = async (call: () => Promise<ChatState>) => {
    setBusy(true)
    setError('')
    try {
      await save()
      take(await call())
      return true
    } catch (e) {
      setError(message(e))
      return false
    } finally {
      setBusy(false)
    }
  }
  const send = (body: object) => act(() => api.sendChat(pid, { ...body, consent: agreed }))

  const question = chat && !working && !chat.stuck ? chat.questions[at] : undefined
  const answer = (value: string) => {
    if (!question || busy) return
    const next = { ...answers, [question.about]: value }
    setAnswers(next)
    setText('')
    if (at + 1 < chat!.questions.length) setAt(at + 1)
    else void send({ answers: next })
  }
  const submit = async () => {
    const said = text.trim()
    if (files.length) {
      setBusy(true)
      setError('')
      try {
        await save()
        const all = await expand(files)
        if (all.some((f) => !isPdf(f))) return await startWith(said, all, pid, () => {}) // what was planned here goes along
        const left = await savePdfs(pid, all, true, () => {})
        setFiles([])
        if (left) setError(`${left} ${left === 1 ? 'PDF' : 'PDFs'} could not be added.`)
        void reload()
      } catch (e) {
        setError(message(e))
        return
      } finally {
        setBusy(false)
      }
      if (!said) return
    }
    if (question) return answer(said)
    setText('')
    if (!(await send({ text: said }))) setText(said)
  }

  useEffect(() => {
    const here = () => { page.current?.scrollTo({ top: page.current.scrollHeight }); box.current?.focus() }
    addEventListener(ASK, here)
    return () => removeEventListener(ASK, here)
  }, [])

  // 1 to 4 choose an answer
  const keys = useRef<(e: KeyboardEvent) => void>(() => {})
  keys.current = (e) => {
    if (!question || e.repeat || e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).closest?.('input, textarea, select')) return
    const n = Number(e.key)
    if (question.options[n - 1]) answer(question.options[n - 1])
    else if (n === question.options.length + 1) box.current?.focus()
    else return
    e.preventDefault()
  }
  useEffect(() => {
    const listen = (e: KeyboardEvent) => keys.current(e)
    addEventListener('keydown', listen)
    return () => removeEventListener('keydown', listen)
  }, [])

  if (!chat) return <main className="page">{error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading…</p>}</main>
  const last = chat.messages.length - 1
  const about = framework(chat.framework ?? 'pico')
  const closed = !chat.draft
  const locked = !agreed && ai.ready
  return (
    <main className="chat" ref={page}>
      <div className="chat-top">
        <Title key={chat.title} title={chat.title} onSave={(name) => void act(() => api.sendChat(pid, { title: name })).then(() => { projectsChanged(); void reload() })} />
        <span className="muted state"><i className="bead" data-state={closed ? 'verified' : 'check'} />{closed ? 'Plan confirmed' : 'Planning'}</span>
        <span className="grow" />
        {closed ? <a className="button" href={`#/p/${pid}/protocol`}>Open the protocol</a> : <Remove onRemove={() => void api.sendChat(pid, { remove: true }).then(() => { projectsChanged(); location.hash = '#/' }, (e) => setError(message(e)))} />}
      </div>
      <div className="chat-col" aria-live="polite">
        {chat.messages.map((m, i) => m.role === 'user' ? <p className="me" key={i} data-last={i === last || undefined}>{m.text}</p> : (
          <div className="ai" key={i} data-last={i === last || undefined}>
            <Murph />
            <div>
              <Rich text={m.text} />
              {!!m.changes?.length && <ul className="changes">{m.changes.map((c) => <li key={c}>{c}</li>)}</ul>}
              {i === last && !chat.plan && chat.parts && (
                <p className="so-far">{about.elements.map((e, n) => {
                  const given = answers[e.field]
                  const value = given ? (OPEN.test(given) ? 'Any' : given) : chat.parts![e.field]
                  return <span key={n}><b title={e.label}>{e.letter}</b>{value ? <span className="value">{value}</span> : 'Not yet'}</span>
                })}</p>
              )}
              {i === last && question && (
                <section className="question" aria-label={`Question ${at + 1} of ${chat.questions.length}`}>
                  <div className="row"><span className="muted grow">Question {at + 1} of {chat.questions.length}</span>{at > 0 && <button className="link" onClick={() => setAt(at - 1)}>Back</button>}{!chat.questions.some((q) => q.about.startsWith('conflict') && !answers[q.about]) && <button className="link" disabled={busy || locked} onClick={() => void send({ answers, skip: true })}>Skip, show me the plan</button>}</div>
                  <h2>{question.ask}</h2>
                  {!!question.words?.length && <div className="your-words"><span className="muted">You wrote</span>{question.words.map((w) => <q key={w}>{w}</q>)}</div>}
                  <div className="answers">
                    {question.options.map((o, n) => <button key={o} disabled={busy || locked} aria-pressed={answers[question.about] === o} onClick={() => answer(o)}><kbd>{n + 1}</kbd>{o}</button>)}
                    <button className="other" onClick={() => box.current?.focus()}><kbd>{question.options.length + 1}</kbd>Something else, let me type it</button>
                  </div>
                </section>
              )}
            </div>
          </div>
        ))}
        {closed && !chat.messages.length && !chat.plan && <div className="blank"><h2>This project was not planned in a chat</h2><p>Its question and rules are in the protocol.</p><a className="button primary" href={`#/p/${pid}/protocol`}>Open the protocol</a></div>}
        {chat.plan && (
          <div className="ai plan-row"><span /><div>
            <PlanCard
              pid={pid} plan={chat.plan} check={chat.check} sentence={chat.sentence} locked={closed || working} closed={closed} needName={!project.reviewers.length}
              onChange={edit} onFramework={(id) => void act(() => api.sendChat(pid, { framework: id }))}
              onConfirm={async (name) => {
                const plan = waiting.current?.plan ?? chat.plan!
                if (waiting.current) clearTimeout(waiting.current.timer)
                waiting.current = null
                const { view } = await api.confirmChat(pid, plan, name)
                await reload()
                location.hash = `#/p/${pid}/${view}`
              }}
            />
            {!closed && !working && ai.ready && <div className="starters left">{['Suggest more search words', 'Only the last 10 years', `Why ${framework(chat.plan.framework).name}?`].map((s) => <button key={s} disabled={busy || locked} onClick={() => void send({ text: s })}>{s}</button>)}</div>}
          </div></div>
        )}
        {working && <div className="ai"><Murph mood="thinking" /><Thinking key={chat.messages.length} what={chat.plan ? 'Thinking' : chat.messages.length > 1 ? 'Writing the plan' : 'Reading your question'} /></div>}
        {chat.stuck && (
          <div className="ai"><Murph mood={chat.error ? 'warning' : 'rest'} /><div>
            <p className={chat.error ? 'error' : ''} role={chat.error ? 'alert' : undefined}>{chat.error || 'Murph was closed before the answer came.'}</p>
            <div className="row"><button className="primary" disabled={busy || locked} onClick={() => void send({ retry: true })}>Try again</button><button disabled={busy} onClick={() => void send({ retry: true, by_hand: true })}>Go on without the AI</button></div>
          </div></div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      {!closed && (
        <div className="dock">
          {ai.ready && !ai.local && !agreed && <label className="confirm"><input type="checkbox" checked={agreed} onChange={(e) => { setAgreed(e.target.checked); remember(GEMINI, e.target.checked ? '1' : '0') }} />Send what I type here to Google Gemini</label>}
          <Composer
            box={box} text={text} onText={setText} onSend={() => void submit()} disabled={working || busy || chat.stuck} blocked={locked && !files.length} files={files} onFiles={setFiles} label="Your message"
            placeholder={question ? 'Or answer in your own words' : chat.plan ? 'Tell me what to change, for example “add side effects”' : 'Write your answer'}
          />
        </div>
      )}
    </main>
  )
}

function Title({ title, onSave }: { title: string; onSave: (name: string) => void }) {
  const [name, setName] = useState<string | null>(null)
  if (name === null) return <h1><button title="Rename" onClick={() => setName(title)}>{title}</button></h1>
  const done = () => {
    setName(null)
    if (name.trim() && name.trim() !== title) onSave(name.trim())
  }
  return <input className="rename" autoFocus aria-label="Name of the project" value={name} onChange={(e) => setName(e.target.value)} onBlur={done} onKeyDown={(e) => { if (e.key === 'Enter') done(); else if (e.key === 'Escape') setName(null) }} />
}

function Remove({ onRemove }: { onRemove: () => void }) {
  const [sure, setSure] = useState(false)
  if (!sure) return <button className="quiet" onClick={() => setSure(true)}>Remove</button>
  return <span className="row"><span className="muted">Remove this project from the list?</span><button onClick={onRemove}>Yes, remove</button><button className="quiet" onClick={() => setSure(false)}>Keep</button></span>
}
