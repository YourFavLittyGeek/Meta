import { useEffect, useState } from 'react'
import { api, message, type Amstar } from './api'
import type { ViewProps } from './Workspace'
import { SaveFiles } from './Picture'

/** AMSTAR 2 about this review itself. Murph answers what it can see in the project, and every answer can be changed. */
export function AmstarPage({ project, panel, revision }: ViewProps) {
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
            <SaveFiles what="the AMSTAR 2 check" files={[{ label: 'Word', url: api.fileUrl(pid, 'amstar-2.docx') }]} />
          </div>
          <p className="muted">How far a strict reader could trust your review. Murph answers what it can see in this project. Change any answer that does not fit, and answer the rest.</p>
          {error && <p className="error" role="alert">{error}</p>}
          {data && <p className="tally"><strong>{!data.open ? data.rating : data.rating === 'High' ? 'Nothing wrong so far' : `${data.rating} so far`}</strong><span className="muted">{data.open ? `${data.open} ${data.open === 1 ? 'question is' : 'questions are'} open` : 'Every question is answered'}</span></p>}
          <ul className="findings sheet">
            {data?.rows.map((r) => (
              <li key={r.id}>
                <i className="bead" data-state={r.answer === null ? undefined : r.answer === 'no' ? (r.critical ? 'problem' : 'check') : 'verified'} />
                <div>
                  <strong id={`amstar-${r.id}`}>{r.id}. {r.text}</strong>
                  <p className="muted">{r.critical && 'Critical. '}{r.why}{r.own && r.own !== r.proposed && r.proposed ? ` Murph would say ${r.answers.find((a) => a.id === r.proposed)?.name.toLowerCase()}.` : ''}</p>
                </div>
                <select className="auto" aria-labelledby={`amstar-${r.id}`} value={r.answer ?? ''} onChange={(e) => answer(r.id, e.target.value)}>
                  <option value="">{r.proposed && r.own ? 'Back to Murph’s answer' : 'Open'}</option>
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
