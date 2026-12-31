/** Numbers that look random but are the same each time for the same seed, so that every experiment can be repeated and tested. */
export type Rand = { next: () => number; normal: () => number; exp: (rate: number) => number; yes: (p: number) => boolean }
export function rand(seed: number): Rand {
  let s = (seed * 2654435761) >>> 0, spare: number | null = null
  const next = () => { s = (s + 0x6d2b79f5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
  const normal = () => {
    if (spare !== null) { const v = spare; spare = null; return v }
    const r = Math.sqrt(-2 * Math.log(1 - next())), q = 2 * Math.PI * next()
    spare = r * Math.sin(q)
    return r * Math.cos(q)
  }
  return { next, normal, exp: (rate) => -Math.log(1 - next()) / rate, yes: (p) => next() < p }
}
export const times = <T>(n: number, f: (i: number) => T): T[] => Array.from({ length: n }, (_, i) => f(i))
