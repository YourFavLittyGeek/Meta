import { useEffect, useRef, useState } from 'react'
import { api, message, type SearchData, type ZoteroCollection } from './api'

const some = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

/** Papers and PDFs straight from the Zotero on this computer. Nothing in Zotero changes. */
export function Zotero({ pid, onDone }: { pid: string; onDone: (d: SearchData) => void }) {
  const [list, setList] = useState<ZoteroCollection[] | null>(null)
  const [chosen, setChosen] = useState('')
  const [withPdfs, setWithPdfs] = useState(true)
  const [busy, setBusy] = useState('')
  const [copying, setCopying] = useState(false)
  const [said, setSaid] = useState('')
  const [error, setError] = useState('')
  const stop = useRef(false)
  useEffect(() => {
    stop.current = false
    return () => { stop.current = true }
  }, [])

  const connect = async () => {
    setBusy('Asking Zotero…')
    setError('')
    try {
      setList((await api.zotero()).collections)
    } catch (e) {
      setError(message(e))
    }
    setBusy('')
  }

  const bring = async () => {
    const collection = list?.find((c) => `${c.library}/${c.key}` === chosen)
    if (!collection) return
    stop.current = false
    setBusy('Getting the papers…')
    setError('')
    setSaid('')
    try {
      const got = await api.fromZotero(pid, collection)
      onDone(got.search)
      const parts = [got.added ? `${some(got.added, 'paper')} added.` : 'No new papers.']
      if (got.already) parts.push(`${some(got.already, 'paper')} had come from Zotero before.`)
      if (got.alone) parts.push(`${some(got.alone, 'PDF')} left out, because Zotero has no details of the paper. In Zotero, right-click such a PDF and choose “Retrieve Metadata”, then bring the collection in again.`)
      if (withPdfs) {
        const count = { added: 0, missing: 0, has: 0, bad: 0 }
        setCopying(true)
        for (const [n, paper] of got.pdfs.entries()) {
          if (stop.current) break
          setBusy(`Copying PDF ${(n + 1).toLocaleString()} of ${got.pdfs.length.toLocaleString()}…`)
          try {
            count[(await api.pdfFromZotero(pid, collection.library, paper)).state]++
          } catch {
            count.bad++
          }
        }
        setCopying(false)
        const left = got.pdfs.length - count.added - count.missing - count.has - count.bad
        parts.push(count.added ? `${some(count.added, 'PDF')} copied.` : got.pdfs.length ? 'No PDFs copied.' : 'There were no new PDFs to copy.')
        if (count.missing) parts.push(`${some(count.missing, 'PDF')} ${count.missing === 1 ? 'is' : 'are'} not on this computer. Open ${count.missing === 1 ? 'it' : 'them'} once in Zotero, so that it downloads the file, then bring the collection in again.`)
        if (count.bad) parts.push(`${some(count.bad, 'PDF')} could not be read.`)
        if (left) parts.push(`Stopped with ${some(left, 'PDF')} left. Bring the collection in again to get the rest.`)
        if (count.added) onDone(await api.search(pid))
      }
      setSaid(parts.join(' '))
    } catch (e) {
      setError(message(e))
    }
    setCopying(false)
    setBusy('')
  }

  return (
    <section className="sheet">
      <h3>From Zotero on this computer</h3>
      <p className="muted">Zotero has to be open. Murph copies the papers and their PDFs, and changes nothing in Zotero. Everything stays on this computer.</p>
      {!list ? (
        <div className="row"><button disabled={!!busy} onClick={() => void connect()}>{busy || 'Choose a collection'}</button></div>
      ) : (
        <>
          <select aria-label="Collection in Zotero" value={chosen} disabled={!!busy} onChange={(e) => { setChosen(e.target.value); setSaid(''); setError('') }}>
            <option value="">Choose a collection</option>
            {list.map((c) => <option key={`${c.library}/${c.key}`} value={`${c.library}/${c.key}`}>{c.path}{c.key ? '' : ' (everything)'}</option>)}
          </select>
          <label className="row"><input type="checkbox" checked={withPdfs} disabled={!!busy} onChange={(e) => setWithPdfs(e.target.checked)} />Copy the PDFs too</label>
          <p className="muted">Collections inside it come along.</p>
          <div className="row">
            <button className="primary" disabled={!!busy || !chosen} onClick={() => void bring()}>{busy || 'Bring in the papers'}</button>
            {copying && <button onClick={() => { stop.current = true }}>Stop</button>}
            {!busy && <button className="link" onClick={() => void connect()}>Refresh the list</button>}
          </div>
        </>
      )}
      <div aria-live="polite">{said && <p>{said}</p>}</div>
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  )
}
