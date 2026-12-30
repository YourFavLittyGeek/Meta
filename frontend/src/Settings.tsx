import { Fragment, useCallback, useEffect, useState } from 'react'
import { ModelTest } from './Preparing'
import { api, message, type Connection as Found, type LocalAi, type Preferences } from './api'
import { flightOn, setFlight } from './flight'
import { KeyForm } from './KeyForm'
import { quotesShown, showQuotes } from './quotes'
import { recall, remember } from './store'
import { Restore } from './Restore'
import { ScreeningTest } from './ScreeningTest'

const gb = (bytes: number) => `${(bytes / 1e9).toFixed(1)} GB`
const TABS = ['General', 'AI', 'Methods', 'Data and internet']
const TAB = 'settings-tab' // kept while Murph is open

export function Settings() {
  const [data, setData] = useState<Preferences | null>(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState(() => recall(TAB) || 'General')
  useEffect(() => remember(TAB, tab), [tab])
  const load = useCallback(() => api.preferences().then(setData, (e) => setError(message(e))), [])
  useEffect(() => {
    document.title = 'Settings · Murph'
    void load()
  }, [load])
  return (
    <main className="page settings">
      <h1>Settings</h1>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="set-tabs" role="tablist" aria-label="Kinds of settings">
        {TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{t}</button>)}
      </div>
      {tab === 'General' && (
        <>
          <section>
            <h2>Appearance</h2>
            <Theme />
            <Lines />
            <Flight />
          </section>
          {data && (
            <>
              <section>
                <h2>Example library</h2>
                <Example on={data.example} />
              </section>
              <p className="muted">Murph {data.version}. Built with free, open-source tools: <a href="/licences.txt" target="_blank" rel="noreferrer">read their licences</a>.</p>
            </>
          )}
        </>
      )}
      {data && tab === 'AI' && (
        <section>
          <p className="muted">Powers the assistant and the suggestions. Murph works without it, and every suggestion waits for your approval.</p>
          <Local provider={data.ai.provider} onChanged={load} />
          <Gemini data={data} onSaved={setData} />
          <ModelTest />
          <ScreeningTest />
        </section>
      )}
      {data && tab === 'Methods' && (
        <section>
          <p className="muted">Extra methods for the Analysis page. Each one was compared with R on many data sets and gave the same numbers, except for the accuracy of a test: in 4 of 200 sets R stopped too early and its numbers differed. No biostatistician has reviewed them yet, so ask one before you publish.</p>
          {data.methods.map((m) => (
            <label key={m.id} className="confirm"><input type="checkbox" checked={m.on} onChange={(e) => api.savePreferences({ [`method_${m.id}_enabled`]: e.target.checked }).then(setData, (x) => setError(message(x)))} /><span><strong>{m.name}</strong><br /><span className="muted">{m.about}</span></span></label>
          ))}
        </section>
      )}
      {data && tab === 'Data and internet' && (
        <>
          <section>
            <h2>Internet connection</h2>
            <Connection data={data} onSaved={setData} />
          </section>
          <section>
            <h2>Your data</h2>
            <Restore />
            <p className="muted">All projects and PDFs are kept in this folder. Copy it while Murph is closed to save everything at once.</p>
            <code>{data.folder}</code>
          </section>
        </>
      )}
    </main>
  )
}

function Lines() {
  const [on, setOn] = useState(quotesShown)
  return <label className="confirm"><input type="checkbox" checked={on} onChange={(e) => { setOn(e.target.checked); showQuotes(e.target.checked) }} />Type film and series lines in the empty question box</label>
}

function Flight() {
  const [on, setOn] = useState(flightOn)
  return <label className="confirm"><input type="checkbox" checked={on} onChange={(e) => { setOn(e.target.checked); setFlight(e.target.checked) }} />Fly past your papers to the library map when you click the pupil of the eye</label>
}

/** Everything on the page belongs to the other library afterwards, so the page starts again */
export const switchLibrary = async (on: boolean, again = false) => {
  await api.showExample(on, again)
  remember('has-papers', '')
  sessionStorage.clear()
  location.hash = '#/'
  location.reload()
}

function Example({ on }: { on: boolean }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const go = async (to: boolean, again = false) => {
    if (again && !confirm('Start the example again? What you changed in it is lost. Your own projects stay as they are.')) return
    setBusy(true)
    setError('')
    try { await switchLibrary(to, again) } catch (e) { setError(message(e)); setBusy(false) }
  }
  return (
    <>
      <p className="muted">Four neurology reviews with made-up papers, PDFs, results and conversations, to try Murph or to show it to others. Your own projects are out of sight meanwhile, and nothing in them changes.</p>
      <div className="row">
        <button className={on ? undefined : 'primary'} disabled={busy} onClick={() => void go(!on)}>{busy ? 'One moment…' : on ? 'Back to my projects' : 'Show the example library'}</button>
        {on && <button disabled={busy} onClick={() => void go(true, true)}>Start the example again</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}

const THEMES = { auto: 'Like this computer', dark: 'Dark', 'glass-black': 'Dark glass', 'glass-night': 'Night glass', 'glass-day': 'Daylight glass' }
declare global { interface Window { showTheme: (name: string) => void } } // in public/theme.js
const savedTheme = () => {
  try {
    if (localStorage.getItem('theme') === 'auto') return 'auto'
  } catch {
    // Storage is blocked
  }
  const { theme, glass, black } = document.documentElement.dataset
  return black !== undefined ? 'glass-black' : glass ? `glass-${glass}` : theme
}

function Theme() {
  const [theme, setTheme] = useState(savedTheme)
  const pick = (next: string) => {
    window.showTheme(next)
    setTheme(next)
    try {
      localStorage.setItem('theme', next)
    } catch {
      // Storage is blocked: the choice lasts until the page is closed
    }
  }
  return (
    <div className="seg themes" role="group" aria-label="Theme">
      {Object.entries(THEMES).map(([t, name]) => <button key={t} aria-pressed={theme === t} onClick={() => pick(t)}>{name}</button>)}
    </div>
  )
}

const GROUPS: Record<string, [string, string]> = {
  ranked: ['Ranked for this computer', 'Best first, by score. Slow models are placed lower. Speed is our estimate. The two scores, out of 100, are for clinical texts without and with examples, not for research papers, and come from the'],
  unranked: ['Should run here, but not ranked', 'No published medical score was found for these, so Murph gives them no place.'],
  no: ['Not for this computer', 'They need more memory or disk space than it has.'],
  own: ['Your other models', 'Already on this computer.'],
}

function Local({ provider, onChanged }: { provider: string; onChanged: () => unknown }) {
  const [ai, setAi] = useState<LocalAi | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [other, setOther] = useState('')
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
  const remove = (id: string, bytes: number, inUse: boolean) => {
    const space = bytes ? ` This frees about ${gb(bytes)}.` : ''
    const next = inUse ? ' Murph uses this model now, so you will have to choose another AI.' : ''
    if (confirm(`Delete ${id} from this computer for good?${space}${next} Other programs that use Ollama lose it too. Your projects stay as they are. To use it again you have to download it again.`)) void run('remove', id)
  }
  if (!ai) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading…</p>
  const { job } = ai
  const own = ai.installed.filter((m) => !ai.models.some((x) => x.id === m)).map((id) => ({ id, name: 'Already on this computer', bytes: 0, memory: 0, note: undefined, terms: undefined, group: 'own', rank: null, score: null, speed: '', problem: null }))
  return (
    <ul className="options">
      <li>
        <div className="option">
          <div>
            <strong>Ollama, on this computer</strong>
            <p className="muted">Murph installs Ollama for you, or uses the one you have. Free and private: nothing is sent out. It is slower than an online AI and makes more mistakes.</p>
            <p className="muted">This computer: {[ai.device.chip && `Apple ${ai.device.chip}`, ai.memory_gb && `${ai.memory_gb} GB of memory`, ai.device.card && `${ai.device.card} with ${ai.device.card_gb} GB`, `${gb(ai.free_bytes)} free on the disk`].filter(Boolean).join(', ')}. Murph suggests {ai.models.find((m) => m.id === ai.recommended)?.name}.</p>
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
        {job.error && !working && <p className="muted">On a work or school network? <a href="#connection" onClick={(e) => { e.preventDefault(); document.getElementById('connection')?.scrollIntoView({ behavior: 'smooth' }) }}>Check the connection</a> to see what is blocked.</p>}
      </li>
      {ai.can_install && [...ai.models, ...own].map((m, i, all) => {
        const here = ai.installed.includes(m.id)
        const using = ai.in_use === m.id
        return (
          <Fragment key={m.id}>
          {m.group !== all[i - 1]?.group && <li className="group"><h3>{GROUPS[m.group][0]}</h3><p className="muted">{GROUPS[m.group][1]}{m.group === 'ranked' && <> <a href={ai.scores_from} target="_blank" rel="noreferrer">BRIDGE Medical Leaderboard</a>.</>}</p></li>}
          <li>
            <div className="option">
              <div>
                <strong>{m.rank && `${m.rank}. `}{m.name}</strong>{m.id === ai.recommended && <span className="muted"> · suggested for this computer</span>}
                <p className="muted">{m.id}{here ? '' : `, ${gb(m.bytes + (ai.program_bytes ?? 0))} to download`}{m.memory ? `, needs ${m.memory} GB of memory` : ''}{m.speed && m.group !== 'no' ? `, ${m.speed} here` : ''}{m.score ? `, score ${m.score[0].toFixed(0)} and ${m.score[1].toFixed(0)}` : ''}</p>
                {m.problem === 'disk' && <p className="warn">Not enough free space on the disk.</p>}
                {!here && m.problem === 'memory' && <p className="warn">Too large for this computer, which has {ai.memory_gb} GB. It may be very slow or not start.</p>}
                {m.terms && <p className="muted">{m.note} By downloading it you accept <a href={m.terms} target="_blank" rel="noreferrer">Google's terms</a>.</p>}
              </div>
              {here && <button disabled={busy || working} aria-label={`Delete ${m.id}`} onClick={() => remove(m.id, m.bytes, using)}>Delete</button>}
              {using && here ? <span>In use</span> : <button className={m.id === ai.recommended ? 'primary' : undefined} disabled={busy || working} aria-label={`${here ? 'Use' : 'Download'} ${m.id}`} onClick={() => void run('set_up', m.id)}>{here ? 'Use' : 'Download'}</button>}
            </div>
          </li>
          </Fragment>
        )
      })}
      {ai.can_install && (
        <li>
          <form onSubmit={(e) => { e.preventDefault(); void run('set_up', other.trim()) }}>
            <input className="grow" aria-label="Another Ollama model" placeholder="Another model, for example mistral:7b" value={other} onChange={(e) => setOther(e.target.value)} />
            <button disabled={busy || working || !other.trim()}>Download</button>
          </form>
          <p className="muted">Any name from <a href="https://ollama.com/library" target="_blank" rel="noreferrer">ollama.com/library</a>. Murph was tested with Qwen 3.5.</p>
        </li>
      )}
    </ul>
  )
}

function Connection({ data, onSaved }: { data: Preferences; onSaved: (p: Preferences) => void }) {
  const [found, setFound] = useState<Found | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [proxy, setProxy] = useState(data.proxy.typed)
  const check = async () => {
    setBusy(true)
    setError('')
    try {
      setFound(await api.checkConnection())
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const blocked = found?.services.filter((s) => s.problem) ?? []
  return (
    <ul className="options" id="connection">
      <li>
        <div className="option">
          <p className="muted">Hospitals, universities and companies often block downloads. This tries every service Murph uses.{data.proxy.in_use && ` Your network uses the proxy ${data.proxy.in_use}.`}</p>
          <button disabled={busy} onClick={() => void check()}>{busy ? 'Checking…' : 'Check the connection'}</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </li>
      {found?.services.map((s) => (
        <li key={s.id}>
          <div className="option"><div><strong>{s.name}</strong>{s.problem && <p className="warn">{s.problem}</p>}</div><span>{s.problem ? 'Blocked' : 'Works'}</span></div>
        </li>
      ))}
      {blocked.length > 0 && (
        <li>
          <strong>What to do</strong>
          <p>Ask your IT team to allow these addresses: {blocked.map((s) => s.allow).join(', ')}.</p>
          {blocked.some((s) => s.id === 'program' || s.id === 'models') && <p>Or download the AI once on another network, such as at home. After that it works without the internet.{!blocked.some((s) => s.id === 'gemini') && ' Google Gemini works on this network, so you can use it now with a free key.'}</p>}
        </li>
      )}
      <li>
        <form onSubmit={(e) => { e.preventDefault(); api.savePreferences({ proxy_url: proxy }).then((p) => { onSaved(p); setProxy(p.proxy.typed); void check() }, (x) => setError(message(x))) }}>
          <input className="grow" aria-label="Proxy address" placeholder="Proxy, only if your IT team gave you one" value={proxy} onChange={(e) => setProxy(e.target.value)} />
          <button disabled={busy || proxy.trim() === data.proxy.typed}>Save</button>
        </form>
      </li>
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
