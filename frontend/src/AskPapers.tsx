import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { api, message, type Job, type PaperPoint, type PaperQuestion, type PaperQuestions } from './api'
import { Ask } from './Draft'
import { Working } from './Working'
import type { ViewProps } from './Workspace'

const PdfPane = lazy(() => import('./PdfPane').then((m) => ({ default: m.PdfPane })))
/** A question typed in the chat, taken along to this page */
export const QUESTION = 'question-for-papers'
const IDEAS = ['Which trials had side effects?', 'How was the main outcome measured?', 'Why do these studies disagree?', 'Who paid for the studies?']
const title = (p: { title: string; year: number | null }) => `${p.title}${p.year ? ` (${p.year})` : ''}`

/** One question to every PDF of the project. Each point has a sentence that stands in the paper. */
export function AskPapers({ project, panel, revision, agreed, preparing, refreshAdvice }: ViewProps) {
  const pid = project.id
  const [data, setData] = useState<PaperQuestions | null>(null)
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState('')
  const [text, setText] = useState(() => { const t = sessionStorage.getItem(QUESTION) ?? ''; sessionStorage.removeItem(QUESTION); return t })
  const [left, setLeft] = useState<Set<string>>(new Set()) // papers that are not asked
  const [shown, setShown] = useState<{ key: string; page: number; quote: string; title: string } | null>(null)
  const load = useCallback(() => api.askPapers(pid).then(setData, (e) => setError(message(e))), [pid])
  useEffect(() => void load(), [load, revision])
  const running = !!job?.running && job.kind === 'ask'
  useEffect(() => {
    let current = true
    const look = async () => {
      try {
        const now = await api.autoJob(pid)
        if (!current) return
        setJob((before) => {
          if (before?.running && !now.running) void load()
          return now
        })
      } catch { /* the next look may work */ }
    }
    void look()
    const timer = setInterval(() => void look(), running || preparing ? 1000 : 4000)
    return () => { current = false; clearInterval(timer) }
  }, [pid, running, preparing, load])
  const chosen = data?.papers.filter((p) => !left.has(p.key)) ?? []
  const start = async (consent: boolean) => {
    setError('')
    setData(await api.askAllPapers(pid, text, left.size ? chosen.map((p) => p.key) : null, consent))
    setJob(await api.autoJob(pid))
  }
  const open = (p: PaperPoint) => setShown({ key: p.key, page: p.page, quote: p.quote, title: title(p) })
  return (
    <div className="columns">
      <main>
        <div className={shown ? 'ask-papers with-pdf' : 'ask-papers'}>
          <div className="asked-side">
            <h2>Ask all your papers</h2>
            <p className="muted">Murph reads your PDFs and shows the sentence and the page behind every point. A point whose sentence is not in the paper is not shown.</p>
            {error && <p className="error" role="alert">{error}</p>}
            {data?.blocked ? <p>{data.blocked}</p> : !data ? <p className="muted">Loading…</p> : !data.papers.length ? <p>No paper has a PDF yet. <a href={`#/p/${pid}/pdfs`}>Add your PDFs</a> first.</p> : (
              <>
                <section className="sheet">
                  <label className="field"><span>Your question</span><textarea rows={2} maxLength={600} value={text} onChange={(e) => setText(e.target.value)} placeholder="Which trials had side effects?" /></label>
                  {!text && <div className="row ideas">{IDEAS.map((i) => <button type="button" key={i} onClick={() => setText(i)}>{i}</button>)}</div>}
                  <details>
                    <summary>{left.size ? `${chosen.length} of ${data.papers.length} papers` : data.papers.length === 1 ? 'Your one paper' : `All ${data.papers.length} papers`}{data.without_pdf > 0 && `. ${data.without_pdf} without a PDF cannot be read`}</summary>
                    <div className="row"><button type="button" className="link" onClick={() => setLeft(new Set())}>Choose all</button><button type="button" className="link" onClick={() => setLeft(new Set(data.papers.map((p) => p.key)))}>Choose none</button></div>
                    <ul className="ask-list">{data.papers.map((p) => <li key={p.key}><label><input type="checkbox" checked={!left.has(p.key)} onChange={(e) => setLeft((old) => { const next = new Set(old); if (e.target.checked) next.delete(p.key); else next.add(p.key); return next })} /><span>{title(p)}</span></label></li>)}</ul>
                  </details>
                  {project.ai.ready ? (text.trim().length >= 5 && chosen.length > 0 && !running && <Ask plain ai={{ name: project.ai.name, agreed, preparing: preparing || !!job?.running, onStart: refreshAdvice }} what={chosen.length === 1 ? 'Ask this paper' : `Ask ${chosen.length} papers`} about={project.ai.local ? 'The papers stay on this computer. An AI here can need several minutes for each paper.' : ''} start={start} pid={pid} />) : <p>This needs an AI. <a href="#/settings">Choose one in Settings</a>.</p>}
                  {running && <Working job={job!} onStop={() => api.autoStop(pid)} />}
                  {job && !job.running && job.kind === 'ask' && job.error && <p className="error" role="alert">{job.error}</p>}
                </section>
                {data.questions.map((q, i) => <Answer key={q.id} q={q} first={i === 0} onOpen={open} at={shown} onRemove={() => void api.removeQuestion(pid, q.id).then(setData, (e) => setError(message(e)))} onAgain={() => { setText(q.question); document.querySelector('.asked-side')?.scrollIntoView() }} />)}
              </>
            )}
          </div>
          {shown && (
            <section className="asked-pdf" aria-label="The paper">
              <div className="row"><strong className="grow cut">{shown.title}</strong><button type="button" onClick={() => setShown(null)}>Close</button></div>
              <Suspense fallback={<section className="pdf" />}><Pages key={shown.key} url={api.pdfUrl(pid, shown.key)} at={shown} /></Suspense>
            </section>
          )}
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}

function Pages({ url, at }: { url: string; at: { page: number; quote: string } }) {
  const [page, setPage] = useState(at.page)
  useEffect(() => setPage(at.page), [at])
  return <PdfPane url={url} page={page} onPage={setPage} quote={page === at.page ? at.quote : null} scanned={false} target={null} onUseQuote={() => {}} />
}

const list = (papers: { title: string; year: number | null }[]) => <ul>{papers.map((p, i) => <li key={i}>{title(p)}</li>)}</ul>

function Answer({ q, first, onOpen, at, onRemove, onAgain }: { q: PaperQuestion; first: boolean; onOpen: (p: PaperPoint) => void; at: { key: string; quote: string } | null; onRemove: () => void; onAgain: () => void }) {
  const papers = useMemo(() => {
    const by = new Map<string, { n: number; p: PaperPoint }[]>()
    q.points.forEach((p, i) => by.set(p.key, [...(by.get(p.key) ?? []), { n: i + 1, p }]))
    return [...by.values()]
  }, [q])
  return (
    <details className="sheet answer" open={first}>
      <summary><strong>{q.question}</strong><small>{new Date(q.date).toLocaleDateString()} · {q.points.length} {q.points.length === 1 ? 'point' : 'points'} in {papers.length} of {q.read} {q.read === 1 ? 'paper' : 'papers'}</small></summary>
      {q.stopped && <p className="warn">It stopped after {q.read} of {q.asked} papers.</p>}
      {q.answer.length > 0 && (
        <div className="together">
          <p>{q.answer.map((s, i) => <span key={i}>{s.text} {s.points.map((n) => <button type="button" className="ref" key={n} title={q.points[n - 1].quote} aria-label={`Show point ${n} in its paper`} onClick={() => onOpen(q.points[n - 1])}>{n}</button>)} </span>)}</p>
          <p className="muted">An AI ({q.model}) wrote this from the quotes below. Read them before you use it.</p>
        </div>
      )}
      {!q.points.length && <p>Murph found nothing about this in the {q.read === 1 ? 'paper' : `${q.read} papers`} it read. That does not prove that the papers say nothing about it.</p>}
      {papers.map((rows) => (
        <section key={rows[0].p.key}>
          <h4>{title(rows[0].p)}</h4>
          <ol className="points">
            {rows.map(({ n, p }) => (
              <li key={n} data-here={(at?.key === p.key && at.quote === p.quote) || undefined}>
                <span className="ref">{n}</span>
                <div>{p.says && <p>{p.says}</p>}<blockquote className="proof">“{p.quote}” <button type="button" className="link" onClick={() => onOpen(p)}>Page {p.page}</button></blockquote></div>
              </li>
            ))}
          </ol>
        </section>
      ))}
      {q.silent.length > 0 && <details><summary>Nothing found in {q.silent.length} {q.silent.length === 1 ? 'paper' : 'papers'}</summary>{list(q.silent)}</details>}
      {q.failed.length > 0 && <details><summary className="warn">{q.failed.length} could not be read</summary><ul>{q.failed.map((p) => <li key={p.key}>{title(p)}: {p.why}</li>)}</ul></details>}
      {q.orders.length > 0 && <p className="warn">These papers have text that tries to give orders to an AI. Read them yourself: {q.orders.map(title).join('; ')}</p>}
      <p className="muted">
        {q.parts.length > 0 && `Of ${q.parts.length} long ${q.parts.length === 1 ? 'paper' : 'papers'}, only the pages and tables that fit the question best were read. `}
        {q.left_out > 0 && `${q.left_out} ${q.left_out === 1 ? 'point was' : 'points were'} left out, because the quote is not in the paper.`}
      </p>
      <div className="row"><button type="button" onClick={onAgain}>Ask it again</button><button type="button" onClick={onRemove}>Remove from this list</button></div>
    </details>
  )
}
