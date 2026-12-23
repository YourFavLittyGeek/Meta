import { useEffect, useState } from 'react'
import { api, message } from './api'

const FORMATS = [['ris', 'RIS', 'Zotero, EndNote, Mendeley'], ['bib', 'BibTeX', 'Zotero, JabRef, LaTeX'], ['endnote', 'EndNote XML', 'EndNote'], ['csv', 'CSV', 'Excel, with decisions and reasons']] as const
type Set = 'final' | 'screened' | 'all'

/** One download for every format */
export const Files = ({ href, plain }: { href: (format: string) => string; /** Without decisions */ plain?: boolean }) => (
  <ul>{FORMATS.map(([id, name, use]) => <li key={id}><a href={href(id)} download><b>{name}</b><span className="muted">{plain && id === 'csv' ? 'Excel' : use}</span></a></li>)}</ul>
)

/** The studies as a file for a reference manager. */
export function ExportCitations({ pid, revision }: { pid: string; revision?: unknown }) {
  const [counts, setCounts] = useState<Record<Set, number> | null>(null)
  const [chosen, setChosen] = useState<Set | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void api.citations(pid).then(setCounts, (e) => setError(message(e))), [pid, revision])
  if (!counts) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading…</p>
  if (!counts.all) return <p className="muted">There are no papers to export yet.</p>
  const set = chosen ?? (counts.final ? 'final' : counts.screened ? 'screened' : 'all')
  return (
    <div className="export">
      <select aria-label="Papers to export" value={set} onChange={(e) => setChosen(e.target.value as Set)}>
        <option value="final">Final included studies ({counts.final})</option>
        <option value="screened">Passed screening ({counts.screened})</option>
        <option value="all">All papers found ({counts.all})</option>
      </select>
      {counts[set] ? <Files href={(id) => api.citationsFile(pid, id, set)} />
        : <p className="muted">{set === 'final' ? 'Studies count as final once you include them from the full text.' : 'No paper has passed screening yet.'}</p>}
    </div>
  )
}
