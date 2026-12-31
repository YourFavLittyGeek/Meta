import { createContext, useContext, useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import type { Board } from './read'
import { area, egger, line, mean, pool, pZ, quantile, sd, showP } from './sums'

/** What the talk points at: these parts shine, the rest goes dark */
const Light = createContext('')
const useK = () => {
  const light = useContext(Light).split(' ').filter(Boolean)
  return (keys: string) => (!light.length ? 'k' : keys.split(' ').some((x) => light.includes(x)) ? 'k on' : 'k off')
}
type P = { b: Board; done: () => void }
const num = (v: number, d = 1) => (Math.abs(v) < 0.5 * 10 ** -d ? 0 : v).toFixed(d).replace('-', '−')
const press = (f: () => void) => ({ role: 'button', tabIndex: 0, onClick: f, onKeyDown: (e: KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); f() } } })

function Slide({ name, min, max, step, v, unit = '', set }: { name: string; min: number; max: number; step: number; v: number; unit?: string; set: (v: number) => void }) {
  const d = step >= 1 ? 0 : step >= 0.1 ? 1 : 2
  return <label className="slide"><span>{name}<b>{num(v, d)}{unit}</b></span><input type="range" min={min} max={max} step={step} value={v} onChange={(e) => set(+e.target.value)} /></label>
}
const Say = ({ k = '', children }: { k?: string; children: ReactNode }) => { const K = useK(); return <p className={`read-out ${K(k)}`} role="status">{children}</p> }

/** Dragging inside a drawing: gives the place in the drawing's own units */
function useDrag(move: (id: number, x: number, y: number) => void) {
  const held = useRef<number | null>(null), svg = useRef<SVGSVGElement>(null)
  const at = (e: PointerEvent) => new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.current!.getScreenCTM()!.inverse())
  return {
    grab: (id: number) => ({ onPointerDown: (e: PointerEvent) => { held.current = id; svg.current!.setPointerCapture(e.pointerId) } }),
    field: { ref: svg, onPointerMove: (e: PointerEvent) => { if (held.current !== null) { const q = at(e); move(held.current, q.x, q.y) } }, onPointerUp: () => { held.current = null }, onPointerCancel: () => { held.current = null } },
    at,
  }
}
const Axis = ({ x, y, ticks }: { x: (v: number) => number; y: number; ticks: [number, string][] }) => <g className="axis"><path d={`M40 ${y}H860`} />{ticks.map(([v, t]) => { const end = x(v) + t.length * 6 > 890; return <g key={v + t}><path d={`M${x(v)} ${y - 6}v12`} /><text x={end ? 892 : x(v)} y={y + 34} textAnchor={end ? 'end' : 'middle'}>{t}</text></g> })}</g>
/** Ticks are written as plain numbers or as [place, words] */
const named = (ticks: (number | [number, string])[]): [number, string][] => ticks.map((t) => (typeof t === 'number' ? [t, num(t, Number.isInteger(t) ? 0 : Number.isInteger(+(t * 10).toFixed(6)) ? 1 : 2)] : t))
const marks = (min: number, max: number, unit = '', n = 5): [number, string][] => Array.from({ length: n }, (_, i) => { const v = min + ((max - min) * i) / (n - 1); return [v, num(v, Number.isInteger(+v.toFixed(6)) ? 0 : 1) + (i === n - 1 ? unit : '')] })

/** Faces that give stars. Quiet ones speak when tapped, others can be made angry. */
function Faces({ b, done }: P) {
  const K = useK(), groups = b.groups as { name: string; v: number[]; quiet?: number[] }[]
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const [hit, setHit] = useState<Record<number, number>>({})
  const tap = (g: number, i: number) => {
    if (b.tap === 'angry') {
      const next = { ...hit, [g]: i }
      setHit(next)
      if (Object.keys(next).length === groups.length) done()
    } else {
      const next = { ...open, [`${g}-${i}`]: true }
      setOpen(next)
      if (groups.every((q, h) => (q.quiet ?? []).every((n) => next[`${h}-${n}`]))) done()
    }
  }
  return <div className="b-cols">{groups.map((g, j) => {
    const quiet = (i: number) => g.quiet?.includes(i) && !open[`${j}-${i}`], v = g.v.map((s, i) => (hit[j] === i ? 1 : s)), known = v.filter((_, i) => !quiet(i))
    return (
      <section key={g.name} className={K(`g${j}`)}>
        <h3>{g.name}</h3>
        <div className="faces" data-many={v.length > 12 || undefined}>{v.map((s, i) => (
          <button key={i} type="button" className={K(`g${j} ${g.quiet?.includes(i) ? 'quiet' : 'loud'}`)} disabled={!b.tap || (b.tap === 'ask' && !quiet(i))} data-face={quiet(i) ? '?' : s} aria-label={quiet(i) ? 'said nothing' : `${s} stars`} onClick={() => tap(j, i)}>
            <svg viewBox="-10 -10 20 20" aria-hidden="true"><circle r="10" />{quiet(i) ? <text y="4" textAnchor="middle">?</text> : <><circle className="eye" cx="-3.4" cy="-2" r="1.1" /><circle className="eye" cx="3.4" cy="-2" r="1.1" /><path d={`M-4.200 3.500Q0 ${3.5 + (s - 3) * 2.4} 4.200 3.500`} /></>}</svg>
            {v.length <= 12 && <small>{quiet(i) ? 'quiet' : `${s} star${s > 1 ? 's' : ''}`}</small>}
          </button>
        ))}</div>
        <p className={`big ${K(`g${j} avg`)}`}>{num(mean(known))} stars<small>{known.length < v.length ? `from ${known.length} of ${v.length} people` : `from ${v.length} people`}</small></p>
      </section>
    )
  })}</div>
}

/** Cards that turn over when tapped */
function Cards({ b, done }: P) {
  const K = useK(), cards = b.cards as [string, string, string?][]
  const [open, setOpen] = useState<number[]>(b.open ?? [])
  return <div className="g-cards" data-n={cards.length}>{cards.map(([front, back, mood], i) => {
    const on = open.includes(i)
    return <button key={i} type="button" className={`g-card ${K(`c${i} ${on ? 'open' : 'closed'}`)}`} data-open={on || undefined} data-mood={on ? mood : undefined} aria-expanded={on} onClick={() => { const next = on ? open : [...open, i]; setOpen(next); if (next.length === cards.length) done() }}><b>{front}</b>{on ? <span>{back}</span> : <i>tap</i>}</button>
  })}</div>
}

/** One thing at a time, put into the right box */
function Sort({ b, done }: P) {
  const K = useK(), bins = b.bins as string[], items = b.items as [string, number, string?][]
  const [at, setAt] = useState(0), [no, setNo] = useState(-1), [why, setWhy] = useState('')
  useEffect(() => { if (at === items.length) done() }, [at])
  const now = items[at]
  return (
    <div className="sort">
      <div className="g-now" role="status">{now ? <><small>{at + 1} of {items.length}: where does it go?</small><b>{now[0]}</b></> : <b>All in place!</b>}<p>{no >= 0 ? 'Not there. Try another box.' : why}</p></div>
      <div className="bins">{bins.map((name, i) => (
        <button key={name} type="button" className={K(`b${i}`)} disabled={!now} data-no={no === i || undefined} onClick={() => { if (now[1] === i) { setAt(at + 1); setNo(-1); setWhy(now[2] ?? 'Right!') } else setNo(i) }}>
          <b>{name}</b>{items.slice(0, at).filter((q) => q[1] === i).map((q) => <span key={q[0]}>{q[0]}</span>)}
        </button>
      ))}</div>
    </div>
  )
}

/** Steps that open one after the other */
function Flow({ b, done }: P) {
  const K = useK(), steps = b.steps as [string, string][]
  const [open, setOpen] = useState(b.open ? steps.length : 1)
  return <ol className="flow">{steps.map(([name, text], i) => <li key={name} className={K(`s${i}`)} data-open={i < open || undefined}><button type="button" disabled={i > open} onClick={() => { if (i !== open) return; setOpen(open + 1); if (open + 1 === steps.length) done() }}><b>{name}</b>{i < open ? <span>{text}</span> : i === open ? <i>tap to go on</i> : null}</button></li>)}</ol>
}

/** Groups of people. Tapping one changes what happened to them, and the numbers follow. */
function People({ b, done }: P) {
  const K = useK(), [n, setN] = useState((b.groups as any[]).map((g) => g.on as number)), G = b.groups as { name: string; n: number }[]
  const share = G.map((g, i) => n[i] / g.n), show = (b.show ?? ['share']) as string[], [A, B] = [n[0], n[1]], a0 = G[0].n - A, b0 = G[1] ? G[1].n - B : 0
  const out: [string, string, string][] = []
  if (show.includes('rr')) out.push(['rr', 'Risk ratio', B ? num(share[0] / share[1], 2) : 'not possible: nobody in the second group'])
  if (show.includes('or')) out.push(['or', 'Odds ratio', a0 && B ? num((A * b0) / (a0 * B), 2) : 'not possible with a zero'])
  if (show.includes('rd')) out.push(['rd', 'Risk difference', `${num((share[0] - share[1]) * 100, 0)} in 100`])
  if (show.includes('nnt')) out.push(['nnt', 'Number needed to treat', share[0] === share[1] ? 'no difference' : `${Math.ceil(Math.abs(1 / (share[0] - share[1])) - 1e-9)}`])
  if (show.includes('p')) { const q = (A + B) / (G[0].n + G[1].n), se = Math.sqrt(q * (1 - q) * (1 / G[0].n + 1 / G[1].n)); out.push(['p', 'Chi² test', se ? showP(pZ((share[0] - share[1]) / se)) : 'nothing to test']) }
  return (
    <div className="people">
      <div className="b-cols">{G.map((g, j) => (
        <section key={g.name} className={K(`g${j}`)}>
          <h3>{g.name}</h3>
          <div className="crowd" data-many={g.n > 24 || undefined}>{Array.from({ length: g.n }, (_, i) => <button key={i} type="button" tabIndex={i === 0 || i === n[j] - 1 || i === n[j] ? 0 : -1} className={K(`g${j} ${i < n[j] ? 'yes' : 'no'}`)} data-on={i < n[j] || undefined} disabled={b.still} aria-label={i < n[j] ? b.on : b.off} onClick={() => { setN(n.map((v, h) => (h === j ? (i < v ? v - 1 : v + 1) : v))); done() }} />)}</div>
          <p className={`big ${K(`g${j} share`)}`}>{n[j]} of {g.n}{show.includes('odds') ? <small>odds: {n[j]} to {g.n - n[j]}{n[j] < g.n ? ` = ${num(n[j] / (g.n - n[j]), 2)}` : ''}</small> : <small>{num(share[j] * 100, g.n > 100 ? 1 : 0)}%</small>}</p>
        </section>
      ))}</div>
      <p className="key"><i data-on="" />{b.on}<i />{b.off}</p>
      {out.length > 0 && <div className="outs">{out.map(([k, name, v]) => <div key={k} className={K(k)}><small>{name}</small><b>{v}</b></div>)}</div>}
    </div>
  )
}

/** A table. Hidden cells open when tapped. "g:", "y:" and "r:" give a traffic light. */
function Table({ b, done }: P) {
  const K = useK(), rows = b.rows as string[][], hide = (b.hide ?? []) as [number, number][]
  const [open, setOpen] = useState<string[]>([])
  const LAMP: Record<string, [string, string]> = { g: ['+', 'low'], y: ['?', 'some concerns'], r: ['−', 'high'] }
  const cell = (v: string) => { const m = v.match(/^([gyr]):(.*)$/); return m ? <span className="lamp" data-c={m[1]}><i aria-hidden="true">{LAMP[m[1]][0]}</i>{m[2] || <em>{LAMP[m[1]][1]}</em>}</span> : v }
  return <div className="b-table"><table>{b.head && <thead><tr>{(b.head as string[]).map((h, i) => <th key={i} className={K(`h c${i}`)}>{h}</th>)}</tr></thead>}<tbody>{rows.map((r, i) => <tr key={i}>{r.map((v, j) => {
    const id = `${i}-${j}`, shut = hide.some(([y, x]) => y === i && x === j) && !open.includes(id)
    return <td key={j} className={K(`r${i} c${j} r${i}c${j}`)}>{shut ? <button type="button" onClick={() => { const next = [...open, id]; setOpen(next); if (next.length === hide.length) done() }}>?</button> : cell(v)}</td>
  })}</tr>)}</tbody></table></div>
}

/** Numbers as dots on a line, with the mean, median, SD, range or IQR. The dots can be moved. */
function Dots({ b, done }: P) {
  const K = useK(), [rows, setRows] = useState((b.rows ?? [{ name: '', v: b.v }]).map((r: any) => ({ name: r.name as string, v: [...r.v] as number[] })) as { name: string; v: number[] }[])
  const show = (b.show ?? []) as string[], x = (v: number) => 60 + ((v - b.min) / (b.max - b.min)) * 780, gap = 440 / rows.length, unit = b.unit ? ` ${b.unit}` : '', d = b.d ?? 1
  const drag = useDrag((id, px) => { const j = Math.floor(id / 100), i = id % 100, v = Math.max(b.min, Math.min(b.max, b.min + ((px - 60) / 780) * (b.max - b.min))); setRows((old) => old.map((r, h) => (h === j ? { ...r, v: r.v.map((q, n) => (n === i ? v : q)) } : r))); done() })
  return (
    <svg viewBox="0 0 900 620" {...(b.drag ? drag.field : {})} data-drag={b.drag || undefined}>
      <Axis x={x} y={540} ticks={marks(b.min, b.max, unit)} />
      {rows.map((r, j) => {
        const base = 90 + gap * (j + 1) - 70, m = mean(r.v), q = [quantile(r.v, 0.25), quantile(r.v, 0.5), quantile(r.v, 0.75)], s = sd(r.v), low = Math.min(...r.v), high = Math.max(...r.v), stack: Record<string, number> = {}, top = base - Math.min(120, gap - 60)
        const said = [show.includes('mean') && `mean ${num(m, d)}`, show.includes('median') && `median ${num(q[1], d)}`, show.includes('sd') && `SD ${num(s, d)}`, show.includes('range') && `range ${num(low, d)} to ${num(high, d)}`, show.includes('iqr') && `IQR ${num(q[0], d)} to ${num(q[2], d)}`].filter(Boolean).join(',  ')
        return (
          <g key={j} className={K(`g${j} dots mean median sd range iqr box ${r.v.map((_, i) => `d${i}`).join(' ')}`)}>
            <text x={60} y={top - 22} className="strong">{r.name}{r.name && said ? ':  ' : ''}{said}</text>
            {show.includes('sd') && <rect className={`band ${K('sd')}`} x={x(m - s)} y={top} width={x(m + s) - x(m - s)} height={base - top + 20} rx="8" />}
            {show.includes('range') && <path className={`span ${K('range')}`} d={`M${x(low)} ${base + 26}H${x(high)}M${x(low)} ${base + 16}v20M${x(high)} ${base + 16}v20`} />}
            {show.includes('iqr') && <rect className={`g-box ${K('iqr box')}`} x={x(q[0])} y={base + 8} width={Math.max(2, x(q[2]) - x(q[0]))} height="36" rx="4" />}
            {show.includes('whiskers') && <path className={`span ${K('box')}`} d={`M${x(low)} ${base + 26}H${x(q[0])}M${x(q[2])} ${base + 26}H${x(high)}`} />}
            {show.includes('mean') && <path className={`mean ${K('mean')}`} d={`M${x(m)} ${top}V${base + 20}`} />}
            {show.includes('median') && <path className={`median ${K('median')}`} d={`M${x(q[1])} ${top}V${base + 44}`} />}
            {r.v.map((v, i) => { const at = Math.round(x(v) / 20), up = b.drag ? 0 : (stack[at] = (stack[at] ?? 0) + 1) - 1; return <circle key={i} className={`g-dot ${K(`dots g${j} d${i}`)}`} cx={x(v)} cy={base - 12 - up * 24} r="12" {...(b.drag ? drag.grab(j * 100 + i) : {})} /> })}
          </g>
        )
      })}
    </svg>
  )
}

/** Bars from numbers in groups of equal width */
function Histogram({ b, done }: P) {
  const K = useK(), v = b.v as number[], [w, setW] = useState(b.width as number), n = Math.ceil((b.max - b.min) / w), h = Array.from({ length: n }, (_, i) => v.filter((q) => q >= b.min + i * w && q < b.min + (i + 1) * w).length), top = Math.max(...h), x = (q: number) => 60 + ((q - b.min) / (b.max - b.min)) * 780
  return <><svg viewBox="0 0 900 560"><Axis x={x} y={480} ticks={marks(b.min, b.max, b.unit ? ` ${b.unit}` : '')} />{h.map((c, i) => { const e = Math.min(b.max, b.min + (i + 1) * w), tall = (c / top) * 380; return <g key={i} className={K(`bars b${i}${c === top ? ' top' : ''}`)}><rect className="g-bar" x={x(b.min + i * w) + 2} y={478 - tall} width={x(e) - x(b.min + i * w) - 4} height={tall} rx="5" />{c > 0 && <text x={(x(b.min + i * w) + x(e)) / 2} y={468 - tall} textAnchor="middle">{c}</text>}</g> })}</svg>{b.slide && <Slide name="Width of one bar" min={b.slide[0]} max={b.slide[1]} step={b.slide[2]} v={w} set={(q) => { setW(q); done() }} />}</>
}

const bell = (z: number) => Math.exp(-z * z / 2)
/** Bell curves, with a line or a slider that moves them */
function Bell({ b, done }: P) {
  const K = useK(), [cs, setCs] = useState(b.curves as { name: string; m: number; sd: number }[]), [at, setAt] = useState(b.line as number | undefined)
  const x = (v: number) => 40 + ((v - b.min) / (b.max - b.min)) * 820, peak = Math.max(...cs.map((c) => 1 / c.sd)), pts = Array.from({ length: 165 }, (_, i) => b.min + ((b.max - b.min) * i) / 164)
  const shape = (c: { m: number; sd: number }, from = b.min, to = b.max) => { const p = pts.filter((v) => v >= from && v <= to); return `M${x(from)} 470${p.map((v) => `L${x(v)} ${470 - (380 * bell((v - c.m) / c.sd)) / c.sd / peak}`).join('')}L${x(to)} 470Z` }
  const c = cs[0], z = at === undefined ? 0 : (at - c.m) / c.sd, move = (f: (q: { name: string; m: number; sd: number }, i: number) => any) => { setCs(cs.map(f)); done() }
  const u = b.unit ? ` ${b.unit}` : '', st = (b.max - b.min) / 100, clip = (v: number) => Math.max(b.min, Math.min(b.max, v))
  return <>
    <svg viewBox="0 0 900 540">
      <Axis x={x} y={472} ticks={b.ticks ? named(b.ticks) : marks(b.min, b.max, u)} />
      {b.within && <path className={`shade ${K('within')}`} d={shape(c, clip(c.m - b.within * c.sd), clip(c.m + b.within * c.sd))} />}
      {cs.map((q, i) => <g key={i} className={K(`c${i} curves`)}><path className="hill" data-i={i} d={shape(q)} /><text className="strong" data-i={i} x={Math.max(110, Math.min(790, x(q.m)))} y={452 - (380 / q.sd) / peak - 0} textAnchor="middle">{q.name}</text></g>)}
      {at !== undefined && b.tail && <path className={`shade hot ${K('tail')}`} d={(b.tail === 'two' ? [shape(c, clip(c.m + Math.abs(at - c.m)), b.max), shape(c, b.min, clip(c.m - Math.abs(at - c.m)))] : [b.tail === 'left' ? shape(c, b.min, clip(at)) : shape(c, clip(at), b.max)]).join('')} />}
      {at !== undefined && <g className={K('line')}><path className="mean" d={`M${x(at)} 42V470`} /><text x={Math.min(840, Math.max(60, x(at)))} y="30" textAnchor="middle">{b.name ?? 'you'}: {num(at, b.d ?? 1)}{u}</text></g>}
    </svg>
    <div className="under">
      {at !== undefined && b.move !== false && <Slide name={b.slide ?? 'Move the line'} min={b.min} max={b.max} step={b.step ?? st} v={at} unit={u} set={(v) => { setAt(v); done() }} />}
      {b.mean && <Slide name="Mean" min={b.min} max={b.max} step={b.step ?? st} v={c.m} unit={u} set={(v) => move((q, i) => (i ? q : { ...q, m: v }))} />}
      {b.spread && <Slide name={b.spreadName ?? 'SD'} min={b.spread[0]} max={b.spread[1]} step={b.spread[2]} v={c.sd} set={(v) => move((q, i) => (i && !b.both ? q : { ...q, sd: v }))} />}
      {b.read === 'z' && <Say k="line">z = {num(z, 1)}. {num(area(z) * 100, 0)} of 100 people are below this.</Say>}
      {b.read === 'p' && <Say k="tail p">{showP(b.tail === 'two' ? pZ(z) : b.tail === 'left' ? area(z) : 1 - area(z))}</Say>}
    </div>
  </>
}

/** What you believed, what the data say, and what you believe now */
function Bayes({ b, done }: P) {
  const K = useK(), [p, setP] = useState(b.prior as [number, number]), [q, setQ] = useState(b.data as [number, number]), show = (b.show ?? ['prior', 'data', 'post']) as string[]
  const w = 1 / p[1] ** 2 + 1 / q[1] ** 2, m = (p[0] / p[1] ** 2 + q[0] / q[1] ** 2) / w, s = Math.sqrt(1 / w), all: [string, string, number, number][] = [['prior', b.names?.[0] ?? 'Prior', ...p], ['data', b.names?.[1] ?? 'Data', ...q], ['post', b.names?.[2] ?? 'Posterior', m, s]]
  const on = all.filter((c) => show.includes(c[0])), peak = Math.max(...on.map((c) => 1 / c[3])), x = (v: number) => 40 + ((v - b.min) / (b.max - b.min)) * 820, u = b.unit ? ` ${b.unit}` : '', st = b.step ?? 0.1
  return <>
    <svg viewBox="0 0 900 540"><Axis x={x} y={472} ticks={marks(b.min, b.max, u)} />
      {on.map(([k, name, cm, cs], i) => { const y = (v: number) => 470 - (370 * bell((v - cm) / cs)) / cs / peak; return <g key={k} className={K(k)}><path className="hill" data-i={k} d={`M40 470${Array.from({ length: 165 }, (_, j) => { const v = b.min + ((b.max - b.min) * j) / 164; return `L${x(v)} ${y(v)}` }).join('')}L860 470Z`} /><text className="strong" data-i={k} x="60" y={40 + i * 32}>{name}: {num(cm, b.d ?? 1)} ({num(cm - 1.96 * cs, b.d ?? 1)} to {num(cm + 1.96 * cs, b.d ?? 1)})</text></g> })}
      {b.null !== undefined && <path className={`null ${K('null')}`} d={`M${x(b.null)} 130V470`} />}
    </svg>
    <div className="under">
      {(b.slides ?? ['priorsd', 'datasd']).map((k: string) => k === 'prior' ? <Slide key={k} name="What you believed" min={b.min} max={b.max} step={st} v={p[0]} unit={u} set={(v) => { setP([v, p[1]]); done() }} /> : k === 'priorsd' ? <Slide key={k} name="How unsure you were" min={b.sds[0]} max={b.sds[1]} step={st} v={p[1]} set={(v) => { setP([p[0], v]); done() }} /> : k === 'data' ? <Slide key={k} name="What the data say" min={b.min} max={b.max} step={st} v={q[0]} unit={u} set={(v) => { setQ([v, q[1]]); done() }} /> : <Slide key={k} name="How unsure the data are" min={b.sds[0]} max={b.sds[1]} step={st} v={q[1]} set={(v) => { setQ([q[0], v]); done() }} />)}
      {b.null !== undefined && show.includes('post') && <Say k="chance">Chance that the true value is above {num(b.null, b.d ?? 1)}{u}: {num((1 - area((b.null - m) / s)) * 100, 0)}%</Say>}
    </div>
  </>
}

/** A forest plot. Tap a study to leave it out. */
function Forest({ b, done }: P) {
  const K = useK(), rows = b.rows as [string, number, number, number][], show = (b.show ?? ['diamond']) as string[], [out, setOut] = useState<number[]>([]), [model, setModel] = useState<'fixed' | 'random'>(b.model ?? 'random')
  const f = b.log ? Math.log : (v: number) => v, g = b.log ? Math.exp : (v: number) => v, d = b.d ?? (b.log ? 2 : 1), none = b.log ? 1 : 0, all = rows.map(([, y, l, h]) => ({ y: f(y), se: (f(h) - f(l)) / 3.92 }))
  const used = rows.map((_, i) => i).filter((i) => !out.includes(i)), r = pool(used.map((i) => all[i]), model), min = f(b.min), max = f(b.max), x = (v: number) => 215 + ((Math.max(min, Math.min(max, v)) - min) / (max - min)) * 400
  const gap = Math.min(58, 400 / (rows.length + (show.includes('diamond') ? 1.3 : 0))), y = (i: number) => 60 + gap * i, foot = y(rows.length) + (show.includes('diamond') ? gap * 0.8 : 0), upTo = (i: number) => pool(all.slice(0, i + 1), model), ci = (a: number, l: number, h: number) => `${num(g(a), d)} (${num(g(l), d)} to ${num(g(h), d)})`
  const ticks: [number, string][] = named(b.ticks ?? [b.min, none, b.max]).map(([v, t]) => [f(v), t])
  return <>
    <svg viewBox={`0 0 900 ${foot + 86}`}>
      <path className={`null ${K('null')}`} d={`M${x(f(none))} 24V${foot}`} />
      {rows.map(([name, a, l, h], i) => {
        const off = out.includes(i), at = used.indexOf(i), c = b.cum ? upTo(i) : null, [v, lo, hi] = c ? [c.y, c.low, c.high] : [f(a), f(l), f(h)], half = c || off || at < 0 ? 6 : 5 + 15 * Math.sqrt(r.weights[at])
        return <g key={name} className={`study ${K(`r${i} studies`)}`} data-out={off || undefined} {...(b.tap ? press(() => { if (off || used.length > 2) setOut(off ? out.filter((q) => q !== i) : [...out, i]); done() }) : {})}>
          <rect className="hit" x="0" y={y(i) - gap / 2} width="900" height={gap} /><text className={K(`r${i} studies names`)} x="14" y={y(i) + 7}>{name}</text>
          <path className={`whisk ${K(`r${i} studies ci`)}`} d={`M${x(lo)} ${y(i)}H${x(hi)}`} /><rect className={`sq ${K(`r${i} studies squares`)}`} x={x(v) - half} y={y(i) - half} width={half * 2} height={half * 2} />
          <text className={K(`r${i} studies`)} x="632" y={y(i) + 7}>{off ? 'left out' : ci(v, lo, hi)}{!off && show.includes('weights') ? `  ${num(r.weights[at] * 100, 0)}%` : ''}</text></g>
      })}
      {show.includes('diamond') && <g className={K('diamond')}><text className="strong" x="14" y={y(rows.length) + 14}>{b.name ?? 'Together'}</text><path className="g-diamond" d={`M${x(r.low)} ${y(rows.length) + 7}L${x(r.y)} ${y(rows.length) - 9}L${x(r.high)} ${y(rows.length) + 7}L${x(r.y)} ${y(rows.length) + 23}Z`} /><text className="strong" x="632" y={y(rows.length) + 14}>{ci(r.y, r.low, r.high)}</text></g>}
      {show.includes('pi') && <g className={K('pi')}><path className="pi" d={`M${x(r.pi[0])} ${y(rows.length) + 7}H${x(r.pi[1])}`} /></g>}
      <Axis x={x} y={foot} ticks={ticks} /><text className={K('left')} x={x(f(none)) - 14} y={foot + 70} textAnchor="end">← {b.left}</text><text className={K('right')} x={x(f(none)) + 14} y={foot + 70}>{b.right} →</text>
    </svg>
    <div className="under">
      {b.models && <div className="toggle">{(['fixed', 'random'] as const).map((m) => <button key={m} type="button" className={K(m)} aria-pressed={model === m} onClick={() => { setModel(m); done() }}>{m === 'fixed' ? 'Fixed effect' : 'Random effects'}</button>)}</div>}
      <div className="outs">{([['q', 'Q', `${num(r.Q)} (expected about ${used.length - 1})`], ['i2', 'I²', `${num(r.i2 * 100, 0)}%`], ['tau', 'tau²', num(r.tau2, 2)], ['pi', 'Prediction interval', `${num(g(r.pi[0]), d)} to ${num(g(r.pi[1]), d)}`], ['p', 'p-value', showP(r.p)]] as const).filter(([k]) => show.includes(k)).map(([k, n, v]) => <div key={k} className={K(k)}><small>{n}</small><b>{v}</b></div>)}</div>
    </div>
  </>
}

/** A funnel plot. Dots can be dragged, and Egger's test runs on what is there. */
function Funnel({ b, done }: P) {
  const K = useK(), [pts, setPts] = useState(b.pts as [number, number][]), show = (b.show ?? []) as string[], [found, setFound] = useState(false), lit = useContext(Light).split(' ').includes('gap'), [quiet, setQuiet] = useState(!!b.open), top = b.top ?? Math.max(...[...pts, ...(b.quiet ?? [])].map((p: number[]) => p[1])) * 1.12
  const x = (v: number) => 40 + ((v - b.min) / (b.max - b.min)) * 820, y = (s: number) => 70 + (s / top) * 420, all = quiet ? [...pts, ...b.quiet as [number, number][]] : pts, m = mean(all.map((p) => p[0])), e = egger(all.map(([v, se]) => ({ y: v, se }))), c = b.mid ?? 0
  const drag = useDrag((i, px, py) => { setPts((o) => o.map((p, j) => (j === i ? [Math.max(b.min, Math.min(b.max, b.min + ((px - 40) / 820) * (b.max - b.min))), Math.max(top * 0.08, Math.min(top * 0.98, ((py - 70) / 420) * top))] : p))); done() })
  const gapX = x(c - 1.25 * top * 0.72), fill = show.includes('fill') ? pts.filter(([v, s]) => v - c > 0.9 * s && s > top * 0.45).map(([v, s]) => [2 * c - v, s]) : []
  const cone = (q: number) => `M${x(c)} 70L${x(c - q * top)} 490H${x(c + q * top)}Z`
  return <>
    <svg viewBox="0 0 900 590" {...drag.field} data-drag={b.drag || undefined} onPointerDown={b.ask === 'gap' ? (ev) => { const q = drag.at(ev); if (q.x < x(c) - 30 && q.y > 230) { setFound(true); done() } } : undefined}>
      <clipPath id="field"><rect x="40" y="70" width="820" height="420" /></clipPath>
      {show.includes('contour') && <g clipPath="url(#field)" className={K('contour')}><rect className="z1" x="40" y="70" width="820" height="420" />{[2.58, 1.96, 1.64].map((q, i) => <path key={q} className={`z${i + 2}`} d={`M${x(0)} 70L${x(-q * top)} 490H${x(q * top)}Z`} />)}</g>}
      {show.includes('funnel') && <path className={`cone ${K('funnel')}`} clipPath="url(#field)" d={cone(1.96)} />}
      <Axis x={x} y={490} ticks={b.ticks ? named(b.ticks) : marks(b.min, b.max)} />
      <text className={K('big')} x="50" y="52">{b.big ?? 'Big studies'} ↑</text><text className={K('small')} x="50" y="478">{b.small ?? 'Small studies'} ↓</text>
      <text className={K('left')} x="40" y="572">← {b.left}</text><text className={K('right')} x="860" y="572" textAnchor="end">{b.right} →</text><text className={K('what')} x="860" y="52" textAnchor="end">one dot = {b.dot ?? 'one study'}</text>
      {show.includes('mean') && <g className={K('mean')}><path className="mean" d={`M${x(m)} 90V490`} /><text x={x(m) + 12} y="106">average {num(m, b.d ?? 1)}</text></g>}
      {show.includes('test') && <path className={`lean ${K('line')}`} clipPath="url(#field)" d={`M${x(e.b)} 70L${x(e.b + e.a * top)} 490`} />}
      {(found || b.gap || lit) && <ellipse className={`gap ${K('gap')}`} cx={gapX} cy="370" rx="100" ry="92" />}
      {fill.map(([v, s], i) => <circle key={i} className={`g-dot made ${K('fill')}`} cx={x(v)} cy={y(s)} r="11" />)}
      {pts.map(([v, s], i) => <circle key={i} className={`g-dot ${K(`dots d${i} ${s < top * 0.4 ? 'bigs' : ''} ${s > top * 0.5 ? 'smalls' : ''}`)}`} cx={x(v)} cy={y(s)} r="11" {...(b.drag ? drag.grab(i) : {})} />)}
      {quiet && (b.quiet as [number, number][]).map(([v, s], i) => <circle key={i} className={`g-dot g-quiet ${K('quiet dots')}`} cx={x(v)} cy={y(s)} r="11" />)}
    </svg>
    <div className="under">
      {b.quiet && !b.open && <button type="button" className="do" disabled={quiet} onClick={() => { setQuiet(true); done() }}>{b.call ?? 'Ask the quiet ones'}</button>}
      {show.includes('test') && <Say k="p">Egger’s test: <b>{showP(e.p)}</b>. {e.p < 0.05 ? 'The funnel is lopsided.' : 'No clear sign.'}</Say>}
    </div>
  </>
}

/** Healthy and ill people on one line, and a cut-off that can be moved */
function Cutoff({ b, done }: P) {
  const K = useK(), [cut, setCut] = useState(b.cut as number), [wm, ws] = b.well, [sm, ss] = b.sick, sens = 1 - area((cut - sm) / ss), spec = area((cut - wm) / ws), x = (v: number) => 40 + ((v - b.min) / (b.max - b.min)) * (b.roc ? 500 : 820), pts = Array.from({ length: 121 }, (_, i) => b.min + ((b.max - b.min) * i) / 120), top = Math.max(1 / ws, 1 / ss)
  const hill = (m: number, s: number, from: number, to: number) => `M${x(from)} 430${pts.filter((v) => v >= from && v <= to).map((v) => `L${x(v)} ${430 - (300 * bell((v - m) / s)) / s / top}`).join('')}L${x(to)} 430Z`, X = (v: number) => 610 + v * 260, Y = (v: number) => 400 - v * 260
  return <>
    <svg viewBox="0 0 900 510">
      <g className={K('well')}><path className="hill" data-i="0" d={hill(wm, ws, b.min, b.max)} /><text className="strong" data-i="0" x={x(wm)} y="98" textAnchor="middle">{b.names?.[0] ?? 'Healthy'}</text></g><g className={K('sick')}><path className="hill" data-i="1" d={hill(sm, ss, b.min, b.max)} /><text className="strong" data-i="1" x={x(sm)} y="98" textAnchor="middle">{b.names?.[1] ?? 'Ill'}</text></g>
      <path className={`shade hot ${K('fp')}`} d={hill(wm, ws, cut, b.max)} /><path className={`shade miss ${K('fn')}`} d={hill(sm, ss, b.min, cut)} />
      <g className={K('cut')}><path className="mean" d={`M${x(cut)} 50V430`} /><text x={x(cut)} y="38" textAnchor="middle">cut-off</text></g><path className="axis" d={`M40 430H${b.roc ? 540 : 860}`} /><text x="40" y="466">← test looks normal</text><text x={b.roc ? 540 : 860} y="466" textAnchor="end">test looks ill →</text>
      {b.roc && <g className={K('roc')}><path className="axis" d="M610 140V400H870" /><path className="null" d="M610 400L870 140" /><path className="curve" d={pts.map((v, i) => `${i ? 'L' : 'M'}${X(1 - area((v - wm) / ws))} ${Y(1 - area((v - sm) / ss))}`).join('')} /><circle className="g-dot on" cx={X(1 - spec)} cy={Y(sens)} r="12" /><text x="610" y="126">finds the ill ↑</text><text x="870" y="434" textAnchor="end">false alarms →</text></g>}
    </svg>
    <div className="under"><Slide name="Move the cut-off" min={b.min} max={b.max} step={(b.max - b.min) / 100} v={cut} set={(v) => { setCut(v); done() }} /><div className="outs"><div className={K('sens')}><small>Sensitivity: ill people found</small><b>{num(sens * 100, 0)}%</b></div><div className={K('spec')}><small>Specificity: healthy people cleared</small><b>{num(spec * 100, 0)}%</b></div>{b.roc && <div className={K('auc')}><small>Area under the curve</small><b>{num(area((sm - wm) / Math.hypot(ws, ss)), 2)}</b></div>}</div></div>
  </>
}

/** Lines, points and a slider that reads them */
function Plot({ b, done }: P) {
  const K = useK(), [pts, setPts] = useState((b.pts ?? []) as [number, number, number?][]), [at, setAt] = useState(b.at as number | undefined), L = (b.lines ?? []) as { name: string; pts: [number, number][]; step?: boolean; dash?: boolean }[], [x0, x1] = b.x, [y0, y1] = b.y
  const x = (v: number) => 90 + ((v - x0) / (x1 - x0)) * 770, y = (v: number) => 460 - ((v - y0) / (y1 - y0)) * 400, fit = b.fit && pts.length > 2 ? line(pts.map((p) => p[0]), pts.map((p) => p[1])) : null, d = b.d ?? 0
  const drag = useDrag((i, px, py) => { setPts((o) => o.map((p, j) => (j === i ? [Math.max(x0, Math.min(x1, x0 + ((px - 90) / 770) * (x1 - x0))), Math.max(y0, Math.min(y1, y0 + ((460 - py) / 400) * (y1 - y0))), p[2]] : p))); done() })
  const read = (l: (typeof L)[0], v: number) => { const i = l.pts.filter((p) => p[0] <= v).length - 1, a = l.pts[Math.max(0, i)], z = l.pts[i + 1]; return l.step || !z ? a[1] : a[1] + ((v - a[0]) / (z[0] - a[0])) * (z[1] - a[1]) }
  const id = useId()
  return <>
    <svg viewBox="0 0 900 550" {...drag.field} data-drag={b.drag || undefined}>
      <clipPath id={id}><rect x="90" y="50" width="770" height="410" /></clipPath>
      <g className="axis"><path d="M90 50V460H860" />{(b.xt ? named(b.xt) : marks(x0, x1)).map(([v, t]: [number, string]) => <g key={v}><path d={`M${x(v)} 454v12`} /><text x={x(v)} y="492" textAnchor="middle">{t}</text></g>)}{(b.yt ? named(b.yt) : marks(y0, y1, '', 3)).map(([v, t]: [number, string]) => <g key={v}><path d={`M84 ${y(v)}h12`} /><text x="76" y={y(v) + 7} textAnchor="end">{t}</text></g>)}</g>
      <text className={K('x')} x="860" y="532" textAnchor="end">{b.xn} →</text><text className={K('y')} x="20" y="34">↑ {b.yn}</text>
      {b.h !== undefined && <path className={`null ${K('null')}`} d={`M90 ${y(b.h)}H860`} />}{b.v !== undefined && <path className={`null ${K('vline')}`} d={`M${x(b.v)} 50V460`} />}
      {b.diagonal && <path className={`null ${K('diagonal')}`} d={`M${x(Math.max(x0, y0))} ${y(Math.max(x0, y0))}L${x(Math.min(x1, y1))} ${y(Math.min(x1, y1))}`} />}
      {L.map((l, i) => { const p = l.pts; return <g key={l.name} className={K(`l${i} lines`)}><path className="curve" data-i={i} data-dash={l.dash || undefined} clipPath={`url(#${id})`} d={p.map((q, j) => (j ? (l.step ? `H${x(q[0])}V${y(q[1])}` : `L${x(q[0])} ${y(q[1])}`) : `M${x(q[0])} ${y(q[1])}`)).join('')} /><text className="strong" data-i={i} x="850" y={l.pts.at(-1)![0] >= x1 - (x1 - x0) * 0.05 ? Math.max(66, y(Math.max(...l.pts.filter((q, j) => q[0] >= x1 - (x1 - x0) * 0.35 || (l.pts[j + 1]?.[0] ?? 0) >= x1 - (x1 - x0) * 0.35).map((q) => q[1]))) - 12) : 66 + i * 30} textAnchor="end">{l.name}</text></g> })}
      {fit && <path className={`lean ${K('fit')}`} clipPath={`url(#${id})`} d={`M${x(x0)} ${y(fit.a + fit.b * x0)}L${x(x1)} ${y(fit.a + fit.b * x1)}`} />}
      {pts.map(([px, py, s], i) => <circle key={i} className={`g-dot ${K(`pts p${i}`)}`} cx={x(px)} cy={y(py)} r={s ?? 11} {...(b.drag ? drag.grab(i) : {})} />)}
      {at !== undefined && <path className={`mean ${K('at')}`} d={`M${x(at)} 50V460`} />}
    </svg>
    <div className="under">
      {at !== undefined && <><Slide name={b.xn} min={x0} max={x1} step={b.step ?? (x1 - x0) / 100} v={at} set={(v) => { setAt(v); done() }} /><div className="outs">{L.filter((l) => !l.dash).map((l, i) => <div key={l.name} className={K(`l${i}`)}><small>{l.name}</small><b>{num(read(l, at), d)}{b.unit ?? ''}</b></div>)}</div></>}
      {fit && b.r && <Say k="r">{b.r === 'r' ? `r = ${num(fit.r, 2)}` : `The line ${Math.abs(fit.b) * (x1 - x0) < (y1 - y0) * 0.04 ? 'is almost flat' : `goes ${fit.b > 0 ? 'up' : 'down'} by ${num(Math.abs(fit.b), 2)} for each step to the right`}`}</Say>}
    </div>
  </>
}

/** Bars. A closed bar opens when tapped. With "slide" the first bar can be changed. */
function Bars({ b, done }: P) {
  const K = useK(), bars = b.bars as [string, number, string?][], [open, setOpen] = useState<number[]>([]), max = b.max ?? Math.max(...bars.map((q) => q[1]))
  return <div className="bars">{bars.map(([name, v, note], i) => { const shut = b.hide?.includes(i) && !open.includes(i); return <button key={name} type="button" className={K(`b${i} bars`)} disabled={!shut} onClick={() => { const next = [...open, i]; setOpen(next); if (next.length === b.hide.length) done() }}><span>{name}</span><div><i data-i={i % 2} style={{ width: shut ? 0 : `${(v / max) * 100}%` }} />{shut && <em>tap</em>}</div><b>{shut ? '?' : note ?? `${num(v, Number.isInteger(v) ? 0 : 1)}${b.unit ?? ''}`}</b></button> })}</div>
}

/** A value on a line of zones: move it, and read what it means */
function Scale({ b, done }: P) {
  const K = useK(), [v, setV] = useState(b.v as number), zones = b.zones as [number, string, string][], at = zones.findIndex(([to]) => v <= to), z = zones[at < 0 ? zones.length - 1 : at], pos = (q: number) => ((q - b.min) / (b.max - b.min)) * 100
  return <div className="scale"><p className="big">{b.name}: {num(v, b.d ?? 2)}{b.unit ?? ''}</p><div className="zones">{zones.map(([to, name], i) => <span key={i} className={K(`z${i}`)} data-i={i} data-here={z === zones[i] || undefined} style={{ width: `${pos(Math.min(to, b.max)) - pos(i ? zones[i - 1][0] : b.min)}%` }}>{name}</span>)}<i style={{ left: `${pos(v)}%` }} /></div><Slide name="Move the value" min={b.min} max={b.max} step={b.step ?? 0.01} v={v} set={(q) => { setV(q); done() }} /><p className="mean-of" role="status"><b>{z[1]}</b>{z[2]}</p></div>
}

/** Two search words and AND, OR, NOT */
function Venn({ b, done }: P) {
  const K = useK(), [op, setOp] = useState(b.op ?? ''), [a, both, c] = b.n as number[], id = useId(), hits: Record<string, number> = { AND: both, OR: a + both + c, NOT: a }
  return <><svg viewBox="0 0 900 480"><clipPath id={id}><circle cx="350" cy="240" r="190" /></clipPath><mask id={`${id}m`}><rect width="900" height="480" fill="#fff" /><circle cx="550" cy="240" r="190" fill="#000" /></mask>
    {op === 'OR' && <g className="fill"><circle cx="350" cy="240" r="190" /><circle cx="550" cy="240" r="190" /></g>}{op === 'AND' && <g className="fill" clipPath={`url(#${id})`}><circle cx="550" cy="240" r="190" /></g>}{op === 'NOT' && <g className="fill" mask={`url(#${id}m)`}><circle cx="350" cy="240" r="190" /></g>}
    <g className={K('a')}><circle className="g-ring" cx="350" cy="240" r="190" /><text className="strong" x="240" y="230" textAnchor="middle">{b.a}</text><text x="240" y="264" textAnchor="middle">{a}</text></g><g className={K('b')}><circle className="g-ring" cx="550" cy="240" r="190" /><text className="strong" x="660" y="230" textAnchor="middle">{b.b}</text><text x="660" y="264" textAnchor="middle">{c}</text></g><g className={K('both')}><text x="450" y="230" textAnchor="middle">both</text><text x="450" y="264" textAnchor="middle">{both}</text></g></svg>
    <div className="under"><div className="toggle">{['AND', 'OR', 'NOT'].map((o) => <button key={o} type="button" className={K(o)} aria-pressed={op === o} onClick={() => { setOp(o); done() }}>{o}</button>)}</div>{op && <Say k="hits">{b.a} {op} {b.b}: <b>{hits[op]} {b.what ?? 'papers'}</b></Say>}</div></>
}

/** A network: tap a line to see its studies */
function Net({ b, done }: P) {
  const K = useK(), nodes = b.nodes as [string, number][], edges = b.edges as [number, number, number, string?][], [on, setOn] = useState<number | null>(null), at = (i: number) => { const q = -Math.PI / 2 + (i * 2 * Math.PI) / nodes.length; return [450 + 270 * Math.cos(q), 275 + 185 * Math.sin(q)] }
  const [i0, i1] = (b.indirect ?? [0, 0]) as number[], [p, q] = [at(i0), at(i1)]
  return <><svg viewBox="0 0 900 560">
    {b.indirect && <path className={`indirect ${K('ind')}`} d={`M${p}L${q}`} />}
    {edges.map(([f, t, n], i) => <g key={i} className={`edge ${K(`e${i} edges`)}`} data-on={on === i || undefined} {...press(() => { setOn(i); done() })}><path className="hit" d={`M${at(f)}L${at(t)}`} /><path d={`M${at(f)}L${at(t)}`} strokeWidth={3 + n * 2.2} /></g>)}
    {nodes.map(([name, s], i) => { const [cx, cy] = at(i), r = 14 + Math.sqrt(s) * 3; return <g key={name} className={K(`n${i} nodes`)}><circle className="g-dot" cx={cx} cy={cy} r={r} /><text className="strong" x={cx} y={cy < 275 ? cy - r - 14 : cy + r + 30} textAnchor="middle">{name}</text></g> })}
  </svg><div className="under"><Say k="edges">{on === null ? 'Tap a line.' : `${nodes[edges[on][0]][0]} against ${nodes[edges[on][1]][0]}: ${edges[on][3] ?? `${edges[on][2]} ${edges[on][2] === 1 ? 'study' : 'studies'}`}`}</Say></div></>
}

/** Small sums with sliders */
const SUMS: Record<string, (v: number[]) => [string, string, string][]> = {
  se: ([s, n]) => [['se', 'Standard error', num(s / Math.sqrt(n), 1)], ['ci', '95% confidence interval', `± ${num((1.96 * s) / Math.sqrt(n), 1)}`]],
  smd: ([d, s]) => [['smd', 'SMD', num(d / s, 2)]],
  nnt: ([a, b]) => [['rd', 'Difference', `${num(Math.abs(a - b), 0)} in 100`], ['nnt', 'Number needed to treat', a === b ? 'no difference' : `${Math.ceil(100 / Math.abs(a - b) - 1e-9)}`]],
  ppv: ([prev, sens, spec]) => { const ill = prev * 10, tp = (ill * sens) / 100, fp = ((1000 - ill) * (100 - spec)) / 100; return [['tp', 'Ill, test positive', num(tp, 0)], ['fp', 'Healthy, test positive', num(fp, 0)], ['ppv', 'Positive test: really ill', `${num((100 * tp) / (tp + fp || 1), 0)}%`]] },
  many: ([n]) => [['any', 'Chance of a false alarm somewhere', `${num((1 - 0.95 ** n) * 100, 0)}%`]],
  power: ([n, d]) => { const q = d * Math.sqrt(n / 2); return [['power', 'Power: chance to see it', `${num((area(q - 1.96) + area(-q - 1.96)) * 100, 0)}%`]] },
  thousand: ([base, rr]) => [['with', 'With the treatment', `${num(base * rr, 0)} in 1,000`], ['diff', 'Difference', `${num(Math.abs(base * rr - base), 0)} ${rr < 1 ? 'fewer' : 'more'} per 1,000`]],
  deff: ([m, icc, n]) => { const d = 1 + (m - 1) * icc; return [['deff', 'Design effect', num(d, 1)], ['n', 'People that really count', `${num(n / d, 0)} of ${n}`]] },
  rate: ([e, t]) => [['rate', 'Rate', `${num((e / t) * 100, 1)} per 100 person-years`]],
  kappa: ([agree, luck]) => [['kappa', 'Kappa', num((agree - luck) / (100 - luck), 2)]],
}
function Calc({ b, done }: P) {
  const K = useK(), S = b.slides as [string, number, number, number, number, string?][], [v, setV] = useState(S.map((s) => s[4]))
  return <div className="calc">{S.map(([name, min, max, step, , unit], i) => <div key={name} className={K(`s${i}`)}><Slide name={name} min={min} max={max} step={step} v={v[i]} unit={unit} set={(q) => { setV(v.map((o, j) => (j === i ? q : o))); done() }} /></div>)}<div className="outs">{SUMS[b.sum](v).map(([k, n, t]) => <div key={k} className={K(k)}><small>{n}</small><b>{t}</b></div>)}</div></div>
}

/** The end of every idea: if the answer is this, it means that, so you do this */
function Short({ b, done }: P) {
  const K = useK(), rows = b.rows as string[][], [open, setOpen] = useState<number[]>([])
  return <div className="g-short"><h3>In short</h3>{rows.map((r, i) => { const on = open.includes(i); return <button key={i} type="button" className={K(`r${i}`)} data-open={on || undefined} aria-expanded={on} onClick={() => { const next = on ? open : [...open, i]; setOpen(next); if (next.length === rows.length) done() }}><b>{r[0]}</b>{on ? <><span>{r[1]}</span><em>{r[2]}</em></> : <i>What does it mean? Tap.</i>}</button> })}</div>
}

const KINDS: Record<string, (p: P) => ReactNode> = { faces: Faces, cards: Cards, sort: Sort, flow: Flow, people: People, table: Table, dots: Dots, histogram: Histogram, bell: Bell, bayes: Bayes, forest: Forest, funnel: Funnel, cutoff: Cutoff, plot: Plot, bars: Bars, scale: Scale, venn: Venn, net: Net, calc: Calc, short: Short }

export function BoardView({ board, light, done }: { board: Board; light: string; done: () => void }) {
  const Kind = KINDS[board.kind]
  return <Light.Provider value={light}><div className="board-in" data-kind={board.kind} data-lit={light ? '' : undefined}>{board.title && <h3>{board.title}</h3>}<Kind b={board} done={done} />{board.note && <p className="note">{board.note}</p>}</div></Light.Provider>
}
