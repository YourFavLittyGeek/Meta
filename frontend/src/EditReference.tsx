import { useState } from 'react'
import { api, message, type Reference, type ReferenceText } from './api'

const MORE = [['volume', 'Volume'], ['number', 'Issue'], ['pages', 'Pages'], ['publisher', 'Publisher'], ['place', 'Place'], ['issn', 'ISSN'], ['isbn', 'ISBN']] as const

/** Every part of a reference, to correct what the databases got wrong */
export function EditReference({ paper: p, texts, onDone }: { paper: Reference; texts: ReferenceText; onDone: (saved: boolean) => Promise<void> }) {
  const [v, setV] = useState<Record<string, string>>({
    title: p.title, authors: p.authors.join('\n'), year: String(p.year ?? ''), journal: p.journal ?? '', doi: p.doi ?? '', pmid: p.pmid ?? '', abstract: texts.abstract ?? '', kind: texts.kind,
    ...Object.fromEntries(MORE.map(([k]) => [k, texts.details[k] ?? ''])),
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const box = (k: string, label: string) => <label key={k}>{label}<input value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} /></label>
  const area = (k: string, label: string, rows: number) => <label>{label}<textarea rows={rows} value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} /></label>
  return (
    <form className="edit-ref" onSubmit={async (e) => {
      e.preventDefault()
      setBusy(true)
      try { await api.editReference(p.id, { values: v }); await onDone(true) } catch (x) { setError(message(x)); setBusy(false) }
    }}>
      <h2>Edit the reference</h2>
      {area('title', 'Title', 3)}
      {area('authors', 'Authors, one on each line', Math.min(6, p.authors.length + 1))}
      <div className="pair">{box('year', 'Year')}<label>Kind<select value={v.kind} onChange={(e) => setV({ ...v, kind: e.target.value })}><option value="">Not known</option>{Object.entries(texts.kinds).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label></div>
      {box('journal', 'Journal, book or conference')}
      <div className="pair">{box('doi', 'DOI')}{box('pmid', 'PubMed number')}{MORE.map(([k, l]) => box(k, l))}</div>
      {area('abstract', 'Abstract', 5)}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row"><button className="primary" disabled={busy || !v.title.trim()}>Save</button><button type="button" onClick={() => void onDone(false)}>Cancel</button></div>
    </form>
  )
}
