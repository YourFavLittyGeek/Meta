import type { Setup } from './api'
import { framework, FRAMEWORKS } from './frameworks'

/** The question and the rules of a protocol. */
export function SetupForm({ value, onChange, children }: { value: Setup; onChange: (value: Setup) => void; children?: React.ReactNode }) {
  const set = (change: Partial<Setup>) => onChange({ ...value, ...change })
  const about = framework(value.framework)
  const unsearched = about.elements.filter((e) => !about.searched.includes(e.field)).map((e) => e.label)
  return (
    <>
      <section className="sheet">
        <h3>Question</h3>
        {children}
        <label>Type of question<select value={value.framework} onChange={(e) => set({ framework: e.target.value })}>{FRAMEWORKS.map((f) => <option key={f.id} value={f.id}>{f.name}: {f.about}</option>)}</select></label>
        <div className="pair">
          {about.elements.map((e) => <label key={e.field}>{e.label}<input value={value.elements[e.field] ?? ''} onChange={(x) => set({ elements: { ...value.elements, [e.field]: x.target.value } })} /></label>)}
        </div>
        <p className="muted">
          Separate synonyms with commas, for example: hypertension, high blood pressure. The search finds papers with any of them.
          {unsearched.length > 0 && ` Not used in the search, because abstracts often leave it out: ${unsearched.join(', ')}.`}
        </p>
      </section>
      <section className="sheet">
        <h3>Years</h3>
        <div className="pair">
          <label>Published from<input inputMode="numeric" placeholder="Any year" value={value.start_year ?? ''} onChange={(e) => set({ start_year: e.target.value })} /></label>
          <label>Published to<input inputMode="numeric" placeholder="Any year" value={value.end_year ?? ''} onChange={(e) => set({ end_year: e.target.value })} /></label>
        </div>
      </section>
      <section className="sheet">
        <h3>Rules</h3>
        <Rules side="include" title="Include if" rows={value.inclusion} onChange={(inclusion) => set({ inclusion })} />
        <Rules side="exclude" title="Exclude if" rows={value.exclusion} onChange={(exclusion) => set({ exclusion })} />
      </section>
    </>
  )
}

function Rules({ title, side, rows, onChange }: { title: string; side: 'include' | 'exclude'; rows: Setup['inclusion']; onChange: (rows: Setup['inclusion']) => void }) {
  return (
    <fieldset>
      <legend>{title}</legend>
      {rows.map((row, i) => (
        <div className="row nowrap" key={i}>
          <i className="bead" data-verdict={side} />
          <input aria-label={`${title}, rule ${i + 1}`} value={row.text} onChange={(e) => onChange(rows.map((r, n) => (n === i ? { ...r, text: e.target.value } : r)))} />
          <button type="button" aria-label={`Remove rule ${i + 1}`} onClick={() => onChange(rows.filter((_, n) => n !== i))}>×</button>
        </div>
      ))}
      <button type="button" className="link same" onClick={() => onChange([...rows, { text: '' }])}>Add a rule</button>
    </fieldset>
  )
}
