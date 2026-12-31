import { useState, type ReactNode } from 'react'
import { api, message, type LocalAi, type Preferences } from './api'
import { KeyForm } from './KeyForm'

export const gb = (bytes: number) => `${(bytes / 1e9).toFixed(1)} GB`

type Listed = LocalAi['models'][number]
export type Model = Omit<Listed, 'group'> & { group: Listed['group'] | 'own' }

export const GROUPS: Record<string, [string, string]> = {
  ranked: ['Ranked for this computer', 'Best first, by score. Slow models are placed lower. Speed is our estimate. The two scores, out of 100, are for clinical texts without and with examples, not for research papers, and come from the'],
  unranked: ['Should run here, but not ranked', 'No published medical score was found for these, so Murph gives them no place.'],
  no: ['Not for this computer', 'They need more memory or disk space than it has.'],
  own: ['Your other models', 'Already on this computer.'],
}

/** Models on this computer that are not in Murph's own list */
export const others = (ai: LocalAi): Model[] => ai.installed.filter((m) => !ai.models.some((x) => x.id === m))
  .map((id) => ({ id, name: id, bytes: 0, memory: 0, group: 'own', rank: null, score: null, speed: '', problem: null }))

export const thisComputer = (ai: LocalAi) =>
  [ai.device.chip && `Apple ${ai.device.chip}`, ai.memory_gb && `${ai.memory_gb} GB of memory`, ai.device.card && `${ai.device.card} with ${ai.device.card_gb} GB`, `${gb(ai.free_bytes)} free on the disk`].filter(Boolean).join(', ')

/** One model of the list, the same in Settings and on the start screen */
export function ModelRow({ m, ai, off, children }: { m: Model; ai: LocalAi; off?: boolean; children: ReactNode }) {
  const here = ai.installed.includes(m.id)
  return (
    <li data-off={off || undefined}>
      <div className="option">
        <div>
          <strong>{m.rank && `${m.rank}. `}{m.name}</strong>{m.id === ai.recommended && <span className="muted"> · suggested for this computer</span>}
          <p className="muted">{m.group === 'own' ? 'Already on this computer' : m.id}{here ? '' : `, ${gb(m.bytes + (ai.program_bytes ?? 0))} to download`}{m.memory ? `, needs ${m.memory} GB of memory` : ''}{m.speed && m.group !== 'no' ? `, ${m.speed} here` : ''}{m.score ? `, score ${m.score[0].toFixed(0)} and ${m.score[1].toFixed(0)}` : ''}</p>
          {m.problem === 'disk' && <p className="warn">Not enough free space on the disk.</p>}
          {!here && m.problem === 'memory' && <p className="warn">Too large for this computer, which has {ai.memory_gb} GB. It may be very slow or not start.</p>}
          {m.terms && <p className="muted">{m.note} By downloading it you accept <a href={m.terms} target="_blank" rel="noreferrer">Google's terms</a>.</p>}
        </div>
        {children}
      </div>
    </li>
  )
}

export function Gemini({ data, onSaved }: { data: Preferences; onSaved: (p: Preferences) => void }) {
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
