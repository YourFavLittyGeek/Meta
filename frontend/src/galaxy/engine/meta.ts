/** Meta-analysis. One place for every convention, so that nothing is mixed without telling the learner. */
import { pChi, pT, pZ, sum, tAt, Z95 } from '../sums.ts'
import { rand, times } from './random.ts'

export type Tau = 'REML' | 'DL' | 'PM'
export type Options = { model: 'common' | 'random'; tau: Tau; ci: 'normal' | 'hk'; pi: 'k-1' | 'k-2' | 'normal' }
export const USUAL: Options = { model: 'random', tau: 'REML', ci: 'normal', pi: 'k-1' }
export type One = { y: number; v: number } // effect on the scale of the sums (log for ratios), and its variance

const mid = (s: One[], t: number) => { const w = s.map((q) => 1 / (q.v + t)), W = sum(w), m = sum(s.map((q, i) => w[i] * q.y)) / W; return { w, W, m, Q: sum(s.map((q, i) => w[i] * (q.y - m) ** 2)) } }

export function tau2(s: One[], how: Tau): number {
  const k = s.length
  if (k < 2) return 0
  const a = mid(s, 0)
  if (how === 'DL') return Math.max(0, (a.Q - (k - 1)) / (a.W - sum(a.w.map((w) => w * w)) / a.W))
  if (how === 'PM') {
    if (a.Q <= k - 1) return 0
    let low = 0, high = 1
    while (mid(s, high).Q > k - 1) high *= 2
    for (let i = 0; i < 100; i++) { const m = (low + high) / 2; if (mid(s, m).Q > k - 1) low = m; else high = m }
    return (low + high) / 2
  }
  let t = tau2(s, 'DL')
  for (let i = 0; i < 2000; i++) {
    const { w, W, m } = mid(s, t), next = Math.max(0, sum(s.map((q, j) => w[j] ** 2 * ((q.y - m) ** 2 - q.v))) / sum(w.map((v) => v * v)) + 1 / W)
    if (Math.abs(next - t) < 1e-13 + 1e-10 * t) return next
    t = next
  }
  return t
}
/** The values of tau² that still fit with the data (Q-profile method): ends where Q equals a chi² limit */
export function tauRange(s: One[]): [number, number] {
  const k = s.length, at = (p: number) => { const f = (t: number) => pChi(mid(s, t).Q, k - 1) - p; if (f(0) >= 0) return 0; let low = 0, high = 1; while (f(high) < 0 && high < 1e9) high *= 2; for (let i = 0; i < 90; i++) { const m = (low + high) / 2; if (f(m) < 0) low = m; else high = m } return (low + high) / 2 }
  return k < 2 ? [0, 0] : [at(0.025), at(0.975)]
}
/** 95% range for I² (Higgins and Thompson 2002, from the standard error of log H) */
export function i2Range(Q: number, k: number): [number, number] | null {
  if (k < 3) return null
  const h = Math.max(1, Math.sqrt(Q / (k - 1))), se = Q > k ? (0.5 * (Math.log(Q) - Math.log(k - 1))) / (Math.sqrt(2 * Q) - Math.sqrt(2 * k - 3)) : Math.sqrt((1 / (2 * (k - 2))) * (1 - 1 / (3 * (k - 2) ** 2)))
  const to = (x: number) => { const H = Math.max(1, x); return 1 - 1 / (H * H) }
  return [to(Math.exp(Math.log(h) - Z95 * se)), to(Math.exp(Math.log(h) + Z95 * se))]
}
export type Result = { k: number; y: number; se: number; low: number; high: number; p: number; weights: number[]; Q: number; pQ: number; i2: number; tau2: number; pi: [number, number] | null; v: number }
export function analyse(s: One[], o: Options = USUAL): Result | null {
  const k = s.length
  if (!k) return null
  const zero = mid(s, 0), t = tau2(s, o.tau), used = o.model === 'random' ? t : 0, { w, W, m, Q } = mid(s, used)
  // Hartung-Knapp: the standard error comes from how far the studies really lie apart, and t replaces the bell
  const hk = o.ci === 'hk' && k > 1, se = hk ? Math.sqrt(Q / ((k - 1) * W)) : Math.sqrt(1 / W), q = hk ? tAt(0.05, k - 1) : Z95
  const df = o.pi === 'k-1' ? k - 1 : k - 2, wide = (o.pi === 'normal' ? Z95 : tAt(0.05, Math.max(1, df))) * Math.sqrt(t + se * se)
  return {
    k, y: m, se, low: m - q * se, high: m + q * se, p: !se ? NaN : hk ? pT(m / se, k - 1) : pZ(m / se), weights: w.map((v) => v / W), Q: zero.Q, pQ: k > 1 ? pChi(zero.Q, k - 1) : NaN,
    i2: k > 1 && zero.Q > 0 ? Math.max(0, (zero.Q - (k - 1)) / zero.Q) : 0, tau2: t, v: sum(s.map((q) => q.v)) / k,
    pi: o.model === 'random' && k > 2 ? [m - wide, m + wide] : null, // a common-effect model says: there is no other true value
  }
}
export const without = (s: One[], o: Options) => s.map((_, i) => analyse(s.filter((_, j) => j !== i), o))

/** What a learner types for a study, and what the sums need */
export type Measure = 'RR' | 'OR' | 'MD' | 'HR'
export type Row = { name: string; a: number; n1: number; c: number; n2: number; d: number; sd: number; n: number; hr: number; se: number; out?: boolean }
export const RATIO: Record<Measure, boolean> = { RR: true, OR: true, MD: false, HR: true }
export function effect(r: Row, m: Measure): One | string {
  if (m === 'MD') return r.sd > 0 && r.n >= 2 ? { y: r.d, v: (2 * r.sd ** 2) / r.n } : 'The SD must be above 0, with at least 2 people in each group.'
  if (m === 'HR') return r.hr > 0 && r.se > 0 ? { y: Math.log(r.hr), v: r.se ** 2 } : 'The hazard ratio and its standard error must be above 0.'
  let { a, c, n1, n2 } = r
  if (!(n1 >= 1 && n2 >= 1 && a >= 0 && c >= 0) || a > n1 || c > n2) return 'There can’t be more events than people.'
  if ((!a && !c) || (a === n1 && c === n2)) return 'Zero events in both groups (or in everybody): this method can’t use the study.'
  if (!a || !c || (m === 'OR' && (a === n1 || c === n2))) { a += 0.5; c += 0.5; n1 += 1; n2 += 1 } // half a person in each box
  return m === 'RR' ? { y: Math.log((a / n1) / (c / n2)), v: 1 / a - 1 / n1 + 1 / c - 1 / n2 } : { y: Math.log((a * (n2 - c)) / ((n1 - a) * c)), v: 1 / a + 1 / (n1 - a) + 1 / c + 1 / (n2 - c) }
}
/** Made-up trials of a blood pressure drug. The same seed keeps the same luck, so a slider changes one thing only. */
export function make(k: number, average: number, tau: number, sd: number, n: number, seed: number): { rows: Row[]; truth: number[] } {
  const r = rand(seed), truth: number[] = []
  return {
    rows: times(k, (i) => { const real = average + tau * r.normal(), size = Math.max(5, Math.round(n * (0.5 + r.next()))), d = +(real + sd * Math.sqrt(2 / size) * r.normal()).toFixed(1); truth.push(real); return blank(`Trial ${i + 1}`, { d, sd, n: size }) }),
    truth,
  }
}
export const blank = (name: string, r: Partial<Row> = {}): Row => ({ name, a: 10, n1: 100, c: 15, n2: 100, d: -5, sd: 15, n: 100, hr: 0.8, se: 0.15, ...r })
