import { useEffect, useRef, useState } from 'react'
import { api, message, type AllValuesData, type Project } from './api'

/** The field to open when a value of the table is opened in its paper */
export const OPEN_VALUE = 'open-value'

/** A row for each paper and a column for each variable. A draft from the AI never looks like a confirmed value. */
export function AllValues({ project, onOpen, reload }: { project: Project; onOpen: (key: string) => void; reload: () => Promise<unknown> }) {
  const [data, setData] = useState<AllValuesData | null>(null)
  const [error, setError] = useState('')
  const [chosen, setChosen] = useState<[number, number] | null>(null)
  const [asking, setAsking] = useState(false)
  const [filling, setFilling] = useState('')
  const stop = useRef(false)
  const pid = project.id
  const load = () => api.values(pid).then((d) => { setData(d); setError('') }, (e) => setError(message(e)))
  useEffect(() => { void load(); return () => { stop.current = true } }, [pid, project.field_count])
  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Collecting the values…</p>

  const readable = new Set(project.papers.filter((p) => p.has_pdf).map((p) => p.key))
  const empty = data.rows.filter((r) => !r.result_id && readable.has(r.key) && r.cells.some((c) => c.status === 'Not looked for yet'))
  const drafts = data.rows.reduce((n, r) => n + r.cells.filter((c) => !c.sure && c.value !== null).length, 0)
  const without = project.papers.length - readable.size
  const fill = async () => {
    setAsking(false)
    setError('')
    stop.current = false
    let failed = 0
    for (const [n, row] of empty.entries()) {
      if (stop.current) break
      setFilling(`Reading paper ${n + 1} of ${empty.length}…`)
      try {
        await api.propose(pid, row.key, null, true)
        failed = 0
        await load()
      } catch (e) {
        setError(message(e))
        if (++failed === 3) break // the AI is not answering
      }
    }
    setFilling('')
    await reload()
  }
  const at = chosen && data.rows[chosen[0]]?.cells[chosen[1]] ? { row: data.rows[chosen[0]], field: data.fields[chosen[1]], cell: data.rows[chosen[0]].cells[chosen[1]] } : null
  const open = () => {
    if (!at) return
    sessionStorage.setItem(OPEN_VALUE, JSON.stringify({ key: at.row.key, result: at.row.result_id, field: at.field.id }))
    onOpen(at.row.key)
  }
  if (!data.fields.length) return <div className="blank"><h2>Nothing to extract yet</h2><p>Add an outcome or your own variables in the panel. Each one becomes a column.</p></div>
  return (
    <section className="all-values" aria-label="All values">
      <div className="row">
        <span className="muted grow" role="status">{filling || (drafts ? `${drafts} ${drafts === 1 ? 'draft waits' : 'drafts wait'} for your check.` : 'Only confirmed values go into the analysis.')}{!!without && !filling && ` ${without} ${without === 1 ? 'paper has' : 'papers have'} no PDF yet.`}</span>
        {filling ? <button onClick={() => { stop.current = true }}>Stop after this paper</button>
          : !project.double_values && project.ai.ready && empty.length > 0 && !asking && <button className="primary" onClick={() => (project.ai.local ? void fill() : setAsking(true))}>Fill empty cells ({empty.length} {empty.length === 1 ? 'paper' : 'papers'})</button>}
      </div>
      {asking && <div className="ask"><p>This sends the text of {empty.length} {empty.length === 1 ? 'paper' : 'papers'} to {project.ai.name}, an outside service. You still check every value.</p><div className="row"><button className="primary" onClick={() => void fill()}>Send and fill</button><button onClick={() => setAsking(false)}>Cancel</button></div></div>}
      {!project.ai.ready && <p className="muted">Murph can fill the table with an AI. <a href="#/settings" onClick={() => sessionStorage.setItem('settings-tab', 'AI')}>Set it up in Settings</a>.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="table" tabIndex={0} role="region" aria-label="Values of all papers">
        <table>
          <thead><tr><th>Paper</th>{data.fields.map((f) => <th key={f.id}>{f.name}{f.unit ? ` (${f.unit})` : ''}</th>)}</tr></thead>
          <tbody>
            {data.rows.map((r, i) => (
              <tr key={r.key + (r.result_id ?? '')}>
                <th scope="row" title={r.title}>{r.study}{r.result_id && <span className="muted"> · {r.result}</span>}</th>
                {r.cells.map((c, k) => (
                  <td key={k}>
                    <button className="value" data-draft={(!c.sure && c.value !== null) || undefined} aria-pressed={chosen?.[0] === i && chosen[1] === k} title={c.status} onClick={() => setChosen([i, k])}>
                      {c.value ?? (c.sure ? 'Not reported' : '·')}
                    </button>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!data.rows.length && <p className="muted">Papers appear here once they pass screening and have a record of their text.</p>}
      {at && (
        <div className="box" aria-live="polite">
          <strong>{at.row.study}: {at.field.name}</strong>
          <p>{at.cell.value ?? 'No value'} <span className="muted">· {at.cell.status}</span></p>
          {at.cell.quote && <blockquote>“{at.cell.quote}”{at.cell.page ? <span className="muted"> page {at.cell.page}</span> : null}{at.cell.scan && <span className="muted"> · read from a scan</span>}</blockquote>}
          <div className="row"><button className="primary" onClick={open}>{at.cell.sure ? 'Open in the paper' : 'Check it in the paper'}</button><button className="link" onClick={() => setChosen(null)}>Close</button></div>
        </div>
      )}
    </section>
  )
}
