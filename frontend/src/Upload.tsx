import { useState } from 'react'
import { api, message } from './api'

export function Upload({ label, primary, pid, studyId, keep, onDone }: { label: string; primary?: boolean; /** Also for a paper that has not passed screening */ keep?: boolean; pid: string; studyId: string | null; onDone: (key: string) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return (
    <div className="upload">
      <label className={`button ${primary ? 'primary' : ''}`}>
        {busy ? 'Saving…' : label}
        <input
          type="file" accept="application/pdf,.pdf" disabled={busy}
          onChange={async (e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (!file) return
            setBusy(true)
            setError('')
            try {
              onDone((await (keep && studyId ? api.keepPdf(pid, studyId, file) : api.upload(pid, file, studyId))).key)
            } catch (x) {
              setError(message(x))
            }
            setBusy(false)
          }}
        />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
