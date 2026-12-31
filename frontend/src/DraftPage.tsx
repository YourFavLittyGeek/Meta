import { useEffect, useState, type ReactNode } from 'react'
import { api, message, type DraftData, type DraftPart } from './api'
import type { ViewProps } from './Workspace'
import { SaveFiles } from './Picture'

const BLANK = '[to be filled in]'
const TAGS = { Title: 'h2', Heading1: 'h3', Heading2: 'h4', Normal: 'p' } as const

/** The text as the Word file has it. Numbers are links to the analysis they come from. */
export function DraftPage({ project, panel, revision }: ViewProps) {
  const pid = project.id
  const [data, setData] = useState<DraftData | null>(null)
  const [error, setError] = useState('')
  const load = () => void api.draft(pid).then(setData, (e) => setError(message(e)))
  useEffect(load, [pid, revision, project])

  const part = (p: DraftPart, i: number): ReactNode => {
    if (p.analysis) return <a key={i} data-slot href={`#/p/${pid}/analysis/${p.analysis}`} title={p.source}>{p.text}</a>
    const pieces = p.text.split(BLANK).flatMap((t, n) => (n ? [<strong key={n} data-blank>{BLANK}</strong>, t] : [t]))
    return p.source ? <span key={i} data-slot title={p.source}>{pieces}</span> : <span key={i}>{pieces}</span>
  }
  const changed = data?.saved?.changed ?? []
  return (
    <div className="columns">
      <main>
        <article className="draft">
          <div className="files-top">
            <a href={`#/p/${pid}/files`}>All files</a>
            <SaveFiles what="the draft" files={[{ label: 'Word', url: api.fileUrl(pid, 'draft.docx') }]} onSave={() => setTimeout(load, 1500)} />
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          {data?.saved && (changed.length === 0
            ? <p className="muted">Nothing has changed since you saved this file on {new Date(data.saved.date).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}.</p>
            : (
              <details open>
                <summary>Your saved file of {new Date(data.saved.date).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })} is out of date: {changed.length} {changed.length === 1 ? 'entry' : 'entries'} changed</summary>
                <ul>{changed.map((c) => <li key={c.name}>{c.name}. {c.old === null ? `New: ${c.new}` : c.new === null ? `No longer there: ${c.old}` : `Was ${c.old}, is now ${c.new}`}</li>)}</ul>
              </details>
            ))}
          {data?.lines.map((l, i) => {
            if (l.rows) {
              const [head, ...rows] = l.rows
              return (
                <div key={i} className="table" tabIndex={0} role="region" aria-label="Table"><table>
                  <thead><tr>{head.map((c, n) => <th key={n}>{c.map(part)}</th>)}</tr></thead>
                  <tbody>{rows.map((r, n) => <tr key={n}>{r.map((c, m) => <td key={m}>{c.map(part)}</td>)}</tr>)}</tbody>
                </table></div>
              )
            }
            const Tag = TAGS[l.style as keyof typeof TAGS] ?? 'p'
            return <Tag key={i}>{l.parts!.map(part)}</Tag>
          })}
        </article>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
