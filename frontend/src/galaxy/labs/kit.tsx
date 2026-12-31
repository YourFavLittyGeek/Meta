/** The parts that every laboratory is made of. A new laboratory needs its sums (in /engine), a body built from these parts, and its texts. */
import { Fragment, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { num } from '../sums'
import { answered } from '../progress'

export type Answer = [text: string, right: boolean, why: string]
/** `miss`: the wrong idea behind most wrong answers, shown after a mistake */
export type Ask = { id: string; q: string; a: Answer[]; miss?: string }
/** One thing to try. The keys of `experiments` are the ids that /labs/index.ts names. */
export type Experiment = { try: string[]; look: string; ask: Ask[] }
export type Formula = [name: string, tex: string, note: string]
export type Lab = { experiments: Record<string, Experiment>; formulas: Formula[]; limits: string[]; Body: (p: { exp: string }) => ReactNode }

/** **Bold**, and (words in brackets) that explain another word */
export const Rich = ({ text }: { text: string }) => <>{text.split(/(\*\*[^*]+\*\*)/).map((s, i) => (s.startsWith('**') ? <b key={i}>{s.slice(2, -2)}</b> : <Fragment key={i}>{s}</Fragment>))}</>

export function Slider({ name, v, set, min, max, step = 1, unit = '', hint, show }: { name: string; v: number; set: (v: number) => void; min: number; max: number; step?: number; unit?: string; hint?: string; show?: (v: number) => string }) {
  const d = step >= 1 ? 0 : step >= 0.1 ? 1 : step >= 0.01 ? 2 : 3, text = show ? show(v) : `${num(v, d)}${unit}`
  return <label className="lab-slider"><span>{name}<b aria-hidden="true">{text}</b></span><input type="range" aria-label={name} min={min} max={max} step={step} value={v} aria-valuetext={text} onChange={(e) => set(+e.target.value)} />{hint && <small>{hint}</small>}</label>
}
export function Pick<T extends string>({ name, v, set, of, hint }: { name: string; v: T; set: (v: T) => void; of: [T, string][]; hint?: string }) {
  const id = useId()
  return <fieldset className="lab-pick"><legend>{name}</legend><div>{of.map(([k, text]) => <label key={k} data-on={k === v || undefined}><input type="radio" name={id} checked={k === v} onChange={() => set(k)} />{text}</label>)}</div>{hint && <small>{hint}</small>}</fieldset>
}
export const Tick = ({ name, v, set }: { name: string; v: boolean; set: (v: boolean) => void }) => <label className="lab-tick"><input type="checkbox" checked={v} onChange={(e) => set(e.target.checked)} />{name}</label>
/** A number that can be typed. While it is not a number, the last good one stays in use. */
export function Field({ name, v, set, min, max, step = 1 }: { name: string; v: number; set: (v: number) => void; min?: number; max?: number; step?: number }) {
  const [text, setText] = useState(String(v)), n = Number(text), bad = text.trim() === '' || !Number.isFinite(n) || (min !== undefined && n < min) || (max !== undefined && n > max)
  useEffect(() => { if (Number(text) !== v || text.trim() === '') setText(String(v)) }, [v]) // eslint-disable-line
  return <input className="lab-field" aria-label={name} title={name} inputMode="decimal" type="number" step={step} min={min} max={max} value={text} aria-invalid={bad || undefined} onBlur={() => bad && setText(String(v))} onChange={(e) => { const t = e.target.value, q = Number(t); setText(t); if (t.trim() !== '' && Number.isFinite(q) && (min === undefined || q >= min) && (max === undefined || q <= max)) set(q) }} />
}
export const Row = ({ children }: { children: ReactNode }) => <div className="lab-row">{children}</div>
export const Controls = ({ children }: { children: ReactNode }) => <div className="lab-controls">{children}</div>
export const Presets = ({ of, start }: { of: [string, () => void][]; start?: () => void }) => <div className="lab-presets">{of.length > 0 && <span>Examples:</span>}{of.map(([n, f]) => <button key={n} type="button" onClick={f}>{n}</button>)}{start && <button type="button" className="lab-reset" onClick={start}>Start again</button>}</div>
export const Act = ({ children, on, lead }: { children: ReactNode; on: () => void; lead?: boolean }) => <button type="button" className={lead ? 'lab-act lead' : 'lab-act'} onClick={on}>{children}</button>

export type Tile = [name: string, value: string, more?: string]
export const Tiles = ({ of }: { of: Tile[] }) => <dl className="lab-tiles">{of.map(([n, v, m]) => <div key={n}><dt>{n}</dt><dd>{v}{m && <small>{m}</small>}</dd></div>)}</dl>
/** What the picture says right now, in words. Read aloud when it changes. */
export const Says = ({ children }: { children: ReactNode }) => <p className="lab-says" role="status">{children}</p>
export const Key = ({ of }: { of: [cls: string, text: string][] }) => <ul className="lab-key">{of.map(([c, t]) => <li key={t}><svg viewBox="0 0 26 14" aria-hidden="true"><path className={c} d="M2 11V3H24V11Z" /></svg>{t}</li>)}</ul>

export function useWidth(): [React.RefObject<HTMLDivElement | null>, number] {
  const box = useRef<HTMLDivElement>(null), [w, setW] = useState(0)
  useEffect(() => { const el = box.current!, o = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width))); o.observe(el); return () => o.disconnect() }, [])
  return [box, w]
}
export function steps(a: number, b: number, n = 6): number[] {
  const raw = (b - a) / n, p = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].find((q) => q * p >= raw)! * p, out: number[] = []
  for (let v = Math.ceil(a / s - 1e-9) * s; v <= b + s * 1e-6; v += s) out.push(+v.toPrecision(12))
  return out
}
const short = (v: number) => String(+v.toFixed(3)).replace('-', '−')
export type Draw = { X: (v: number) => number; Y: (v: number) => number; w: number; top: number; bottom: number; left: number; right: number; line: (p: [number, number][]) => string; fill: (p: [number, number][], base?: number) => string }
/** Draws in real pixels, so the words stay readable on a phone. `label` says in one sentence what can be seen. */
export function Chart({ x, y, h = 300, xn, yn, xt, yt, fx = short, fy = short, label, children, onMove }: { x: [number, number]; y: [number, number]; h?: number; xn: string; yn?: string; xt?: number[]; yt?: number[]; fx?: (v: number) => string; fy?: (v: number) => string; label: string; children: (d: Draw) => ReactNode; onMove?: (x: number, y: number) => void }) {
  const [box, w] = useWidth(), id = useId().replace(/:/g, ''), left = yn ? 52 : 14, right = w - 14, top = yn ? 26 : 12, bottom = h - 44, held = useRef(false)
  const X = (v: number) => left + ((v - x[0]) / (x[1] - x[0])) * (right - left), Y = (v: number) => bottom - ((v - y[0]) / (y[1] - y[0])) * (bottom - top)
  const line = (p: [number, number][]) => p.map(([a, b], i) => `${i ? 'L' : 'M'}${X(a).toFixed(1)} ${Y(b).toFixed(1)}`).join(''), fill = (p: [number, number][], base = y[0]) => (p.length ? `${line(p)}L${X(p[p.length - 1][0]).toFixed(1)} ${Y(base)}L${X(p[0][0]).toFixed(1)} ${Y(base)}Z` : '')
  const move = (e: React.PointerEvent) => { const r = e.currentTarget.getBoundingClientRect(); onMove!(x[0] + ((e.clientX - r.left - left) / (right - left)) * (x[1] - x[0]), y[0] + ((bottom - (e.clientY - r.top)) / (bottom - top)) * (y[1] - y[0])) }
  const xs = xt ?? steps(x[0], x[1], Math.max(3, Math.floor((right - left) / 80))), ys = yn ? yt ?? steps(y[0], y[1], 5) : []
  return (
    <div className="lab-chart" ref={box} style={{ minHeight: h }}>
      {w > 0 && <svg width={w} height={h} role="img" aria-label={label} data-drag={onMove ? '' : undefined} {...(onMove && { onPointerDown: (e) => { held.current = true; e.currentTarget.setPointerCapture(e.pointerId); move(e) }, onPointerMove: (e) => held.current && move(e), onPointerUp: () => { held.current = false }, onPointerCancel: () => { held.current = false } })}>
        <defs><clipPath id={id}><rect x={left} y={top - 6} width={Math.max(0, right - left)} height={bottom - top + 7} /></clipPath></defs>
        <g className="lab-grid">{ys.map((v) => <path key={v} d={`M${left} ${Y(v)}H${right}`} />)}</g>
        <g clipPath={`url(#${id})`}>{children({ X, Y, w, top, bottom, left, right, line, fill })}</g>
        <g className="lab-axis"><path d={`M${left} ${bottom}H${right}`} />{xs.map((v) => <text key={v} x={X(v)} y={bottom + 18} textAnchor={X(v) > right - 12 ? 'end' : X(v) < left + 8 ? 'start' : 'middle'}>{fx(v)}</text>)}{ys.map((v) => <text key={v} x={left - 7} y={Y(v) + 4} textAnchor="end">{fy(v)}</text>)}
          <text className="lab-name" x={(left + right) / 2} y={h - 6} textAnchor="middle" style={{ fontSize: Math.min(15, (w - 12) / (xn.length * 0.5)) }}>{xn}</text>{yn && <text className="lab-name" x={4} y={14}>{yn}</text>}</g>
      </svg>}
    </div>
  )
}
export const span = (a: number, b: number, n = 160) => Array.from({ length: n + 1 }, (_, i) => a + ((b - a) * i) / n)
/** Counts how many values fall into each of n equal bars */
export function bars(v: number[], a: number, b: number, n: number) { const c = Array(n).fill(0) as number[]; v.forEach((q) => { const i = Math.floor(((q - a) / (b - a)) * n); if (i >= 0 && i < n) c[i]++ }); return c.map((k, i) => ({ from: a + ((b - a) * i) / n, to: a + ((b - a) * (i + 1)) / n, k })) }

/** The answers in an order that is not the order in the file, but the same each time */
const mixed = (ask: Ask) => { const n = [...ask.q].reduce((s, c) => (s * 31 + c.charCodeAt(0)) >>> 0, 7); return ask.a.map((a, i) => [a, ((i + 1) * (n % 97 + 13)) % 101] as const).sort((p, q) => p[1] - q[1]).map(([a]) => a) }
/** One question. A wrong answer is explained, and you try again. Only the first try counts as understood. */
export function Question({ ask, id, onRight, plain }: { ask: Ask; id: string; onRight?: () => void; plain?: boolean }) {
  const [tried, setTried] = useState<string[]>([]), list = mixed(ask), right = tried.some((t) => ask.a.find((a) => a[0] === t)![1])
  const tap = (a: Answer) => { if (!tried.length) answered(id, a[1]); setTried([...tried, a[0]]); if (a[1]) onRight?.() }
  return (
    <div className="lab-ask" data-right={right || undefined}>
      <p className="lab-q"><Rich text={ask.q} /></p>
      <div role="group" aria-label="Answers">{list.map((a) => { const on = tried.includes(a[0]); return <Fragment key={a[0]}><button type="button" disabled={right || on} data-ok={on ? (a[1] ? 'yes' : 'no') : undefined} onClick={() => tap(a)}>{on && <b aria-hidden="true">{a[1] ? '✓' : '✗'}</b>}<span><Rich text={a[0]} /></span></button>{on && <p className="lab-why" role="status"><b>{a[1] ? 'Right. ' : 'Not quite. '}</b><Rich text={a[2]} /></p>}</Fragment> })}</div>
      {ask.miss && tried.length > 1 && right && <p className="lab-miss"><b>The trap: </b><Rich text={ask.miss} /></p>}
      {right && !plain && tried.length > 1 && <p className="lab-later">You’ll meet this question again in your review.</p>}
    </div>
  )
}
export const pct = (v: number, d = 0) => (Number.isFinite(v) ? `${num(v * 100, d)}%` : 'not possible')
export const range = (a: number, b: number, d = 2) => `${num(a, d)} to ${num(b, d)}`
