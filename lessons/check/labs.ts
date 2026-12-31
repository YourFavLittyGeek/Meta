/** Reference cases of the laboratories, as the app calculates them. Prints JSON: { inputs, got }.
 *  node --experimental-strip-types lessons/check/labs.ts */
import { bell, adjust, binomial, poisson, power, samples, tShape, tTest } from '../../frontend/src/galaxy/engine/chance.ts'
import { analyse, effect, i2Range, make, tau2, tauRange, without, blank, type Measure, type Options, type Row } from '../../frontend/src/galaxy/engine/meta.ts'
import { alive, compareLives, effects, km, lives, median } from '../../frontend/src/galaxy/engine/trial.ts'
import { after, result } from '../../frontend/src/galaxy/engine/tests.ts'
import { auc, benefit, brier, calibration, fit, patients, predict } from '../../frontend/src/galaxy/engine/model.ts'
import { between, clash, indirect, network, pNet, scores } from '../../frontend/src/galaxy/engine/network.ts'
import { crossover, deff, dose, fragility, information, limits, shared } from '../../frontend/src/galaxy/engine/designs.ts'
import { belief, factor, few } from '../../frontend/src/galaxy/engine/bayes.ts'
import { found, people, type Story } from '../../frontend/src/galaxy/engine/cause.ts'
import { alarms } from '../../frontend/src/galaxy/engine/bias.ts'
import { rand, times } from '../../frontend/src/galaxy/engine/random.ts'

const got: Record<string, number> = {}, put = (name: string, v: unknown) => { if (typeof v === 'number') got[name] = v; else if (Array.isArray(v)) v.forEach((q, i) => put(`${name} ${i + 1}`, q)); else if (v && typeof v === 'object') for (const [k, q] of Object.entries(v)) put(`${name} ${k}`, q) }

const sets: Record<string, { m: Measure; rows: Row[] }> = {
  counts: { m: 'RR', rows: [[12, 120, 20, 118], [30, 400, 41, 395], [4, 60, 11, 62], [55, 900, 60, 905], [0, 40, 3, 41], [18, 210, 33, 205]].map(([a, n1, c, n2], i) => blank(`T${i}`, { a, n1, c, n2 })) },
  odds: { m: 'OR', rows: [[12, 120, 20, 118], [30, 400, 41, 395], [4, 60, 11, 62], [55, 900, 60, 905]].map(([a, n1, c, n2], i) => blank(`T${i}`, { a, n1, c, n2 })) },
  made: { m: 'MD', rows: make(9, -6, 4, 15, 90, 5).rows },
  alike: { m: 'MD', rows: make(6, -6, 0, 15, 90, 3).rows },
  hazards: { m: 'HR', rows: [[0.7, 0.12], [0.9, 0.2], [0.55, 0.3], [1.1, 0.15]].map(([hr, se], i) => blank(`T${i}`, { hr, se })) },
}
const inputs: Record<string, unknown> = { sets: {} }
for (const [name, { m, rows }] of Object.entries(sets)) {
  const s = rows.map((r) => effect(r, m)).filter((q) => typeof q === 'object')
  ;(inputs.sets as any)[name] = { measure: m, rows, y: s.map((q) => q.y), v: s.map((q) => q.v) }
  put(`${name} y`, s.map((q) => q.y)); put(`${name} v`, s.map((q) => q.v))
  for (const t of ['REML', 'DL', 'PM'] as const) put(`${name} tau2 ${t}`, tau2(s, t))
  for (const model of ['common', 'random'] as const) for (const ci of ['normal', 'hk'] as const) for (const pi of ['k-1', 'k-2', 'normal'] as const) {
    const o: Options = { model, tau: 'REML', ci, pi }, r = analyse(s, o)!
    if (pi === 'k-1') { put(`${name} ${model} ${ci}`, { y: r.y, se: r.se, low: r.low, high: r.high, p: r.p }); if (ci === 'normal') put(`${name} ${model} w`, r.weights) }
    if (model === 'random') put(`${name} PI ${ci} ${pi}`, r.pi)
  }
  const r = analyse(s)!
  put(name, { Q: r.Q, pQ: r.pQ, i2: r.i2 }); put(`${name} tau2 range`, tauRange(s)); put(`${name} I2 range`, i2Range(r.Q, r.k))
  put(`${name} without`, without(s, { model: 'random', tau: 'REML', ci: 'normal', pi: 'k-1' }).map((q) => q!.y))
}
put('t shape', tShape(1.3, 4)); put('bell', bell(1.3)); put('binomial', binomial(7, 20, 0.3)); put('poisson', poisson(3, 4.2))
for (const [d, n] of [[0.5, 64], [0.2, 30], [0.8, 6], [0, 20], [0.3, 400]]) put(`power ${d} ${n}`, power(d, n))
const ps = [0.001, 0.013, 0.02, 0.04, 0.041, 0.3, 0.72]; for (const h of ['bonferroni', 'holm', 'fdr'] as const) put(`adjust ${h}`, adjust(ps, h)); inputs.ps = ps
const r = rand(4), x = times(14, () => 5 + 2 * r.normal()), y = times(17, () => 6.5 + 2 * r.normal()); inputs.x = x; inputs.y = y; { const { d, low, high, p } = tTest(x, y); put('t test', { d, low, high, p }) }
for (const [a, n, c, m] of [[10, 200, 20, 200], [30, 500, 25, 480]]) { const e = effects(a, n, c, m); put(`trial ${a} ${n} ${c} ${m}`, { rr: e.rr, or: e.or, arr: e.arr, rrr: e.rrr, nnt: e.nnt }) }
const life = lives(80, 0.25, 0.6, 0.1, 5, 7); inputs.life = life; { const c = compareLives(life), k = km(life.filter((q) => q.drug)), a = alive(k, 3); put('survival', { chi: c.chi, p: c.p, hr: c.hr }); put('survival at 3', { s: a.s, low: a.low, high: a.high, risk: a.risk }); put('survival median', median(km(life.filter((q) => !q.drug)))) }
{ const q = result(0.6, 0.98, 0.3); put('test', { ppv: q.ppv, npv: q.npv, plus: q.plus, minus: q.minus }); put('test after', after(0.3, q.plus)) }
const data = patients(220, 4, -1, 11); inputs.model = data; for (const ridge of [0, 5]) { const b = fit(data, ridge), p = predict(b, data.x); put(`model ${ridge} b`, b); if (!ridge) { inputs.p = p; const far = patients(300, 4, -0.2, 12, 0.6), q = predict(b, far.x); inputs.far = far; put('model', { auc: auc(p, data.y), brier: brier(p, data.y), auc2: auc(q, far.y), cal: calibration(q, far.y), nb: benefit(q, far.y, 0.3) }) } }
const net = [[0, 1, -0.4, 0.15], [0, 1, -0.3, 0.2], [0, 2, -0.6, 0.18], [1, 2, -0.05, 0.16], [0, 3, -0.2, 0.25], [2, 3, 0.3, 0.3]].map(([a, b, y, se]) => ({ a, b, y, se })); inputs.net = net
{ const m = network(4, net)!; for (const [a, b] of [[0, 1], [0, 2], [0, 3], [1, 2], [1, 3], [2, 3]]) { const q = between(m, a, b); put(`net ${a}-${b}`, { y: q.y, se: q.se }) } put('net', { Q: m.Q, p: pNet(m) }); put('net score', scores(m)); const i = indirect(4, net, 1, 2)!; put('net indirect 1-2', { y: i.y, se: i.se }); put('net clash 1-2', clash(4, net, 1, 2)) }
put('deff', deff(25, 0.05)); put('crossover', crossover(10, 40, 0.6, 5, 2)); put('shared', shared(12, 50, -5, -7)); put('information', [information(0.2, 0.2), information(0.1, 0.25, 0.9, 0.3)])
put('limits 5', limits([0.2, 0.4, 0.6, 0.8, 1])); put('limits uneven', limits([0.13, 0.35, 0.7])); put('fragility', [fragility(3, 30, 11, 30).index!, fragility(8, 100, 45, 100).index!])
const pts = [[1, -0.12, 0.05], [2, -0.2, 0.05], [3, -0.22, 0.06], [4, -0.17, 0.07], [6, 0.02, 0.09], [8, 0.2, 0.14]].map(([x, y, se]) => ({ x, y, se })); inputs.dose = pts
for (const k of ['straight', 'bent', 'spline'] as const) { const m = dose(pts, k, [1, 3, 7]); put(`dose ${k}`, { q: m.q, at5: m.at(5) }) }
{ const q = belief([0, 2], [3, 1]); put('bayes', { after: q.after, below: q.below, factor: factor([0, 2], [3, 1]) }) }
{ const s = [[-0.4, 0.2], [-0.1, 0.25], [-0.6, 0.3]].map(([y, se]) => ({ y, v: se * se })), f = few(s, 0.5, 4); put('few', { mid: f.mid, low: f.low, high: f.high, below: f.below, tau: f.tau, next: f.next }) }
const maps: Record<string, Story> = { confounder: { nodes: ['z', 'x', 'y'], arrows: [['z', 'x', 0.8], ['z', 'y', 0.7], ['x', 'y', 0.3]] }, mediator: { nodes: ['x', 'z', 'y'], arrows: [['x', 'z', 0.8], ['z', 'y', 0.7], ['x', 'y', 0.3]] }, collider: { nodes: ['x', 'y', 'z'], arrows: [['x', 'z', 0.8], ['y', 'z', 0.7], ['x', 'y', 0.3]] } }
for (const [n, s] of Object.entries(maps)) put(`cause ${n}`, { plain: found(s, 'x', 'y'), adjusted: found(s, 'x', 'y', ['z']) })
inputs.cause = Object.fromEntries(Object.entries(maps).map(([n, s]) => [n, people(s, 20000, 3)]))
// Not compared with a formula but with the truth: how often do 95% intervals hold the true mean?
for (const shape of ['bell', 'skewed', 'hills'] as const) put(`cover ${shape}`, samples(shape, 40, 20000, 0.95, 9).filter((q) => q.hit).length / 20000)
for (const [f, n] of [[0, 20], [0.9, 10], [0.9, 40]]) put(`alarm ${f} ${n}`, alarms(f, n, 3000))
console.log(JSON.stringify({ inputs, got }))
