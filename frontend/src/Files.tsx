import { useEffect, useState } from 'react'
import { api, message, type ProjectFile } from './api'
import { drawPng, saveFrom, SavePicture } from './Picture'
import { DraftPage } from './DraftPage'
import { filesOpen } from './Journey'
import type { ViewProps } from './Workspace'

/** Every picture and table DALIL made for this project. */
export function Files(props: ViewProps) {
  return props.itemKey === 'draft' ? <DraftPage {...props} /> : <List {...props} />
}

function List({ project, panel, revision }: ViewProps) {
  const pid = project.id
  const [files, setFiles] = useState<ProjectFile[] | null>(null)
  const [error, setError] = useState('')
  const [drawn, setDrawn] = useState<number | null>(null)
  useEffect(() => void api.files(pid).then(setFiles, (e) => setError(message(e))), [pid, revision, project])
  const pictures = files?.filter((f) => f.kind === 'picture') ?? []
  const tables = files?.filter((f) => f.kind === 'table') ?? []
  const all = async () => {
    setError('')
    try {
      const ids: string[] = []
      for (const p of pictures) {
        setDrawn(ids.length + 1)
        ids.push((await api.keepPicture(await drawPng(api.fileUrl(pid, p.path)))).id)
      }
      saveFrom(api.zipUrl(pid, ids), 'files.zip')
    } catch (e) {
      setError(message(e))
    }
    setDrawn(null)
  }
  return (
    <div className="columns">
      <main>
        <div className="files">
          <div className="files-top">
            <h2>Pictures, tables and reports</h2>
            {!!files?.length && <button className="primary" disabled={drawn !== null} onClick={() => void all()}>{drawn === null ? 'Save everything as a ZIP' : pictures.length ? `Drawing picture ${drawn} of ${pictures.length}…` : 'Collecting…'}</button>}
          </div>
          {!filesOpen(project) && <p className="muted">Your analysis is not finished, so these files can still change.</p>}
          {error && <p className="error" role="alert">{error}</p>}
          <section className="backup-row">
            <div className="grow"><strong>Backup of the whole project</strong><p className="muted">Everything in one file, with the PDFs, decisions, history and conversations. Open it in Settings, here or on another computer. A colleague can work in it on their own computer and send it back, and Settings merges the two. Keep it as safe as the project itself.</p></div>
            <a className="button" href={api.backupUrl(pid)} download>Save a backup</a>
          </section>
          {files?.length === 0 && <p>Nothing here yet. The first file appears once your search has found papers, or you added something to extract.</p>}
          {pictures.length > 0 && (
            <section>
              <h3>Pictures</h3>
              <ul className="pictures">
                {pictures.map((f) => (
                  <li key={f.path}>
                    <img src={api.fileUrl(pid, f.path)} alt="" loading="lazy" />
                    <div><strong>{f.title}</strong><p className="muted">{f.about}</p><SavePicture url={api.fileUrl(pid, f.path)} name={f.file.replace(/\.svg$/, '')} /></div>
                  </li>
                ))}
              </ul>
              <p className="muted">PNG is for Word and PowerPoint. SVG stays sharp at every size, for journals and posters.</p>
            </section>
          )}
          {tables.length > 0 && (
            <section>
              <h3>Tables</h3>
              <ul className="options">
                {tables.map((f) => (
                  <li key={f.path}><div className="grow"><strong>{f.title}</strong><p className="muted">{f.about}</p></div>{f.path === 'draft.docx' && <a className="button" href={`#/p/${pid}/files/draft`}>Read</a>}{f.path === 'amstar-2.docx' && <a className="button" href={`#/p/${pid}/check/amstar`}>Answer</a>}<a className="button" href={api.fileUrl(pid, f.path)} download={f.file}>Save as {f.file.endsWith('.csv') ? 'CSV' : f.file.endsWith('.docx') ? 'Word' : f.file.endsWith('.R') ? 'R script' : 'Excel'}</a></li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </main>
      <aside aria-label="Project status">{panel}</aside>
    </div>
  )
}
