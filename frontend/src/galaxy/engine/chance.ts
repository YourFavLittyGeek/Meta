/** Chance: shapes, samples, intervals, p-values, power, many tests. */
import { area, lgamma, mean, pT, sd, sum, tAt } from '../sums.ts'
import { rand, times, type Rand } from './random.ts'

export const bell = (x: number, m = 0, s = 1) => Math.exp(-(((x - m) / s) ** 2) / 2) / (s * Math.sqrt(2 * Math.PI))
export const tShape = (x: number, df: number) => Math.exp(lgamma((df + 1) / 2) - lgamma(df / 2) - ((df + 1) / 2) * Math.log(1 + (x * x) / df)) / Math.sqrt(df * Math.PI)
export const binomial = (k: number, n: number, p: number) => (p <= 0 ? +(k === 0) : p >= 1 ? +(k === n) : Math.exp(lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1) + k * Math.log(p) + (n - k) * Math.log(1 - p)))
export const poisson = (k: number, m: number) => Math.exp(k * Math.log(m) - m - lgamma(k + 1))

/** Three kinds of people to draw from. All have mean 50 and SD 12, only the shape differs. */
export type Shape = 'bell' | 'skewed' | 'hills'
export const draw: Record<Shape, (r: Rand) => number> = {
  bell: (r) => 50 + 12 * r.normal(),
  skewed: (r) => 38 + 12 * r.exp(1),
  hills: (r) => 50 + 12 * (0.96 * (r.yes(0.5) ? 1 : -1) + 0.28 * r.normal()), // 0.96² + 0.28² = 1
}
export const shapeOf: Record<Shape, (x: number) => number> = {
  bell: (x) => bell(x, 50, 12), skewed: (x) => (x < 38 ? 0 : Math.exp(-(x - 38) / 12) / 12), hills: (x) => (bell(x, 38.48, 3.36) + bell(x, 61.52, 3.36)) / 2,
}
export const TRUE_MEAN = 50
export type Sample = { m: number; low: number; high: number; hit: boolean }
/** Many samples of n people, each with its t interval */
export function samples(shape: Shape, n: number, many: number, level: number, seed: number): Sample[] {
  const r = rand(seed), t = tAt(1 - level, n - 1)
  return times(many, () => { const v = times(n, () => draw[shape](r)), m = mean(v), w = (t * sd(v)) / Math.sqrt(n); return { m, low: m - w, high: m + w, hit: Math.abs(m - TRUE_MEAN) <= w } })
}

/** Student's t test for two groups, same spread assumed */
export function tTest(x: number[], y: number[]) {
  const n = x.length, k = y.length, df = n + k - 2, d = mean(x) - mean(y), s = Math.sqrt(((n - 1) * sd(x) ** 2 + (k - 1) * sd(y) ** 2) / df), se = s * Math.sqrt(1 / n + 1 / k), w = tAt(0.05, df) * se
  return { d, se, t: d / se, df, p: pT(d / se, df), low: d - w, high: d + w }
}
/** One trial: the real difference is `effect` points, the spread is `spread` points */
export function trial(effect: number, spread: number, n: number, r: Rand) {
  const drug = times(n, () => 50 - effect + spread * r.normal()), other = times(n, () => 50 + spread * r.normal())
  return { drug, other, ...tTest(other, drug) } // positive: the drug lowers the points
}
export const trials = (effect: number, spread: number, n: number, many: number, seed: number) => { const r = rand(seed); return times(many, () => { const { d, p, low, high } = trial(effect, spread, n, r); return { d, p, low, high } }) }

/** Power of the two-sided t test: the noncentral t, worked out by adding up over all possible spreads */
export function power(d: number, n: number, alpha = 0.05) {
  const df = 2 * n - 2, off = d * Math.sqrt(n / 2), t = tAt(alpha, df), steps = 400
  const low = Math.max(0, 1 - 7 / Math.sqrt(2 * df)), high = 1 + 7 / Math.sqrt(2 * df), h = (high - low) / steps, c = Math.log(2) + (df / 2) * Math.log(df / 2) - lgamma(df / 2)
  let total = 0
  for (let i = 0; i <= steps; i++) {
    const s = low + i * h
    if (s <= 0) continue
    const f = Math.exp(c + (df - 1) * Math.log(s) - (df * s * s) / 2) * (area(off - t * s) + area(-off - t * s))
    total += f * (i === 0 || i === steps ? 1 : i % 2 ? 4 : 2)
  }
  return Math.min(1, (total * h) / 3)
}
export const needed = (d: number, goal = 0.8, alpha = 0.05) => { let n = 2; while (n < 20000 && power(d, n, alpha) < goal) n = n < 200 ? n + 1 : n + Math.ceil(n / 100); return n }

/** p-values made stricter because there are many of them */
export function adjust(p: number[], how: 'none' | 'bonferroni' | 'holm' | 'fdr'): number[] {
  const n = p.length, order = p.map((_, i) => i).sort((a, b) => p[a] - p[b]), out = [...p]
  if (how === 'bonferroni') return p.map((v) => Math.min(1, v * n))
  if (how === 'holm') { let top = 0; order.forEach((i, k) => { top = Math.max(top, Math.min(1, p[i] * (n - k))); out[i] = top }) }
  if (how === 'fdr') { let low = 1; for (let k = n - 1; k >= 0; k--) { const i = order[k]; low = Math.min(low, (p[i] * n) / (k + 1)); out[i] = low } }
  return out
}
export const total = sum
