import { useEffect, useState } from 'react'
import { api, message, type OwnCheckState, type StudyRecord } from './api'
import { Marked, Verdicts, VERDICT } from './Evidence'
import { Citation, Status } from './Records'

type Stage = 'abstract' | 'fulltext'

/** A second judgement of some papers that the reviewer excluded. `paper` is the one on the page, if it is being judged. */
export function useOwnCheck(pid: string, stage: Stage, reviewer: string, when: unknown, current: string | undefined, open: (id: string) => void, changed: () => void) {
  const [check, setCheck] = useState<OwnCheckState | null>(null)
  const [going, setGoing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!when || !reviewer) return setCheck(null)
    let live = true
    api.ownCheck(pid, stage, reviewer).then((c) => live && setCheck(c), () => {}) // only an extra: the page works without it
    return () => { live = false }
  }, [pid, stage, reviewer, when])
  const next = (c: OwnCheckState) => {
    setGoing(c.left.length > 0)
    if (c.left.length) open(c.left[0])
  }
  const act = async (body: object) => {
    setBusy(true)
    setError('')
    try {
      const c = await api.changeOwnCheck(pid, { stage, reviewer_id: reviewer, ...body })
      setCheck(c)
      if (!('keep' in body)) next(c)
      else changed() // the tips and the final check look at it too
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const paper = going && check && current && check.left.includes(current) ? current : null
  return { check, paper, busy, error, act, resume: () => check && next(check), stop: () => setGoing(false) }
}

type Own = ReturnType<typeof useOwnCheck>

/** The offer, the way back into it, the papers to settle, or the result. `offer` once the stage is done. */
export function OwnCheck({ own, stage, offer, onOpen }: { own: Own; stage: Stage; offer: boolean; onOpen: (id: string) => void }) {
  const { check: c, busy, act } = own
  if (!c?.status || own.paper || (c.status === 'offer' && !offer)) return null
  const fulltext = stage === 'fulltext'
  return (
    <section className="sheet" aria-label="Second look">
      {c.status === 'offer' && <>
        <p><strong>Check your own exclusions.</strong> A good paper that is excluded by mistake is lost for good. {c.total < c.others ? `Judge ${c.total} of your ${c.others} exclusions again, picked at random.` : `Judge your ${c.total} exclusions once more.`}</p>
        <p className="muted">It works best after a day or more, when you no longer remember each {fulltext ? 'paper' : 'abstract'}. Nothing changes without you.</p>
        <div><button disabled={busy} onClick={() => void act({ action: 'start' })}>Check {c.total} papers again</button></div>
      </>}
      {c.status === 'open' && <div className="row"><span><strong>Second look:</strong> {c.done} of {c.total} done</span><button onClick={own.resume}>Continue</button></div>}
      {c.status === 'settle' && <>
        <p><strong>You judged {c.differ.length} of {c.total} differently this time.</strong> Which decision is right?</p>
        <ul className="plain settle-list">
          {c.differ.map((d) => (
            <li key={d.id}>
              <button className="link" onClick={() => onOpen(d.id)}>{d.title}</button>
              <p className="muted">First: {VERDICT.exclude}{d.reason && ` (${d.reason})`}. Now: {VERDICT[d.now]}.</p>
              <div className="row">
                <button disabled={busy} onClick={() => void act({ action: 'settle', id: d.id, keep: false })}>Change to {VERDICT[d.now]}</button>
                <button disabled={busy} onClick={() => void act({ action: 'settle', id: d.id, keep: true })}>Leave it out</button>
              </div>
            </li>
          ))}
        </ul>
      </>}
      {c.status === 'done' && <>
        <p className={c.back ? 'warn' : undefined}><strong>Second look done: {c.back} of {c.total} papers came back.</strong> {c.back ? c.others > 0 && 'There may be more like this, so go through your other exclusions too.' : 'You stayed with every exclusion.'}</p>
        {c.others > 0 && <p className="muted">This is a sample, not proof: among the other {c.others}, up to about {Math.ceil(100 * (c.most ?? 1))}% could still be wrong.</p>}
      </>}
      {own.error && <p className="error" role="alert">{own.error}</p>}
    </section>
  )
}

/** One paper without the first reason and without what Murph says */
export function OwnCheckPaper({ own, record: r, words, fulltext }: { own: Own; record: StudyRecord; words: Parameters<typeof Marked>[0]['words']; fulltext?: boolean }) {
  const c = own.check!
  return (
    <article className="abstract" key={r.id}>
      <h3>Second look: {c.done + 1} of {c.total}</h3>
      <progress value={c.done} max={c.total} aria-label="Papers judged again" />
      <p className="muted">You excluded this paper. Look for what speaks for keeping it{fulltext ? ' in the full text' : ''}. Your first reason and what Murph says are hidden.</p>
      <h2><Marked text={r.title || 'Untitled'} words={words} /></h2>
      <Status record={r} />
      <Citation record={r} />
      <p><Marked text={r.abstract ?? 'No abstract'} words={words} /></p>
      <div className="decide"><Verdicts label="Your decision now" value={null} disabled={own.busy} onChoose={(v) => void own.act({ action: 'answer', id: r.id, decision: v })} /></div>
      <div><button onClick={own.stop}>Stop for now</button></div>
      {own.error && <p className="error" role="alert">{own.error}</p>}
    </article>
  )
}
