/** Extreme and impossible inputs, and what the sliders may do. Prints one line for each problem; no line means that all is fine.
 *  node --experimental-strip-types lessons/check/edges.ts */
import { readdirSync, readFileSync } from 'node:fs'
import { below, compare, cutoff, fisher, pChi, pCount, pool, showP, SUMS, trimFill, update } from '../../frontend/src/galaxy/sums.ts'

const bad: string[] = [], must = (ok: boolean, what: string) => { if (!ok) bad.push(what) }, near = (a: number, b: number, what: string, by = 1e-6) => must(Math.abs(a - b) < by, `${what}: ${a}, not ${b}`)
const get = (rows: [string, string, string][], k: string) => rows.find((r) => r[0] === k)![2]

// Every place that every slider can reach
const here = new URL('..', import.meta.url)
for (const file of readdirSync(here).filter((f) => /^\d\d-.*\.md$/.test(f))) for (const [, data] of readFileSync(new URL(file, here), 'utf8').replaceAll('\r', '').matchAll(/^<!--board calc (.*)-->$/gm)) {
  const b = JSON.parse(data), steps = b.slides.map(([, min, max]: any) => Array.from({ length: 21 }, (_, i) => min + ((max - min) * i) / 20))
  const all = steps.reduce((sets: number[][], s: number[]) => sets.flatMap((q) => s.map((v) => [...q, v])), [[]])
  for (const v of all) for (const [name, , text] of SUMS[b.sum](v)) must(!/NaN|Infinity|undefined/.test(text) && !(/%$/.test(text) && (parseFloat(text) > 100 || parseFloat(text) < 0)), `${file} ${b.sum} ${name} with ${v}: ${text}`)
  if (b.sum === 'deff') must(b.slides[2][1] >= b.slides[0][2], `${file}: one group can be bigger than all people together`)
}
// Every table that a learner can tap together, 12 against 9 people
for (let a = 0; a <= 12; a++) for (let c = 0; c <= 9; c++) for (const [k, , text] of compare(a, 12, c, 9)) must(!/NaN|Infinity|undefined/.test(text), `${a}/12 against ${c}/9, ${k}: ${text}`)

must(get(compare(0, 50, 0, 50), 'p') === 'nothing to test', 'no events in both groups')
must(get(compare(0, 50, 0, 50), 'rr').startsWith('not possible'), 'a ratio without events')
must(get(compare(5, 20, 5, 20), 'nnt') === 'no difference', 'NNT without a difference')
must(get(compare(10, 20, 5, 20), 'nnt') === '4', 'NNT is rounded up') // 1 / 0.25
must(get(SUMS.thousand([600, 2]), 'with') === 'not possible', 'more than 1,000 in 1,000')
for (const v of [[0, 90], [80, 90], [80, 10]]) must(/can’t happen/.test(get(SUMS.kappa(v), 'kappa')), `kappa with ${v}`)
must(get(SUMS.kappa([80, 50]), 'kappa') === '0.60' && get(SUMS.kappa([92, 90]), 'kappa') === '0.20' && get(SUMS.kappa([100, 50]), 'kappa') === '1.00', 'kappa')
must(below(9) === 'More than 99' && below(-9) === 'Fewer than 1' && below(0) === '50', 'never 0 or 100 of 100')
must(showP(NaN) === 'not possible here' && showP(1e-9) === 'p < 0.001', 'p-values that cannot be shown')
near(fisher(0, 10, 0, 10), 1, 'Fisher without events'); near(fisher(3, 30, 11, 30), 0.0303414, 'Fisher 3/30 against 11/30'); near(fisher(1, 9, 11, 12), 0.0003708, 'Fisher 1/9 against 11/12', 1e-6)
near(pCount(0, 20, 0.5, 'right'), 1, 'at least nothing'); near(pChi(0, 3), 1, 'Q of 0'); must(pChi(5000, 3) === 0, 'a huge Q')
// Studies that agree completely, and only two studies
const same = pool([1, 1, 1].map((y) => ({ y, se: 0.2 })), 'random'), two = pool([{ y: 0, se: 0.1 }, { y: 1, se: 0.1 }], 'random')
must(same.tau2 === 0 && same.i2 === 0, 'no differences'); near(same.se, 0.2 / Math.sqrt(3), 'three equal studies'); must(Number.isNaN(two.pi[0]), 'no prediction interval from two studies'); near(two.tau2, 0.49, 'tau² of two studies', 1e-4)
must(trimFill([0.1, 0.2, 0.3].map((se) => ({ y: 1, se }))).made.length === 0, 'twins without a gap')
// The surer voice wins; very low and very high cut-offs
near(update([5, 100], [8, 0.1])[0], 8, 'strong data', 0.01); near(update([5, 0.1], [8, 100])[0], 5, 'strong prior', 0.01)
near(cutoff(-1e4, [30, 9], [60, 12]).sens, 1, 'alarm always'); near(cutoff(1e4, [30, 9], [60, 12]).spec, 1, 'alarm never'); near(cutoff(5, [30, 9], [30, 9]).auc, 0.5, 'two equal hills')
console.log(bad.join('\n') || 'all fine')
