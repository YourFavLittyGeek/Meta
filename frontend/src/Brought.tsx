import { useEffect, useState } from 'react'
import { api, message, type BroughtData, type CompareData, type ComparePaper } from './api'
import { Before } from './Bring'
import { pageOf, nextStage } from './Journey'
import { projectsChanged } from './store'
import type { ViewProps } from './Workspace'

const some = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

/** What came in from outside, what is still missing, and where to go on. */
export function Brought({ project, panel, reload }: ViewProps) {
  const pid = project.id
  const [data, setData] = useState<BroughtData | null>(null)
  const [error, setError] = useState('')
  const [sure, setSure] = useState(false)
  const left = Number(sessionStorage.getItem(`pdfs-left-${pid}`) ?? 0)
  useEffect(() => void api.brought(pid).then(setData, (e) => setError(message(e))), [pid])
  const undo = async () => {
    try {
      const { id } = await api.undoBring(pid)
      projectsChanged()
      location.hash = id ? `#/bring/${id}` : '#/'
    } catch (e) {
      setError(message(e))
    }
  }
  const next = nextStage(project)
  const d = data?.decided
  return (
    <div className="columns">
      <main><div className="setup wide">
        <div className="intro"><h1>Your review is in DALIL</h1><p className="muted">{next ? `Go on with ${next.name.toLowerCase()}.` : 'Every stage is done.'}</p></div>
        {error && <p className="error" role="alert">{error}</p>}
        {data && d && <>
          <section className="sheet">
            <h2>What came in</h2>
            <ul className="lines">
              <li><span className="grow">{some(data.papers, 'paper')}<small className="muted">From {data.files.join(', ')}</small></span></li>
              {data.stage !== 'papers' && <li><span className="grow">Decisions<small className="muted">{d.included.toLocaleString()} included, {d.excluded_fulltext.toLocaleString()} excluded by full text, {d.excluded_abstract.toLocaleString()} excluded by title and abstract, {d.not_retrieved.toLocaleString()} not found</small></span></li>}
              {data.values > 0 && <li><span className="grow">{some(data.values, 'value')}<small className="muted">Each one keeps the cell it came from. {data.unquoted ? `${data.unquoted.toLocaleString()} have no quote from the paper yet.` : 'All have a quote from the paper.'}</small></span>{data.unquoted > 0 && <a className="button" href={`#/p/${pid}/compare`}>Compare with the PDFs</a>}</li>}
              {data.kept > 0 && <li><span className="grow">{some(data.kept, 'paper')} already had a decision in DALIL<small className="muted">That decision stays.</small></span></li>}
              {data.left > 0 && <li><span className="grow">{some(data.left, 'value')} left out<small className="muted">They were confirmed in DALIL before, or are not of the right kind.</small></span></li>}
              {left > 0 && <li><span className="grow">{some(left, 'PDF')} fit no paper for sure<small className="muted">Add them again and choose the paper yourself.</small></span><a className="button" href={`#/p/${pid}/pdfs`} onClick={() => sessionStorage.removeItem(`pdfs-left-${pid}`)}>Add PDFs</a></li>}
            </ul>
            {next && <div className="row"><a className="button primary" href={pageOf(project, next, '')}>Go on: {next.name}</a><a className="button" href={`#/p/${pid}/protocol`}>Look at the protocol</a></div>}
          </section>
          <Before open={!data.searched} searches={data.searches} counts={data.counts} onSave={(searches, counts) => api.saveBefore(pid, searches, counts).then((r) => { setData(r); setError(''); void reload() }, (e) => setError(message(e)))} />
          {data.undo && <section className="sheet"><h2>Not right?</h2>{sure ? <div className="row"><span className="muted">The project goes to the trash, with everything you did in it since. The import opens again.</span><button type="button" onClick={() => void undo()}>Yes, undo it</button><button type="button" className="quiet" onClick={() => setSure(false)}>Keep it</button></div> : <div><button type="button" onClick={() => setSure(true)}>Undo the import</button></div>}</section>}
        </>}
      </div></main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}

/** Looks for the numbers of the person's own file in the PDFs. Every place is confirmed by hand. */
export function Compare({ project, reviewerId, panel, reload }: ViewProps) {
  const pid = project.id
  const [data, setData] = useState<CompareData | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void api.compare(pid).then(setData, (e) => setError(message(e))), [pid])
  const open = data?.papers.filter((p) => p.has_pdf) ?? []
  const without = (data?.papers.length ?? 0) - open.length
  return (
    <div className="columns">
      <main><div className="setup wide">
        <div className="intro"><h1>Compare your numbers with the PDFs</h1><p className="muted">DALIL looks for each number of your file in its paper. Read the sentence, then confirm it. No AI is used.</p></div>
        {error && <p className="error" role="alert">{error}</p>}
        {!data ? !error && <p className="muted">Loading…</p> : <>
          {!data.papers.length && <p>Every number from your file has a quote from its paper, or none came from a file.</p>}
          {without > 0 && <p className="notice"><span>{some(without, 'paper')} {without === 1 ? 'has' : 'have'} no PDF yet, so DALIL cannot look there. <a href={`#/p/${pid}/pdfs`}>Add PDFs</a></span></p>}
          {open.map((p, n) => <Paper key={p.key} pid={pid} paper={p} first={n === 0} reviewerId={reviewerId} onDone={() => void reload()} />)}
        </>}
      </div></main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}

function Paper({ pid, paper, first, reviewerId, onDone }: { pid: string; paper: CompareData['papers'][number]; first: boolean; reviewerId: string; onDone: () => void }) {
  const [data, setData] = useState<ComparePaper | null>(null)
  const [open, setOpen] = useState(first)
  const [done, setDone] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { if (open && !data) void api.comparePaper(pid, paper.key).then(setData, (e) => setError(message(e))) }, [open, data, pid, paper.key])
  const confirm = async (v: ComparePaper['values'][number]) => {
    setBusy(true)
    setError('')
    try {
      await api.verify(pid, paper.key, null, { reviewer_id: reviewerId, field_id: v.field, value: v.value, quote: v.quote, page: v.page })
      setDone((d) => [...d, v.field])
      onDone()
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  return (
    <details className="sheet" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{paper.title} <small className="muted">{some(paper.values, 'number')}</small></summary>
      {error && <p className="error" role="alert">{error}</p>}
      {!data ? open && !error && <p className="muted">Reading the PDF…</p> : <ul className="lines">{data.values.map((v) => (
        <li key={v.field} className="issue"><span className="bead" data-state={done.includes(v.field) ? 'verified' : v.quote ? 'check' : 'problem'} />
          <div className="grow"><b>{v.name}: {v.value}</b>
            {v.quote ? <p className="quote-found">“{v.quote}” <span className="muted">page {v.page}{v.sure ? '' : '. Only the number fits, so read it well'}</span></p> : <p className="warn">{data.scan ? 'Not found. Some pages are scans, so look yourself.' : 'This number is not in the PDF. It may be calculated, written in words, in a picture, or a mistake in your file.'}</p>}
            <small className="muted">{v.cell}</small></div>
          {done.includes(v.field) ? <span className="muted">Confirmed</span> : v.quote ? <button type="button" disabled={busy || !reviewerId} onClick={() => void confirm(v)}>It says this</button> : <a className="button" href={`#/p/${pid}/extract/${paper.key}`}>Open the paper</a>}</li>
      ))}</ul>}
    </details>
  )
}
