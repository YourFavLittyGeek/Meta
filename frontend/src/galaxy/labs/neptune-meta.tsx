import { useMemo, useState } from 'react'
import { num, showP } from '../sums'
import { analyse, blank, effect, i2Range, make, RATIO, tauRange, USUAL, without, type Measure, type One, type Options, type Row } from '../engine/meta'
import { Act, Chart, Controls, Field, Pick, pct, Presets, Row as Side, Says, Slider, Tick, Tiles, type Lab } from './kit'
import { Forest, says, shown, useful, type Line } from './forest'

const NAMES: Record<Measure, [string, string, string]> = { RR: ['Risk ratio', 'drug better', 'placebo better'], OR: ['Odds ratio', 'drug better', 'placebo better'], HR: ['Hazard ratio', 'drug better', 'placebo better'], MD: ['Mean difference', 'drug better', 'placebo better'] }
const START: Row[] = [
  blank('Trial 1', { a: 12, n1: 120, c: 20, n2: 118, d: -7, sd: 14, n: 60, hr: 0.62, se: 0.3 }), blank('Trial 2', { a: 30, n1: 400, c: 41, n2: 395, d: -5, sd: 15, n: 200, hr: 0.74, se: 0.18 }),
  blank('Trial 3', { a: 8, n1: 60, c: 9, n2: 62, d: -1, sd: 13, n: 45, hr: 0.95, se: 0.38 }), blank('Trial 4', { a: 45, n1: 900, c: 60, n2: 905, d: -4, sd: 15, n: 450, hr: 0.76, se: 0.15 }), blank('Trial 5', { a: 9, n1: 210, c: 22, n2: 205, d: -9, sd: 16, n: 100, hr: 0.45, se: 0.27 }),
]
const FIELDS: Record<Measure, [keyof Row, string, number, number, number][]> = {
  RR: [['a', 'Events, drug', 0, 1e6, 1], ['n1', 'People, drug', 1, 1e6, 1], ['c', 'Events, placebo', 0, 1e6, 1], ['n2', 'People, placebo', 1, 1e6, 1]], OR: [['a', 'Events, drug', 0, 1e6, 1], ['n1', 'People, drug', 1, 1e6, 1], ['c', 'Events, placebo', 0, 1e6, 1], ['n2', 'People, placebo', 1, 1e6, 1]],
  MD: [['d', 'Difference', -500, 500, 0.5], ['sd', 'SD', 0.1, 500, 0.5], ['n', 'People per group', 2, 1e6, 1]], HR: [['hr', 'Hazard ratio', 0.01, 100, 0.01], ['se', 'SE of log HR', 0.01, 5, 0.01]],
}
const MODEL: [Options['model'], string][] = [['random', 'Random effects'], ['common', 'Common effect']], CI: [Options['ci'], string][] = [['normal', 'Usual (Wald)'], ['hk', 'Hartung-Knapp']], PI: [Options['pi'], string][] = [['k-1', 't, k − 1 (Cochrane)'], ['k-2', 't, k − 2 (older)'], ['normal', 'Bell curve']]
const linesOf = (rows: Row[], m: Measure): Line[] => rows.map((r) => { const e = effect(r, m); return typeof e === 'string' ? { name: r.name, one: null, bad: e } : { name: r.name, one: e, out: r.out } })

function Build() {
  const [m, setM] = useState<Measure>('RR'), [rows, setRows] = useState(START), [o, setO] = useState<Options>(USUAL), [last, setLast] = useState('')
  const lines = linesOf(rows, m), r = useful(lines, o), ratio = RATIO[m], set = (i: number, q: Partial<Row>) => setRows(rows.map((x, j) => (j === i ? { ...x, ...q } : x)))
  const add = (name: string, q: Partial<Row>) => { setRows([...rows, blank(name, q)]); setLast(name) }, free = () => { let n = rows.length + 1; while (rows.some((x) => x.name === `Trial ${n}`)) n++; return `Trial ${n}` }
  const heavy = r ? lines.filter((l) => l.one && !l.out)[r.weights.indexOf(Math.max(...r.weights))].name : ''
  return <>
    <Controls><Pick name="Effect measure" v={m} set={setM} of={[['RR', 'Risk ratio'], ['OR', 'Odds ratio'], ['MD', 'Mean difference'], ['HR', 'Hazard ratio']]} /><Pick name="Model" v={o.model} set={(model) => setO({ ...o, model })} of={MODEL} /></Controls>
    <Forest lines={lines} r={r} ratio={ratio} unit={NAMES[m][0]} good={NAMES[m][1]} bad={NAMES[m][2]} />
    <Says>{!r ? 'There is no study to put together. Put one back, or add a new one.' : <>The pooled {NAMES[m][0].toLowerCase()} is <b>{says(r, ratio)}</b>. {r.low <= 0 && r.high >= 0 ? `The interval includes “no difference” (${ratio ? 1 : 0}).` : `The interval doesn’t include “no difference” (${ratio ? 1 : 0}).`} {r.k > 1 && `${heavy} weighs most. `}{r.k === 1 ? 'With one study there is nothing to compare, so there is no heterogeneity to measure.' : r.k < 3 ? 'A prediction interval needs at least three studies.' : ''}</>}</Says>
    <div className="lab-table"><table><caption>The studies: change any number</caption><thead><tr><th scope="col">Study</th>{FIELDS[m].map(([k, n]) => <th key={k} scope="col">{n}</th>)}<th scope="col">Weight</th><th scope="col"><span className="lab-hide">In or out</span></th></tr></thead>
      <tbody>{rows.map((x, i) => { const l = lines[i], at = lines.slice(0, i).filter((q) => q.one && !q.out).length; return <tr key={x.name} data-new={x.name === last || undefined} data-out={x.out || undefined}><th scope="row">{x.name}</th>{FIELDS[m].map(([k, n, min, max, step]) => <td key={k}><Field name={`${x.name}: ${n}`} v={x[k] as number} min={min} max={max} step={step} set={(v) => set(i, { [k]: step === 1 ? Math.round(v) : v })} /></td>)}<td>{l.bad ? <em title={l.bad}>{l.bad}</em> : x.out ? '0%' : r ? `${num(r.weights[at] * 100, 1)}%` : '–'}</td><td><button type="button" aria-label={x.out ? `Put ${x.name} back` : `Take ${x.name} out`} onClick={() => set(i, { out: !x.out })}>{x.out ? 'Put back' : 'Take out'}</button></td></tr> })}</tbody></table></div>
    <Side><Act on={() => add(free(), {})}>+ Add a study</Act><Act on={() => add(free(), { a: 80, n1: 2000, c: 130, n2: 2000, d: -5, sd: 15, n: 1000, hr: 0.62, se: 0.09 })}>+ A very big study</Act><Act on={() => add(free(), { a: 1, n1: 15, c: 7, n2: 15, d: -22, sd: 15, n: 12, hr: 0.15, se: 0.8 })}>+ A tiny study with a huge effect</Act>{rows.length > 1 && <Act on={() => setRows(rows.slice(0, -1))}>Delete the last one</Act>}<Presets of={[]} start={() => { setRows(START); setLast(''); setO(USUAL); setM('RR') }} /></Side>
    {r && r.k > 1 && <Tiles of={[['Q', num(r.Q, 1), `${showP(r.pQ)}, ${r.k - 1} df`], ['I²', pct(r.i2), 'share of the variation that isn’t luck'], ['τ (tau)', num(Math.sqrt(r.tau2), ratio ? 2 : 1), ratio ? 'on the log scale' : 'mmHg']]} />}
  </>
}

type World = { k: number; tau: number; n: number; seed: number }
const AVERAGE = -6, SD = 15
/** Made-up trials with a truth that only the laboratory knows */
const useWorld = (first: World) => { const [w, setW] = useState(first), made = useMemo(() => make(w.k, AVERAGE, w.tau, SD, w.n, w.seed), [w]); return { w, set: (q: Partial<World>) => setW((o) => ({ ...o, ...q })), ones: made.rows.map((r) => effect(r, 'MD') as One), names: made.rows.map((r) => r.name), truth: made.truth } }
const people = (v: number) => Math.round(10 * 10 ** (v / 50) / 5) * 5, back = (n: number) => 50 * Math.log10(n / 10)
const Size = ({ n, set }: { n: number; set: (n: number) => void }) => <Slider name="People in each group" v={back(n)} min={15} max={125} step={1} show={(v) => num(people(v), 0)} set={(v) => set(people(v))} />

function Hetero() {
  const { w, set, ones, names, truth } = useWorld({ k: 8, tau: 3, n: 100, seed: 5 }), [see, setSee] = useState(false), r = analyse(ones)!, t = tauRange(ones), i = i2Range(r.Q, r.k), noise = r.i2 > 0 ? Math.sqrt((r.tau2 * (1 - r.i2)) / Math.max(1e-9, r.i2)) : Math.sqrt(r.v)
  return <>
    <Controls><Slider name="Real difference between hospitals (τ)" v={w.tau} min={0} max={10} step={0.5} unit=" mmHg" set={(tau) => set({ tau })} /><Size n={w.n} set={(n) => set({ n })} /><Slider name="Number of trials" v={w.k} min={3} max={20} set={(k) => set({ k })} /></Controls>
    <Forest lines={ones.map((one, j) => ({ name: names[j], one, truth: see ? truth[j] : undefined }))} r={r} unit="Difference in blood pressure, mmHg" good="drug better" bad="placebo better" />
    <Says>I² is <b>{pct(r.i2)}</b> and the estimated τ is <b>{num(Math.sqrt(r.tau2), 1)} mmHg</b>. You set τ to {num(w.tau, 1)}. {w.n >= 700 && w.tau > 0 ? 'The trials are very big, so there is little luck left. Even a small real difference then fills most of the variation.' : w.tau === 0 && r.i2 > 0.3 ? 'You set no real difference at all. This I² is luck.' : ''}</Says>
    <div className="lab-split" role="img" aria-label={`Of the variation, ${pct(r.i2)} is more than luck explains, ${pct(1 - r.i2)} is luck`}><span style={{ flexGrow: Math.max(0.001, 1 - r.i2) }}>{r.i2 < 0.85 && 'luck inside the trials'}</span><span className="b" style={{ flexGrow: Math.max(0.001, r.i2) }}>{r.i2 > 0.15 && 'more than luck'}</span></div>
    <Side><Act lead on={() => set({ seed: w.seed + 1 })}>Same world, new luck</Act><Tick name="Show the true value of each trial" v={see} set={setSee} /><Presets of={[['No real difference', () => set({ tau: 0, n: 100, k: 8 })], ['Small difference, huge trials', () => set({ tau: 1.5, n: 2500, k: 8 })], ['Big difference, small trials', () => set({ tau: 6, n: 30, k: 8 })]]} /></Side>
    <Tiles of={[['Q', num(r.Q, 1), `about ${r.k - 1} if there were only luck; ${showP(r.pQ)}`], ['I²', pct(r.i2), i ? `could be ${pct(i[0])} to ${pct(i[1])}` : ''], ['τ²', num(r.tau2, 1), `could be ${num(t[0], 1)} to ${num(t[1], 1)}`], ['τ', `${num(Math.sqrt(r.tau2), 1)} mmHg`, 'typical distance of a hospital from the average'], ['Luck in one trial', `${num(noise, 1)} mmHg`, 'typical standard error']]} />
  </>
}

function Models() {
  const { w, set, ones, names } = useWorld({ k: 6, tau: 0, n: 150, seed: 11 }), [tiny, setTiny] = useState(false), all = tiny ? [...ones, { y: -24, v: 30 }] : ones, n = tiny ? [...names, 'Tiny trial'] : names
  const c = analyse(all, { ...USUAL, model: 'common' })!, r = analyse(all)!
  return <>
    <Controls><Slider name="Real difference between hospitals (τ)" v={w.tau} min={0} max={10} step={0.5} unit=" mmHg" set={(tau) => set({ tau })} /><Slider name="Number of trials" v={w.k} min={3} max={12} set={(k) => set({ k })} /></Controls>
    <Forest lines={all.map((one, j) => ({ name: n[j], one }))} r={r} second={c} pi={false} unit="Difference in blood pressure, mmHg" good="drug better" bad="placebo better" />
    <div className="lab-table"><table><caption>Who weighs how much?</caption><thead><tr><th scope="col">Trial</th><th scope="col">Common effect</th><th scope="col">Random effects</th></tr></thead><tbody>{all.map((_, j) => <tr key={n[j]}><th scope="row">{n[j]}</th>{[c, r].map((q, z) => <td key={z}><span className={`lab-bar ${z ? 'b' : ''}`}><i style={{ width: `${q.weights[j] * 100}%` }} /></span>{num(q.weights[j] * 100, 1)}%</td>)}</tr>)}</tbody></table></div>
    <Says>{r.tau2 < 0.005 ? <>The estimated τ is 0, so both models give <b>the same answer</b>.</> : <>The random-effects interval is <b>{num((r.high - r.low) / (c.high - c.low), 1)} times as wide</b> as the common-effect interval. The estimated τ is {num(Math.sqrt(r.tau2), 1)} mmHg.</>} {tiny && <>The tiny trial weighs {num(c.weights[c.k - 1] * 100, 1)}% in one model and {num(r.weights[r.k - 1] * 100, 1)}% in the other.</>}</Says>
    <Side><Act lead on={() => setTiny(!tiny)}>{tiny ? 'Take the tiny trial out' : 'Add a tiny trial with a huge effect'}</Act><Act on={() => set({ seed: w.seed + 1 })}>New luck</Act><Presets of={[]} start={() => { set({ k: 6, tau: 0, n: 150, seed: 11 }); setTiny(false) }} /></Side>
  </>
}

function Next() {
  const { w, set, ones } = useWorld({ k: 10, tau: 4, n: 150, seed: 23 }), [o, setO] = useState<Options>(USUAL), r = analyse(ones, o)!, all = PI.map(([k, name]) => [name, analyse(ones, { ...o, pi: k })!.pi!] as const)
  const lo = Math.min(-20, r.pi![0] - 1), hi = Math.max(8, r.pi![1] + 1), crosses = r.pi![0] < 0 && r.pi![1] > 0
  return <>
    <Controls><Slider name="Real difference between hospitals (τ)" v={w.tau} min={0} max={8} step={0.5} unit=" mmHg" set={(tau) => set({ tau })} /><Slider name="Number of trials" v={w.k} min={3} max={40} set={(k) => set({ k })} /><Size n={w.n} set={(n) => set({ n })} /></Controls>
    <Chart x={[lo, hi]} y={[0, 3]} h={190} xn="Difference in blood pressure, mmHg (left: drug better)" label={`Average effect ${says(r)}. Prediction interval ${shown(r.pi![0])} to ${shown(r.pi![1])}`}>{(d) => <><path className="lab-null" d={`M${d.X(0)} ${d.top}V${d.bottom}`} /><path className="lab-ci" d={`M${d.X(r.low)} ${d.Y(2.1)}H${d.X(r.high)}`} /><circle className="lab-dot" cx={d.X(r.y)} cy={d.Y(2.1)} r={7} /><path className="lab-pi" d={`M${d.X(r.pi![0])} ${d.Y(0.8)}H${d.X(r.pi![1])}`} /><text x={d.left + 4} y={d.Y(2.1) - 14}>The average (confidence interval)</text><text x={d.left + 4} y={d.Y(0.8) - 14}>The next hospital (prediction interval)</text></>}</Chart>
    <Says>The average effect is somewhere from <b>{shown(r.low)} to {shown(r.high)}</b>. In a new hospital like these, the true effect may be anywhere from <b>{shown(r.pi![0])} to {shown(r.pi![1])}</b>. {crosses && r.high < 0 ? 'So the drug works on average, but in some hospitals it may not help at all.' : !crosses ? 'So the drug probably helps in a new hospital, too.' : 'Neither the average nor the next hospital is clear.'}</Says>
    <Controls><Pick name="How to work out the prediction interval" v={o.pi} set={(pi) => setO({ ...o, pi })} of={PI} hint="Books differ here. The app’s lessons use the first one, as the Cochrane Handbook does." /><Pick name="Confidence interval" v={o.ci} set={(ci) => setO({ ...o, ci })} of={CI} /></Controls>
    <Tiles of={[...all.map(([name, p]) => [name, `${shown(p[0])} to ${shown(p[1])}`] as [string, string]), ['τ (estimated)', `${num(Math.sqrt(r.tau2), 1)} mmHg`]]} />
    <Side><Act lead on={() => set({ seed: w.seed + 1 })}>New luck</Act><Presets of={[['Few trials', () => set({ k: 4 })], ['Many trials', () => set({ k: 40 })], ['All hospitals the same', () => set({ tau: 0 })]]} start={() => { set({ k: 10, tau: 4, n: 150, seed: 23 }); setO(USUAL) }} /></Side>
  </>
}

export const ODD: [string, number, number][] = [['Trial 1', -3, 1.7], ['Trial 2', -1.5, 1.5], ['Trial 3', -4, 2.2], ['Trial 4', -2, 1.8], ['Trial 5', -2.5, 2], ['Trial 6', -16, 2.3], ['Trial 7', -1, 2.4]]
const set3 = (s: [string, number, number][]) => s.map(([name, y, se]) => ({ name, one: { y, v: se * se } }))
function Influence() {
  const [out, setOut] = useState<number[]>([]), base = set3(ODD), lines: Line[] = base.map((l, i) => ({ ...l, out: out.includes(i) })), r = useful(lines, USUAL), full = analyse(base.map((l) => l.one))!, each = without(base.map((l) => l.one), USUAL)
  return <>
    <Forest lines={lines} r={r} unit="Difference in blood pressure, mmHg" good="drug better" bad="placebo better" onTap={(i) => setOut(out.includes(i) ? out.filter((j) => j !== i) : [...out, i])} />
    <Says>{!r ? 'All trials are out. Put one back.' : !out.length ? 'Tap a trial to take it out.' : <>Without {out.map((i) => ODD[i][0]).join(' and ')}: the average goes from {shown(full.y)} to <b>{shown(r.y)}</b> and I² from {pct(full.i2)} to <b>{pct(r.i2)}</b>.</>}</Says>
    <div className="lab-table"><table><caption>Each trial taken out, one at a time</caption><thead><tr><th scope="col">Without</th><th scope="col">Average (95% CI)</th><th scope="col">I²</th><th scope="col">τ</th><th scope="col">Prediction interval</th></tr></thead><tbody><tr><th scope="row">nobody</th><td>{says(full)}</td><td>{pct(full.i2)}</td><td>{num(Math.sqrt(full.tau2), 1)}</td><td>{shown(full.pi![0])} to {shown(full.pi![1])}</td></tr>{each.map((q, i) => <tr key={ODD[i][0]}><th scope="row">{ODD[i][0]}</th><td>{says(q!)}</td><td>{pct(q!.i2)}</td><td>{num(Math.sqrt(q!.tau2), 1)}</td><td>{shown(q!.pi![0])} to {shown(q!.pi![1])}</td></tr>)}</tbody></table></div>
    <Side><Presets of={[]} start={() => setOut([])} /></Side>
  </>
}

/** The four cases. The tests check that each one really shows what its text says. */
export const CASES: Record<string, { name: string; text: string; s: [string, number, number][] }> = {
  works: { name: 'Case 1: “It works!”', text: 'Eight trials of a blood pressure drug. The newspaper writes: “Proven! It works everywhere.”', s: [['Trial 1', -12, 1.8], ['Trial 2', -9, 1.6], ['Trial 3', -1, 1.7], ['Trial 4', -10, 2], ['Trial 5', 1, 1.9], ['Trial 6', -7, 1.5], ['Trial 7', -2, 1.8], ['Trial 8', -8, 2.1]] },
  differ: { name: 'Case 2: “I² is 87%. Throw it away!”', text: 'Six big trials. A reviewer says that nobody can use this meta-analysis, because I² is so high.', s: [['Trial 1', -9, 0.7], ['Trial 2', -12, 0.8], ['Trial 3', -10, 0.6], ['Trial 4', -14, 0.8], ['Trial 5', -11, 0.7], ['Trial 6', -8.5, 0.6]] },
  calm: { name: 'Case 3: “I² is 0%. Perfect!”', text: 'Three small trials. A colleague is happy: the studies agree, so the evidence is strong.', s: [['Trial 1', -4, 5.5], ['Trial 2', -2, 6], ['Trial 3', -6, 6.5]] },
  one: { name: 'Case 4: One small trial', text: 'Five trials. The result is significant. But look at the smallest one.', s: [['Trial 1', -1.4, 1.1], ['Trial 2', -0.7, 1.3], ['Trial 3', -2, 1.5], ['Trial 4', -0.4, 1.4], ['Small trial', -8, 2.8]] },
}
function Clinic() {
  const keys = Object.keys(CASES), [at, setAt] = useState(keys[0]), [out, setOut] = useState<number[]>([]), c = CASES[at], lines: Line[] = set3(c.s).map((l, i) => ({ ...l, out: out.includes(i) })), r = useful(lines, USUAL)
  return <>
    <Controls><Pick name="Choose a case" v={at} set={(v) => { setAt(v); setOut([]) }} of={keys.map((k) => [k, CASES[k].name.split(':')[0]])} /></Controls>
    <h3 className="lab-h">{c.name}</h3><p>{c.text}</p>
    <Forest lines={lines} r={r} unit="Difference in blood pressure, mmHg" good="drug better" bad="placebo better" onTap={(i) => setOut(out.includes(i) ? out.filter((j) => j !== i) : [...out, i])} />
    {r && <Tiles of={[['Average', says(r), showP(r.p)], ['I²', pct(r.i2), i2Range(r.Q, r.k) ? `could be ${pct(i2Range(r.Q, r.k)![0])} to ${pct(i2Range(r.Q, r.k)![1])}` : ''], ['Prediction interval', r.pi ? `${shown(r.pi[0])} to ${shown(r.pi[1])}` : 'needs 3 trials'], ['A useful difference', '5 mmHg or more', 'what the doctors of this story agreed on']]} />}
  </>
}

export const lab: Lab = {
  Body: ({ exp }) => (exp === 'heterogeneity' ? <Hetero /> : exp === 'models' ? <Models /> : exp === 'interval' ? <Next /> : exp === 'influence' ? <Influence /> : exp === 'clinic' ? <Clinic /> : <Build />),
  experiments: {
    build: { look: 'The size of each square, and how far the diamond moves.',
      try: ['Add a **very big study**. Watch the diamond move and get narrow.', 'Add a **tiny study with a huge effect**. How much does the diamond move?', 'Change the number of events in one trial, and take another trial out.', 'Switch to the **odds ratio**. Same people, other number.'],
      ask: [
        { id: 'build-weight', q: 'Two trials show the same effect. One has 2,000 people, the other 30. Which one weighs more?', a: [['The big one, because its result is more exact', true, 'The weight is 1 divided by the variance (how shaky the result is). Many events and many people make a result steady.'], ['Both the same: each trial is one trial', false, 'Then 30 people would count as much as 2,000. A meta-analysis gives more weight to the steadier result.'], ['The small one, because a big effect in few people is special', false, 'A small trial jumps around a lot by luck. That is why it counts less, not more.']] },
        { id: 'build-diamond', q: 'You add more and more studies, and the diamond gets narrower. What does a narrow diamond tell you?', a: [['We know the average effect more exactly', true, 'That is all it says. If every trial has the same mistake, the diamond is narrow and still in the wrong place.'], ['The effect is bigger', false, 'The place of the diamond shows the size of the effect. Its width shows how exactly we know it.'], ['The studies are good studies', false, 'The width knows nothing about quality. Ten bad studies make a narrow diamond, too.']], miss: 'Narrow means **exact**, not **true** and not **important**.' }] },
    heterogeneity: { look: 'The number I² beside the number τ. They answer different questions.',
      try: ['Set τ to **0**. Then press **Same world, new luck** a few times. I² is not always 0!', 'Set τ to **2** and make the trials **much bigger**. τ stays about the same. What does I² do?', 'Show the **true values** of the trials. The gap between a square and its mark is luck.'],
      ask: [
        { id: 'het-size', q: 'You keep the real difference between hospitals the same, and only make the trials bigger. What happens to I²?', a: [['It goes up', true, 'Bigger trials have less luck inside. The real difference is then a bigger **share** of what is left, so I² climbs. The hospitals didn’t change at all.'], ['It goes down', false, 'It sounds logical, because bigger trials are better. But I² is a share: less luck makes the share of the real difference bigger. Try it.'], ['It stays the same', false, 'τ stays about the same. I² doesn’t, because it compares the real difference with the luck, and the luck gets smaller.']], miss: 'I² isn’t a measure of **how much** the effects differ. For that, look at τ and the prediction interval.' },
        { id: 'het-mean', q: 'I² is 60%. What does it mean?', a: [['About 60% of the variation between the results is more than luck would give', true, 'And this is an estimate itself. With few studies its range is very wide: look at “could be”.'], ['60% of the studies disagree with the others', false, 'I² doesn’t count studies. It is about how much the results jump, not how many of them.'], ['The effect differs by 60% between hospitals', false, 'I² has no unit and says nothing about the size of the differences. τ does: it is in mmHg here.']] },
        { id: 'het-clinical', q: 'I² is 0%. One trial was in children, the others in adults over 80. Can you relax?', a: [['No. The patients differ, whatever I² says', true, 'That is **clinical** heterogeneity (different patients, doses or outcomes). You find it by reading the studies, not in a number.'], ['Yes. 0% proves that the studies are the same', false, 'I² only sees results. Small trials can hide a real difference, and different patients stay different patients.']] }] },
    models: { look: 'The bars for the weights, and the width of the two diamonds.',
      try: ['Start with τ at **0**. Both diamonds are nearly the same.', 'Move τ up slowly. Which diamond gets wide? Which weights become more equal?', 'Now add the **tiny trial**. In which model does it get more power?'],
      ask: [
        { id: 'mod-small', q: 'Hospitals really differ a lot (τ is high). What does the random-effects model do with a small trial?', a: [['It gets a bigger share of the weight than in the common-effect model', true, 'Every trial shows its own true value. So even a big trial tells you about one hospital only, and the weights become more equal. If small trials are biased, that is dangerous.'], ['It gets a smaller share', false, 'Other way round: watch the last bar when you move τ up.'], ['It is taken out', false, 'No model takes trials out. It only changes their weights.']] },
        { id: 'mod-fix', q: 'Your trials used very different patients and doses. Does choosing a random-effects model solve this?', a: [['No. It gives an honest, wider interval, but mixed things stay mixed', true, 'The model allows for differences. It doesn’t explain them, and it can’t tell you if the average is useful for anybody.'], ['Yes. That is what the model is for', false, 'It makes the interval wider, that is all. If apples and oranges don’t belong together, their average stays an average of apples and oranges.'], ['Yes, if I² becomes smaller', false, 'I² is the same for both models: it is worked out before you choose.']], miss: 'Choose the model from the **question** (one true effect, or many?), not from the value of I².' }] },
    interval: { look: 'The two lines. The upper one shrinks when you add trials. Does the lower one, too?',
      try: ['Go from 4 to **40 trials**. The confidence interval shrinks. What about the prediction interval?', 'Set τ to **0**. Now compare the two lines.', 'With **4 trials**, switch between the three ways to work it out. Then do the same with 40.'],
      ask: [
        { id: 'pi-more', q: 'You add 30 more trials. τ stays the same. Which interval becomes very narrow?', a: [['Only the confidence interval of the average', true, 'You learn the average better and better. But hospitals still differ, so the next hospital stays hard to predict.'], ['Both', false, 'Try it with τ at 4. The lower line stops shrinking, because the differences between hospitals are real.'], ['Only the prediction interval', false, 'Look again: the upper line is the one that shrinks.']], miss: 'Confidence interval: where is the **average**? Prediction interval: where could the **next hospital** be?' },
        { id: 'pi-null', q: 'The average is −6 (−9 to −3). The prediction interval goes from −14 to +2. What do you say?', a: [['It works on average, but in some places it may not work', true, 'The average is clearly on the good side. A new hospital could still be on the other side of zero.'], ['It doesn’t work, because the prediction interval crosses zero', false, 'The average effect is clear: −9 to −3. The prediction interval isn’t a test of the average.'], ['It works everywhere, because the confidence interval doesn’t cross zero', false, 'The confidence interval speaks about the average only. “Everywhere” is a question for the prediction interval.']] },
        { id: 'pi-methods', q: 'Two programs give you different prediction intervals for the same four trials. Is one of them broken?', a: [['Probably not. They may use other rules, and with few trials the rules matter a lot', true, 'That is why you should write down which rule you used. With 40 trials the three answers are almost the same.'], ['Yes. There can be only one right answer', false, 'There are several accepted rules (k − 1, k − 2, bell curve). Switch between them and compare.']] }] },
    influence: { look: 'The table: which line is different from all others?',
      try: ['Look for the trial that stands apart. **Tap it** to take it out.', 'Put it back, and take out another one. Compare.', 'Read the table: which trial changes I², and which one changes almost nothing?'],
      ask: [
        { id: 'inf-out', q: 'Without Trial 6, I² falls to 0%. What do you do with Trial 6?', a: [['Look for the reason, keep it in, and show both results', true, 'Maybe it had other patients or another dose. That could be the most interesting thing you find.'], ['Delete it. It is clearly wrong', false, 'Influential doesn’t mean wrong. If you delete whatever doesn’t fit, you choose your own result.'], ['Nothing. Never look at single trials', false, 'Then your readers don’t know that the result hangs on one trial. Show it.']], miss: 'A trial that changes the result is a **question**, not a **mistake**.' }] },
    clinic: { look: 'Read the average, the prediction interval and the useful difference together. Then decide.',
      try: ['Read **case 1**. Is the newspaper right?', 'Go through **cases 2, 3 and 4**, one after the other.', 'In case 4, tap the small trial to take it out.'],
      ask: [
        { id: 'cl-works', q: 'Case 1: What do you tell the newspaper?', a: [['On average it lowers the pressure. But in some hospitals it may do nothing', true, 'The average is clear. The prediction interval crosses zero. “Everywhere” is wrong.'], ['Right: it is significant, so it works everywhere', false, 'Significant speaks about the average. Look at the prediction interval.'], ['Wrong: it doesn’t work', false, 'The whole confidence interval is on the good side. On average it does work.']] },
        { id: 'cl-differ', q: 'Case 2: Is the reviewer right to throw it away?', a: [['No. The trials differ in how much it helps, but all of them show a useful effect', true, 'Each trial is better than 5 mmHg. The differences are between good and very good. You should still ask why they differ.'], ['Yes. Above 75% you must not pool', false, 'There is no such rule. A high I² with huge trials can come from differences that no patient would feel.']], miss: 'First ask: do the trials differ in a way that would change **what the doctor does**?' },
        { id: 'cl-calm', q: 'Case 3: The studies agree. Is the evidence strong?', a: [['No. The trials are so small that the answer could be almost anything', true, 'The interval goes from a big help to a real harm. And I² itself could be high: look at its range.'], ['Yes. I² is 0%, so we can be sure', false, 'I² 0% only says: no more jumping than luck. With tiny trials luck explains almost everything.']] },
        { id: 'cl-one', q: 'Case 4: You take out the small trial. What did you learn?', a: [['The clear result came from one small trial, so I should be careful', true, 'Without it, the interval includes “no difference”. And with it, the average is still far below a useful 5 mmHg. Small trials with big effects are also typical when other small trials were never published.'], ['The small trial is a fake', false, 'You can’t know that from its result. Check how it was done.'], ['Nothing. One trial can’t matter that much', false, 'Tap it again and compare the average with and without it.']] }] },
  },
  formulas: [
    ['Weight and pooled effect', '\\hat{\\theta} = \\frac{\\sum w_i y_i}{\\sum w_i}, \\quad w_i = \\frac{1}{v_i + \\tau^2}', 'yᵢ is the effect of a trial and vᵢ its variance (standard error squared). Common effect: τ² = 0. Ratios are pooled as logarithms.'],
    ['Q and I²', 'Q = \\sum \\frac{(y_i - \\hat{\\theta}_c)^2}{v_i}, \\quad I^2 = \\max(0, \\frac{Q - (k - 1)}{Q})', 'θ̂c is the common-effect average and k the number of trials. The range of I² follows Higgins and Thompson (2002).'],
    ['τ²', '\\text{REML: }  \\tau^2 = \\frac{\\sum w_i^2 ((y_i - \\hat{\\theta})^2 - v_i)}{\\sum w_i^2} + \\frac{1}{\\sum w_i}', 'Repeated until it stands still (restricted maximum likelihood), never below 0. Its range comes from the Q-profile method (Viechtbauer 2007).'],
    ['Confidence interval', '\\hat{\\theta} \\pm 1.96 \\sqrt{\\frac{1}{\\sum w_i}}', 'Hartung-Knapp: the standard error is √(Σ wᵢ(yᵢ − θ̂)² / ((k − 1) Σ wᵢ)), and t with k − 1 degrees of freedom replaces 1.96.'],
    ['Prediction interval', '\\hat{\\theta} \\pm t_{k-1} \\sqrt{\\tau^2 + SE^2}', 'The Cochrane Handbook uses t with k − 1. Older texts use k − 2 (Higgins 2009), some programs the bell curve. At least three trials are needed.'],
  ],
  limits: ['All trials are made up. In the experiments with a slider for τ, the computer draws them from a world with an average effect of −6 mmHg.', 'Events of 0 in one group get half a person added in each box. For very rare events, better methods exist (Jupiter, lesson 9).', 'True effects are assumed to follow a bell curve. With few trials nobody can check this.', 'All results here were compared with the R package metafor.'],
}
