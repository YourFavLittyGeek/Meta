import { useEffect, useState } from 'react'
import { api, message, type PrismaRow } from './api'
import { Ask } from './Draft'
import type { ViewProps } from './Workspace'

/** The PRISMA 2020 checklist: what the draft covers, and the author's own words for the rest. */
export function PrismaList({ project, panel, revision, agreed, preparing, refreshAdvice }: ViewProps) {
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
          <div className="files-top"><h2>PRISMA 2020 checklist</h2><a className="button" href={api.fileUrl(pid, 'prisma-checklist.docx')} download>Save as Word</a></div>
          <p className="muted">Most journals ask for it. What you save here goes into the Word file. Copy it into your paper too, because the checklist only says where to find it.</p>
          {error && <p className="error" role="alert">{error}</p>}
          {rows && <p className="tally"><strong>{done} of {rows.length} done</strong></p>}
          {rows && project.ai.ready && <Ask pid={pid} primary={!rows.some((r) => r.draft)} ai={{ name: project.ai.name, agreed, preparing, onStart: refreshAdvice }} what={rows.some((r) => r.draft) ? 'Draft again' : 'Draft the open items'} about="DALIL can write a sentence for the items that your project answers. None counts before you keep it." start={(consent) => api.autoRun(pid, 'checklist', { consent })} />}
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
            <p><span className="tag">Draft</span> {r.draft}</p>
            <details><summary>What it rests on</summary><ul>{r.facts.map((f) => <li key={f}>{f}</li>)}</ul></details>
            <div className="row"><button onClick={() => onKeep(r.draft)}>Keep it</button><button className="link" onClick={() => setText(r.draft)}>Change it</button></div>
          </div>
        ) : r.left && <p className="muted">{r.left}</p>}
      </div>
      {text === null && !offered && <button className="link" onClick={() => setText(r.own)}>{r.own ? 'Change' : 'Write'}</button>}
    </li>
  )
}
