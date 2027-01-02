import { QUESTION } from './AskPapers'
import { Fragment, useEffect, useRef, useState } from 'react'
import { api, message, type AssistantAction, type AutoVariable, type Conversation, type Project } from './api'
import { giveFiles, isPdf, savePdfs } from './attach'
import { expand } from './zip'
import { ImportCard, importTurns, keepImport, openImport, useImport } from './ChatImport'
import { Composer } from './Composer'
import { when } from './History'
import { Murph } from './Murph'
import { Variables } from './Plan'
import { Thinking } from './Thinking'
import { SaveFiles, SaveMenu } from './Picture'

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
  /** What Murph noticed by itself. It stands in the conversation like a message */
  notice: React.ReactNode
  /** The kind of notice: something must be fixed, or he is working */
  noticed: 'warning' | 'thinking' | 'rest'
}

const CONSENT = 'assistant-consent'

const GROUP: Record<string, string> = { 'each group': 'treatment and control separately', 'treatment group': 'treatment group only', 'control group': 'control group only' }

/** What will be collected, in short. Everything can be changed before it is added. */
function NewRows({ rows, open, onChange }: { rows: AutoVariable[]; open: boolean; onChange: (rows: AutoVariable[]) => void }) {
  const [editing, setEditing] = useState(false)
  if (editing && open) return <div className="own"><Variables rows={rows} onChange={onChange} /></div>
  return (
    <>
      <ul className="new-rows">{rows.filter((r) => r.name.trim()).map((r, n) => (
        <li key={n}><b>{r.name}</b> <span className="muted">{[r.type === 'choice' ? `one of: ${r.options}` : r.type + (r.unit ? ` in ${r.unit}` : ''), GROUP[r.who ?? ''], r.when && `at: ${r.when}`].filter(Boolean).join(', ')}</span></li>
      ))}</ul>
      {open && <button type="button" className="link same" onClick={() => setEditing(true)}>Change type, unit, group or time</button>}
    </>
  )
}

/** Answers and suggests. Every change waits for a click on its card. */
export function Assistant({ project, view, item, turns, setTurns, chat, setChat, unsaved, question, onAsked, onChanged, notice, noticed }: Props) {
  const { ai, id: pid } = project
  const [text, setText] = useState('')
  const [waiting, setWaiting] = useState('') // a question held back until the person agrees to send it
  const [agreed, setAgreed] = useState(ai.local || sessionStorage.getItem(CONSENT) === pid)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  // What Murph noticed comes after the messages that were there, and before what is asked from now on
  const [place, setPlace] = useState<number | null>(null)
  const list = useRef<HTMLUListElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    const talk = list.current
    const last = talk?.querySelector<HTMLElement>('[data-last]')
    if (!talk || !last || !turns.length) return
    // A new answer is read from its first line; anything else shows the end
    talk.scrollTop = turns.at(-1)?.role === 'assistant' && !busy ? last.offsetTop - talk.offsetTop : talk.scrollHeight
  }, [turns.length, busy])

  const send = async (question: string, consent: boolean) => {
    const next: Turn[] = [...turns, { role: 'user', text: question }]
    setText('')
    setWaiting('')
    setError('')
    setBusy(true)
    setPlace((n) => n ?? turns.length)
    setTurns(next)
    try {
      const answer = await api.ask(pid, { messages: next.map(({ role, text: t }) => ({ role, text: t })), consent, chat, view, item: view === 'extract' ? item : null })
      setChat(answer.chat)
      setTurns((all) => [...all, { role: 'assistant', text: answer.reply, actions: answer.actions }])
    } catch (e) {
      setTurns(turns)
      setText(question)
      setError(message(e))
    }
    setBusy(false)
  }
  const [follow, setFollow] = useState<(AssistantAction & { state?: 'busy' | 'done'; error?: string }) | null>(null) // what makes sense right after an approved change
  const [files, setFiles] = useState<File[]>([])
  const [step, setStep] = useState('')
  // Work done outside Murph is brought in here, in the chat: Murph reads the file, you check, and nothing is saved before you confirm
  const [importing, setImporting] = useState<string | null>(() => openImport(pid))
  const imp = useImport(pid, importing, ai)
  const startImport = (id: string) => { keepImport(pid, id); setImporting(id) }
  const importSaid = imp.data?.messages.length ?? 0
  useEffect(() => { // the import's newest message, and its card under it, come into view
    const talk = list.current
    if (!talk || !importing) return
    const last = talk.querySelector<HTMLElement>('.import-row')
    talk.scrollTop = last ? Math.max(0, last.offsetTop - talk.offsetTop - 220) : talk.scrollHeight
  }, [importSaid, importing, imp.busy])
  const stopImport = (said: string) => {
    setTurns((all) => [...all, ...importTurns(imp.data).map(({ role, text: t }) => ({ role, text: t } as Turn)), { role: 'event', text: said }])
    keepImport(pid, null)
    setImporting(null)
  }
  const talkToImport = async () => {
    const said = text.trim(), given = files
    setText('')
    setFiles([])
    try {
      await imp.say(said, given)
    } catch (e) {
      setText(said)
      setError(message(e))
    }
  }
  const give = async () => {
    const said = text.trim()
    setBusy(true)
    setError('')
    try {
      const all = await expand(files) // what is in a ZIP is given one by one
      if (all.some((f) => !isPdf(f))) {
        const { id } = await api.startBring({ pid, text: said, files: true })
        await giveFiles(id, all, setStep)
        setFiles([])
        setText('')
        startImport(id)
        return
      }
      const own = !project.has_records, left = await savePdfs(pid, all, own, setStep), n = all.length - left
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
    void api.conversation(pid, c.id).then((r) => { setTurns(r.turns); setChat(r.id); setPlace(null); setEarlier(null); setError('') }, (e) => setError(message(e)))
  }
  const goOn = async () => {
    if (!follow?.what) return
    setFollow({ ...follow, state: 'busy', error: '' })
    try {
      await api.autoRun(pid, follow.what, { consent: true })
      setFollow({ ...follow, state: 'done' })
      onChanged()
    } catch (e) {
      setFollow({ ...follow, error: message(e) })
    }
  }
  const fresh = () => { setFollow(null); setTurns([]); setChat(''); setPlace(null); setEarlier(null); setError('') }
  const approve = async (turn: number, index: number, action: AssistantAction) => {
    if (action.type === 'open' || action.type === 'compare') {
      if (action.question) sessionStorage.setItem(QUESTION, action.question)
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
        result = 'Murph is working on it. The panel shows how far it is.'
      } else {
        const done = await api.applySuggestion(pid, action, true)
        result = done.message
        const { searches } = done
        if (done.import) startImport(done.import)
        setFollow(done.next ?? null)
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
  const prompts = ["What should I do next?", 'What are the weak spots of my review?', ...(paper ? ['Fill in this paper'] : ['Suggest synonyms for my search'])]
  const tips = <li key="tips" className="noticed"><Murph size={30} mood={noticed} />{notice}</li>
  return (
    <section className="assistant" aria-label="Assistant">
      <div className="assistant-head">
        <h2 className="grow">Ask about this project</h2>
        {!busy && <button className="link" aria-expanded={!!earlier} onClick={showEarlier}>History</button>}
        {turns.length > 0 && !busy && <button className="link" onClick={fresh}>New</button>}
      </div>
      {earlier && (earlier.length ? <ul className="earlier">{earlier.map((c) => (
        <li key={c.kind + c.id}><button aria-current={c.id === chat && !!chat ? 'true' : undefined} onClick={() => reopen(c)}><span>{c.title}</span><small>{c.kind === 'planning' ? 'Planning' : when(c.last)}</small></button></li>
      ))}</ul> : <p className="muted">There are no earlier conversations in this project.</p>)}
      {!earlier && (
        <ul className="talk" ref={list} aria-live="polite">
          {turns.map((t, n) => (<Fragment key={n}>
            {n === place && tips}
            <li data-last={(n === turns.length - 1 && !busy) || undefined} className={t.role === 'user' ? 'user' : t.role === 'assistant' ? 'assistant-reply' : 'muted'}>
              {t.role === 'assistant' && <Murph size={30} />}
              <p>{t.role === 'assistant' ? t.text.replace(/\*\*(.+?)\*\*/g, '$1') : t.text}</p>
              {t.actions?.map((a, i) => a.type === 'plot' ? (
                <figure className="card plot" key={i}>
                  <figcaption><strong>{a.title}</strong></figcaption>
                  <img src={api.resultFile(pid, a.analysis!, a.file!)} alt={a.title} />
                  <div className="row">{a.file!.endsWith('.svg') ? <SaveMenu url={api.resultFile(pid, a.analysis!, a.file!)} name={a.title} /> : <SaveFiles what={a.title} files={[{ label: 'a file', url: api.resultFile(pid, a.analysis!, a.file!) }]} />}<a className="button" href={`#/p/${pid}/analysis`}>Open Analysis</a></div>
                </figure>
              ) : (
                <div className="card" key={i}>
                  <strong>{a.title}</strong>
                  {a.detail && <p>{a.detail}</p>}
                  {a.rows && <NewRows rows={a.rows} open={!a.state} onChange={(rows) => mark(n, i, { rows })} />}
                  {a.state === 'done' ? <span className="muted">Done</span> : a.state === 'dismissed' ? <span className="muted">Not used</span> : (
                    <div className="row">
                      <button className="primary" disabled={a.state === 'busy' || (a.rows && !a.rows.some((r) => r.name.trim()))} onClick={() => void approve(n, i, a)}>{a.state === 'busy' ? 'Working…' : a.button}</button>
                      {a.type !== 'open' && a.state !== 'busy' && (
                        <button onClick={() => settle(n, i, 'dismissed', `Not used: ${a.title}`)}>No</button>
                      )}
                    </div>
                  )}
                  {a.error && <p className="error" role="alert">{a.error}</p>}
                </div>
              ))}
            </li>
          </Fragment>))}
          {follow && <li><div className="card">
            <strong>{follow.title}</strong>
            <p>{follow.detail}</p>
            {follow.state === 'done' ? <span className="muted">Murph is working on it. The panel shows how far it is.</span> : (
              <div className="row"><button className="primary" disabled={follow.state === 'busy'} onClick={() => void goOn()}>{follow.button}</button><button onClick={() => setFollow(null)}>Later</button></div>
            )}
            {follow.error && <p className="error" role="alert">{follow.error}</p>}
          </div></li>}
          {(place === null || place >= turns.length) && tips}
          {importing && importTurns(imp.data).map((t, n, all) => (
            <li key={`import-${n}`} data-last={(n === all.length - 1 && !imp.busy) || undefined} className={t.role === 'user' ? 'user' : 'assistant-reply'}>
              {t.role === 'assistant' && <Murph size={30} mood={n === all.length - 1 && imp.data?.issues.some((i) => i.sure) ? 'warning' : 'rest'} />}
              <p>{t.text}</p>
              {t.changes.length > 0 && <ul className="changes">{t.changes.map((c) => <li key={c}>{c}</li>)}</ul>}
            </li>
          ))}
          {importing && <li className="import-row"><ImportCard run={imp} ai={ai} onStop={() => stopImport('You stopped bringing in the file. Nothing was saved.')} onDone={({ pdfs, left }) => {
            const d = imp.data!, s = d.summary
            const next = d.stage === 'papers' ? 'Go on with screening titles and abstracts.' : d.stage === 'final' ? 'Go on with the risk of bias and the analysis.' : s.to_read ? 'Go on with the full texts.' : 'Go on with the data of the included papers.'
            stopImport(`Brought in ${s.papers.toLocaleString()} ${s.papers === 1 ? 'paper' : 'papers'}${pdfs ? ` and ${pdfs} ${pdfs === 1 ? 'PDF' : 'PDFs'}` : ''}.${left ? ` ${left} ${left === 1 ? 'PDF fits' : 'PDFs fit'} no paper for sure. Add them on the page for PDFs.` : ''} ${next}`)
            onChanged()
          }} /></li>}
          {importing && imp.busy && <li data-last><Thinking murph what={imp.busy} /></li>}
          {busy && <li data-last><Thinking murph what={step || undefined} /></li>}
        </ul>
      )}
      {waiting ? (
        <div className="ask">
          <p>This sends your messages, the protocol, your search history, paper titles and saved results to {ai.name}, an outside service. The judgements and open points of the project are part of it. Abstracts and paper texts are not sent unless you approve that separately.</p>
          <div className="row">
            <button className="primary" onClick={() => { sessionStorage.setItem(CONSENT, pid); setAgreed(true); void send(waiting, true) }}>Agree and send</button>
            <button onClick={() => { setText(waiting); setWaiting('') }}>Cancel</button>
          </div>
        </div>
      ) : (
        <>
          {!ai.ready && !importing && <p className="muted">Without an AI I can take your files, add variables and run an analysis. For questions, <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>set up the AI</a>: one on this computer, or Google Gemini with a free key.</p>}
          {ai.ready && !turns.length && !importing && <><p className="muted">It knows your question, rules, searches, papers, judgements, results and open points. It suggests, and nothing changes until you approve.</p><div className="prompts">{prompts.map((p) => <button key={p} disabled={busy} onClick={() => start(p)}>{p}</button>)}</div></>}
          {importing
            ? <Composer box={box} text={text} onText={setText} files={files} onFiles={setFiles} onSend={() => void talkToImport()} disabled={!!imp.busy || !imp.data} label="Your message about the import" placeholder={imp.data?.files.length ? 'Tell me what to change, or “bring it in”' : 'Attach your file'} />
            : <Composer box={box} text={text} onText={setText} files={files} onFiles={project.draft ? undefined : setFiles} onSend={() => (files.length ? void give() : start(text))} disabled={busy} label="Ask the assistant" placeholder={ai.ready ? 'Ask, or attach files' : 'Attach files, or “collect age, dose, country”'} />}
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
