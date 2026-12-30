import { useEffect, useState, type ReactNode } from 'react'

/** A choice of a few values as one pill with a sliding thumb, like Murph's AI slider. */
export function Pills<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  const at = options.findIndex(([v]) => v === value)
  return (
    <div className="control">
      <span className="control-label" id={`pills-${label}`}>{label}</span>
      <div className="pills" role="radiogroup" aria-labelledby={`pills-${label}`} style={{ '--n': options.length, '--at': at } as React.CSSProperties}>
        {at >= 0 && <span className="pills-thumb" aria-hidden="true" />}
        {options.map(([v, text]) => (
          <button key={v} type="button" role="radio" aria-checked={v === value} onClick={() => onChange(v)}
            onKeyDown={(e) => {
              const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
              if (!step) return
              e.preventDefault()
              const next = options[(at + step + options.length) % options.length][0]
              onChange(next)
              ;(e.currentTarget.parentElement?.querySelectorAll('button')[(at + step + options.length) % options.length] as HTMLButtonElement | undefined)?.focus()
            }}
          >{text}</button>
        ))}
      </div>
    </div>
  )
}

/** A number with − and + beside it. Typing works too; the value is sent when it is a number in range. */
export function Stepper({ label, value, step, min, max, unit, onChange }: { label: string; value: number | null; step: number; min: number; max: number; unit?: string; onChange: (v: number) => void }) {
  const [text, setText] = useState(value === null ? '' : String(value))
  useEffect(() => setText(value === null ? '' : String(value)), [value])
  const round = (v: number) => Math.round(v / step) * step
  const clamp = (v: number) => Math.min(max, Math.max(min, Number(round(v).toPrecision(10))))
  const send = (raw: string) => {
    const v = Number(raw.replace(',', '.'))
    if (raw.trim() && Number.isFinite(v) && v >= min && v <= max) onChange(v)
    else setText(value === null ? '' : String(value))
  }
  const by = (d: number) => onChange(clamp((value ?? min) + d))
  return (
    <div className="control">
      <label className="control-label" htmlFor={`step-${label}`}>{label}</label>
      <div className="stepper">
        <button type="button" aria-label={`Less ${label.toLowerCase()}`} disabled={value !== null && value <= min} onClick={() => by(-step)}><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true"><path d="M5 12h14" /></svg></button>
        <input id={`step-${label}`} inputMode="decimal" value={text} onChange={(e) => setText(e.target.value)} onBlur={(e) => send(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') send((e.target as HTMLInputElement).value) }} />
        {unit && <span className="stepper-unit">{unit}</span>}
        <button type="button" aria-label={`More ${label.toLowerCase()}`} disabled={value !== null && value >= max} onClick={() => by(step)}><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg></button>
      </div>
    </div>
  )
}

/** Controls side by side, lined up on their bottom edge. */
export const Controls = ({ children }: { children: ReactNode }) => <div className="controls">{children}</div>

/** Pick one item from many: chips, with a search when there are many. */
export function ChipPicker({ label, items, value, none, onChange }: { label: string; items: string[]; value: number | null; none: string; onChange: (i: number | null) => void }) {
  const [find, setFind] = useState('')
  const shown = items.map((name, i) => [name, i] as const).filter(([name]) => !find || name.toLowerCase().includes(find.toLowerCase()))
  return (
    <div className="control chip-picker">
      <span className="control-label">{label}</span>
      {items.length > 12 && <input className="chip-find" type="search" placeholder="Find a study" value={find} onChange={(e) => setFind(e.target.value)} aria-label="Find a study" />}
      <div className="chips" role="radiogroup" aria-label={label}>
        <button type="button" role="radio" aria-checked={value === null} onClick={() => onChange(null)}>{none}</button>
        {shown.map(([name, i]) => <button key={i} type="button" role="radio" aria-checked={value === i} onClick={() => onChange(i)}>{name}</button>)}
      </div>
    </div>
  )
}

export type Tone = 'good' | 'warn' | 'info' | 'muted'

/** One result that has to stand out: what it is, a verdict, the number, and a line on what it means. */
export function Verdict({ title, verdict, tone, value, children }: { title: string; verdict?: string; tone: Tone; value?: ReactNode; children?: ReactNode }) {
  return (
    <div className="verdict-card" data-tone={tone}>
      <div className="vc-head"><span className="vc-title">{title}</span>{verdict && <span className="vc-pill">{verdict}</span>}</div>
      {value !== undefined && <div className="vc-value">{value}</div>}
      {children && <div className="vc-note">{children}</div>}
    </div>
  )
}
