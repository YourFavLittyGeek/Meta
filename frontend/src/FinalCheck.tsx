import { useEffect, useState } from 'react'
import { api, message, type FinalCheckData, type Review } from './api'
import { AmstarPage } from './AmstarPage'
import { Ask } from './Draft'
import { PrismaList } from './PrismaList'
import type { ViewProps } from './Workspace'

/** The weak points of the review, found by fixed rules, so they can be fixed or reported before anyone else finds them. */
export function FinalCheck(props: ViewProps) {
  return props.itemKey === 'amstar' ? <AmstarPage {...props} /> : props.itemKey === 'prisma' ? <PrismaList {...props} /> : <Check {...props} />
}

function Check({ project, reviewerId, panel, revision, reload, agreed, preparing, refreshAdvice }: ViewProps) {
  const pid = project.id
  const [data, setData] = useState<FinalCheckData | null>(null)
  const [review, setReview] = useState<Review | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => void api.finalCheck(pid).then(setData, (e) => setError(message(e))), [pid, revision])
  useEffect(() => void api.review(pid).then(setReview, () => {}), [pid, revision])
  const look = async () => {
    setBusy(true)
    setError('')
    try {
      setData(await api.checkPapers(pid))
      void reload()
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const fits = async (version: number) => {
    setBusy(true)
    setError('')
    try {
      await api.stillFits(pid, version, reviewerId)
      setData(await api.finalCheck(pid))
      void reload()
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const items = data?.groups.flatMap((g) => g.items) ?? []
  const must = items.filter((i) => i.must).length
  const online = data?.online
  return (
    <div className="columns">
      <main>
        <div className="final">
          <h2>Final check</h2>
          <p className="muted">What a strict reader would ask before you publish. Murph finds these with fixed rules, and it changes nothing.</p>
          {error && <p className="error" role="alert">{error}</p>}
          {!data && !error && <p className="muted">Loading…</p>}
          {data && items.length > 0 && <p className="tally"><span><i className="bead" data-state="problem" />{must} to fix</span><span><i className="bead" data-state="check" />{items.length - must} to think about</span></p>}
          {data && !data.groups.length && <p>There is nothing to check yet. Search for papers first.</p>}
          {online && online.numbered > 0 && (
            <section className="sheet" data-ask={!online.date || online.waiting > 0 || undefined}>
              <h3>Retracted papers and wrong details</h3>
              <p>{online.date
                ? <>Looked up on {new Date(online.date).toLocaleDateString()} in {online.asked.join(' and ')}.{online.waiting > 0 && ` ${online.waiting.toLocaleString()} ${online.waiting === 1 ? 'paper has' : 'papers have'} been added since.`}</>
                : 'Not looked up yet. Murph asks OpenAlex and PubMed whether a paper was retracted, and whether its title, year and first author fit its DOI.'}</p>
              {online.failed.length > 0 && <p className="warn">{online.failed.join(' and ')} could not be reached. Try again later.</p>}
              <div className="row">
                <button className={online.date && !online.waiting ? undefined : 'primary'} disabled={busy} onClick={() => void look()}>{busy ? 'Looking up…' : online.date ? 'Look up again' : `Look up ${online.numbered.toLocaleString()} ${online.numbered === 1 ? 'paper' : 'papers'}`}</button>
                <span className="muted">Needs the internet. Only DOIs and PubMed numbers are sent.</span>
              </div>
            </section>
          )}
          {data?.fits && (
            <section className="sheet" data-ask>
              <h3>The protocol changed after work was done</h3>
              <p>Look at the stages below. Change what no longer fits. If all of it still does, say so here, and it is kept under your name.</p>
              <div className="row">
                <button disabled={busy || !reviewerId} onClick={() => void fits(data.fits!.version)}>It all fits version {data.fits.version}</button>
                {!reviewerId && <span className="muted">Enter your name in the panel first.</span>}
              </div>
            </section>
          )}
          {data?.groups.map((g) => (
            <section className="sheet" key={g.name}>
              <h3>{g.name}</h3>
              <ul className="findings">
                {g.items.map((i) => (
                  <li key={i.text}>
                    <i className="bead" data-state={i.must ? 'problem' : 'check'} role="img" aria-label={i.must ? 'To fix' : 'To think about'} />
                    <div>
                      <strong>{i.text}</strong>
                      <p className="muted">{i.why}</p>
                      {i.papers.length > 0 && <details><summary>Show {i.papers.length === 1 ? 'it' : `all ${i.papers.length}`}</summary><ul>{i.papers.map((p, n) => <li key={n}>{p}</li>)}</ul></details>}
                    </div>
                    {i.view && <a className="button" href={`#/p/${pid}/${i.view}`}>Open</a>}
                  </li>
                ))}
                {g.passed.map((p) => <li key={p}><i className="bead" data-state="verified" role="img" aria-label="Fine" /><div className="muted">{p}</div></li>)}
              </ul>
            </section>
          ))}
          {data && data.groups.length > 0 && (
            <section className="sheet">
              <h3>A second look by the AI</h3>
              {review && (review.remarks.length ? (
                <ul className="findings">
                  {review.remarks.map((r) => (
                    <li key={r.text}>
                      <i className="bead" data-state="check" role="img" aria-label="To think about" />
                      <div><strong>{r.text}</strong><p className="muted">{r.advice}</p><details><summary>What it rests on</summary><ul>{r.facts.map((f) => <li key={f}>{f}</li>)}</ul></details></div>
                    </li>
                  ))}
                </ul>
              ) : <p>It found nothing to add on {new Date(review.date).toLocaleDateString()}.</p>)}
              {review && <p className="muted">{review.changed ? 'The project has changed since. ' : ''}These are ideas, and they can be wrong. You decide.</p>}
              {project.ai.ready
                ? <Ask plain pid={pid} primary={!review} ai={{ name: project.ai.name, agreed, preparing, onStart: refreshAdvice }} what={review ? 'Look again' : 'Read through my review'} about={review ? '' : 'It reads the state of the project, not the papers, and points out weak spots that rules cannot see.'} start={(consent) => api.autoRun(pid, 'review', { consent })} />
                : <p className="muted">Set up the AI in Settings to have it read through your review.</p>}
            </section>
          )}
          {data && data.groups.length > 0 && (
            <section className="sheet row">
              <div className="grow"><h3>PRISMA 2020 checklist</h3><p className="muted">Where each item stands, and sentences for the ones that your project can answer.</p></div>
              <a className="button" href={`#/p/${pid}/check/prisma`}>Open</a>
            </section>
          )}
          {data && data.groups.length > 0 && (
            <section className="sheet row">
              <div className="grow"><h3>AMSTAR 2 self-check</h3><p className="muted">16 questions that readers use to judge a review. Murph answers what it can see in this project.</p></div>
              <a className="button" href={`#/p/${pid}/check/amstar`}>Open</a>
            </section>
          )}
          {data && data.groups.length > 0 && <p className="muted">This list cannot tell whether your question, your choices or your conclusions are right. That stays with you.</p>}
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
