import { useState } from 'react'
import { api, type AutoState, type StudyRecord, type Verdict } from './api'
import type { StepProps } from './Auto'
import { Marked, reasons, VERDICT as WORDS, Verdicts } from './Evidence'

/** About 20 abstracts that the reviewer and the AI judge separately. */
export function AbstractPractice({ project, state, act, busy, agreed, consent, reviewerId }: StepProps) {
  const { practice } = state
  const [final, setFinal] = useState<Record<string, Verdict>>({})
  const pid = project.id
  const record = (id: string) => state.records.find((r) => r.id === id)
  const start = () => act(async () => {
    await api.practice(pid, { action: 'start' })
    return api.autoRun(pid, 'practice', { consent: agreed })
  })
  const readAll = (before?: () => Promise<unknown>) => act(async () => { await before?.(); return api.autoRun(pid, 'screen', { consent: agreed }) })

  if (practice.status === 'offer') {
    return (
      <>
        <h2>Practise first</h2>
        <section className="sheet">
        <p>You and DALIL each judge the same 20 abstracts, without seeing the other's answers. Then you compare, and correct your rules before DALIL reads all {state.records.length.toLocaleString()}. Your decisions count, so this is no extra work.</p>
        {consent}
        <div className="row"><button className="primary" disabled={busy || !agreed || !project.ai.ready} onClick={() => void start()}>Start the practice round</button><button disabled={busy || !agreed || !project.ai.ready} onClick={() => void readAll(() => api.practice(pid, { action: 'skip' }))}>Skip it and let DALIL read them all</button></div>
        </section>
      </>
    )
  }
  if (practice.status === 'decide') {
    const open = practice.items.filter((i) => !i.mine)
    const current = record(open[0].id)
    return (
      <>
        <h2>Practice round: {practice.items.length - open.length + 1} of {practice.items.length}</h2>
        <progress value={practice.items.length - open.length} max={practice.items.length} aria-label="Abstracts decided" />
        <p className="muted">Decide as your rules say. DALIL's answers stay hidden until you are done.</p>
        {current && <article className="sheet practice"><h3><Marked text={current.title} words={project.keywords} /></h3><p className="muted">{[current.authors[0], current.journal, current.year].filter(Boolean).join(', ')}</p><p><Marked text={current.abstract ?? 'No abstract'} words={project.keywords} /></p></article>}
        <Rules project={project} />
        <div className="decide"><Verdicts label="Your decision" value={null} onChoose={(v) => void act(() => api.practice(pid, { action: 'answer', id: open[0].id, decision: v }))} /></div>
      </>
    )
  }
  if (practice.status === 'waiting') {
    return (
      <>
        <h2>Your part is done</h2>
        {busy ? <p>DALIL still has {practice.ai_left} to read. The comparison appears here when it is done.</p> : <><p>DALIL has no answer yet for {practice.ai_left} of them.</p>{consent}<div className="row"><button className="primary" disabled={!agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(pid, 'practice', { consent: agreed }))}>Let DALIL read them</button></div></>}
      </>
    )
  }
  const differ = practice.items.filter((i) => i.mine !== i.ai)
  const lost = practice.items.filter((i) => i.mine === 'include' && i.ai === 'exclude').length
  const choice = (i: AutoState['practice']['items'][number]) => final[i.id] ?? i.mine!
  const finish = () => api.practice(pid, { action: 'finish', reviewer_id: reviewerId, decisions: Object.fromEntries(practice.items.map((i) => [i.id, choice(i)])) })
  const last = practice.items.length >= state.records.filter((r) => r.decision === null).length
  return (
    <>
      <h2>You agree on {practice.items.length - differ.length} of {practice.items.length}</h2>
      {lost > 0 ? <p className="warn">DALIL would have lost {lost} {lost === 1 ? 'paper' : 'papers'} that you include. Make your rules clearer before it reads the rest.</p>
        : <p>{differ.length ? 'DALIL lost no paper that you include. Look at the differences: an unclear rule is often the reason.' : 'Your rules work. DALIL can read the rest.'}</p>}
      {differ.length > 0 && (
        <ul className="options">
          {differ.map((i) => {
            const r: StudyRecord | undefined = record(i.id)
            const rule = project.criteria.exclusion.find((c) => c.code === r?.ai?.reason)?.text
            return (
              <li key={i.id}>
                <div><strong>{r?.title}</strong><p className="tally"><span><i className="bead" data-verdict={i.mine!} />You: {WORDS[i.mine!]}</span><span><i className="bead" data-verdict={i.ai!} />DALIL: {WORDS[i.ai!]}</span></p><p className="reason muted">{[i.ai === 'exclude' && rule, reasons(r?.ai?.why ?? null).conclusion].filter(Boolean).join('. ')}</p><details><summary>Abstract</summary><p>{r?.abstract}</p></details></div>
                <div className="row"><span className="muted">Final decision</span><Verdicts label={`Final decision for ${r?.title}`} value={choice(i)} onChoose={(v) => setFinal({ ...final, [i.id]: v })} /></div>
              </li>
            )
          })}
        </ul>
      )}
      <Rules project={project} />
      {!last && consent}
      <div className="bar">
        {last ? <button className="primary" disabled={busy || !reviewerId} onClick={() => void act(finish)}>Save my decisions</button>
          : <button className="primary" disabled={busy || !reviewerId || !agreed || !project.ai.ready} onClick={() => void readAll(finish)}>Save, then let DALIL read the rest</button>}
        {practice.items.length + 10 <= state.waiting + practice.items.length && <button disabled={busy || !reviewerId || !agreed || !project.ai.ready} onClick={() => void act(async () => { await finish(); await api.practice(pid, { action: 'start' }); return api.autoRun(pid, 'practice', { consent: agreed }) })}>Save and practise on 20 more</button>}
      </div>
    </>
  )
}

function Rules({ project }: Pick<StepProps, 'project'>) {
  return (
    <details>
      <summary>Your rules</summary>
      <ul className="plain">{project.criteria.inclusion.map((c) => <li key={c.code}>Include: {c.text}</li>)}{project.criteria.exclusion.map((c) => <li key={c.code}>Exclude: {c.text}</li>)}</ul>
      <p><a href={`#/p/${project.id}/protocol`}>Change the rules</a>. This round is kept meanwhile.</p>
    </details>
  )
}

/** Three papers the reviewer fills in before the AI reads them. */
export function PaperPractice({ project, state, act, busy, agreed, consent }: StepProps) {
  const { paper_practice: practice, field_count } = state
  const pid = project.id
  const send = (body: object) => act(() => api.practicePapers(pid, body))
  const read = (label: string, primary = true) => <button className={primary ? 'primary' : ''} disabled={busy || !agreed || !project.ai.ready} onClick={() => void act(() => api.autoRun(pid, 'practice_read', { consent: agreed }))}>{label}</button>
  if (practice.status === 'offer') {
    return (
      <section className="sheet">
        <h3>Practise on 3 papers first</h3>
        <p>You fill in 3 papers yourself. Then DALIL reads the same 3, and you see where it differs before it reads the rest. The values you fill in count.</p>
        <div className="row"><button className="primary" disabled={busy} onClick={() => void send({ action: 'start' })}>Start with 3 papers</button><button disabled={busy} onClick={() => void send({ action: 'skip' })}>Skip</button></div>
      </section>
    )
  }
  if (practice.status !== 'compare') {
    return (
      <section className="sheet">
        <h3>Practice: fill in these papers yourself</h3>
        <ul className="options">{practice.papers.map((p) => <li key={p.key}><div><strong>{p.title}</strong><p className="row"><a href={`#/p/${pid}/extract/${p.key}`}>{p.verified === field_count ? 'Look at the values' : 'Fill in the values'}</a><span className="muted">{p.verified} of {field_count} done</span></p></div></li>)}</ul>
        {practice.status === 'ready' ? <>{!busy && consent}<div>{read('Let DALIL read them, then compare')}</div></> : <p className="muted">Do not ask DALIL about these papers yet, or the comparison means little.</p>}
        <div><button className="link" disabled={busy} onClick={() => void send({ action: 'skip' })}>Stop practising</button></div>
      </section>
    )
  }
  const exact = practice.rows.filter((r) => !r.text)
  const differ = practice.rows.filter((r) => !r.same)
  return (
    <section className="sheet">
      <h3>{exact.length ? `DALIL gives your answer for ${exact.filter((r) => r.same).length} of ${exact.length} numbers and choices` : 'Compare your answers'}</h3>
      {differ.length ? <p className="muted">Where it is wrong, say more exactly what to look for. Every later paper is read with the new wording. Text often differs only in its words.</p> : <p>There are no differences. DALIL can read the rest.</p>}
      {differ.length > 0 && <ul className="options">{differ.map((r) => <Difference key={r.key + r.field_id} pid={pid} row={r} busy={busy} onSave={(description) => send({ action: 'describe', field_id: r.field_id, description })} />)}</ul>}
      {!busy && consent}
      <div className="row"><button className="primary" disabled={busy} onClick={() => void send({ action: 'finish' })}>Finish practising</button>{differ.length > 0 && read('Let DALIL try these again', false)}</div>
    </section>
  )
}

function Difference({ pid, row: r, busy, onSave }: { pid: string; row: AutoState['paper_practice']['rows'][number]; busy: boolean; onSave: (text: string) => Promise<void> }) {
  const [text, setText] = useState(r.description)
  return (
    <li>
      <div>
        <strong>{r.field}</strong>
        <p>You: {r.mine ?? 'nothing'}. DALIL: {r.ai ?? 'not found'}</p>
        {r.quote && <p className="reason muted">“{r.quote}” page {r.page}</p>}
        <p className="row"><a href={`#/p/${pid}/extract/${r.key}`}>{r.title}</a></p>
      </div>
      <form className="row nowrap describe" onSubmit={(e) => { e.preventDefault(); void onSave(text) }}><input className="grow" aria-label={`What to look for: ${r.field}`} placeholder="What to look for" value={text} onChange={(e) => setText(e.target.value)} /><button disabled={busy || text.trim() === r.description}>Save</button></form>
    </li>
  )
}
