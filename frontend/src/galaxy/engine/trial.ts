/** One clinical trial: who gets what, what happens, and how to say it. Survival with people who leave. */
import { mean, pChi, pZ, sum, Z95 } from '../sums.ts'
import { rand, times } from './random.ts'

export type Person = { age: number; heart: boolean; drug: boolean; event: boolean }
export type Way = 'coin' | 'blocks' | 'doctor'
/** Older people and people with an old heart problem have more events. A doctor who chooses gives the drug to them more often. */
export function cohort(n: number, base: number, rr: number, way: Way, seed: number): Person[] {
  const r = rand(seed), list = times(n, () => ({ age: 65 + 9 * r.normal(), heart: r.yes(0.35) }))
  let block: boolean[] = []
  const chance = (p: { age: number; heart: boolean }) => Math.min(0.95, (base * (p.heart ? 2 : 1) * Math.exp(0.04 * (p.age - 65))) / (1.35 * Math.exp((0.04 * 9) ** 2 / 2)))
  return list.map((p) => {
    if (way === 'blocks' && !block.length) { block = [true, true, false, false]; for (let i = 3; i > 0; i--) { const j = Math.floor(r.next() * (i + 1)); [block[i], block[j]] = [block[j], block[i]] } }
    const luck = r.next(), drug = way === 'blocks' ? block.pop()! : way === 'coin' ? luck < 0.5 : luck < (p.heart || p.age > 72 ? 0.8 : 0.25)
    return { ...p, drug, event: r.yes(Math.min(0.95, chance(p) * (drug ? rr : 1))) }
  })
}
export type Effect = { v: number; low: number; high: number }
/** a of n with the drug against c of m without */
export function effects(a: number, n: number, c: number, m: number) {
  const A = a / n, C = c / m, zero = !a || !c || a === n || c === m
  const ratio = (v: number, se: number): Effect | null => (zero ? null : { v, low: v * Math.exp(-Z95 * se), high: v * Math.exp(Z95 * se) })
  const se = Math.sqrt((A * (1 - A)) / n + (C * (1 - C)) / m), arr = C - A
  return {
    A, C, rr: ratio(A / C, Math.sqrt(1 / a - 1 / n + 1 / c - 1 / m)), or: ratio((a * (m - c)) / ((n - a) * c), Math.sqrt(1 / a + 1 / (n - a) + 1 / c + 1 / (m - c))),
    arr: { v: arr, low: arr - Z95 * se, high: arr + Z95 * se }, rrr: C ? arr / C : NaN, nnt: arr ? 1 / Math.abs(arr) : Infinity,
  }
}
export type Life = { t: number; event: boolean; drug: boolean }
/** Time to an event. `h` is the yearly hazard without the drug, `leave` the yearly hazard of leaving the study */
export function lives(n: number, h: number, hr: number, leave: number, years: number, seed: number): Life[] {
  const r = rand(seed)
  return times(2 * n, (i) => { const drug = i < n, dies = r.exp(1) / (h * (drug ? hr : 1)), goes = leave > 0 ? r.exp(1) / leave : (r.next(), Infinity), t = Math.min(dies, goes, years); return { t, event: dies <= goes && dies <= years, drug } })
}
export type Step = { t: number; s: number; low: number; high: number; risk: number }
/** Kaplan-Meier, with Greenwood's standard error on the log(-log) scale */
export function km(list: { t: number; event: boolean }[]): Step[] {
  const all = [...list].sort((a, b) => a.t - b.t), out: Step[] = [{ t: 0, s: 1, low: 1, high: 1, risk: all.length }]
  let s = 1, g = 0
  for (let i = 0; i < all.length;) {
    const t = all[i].t, risk = all.length - i
    let d = 0
    while (i < all.length && all[i].t === t) { if (all[i].event) d++; i++ }
    if (!d) continue
    s *= 1 - d / risk; g += risk > d ? d / (risk * (risk - d)) : Infinity
    const se = s > 0 && s < 1 ? Math.sqrt(g) / Math.abs(Math.log(s)) : 0
    out.push({ t, s, low: s > 0 ? s ** Math.exp(Z95 * se) : 0, high: s > 0 ? s ** Math.exp(-Z95 * se) : 0, risk })
  }
  return out
}
export const alive = (k: Step[], t: number) => { let v = k[0]; for (const q of k) if (q.t <= t) v = q; return v }
export const median = (k: Step[]) => k.find((q) => q.s <= 0.5)?.t ?? null
export const atRisk = (list: { t: number }[], t: number) => list.filter((q) => q.t >= t).length
/** Log-rank test, and the hazard ratio of a Cox model with one yes-or-no reason (no ties in these data) */
export function compareLives(list: Life[]) {
  const all = [...list].sort((a, b) => a.t - b.t)
  let n1 = all.filter((q) => q.drug).length, n0 = all.length - n1, O = 0, E = 0, V = 0
  const at: [number, number, boolean][] = []
  for (const q of all) { const n = n1 + n0; if (q.event) { at.push([n1, n0, q.drug]); O += +q.drug; E += n1 / n; V += (n1 * n0) / (n * n) } if (q.drug) n1--; else n0-- }
  const chi = V ? (O - E) ** 2 / V : 0, some = O > 0 && O < at.length
  let b = 0, info = 0
  if (some) for (let i = 0; i < 40; i++) {
    let u = 0; info = 0
    for (const [a, c, drug] of at) { const p = (a * Math.exp(b)) / (a * Math.exp(b) + c); u += +drug - p; info += p * (1 - p) }
    const step = u / info; b += step
    if (Math.abs(step) < 1e-10) break
  }
  const se = Math.sqrt(1 / info)
  return { events: at.length, p: pChi(chi, 1), chi, hr: some ? { v: Math.exp(b), low: Math.exp(b - Z95 * se), high: Math.exp(b + Z95 * se) } : null }
}
export const average = mean
export const count = <T>(l: T[], f: (x: T) => boolean) => sum(l.map((x) => +f(x)))
export const twoP = pZ
