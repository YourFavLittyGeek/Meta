import { useState } from 'react'
import { api, message, type Preferences } from './api'

/** Saves or removes one key. The saved key is never shown again. */
export function KeyForm({ name, setting, has, also = {}, onSaved }: { name: string; setting: string; has: boolean; also?: object; onSaved: (p: Preferences) => void }) {
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  const save = (key: string, more: object) =>
    api.savePreferences({ [setting]: key, ...more }).then((p) => { setValue(''); setError(''); onSaved(p) }, (e) => setError(message(e)))
  return (
    <>
      <form onSubmit={(e) => { e.preventDefault(); void save(value, also) }}>
        <input
          className="grow" type="password" autoComplete="off" spellCheck={false} aria-label={`${name} key`} value={value}
          placeholder={has ? 'A key is saved. Paste a new one to replace it.' : `Paste your ${name} key`} onChange={(e) => setValue(e.target.value)}
        />
        <button disabled={!value.trim()}>Save</button>
        {has && <button type="button" onClick={() => void save('', {})}>Remove</button>}
      </form>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  )
}
