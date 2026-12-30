import { useState } from 'react'
import { message, type Field } from './api'
import type { Draft } from './Fields'

/** A place on a page of the PDF, in points (1/72 inch), so zooming changes nothing */
export interface Spot { page: number; x: number; y: number }
export interface Mark extends Spot { tone: 'axis' | 'first' | 'second'; label: string }

type Kind = 'bars' | 'box' | 'curves'
export interface Reading {
  kind: Kind
  /** The step the next click belongs to */
  at: string | null
  spots: Record<string, Spot>
  curves: [Spot[], Spot[]]
  numbers: Record<string, string>
  log: boolean
  bar: string
  whiskers: boolean
  rises: boolean
}
export interface FigureAnswer { values: [string, string][]; method: string; step?: string; events?: [number, number]; warning: string; quote: string; scan: boolean }
export type ReadFigure = (field: Field, body: object, save: boolean) => Promise<FigureAnswer | null>

const AXIS_Y: [string, string][] = [['y0', 'A low mark on the value axis'], ['y1', 'A high mark on the value axis']]
const AXIS_X: [string, string][] = [['x0', 'An early mark on the time axis'], ['x1', 'A late mark on the time axis']]
const BOX: [string, string][] = [['min', 'End of the lower whisker'], ['q1', 'Lower edge of the box'], ['median', 'Line in the box'], ['q3', 'Upper edge of the box'], ['max', 'End of the upper whisker']]
const CURVES = [['curve0', 'Treatment curve'], ['curve1', 'Control curve']]

export const start = (kind: Kind): Reading => ({ kind, at: 'y0', spots: {}, curves: [[], []], numbers: kind === 'curves' ? { y0: '0', y1: '100', x0: '0' } : {}, log: false, bar: '', whiskers: false, rises: false })

const marksOf = (r: Reading): [string, string][] => (r.kind === 'bars' ? [['mean', 'The mean: top of the bar, or the point'], ['end', 'One end of its error bar']] : r.kind === 'box' ? BOX.filter(([id]) => r.whiskers || !['min', 'max'].includes(id)) : [])
const stepsOf = (r: Reading) => (r.kind === 'curves' ? [...AXIS_Y, ...AXIS_X, ...CURVES] : [...AXIS_Y, ...marksOf(r)]).map(([id]) => id)
const curveOf = (id: string | null) => (id === 'curve0' ? 0 : id === 'curve1' ? 1 : null)
export const pageOf = (r: Reading) => Object.values(r.spots)[0]?.page ?? r.curves[0][0]?.page ?? r.curves[1][0]?.page ?? null

/** What a click does. A figure is on one page, so a click on another one changes nothing. */
export function click(r: Reading, spot: Spot): Reading {
  const page = pageOf(r)
  if (!r.at || (page !== null && page !== spot.page)) return r
  const n = curveOf(r.at)
  if (n !== null) {
    const curves = [...r.curves] as Reading['curves']
    curves[n] = [...curves[n], spot].sort((a, b) => a.x - b.x)
    return { ...r, curves }
  }
  const spots = { ...r.spots, [r.at]: spot }
  const steps = stepsOf(r)
  const next = [...steps.slice(steps.indexOf(r.at) + 1), ...steps].find((s) => !spots[s] && (curveOf(s) === null || !r.curves[curveOf(s)!].length))
  return { ...r, spots, at: next ?? null }
}

/** Moves the last place that was clicked, for the arrow keys */
export function nudge(r: Reading, last: Spot | null, dx: number, dy: number): { reading: Reading; last: Spot | null } {
  if (!last) return { reading: r, last }
  const moved = { ...last, x: last.x + dx, y: last.y + dy }
  const swap = (s: Spot) => (s === last ? moved : s)
  return { reading: { ...r, spots: Object.fromEntries(Object.entries(r.spots).map(([k, s]) => [k, swap(s)])), curves: r.curves.map((c) => c.map(swap)) as Reading['curves'] }, last: moved }
}

export const marksIn = (r: Reading): Mark[] => [
  ...Object.entries(r.spots).map(([id, s]) => ({ ...s, tone: /^[xy]\d$/.test(id) ? 'axis' as const : 'first' as const, label: r.numbers[id] ?? '' })),
  ...r.curves[0].map((s) => ({ ...s, tone: 'first' as const, label: '' })), ...r.curves[1].map((s) => ({ ...s, tone: 'second' as const, label: '' })),
]

const list = (text: string | undefined) => (text ?? '').split(/[\s;]+/).filter(Boolean)

/** For a paper that shows a result only as a picture. The person clicks, Murph measures. */
export function Figure({ field, n, draft, reading, canVerify, readFromScan, onReading, onRead }: {
  field: Field; n: string; draft: Draft; reading: Reading | null; canVerify: boolean; readFromScan: boolean; onReading: (r: Reading | null) => void; onRead: ReadFigure
}) {
  const [answer, setAnswer] = useState<{ of: Reading; people: string; said: FigureAnswer } | null>(null)
  const [people, setPeople] = useState(n)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (!field.figure) return null
  const curves = field.figure === 'curves'
  const r = reading && (reading.kind === 'curves') === curves ? reading : null
  if (!r) return <button type="button" className="link" onClick={() => onReading(start(curves ? 'curves' : 'bars'))}>{curves ? 'Read it from the survival curves' : 'Read it from a figure'}</button>
  const set = (change: Partial<Reading>) => onReading({ ...r, ...change })
  const number = (id: string, value: string) => set({ numbers: { ...r.numbers, [id]: value } })
  const said = answer?.of === r && answer.people === people ? answer.said : null
  const steps = stepsOf(r)
  const missing = steps.some((id) => (curveOf(id) === null ? !r.spots[id] || (/^[xy]/.test(id) && !r.numbers[id]?.trim()) : r.curves[curveOf(id)!].length < 3)) || (r.kind === 'bars' && !r.bar) || (!curves && !people.trim()) || (curves && !(list(r.numbers.n0)[0] && list(r.numbers.n1)[0]))
  const send = async (save: boolean) => {
    setBusy(true)
    setError('')
    const axis = (a: 'x' | 'y') => [r.spots[`${a}0`][a], r.numbers[`${a}0`], r.spots[`${a}1`][a], r.numbers[`${a}1`]]
    const times = list(r.numbers.times)
    const body = {
      kind: r.kind, page: pageOf(r), y: axis('y'), quote: draft.page === pageOf(r) ? draft.quote : '', read_from_scan: readFromScan,
      ...(curves
        ? { x: axis('x'), rises: r.rises, arms: [0, 1].map((i) => ({ points: r.curves[i].map((s) => [s.x, s.y]), events: r.numbers[`e${i}`] ?? '', risk: list(r.numbers[`n${i}`]).map((v, k) => [times[k] ?? (k ? '' : '0'), v]) })) }
        : { n: people, log: r.log, bar: r.bar, whiskers: r.whiskers, marks: marksOf(r).map(([id]) => r.spots[id].y) }),
    }
    try {
      const found = await onRead(field, body, save)
      if (found) setAnswer({ of: r, people, said: found })
    } catch (e) {
      setError(message(e))
    }
    setBusy(false)
  }
  const row = ([id, name]: string[]) => {
    const c = curveOf(id)
    const have = c === null ? !!r.spots[id] : r.curves[c].length
    return (
      <li key={id} data-now={r.at === id || undefined}>
        <button type="button" aria-pressed={r.at === id} onClick={() => set({ at: r.at === id ? null : id })}><i className="bead" data-state={have ? 'verified' : undefined} />{name}{c !== null && have ? ` · ${have} points` : ''}</button>
        {/^[xy]/.test(id) && <input inputMode="decimal" autoComplete="off" aria-label={`Number at: ${name}`} placeholder="Number" value={r.numbers[id] ?? ''} onChange={(e) => number(id, e.target.value)} />}
        {c !== null && !!have && <button type="button" className="link" onClick={() => set({ curves: r.curves.map((x, i) => (i === c ? [] : x)) as Reading['curves'], at: id })}>Clear</button>}
      </li>
    )
  }
  return (
    <div className="read-figure">
      <div className="row"><strong className="grow">{curves ? 'Read the survival curves' : 'Read a figure'}</strong><button type="button" className="link" onClick={() => onReading(null)}>Close</button></div>
      {!curves && (
        <div className="row">
          <select aria-label="What the figure shows" value={r.kind} onChange={(e) => set({ ...start(e.target.value as Kind), spots: Object.fromEntries(Object.entries(r.spots).filter(([k]) => /^y\d$/.test(k))), numbers: r.numbers, log: r.log, at: r.spots.y1 ? (e.target.value === 'box' ? 'q1' : 'mean') : r.at })}>
            <option value="bars">Bars or points with error bars</option><option value="box">A box plot</option>
          </select>
          {r.kind === 'bars' && <select aria-label="What the error bars show" value={r.bar} onChange={(e) => set({ bar: e.target.value })}><option value="" disabled>Error bars show…</option><option value="sd">SD</option><option value="se">SE</option><option value="ci">95% CI</option></select>}
        </div>
      )}
      <p className="muted" role="status">{r.at ? `Click it in the PDF: ${[...AXIS_Y, ...AXIS_X, ...BOX, ...CURVES, ...marksOf(r)].find(([id]) => id === r.at)?.[1].toLowerCase()}.${curveOf(r.at) !== null ? ' Go along the curve and click both corners of every drop: the top, then the bottom.' : ' Zoom in first for an exact click.'}` : 'Choose a line to click it again.'} The arrow keys move the last click.</p>
      <ul className="plain">{(curves ? [...AXIS_Y, ...AXIS_X, ...CURVES] : [...AXIS_Y, ...marksOf(r)]).map(row)}</ul>
      {curves ? (
        <>
          <label className="confirm"><input type="checkbox" checked={r.rises} onChange={(e) => set({ rises: e.target.checked })} />The curves rise: they show people with the event</label>
          <div className="numbers">
            <label>Times under the figure<input placeholder="0 6 12 18" value={r.numbers.times ?? ''} onChange={(e) => number('times', e.target.value)} /></label>
            <label>At risk, treatment<input placeholder="120 98 71 40" value={r.numbers.n0 ?? ''} onChange={(e) => number('n0', e.target.value)} /></label>
            <label>At risk, control<input placeholder="118 90 60 33" value={r.numbers.n1 ?? ''} onChange={(e) => number('n1', e.target.value)} /></label>
            <label>Events, treatment<input inputMode="numeric" placeholder="If given" value={r.numbers.e0 ?? ''} onChange={(e) => number('e0', e.target.value)} /></label>
            <label>Events, control<input inputMode="numeric" placeholder="If given" value={r.numbers.e1 ?? ''} onChange={(e) => number('e1', e.target.value)} /></label>
          </div>
        </>
      ) : (
        <>
          <label className="confirm"><input type="checkbox" checked={r.log} onChange={(e) => set({ log: e.target.checked })} />Logarithmic axis</label>
          {r.kind === 'box' && <label className="confirm"><input type="checkbox" checked={r.whiskers} onChange={(e) => set({ whiskers: e.target.checked })} />The whiskers end at the lowest and highest value</label>}
          <label>People in this group (N)<input inputMode="numeric" autoComplete="off" value={people} onChange={(e) => setPeople(e.target.value)} /></label>
        </>
      )}
      {!said && <div><button type="button" disabled={busy || missing} onClick={() => void send(false)}>Measure</button></div>}
      {said && (
        <>
          <p>{said.values.map(([name, value]) => <span key={name}>{name} <b>{value}</b> </span>)}<span className="muted">({said.method})</span></p>
          {said.step && <p className="muted">One point on the page is {said.step} on the axis, so do not expect more digits than that.</p>}
          {said.events && <p className="muted">Events that the curves give: {said.events[0]} with treatment and {said.events[1]} in the control group. Compare them with the paper.</p>}
          {said.warning && <p className="warn">{said.warning}</p>}
          {said.quote ? <p className="muted">Saved with: “{said.quote}”</p> : <p className="warn">Select the caption of the figure in the PDF and use it as the quote.</p>}
          {said.scan && !readFromScan && <p className="muted">This page is a scan. Set its number under Page above and confirm that you read it there.</p>}
          <div><button type="button" className="primary" disabled={busy || !canVerify || !(said.quote || draft.quote)} onClick={() => void send(true)}>Save {curves ? 'the hazard ratio and its interval' : 'mean and SD'}</button></div>
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
