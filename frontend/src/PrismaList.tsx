import { useEffect, useState } from 'react'
import { api, message, type PrismaRow } from './api'
import type { ViewProps } from './Workspace'
import { SaveFiles } from './Picture'

/** The PRISMA 2020 checklist: what the draft covers, and the author's own words for the rest. */
export function PrismaList({ project, panel, revision }: ViewProps) {
  const pid = project.id
  const [rows, setRows] = useState<PrismaRow[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => void api.prismaChecklist(pid).then((d) => setRows(d.rows), (e) => setError(message(e))), [pid, revision, project])
  const keep = (item: string, text: string) => api.keepSentence(pid, item, text).then((d) => { setRows(d.rows); setError('') }, (e) => setError(message(e)))
  const done = rows?.filter((r) => r.own || (r.ready && !r.left)).length ?? 0
  return (
    <div className="columns">
      <main>
        <div className="final prisma-list">
          <div className="files-top"><h2>PRISMA 2020 checklist</h2><SaveFiles what="the PRISMA checklist" files={[{ label: 'Word', url: api.fileUrl(pid, 'prisma-checklist.docx') }]} /></div>
          <p className="muted">Most journals ask for it. Murph offers a sentence where your project has the answer. What you keep goes into the Word file. Copy it into your paper too.</p>
          {error && <p className="error" role="alert">{error}</p>}
          {rows && <p className="tally"><strong>{done} of {rows.length} done</strong></p>}
          <ul className="findings sheet">{rows?.map((r) => <Item key={`${r.item}|${r.own}|${r.draft}`} row={r} onKeep={(text) => void keep(r.item, text)} />)}</ul>
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}

function Item({ row: r, onKeep }: { row: PrismaRow; onKeep: (text: string) => void }) {
  const [text, setText] = useState<string | null>(null)
  const offered = !r.own && r.draft
  return (
    <li>
      <i className="bead" data-state={r.own || (r.ready && !r.left) ? 'verified' : r.ready || offered ? 'check' : undefined} />
      <div>
        <strong>{r.item}. {r.topic}</strong>
        <details><summary>What PRISMA asks</summary><p>{r.text}</p></details>
        {r.where && <p className="muted">{r.ready ? `In: ${r.where}.` : `${r.where}: nothing in the project yet.`}</p>}
        {text !== null ? (
          <>
            <textarea rows={3} aria-label={`Your words for item ${r.item}`} value={text} onChange={(e) => setText(e.target.value)} />
            <div className="row"><button className="primary" onClick={() => onKeep(text)}>Save</button><button onClick={() => setText(null)}>Cancel</button></div>
          </>
        ) : r.own ? <p>{r.own}</p> : offered ? (
          <div className="offer">
            <p><span className="tag">Offer</span> {r.draft}</p>
            <div className="row"><button onClick={() => onKeep(r.draft)}>Keep it</button><button className="link" onClick={() => setText(r.draft)}>Change it</button></div>
          </div>
        ) : r.left && <p className="muted">{r.left}</p>}
      </div>
      {text === null && !offered && <button className="link" onClick={() => setText(r.own)}>{r.own ? 'Change' : 'Write'}</button>}
    </li>
  )
}
