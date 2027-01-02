import { useEffect, useState } from 'react'
import { api, message, type Counted, type PaperNumbers } from './api'
import type { ViewProps } from './Workspace'

const SCOPE = { include: 'Included papers', screened: 'Papers that passed screening', open: 'All papers not excluded' }
const places = (() => { try { return new Intl.DisplayNames(['en'], { type: 'region' }) } catch { return null } })()
const country = (code: string) => { try { return places?.of(code) ?? code } catch { return code } }

/** One bar for each year. The number shows under the pointer or with the keyboard, and in the table. */
function Years({ rows }: { rows: Counted[] }) {
  const [at, setAt] = useState<number | null>(null)
  const top = Math.max(...rows.map((r) => r.count), 1)
  const busiest = rows.findIndex((r) => r.count === top)
  const shown = at ?? busiest
  const every = Math.ceil(rows.length / 8)
  return (
    <>
      <p className="year-said" aria-live="off"><strong>{rows[shown].name}</strong> {rows[shown].count.toLocaleString()} {rows[shown].count === 1 ? 'paper' : 'papers'}{at === null && rows.length > 1 && <span className="muted"> · the most in one year</span>}</p>
      <div className="years" role="group" aria-label="Papers in each year" onPointerLeave={() => setAt(null)}>
        {rows.map((r, i) => (
          <button type="button" key={r.name} aria-label={`${r.name}: ${r.count}`} data-on={i === shown || undefined} onPointerEnter={() => setAt(i)} onFocus={() => setAt(i)} onBlur={() => setAt(null)} onClick={() => setAt(i)}>
            <i style={{ height: r.count ? `max(${(r.count / top) * 100}%, 3px)` : 0 }} /><span>{i % every === 0 ? r.name : ''}</span>
          </button>
        ))}
      </div>
      <details><summary>As a table</summary><table className="figures-table"><thead><tr><th>Year</th><th>Papers</th></tr></thead><tbody>{rows.filter((r) => r.count).map((r) => <tr key={r.name}><td>{r.name}</td><td>{r.count.toLocaleString()}</td></tr>)}</tbody></table></details>
    </>
  )
}

/** Names with a bar and the number beside it, so that nothing depends on the bar alone */
function Bars({ rows, href }: { rows: (Counted & { id?: string })[]; href?: (id: string) => string }) {
  const top = Math.max(...rows.map((r) => r.count), 1)
  return (
    <ul className="bars">
      {rows.map((r) => <li key={r.id ?? r.name} title={`${r.name}: ${r.count.toLocaleString()}`}><span>{r.id && href ? <a href={href(r.id)}>{r.name}</a> : r.name}</span><i><b style={{ width: `${(r.count / top) * 100}%` }} /></i><em>{r.count.toLocaleString()}</em></li>)}
    </ul>
  )
}

/** When, where and by whom the papers of a project were published, and how often they are cited */
export function Numbers({ project, panel, revision }: ViewProps) {
  const pid = project.id
  const [data, setData] = useState<PaperNumbers | null>(null)
  const [scope, setScope] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => void api.paperNumbers(pid, scope).then(setData, (e) => setError(message(e))), [pid, scope, revision])
  const look = async () => {
    setBusy(true)
    setError('')
    try {
      setData(await api.lookUpNumbers(pid, scope))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const d = data
  return (
    <div className="columns">
      <main>
        <div className="setup wide numbers">
          <h2>Numbers about your papers</h2>
          <p className="muted">When and where your papers were published, and how often other papers cite them. This describes your field. It does not say how good a study is.</p>
          {error && <p className="error" role="alert">{error}</p>}
          {!d && !error && <p className="muted">Loading…</p>}
          {d && !d.papers && <div className="blank"><h2>No papers yet</h2><p>Search for papers first, or add your PDFs.</p></div>}
          {d && d.papers > 0 && <>
            <label className="inline-field"><span>Show</span><select aria-label="Which papers" value={d.scope} onChange={(e) => setScope(e.target.value)}>
              {(Object.keys(SCOPE) as (keyof typeof SCOPE)[]).map((s) => <option key={s} value={s} disabled={!d.scopes[s]}>{SCOPE[s]} ({d.scopes[s].toLocaleString()})</option>)}
            </select></label>
            <section className="sheet" data-ask={!d.date || undefined}>
              <h3>Numbers from OpenAlex{d.date && <small>looked up on {new Date(d.date).toLocaleDateString()}</small>}</h3>
              <p className="muted">{d.date ? `OpenAlex knows ${d.known.toLocaleString()} of these ${d.papers.toLocaleString()} papers.` : 'OpenAlex is a free, open list of papers. Murph sends it only the DOI and PubMed numbers.'}{d.without > 0 && ` ${d.without.toLocaleString()} ${d.without === 1 ? 'has' : 'have'} neither number, so ${d.without === 1 ? 'it' : 'they'} cannot be looked up.`}</p>
              <div><button className={d.date ? '' : 'primary'} disabled={busy} onClick={() => void look()}>{busy ? 'Looking up…' : d.date ? 'Look up again' : 'Look up the numbers'}</button></div>
            </section>
            {d.years.length > 0 && <section className="sheet"><h3>Papers in each year</h3><Years key={d.scope} rows={d.years} /></section>}
            {d.journals.length > 0 && (
              <section className="sheet">
                <h3>Journals<small>{d.journals.length === 20 ? 'the first 20' : d.journals.length}</small></h3>
                <div className="table" tabIndex={0} role="region" aria-label="Journals">
                  <table className="figures-table"><thead><tr><th>Journal</th><th>Your papers</th><th title="How often a paper of the last two years was cited in one year, on average">Citations per paper</th><th title="This many of its papers were cited at least this many times">h-index</th><th title="Listed in the Directory of Open Access Journals">In DOAJ</th></tr></thead>
                    <tbody>{d.journals.map((j) => <tr key={j.id}><td>{j.name}</td><td>{j.count}</td><td>{j.cites === null ? '–' : j.cites.toFixed(1)}</td><td>{j.h === null ? '–' : j.h.toLocaleString()}</td><td>{j.doaj ? 'Yes' : '–'}</td></tr>)}</tbody></table>
                </div>
                <details><summary>What do these numbers mean?</summary>
                  <p><strong>Citations per paper</strong>: how often a paper of the last two years was cited, on average. It is close to the impact factor (the best known number about journals), but it is counted by OpenAlex. It is not the official one from Clarivate, so do not report it as that.</p>
                  <p><strong>h-index</strong>: 50 means that 50 papers of the journal were cited at least 50 times each. Old and large journals have a higher one.</p>
                  <p><strong>DOAJ</strong>: a checked list of journals that are free to read. A dash means that the journal is not on it. Most journals that are paid by subscription are not, so a dash is no bad sign.</p>
                </details>
                <p className="warn">A famous journal can print a weak study, and a small one a strong study. Never include or exclude a paper because of its journal. To judge a study, use Risk of bias.</p>
              </section>
            )}
            {d.countries.length > 0 && <section className="sheet"><h3>Countries of the authors</h3><Bars rows={d.countries.map((c) => ({ id: undefined, name: country(c.name), count: c.count }))} /><p className="muted">A paper with authors from two countries counts for both.</p></section>}
            {d.topics.length > 0 && <section className="sheet"><h3>Topics</h3><Bars rows={d.topics} /><p className="muted">OpenAlex gives each paper one main topic by computer, so some are wrong.</p></section>}
            {d.authors.length > 0 && <section className="sheet"><h3>Authors with more than one paper</h3><Bars rows={d.authors} /><p className="muted">Papers of the same team can be about the same patients. Check that you do not count them twice. Two people can also share a name.</p></section>}
            {d.cited.length > 0 && <section className="sheet"><h3>Cited most often</h3><Bars rows={d.cited.map((c) => ({ ...c, name: `${c.title}${c.year ? ` (${c.year})` : ''}` }))} /><p className="muted">Older papers had more time to be cited.</p></section>}
            {d.known > 0 && <p className="muted">{d.free.toLocaleString()} of {d.known.toLocaleString()} are free to read.</p>}
          </>}
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
