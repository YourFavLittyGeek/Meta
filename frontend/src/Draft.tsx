import { useState } from 'react'
import { api, message } from './api'
import { Thinking } from './Thinking'

export interface Ai { name: string; agreed: boolean; preparing: boolean; onStart: () => void }

/** One sentence of the paper, with a way to see it on its page */
export const Quote = ({ of, pdf }: { of: { quote: string; page: number }; pdf: string | null }) => (
  <blockquote className="proof">“{of.quote}” {pdf ? <a href={`${pdf}#page=${of.page}`} target="_blank" rel="noreferrer">Page {of.page}</a> : <span className="muted">Page {of.page}</span>}</blockquote>
)

/** A button that starts the AI. An outside service has to be agreed to once for each project. */
export function Ask({ ai, what, about, start, pid, primary = true, plain = false }: { ai: Ai; what: string; about: string; start: (consent: boolean) => Promise<unknown>; pid: string; primary?: boolean; plain?: boolean }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const go = async () => {
    setBusy(true)
    setError('')
    try {
      if (asking) await api.aiMode(pid, (await api.advice(pid)).mode, true)
      await start(true)
      setAsking(false)
      ai.onStart()
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <div className={plain ? 'ask-ai' : 'sheet'}>
      {asking ? <p>This sends text from this project, also from papers, to {ai.name}, an outside service. Murph asks only once for each project on this computer.</p> : about && <p>{about}</p>}
      <div className="row">
        <button type="button" className={primary ? 'primary' : undefined} disabled={busy || ai.preparing} onClick={() => (ai.agreed || asking ? void go() : setAsking(true))}>{ai.preparing ? 'Murph is working…' : asking ? 'Agree and start' : what}</button>
        {asking && <button type="button" onClick={() => setAsking(false)}>Cancel</button>}
      </div>
      {(busy || ai.preparing) && <Thinking murph what="Murph is working" />}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
