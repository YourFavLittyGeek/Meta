import { useEffect, useState } from 'react'
import { api, message, type Judgement, type RobData, type RobKind, type RobPaper, type RobRules } from './api'
import { Ask, Quote, type Ai } from './Draft'
import { Picture, SaveFiles } from './Picture'
import type { ViewProps } from './Workspace'

const beadOf = (overall?: string) => (!overall ? undefined : /^(low(?! confidence)|high confidence|no concerns)/i.test(overall) ? 'include' : /^(high|very high|serious|critical|low confidence)/i.test(overall) ? 'exclude' : 'uncertain')
const cap = (s: string) => s[0].toUpperCase() + s.slice(1)

const about = (j: Judgement) => `${cap(j.overall)} risk`.replace(/(concerns|information|confidence) risk$/i, '$1')

export function RiskOfBias({ project, itemKey, reviewerId, reload, open, panel, revision, agreed, preparing, refreshAdvice }: ViewProps) {
  const [data, setData] = useState<RobData | null>(null)
  const [outcome, setOutcome] = useState('')
  const [kind, setKind] = useState<RobKind>('risk_of_bias')
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    api.rob(project.id, outcome, reviewerId, kind).then((d) => live && setData(d), (e) => live && setError(message(e)))
    return () => {
      live = false
    }
  }, [project.id, project.double, outcome, reviewerId, kind, revision])
  const ready = (p: RobPaper) => !!p.judgement || !!p.general || p.mine
  const paper = data?.papers.find((p) => p.id === itemKey) ?? data?.papers.find((p) => !ready(p)) ?? data?.papers[0]
  const current = paper?.id
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])
  const done = data?.papers.filter((p) => p.judgement || p.general).length ?? 0
  const next = data?.papers.find((p) => !ready(p) && p.id !== current)
  const said = (p: RobPaper) => p.disagreement ? 'Disagreement' : p.mine ? 'Waits for the other' : p.judgement ? about(p.judgement) : p.general ? `${about(p.general)}, all outcomes` : 'Not judged'
  return (
    <div className="columns with-list">
      {data && data.papers.length > 0 && (
        <section className="records" aria-label="Papers">
          <ul>{data.papers.map((p) => (
            <li key={p.id}><button aria-current={p.id === current || undefined} onClick={() => open(p.id)}>
              <i className="bead" data-verdict={p.disagreement ? 'uncertain' : beadOf((p.judgement ?? p.general)?.overall)} /><span className="record-title">{p.title}</span>
              <span className="muted">{[p.year, said(p)].filter(Boolean).join(' · ')}</span>
            </button></li>
          ))}</ul>
        </section>
      )}
      <main>
        {error && <p className="error" role="alert">{error}</p>}
        {data && !paper && <div className="blank"><h2>No papers yet</h2><p>Papers appear here once they pass abstract screening, or when you add a PDF for extraction.</p></div>}
        {data && paper && (
          <div className="setup wide">
            <div><h2>{paper.title}</h2>{paper.year && <p className="muted">{paper.year}</p>}</div>
            {paper.report && <p><a href={api.pdfUrl(project.id, paper.report)} target="_blank" rel="noreferrer">Open the PDF in a new tab</a></p>}
            {data.trust && (
              <div className="seg" role="group" aria-label="What you judge">
                {([['risk_of_bias', 'Risk of bias'], ['trust', 'Can it be trusted?']] as const).map(([id, name]) => <button key={id} aria-pressed={kind === id} onClick={() => setKind(id)}>{name}</button>)}
              </div>
            )}
            {data.outcomes.length > 0 && (
              <label>Outcome
                <select value={outcome} onChange={(e) => setOutcome(e.target.value)}>
                  <option value="">All outcomes</option>
                  {data.outcomes.map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
              </label>
            )}
            <Judge
              key={`${data.kind}|${paper.id}|${outcome}|${reviewerId}|${paper.disagreement}|${JSON.stringify(paper.judgement ?? paper.general)}`} data={data} paper={paper} pid={project.id} outcome={outcome} reviewerId={reviewerId}
              ai={project.double || !project.ai.ready ? null : { name: project.ai.name, agreed, preparing, onStart: refreshAdvice }}
              onSaved={(d) => {
                setData(d)
                void reload()
              }}
            />
            {data.papers.some((p) => p.judgement || p.disagreement) && <div className="row save-row"><SaveFiles what="all judgements" files={[{ label: 'Excel', url: api.fileUrl(project.id, 'risk-of-bias.xlsx'), file: 'risk-of-bias.xlsx' }]} /></div>}
            {data.figures.map((id) => (
              <section key={id}>
                <h3 aria-level={2}>All studies{outcome && `, ${outcome}`}: {data.tools.find((t) => t.id === id)!.name}</h3>
                {/* The count makes the browser load the figure again after each judgement */}
                <Picture url={`${api.robFigure(project.id, id, outcome)}&n=${JSON.stringify(data.papers.map((p) => p.judgement)).length}-${done}`} name={`risk-of-bias-${id}`} alt={`${data.kind === 'trust' ? 'Trustworthiness' : 'Risk of bias'} for each study and question`} />
                <Picture url={`${api.robFigure(project.id, id, outcome)}&look=summary&n=${JSON.stringify(data.papers.map((p) => p.judgement)).length}-${done}`} name={`risk-of-bias-summary-${id}`} alt={`${data.kind === 'trust' ? 'Trustworthiness' : 'Risk of bias'}: share of studies with each judgement, for each question`} />
              </section>
            ))}
          </div>
        )}
      </main>
      <aside aria-label="Project status">
        {data && paper && (
          <section aria-live="polite">
            <h2>{done === data.papers.length ? 'All papers are judged' : `${done} of ${data.papers.length} papers judged`}</h2>
            <progress max={data.papers.length} value={done} aria-label="Papers judged" />
            {next && ready(paper) ? <button className="next" onClick={() => open(next.id)}>Next: {next.title}</button>
              : done === data.papers.length && <a className="button next" href={`#/p/${project.id}/analysis/new`}>Next: run the analysis</a>}
            <p className="muted">New analyses use these judgements. Analyses you already saved don't change.</p>
          </section>
        )}
        {panel}
      </aside>
    </div>
  )
}

function Judge({ data, paper, pid, outcome, reviewerId, ai, onSaved }: { ai: Ai | null; data: RobData; paper: RobPaper; pid: string; outcome: string; reviewerId: string; onSaved: (d: RobData) => void }) {
  const saved = paper.judgement
  const start = saved ?? paper.general
  const [toolId, setToolId] = useState(start?.tool ?? paper.opinions[0]?.tool ?? data.default_tool)
  const tool = data.tools.find((t) => t.id === toolId)!
  const [answers, setAnswers] = useState<(string | null)[]>(start?.answers ?? tool.items.map(() => null))
  const [signals, setSignals] = useState<Record<string, string>>(start?.signals ?? {})
  const [effect, setEffect] = useState(start?.effect ?? 'assignment')
  const [overall, setOverall] = useState(start?.overall ?? '')
  const [note, setNote] = useState(start?.note ?? '')
  const [rules, setRules] = useState<RobRules | null>(null)
  const [error, setError] = useState('')
  const draft = paper.draft[toolId]
  const quote = (q: string) => draft && (draft.evidence[q] ? <Quote of={draft.evidence[q]} pdf={paper.report ? api.pdfUrl(pid, paper.report) : null} /> : draft.asked.includes(q) && <p className="muted nothing">Murph gave no sentence for this. Look in the paper.</p>)
  const complete = answers.every((a) => a !== null)
  const state = JSON.stringify([toolId, effect, signals, answers])
  useEffect(() => {
    let live = true
    api.suggestRob(pid, { tool: toolId, answers, signals, effect }).then((r) => live && setRules(r), () => {})
    return () => {
      live = false
    }
  }, [state])
  const suggested = complete ? rules?.overall : null
  const changed = !saved || state !== JSON.stringify([saved.tool, saved.effect, saved.signals, saved.answers]) || overall !== saved.overall || note.trim() !== saved.note
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        setError('')
        api.saveRob(pid, { id: paper.id, tool: toolId, answers, overall, note, signals, effect, outcome, reviewer_id: reviewerId }).then(onSaved, (x) => setError(message(x)))
      }}
    >
      <section>
        {paper.general && <p className="notice">The judgement for all outcomes counts here. Change it and save if this outcome needs its own.</p>}
        {paper.mine && <p className="notice">Your judgement is saved. It opens together with the one of the other reviewer. Until then you can judge again, and the new one counts.</p>}
        {paper.disagreement && (
          <div className="sheet">
            <p>The two judgements differ. Talk them over, then save the one you agree on below. Both stay in the Excel file.</p>
            <table className="compare"><thead><tr><th scope="col">Part</th>{paper.opinions.map((o) => <th key={o.reviewer} scope="col">{o.reviewer}</th>)}</tr></thead>
              <tbody>
                {paper.opinions[0].tool === paper.opinions[1].tool
                  ? tool.items.map((item, i) => <tr key={item} data-differs={paper.opinions[0].answers[i] !== paper.opinions[1].answers[i] || undefined}><th scope="row">{item}</th>{paper.opinions.map((o) => <td key={o.reviewer}>{cap(o.answers[i])}</td>)}</tr>)
                  : <tr><th scope="row">Tool</th>{paper.opinions.map((o) => <td key={o.reviewer}>{data.tools.find((t) => t.id === o.tool)!.name}</td>)}</tr>}
                <tr><th scope="row">Overall</th>{paper.opinions.map((o) => <td key={o.reviewer}><strong>{cap(o.overall)}</strong></td>)}</tr>
                {paper.opinions.some((o) => o.note) && <tr><th scope="row">Note</th>{paper.opinions.map((o) => <td key={o.reviewer}>{o.note}</td>)}</tr>}
              </tbody></table>
          </div>
        )}
        {data.kind === 'trust' && <p className="muted">Look for signs that the trial has serious errors or did not happen as described. Best done before you extract. Serious concerns are no proof of misconduct. Decide in the protocol what you do with such trials.</p>}
        {data.tools.length > 1 && <label>Tool
          <select value={toolId} onChange={(e) => {
            const t = data.tools.find((x) => x.id === e.target.value)!
            setToolId(t.id)
            setAnswers(t.items.map(() => null))
            setSignals({})
            setOverall('')
          }}>
            {data.tools.map((t) => <option key={t.id} value={t.id}>{t.name}: {t.use.toLowerCase()}</option>)}
          </select>
        </label>}
        {toolId === 'rob2' && (
          <>
            <label>Which effect is judged?
              <select value={effect} onChange={(e) => setEffect(e.target.value)}>{Object.entries(data.effects).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select>
            </label>
            <p className="muted">Open a part to answer its questions, and the rules of RoB 2 give a judgement for it. The questions are short descriptions for trials with parallel groups. <a href={data.guidance} target="_blank" rel="noreferrer">Read the official questions and guidance</a>.</p>
          </>
        )}
        {!saved && !paper.mine && data.kind !== 'trust' && toolId !== 'inspect_sr' && (draft ? (
          <div className="sheet draft">
            <p><strong>Murph looked through the paper</strong> and found a sentence for {Object.keys(draft.evidence).length} of {draft.asked.length} questions. An AI can misread a paper, so read each sentence. {Object.keys(draft.signals).length > 0 ? 'You answer the rest, and you judge each part.' : 'You choose each answer.'}</p>
            {toolId === 'rob2' && Object.keys(draft.signals).some((q) => !signals[q]) && <div className="row"><button type="button" className="primary" onClick={() => { setEffect('assignment'); setSignals({ ...draft.signals, ...signals }) }}>Fill in these answers</button></div>}
          </div>
        ) : ai && paper.report && <Ask ai={ai} what="Find the sentences in the paper" about="Each one comes with its page. You judge." start={(consent) => api.draftBias(pid, paper.id, toolId, consent)} pid={pid} />)}
        <ol className="questions">
          {tool.items.map((item, i) => {
            const asked = rules?.asked?.[i]
            const leads = toolId === 'rob2' ? rules?.domains?.[i] : null
            return (
              <li key={item}>
                <div>
                  <Choices label={item} options={tool.answers[i]} value={answers[i]} onPick={(a) => setAnswers(answers.map((x, n) => (n === i ? a : x)))} />
                  {!asked && draft && toolId !== 'rob2' && (
                    <>
                      {quote(String(i + 1))}
                      {draft.answers[i] && draft.answers[i] !== answers[i] && <p className="muted">Murph suggests “{draft.answers[i]}”. <button type="button" className="link" onClick={() => setAnswers(answers.map((x, n) => (n === i ? draft.answers[i] : x)))}>Use it</button></p>}
                    </>
                  )}
                  {asked && (
                    <details className="signals">
                      <summary>Questions<span className="muted"> {asked.filter((q) => signals[q]).length} of {asked.length} answered</span></summary>
                      {asked.map((q) => (
                        <div key={q}><label><span>{data.questions[q].number} {data.questions[q].text}</span>
                          <select value={signals[q] ?? ''} onChange={(e) => setSignals({ ...signals, [q]: e.target.value })}>
                            <option value="" disabled>Choose</option>
                            {data.questions[q].answers.map((a) => <option key={a} value={a}>{data.answers[a]}</option>)}
                          </select>
                        </label>{quote(q)}</div>
                      ))}
                    </details>
                  )}
                  {leads && <p className="muted">By the rules, these answers give “{leads}”. {answers[i] !== leads && <><button type="button" className="link" onClick={() => setAnswers(answers.map((x, n) => (n === i ? leads : x)))}>Use it</button>{answers[i] !== null && ' or explain in the note why you judge it differently.'}</>}</p>}
                </div>
              </li>
            )
          })}
        </ol>
        <p className="muted">{answers.filter((a) => a !== null).length} of {answers.length} judged</p>
        <div className="sheet">
        <Choices label={data.kind === 'trust' ? 'Can the trial be trusted?' : toolId === 'amstar2' ? 'Confidence in the review' : 'Overall risk of bias'} options={tool.overall} value={overall} onPick={setOverall} strong />
        {suggested && <p className="muted">By the rule of {tool.rule}, these answers give “{suggested}”.{suggested !== overall && overall && ' Explain in the note why you judge it differently.'}{toolId.startsWith('rob2') && answers.filter((a) => a === 'some concerns').length > 1 && suggested !== 'high' && ' With some concerns in several parts, “high” can be right too.'}</p>}
        <label>Note<textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        {!reviewerId && <p className="muted">{data.double ? 'Choose your name in the panel first.' : 'Enter your name in the panel first, so the judgement is recorded under it.'}</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row">
          <button className="primary" disabled={!reviewerId || !complete || !overall || !changed}>{paper.disagreement ? 'Save the joint judgement' : saved ? 'Save the change' : 'Save'}</button>
          {saved && !changed && <span className="muted">Saved</span>}
        </div>
        </div>
      </section>
    </form>
  )
}

function Choices({ label, options, value, onPick, strong }: { label: string; options: string[]; value: string | null; onPick: (v: string) => void; strong?: boolean }) {
  return (
    <div className="choices" role="group" aria-label={label}>
      <span>{strong ? <strong>{label}</strong> : label}</span>
      <div className="row">{options.map((o) => <button type="button" key={o} data-verdict={strong ? beadOf(o) : undefined} aria-pressed={o === value} onClick={() => onPick(o)}>{cap(o)}</button>)}</div>
    </div>
  )
}
