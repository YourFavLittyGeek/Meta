import { useEffect, useMemo, useState } from 'react'
import { api, message, type Conversation } from './api'
import { Tile } from './Tile'

/** Tells the project page which conversation to open */
export const OPEN_CHAT = 'open-chat'
/** Asks the project page to show its conversation */
export const ASK = 'ask-murph'

/** The button for Murph: the conversation of this project, or the last one there was, or a new one on the start page. */
export async function askMurph(pid: string | null) {
  if (pid) return void dispatchEvent(new Event(ASK))
  const last = (await api.conversations().catch(() => []))[0]
  if (last) open(last)
  else { location.hash = '#/'; document.querySelector<HTMLTextAreaElement>('.composer textarea')?.focus() }
}
const open = (c: Conversation) => {
  if (c.kind === 'assistant') sessionStorage.setItem(OPEN_CHAT, c.id)
  location.hash = c.kind === 'planning' ? `#/p/${c.project}/chat` : `#/p/${c.project}`
}

/** "14:05" today, "Yesterday", then the date */
export const when = (iso: string) => {
  const d = new Date(iso), now = new Date()
  const days = Math.round((new Date(now.toDateString()).getTime() - new Date(d.toDateString()).getTime()) / 86_400_000)
  if (days === 0) return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (days === 1) return 'Yesterday'
  return d.toLocaleDateString([], { day: 'numeric', month: 'short', ...(d.getFullYear() === now.getFullYear() ? {} : { year: 'numeric' }) })
}

/** Every conversation with the AI, from the first message of each project on. */
export function HistoryPage() {
  const [all, setAll] = useState<Conversation[] | null>(null)
  const [find, setFind] = useState('')
  const [error, setError] = useState('')
  const load = () => api.conversations().then(setAll, (e) => setError(message(e)))
  useEffect(() => { document.title = 'Conversations · Murph'; void load() }, [])
  const shown = useMemo(() => all?.filter((c) => `${c.title} ${c.project_title}`.toLowerCase().includes(find.trim().toLowerCase())), [all, find])
  return (
    <main className="page wide">
      <h1>Conversations</h1>
      <p className="muted">Everything you asked the AI and what it answered. It is kept on this computer, with the project.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!!all?.length && <input type="search" aria-label="Find a conversation" placeholder="Find a conversation" value={find} onChange={(e) => setFind(e.target.value)} />}
      {all?.length === 0 && <div className="blank"><h2>No conversations yet</h2><p>Ask your first question on the start page.</p><a className="button primary" href="#/">Start a project</a></div>}
      {shown && all!.length > 0 && (
        <ul className="talks">
          {shown.map((c) => (
            <li key={c.project + c.id}>
              <button onClick={() => open(c)}>
                <Tile id={c.project} title={c.project_title} />
                <span className="grow"><b>{c.title}</b><small>{c.kind === 'planning' ? 'Planning' : 'Questions'} · {c.project_title}</small></span>
                <small>{c.messages} {c.messages === 1 ? 'message' : 'messages'} · {when(c.last)}</small>
              </button>
              {c.kind === 'assistant' && <button className="icon-button" aria-label={`Remove “${c.title}” from the list`} title="Remove from the list" onClick={() => void api.noteConversation(c.project, c.id, { remove: true }).then(load, (e) => setError(message(e)))}>×</button>}
            </li>
          ))}
          {!shown.length && <li className="muted">No conversation has these words.</li>}
        </ul>
      )}
    </main>
  )
}
