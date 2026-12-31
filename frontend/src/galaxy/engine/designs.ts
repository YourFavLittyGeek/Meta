/** Special designs: what changes when people are not all independent, or when you look more than once. */
import { area, fisher, sum, Z95 } from '../sums.ts'
import { wls } from './algebra.ts'
import { rand, times } from './random.ts'

export const deff = (m: number, icc: number) => 1 + (m - 1) * icc
/** Half-width of the 95% interval for a difference of means */
export const width = (sd: number, perGroup: number, inflate = 1) => Z95 * sd * Math.sqrt((2 * inflate) / perGroup)
/** Crossover: everybody is their own comparison. `r` is how alike two values of one person are, `carry` how much of the drug is left in the second period. */
export const crossover = (sd: number, people: number, r: number, effect: number, carry: number) => ({ se: sd * Math.sqrt((2 * (1 - r)) / people), parallel: sd * Math.sqrt(4 / people), shown: effect - carry / 2, sameAs: (2 * people) / (1 - r) })
/** Three groups, one placebo group: what each way of putting it into a meta-analysis does. Effects are differences of means. */
export function shared(sd: number, n: number, y1: number, y2: number) {
  const v = (a: number, b: number) => sd * sd * (1 / a + 1 / b), w = (v1: number, v2: number) => ({ y: (y1 / v1 + y2 / v2) / (1 / v1 + 1 / v2), se: Math.sqrt(1 / (1 / v1 + 1 / v2)) })
  return { twice: w(v(n, n), v(n, n)), split: w(v(n, n / 2), v(n, n / 2)), joined: { y: (y1 + y2) / 2, se: Math.sqrt(v(2 * n, n)) } }
}
/** Several results of the same people: variance of their average compared with one result */
export const several = (m: number, r: number) => (1 + (m - 1) * r) / m
/** Fragility index: one person after the other in the group with fewer events, until Fisher's p is 0.05 or more */
export function fragility(a: number, n: number, c: number, m: number): { steps: { a: number; c: number; p: number }[]; index: number | null } {
  const steps = [{ a, c, p: fisher(a, n, c, m) }]
  if (steps[0].p >= 0.05) return { steps, index: null }
  while (steps[steps.length - 1].p < 0.05) { if (a <= c) a++; else c++; steps.push({ a, c, p: fisher(a, n, c, m) }) }
  return { steps, index: steps.length - 1 }
}

/** Alpha spending of the O'Brien-Fleming kind (Lan and DeMets), half of alpha for each side */
export const spend = (t: number, alpha = 0.05) => (t >= 1 ? alpha : 4 * (1 - area(zOf(alpha / 4) / Math.sqrt(t))))
const zOf = (p: number) => { let a = 0, b = 12; for (let i = 0; i < 80; i++) { const m = (a + b) / 2; if (1 - area(m) > p) a = m; else b = m } return (a + b) / 2 }
/** The strict limits at each look, worked out one after the other: the density of "still going" is carried along a grid (Armitage, McPherson and Rowe) */
export function limits(t: number[], alpha = 0.05): number[] {
  const out: number[] = [], N = 160, phi = (x: number) => Math.exp((-x * x) / 2) / Math.sqrt(2 * Math.PI)
  let grid: { x: number; f: number }[] = []
  t.forEach((now, k) => {
    const goal = Math.max(0, spend(now, alpha) - spend(k ? t[k - 1] : 0, alpha)), step = k ? Math.sqrt(now - t[k - 1]) : Math.sqrt(now)
    // chance of being beyond ±c at this look, without having been beyond a limit before (on the scale of B = z√t)
    const beyond = (c: number) => (k ? sum(grid.map((g) => g.f * (area((-c - g.x) / step) + area((g.x - c) / step)))) : 2 * area(-c / step))
    let low = 0, high = 12 * Math.sqrt(now)
    if (goal < 1e-13) low = high; else for (let i = 0; i < 60; i++) { const m = (low + high) / 2; if (beyond(m) > goal) low = m; else high = m }
    const c = (low + high) / 2, h = (2 * c) / N
    grid = times(N + 1, (i) => { const x = -c + i * h, w = (h / 3) * (i === 0 || i === N ? 1 : i % 2 ? 4 : 2); return { x, f: w * (k ? sum(grid.map((g) => (g.f * phi((x - g.x) / step)) / step)) : phi(x / step) / step) } })
    out.push(c / Math.sqrt(now))
  })
  return out
}
/** People needed in all, for a yes-or-no result. `diversity` makes it bigger when trials differ. */
export function information(base: number, rrr: number, power = 0.8, diversity = 0, alpha = 0.05) { const a = base, b = base * (1 - rrr), m = (a + b) / 2; return Math.ceil((4 * (zOf(alpha / 2) + zOf(1 - power)) ** 2 * m * (1 - m)) / (a - b) ** 2 / (1 - diversity)) }
/** Trials that come one after the other. After each one: people so far, and z of the pooled log risk ratio (common effect) */
export function looks(base: number, rr: number, sizes: number[], seed: number) {
  const r = rand(seed)
  let W = 0, S = 0, people = 0
  return sizes.map((n) => { let a = 0, c = 0; for (let i = 0; i < n; i++) { if (r.yes(base * rr)) a++; if (r.yes(base)) c++ } const add = a && c ? 0 : 0.5, v = 1 / (a + add) - 1 / (n + 2 * add) + 1 / (c + add) - 1 / (n + 2 * add), y = Math.log((a + add) / (c + add)); W += 1 / v; S += y / v; people += 2 * n; return { people, y: S / W, z: S / Math.sqrt(W) } })
}

export type Dose = { x: number; y: number; se: number }
export type Curve = 'straight' | 'bent' | 'spline'
/** Dose and log risk, always 0 at dose 0. The spline is a restricted cubic one with 3 knots (Harrell). */
export function dose(pts: Dose[], kind: Curve, knots: number[]) {
  const [k1, k2, k3] = knots, pos = (v: number) => Math.max(0, v) ** 3
  const s = (x: number) => (pos(x - k1) - (pos(x - k2) * (k3 - k1)) / (k3 - k2) + (pos(x - k3) * (k2 - k1)) / (k3 - k2)) / (k3 - k1) ** 2
  const basis = (x: number) => (kind === 'straight' ? [x] : kind === 'bent' ? [x, x * x] : [x, s(x) - s(0)])
  const m = wls(pts.map((p) => basis(p.x)), pts.map((p) => p.y), pts.map((p) => 1 / p.se ** 2))
  return { ...m, df: pts.length - m.b.length, at: (x: number) => { const v = basis(x), y = sum(v.map((q, i) => q * m.b[i])), se = Math.sqrt(sum(v.flatMap((a, i) => v.map((b, j) => a * b * m.cov[i][j])))); return { y, low: y - Z95 * se, high: y + Z95 * se } } }
}
