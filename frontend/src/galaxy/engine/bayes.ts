/** Bayes: what you believed, what you saw, what you believe now. */
import { area, sum, update } from '../sums.ts'
import { bell } from './chance.ts'
import { times } from './random.ts'
import type { One } from './meta.ts'

export type Hill = [number, number] // middle and SD
export function belief(prior: Hill, data: Hill, line = 0) {
  const after = update(prior, data), [m, s] = after
  return { after, low: m - 1.959964 * s, high: m + 1.959964 * s, below: area((line - m) / s), weight: 1 / prior[1] ** 2 / (1 / prior[1] ** 2 + 1 / data[1] ** 2) }
}
/** Bayes factor for "exactly no effect" against the prior (Savage and Dickey): how much taller or lower the hill became at that point */
export const factor = (prior: Hill, data: Hill, zero = 0) => { const [m, s] = update(prior, data); return bell(zero, m, s) / bell(zero, prior[0], prior[1]) }
/** Few studies: average effect with a normal prior, tau with a half-normal prior. Exact on a grid of tau, no walkers needed. */
export function few(s: One[], scale: number, wide = 10, N = 400) {
  const top = scale * 6, grid = times(N, (i) => ((i + 0.5) * top) / N), parts = grid.map((t) => {
    const w = s.map((q) => 1 / (q.v + t * t)), P = sum(w) + 1 / wide ** 2, m = sum(s.map((q, i) => w[i] * q.y)) / P
    const log = -(t * t) / (2 * scale * scale) + 0.5 * sum(w.map(Math.log)) - 0.5 * Math.log(P) - 0.5 * (sum(s.map((q, i) => w[i] * q.y * q.y)) - m * m * P)
    return { t, m, sd: Math.sqrt(1 / P), log }
  }), best = Math.max(...parts.map((p) => p.log)), raw = parts.map((p) => Math.exp(p.log - best)), all = sum(raw), mix = parts.map((p, i) => ({ ...p, w: raw[i] / all }))
  const under = (x: number) => sum(mix.map((p) => p.w * area((x - p.m) / p.sd))), nextUnder = (x: number) => sum(mix.map((p) => p.w * area((x - p.m) / Math.hypot(p.sd, p.t))))
  const find = (f: (x: number) => number, q: number) => { let a = -50, b = 50; for (let i = 0; i < 60; i++) { const m = (a + b) / 2; if (f(m) < q) a = m; else b = m } return (a + b) / 2 }
  let c = 0; const tau = mix.find((p) => (c += p.w) >= 0.5)!.t
  return { mix, tau, mid: find(under, 0.5), low: find(under, 0.025), high: find(under, 0.975), below: under(0), next: [find(nextUnder, 0.025), find(nextUnder, 0.975)] as [number, number], at: (x: number) => sum(mix.map((p) => p.w * bell(x, p.m, p.sd))) }
}
