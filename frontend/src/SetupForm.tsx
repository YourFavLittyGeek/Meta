import type { Setup } from './api'

export const ELEMENTS = {
  cocopop: [['condition', 'Condition'], ['population', 'Population'], ['context', 'Context (country or setting)']],
  pico: [['population', 'Population'], ['intervention', 'Intervention'], ['comparison', 'Comparison'], ['outcome', 'Outcome']],
} as const

interface Props {
  value: Setup
  onChange: (value: Setup) => void
  full: boolean
  automatic?: boolean
}

/** The question and rules, used both to start a project and to amend its protocol. */
export function SetupForm({ value, onChange, full, automatic }: Props) {
  const set = (change: Partial<Setup>) => onChange({ ...value, ...change })
  return (
    <>
      <fieldset>
        <legend>Type of question</legend>
        <label className="confirm"><input type="radio" checked={value.framework === 'cocopop'} onChange={() => set({ framework: 'cocopop' })} />How common something is, or a result in one group</label>
        <label className="confirm"><input type="radio" checked={value.framework === 'pico'} onChange={() => set({ framework: 'pico' })} />Comparing two groups or treatments</label>
      </fieldset>
      <div className="pair">
        {ELEMENTS[value.framework].map(([key, label]) => (
          <label key={key}>{label}<input value={value.elements[key] ?? ''} onChange={(e) => set({ elements: { ...value.elements, [key]: e.target.value } })} /></label>
        ))}
      </div>
      {full && (
        <>
          <p className="muted">
            Separate synonyms with commas, for example: hypertension, high blood pressure. The search finds papers with any of them.
            {value.framework === 'cocopop' && (automatic ? ' In the next step you choose whether papers must name the context.' : " Context isn't searched, because abstracts often leave it out.")}
          </p>
          <div className="pair">
            <label>Published from<input inputMode="numeric" placeholder="Any year" value={value.start_year ?? ''} onChange={(e) => set({ start_year: e.target.value })} /></label>
            <label>Published to<input inputMode="numeric" placeholder="Any year" value={value.end_year ?? ''} onChange={(e) => set({ end_year: e.target.value })} /></label>
          </div>
          <Rules title="Include if" rows={value.inclusion} onChange={(inclusion) => set({ inclusion })} />
          <Rules title="Exclude if" rows={value.exclusion} onChange={(exclusion) => set({ exclusion })} />
        </>
      )}
    </>
  )
}

function Rules({ title, rows, onChange }: { title: string; rows: Setup['inclusion']; onChange: (rows: Setup['inclusion']) => void }) {
  return (
    <fieldset>
      <legend>{title}</legend>
      {rows.map((row, i) => (
        <div className="row nowrap" key={i}>
          <input aria-label={`${title}, rule ${i + 1}`} value={row.text} onChange={(e) => onChange(rows.map((r, n) => (n === i ? { ...r, text: e.target.value } : r)))} />
          <button type="button" aria-label={`Remove rule ${i + 1}`} onClick={() => onChange(rows.filter((_, n) => n !== i))}>×</button>
        </div>
      ))}
      <button type="button" className="link same" onClick={() => onChange([...rows, { text: '' }])}>Add a rule</button>
    </fieldset>
  )
}
