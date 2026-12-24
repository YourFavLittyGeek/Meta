import { useRef, useState } from 'react'
import { api, message, type BackupFile } from './api'
import { projectsChanged } from './store'

const when = (iso: string) => new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
const many = (n: number, one: string, more = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : more}`

/** Opens a saved project. Nothing is changed before the person has seen what is in the file. */
export function Restore() {
  const [file, setFile] = useState<BackupFile | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [done, setDone] = useState<{ id: string; kept: string | null; title: string } | null>(null)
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
  const put = () => run('Restoring…', async () => {
    const now = await api.restoreBackup(file!.id, !!file!.here)
    setDone({ ...now, title: file!.title })
    setFile(null)
    projectsChanged()
  })
  return (
    <ul className="options restore">
      <li>
        <div className="option">
          <div>
            <strong>Restore a project</strong>
            <p className="muted">From a backup file that ends in .dalil. You make one on the Files page of a project.</p>
          </div>
          <button disabled={!!busy} onClick={() => input.current?.click()}>{busy || 'Choose a file'}</button>
        </div>
        <input ref={input} type="file" accept=".dalil" hidden aria-label="Backup file" onChange={(e) => { const chosen = e.target.files?.[0]; e.target.value = ''; if (chosen) void choose(chosen) }} />
        {error && <p className="error" role="alert">{error}</p>}
        {done && <div role="status"><p><strong>{done.title}</strong> is restored. <a href={`#/p/${done.id}`}>Open it</a></p>{done.kept && <p className="muted">The project as it was before is saved here: <code>{done.kept}</code></p>}</div>}
      </li>
      {file && (
        <li>
          <strong>{file.title}</strong>
          <p>Saved on {when(file.made)} with DALIL {file.app}. {many(file.papers, 'paper')}, {many(file.decisions, 'decision')}, {many(file.values, 'value')}, {many(file.pdfs, 'PDF')}.</p>
          {file.missing > 0 && <p className="warn">{many(file.missing, 'PDF was', 'PDFs were')} already missing when this backup was made.</p>}
          {file.here && <p className="warn">This project is already here{file.here.title !== file.title && ` as “${file.here.title}”`}, last changed on {when(file.here.changed)}. Restoring puts the saved one in its place. DALIL first saves a backup of the project as it is now.</p>}
          <div className="row">
            <button className="primary" disabled={!!busy} onClick={() => void put()}>{file.here ? 'Replace it with the saved one' : 'Restore'}</button>
            <button disabled={!!busy} onClick={cancel}>Cancel</button>
          </div>
        </li>
      )}
    </ul>
  )
}
