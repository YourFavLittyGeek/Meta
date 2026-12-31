/** Prediction models: build one, then look at it honestly. All patients are made up. */
import { mean, sum } from '../sums.ts'
import { invert, times2 } from './algebra.ts'
import { rand, times } from './random.ts'

export type Data = { x: number[][]; y: number[] }
const expit = (v: number) => 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, v))))
/** The truth: three things matter (age, blood pressure, a blood value). Everything after them is noise. */
export const TRUTH = [0.9, 0.5, 0.7]
/** `shift`: another hospital, with other risks (start) and weaker links (slope) */
export function patients(n: number, noise: number, start: number, seed: number, slope = 1): Data {
  const r = rand(seed), x = times(n, () => times(3 + noise, () => r.normal()))
  return { x, y: x.map((q) => +r.yes(expit(start + slope * sum(TRUTH.map((b, i) => b * q[i]))))) }
}
/** Logistic regression by Newton steps. `ridge` pulls the coefficients towards 0 (shrinkage), the start value is left alone. */
export function fit(d: Data, ridge = 0): number[] {
  const p = d.x[0].length + 1, rows = d.x.map((q) => [1, ...q])
  let b = [Math.log((sum(d.y) + 0.5) / (d.y.length - sum(d.y) + 0.5)), ...Array(p - 1).fill(0)] as number[]
  for (let it = 0; it < 30; it++) {
    const H = Array.from({ length: p }, (_, i) => Array.from({ length: p }, (_, j) => (i === j ? (i ? ridge : 0) + 1e-9 : 0))), g = b.map((v, i) => (i ? -ridge * v : 0))
    rows.forEach((q, i) => { let l = 0; for (let j = 0; j < p; j++) l += q[j] * b[j]; const m = expit(l), w = m * (1 - m), e = d.y[i] - m; for (let j = 0; j < p; j++) { g[j] += q[j] * e; const v = w * q[j]; for (let k = 0; k <= j; k++) H[j][k] += v * q[k] } })
    for (let j = 0; j < p; j++) for (let k = 0; k < j; k++) H[k][j] = H[j][k]
    const step = times2(invert(H), g), big = Math.max(...step.map(Math.abs)), f = big > 4 ? 4 / big : 1
    b = b.map((v, i) => v + f * step[i])
    if (big < 1e-8) break
  }
  return b
}
export const predict = (b: number[], x: number[][]) => x.map((q) => expit(b[0] + q.reduce((s, v, i) => s + v * b[i + 1], 0)))
/** Chance that an ill person gets a higher number than a healthy one */
export function auc(p: number[], y: number[]) {
  const order = p.map((_, i) => i).sort((a, b) => p[a] - p[b]), ill = sum(y), well = y.length - ill
  let ranks = 0
  for (let i = 0; i < order.length;) { let j = i; while (j < order.length && p[order[j]] === p[order[i]]) j++; for (let k = i; k < j; k++) if (y[order[k]]) ranks += (i + j + 1) / 2; i = j }
  return ill && well ? (ranks - (ill * (ill + 1)) / 2) / (ill * well) : NaN
}
export const brier = (p: number[], y: number[]) => mean(p.map((v, i) => (v - y[i]) ** 2))
/** Calibration: a line through predicted and seen risks on the logit scale. Perfect is start 0 and slope 1 */
export function calibration(p: number[], y: number[]) {
  const l = p.map((v) => { const q = Math.min(1 - 1e-9, Math.max(1e-9, v)); return Math.log(q / (1 - q)) }), [, slope] = fit({ x: l.map((v) => [v]), y })
  let a = 0 // the start with the slope kept at 1: are the risks too high or too low on the whole?
  for (let i = 0; i < 50; i++) { const m = l.map((v) => expit(a + v)), s = sum(y) - sum(m); a += s / sum(m.map((v) => v * (1 - v))); if (Math.abs(s) < 1e-9) break }
  return { slope, start: a, seen: mean(y), said: mean(p) }
}
export function groups(p: number[], y: number[], n = 8): { said: number; seen: number; n: number }[] {
  const order = p.map((_, i) => i).sort((a, b) => p[a] - p[b])
  return times(n, (g) => { const part = order.slice(Math.round((g * order.length) / n), Math.round(((g + 1) * order.length) / n)); return { said: mean(part.map((i) => p[i])), seen: mean(part.map((i) => y[i])), n: part.length } })
}
/** Net benefit: true alarms minus false alarms, where a false alarm counts as much as the threshold says */
export const benefit = (p: number[], y: number[], t: number) => { let tp = 0, fp = 0; p.forEach((v, i) => { if (v >= t) y[i] ? tp++ : fp++ }); return (tp - (fp * t) / (1 - t)) / p.length }
export const treatAll = (y: number[], t: number) => { const q = mean(y); return q - ((1 - q) * t) / (1 - t) }

/** Ten parts: build on nine, test on the tenth, ten times */
export function cross(d: Data, ridge: number, seed: number, k = 10) {
  const r = rand(seed), part = d.y.map((_, i) => i % k)
  for (let i = part.length - 1; i > 0; i--) { const j = Math.floor(r.next() * (i + 1)); [part[i], part[j]] = [part[j], part[i]] }
  return mean(times(k, (g) => { const pick = (inside: boolean) => { const ix = d.y.map((_, i) => i).filter((i) => (part[i] === g) === inside); return { x: ix.map((i) => d.x[i]), y: ix.map((i) => d.y[i]) } }, test = pick(true); return auc(predict(fit(pick(false), ridge), test.x), test.y) }).filter(Number.isFinite))
}
/** Bootstrap: build again on resampled patients, and see how much better each new model looks at home (Harrell's optimism) */
export function bootstrap(d: Data, ridge: number, seed: number, B = 40) {
  const r = rand(seed), own = auc(predict(fit(d, ridge), d.x), d.y)
  const too = mean(times(B, () => { const ix = d.y.map(() => Math.floor(r.next() * d.y.length)), s = { x: ix.map((i) => d.x[i]), y: ix.map((i) => d.y[i]) }, b = fit(s, ridge); return auc(predict(b, s.x), s.y) - auc(predict(b, d.x), d.y) }).filter(Number.isFinite))
  return { own, too, honest: own - too }
}

/** Several pictures of each patient. A program that knows the patient's face looks clever, although it learned nothing about the illness. */
export function leak(people: number, pictures: number, signal: number, seed: number) {
  const r = rand(seed), size = 6
  const all = times(people, (id) => { const ill = id % 2, face = times(size, (j) => r.normal() + (j === 0 && ill ? signal : 0)); return times(pictures, () => ({ id, ill, f: face.map((v) => v + 0.25 * r.normal()) })) }).flat()
  const mixed = all.map(() => r.next() < 0.7), home = times(people, () => r.next() < 0.7)
  const score = (train: (i: number) => boolean) => {
    const learn = all.filter((_, i) => train(i)), test = all.filter((_, i) => !train(i))
    if (!learn.length || !test.length) return NaN
    return mean(test.map((q) => { let best = Infinity, says = 0; for (const o of learn) { let d = 0; for (let j = 0; j < size; j++) d += (o.f[j] - q.f[j]) ** 2; if (d < best) { best = d; says = o.ill } } return +(says === q.ill) }))
  }
  return { byPicture: score((i) => mixed[i]), byPatient: score((i) => home[all[i].id]) }
}
