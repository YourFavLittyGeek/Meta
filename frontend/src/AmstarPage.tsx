import { useEffect, useState } from 'react'
import { api, message, type Amstar } from './api'
import { Ask } from './Draft'
import type { ViewProps } from './Workspace'

/** AMSTAR 2 about this review itself. DALIL answers what it can see in the project, and every answer can be changed. */
export function AmstarPage({ project, panel, revision, agreed, preparing, refreshAdvice }: ViewProps) {
  const pid = project.id
  const [data, setData] = useState<Amstar | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void api.amstar(pid).then(setData, (e) => setError(message(e))), [pid, revision, project])
  const answer = (id: string, value: string) => void api.answerAmstar(pid, id, value).then((d) => { setData(d); setError('') }, (e) => setError(message(e)))
  return (
    <div className="columns">
      <main>
        <div className="final amstar">
          <div className="files-top">
            <h2>AMSTAR 2 self-check</h2>
            <a className="button" href={api.fileUrl(pid, 'amstar-2.docx')} download>Save as Word</a>
          </div>
          <p className="muted">How far a strict reader could trust your review. DALIL answers what it can see in this project. Change any answer that does not fit, and answer the rest.</p>
          {error && <p className="error" role="alert">{error}</p>}
          {data && <p className="tally"><strong>{!data.open ? data.rating : data.rating === 'High' ? 'Nothing wrong so far' : `${data.rating} so far`}</strong><span className="muted">{data.open ? `${data.open} ${data.open === 1 ? 'question is' : 'questions are'} open` : 'Every question is answered'}</span></p>}
          {data && project.ai.ready && !data.rows.some((r) => r.draft) && <Ask pid={pid} primary={false} ai={{ name: project.ai.name, agreed, preparing, onStart: refreshAdvice }} what="Say what my project shows" about="For open questions about your studies and results, DALIL can write down what your project shows. You still answer." start={(consent) => api.autoRun(pid, 'checklist', { consent })} />}
          <ul className="findings sheet">
            {data?.rows.map((r) => (
              <li key={r.id}>
                <i className="bead" data-state={r.answer === null ? undefined : r.answer === 'no' ? (r.critical ? 'problem' : 'check') : 'verified'} />
                <div>
                  <strong id={`amstar-${r.id}`}>{r.id}. {r.text}</strong>
                  <p className="muted">{r.critical && 'Critical. '}{r.why}{r.own && r.own !== r.proposed && r.proposed ? ` DALIL would say ${r.answers.find((a) => a.id === r.proposed)?.name.toLowerCase()}.` : ''}</p>
                  {r.draft && <details open={r.answer === null}><summary>What your project shows, drafted by DALIL</summary><p>{r.draft.text}</p></details>}
                </div>
                <select className="auto" aria-labelledby={`amstar-${r.id}`} value={r.answer ?? ''} onChange={(e) => answer(r.id, e.target.value)}>
                  <option value="">{r.proposed && r.own ? 'Back to DALIL’s answer' : 'Open'}</option>
                  {r.answers.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select>
              </li>
            ))}
          </ul>
          <p className="muted">A no to one critical question gives Low, to two or more Critically low. Made for reviews of interventions, so not every question fits other reviews.</p>
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
