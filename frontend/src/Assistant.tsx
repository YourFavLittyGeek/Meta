import { useEffect, useRef, useState } from 'react'
import { api, message, type AdviceData, type AdviceItem, type AssistantAction, type Conversation, type Project } from './api'
import { Tip } from './Advice'
import { isPdf, savePdfs, startWith } from './attach'
import { Composer } from './Composer'
import { when } from './History'
import { unmark, useSeen } from './seen'
import { Thinking } from './Thinking'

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
  /** The saved conversation these turns belong to. Empty for a new one */
  chat: string
  setChat: (id: string) => void
  /** Set while the page has edits that an approved change would overwrite */
  unsaved: boolean
  /** A question that another part of the page asks for the person */
  question: string
  onAsked: () => void
  onChanged: () => void
  /** Whether the AI answers now, and why not */
  works: { ready: boolean; problem: string }
  /** The tip that this is about */
  tip: AdviceItem | null
  data: AdviceData | null
  setData: (d: AdviceData) => void
  reload: () => void
  /** Whether this chat can be seen now */
  onInSight: (seen: boolean) => void
}

const WHERE: Record<string, string> = {
  auto: 'Automatic mode', pdfs: 'Add PDFs', protocol: 'Protocol', search: 'Search', screen: 'Screening', fulltext: 'Full text', extract: 'Extraction', rob: 'Risk of bias', analysis: 'Analysis', prisma: 'PRISMA', map: 'Star map', check: 'Final check', files: 'Files', brought: 'Your import', compare: 'Your numbers',
}

/** Answers and suggests. Every change waits for a click on its card. */
export function Assistant({ project, view, item, turns, setTurns, chat, setChat, unsaved, question, onAsked, onChanged, works, tip, data, setData, reload, onInSight }: Props) {
  const { ai, id: pid } = project
  const [text, setText] = useState('')
  const [waiting, setWaiting] = useState('') // a question held back until the person agrees to send it
  const agreed = ai.local || !!data?.agreed
  const [writing, setWriting] = useState('') // the answer so far
  const seen = useSeen()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const list = useRef<HTMLUListElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  const all = useRef<HTMLElement>(null)
  useEffect(() => {
    const watch = new IntersectionObserver(([e]) => onInSight(e.intersectionRect.height > 120))
    watch.observe(all.current!)
    return () => { watch.disconnect(); onInSight(false) }
  }, [onInSight])
  useEffect(() => {
    const talk = list.current
    const last = talk?.lastElementChild as HTMLElement | null
    if (!talk || !last) return
    // A new answer is read from its first line; anything else shows the end
    talk.scrollTop = turns.at(-1)?.role === 'assistant' && !busy ? last.offsetTop - talk.offsetTop : talk.scrollHeight
  }, [turns.length, busy])

  useEffect(() => { if (writing && list.current) list.current.scrollTop = list.current.scrollHeight }, [writing])

  const send = async (question: string, consent: boolean) => {
    const next: Turn[] = [...turns, { role: 'user', text: question }]
    setText('')
    setWaiting('')
    setError('')
    setBusy(true)
    setTurns(next)
    try {
      const answer = await api.ask(pid, { messages: next.map(({ role, text: t }) => ({ role, text: t })), consent, chat, view, item, screen: { filter: seen.filter, choices: seen.choices, last: seen.last, selected: seen.selected } }, setWriting)
      unmark()
      setChat(answer.chat)
      setTurns((all) => [...all, { role: 'assistant', text: answer.reply, actions: answer.actions }])
    } catch (e) {
      setTurns(turns)
      setText(question)
      setError(message(e))
    }
    setWriting('')
    setBusy(false)
  }
  const agree = async () => {
    try {
      setData(await api.aiMode(pid, data?.mode ?? 'advice', true))
      void send(waiting, true)
    } catch (e) {
      setError(message(e))
    }
  }
  const [files, setFiles] = useState<File[]>([])
  const [step, setStep] = useState('')
  const give = async () => {
    const said = text.trim()
    setBusy(true)
    setError('')
    try {
      if (files.some((f) => !isPdf(f))) return await startWith(said, files, pid, setStep)
      const own = !project.has_records, left = await savePdfs(pid, files, own, setStep), n = files.length - left
      setFiles([])
      setTurns((all) => [...all, { role: 'event', text: `${n} ${n === 1 ? 'PDF' : 'PDFs'} added.${left ? ` ${left} fit no paper for sure. Add them on the page for PDFs and choose the paper.` : ''}` }])
      onChanged()
      if (said) start(said, true)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
      setStep('')
    }
  }
  const start = (question: string, now = false) => {
    if ((busy && !now) || waiting || !question.trim()) return
    if (agreed || !ai.ready) void send(question.trim(), true)
    else setWaiting(question.trim())
  }

  useEffect(() => { if (question && !busy) { onAsked(); start(question) } }, [question])

  const mark = (turn: number, index: number, change: object) =>
    setTurns((all) => all.map((t, n) => (n === turn ? { ...t, actions: t.actions?.map((a, i) => (i === index ? { ...a, ...change } : a)) } : t)))
  /** What became of a suggestion is kept with the conversation */
  const settle = (turn: number, index: number, state: 'done' | 'dismissed', said: string) => {
    mark(turn, index, { state, error: '' })
    setTurns((all) => [...all, { role: 'event', text: said }])
    if (chat) void api.noteConversation(pid, chat, { turn, index, state, text: said }).catch(() => {}) // the change itself is saved
  }
  const [earlier, setEarlier] = useState<Conversation[] | null>(null)
  const showEarlier = () => (earlier ? setEarlier(null) : void api.conversations(pid).then(setEarlier, (e) => setError(message(e))))
  const reopen = (c: Conversation) => {
    if (c.kind === 'planning') { location.hash = `#/p/${pid}/chat`; return }
    void api.conversation(pid, c.id).then((r) => { setTurns(r.turns); setChat(r.id); setEarlier(null); setError('') }, (e) => setError(message(e)))
  }
  const fresh = () => { setTurns([]); setChat(''); setEarlier(null); setError('') }
  const approve = async (turn: number, index: number, action: AssistantAction) => {
    if (action.type === 'open' || action.type === 'compare') {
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
        await api.propose(pid, action.key!, null, true)
        result = 'The proposed values are ready to check on the extraction page.'
      } else if (action.what) {
        await api.autoRun(pid, action.what, { consent: true })
        result = 'DALIL is working on it. The panel shows how far it is.'
      } else {
        const done = await api.applySuggestion(pid, action, true)
        result = done.message
        const { searches } = done
        if (done.import) location.hash = `#/bring/${done.import}`
        if (done.analysis) location.hash = `#/p/${pid}/analysis/${done.analysis}`
        if (searches) {
          // Search cards that still wait must show, and run, the search from the changed protocol
          setTurns((all) => all.map((t) => ({ ...t, actions: t.actions?.map((a) => {
            const query = a.from_protocol && !a.state && searches[a.source!]
            return query ? { ...a, query, detail: a.detail.replace(a.query!, () => query) } : a
          }) })))
        }
      }
      settle(turn, index, 'done', result)
      onChanged()
    } catch (e) {
      mark(turn, index, { state: undefined, error: message(e) })
    }
  }

  const paper = view === 'extract' && project.field_count > 0 && project.papers.find((p) => p.key === item)?.has_pdf
  const reading = (view === 'screen' || view === 'fulltext') && !!item && !project.double
  const prompts = [...(reading ? ['What does this abstract say about each of my rules?'] : []), "What should I do next?", 'What are the weak spots of my review?', ...(paper ? ['Fill in this paper'] : ['Suggest synonyms for my search'])]
  return (
    <section className="assistant" aria-label="Assistant" ref={all}>
      <div className="assistant-head">
        <h2 className="grow">Ask about this project</h2>
        {!busy && <button className="link" aria-expanded={!!earlier} onClick={showEarlier}>History</button>}
        {turns.length > 0 && !busy && <button className="link" onClick={fresh}>New</button>}
      </div>
      {tip && data && !earlier && !busy && <Tip key={tip.id} project={project} tip={tip} data={data} setData={setData} reload={reload} here={view} lesson={!ai.ready} onMore={ai.ready && !works.problem ? () => start(`DALIL advises: “${tip.text}”. ${tip.why} What does this mean for my review, and how do I do it?`) : undefined} />}
      {earlier && (earlier.length ? <ul className="earlier">{earlier.map((c) => (
        <li key={c.kind + c.id}><button aria-current={c.id === chat && !!chat ? 'true' : undefined} onClick={() => reopen(c)}><span>{c.title}</span><small>{c.kind === 'planning' ? 'Planning' : when(c.last)}</small></button></li>
      ))}</ul> : <p className="muted">There are no earlier conversations in this project.</p>)}
      {!earlier && turns.length > 0 && (
        <ul className="talk" ref={list} aria-live="polite">
          {turns.map((t, n) => (
            <li key={n} className={t.role === 'user' ? 'user' : t.role === 'assistant' ? 'assistant-reply' : 'muted'}>
              <p>{t.text}</p>
              {t.actions?.map((a, i) => a.type === 'plot' ? (
                <figure className="card plot" key={i}>
                  <figcaption><strong>{a.title}</strong></figcaption>
                  <img src={api.resultFile(pid, a.analysis!, a.file!)} alt={a.title} />
                  <div className="row"><a className="button" href={api.resultFile(pid, a.analysis!, a.file!)} download>Save</a><a className="button" href={`#/p/${pid}/analysis`}>Open Analysis</a></div>
                </figure>
              ) : (
                <div className="card" key={i}>
                  <strong>{a.title}</strong>
                  {a.detail && <p>{a.detail}</p>}
                  {a.state === 'done' ? <span className="muted">Done</span> : a.state === 'dismissed' ? <span className="muted">Not used</span> : (
                    <div className="row">
                      <button className="primary" disabled={a.state === 'busy'} onClick={() => void approve(n, i, a)}>{a.state === 'busy' ? 'Working…' : a.button}</button>
                      {a.type !== 'open' && a.state !== 'busy' && (
                        <button onClick={() => settle(n, i, 'dismissed', `Not used: ${a.title}`)}>No</button>
                      )}
                    </div>
                  )}
                  {a.error && <p className="error" role="alert">{a.error}</p>}
                </div>
              ))}
            </li>
          ))}
          {busy && (writing ? <li className="assistant-reply" aria-live="off"><p>{writing}</p></li> : <li><Thinking what={step || undefined} /></li>)}
        </ul>
      )}
      {waiting ? (
        <div className="ask">
          <p>This sends your messages, the protocol, your search history, paper titles, values, judgements and results to {ai.name}, an outside service, and also what is open on your screen: the abstract of that paper and text you mark. Whole papers go only when you start it, or in the mode “Work with me”. DALIL asks only once for each project on this computer.</p>
          <div className="row">
            <button className="primary" onClick={() => void agree()}>Agree and send</button>
            <button onClick={() => { setText(waiting); setWaiting('') }}>Cancel</button>
          </div>
        </div>
      ) : (
        <>
          {ai.ready && (
            <p className="sees muted" title={agreed ? undefined : 'Until you agree, it only gets the title'}>
              <span className="cut">Sees: {[WHERE[view], seen.title, seen.filter].filter(Boolean).join(' · ')}</span>
              {seen.selected && <button className="link cut" title="Forget the marked text" onClick={unmark}>“{seen.selected.slice(0, 60)}” ×</button>}
              {!ai.local && agreed && <button className="link" title={`Nothing more goes to ${ai.name} until you agree again`} onClick={() => void api.aiMode(pid, data!.mode, false).then(setData, (e) => setError(message(e)))}>Stop sending</button>}
            </p>
          )}
          {works.problem && <p className="warn">{works.problem} <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>Open Settings</a></p>}
          {!ai.ready && <p className="muted">Without an AI I can take your files and run an analysis. For questions, <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>set up the AI</a>: one on this computer, or Google Gemini with a free key.</p>}
          {ai.ready && !turns.length && <><p className="muted">It knows your project and what is open on your screen. It suggests, and nothing changes until you approve.</p><div className="prompts">{prompts.map((p) => <button key={p} disabled={busy} onClick={() => start(p)}>{p}</button>)}</div></>}
          <Composer box={box} text={text} onText={setText} files={files} onFiles={project.draft ? undefined : setFiles} onSend={() => (files.length ? void give() : start(text))} disabled={busy} label="Ask the assistant" placeholder={ai.ready ? 'Ask, or attach files' : 'Attach files, or “run the analysis of …”'} />
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
