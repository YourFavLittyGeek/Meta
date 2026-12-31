/** Cause and effect on a map of arrows. Every link is a straight line with a spread of 1, so the true answers are known exactly. */
import { invert, times2 } from './algebra.ts'
import { rand, times } from './random.ts'

/** Arrows from one thing to another, with their strength. A thing may only point to later ones in `nodes`. */
export type Story = { nodes: string[]; arrows: [from: string, to: string, strength: number][] }
/** Covariances that follow from the arrows: each thing is the sum of what points to it, plus its own luck */
export function covariance({ nodes, arrows }: Story): number[][] {
  const n = nodes.length, reach = nodes.map((_, i) => nodes.map((_, j) => +(i === j))) // how much of the luck of j arrives in i
  nodes.forEach((name, i) => { for (const [from, to, b] of arrows) if (to === name) { const f = nodes.indexOf(from); if (f >= i) throw new Error('An arrow must point forward'); for (let j = 0; j < n; j++) reach[i][j] += b * reach[f][j] } })
  return reach.map((a) => reach.map((b) => a.reduce((s, v, k) => s + v * b[k], 0)))
}
/** What a very big study would find for x on y, when it adjusts for the things in `set` */
export function found(s: Story, x: string, y: string, set: string[] = []): number {
  const c = covariance(s), at = [x, ...set].map((n) => s.nodes.indexOf(n)), Y = s.nodes.indexOf(y)
  return times2(invert(at.map((i) => at.map((j) => c[i][j]))), at.map((i) => c[i][Y]))[0]
}
/** The true total effect: all ways that follow the arrows from x to y */
export function truth(s: Story, x: string, y: string): number { return x === y ? 1 : s.arrows.filter(([f]) => f === x).reduce((t, [, to, b]) => t + b * truth(s, to, y), 0) }
export function people(s: Story, n: number, seed: number): Record<string, number>[] {
  const r = rand(seed)
  return times(n, () => { const q: Record<string, number> = {}; for (const name of s.nodes) q[name] = s.arrows.reduce((t, [f, to, b]) => (to === name ? t + b * q[f] : t), r.normal()); return q })
}
export function slope(v: [number, number][]) { const mx = v.reduce((s, q) => s + q[0], 0) / v.length, my = v.reduce((s, q) => s + q[1], 0) / v.length; let a = 0, b = 0; for (const [x, y] of v) { a += (x - mx) * (y - my); b += (x - mx) ** 2 } return { slope: a / b, start: my - (a / b) * mx } }
