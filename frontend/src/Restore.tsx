import { useRef, useState } from 'react'
import { api, message, type BackupFile, type Merged } from './api'
import { projectsChanged } from './store'

const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
const many = (n: number, one: string, more = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : more}`

/** What came, or would come, from the other file. */
function Came({ m }: { m: Merged }) {
  const parts = [m.papers && many(m.papers, 'paper'), m.decisions && many(m.decisions, 'decision'), m.values && many(m.values, 'value'), m.judgements && many(m.judgements, 'judgement')].filter(Boolean)
  return (
    <>
      <p>{parts.length ? `New in the file: ${parts.join(', ')}.` : m.history === 0 ? 'The file has nothing that is not here already.' : 'New in the file: only smaller changes, such as notes or settings.'}</p>
      {m.both.length > 0 && <details open={m.both.length < 6}><summary>{many(m.both.length, 'thing was', 'things were')} changed on both sides</summary><ul className="reasons">{m.both.map((b) => <li key={b}>{b}</li>)}</ul></details>}
    </>
  )
}

/** Opens a saved project. Nothing is changed before the person has seen what is in the file. */
export function Restore() {
  const [file, setFile] = useState<BackupFile | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState<{ id: string; kept: string | null; title: string; merged?: Merged } | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const run = async (text: string, act: () => Promise<void>) => {
    setBusy(text)
    setError('')
    try {
      await act()
    } catch (e) {
      setError(message(e))
    }
    setBusy('')
  }
  const choose = (chosen: File) => run('Checking the file…', async () => { setDone(null); setFile(await api.lookAtBackup(chosen)) })
  const cancel = () => { if (file) void api.dropBackup(file.id).catch(() => undefined); setFile(null) }
  const put = (how: 'new' | 'replace' | 'merge') => run(how === 'merge' ? 'Merging…' : 'Restoring…', async () => {
    const now = await api.restoreBackup(file!.id, how)
    setDone({ ...now, title: file!.title })
    setFile(null)
    projectsChanged()
  })
  return (
    <ul className="options restore">
      <li>
        <div className="option">
          <div>
            <strong>Restore a project, or merge a colleague's work</strong>
            <p className="muted">From a file that ends in .murph, or .dalil from before the new name. To share the work, save one on the Files page and send it. When your colleague sends it back, open it here.</p>
          </div>
          <button disabled={!!busy} onClick={() => input.current?.click()}>{busy || 'Choose a file'}</button>
        </div>
        <input ref={input} type="file" accept=".murph,.dalil" hidden aria-label="Backup file" onChange={(e) => { const chosen = e.target.files?.[0]; e.target.value = ''; if (chosen) void choose(chosen) }} />
        {error && <p className="error" role="alert">{error}</p>}
        {done && <div role="status"><p><strong>{done.title}</strong> is {done.merged ? 'merged' : 'restored'}. <a href={`#/p/${done.id}`}>Open it</a></p>{done.merged && <Came m={done.merged} />}{!!done.merged?.disagree && <p className="warn">You disagree on {many(done.merged.disagree, 'paper')}. Settle them on the Screening and Full text pages.</p>}{!!done.merged?.differ && <p className="warn">You read {many(done.merged.differ, 'value')} differently. Settle them on the Extraction page.</p>}{done.kept && <p className="muted">The project as it was before is saved here: <code>{done.kept}</code></p>}</div>}
      </li>
      {file && (
        <li>
          <strong>{file.title}</strong>
          <p>Saved on {when(file.made)} with Murph {file.app}. {many(file.papers, 'paper')}, {many(file.decisions, 'decision')}, {many(file.values, 'value')}, {many(file.pdfs, 'PDF')}.</p>
          {file.missing > 0 && <p className="warn">{many(file.missing, 'PDF was', 'PDFs were')} already missing when this backup was made.</p>}
          {file.here && <p>This project is already here{file.here.title !== file.title && ` as “${file.here.title}”`}, last changed on {when(file.here.changed)}. Merging keeps the work of both. Replacing puts the file in its place. Murph first saves a backup of the project as it is now.</p>}
          {file.merge && <Came m={file.merge} />}
          {file.why && <p className="warn">They cannot be merged. {file.why}</p>}
          <div className="row">
            {!file.here && <button className="primary" disabled={!!busy} onClick={() => void put('new')}>Restore</button>}
            {file.merge && <button className="primary" disabled={!!busy || !file.merge.history} onClick={() => void put('merge')}>Merge the two</button>}
            {file.here && <button disabled={!!busy} onClick={() => void put('replace')}>Replace it with the file</button>}
            <button disabled={!!busy} onClick={cancel}>Cancel</button>
          </div>
        </li>
      )}
    </ul>
  )
}
