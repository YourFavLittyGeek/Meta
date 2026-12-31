import { useCallback, useEffect, useState } from 'react'
import { api, message, type Bringing, type BringChange } from './api'
import { BiasTool, Column, Finish, IMPORT_AI, Issues, Stage, Words } from './Bring'
import { fresh, giveFiles, isPdf, savePdfs, waiting } from './attach'
import { projectsChanged, recall, remember } from './store'

const some = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`
const KEY = (pid: string) => `chat-import-${pid}`

/** The import that the project chat runs, if any, so that it survives a reload. */
export const openImport = (pid: string) => sessionStorage.getItem(KEY(pid))
export const keepImport = (pid: string, id: string | null) => (id ? sessionStorage.setItem(KEY(pid), id) : sessionStorage.removeItem(KEY(pid)))

/** What the chat needs to run an import: the state, and what a message, a file or a click does to it. */
export function useImport(pid: string, id: string | null, ai: { ready: boolean; local: boolean }) {
  const [data, setData] = useState<Bringing | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [agreed, setAgreed] = useState(recall(IMPORT_AI) === '1')
  const [look, setLook] = useState(false)
  const may = ai.ready && (ai.local || agreed)
  useEffect(() => {
    setData(null)
    setError('')
    if (!id) return
    if (fresh.has(id)) { setError(fresh.get(id)!); fresh.delete(id); setLook(true) }
    void api.bring(id).then((d) => { if (d.made) keepImport(pid, null); else setData(d) }, (e) => { keepImport(pid, null); setError(message(e)) })
  }, [id, pid])
  useEffect(() => { // the AI looks at new files without being asked, once it may
    if (!look || !may || !id || !data?.files.length || busy) return
    setLook(false)
    setBusy('Looking at your files')
    void api.lookBring(id).then(setData, (e) => setError(message(e))).finally(() => setBusy(''))
  }, [look, may, id, data, busy])
  const run = useCallback(async (what: string, call: () => Promise<Bringing>) => {
    setBusy(what)
    setError('')
    try {
      setData(await call())
      return true
    } catch (e) {
      setError(message(e))
      return false
    } finally {
      setBusy('')
    }
  }, [])
  const change = (...changes: BringChange[]) => run('Saving', () => api.changeBring(id!, changes))
  /** A message, files or both. What could not be read is shown, the rest goes on */
  const say = async (text: string, files: File[]) => {
    if (!id) return
    setError('')
    if (files.length) {
      const got = await giveFiles(id, files, setBusy)
      const wrong = fresh.get(id) ?? ''
      fresh.delete(id)
      setData(await api.bring(id))
      if (wrong) setError(wrong)
      if (got.some((f) => !isPdf(f)) && !text) setLook(true)
    }
    if (text) await run('Reading what you wrote', () => api.sayBring(id, text, may))
    setBusy('')
  }
  /** Writes it all into the project, then the PDFs that came with it. The answer is what the chat says next */
  const finish = async (name: string) => {
    setBusy('Bringing it in')
    setError('')
    try {
      const { pid: into } = await api.confirmBring(id!, name)
      projectsChanged()
      const pdfs = waiting.get(id!) ?? []
      const left = await savePdfs(into, pdfs, false, setBusy)
      waiting.delete(id!)
      keepImport(pid, null)
      return { pdfs: pdfs.length - left, left }
    } catch (e) {
      setError(message(e))
      return null
    } finally {
      setBusy('')
    }
  }
  const agree = (on: boolean) => { setAgreed(on); remember(IMPORT_AI, on ? '1' : '0'); if (on) setLook(true) }
  return { data, busy, error, may, agreed, agree, change, say, finish, lookUp: () => run('Looking them up', () => api.lookUpBring(id!)) }
}

export type ImportRun = ReturnType<typeof useImport>

/** The import as it stands, in the chat: what Murph found, what you can change, and the button that brings it in. */
export function ImportCard({ run, ai, onDone, onStop }: { run: ImportRun; ai: { ready: boolean; local: boolean; name: string }; onDone: (done: { pdfs: number; left: number }) => void; onStop: () => void }) {
  const { data, busy, change } = run
  if (!data) return null
  const s = data.summary, pdfs = waiting.get(data.id) ?? []
  const sentence = data.stage === 'papers' ? `${some(s.papers, 'paper')} to screen` : [
    s.included && `${s.included.toLocaleString()} included`, s.excluded_fulltext && `${s.excluded_fulltext.toLocaleString()} excluded by full text`, s.excluded_abstract && `${s.excluded_abstract.toLocaleString()} excluded by title and abstract`,
    s.not_retrieved && `${s.not_retrieved.toLocaleString()} not found`, s.to_read && `${s.to_read.toLocaleString()} to read`, s.open && `${s.open.toLocaleString()} to screen`, s.values && some(s.values, 'value'), s.judged && some(s.judged, 'risk of bias judgement'),
  ].filter(Boolean).join(', ')
  return (
    <div className="card chat-import" aria-busy={!!busy}>
      <div className="chat-import-head"><strong>Bringing in your work</strong><span className="muted">Nothing is saved yet</span></div>
      {data.files.length > 0 && <div className="import-counts">
        {([[s.rows, 'row read', 'rows read'], [s.papers, 'paper'], [s.duplicates, 'duplicate'], [data.stage === 'papers' ? 0 : s.included + s.excluded_abstract + s.excluded_fulltext + s.not_retrieved + s.to_read, 'decision'], [s.judged ?? 0, 'risk of bias judgement'], [s.known, 'already here', 'already here']] as [number, string, string?][])
          .filter(([n], i) => n > 0 || i < 2).map(([n, one, many]) => <span key={one}><b>{n.toLocaleString()}</b> {n === 1 ? one : many ?? `${one}s`}</span>)}
      </div>}
      {data.files.map((f) => (
        <details key={f.id} className="import-file" open={f.sheets.some((t) => t.used && t.columns.some((c) => c.unsure))}>
          <summary><span className="grow">{f.name}</span><small className="muted">{some(f.sheets.reduce((n, t) => n + (t.used ? t.rows : 0), 0), 'row')} · {f.sheets.some((t) => t.used && t.columns.some((c) => c.unsure)) ? 'check the columns' : 'see the columns'}</small></summary>
          <BiasTool file={f} onChange={change} />
          {f.sheets.filter((t) => t.used).map((t, n) => (
            <table className="means" key={n}><thead><tr><th>In your file</th><th>First value</th><th>In Murph</th></tr></thead><tbody>
              {t.columns.map((c, i) => <Column key={`${i}${JSON.stringify(c)}`} column={c} data={data} onRole={(role) => void change({ do: 'column', file: f.id, sheet: f.sheets.indexOf(t), column: i, ...role })} />)}
            </tbody></table>
          ))}
          <button type="button" className="link" onClick={() => void change({ do: 'remove', file: f.id })}>Leave this file out</button>
        </details>
      ))}
      {pdfs.length > 0 && <p className="muted">{some(pdfs.length, 'PDF')} wait here and go to their papers once you bring it in.</p>}
      <Issues data={data} onChange={change} onLookUp={() => void run.lookUp()} busy={!!busy} />
      {data.files.length > 0 && <details className="import-more"><summary>How far you got, and your words for decisions</summary><Stage data={data} onChange={change} /><Words data={data} onChange={change} /></details>}
      {ai.ready && !ai.local && !run.agreed && data.files.length > 0 && <label className="confirm"><input type="checkbox" checked={run.agreed} onChange={(e) => run.agree(e.target.checked)} />Let {ai.name} help: send what I write here, the names of my columns with their first values, and the names of papers with a problem</label>}
      {data.files.length > 0 && <Finish data={data} pdfs={pdfs.length} busy={busy} sentence={sentence} onFinish={async (name) => { const done = await run.finish(name); if (done) onDone(done) }} />}
      <div className="row chat-import-foot"><a className="link" href={`#/bring/${data.id}`}>Open the full view</a><button type="button" className="link" disabled={!!busy} onClick={onStop}>Stop bringing it in</button></div>
      {run.error && <p className="error" role="alert">{run.error}</p>}
    </div>
  )
}

/** The messages of the import, said in the chat. */
export const importTurns = (data: Bringing | null) => (data?.messages ?? []).map((m) => ({ role: m.role, text: m.role === 'user' && m.files?.length ? [m.files.join(', '), m.text].filter(Boolean).join('\n') : m.text, changes: m.changes ?? [] }))
