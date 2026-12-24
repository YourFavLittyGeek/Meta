import { useEffect, useState } from 'react'
import { api, message, type RobData, type RobPaper } from './api'
import { Picture } from './Picture'
import type { ViewProps } from './Workspace'

const beadOf = (overall?: string) => (!overall ? undefined : /^low/i.test(overall) ? 'include' : /^(high|serious|critical)/i.test(overall) ? 'exclude' : 'uncertain')
const cap = (s: string) => s[0].toUpperCase() + s.slice(1)

export function RiskOfBias({ project, itemKey, reviewerId, reload, open, panel }: ViewProps) {
  const [data, setData] = useState<RobData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.rob(project.id).then(setData, (e) => setError(message(e)))
  }, [project.id])
  const paper = data?.papers.find((p) => p.id === itemKey) ?? data?.papers.find((p) => !p.judgement) ?? data?.papers[0]
  const current = paper?.id
  useEffect(() => {
    if (current && current !== itemKey) open(current, true)
  }, [current, itemKey, open])
  const done = data?.papers.filter((p) => p.judgement).length ?? 0
  const next = data?.papers.find((p) => !p.judgement && p.id !== current)
  return (
    <div className="columns with-list">
      {data && data.papers.length > 0 && (
        <section className="records" aria-label="Papers">
          <ul>{data.papers.map((p) => (
            <li key={p.id}><button aria-current={p.id === current || undefined} onClick={() => open(p.id)}>
              <i className="bead" data-verdict={beadOf(p.judgement?.overall)} /><span className="record-title">{p.title}</span>
              <span className="muted">{[p.year, p.judgement ? `${cap(p.judgement.overall)} risk`.replace(/(concerns|information) risk$/i, '$1') : 'Not judged'].filter(Boolean).join(' · ')}</span>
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
            <Judge
              key={paper.id} data={data} paper={paper} pid={project.id} reviewerId={reviewerId}
              onSaved={(d) => {
                setData(d)
                void reload()
              }}
            />
            {data.figures.length > 0 && <div><a className="button" href={api.fileUrl(project.id, 'risk-of-bias.xlsx')} download="risk-of-bias.xlsx">Save all judgements as Excel</a></div>}
            {data.figures.map((id) => (
              <section key={id}>
                <h3 aria-level={2}>All studies: {data.tools.find((t) => t.id === id)!.name}</h3>
                {/* The count makes the browser load the figure again after each judgement */}
                <Picture url={`${api.robFigure(project.id, id)}?${JSON.stringify(data.papers.map((p) => p.judgement)).length}-${done}`} name={`risk-of-bias-${id}`} alt="Risk of bias for each study and question" />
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
            {next && paper.judgement ? <button className="next" onClick={() => open(next.id)}>Next: {next.title}</button>
              : done === data.papers.length && <a className="button next" href={`#/p/${project.id}/analysis/new`}>Next: run the analysis</a>}
            <p className="muted">New analyses use these judgements. Analyses you already saved don't change.</p>
          </section>
        )}
        {panel}
      </aside>
    </div>
  )
}

function Judge({ data, paper, pid, reviewerId, onSaved }: { data: RobData; paper: RobPaper; pid: string; reviewerId: string; onSaved: (d: RobData) => void }) {
  const saved = paper.judgement
  const [toolId, setToolId] = useState(saved?.tool ?? data.default_tool)
  const tool = data.tools.find((t) => t.id === toolId)!
  const [answers, setAnswers] = useState<(string | null)[]>(saved?.answers ?? tool.items.map(() => null))
  const [overall, setOverall] = useState(saved?.overall ?? '')
  const [note, setNote] = useState(saved?.note ?? '')
  const [suggested, setSuggested] = useState<string | null>(null)
  const [error, setError] = useState('')
  const complete = answers.every((a) => a !== null)
  const key = answers.join('|')
  useEffect(() => {
    setSuggested(null)
    if (!complete) return
    let live = true
    api.suggestRob(pid, { tool: toolId, answers }).then((r) => live && setSuggested(r.overall), () => {})
    return () => {
      live = false
    }
  }, [toolId, key])
  const changed = toolId !== saved?.tool || key !== saved?.answers.join('|') || overall !== saved?.overall || note.trim() !== saved?.note
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        setError('')
        api.saveRob(pid, { id: paper.id, tool: toolId, answers, overall, note, reviewer_id: reviewerId }).then(onSaved, (x) => setError(message(x)))
      }}
    >
      <section>
        {data.missing_tool && <p className="notice">{data.missing_tool}</p>}
        <label>Tool
          <select value={toolId} onChange={(e) => {
            const t = data.tools.find((x) => x.id === e.target.value)!
            setToolId(t.id)
            setAnswers(t.items.map(() => null))
            setOverall('')
          }}>
            {data.tools.map((t) => <option key={t.id} value={t.id}>{t.name}: {t.use.toLowerCase()}</option>)}
          </select>
        </label>
        <ol className="questions">
          {tool.items.map((item, i) => (
            <li key={item}><Choices label={item} options={tool.answers} value={answers[i]} onPick={(a) => setAnswers(answers.map((x, n) => (n === i ? a : x)))} /></li>
          ))}
        </ol>
        <p className="muted">{answers.filter((a) => a !== null).length} of {answers.length} answered</p>
        <div className="sheet">
        <Choices label="Overall risk of bias" options={tool.overall} value={overall} onPick={setOverall} strong />
        {suggested && <p className="muted">By the rule of {tool.name}, these answers give “{suggested}”.{suggested !== overall && overall && ' Explain in the note why you judge it differently.'}</p>}
        <label>Note<textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        {!reviewerId && <p className="muted">Enter your name in the panel first, so the judgement is recorded under it.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="row">
          <button className="primary" disabled={!reviewerId || !complete || !overall || !changed}>{saved ? 'Save the change' : 'Save'}</button>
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
