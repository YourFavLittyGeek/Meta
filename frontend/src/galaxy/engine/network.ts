/** Network meta-analysis with a common effect for each comparison (weighted least squares on two-arm trials). */
import { area, pChi, Z95 } from '../sums.ts'
import { cholesky, wls } from './algebra.ts'
import { rand, times } from './random.ts'

export type Edge = { a: number; b: number; y: number; se: number } // y: effect of b compared with a
export type Net = { d: number[]; cov: number[][]; Q: number; df: number }
/** Is there a way from the first treatment to every other one? */
export function connected(n: number, e: Edge[]) { const seen = new Set([0]); for (let i = 0; i < n; i++) for (const q of e) { if (seen.has(q.a)) seen.add(q.b); if (seen.has(q.b)) seen.add(q.a) } return seen.size === n }
export function network(n: number, e: Edge[]): Net | null {
  if (!connected(n, e)) return null
  const { b, cov, q } = wls(e.map((s) => times(n - 1, (i) => +(s.b === i + 1) - +(s.a === i + 1))), e.map((s) => s.y), e.map((s) => 1 / s.se ** 2))
  return { d: [0, ...b], cov: times(n, (i) => times(n, (j) => (i && j ? cov[i - 1][j - 1] : 0))), Q: q, df: e.length - n + 1 }
}
export const between = (m: Net, a: number, b: number) => { const y = m.d[b] - m.d[a], se = Math.sqrt(m.cov[a][a] + m.cov[b][b] - 2 * m.cov[a][b]); return { y, se, low: y - Z95 * se, high: y + Z95 * se } }
export function direct(e: Edge[], a: number, b: number) {
  const s = e.filter((q) => (q.a === a && q.b === b) || (q.a === b && q.b === a)), W = s.reduce((t, q) => t + 1 / q.se ** 2, 0)
  if (!s.length) return null
  const y = s.reduce((t, q) => t + (q.a === a ? q.y : -q.y) / q.se ** 2, 0) / W, se = Math.sqrt(1 / W)
  return { y, se, low: y - Z95 * se, high: y + Z95 * se }
}
/** The same comparison without its own trials: only the way round */
export function indirect(n: number, e: Edge[], a: number, b: number) { const m = network(n, e.filter((q) => !((q.a === a && q.b === b) || (q.a === b && q.b === a)))); return m && between(m, a, b) }
export function clash(n: number, e: Edge[], a: number, b: number) {
  const d = direct(e, a, b), i = indirect(n, e, a, b)
  if (!d || !i) return null
  const y = d.y - i.y, se = Math.hypot(d.se, i.se)
  return { y, se, p: 2 * (1 - area(Math.abs(y / se))) }
}
export const pNet = (m: Net) => (m.df > 0 ? pChi(m.Q, m.df) : NaN)
/** P-score: average certainty that a treatment beats another one. With a bell-shaped estimate it is the same as SUCRA (Rücker and Schwarzer 2015). Lower values are better. */
export const scores = (m: Net) => m.d.map((_, i) => m.d.reduce((s, _, j) => (i === j ? s : s + area((m.d[j] - m.d[i]) / between(m, i, j).se)), 0) / (m.d.length - 1))
/** Chance of each place, from many draws */
export function places(m: Net, seed = 1, many = 4000): number[][] {
  const r = rand(seed), n = m.d.length, l = cholesky(m.cov.slice(1).map((q) => q.slice(1))), out = m.d.map(() => Array(n).fill(0) as number[])
  for (let i = 0; i < many; i++) { const z = times(n - 1, () => r.normal()), v = [0, ...l.map((q, j) => m.d[j + 1] + q.reduce((s, x, k) => s + x * z[k], 0))]; v.map((_, j) => j).sort((a, b) => v[a] - v[b]).forEach((t, place) => { out[t][place] += 1 / many }) }
  return out
}
