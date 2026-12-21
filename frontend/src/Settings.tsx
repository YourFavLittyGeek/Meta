import { useCallback, useEffect, useState } from 'react'
import { api, message, type LocalAi, type Preferences } from './api'
import { KeyForm } from './KeyForm'

const gb = (bytes: number) => `${(bytes / 1e9).toFixed(1)} GB`

export function Settings() {
  const [data, setData] = useState<Preferences | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => api.preferences().then(setData, (e) => setError(message(e))), [])
  useEffect(() => {
    document.title = 'Settings · META'
    void load()
  }, [load])
  return (
    <main className="page settings">
      <h1>Settings</h1>
      {error && <p className="error" role="alert">{error}</p>}
      <section>
        <h2>Appearance</h2>
        <Theme />
      </section>
      {data && (
        <>
          <section>
            <h2>AI</h2>
            <p className="muted">Powers the assistant and the suggestions. META works without it, and every suggestion waits for your approval.</p>
            <Local provider={data.ai.provider} onChanged={load} />
            <Gemini data={data} onSaved={setData} />
          </section>
          <section>
            <h2>Your data</h2>
            <p className="muted">Projects and PDFs are kept in this folder. Copy it to make a backup while META is closed.</p>
            <code>{data.folder}</code>
          </section>
          <p className="muted">META {data.version}</p>
        </>
      )}
    </main>
  )
}

function Theme() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme)
  const pick = (next: string) => {
    document.documentElement.dataset.theme = next
    setTheme(next)
    try {
      localStorage.setItem('theme', next)
    } catch {
      // Storage is blocked: the choice lasts until the page is closed
    }
  }
  return (
    <div className="row" role="group" aria-label="Theme">
      {['dark', 'light'].map((t) => <button key={t} className={theme === t ? 'primary' : undefined} aria-pressed={theme === t} onClick={() => pick(t)}>{t === 'dark' ? 'Dark' : 'Light'}</button>)}
    </div>
  )
}

function Local({ provider, onChanged }: { provider: string; onChanged: () => unknown }) {
  const [ai, setAi] = useState<LocalAi | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const working = ai?.job.running ?? false
  useEffect(() => {
    let live = true
    const look = () => api.localAi().then((s) => live && setAi(s), (e) => live && setError(message(e)))
    void look()
    const timer = setInterval(look, working ? 700 : 4000)
    return () => { live = false; clearInterval(timer) }
  }, [working])
  // The page around this one shows which AI is in use, and that changes when a download ends
  useEffect(() => void onChanged(), [ai?.in_use, onChanged])
  const run = async (action: 'set_up' | 'cancel' | 'start' | 'remove', model?: string) => {
    setBusy(true)
    setError('')
    try {
      setAi(await api.changeLocalAi(action, model))
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  if (!ai) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading…</p>
  const { job } = ai
  const own = ai.installed.filter((m) => !ai.models.some((x) => x.id === m)).map((id) => ({ id, name: 'Already on this computer', bytes: 0, memory: 0 }))
  return (
    <ul className="options">
      <li>
        <div className="option">
          <div>
            <strong>On this computer</strong>
            <p className="muted">Free and private: nothing is sent out. It is slower than an online AI and makes more mistakes.{ai.memory_gb ? ` This computer has ${ai.memory_gb} GB of memory.` : ''}</p>
          </div>
        </div>
        {!ai.can_install && <p className="warn">Install Ollama from ollama.com and start it. The models then appear here.</p>}
        {provider === 'ollama' && !ai.running && ai.program && !working && (
          <div className="row"><p className="warn">The local AI is not running.</p><button disabled={busy} onClick={() => void run('start')}>Start it</button></div>
        )}
        {working && (
          <div role="status">
            <p>{job.step}{job.total ? `: ${gb(job.done)} of ${gb(job.total)}` : '…'}</p>
            {job.total ? <progress value={job.done} max={job.total} aria-label={job.step} /> : <progress aria-label={job.step} />}
          </div>
        )}
        {working && <div><button disabled={busy} onClick={() => void run('cancel')}>Stop</button></div>}
        {(error || job.error) && <p className="error" role="alert">{error || job.error}</p>}
      </li>
      {ai.can_install && [...ai.models, ...own].map((m) => {
        const here = ai.installed.includes(m.id)
        const using = ai.in_use === m.id
        return (
          <li key={m.id}>
            <div className="option">
              <div>
                <strong>{m.name}</strong>{m.id === ai.recommended && <span className="muted"> · suggested for this computer</span>}
                <p className="muted">{m.id}{here ? '' : `, ${gb(m.bytes + (ai.program_bytes ?? 0))} to download`}{m.memory ? `, needs ${m.memory} GB of memory` : ''}</p>
              </div>
              {here && m.bytes > 0 && <button disabled={busy || working} aria-label={`Remove ${m.id}`} onClick={() => void run('remove', m.id)}>Remove</button>}
              {using && here ? <span>In use</span> : <button className={m.id === ai.recommended ? 'primary' : undefined} disabled={busy || working} aria-label={`${here ? 'Use' : 'Download'} ${m.id}`} onClick={() => void run('set_up', m.id)}>{here ? 'Use' : 'Download'}</button>}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function Gemini({ data, onSaved }: { data: Preferences; onSaved: (p: Preferences) => void }) {
  const [error, setError] = useState('')
  const using = data.ai.provider === 'gemini' && data.ai.gemini_key
  return (
    <ul className="options">
      <li>
        <div className="option">
          <div>
            <strong>Google Gemini</strong>
            <p className="muted">Faster and more accurate. What you ask is sent to Google, after you agree. Get a free key at <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">aistudio.google.com</a>.</p>
          </div>
          {using ? <span>In use</span> : data.ai.gemini_key && <button onClick={() => api.savePreferences({ llm_provider: 'gemini' }).then(onSaved, (e) => setError(message(e)))}>Use</button>}
        </div>
        <KeyForm name="Gemini" setting="gemini_api_key" has={data.ai.gemini_key} also={{ llm_provider: 'gemini' }} onSaved={onSaved} />
        {error && <p className="error" role="alert">{error}</p>}
      </li>
    </ul>
  )
}
