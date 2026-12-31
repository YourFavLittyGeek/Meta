import { useRef, useState } from 'react'
import { FreePdfs } from './FreePdfs'
import { api, message, type PdfMatch, type Project } from './api'
import type { ViewProps } from './Workspace'
import { expand, isZip } from './zip'

const NEW = 'new'

interface Row {
  id: number
  file: File
  found: PdfMatch | null
  /** A paper of the review, NEW, or empty to leave the file out */
  choice: string
  error: string
}

/** What was found, for files that are not simply matched */
const note = (m: PdfMatch) => ({
  match: '',
  guess: `Perhaps “${m.title}”. Open the file and check, then choose the paper.`,
  none: 'No paper fits this file. Choose one, or leave it out.',
  stored: `Already saved for “${m.title}”.`,
  has_pdf: `“${m.title}” already has a PDF.`,
  excluded: `You excluded “${m.title}”.`,
  not_chosen: `“${m.title}” is not among the papers you chose in screening.`,
}[m.status])

/** Many PDFs at once. Shows which paper each one belongs to, and saves nothing before that is confirmed. */
export function DropBox({ project, onAdded }: { project: Project; onAdded: () => Promise<unknown> }) {
  const [rows, setRows] = useState<Row[]>([])
  const [busy, setBusy] = useState('')
  const [over, setOver] = useState(false)
  const [result, setResult] = useState('')
  const [refused, setRefused] = useState('')
  const count = useRef(0)
  const waiting = project.papers.filter((p) => !p.has_pdf && p.study_id)
  const fresh = !project.has_records // without a search every file is a paper of its own
  const change = (id: number, next: Partial<Row>) => setRows((all) => all.map((r) => (r.id === id ? { ...r, ...next } : r)))

  const take = async (given: File[]) => {
    if (busy || !given.length) return
    setResult('')
    let files = given
    if (given.some(isZip)) {
      setBusy('Opening the ZIP file')
      try {
        files = await expand(given)
      } catch (e) {
        setBusy('')
        setRefused(message(e))
        return
      }
    }
    const pdfs = files.filter((f) => /\.pdf$/i.test(f.name) || f.type === 'application/pdf')
    const others = files.length - pdfs.length
    setRefused(others ? `${others} left out, because only PDF files can be added here. To add a folder, zip it or select the files inside.` : '')
    const added: Row[] = pdfs.map((file) => ({ id: ++count.current, file, found: null, choice: '', error: '' }))
    setRows((all) => [...all, ...added])
    const taken = new Set(rows.map((r) => r.choice))
    for (const [n, row] of added.entries()) {
      setBusy(`Matching ${n + 1} of ${added.length}`)
      try {
        const found = await api.matchPdf(project.id, row.file)
        let choice = found.status === 'match' ? found.study_id! : fresh && found.status === 'none' ? NEW : ''
        let error = ''
        if (choice && choice !== NEW && taken.has(choice)) {
          error = `Another file here is already chosen for “${found.title}”.`
          choice = ''
        }
        taken.add(choice)
        change(row.id, { found, choice, error })
      } catch (e) {
        change(row.id, { error: message(e) })
      }
    }
    setBusy('')
  }

  const chosen = rows.filter((r) => r.choice)
  const save = async () => {
    let saved = 0
    for (const [n, row] of chosen.entries()) {
      setBusy(`Saving ${n + 1} of ${chosen.length}`)
      try {
        await api.upload(project.id, row.file, row.choice === NEW ? null : row.choice)
        saved++
        setRows((all) => all.filter((r) => r.id !== row.id))
      } catch (e) {
        change(row.id, { choice: '', error: message(e) })
      }
    }
    await onAdded()
    setBusy('')
    setResult(`${saved} ${saved === 1 ? 'PDF' : 'PDFs'} added.`)
  }

  return (
    <div className="drop-box">
      <label
        className="drop" data-over={over || undefined}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); void take([...e.dataTransfer.files]) }}
      >
        <strong>{busy || 'Drop PDFs or a ZIP of them here, or click to choose'}</strong>
        <span className="muted">{fresh ? 'Each file becomes a paper.' : 'Murph finds the paper each file belongs to. You check before anything is saved.'}</span>
        <input type="file" accept="application/pdf,.pdf,.zip" multiple disabled={!!busy} onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ''; void take(files) }} />
      </label>
      {refused && <p className="warn" role="status">{refused}</p>}
      {result && <p role="status">{result}</p>}
      {rows.length > 0 && (
        <>
          <ul className="options">
            {rows.map((r) => {
              const about = r.error || (r.found && !r.choice ? note(r.found) : '')
              return (
                <li key={r.id}>
                  <div className="row nowrap"><strong className="grow file">{r.file.name}</strong><button type="button" className="link" disabled={!!busy} aria-label={`Remove ${r.file.name} from this list`} onClick={() => setRows(rows.filter((x) => x.id !== r.id))}>Remove</button></div>
                  {about && <p className="warn">{about}</p>}
                  {!r.found && !r.error ? <p className="muted">Waiting…</p> : r.found && r.found.status !== 'stored' && (
                    <select aria-label={`Paper for ${r.file.name}`} value={r.choice} disabled={!!busy} onChange={(e) => change(r.id, { choice: e.target.value, error: '' })}>
                      <option value="">Leave out</option>
                      {fresh && <option value={NEW}>New paper, named after the file</option>}
                      {waiting.map((p) => <option key={p.study_id} value={p.study_id!} disabled={rows.some((x) => x.id !== r.id && x.choice === p.study_id)}>{p.title}{p.year ? ` (${p.year})` : ''}</option>)}
                    </select>
                  )}
                </li>
              )
            })}
          </ul>
          <div className="row">
            <button type="button" className="primary" disabled={!!busy || !chosen.length} onClick={() => void save()}>Add {chosen.length} {chosen.length === 1 ? 'PDF' : 'PDFs'}</button>
            <button type="button" disabled={!!busy} onClick={() => { setRows([]); setRefused('') }}>Clear the list</button>
          </div>
        </>
      )}
    </div>
  )
}

export function AddPdfs({ project, reload, panel }: ViewProps) {
  const waiting = project.papers.filter((p) => !p.has_pdf)
  return (
    <div className="columns">
      <main>
        <div className="setup wide">
          <h2>Add PDFs</h2>
          {project.has_records && !project.automatic && <FreePdfs pid={project.id} onFound={reload} />}
          <DropBox project={project} onAdded={reload} />
          {waiting.length > 0 && (
            <section>
              <h3>Papers without a PDF ({waiting.length})</h3>
              <ul className="plain">{waiting.map((p) => <li key={p.key}>{p.title} {p.year && <span className="muted">{p.year}</span>}</li>)}</ul>
            </section>
          )}
          {!waiting.length && project.has_records && <p className="muted">No paper is waiting for a PDF. Papers appear here once you include them in screening.</p>}
          <div className="row">
            {project.automatic ? <a className="button" href={`#/p/${project.id}/auto`}>Back to automatic mode</a>
              : <>{project.has_records && <a className="button" href={`#/p/${project.id}/fulltext`}>Go to the full texts</a>}<a className="button" href={`#/p/${project.id}/extract`}>Go to the extraction</a></>}
          </div>
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
